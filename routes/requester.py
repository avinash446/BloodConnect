"""Requester (patient / family) portal: post blood requests and see donors who offered to help."""
from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort

import config
from database import query, create_user
from routes._auth import role_login
from routes.verify import begin_verification
from notify import notify_new_request
from werkzeug.security import generate_password_hash
from utils import (login_required, form, validate_account, validate_password, flash_all,
                   start_session, PHONE_RE)

bp = Blueprint("requester", __name__, url_prefix="/requester")


@bp.route("/login", methods=["GET", "POST"])
def login():
    return role_login("requester", "requester/login.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    f = form("full_name", "email", "phone", "city")
    if request.method == "POST":
        errors = validate_account(f)
        errors += validate_password(request.form.get("password", ""), request.form.get("confirm", ""))
        if not request.form.get("terms"):
            errors.append("Please accept the terms to continue.")
        if errors:
            flash_all(errors)
            return render_template("requester/register.html", f=f)
        resp = begin_verification("requester", f, generate_password_hash(request.form["password"]))
        if resp:
            return resp
        return render_template("requester/register.html", f=f)
    return render_template("requester/register.html", f=f)


@bp.route("/dashboard")
@login_required("requester")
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
@login_required("requester")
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
                                              "needed_by": date.fromisoformat(f["needed_by"])}, request.url_root)
        except Exception as e:            # an alert problem must never lose the request itself
            print("NOTIFY FAILED:", repr(e), flush=True)
            nd = nb = 0
        flash(f"Request posted. {nd} matching donor(s) and {nb} hospital / blood bank(s) in {f['city']} were alerted.", "success")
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
@login_required("requester")
def detail(rid):
    r = _own_request(rid)
    offers = query("SELECT x.message, x.created_at, u.full_name, u.phone, u.city, d.blood_group, d.area "
                   "FROM request_responses x JOIN users u ON u.user_id=x.donor_id "
                   "JOIN donor_profiles d ON d.user_id=u.user_id WHERE x.request_id=%s "
                   "ORDER BY x.created_at", (rid,))
    return render_template("requester/detail.html", r=r, offers=offers)


@bp.route("/request/<int:rid>/status", methods=["POST"])
@login_required("requester")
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
@login_required("requester")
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
