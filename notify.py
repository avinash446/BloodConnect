"""When a blood request is posted: tell every matching donor and every hospital / blood bank in that city.

* In-app notification (bell in the header) -> always, no e-mail needed.
* E-mail                                    -> if an email provider is configured; runs in a background thread.
"""
import threading
from datetime import date, datetime

import config
import mailer
from database import query, transaction
from utils import compatible_donor_groups, eligible_on


_ALIASES = {"bangalore": "bengaluru", "bengalooru": "bengaluru", "blr": "bengaluru", "bangaluru": "bengaluru",
            "bombay": "mumbai", "madras": "chennai", "mysore": "mysuru", "mangalore": "mangaluru",
            "belgaum": "belagavi", "hubli": "hubballi", "gulbarga": "kalaburagi", "shimoga": "shivamogga"}


def _norm(c):
    c = " ".join((c or "").strip().lower().replace(",", " ").replace(".", " ").split())
    for k, v in _ALIASES.items():
        c = c.replace(k, v)
    return c


def _near(a, b):
    """Same city, ignoring case / spelling variants (Bangalore = Bengaluru) / extra words ('Bengaluru, Karnataka')."""
    a, b = _norm(a), _norm(b)
    return bool(a and b and (a in b or b in a))


def live_state(uid, role):
    """A short fingerprint of everything that can change while a page is open."""
    unread = query("SELECT COUNT(*) AS n FROM notifications WHERE user_id=%s AND is_read=0", (uid,), one=True)["n"]
    parts = [str(unread)]
    if role in ("donor", "requester"):
        rows = query("SELECT r.request_id, r.status, (SELECT COUNT(*) FROM request_responses x "
                     "WHERE x.request_id=r.request_id) AS offers FROM blood_requests r "
                     "WHERE r.requester_id=%s ORDER BY r.request_id", (uid,))
        parts += [f"{r['request_id']}:{r['status']}:{r['offers']}" for r in rows]
        # donation approval status (donor side and requester side) so the status page updates by itself
        dn = query("SELECT d.donation_id, (x.cert_issued_at IS NOT NULL) AS ok FROM donations d "
                   "LEFT JOIN donation_details x ON x.donation_id=d.donation_id "
                   "LEFT JOIN blood_requests q ON q.request_id=d.request_id "
                   "WHERE d.donor_id=%s OR q.requester_id=%s ORDER BY d.donation_id", (uid, uid))
        parts += [f"d{r['donation_id']}:{int(r['ok'])}" for r in dn]
    elif role == "admin":
        r = query("SELECT (SELECT COUNT(*) FROM users) AS u, (SELECT COUNT(*) FROM blood_requests) AS q", one=True)
        parts += [str(r["u"]), str(r["q"])]
    return {"sig": "|".join(parts), "unread": unread}


def notify_requester(rid, title, body):
    """Tell the person who posted request `rid` that something happened to it."""
    r = query("SELECT requester_id FROM blood_requests WHERE request_id=%s", (rid,), one=True)
    if not r or not r["requester_id"]:
        return
    query("INSERT INTO notifications (user_id,title,body,link,is_read,created_at) VALUES (%s,%s,%s,%s,0,%s)",
          (r["requester_id"], title[:150], body[:400], f"/requester/request/{rid}", datetime.now()), commit=True)


def _send_all(jobs):
    for to, subject, text in jobs:
        mailer.send_email(to, subject, text)


def notify_new_request(rid, r, base_url, requester_id=None):
    """r = dict with blood_group, units_required, hospital_name, city, urgency, needed_by. Returns (donors, banks)."""
    groups = compatible_donor_groups(r["blood_group"])
    ph = ",".join(["%s"] * len(groups))
    donors = query(
        "SELECT u.user_id, u.full_name, u.email, u.city, d.last_donation, d.blood_group FROM users u "
        "JOIN donor_profiles d ON d.user_id=u.user_id "
        f"WHERE u.role IN ('donor','requester') AND u.status='active' AND d.availability=1 AND d.blood_group IN ({ph})", groups)
    # Exact blood group: alerted in every city. Other compatible groups: only nearby.
    donors = [x for x in donors if x["user_id"] != requester_id
              and (x["blood_group"] == r["blood_group"] or _near(x["city"], r["city"]))
              and not (x["last_donation"] and eligible_on(x["last_donation"]) > date.today())]
    donors.sort(key=lambda x: (x["blood_group"] != r["blood_group"], not _near(x["city"], r["city"])))
    banks = query(
        "SELECT u.user_id, u.email, u.city, h.org_name FROM users u "
        "JOIN hospital_profiles h ON h.user_id=u.user_id WHERE u.role='hospital' AND u.status='active'")
    # Every approved hospital / blood bank gets the alert at the same moment as the donors
    # (each of them can press "Ignore" on a request that is not for them).

    title = f"{r['urgency']}: {r['blood_group']} blood needed in {r['city']}"
    body = (f"{r['units_required']} unit(s) of {r['blood_group']} needed at {r['hospital_name']}, {r['city']} "
            f"by {r['needed_by'].strftime('%d %b %Y')}.")
    now = datetime.now()
    stmts = []
    for x in donors:
        stmts.append(("INSERT INTO notifications (user_id,title,body,link,is_read,created_at) VALUES (%s,%s,%s,%s,0,%s)",
                      (x["user_id"], title, body, "/donor/requests", now)))
    for x in banks:
        stmts.append(("INSERT INTO notifications (user_id,title,body,link,is_read,created_at) VALUES (%s,%s,%s,%s,0,%s)",
                      (x["user_id"], title, body, "/hospital/requests", now)))
    if stmts:
        try:
            transaction(stmts)
        except Exception as e:
            print("NOTIFY ERROR:", repr(e), flush=True)

    # e-mails (no patient name / phone in the mail - they log in to see details)
    jobs = []
    for x in donors[:config.MAX_ALERT_DONORS]:
        jobs.append((x["email"], f"[BloodConnect] {title}",
                     f"Hello {x['full_name'].split()[0]},\n\n{body}\nUrgency: {r['urgency']}.\n\n"
                     f"You match this request. If you can help, log in and tap 'I can donate':\n{base_url}donor/requests\n\n"
                     "Thank you for being a donor.\n- BloodConnect"))
    for x in banks:
        jobs.append((x["email"], f"[BloodConnect] {title}",
                     f"Hello {x['org_name']},\n\n{body}\nUrgency: {r['urgency']}.\n\n"
                     f"See all open requests and fulfil from your stock:\n{base_url}hospital/requests\n\n- BloodConnect"))
    if jobs and mailer.is_configured():
        threading.Thread(target=_send_all, args=(jobs,), daemon=True).start()
    return len(donors), len(banks)
