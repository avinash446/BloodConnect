"""Donor portal: register, log in, respond to blood requests, manage profile."""
from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort

import config
from database import query, create_user, transaction
from routes._auth import role_login
from notify import notify_requester
from routes.verify import begin_verification
from werkzeug.security import generate_password_hash
from utils import (MEMBER_ROLES, donor_required, login_required, form, validate_account, validate_password, flash_all,
                   start_session, can_donate_to, donor_can_donate, eligible_on, compatible_donor_groups)

bp = Blueprint("donor", __name__, url_prefix="/donor")


def _profile(uid):
    return query("SELECT u.*, d.age, d.gender, d.blood_group, d.area, d.availability, d.last_donation "
                 "FROM users u JOIN donor_profiles d ON d.user_id=u.user_id WHERE u.user_id=%s",
                 (uid,), one=True)


@bp.route("/login", methods=["GET", "POST"])
def login():
    return redirect(url_for("public.choose_login"))


@bp.route("/register", methods=["GET", "POST"])
def register():
    return redirect(url_for("public.choose_register"))


@bp.route("/join", methods=["GET", "POST"])
@login_required(*MEMBER_ROLES)
def join():
    """A member who registered only to request blood can become a donor any time."""
    uid = session["user_id"]
    if query("SELECT 1 FROM donor_profiles WHERE user_id=%s", (uid,), one=True):
        return redirect(url_for("donor.requests"))
    f = form("age", "gender", "blood_group", "area")
    if request.method == "POST":
        errors = []
        if not f["age"].isdigit() or not config.MIN_DONOR_AGE <= int(f["age"]) <= config.MAX_DONOR_AGE:
            errors.append(f"Donor age must be between {config.MIN_DONOR_AGE} and {config.MAX_DONOR_AGE}.")
        if f["blood_group"] not in config.BLOOD_GROUPS:
            errors.append("Choose your blood group.")
        if f["gender"] not in ("Male", "Female", "Other"):
            errors.append("Choose your gender.")
        if not request.form.get("consent"):
            errors.append("Consent to share your contact details with people in need is required.")
        if errors:
            flash_all(errors)
        else:
            query("INSERT INTO donor_profiles (user_id, age, gender, blood_group, area, availability) VALUES (%s,%s,%s,%s,%s,1)",
                  (uid, int(f["age"]), f["gender"], f["blood_group"], f["area"] or None), commit=True)
            query("UPDATE users SET role='donor' WHERE user_id=%s", (uid,), commit=True)
            session["role"] = "donor"
            flash("You are now a donor too. Thank you!", "success")
            return redirect(url_for("donor.requests"))
    return render_template("donor/join.html", f=f)


def _matching_requests(p, limit=None):
    ph = ",".join(["%s"] * len(can_donate_to(p["blood_group"])))
    sql = ("SELECT r.*, (SELECT COUNT(*) FROM request_responses x WHERE x.request_id=r.request_id) AS offers, "
           "(SELECT COUNT(*) FROM request_responses y WHERE y.request_id=r.request_id AND y.donor_id=%s) AS mine "
           f"FROM blood_requests r WHERE r.status IN ('Pending','In Progress') AND r.needed_by >= %s "
           f"AND r.blood_group IN ({ph}) AND (r.requester_id IS NULL OR r.requester_id<>%s) "
           "AND r.request_id NOT IN (SELECT i.request_id FROM request_ignores i WHERE i.user_id=%s) ")
    params = [p["user_id"], date.today()] + can_donate_to(p["blood_group"]) + [p["user_id"], p["user_id"]]
    rows = query(sql + "ORDER BY (r.city LIKE %s) DESC, "
                 "(CASE r.urgency WHEN 'Critical' THEN 0 WHEN 'Urgent' THEN 1 ELSE 2 END), r.needed_by "
                 + (f"LIMIT {int(limit)}" if limit else ""), params + [f"%{p['city']}%"])
    for r in rows:
        r["nearby"] = p["city"].lower() in r["city"].lower() or r["city"].lower() in p["city"].lower()
    return rows


@bp.route("/dashboard")
@donor_required
def dashboard():
    p = _profile(session["user_id"])
    ok, reason = donor_can_donate(p)
    stats = query("SELECT COUNT(*) AS n, COALESCE(SUM(units),0) AS units FROM donations WHERE donor_id=%s",
                  (p["user_id"],), one=True)
    offers = query("SELECT COUNT(*) AS n FROM request_responses WHERE donor_id=%s", (p["user_id"],), one=True)["n"]
    return render_template("donor/dashboard.html", p=p, ok=ok, reason=reason, stats=stats, offers=offers,
                           requests=_matching_requests(p, 4), next_date=(eligible_on(p["last_donation"]) if eligible_on(p["last_donation"]) and eligible_on(p["last_donation"]) > date.today() else None),
                           lives=stats["units"] * 3)


@bp.route("/requests")
@donor_required
def requests():
    p = _profile(session["user_id"])
    ok, reason = donor_can_donate(p)
    return render_template("donor/requests.html", p=p, ok=ok, reason=reason, requests=_matching_requests(p))


@bp.route("/respond/<int:rid>", methods=["POST"])
@donor_required
def respond(rid):
    p = _profile(session["user_id"])
    ok, reason = donor_can_donate(p)
    if not ok:
        flash(reason, "error")
        return redirect(url_for("donor.requests"))
    r = query("SELECT * FROM blood_requests WHERE request_id=%s", (rid,), one=True)
    if not r or r["status"] not in config.OPEN_STATUSES or r["needed_by"] < date.today():
        flash("This request is no longer open.", "error")
        return redirect(url_for("donor.requests"))
    if p["blood_group"] not in compatible_donor_groups(r["blood_group"]):
        flash("Your blood group is not compatible with this request.", "error")
        return redirect(url_for("donor.requests"))
    if query("SELECT 1 FROM request_responses WHERE request_id=%s AND donor_id=%s", (rid, p["user_id"]), one=True):
        flash("You have already offered to help with this request.", "info")
        return redirect(url_for("donor.requests"))
    msg = request.form.get("message", "").strip()[:300] or None
    transaction([
        ("INSERT INTO request_responses (request_id, donor_id, message, created_at) VALUES (%s,%s,%s,%s)",
         (rid, p["user_id"], msg, datetime.now())),
        ("UPDATE blood_requests SET status='In Progress' WHERE request_id=%s AND status='Pending'", (rid,)),
    ])
    notify_requester(rid, f"Approved: {p['full_name']} accepted your request",
                     f"{p['full_name']} ({p['blood_group']}) will donate. Call {p['phone']}.")
    flash("Thank you! The requester can now see your contact details and will call you.", "success")
    return redirect(url_for("donor.history"))


@bp.route("/ignore/<int:rid>", methods=["POST"])
@donor_required
def ignore(rid):
    """Hide a request from my list (I cannot / do not want to help with it)."""
    uid = session["user_id"]
    if query("SELECT 1 FROM blood_requests WHERE request_id=%s", (rid,), one=True) and \
            not query("SELECT 1 FROM request_ignores WHERE user_id=%s AND request_id=%s", (uid, rid), one=True):
        query("INSERT INTO request_ignores (user_id, request_id, created_at) VALUES (%s,%s,%s)",
              (uid, rid, datetime.now()), commit=True)
    flash("Request ignored. It will not be shown to you again.", "success")
    return redirect(request.referrer or url_for("donor.requests"))


@bp.route("/withdraw/<int:rid>", methods=["POST"])
@donor_required
def withdraw(rid):
    if query("SELECT 1 FROM donations WHERE request_id=%s AND donor_id=%s", (rid, session["user_id"]), one=True):
        flash("Your donation for this request is already recorded.", "info")
        return redirect(url_for("donor.history"))
    query("DELETE FROM request_responses WHERE request_id=%s AND donor_id=%s", (rid, session["user_id"]), commit=True)
    flash("Your offer was withdrawn.", "success")
    return redirect(url_for("donor.history"))


@bp.route("/availability", methods=["POST"])
@donor_required
def toggle_availability():
    p = _profile(session["user_id"])
    new = 0 if p["availability"] else 1
    query("UPDATE donor_profiles SET availability=%s WHERE user_id=%s", (new, p["user_id"]), commit=True)
    flash("You are now visible to people searching for donors." if new else
          "You are now hidden from donor searches.", "success")
    return redirect(request.referrer or url_for("member.home"))


@bp.route("/history")
@donor_required
def history():
    uid = session["user_id"]
    donations = query("SELECT d.*, h.org_name, x.place, x.cert_issued_at FROM donations d "
                      "LEFT JOIN hospital_profiles h ON h.user_id=d.hospital_id "
                      "LEFT JOIN donation_details x ON x.donation_id=d.donation_id WHERE d.donor_id=%s ORDER BY d.donated_on DESC", (uid,))
    offers = query("SELECT x.created_at AS offered_at, r.* FROM request_responses x "
                   "JOIN blood_requests r ON r.request_id=x.request_id WHERE x.donor_id=%s "
                   "ORDER BY x.created_at DESC", (uid,))
    return render_template("donor/history.html", donations=donations, offers=offers)


@bp.route("/profile", methods=["GET", "POST"])
@donor_required
def profile():
    p = _profile(session["user_id"])
    if request.method == "POST":
        f = form("full_name", "phone", "city", "area", "age", "gender", "blood_group")
        errors = validate_account({**f, "email": p["email"]}, check_email=False)
        if not f["age"].isdigit() or not config.MIN_DONOR_AGE <= int(f["age"]) <= config.MAX_DONOR_AGE:
            errors.append(f"Age must be between {config.MIN_DONOR_AGE} and {config.MAX_DONOR_AGE}.")
        if f["blood_group"] not in config.BLOOD_GROUPS:
            errors.append("Choose your blood group.")
        if f["gender"] not in ("Male", "Female", "Other"):
            errors.append("Choose your gender.")
        if errors:
            flash_all(errors)
            return render_template("donor/profile.html", p={**p, **f})
        query("UPDATE users SET full_name=%s, phone=%s, city=%s WHERE user_id=%s",
              (f["full_name"], f["phone"], f["city"], p["user_id"]), commit=True)
        query("UPDATE donor_profiles SET age=%s, gender=%s, blood_group=%s, area=%s WHERE user_id=%s",
              (int(f["age"]), f["gender"], f["blood_group"], f["area"] or None, p["user_id"]), commit=True)
        session["name"] = f["full_name"]
        flash("Profile updated.", "success")
        return redirect(url_for("donor.profile"))
    return render_template("donor/profile.html", p=p)
