"""Hospital / blood bank portal: manage blood stock, fulfil requests, record donations."""
from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort

import config
from database import query, create_user, transaction
from routes._auth import role_login
from notify import notify_requester
from routes.verify import begin_verification
from werkzeug.security import generate_password_hash
from utils import (login_required, form, validate_account, validate_password, flash_all, eligible_on)

bp = Blueprint("hospital", __name__, url_prefix="/hospital")
LOW_STOCK = 5


@bp.route("/login", methods=["GET", "POST"])
def login():
    return role_login("hospital", "hospital/login.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    f = form("org_name", "org_type", "license_no", "address", "full_name", "email", "phone", "city")
    if request.method == "POST":
        errors = validate_account(f)
        errors += validate_password(request.form.get("password", ""), request.form.get("confirm", ""))
        if len(f["org_name"]) < 3: errors.append("Enter the hospital / blood bank name.")
        if f["org_type"] not in ("Hospital", "Blood Bank"): errors.append("Choose the organisation type.")
        if len(f["license_no"]) < 4: errors.append("Enter a valid licence / registration number.")
        if len(f["address"]) < 5: errors.append("Enter the full address.")
        if errors:
            flash_all(errors)
            return render_template("hospital/register.html", f=f)
        resp = begin_verification("hospital", f, generate_password_hash(request.form["password"]),
                                  {k: f[k] for k in ("org_name", "org_type", "license_no", "address")})
        if resp:
            return resp
        return render_template("hospital/register.html", f=f)
    return render_template("hospital/register.html", f=f)


def _stock(hid):
    rows = query("SELECT blood_group, units FROM blood_stock WHERE hospital_id=%s", (hid,))
    d = {g: 0 for g in config.BLOOD_GROUPS}
    d.update({r["blood_group"]: r["units"] for r in rows})
    return d


def _set_stock(hid, group, units):
    now = datetime.now()
    if query("SELECT 1 FROM blood_stock WHERE hospital_id=%s AND blood_group=%s", (hid, group), one=True):
        return ("UPDATE blood_stock SET units=%s, updated_at=%s WHERE hospital_id=%s AND blood_group=%s",
                (units, now, hid, group))
    return ("INSERT INTO blood_stock (hospital_id, blood_group, units, updated_at) VALUES (%s,%s,%s,%s)",
            (hid, group, units, now))


@bp.route("/dashboard")
@login_required("hospital")
def dashboard():
    hid = session["user_id"]
    me = query("SELECT u.*, h.org_name, h.org_type FROM users u JOIN hospital_profiles h ON h.user_id=u.user_id "
               "WHERE u.user_id=%s", (hid,), one=True)
    stock = _stock(hid)
    from notify import _near   # same city matching as the alerts (Bangalore = Bengaluru)
    open_reqs = sum(1 for r in query("SELECT city FROM blood_requests WHERE status IN ('Pending','In Progress') "
                                     "AND needed_by >= %s AND request_id NOT IN "
                                     "(SELECT i.request_id FROM request_ignores i WHERE i.user_id=%s)",
                                     (date.today(), hid)) if _near(r["city"], me["city"]))
    recent = query("SELECT d.*, u.full_name FROM donations d JOIN users u ON u.user_id=d.donor_id "
                   "WHERE d.hospital_id=%s ORDER BY d.donation_id DESC LIMIT 5", (hid,))
    fulfilled = query("SELECT COUNT(*) AS n FROM blood_requests WHERE fulfilled_by=%s", (hid,), one=True)["n"]
    return render_template("hospital/dashboard.html", me=me, stock=stock, total=sum(stock.values()),
                           low=[g for g, u in stock.items() if u < LOW_STOCK], low_limit=LOW_STOCK,
                           open_reqs=open_reqs, recent=recent, fulfilled=fulfilled)


@bp.route("/stock", methods=["POST"])
@login_required("hospital")
def update_stock():
    hid = session["user_id"]
    stmts = []
    for g in config.BLOOD_GROUPS:
        raw = request.form.get(f"units_{g}", "").strip()
        if not raw.isdigit() or int(raw) > 9999:
            flash(f"Enter a valid number of units for {g}.", "error")
            return redirect(url_for("hospital.dashboard"))
        stmts.append(_set_stock(hid, g, int(raw)))
    transaction(stmts)
    flash("Blood stock updated. The public availability page now shows the new numbers.", "success")
    return redirect(url_for("hospital.dashboard"))


@bp.route("/requests")
@login_required("hospital")
def requests():
    hid = session["user_id"]
    bg = request.args.get("blood_group", "")
    city = request.args.get("city", "").strip()
    sql = ("SELECT r.*, (SELECT COUNT(*) FROM request_responses x WHERE x.request_id=r.request_id) AS offers "
           "FROM blood_requests r WHERE r.status IN ('Pending','In Progress') AND r.needed_by >= %s "
           "AND r.request_id NOT IN (SELECT i.request_id FROM request_ignores i WHERE i.user_id=%s)")
    params = [date.today(), hid]
    if bg in config.BLOOD_GROUPS:
        sql += " AND r.blood_group=%s"; params.append(bg)
    if city:
        sql += " AND r.city LIKE %s"; params.append(f"%{city}%")
    rows = query(sql + " ORDER BY (CASE r.urgency WHEN 'Critical' THEN 0 WHEN 'Urgent' THEN 1 ELSE 2 END), r.needed_by", params)
    return render_template("hospital/requests.html", reqs=rows, stock=_stock(hid), bg=bg, city=city)


@bp.route("/requests/<int:rid>/ignore", methods=["POST"])
@login_required("hospital")
def ignore(rid):
    hid = session["user_id"]
    if query("SELECT 1 FROM blood_requests WHERE request_id=%s", (rid,), one=True) and \
            not query("SELECT 1 FROM request_ignores WHERE user_id=%s AND request_id=%s", (hid, rid), one=True):
        query("INSERT INTO request_ignores (user_id, request_id, created_at) VALUES (%s,%s,%s)",
              (hid, rid, datetime.now()), commit=True)
    flash("Request ignored. It will not be shown to you again.", "success")
    return redirect(url_for("hospital.requests"))


@bp.route("/requests/<int:rid>/fulfil", methods=["POST"])
@login_required("hospital")
def fulfil(rid):
    hid = session["user_id"]
    r = query("SELECT * FROM blood_requests WHERE request_id=%s", (rid,), one=True)
    if not r or r["status"] not in config.OPEN_STATUSES:
        flash("This request is no longer open.", "error")
        return redirect(url_for("hospital.requests"))
    have = _stock(hid)[r["blood_group"]]
    if have < r["units_required"]:
        flash(f"Not enough {r['blood_group']} stock: you have {have}, the request needs {r['units_required']}.", "error")
        return redirect(url_for("hospital.requests"))
    transaction([
        ("UPDATE blood_stock SET units=units-%s, updated_at=%s WHERE hospital_id=%s AND blood_group=%s",
         (r["units_required"], datetime.now(), hid, r["blood_group"])),
        ("UPDATE blood_requests SET status='Fulfilled', fulfilled_by=%s WHERE request_id=%s", (hid, rid)),
    ])
    notify_requester(rid, "Fulfilled: blood issued for your request",
                     f"{session['name']} issued {r['units_required']} unit(s) of {r['blood_group']}.")
    flash(f"Request #{rid} fulfilled from your stock ({r['units_required']} unit(s) of {r['blood_group']} deducted).", "success")
    return redirect(url_for("hospital.requests"))


@bp.route("/requests/<int:rid>/accept", methods=["POST"])
@login_required("hospital")
def accept(rid):
    changed = query("UPDATE blood_requests SET status='In Progress' WHERE request_id=%s AND status='Pending'",
                    (rid,), commit=True)
    if not changed:
        flash("This request has already been approved or closed.", "info")
        return redirect(url_for("hospital.requests"))
    me = query("SELECT h.org_name, u.phone FROM users u JOIN hospital_profiles h ON h.user_id=u.user_id "
               "WHERE u.user_id=%s", (session["user_id"],), one=True)
    notify_requester(rid, f"Approved: {me['org_name']} accepted your request", f"Call {me['phone']} to arrange the blood.")
    flash(f"Request #{rid} approved. The requester has been told.", "success")
    return redirect(url_for("hospital.requests"))


@bp.route("/donations", methods=["GET", "POST"])
@login_required("hospital")
def donations():
    hid = session["user_id"]
    f = form("donor_ref", "units", "donated_on")
    if request.method == "POST":
        errors = []
        donor = None
        ref = f["donor_ref"].lower()
        if ref:
            donor = query("SELECT u.user_id, u.full_name, d.blood_group, d.last_donation FROM users u "
                          "JOIN donor_profiles d ON d.user_id=u.user_id "
                          "WHERE u.role IN ('donor','requester') AND (u.email=%s OR u.phone=%s)", (ref, ref), one=True)
        if not donor:
            errors.append("No donor found with that email or phone number.")
        if not f["units"].isdigit() or not 1 <= int(f["units"]) <= 3:
            errors.append("Units donated must be between 1 and 3.")
        try:
            when = date.fromisoformat(f["donated_on"])
            if when > date.today(): errors.append("Donation date cannot be in the future.")
        except ValueError:
            errors.append("Choose a valid donation date.")
            when = None
        if donor and when and donor["last_donation"]:
            nxt = eligible_on(donor["last_donation"])
            if when < nxt:
                errors.append(f"{donor['full_name']} donated on {donor['last_donation'].strftime('%d %b %Y')}; "
                              f"the next eligible date is {nxt.strftime('%d %b %Y')}.")
        if errors:
            flash_all(errors)
        else:
            units = int(f["units"])
            last = max(when, donor["last_donation"]) if donor["last_donation"] else when
            transaction([
                ("INSERT INTO donations (donor_id, hospital_id, units, donated_on, created_at) VALUES (%s,%s,%s,%s,%s)",
                 (donor["user_id"], hid, units, when, datetime.now())),
                ("UPDATE donor_profiles SET last_donation=%s WHERE user_id=%s", (last, donor["user_id"])),
                _set_stock(hid, donor["blood_group"], _stock(hid)[donor["blood_group"]] + units),
            ])
            flash(f"Donation recorded for {donor['full_name']} ({donor['blood_group']}). "
                  f"{units} unit(s) added to your stock.", "success")
            return redirect(url_for("hospital.donations"))
    rows = query("SELECT d.*, u.full_name, p.blood_group FROM donations d JOIN users u ON u.user_id=d.donor_id "
                 "JOIN donor_profiles p ON p.user_id=d.donor_id WHERE d.hospital_id=%s "
                 "ORDER BY d.donated_on DESC, d.donation_id DESC LIMIT 50", (hid,))
    return render_template("hospital/donations.html", rows=rows, f=f)


@bp.route("/profile", methods=["GET", "POST"])
@login_required("hospital")
def profile():
    me = query("SELECT u.*, h.org_name, h.org_type, h.license_no, h.address FROM users u "
               "JOIN hospital_profiles h ON h.user_id=u.user_id WHERE u.user_id=%s", (session["user_id"],), one=True)
    if request.method == "POST":
        f = form("full_name", "phone", "city", "org_name", "address")
        errors = validate_account({**f, "email": me["email"]}, check_email=False)
        if len(f["org_name"]) < 3: errors.append("Enter the organisation name.")
        if len(f["address"]) < 5: errors.append("Enter the full address.")
        if errors:
            flash_all(errors)
            return render_template("hospital/profile.html", me={**me, **f})
        query("UPDATE users SET full_name=%s, phone=%s, city=%s WHERE user_id=%s",
              (f["full_name"], f["phone"], f["city"], me["user_id"]), commit=True)
        query("UPDATE hospital_profiles SET org_name=%s, address=%s WHERE user_id=%s",
              (f["org_name"], f["address"], me["user_id"]), commit=True)
        session["name"] = f["full_name"]
        flash("Profile updated.", "success")
        return redirect(url_for("hospital.profile"))
    return render_template("hospital/profile.html", me=me)
