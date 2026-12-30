"""Administrator console: approvals, users, requests and platform statistics."""
from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort

import config
from database import query, transaction, create_user
from routes._auth import role_login
from notify import notify_requester
from utils import login_required, form, validate_account, validate_password, flash_all

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/login", methods=["GET", "POST"])
def login():
    return role_login("admin", "admin/login.html")


@bp.route("/")
@bp.route("/dashboard")
@login_required("admin")
def dashboard():
    count = lambda sql: query(sql, one=True)["n"]
    stats = {
        "donors": count("SELECT COUNT(*) AS n FROM donor_profiles"),
        "requesters": count("SELECT COUNT(*) AS n FROM users WHERE role IN ('donor','requester')"),
        "hospitals": count("SELECT COUNT(*) AS n FROM users WHERE role='hospital' AND status='active'"),
        "pending": count("SELECT COUNT(*) AS n FROM users WHERE role='hospital' AND status='pending'"),
        "donations_pending": count("SELECT COUNT(*) AS n FROM donations d LEFT JOIN donation_details x "
                                   "ON x.donation_id=d.donation_id WHERE x.cert_issued_at IS NULL"),
        "requests": count("SELECT COUNT(*) AS n FROM blood_requests"),
        "open": count("SELECT COUNT(*) AS n FROM blood_requests WHERE status IN ('Pending','In Progress')"),
        "fulfilled": count("SELECT COUNT(*) AS n FROM blood_requests WHERE status='Fulfilled'"),
        "units": count("SELECT COALESCE(SUM(units),0) AS n FROM blood_stock"),
    }
    by_group = {g: 0 for g in config.BLOOD_GROUPS}
    for r in query("SELECT blood_group, COUNT(*) AS n FROM donor_profiles GROUP BY blood_group"):
        by_group[r["blood_group"]] = r["n"]
    by_status = {s: 0 for s in config.REQUEST_STATUSES}
    for r in query("SELECT status, COUNT(*) AS n FROM blood_requests GROUP BY status"):
        by_status[r["status"]] = r["n"]
    pending = query("SELECT u.user_id, u.full_name, u.created_at, h.org_name, h.org_type, h.license_no, u.city "
                    "FROM users u JOIN hospital_profiles h ON h.user_id=u.user_id "
                    "WHERE u.status='pending' ORDER BY u.created_at")
    recent = query("SELECT user_id, full_name, role, city, status, created_at FROM users "
                   "WHERE role<>'admin' ORDER BY user_id DESC LIMIT 6")
    return render_template("admin/dashboard.html", stats=stats, by_group=by_group, by_status=by_status,
                           max_group=max(by_group.values()) or 1, pending=pending, recent=recent)


@bp.route("/users")
@login_required("admin")
def users():
    role = request.args.get("role", "")
    q = request.args.get("q", "").strip()
    sql = ("SELECT u.*, d.blood_group, h.org_name FROM users u "
           "LEFT JOIN donor_profiles d ON d.user_id=u.user_id "
           "LEFT JOIN hospital_profiles h ON h.user_id=u.user_id WHERE u.role<>'admin'")
    params = []
    if role in ("donor", "requester", "hospital"):
        sql += " AND u.role=%s"; params.append(role)
    if q:
        sql += " AND (u.full_name LIKE %s OR u.email LIKE %s OR u.phone LIKE %s OR u.city LIKE %s)"
        params += [f"%{q}%"] * 4
    rows = query(sql + " ORDER BY u.user_id DESC LIMIT 200", params)
    demo = query("SELECT COUNT(*) AS n FROM users WHERE role<>'admin' AND email LIKE %s", ("%@demo.in",), one=True)["n"]
    return render_template("admin/users.html", rows=rows, role_f=role, q=q, demo=demo)


def _backfill_requests(uid, city):
    """Newly approved hospital: give it an alert for every request that is still open in its city."""
    from notify import _near
    now = datetime.now()
    open_reqs = query("SELECT * FROM blood_requests WHERE status IN ('Pending','In Progress') AND needed_by >= %s",
                      (date.today(),))
    stmts = [("INSERT INTO notifications (user_id,title,body,link,is_read,created_at) VALUES (%s,%s,%s,%s,0,%s)",
              (uid, f"{r['urgency']}: {r['blood_group']} blood needed in {r['city']}",
               f"{r['units_required']} unit(s) of {r['blood_group']} needed at {r['hospital_name']}, {r['city']} "
               f"by {r['needed_by'].strftime('%d %b %Y')}.", "/hospital/requests", now))
             for r in open_reqs if _near(r["city"], city)]
    if stmts:
        try:
            transaction(stmts)
        except Exception as e:
            print("BACKFILL ERROR:", repr(e), flush=True)


@bp.route("/users/<int:uid>/status", methods=["POST"])
@login_required("admin")
def set_user_status(uid):
    s = request.form.get("status")
    if s not in ("active", "blocked"):
        abort(400)
    u = query("SELECT * FROM users WHERE user_id=%s AND role<>'admin'", (uid,), one=True)
    if not u:
        abort(404)
    query("UPDATE users SET status=%s WHERE user_id=%s", (s, uid), commit=True)
    if u["status"] == "pending" and s == "active":
        _backfill_requests(uid, u["city"])
        flash(f"{u['full_name']}'s organisation is approved and can now log in.", "success")
    else:
        flash(f"{u['full_name']} is now {'active' if s == 'active' else 'blocked'}.", "success")
    return redirect(request.referrer or url_for("admin.users"))


def _delete_stmts(uid):
    return [
        ("DELETE FROM request_ignores WHERE user_id=%s OR request_id IN "
         "(SELECT request_id FROM (SELECT request_id FROM blood_requests WHERE requester_id=%s) t)", (uid, uid)),
        ("DELETE FROM request_responses WHERE donor_id=%s OR request_id IN "
         "(SELECT request_id FROM (SELECT request_id FROM blood_requests WHERE requester_id=%s) t)", (uid, uid)),
        ("DELETE FROM blood_requests WHERE requester_id=%s", (uid,)),
        ("UPDATE blood_requests SET fulfilled_by=NULL WHERE fulfilled_by=%s", (uid,)),
        ("DELETE FROM donations WHERE donor_id=%s", (uid,)),
        ("UPDATE donations SET hospital_id=NULL WHERE hospital_id=%s", (uid,)),
        ("DELETE FROM blood_stock WHERE hospital_id=%s", (uid,)),
        ("DELETE FROM notifications WHERE user_id=%s", (uid,)),
        ("DELETE FROM donor_profiles WHERE user_id=%s", (uid,)),
        ("DELETE FROM hospital_profiles WHERE user_id=%s", (uid,)),
        ("DELETE FROM users WHERE user_id=%s", (uid,)),
    ]


@bp.route("/users/<int:uid>/delete", methods=["POST"])
@login_required("admin")
def delete_user(uid):
    u = query("SELECT * FROM users WHERE user_id=%s AND role<>'admin'", (uid,), one=True)
    if not u:
        abort(404)
    transaction(_delete_stmts(uid))
    flash(f"{u['full_name']} was removed.", "success")
    return redirect(request.referrer or url_for("admin.users"))


@bp.route("/users/delete-demo", methods=["POST"])
@login_required("admin")
def delete_demo_users():
    """Remove every demo account created by seed_demo.py (email ends with @demo.in). Admins are never touched."""
    rows = query("SELECT user_id FROM users WHERE role<>'admin' AND email LIKE %s", ("%@demo.in",))
    for r in rows:
        transaction(_delete_stmts(r["user_id"]))
    flash(f"Removed {len(rows)} demo account(s).", "success")
    return redirect(url_for("admin.users"))


@bp.route("/requests")
@login_required("admin")
def requests():
    status = request.args.get("status", "")
    sql = ("SELECT r.*, u.full_name AS requester, "
           "(SELECT COUNT(*) FROM request_responses x WHERE x.request_id=r.request_id) AS offers "
           "FROM blood_requests r LEFT JOIN users u ON u.user_id=r.requester_id")
    params = []
    if status in config.REQUEST_STATUSES:
        sql += " WHERE r.status=%s"; params.append(status)
    rows = query(sql + " ORDER BY r.request_id DESC LIMIT 200", params)
    return render_template("admin/requests.html", rows=rows, status_f=status, statuses=config.REQUEST_STATUSES)


@bp.route("/requests/<int:rid>/status", methods=["POST"])
@login_required("admin")
def set_request_status(rid):
    s = request.form.get("status")
    if s not in config.REQUEST_STATUSES:
        abort(400)
    query("UPDATE blood_requests SET status=%s WHERE request_id=%s", (s, rid), commit=True)
    label = "Approved" if s == "In Progress" else s
    notify_requester(rid, f"{label}: your request #{rid}", f"The administrator changed the status to {label}.")
    flash("Request status updated.", "success")
    return redirect(request.referrer or url_for("admin.requests"))


@bp.route("/requests/<int:rid>/delete", methods=["POST"])
@login_required("admin")
def delete_request(rid):
    query("DELETE FROM request_ignores WHERE request_id=%s", (rid,), commit=True)
    query("DELETE FROM blood_requests WHERE request_id=%s", (rid,), commit=True)
    flash("Request removed.", "success")
    return redirect(url_for("admin.requests"))


# ------------------------------------------------------------ my profile
@bp.route("/profile", methods=["GET", "POST"])
@login_required("admin")
def profile():
    me = query("SELECT * FROM users WHERE user_id=%s", (session["user_id"],), one=True)
    if request.method == "POST":
        f = form("full_name", "phone", "city")
        errors = validate_account({**f, "email": me["email"]}, check_email=False)
        if f["phone"] == me["phone"]:      # untouched placeholder phone of the auto-created admin is fine
            errors = [e for e in errors if "mobile" not in e.lower() and "phone" not in e.lower()]
        if errors:
            flash_all(errors)
            return render_template("admin/profile.html", me={**me, **f})
        query("UPDATE users SET full_name=%s, phone=%s, city=%s WHERE user_id=%s",
              (f["full_name"], f["phone"], f["city"], me["user_id"]), commit=True)
        session["name"] = f["full_name"]
        flash("Profile updated.", "success")
        return redirect(url_for("admin.profile"))
    return render_template("admin/profile.html", me=me)


# ------------------------------------------------------------ manage administrators
@bp.route("/admins", methods=["GET", "POST"])
@login_required("admin")
def admins():
    f = form("full_name", "email", "phone", "city")
    if request.method == "POST":
        errors = validate_account(f)
        errors += validate_password(request.form.get("password", ""), request.form.get("confirm", ""))
        if errors:
            flash_all(errors)
        else:
            create_user("admin", f["full_name"], f["email"], f["phone"], request.form["password"], f["city"])
            flash(f"{f['full_name']} is now an administrator. Share the email and password with them privately.", "success")
            return redirect(url_for("admin.admins"))
    rows = query("SELECT user_id, full_name, email, phone, city, status, created_at, last_login "
                 "FROM users WHERE role='admin' ORDER BY user_id")
    return render_template("admin/admins.html", rows=rows, f=f, primary=config.ADMIN_EMAIL)


@bp.route("/admins/<int:uid>/remove", methods=["POST"])
@login_required("admin")
def remove_admin(uid):
    u = query("SELECT * FROM users WHERE user_id=%s AND role='admin'", (uid,), one=True)
    if not u:
        abort(404)
    if uid == session["user_id"]:
        flash("You cannot remove your own admin account.", "error")
    elif config.ADMIN_EMAIL and u["email"] == config.ADMIN_EMAIL:
        flash("The main admin (set in ADMIN_EMAIL) cannot be removed here.", "error")
    elif query("SELECT COUNT(*) AS n FROM users WHERE role='admin'", one=True)["n"] <= 1:
        flash("At least one administrator must remain.", "error")
    else:
        transaction([("DELETE FROM notifications WHERE user_id=%s", (uid,)),
                     ("DELETE FROM users WHERE user_id=%s", (uid,))])
        flash(f"{u['full_name']} is no longer an administrator.", "success")
    return redirect(url_for("admin.admins"))
