"""When a blood request is posted: tell every matching donor and every hospital / blood bank in that city.

* In-app notification (bell in the sidebar) -> always, no e-mail needed.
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


def _send_all(jobs):
    for to, subject, text in jobs:
        mailer.send_email(to, subject, text)


def notify_new_request(rid, r, base_url):
    """r = dict with blood_group, units_required, hospital_name, city, urgency, needed_by. Returns (donors, banks)."""
    groups = compatible_donor_groups(r["blood_group"])
    ph = ",".join(["%s"] * len(groups))
    donors = query(
        "SELECT u.user_id, u.full_name, u.email, u.city, d.last_donation FROM users u "
        "JOIN donor_profiles d ON d.user_id=u.user_id "
        f"WHERE u.role IN ('donor','requester') AND u.status='active' AND d.availability=1 AND d.blood_group IN ({ph})", groups)
    donors = [x for x in donors if _near(x["city"], r["city"])
              and not (x["last_donation"] and eligible_on(x["last_donation"]) > date.today())]
    banks = query(
        "SELECT u.user_id, u.email, u.city, h.org_name FROM users u "
        "JOIN hospital_profiles h ON h.user_id=u.user_id WHERE u.role='hospital' AND u.status='active'")
    local = [x for x in banks if _near(x["city"], r["city"])]
    # A hospital / blood bank must never miss a request just because it typed its city differently:
    # if nobody matches the city, alert every approved hospital / blood bank.
    banks = local or banks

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
