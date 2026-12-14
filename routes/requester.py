"""Requester (patient / family) portal: post blood requests and see donors who offered to help."""
from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort

import config
from database import query, create_user, transaction
from routes._auth import role_login
from routes.verify import begin_verification
from notify import notify_new_request
from werkzeug.security import generate_password_hash
from utils import (MEMBER_ROLES, login_required, form, validate_account, validate_password, flash_all,
                   start_session, PHONE_RE, eligible_on, donation_code)

bp = Blueprint("requester", __name__, url_prefix="/requester")


@bp.route("/login", methods=["GET", "POST"])
def login():
    return redirect(url_for("public.choose_login"))


@bp.route("/register", methods=["GET", "POST"])
def register():
    return redirect(url_for("public.choose_register"))


@bp.route("/dashboard")
@login_required(*MEMBER_ROLES)
def dashboard():
    uid = session["user_id"]
    reqs = query("SELECT r.*, (SELECT COUNT(*) FROM request_responses x WHERE x.request_id=r.request_id) AS offers "
                 "FROM blood_requests r WHERE r.requester_id=%s ORDER BY r.request_id DESC", (uid,))
    stats = {
        "total": len(reqs),
        "open": sum(1 for r in reqs if r["status"] in config.OPEN_STATUSES),
        "fulfilled": sum(1 for r in reqs if r["status"] == "Fulfilled"),
        "offers": sum(r["offers"] for r in reqs),
    }
    return render_template("requester/dashboard.html", reqs=reqs, stats=stats)


@bp.route("/new", methods=["GET", "POST"])
@login_required(*MEMBER_ROLES)
def new_request():
    me = query("SELECT * FROM users WHERE user_id=%s", (session["user_id"],), one=True)
    f = form("patient_name", "blood_group", "units_required", "hospital_name", "city",
             "contact_phone", "needed_by", "urgency", "note")
    if request.method == "POST":
        errors = []
        if len(f["patient_name"]) < 2: errors.append("Enter the patient name.")
        if f["blood_group"] not in config.BLOOD_GROUPS: errors.append("Choose the required blood group.")
        if not f["units_required"].isdigit() or not 1 <= int(f["units_required"]) <= 20:
            errors.append("Units required must be between 1 and 20.")
        if len(f["hospital_name"]) < 2: errors.append("Enter the hospital name.")
        if len(f["city"]) < 2: errors.append("Enter the city.")
        if not PHONE_RE.match(f["contact_phone"]): errors.append("Enter a valid 10-digit contact number.")
        if f["urgency"] not in config.URGENCY_LEVELS: errors.append("Choose the urgency.")
        try:
            if date.fromisoformat(f["needed_by"]) < date.today():
                errors.append("Required date cannot be in the past.")
        except ValueError:
            errors.append("Choose a valid required date.")
        if len(f["note"]) > 500: errors.append("Note is too long (max 500 characters).")
        if errors:
            flash_all(errors)
            return render_template("requester/new_request.html", f=f)
        rid = query("INSERT INTO blood_requests (requester_id, patient_name, blood_group, units_required, "
                    "hospital_name, city, contact_phone, needed_by, urgency, note, status, created_at) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'Pending',%s)",
                    (me["user_id"], f["patient_name"], f["blood_group"], int(f["units_required"]),
                     f["hospital_name"], f["city"], f["contact_phone"], date.fromisoformat(f["needed_by"]),
                     f["urgency"], f["note"] or None, datetime.now()), commit=True)
        try:
            nd, nb = notify_new_request(rid, {**f, "units_required": int(f["units_required"]),
                                              "needed_by": date.fromisoformat(f["needed_by"])}, request.url_root, me["user_id"])
        except Exception as e:            # an alert problem must never lose the request itself
            print("NOTIFY FAILED:", repr(e), flush=True)
            nd = nb = 0
        flash(f"Request posted. {nd} matching donor(s) and {nb} hospital / blood bank(s) were alerted.", "success")
        return redirect(url_for("requester.detail", rid=rid))
    f.setdefault("city", me["city"])
    f["city"] = f["city"] or me["city"]
    f["contact_phone"] = f["contact_phone"] or me["phone"]
    f["urgency"] = f["urgency"] or "Normal"
    return render_template("requester/new_request.html", f=f)


def _own_request(rid):
    r = query("SELECT * FROM blood_requests WHERE request_id=%s", (rid,), one=True)
    if not r or r["requester_id"] != session["user_id"]:
        abort(404)
    return r


@bp.route("/request/<int:rid>")
@login_required(*MEMBER_ROLES)
def detail(rid):
    r = _own_request(rid)
    offers = query("SELECT x.donor_id, x.message, x.created_at, u.full_name, u.phone, u.city, d.blood_group, d.area "
                   "FROM request_responses x JOIN users u ON u.user_id=x.donor_id "
                   "JOIN donor_profiles d ON d.user_id=u.user_id WHERE x.request_id=%s "
                   "ORDER BY x.created_at", (rid,))
    link = f"/requester/request/{rid}"
    updates = query("SELECT title, body, created_at FROM notifications WHERE user_id=%s AND link=%s "
                    "ORDER BY notification_id DESC", (session["user_id"], link))
    query("UPDATE notifications SET is_read=1 WHERE user_id=%s AND link=%s", (session["user_id"], link), commit=True)
    donated = {d["donor_id"]: d for d in query(
        "SELECT d.*, x.cert_issued_at FROM donations d LEFT JOIN donation_details x ON x.donation_id=d.donation_id "
        "WHERE d.request_id=%s", (rid,))}
    return render_template("requester/detail.html", r=r, offers=offers, updates=updates, donated=donated)


@bp.route("/request/<int:rid>/donated/<int:donor_id>", methods=["POST"])
@login_required(*MEMBER_ROLES)
def confirm_donation(rid, donor_id):
    """The requester confirms that a donor who offered really donated. This creates the Donation ID."""
    r = _own_request(rid)
    back = redirect(url_for("requester.detail", rid=rid))
    donor = query("SELECT u.full_name, d.blood_group, d.last_donation FROM request_responses x "
                  "JOIN users u ON u.user_id=x.donor_id JOIN donor_profiles d ON d.user_id=x.donor_id "
                  "WHERE x.request_id=%s AND x.donor_id=%s", (rid, donor_id), one=True)
    if not donor:
        abort(404)
    if query("SELECT 1 FROM donations WHERE request_id=%s AND donor_id=%s", (rid, donor_id), one=True):
        flash("This donation is already recorded.", "info")
        return back
    f = form("donated_on", "place", "units")
    try:
        when = date.fromisoformat(f["donated_on"])
    except ValueError:
        flash("Choose a valid donation date.", "error")
        return back
    errors = []
    if not r["created_at"].date() <= when <= date.today():
        errors.append("Donation date must be between the request date and today.")
    if not 2 <= len(f["place"]) <= 150:
        errors.append("Enter where the blood was donated.")
    if f["units"] not in ("1", "2", "3"):
        errors.append("Units donated must be between 1 and 3.")
    last = donor["last_donation"]
    if last and when < eligible_on(last):
        errors.append(f"A donation by {donor['full_name']} on {last.strftime('%d %b %Y')} is already recorded. "
                      "The same donation may have been entered by the hospital.")
    if errors:
        flash_all(errors)
        return back
    units = int(f["units"])
    total = query("SELECT COALESCE(SUM(units),0) AS n FROM donations WHERE request_id=%s", (rid,), one=True)["n"]
    stmts = [
        ("INSERT INTO donations (donor_id, request_id, units, donated_on, created_at) VALUES (%s,%s,%s,%s,%s)",
         (donor_id, rid, units, when, datetime.now())),
        ("INSERT INTO donation_details (donation_id, place, blood_group) "
         "SELECT donation_id, %s, %s FROM donations WHERE request_id=%s AND donor_id=%s",
         (f["place"], donor["blood_group"], rid, donor_id)),
        ("UPDATE donor_profiles SET last_donation=%s WHERE user_id=%s", (when, donor_id)),
    ]
    if total + units >= r["units_required"]:
        stmts.append(("UPDATE blood_requests SET status='Fulfilled' WHERE request_id=%s", (rid,)))
    transaction(stmts)
    d = query("SELECT * FROM donations WHERE request_id=%s AND donor_id=%s", (rid, donor_id), one=True)
    code = donation_code(d)
    now = datetime.now()
    query("INSERT INTO notifications (user_id,title,body,link,is_read,created_at) VALUES (%s,%s,%s,%s,0,%s)",
          (donor_id, f"Donation marked as donated: {code}",
           f"The requester confirmed your donation on {when.strftime('%d %b %Y')} at {f['place']}. "
           "The admin will approve it and send your certificate.",
           "/donor/history", now), commit=True)
    # send it to every admin for approval
    for a in query("SELECT user_id FROM users WHERE role='admin' AND status='active'"):
        query("INSERT INTO notifications (user_id,title,body,link,is_read,created_at) VALUES (%s,%s,%s,%s,0,%s)",
              (a["user_id"], f"Donation awaiting approval: {code}",
               f"{donor['full_name']} donated on {when.strftime('%d %b %Y')} at {f['place']} "
               f"(confirmed by the requester). Approve to send the certificate to the donor.",
               "/admin/certificates?show=pending", now), commit=True)
    flash(f"Thank you. {donor['full_name']}'s donation is marked as donated and sent to the admin for approval. "
          f"Donation ID: {code}", "success")
    return back


@bp.route("/request/<int:rid>/status", methods=["POST"])
@login_required(*MEMBER_ROLES)
def set_status(rid):
    _own_request(rid)
    s = request.form.get("status")
    if s not in ("Fulfilled", "Closed", "Pending"):
        abort(400)
    query("UPDATE blood_requests SET status=%s WHERE request_id=%s", (s, rid), commit=True)
    flash({"Fulfilled": "Marked as fulfilled. Thank you to all donors!",
           "Closed": "Request closed.", "Pending": "Request re-opened."}[s], "success")
    return redirect(url_for("requester.detail", rid=rid))


@bp.route("/profile", methods=["GET", "POST"])
@login_required(*MEMBER_ROLES)
def profile():
    me = query("SELECT * FROM users WHERE user_id=%s", (session["user_id"],), one=True)
    if request.method == "POST":
        f = form("full_name", "phone", "city")
        errors = validate_account({**f, "email": me["email"]}, check_email=False)
        if errors:
            flash_all(errors)
            return render_template("requester/profile.html", me={**me, **f})
        query("UPDATE users SET full_name=%s, phone=%s, city=%s WHERE user_id=%s",
              (f["full_name"], f["phone"], f["city"], me["user_id"]), commit=True)
        session["name"] = f["full_name"]
        flash("Profile updated.", "success")
        return redirect(url_for("requester.profile"))
    return render_template("requester/profile.html", me=me)
