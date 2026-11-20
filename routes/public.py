"""Pages anyone can open: home, availability, donor search, login/register pickers, logout."""
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import check_password_hash, generate_password_hash

import config
from database import query
from utils import (compatible_donor_groups, login_required, validate_password, mask_name,
                   ROLE_HOME, flash_all)

bp = Blueprint("public", __name__)


@bp.route("/")
def index():
    stats = {
        "donors": query("SELECT COUNT(*) AS n FROM users WHERE role='donor' AND status='active'", one=True)["n"],
        "hospitals": query("SELECT COUNT(*) AS n FROM users WHERE role='hospital' AND status='active'", one=True)["n"],
        "fulfilled": query("SELECT COUNT(*) AS n FROM blood_requests WHERE status='Fulfilled'", one=True)["n"],
        "donations": query("SELECT COUNT(*) AS n FROM donations", one=True)["n"],
    }
    urgent = query(
        "SELECT blood_group, hospital_name, city, units_required, urgency, needed_by FROM blood_requests "
        "WHERE status IN ('Pending','In Progress') AND urgency IN ('Urgent','Critical') "
        "ORDER BY needed_by, request_id DESC LIMIT 4")
    return render_template("public/index.html", stats=stats, urgent=urgent)


@bp.route("/login")
def choose_login():
    return render_template("public/choose_role.html", mode="login")


@bp.route("/register")
def choose_register():
    return render_template("public/choose_role.html", mode="register")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("public.index"))


@bp.route("/availability")
def availability():
    """Public blood-stock overview across all approved hospitals / blood banks."""
    city = request.args.get("city", "").strip()
    sql = ("SELECT u.user_id, h.org_name, h.org_type, u.city, u.phone, h.address FROM users u "
           "JOIN hospital_profiles h ON h.user_id=u.user_id WHERE u.status='active'")
    params = []
    if city:
        sql += " AND u.city LIKE %s"
        params.append(f"%{city}%")
    orgs = query(sql + " ORDER BY u.city, h.org_name", params)
    stock = {}
    for r in query("SELECT hospital_id, blood_group, units FROM blood_stock"):
        stock.setdefault(r["hospital_id"], {})[r["blood_group"]] = r["units"]
    totals = {g: sum(stock.get(o["user_id"], {}).get(g, 0) for o in orgs) for g in config.BLOOD_GROUPS}
    return render_template("public/availability.html", orgs=orgs, stock=stock, totals=totals, city=city)


@bp.route("/find-donors")
def find_donors():
    """Donor search. Visitors see masked names; logged-in requesters / hospitals / admins see contacts."""
    bg = request.args.get("blood_group", "")
    city = request.args.get("city", "").strip()
    exact = request.args.get("exact") == "1"
    donors, searched = [], False
    if bg:
        searched = True
        if bg not in config.BLOOD_GROUPS:
            flash("Choose a valid blood group.", "error")
        else:
            groups = [bg] if exact else compatible_donor_groups(bg)
            ph = ",".join(["%s"] * len(groups))
            sql = ("SELECT u.full_name, u.phone, u.city, d.area, d.blood_group, d.last_donation "
                   "FROM users u JOIN donor_profiles d ON d.user_id=u.user_id "
                   f"WHERE u.status='active' AND d.availability=1 AND d.blood_group IN ({ph})")
            params = list(groups)
            if city:
                sql += " AND (u.city LIKE %s OR d.area LIKE %s)"
                params += [f"%{city}%", f"%{city}%"]
            donors = query(sql + " ORDER BY (d.blood_group=%s) DESC, u.full_name LIMIT 100", params + [bg])
            from utils import eligible_on
            from datetime import date
            donors = [d for d in donors if not (eligible_on(d["last_donation"]) and eligible_on(d["last_donation"]) > date.today())]
            can_see = session.get("role") in ("requester", "hospital", "admin")
            for d in donors:
                d["display_name"] = d["full_name"] if can_see else mask_name(d["full_name"])
    can_see = session.get("role") in ("requester", "hospital", "admin")
    return render_template("public/find_donors.html", donors=donors, bg=bg, city=city, exact=exact,
                           searched=searched, can_see=can_see)


@bp.route("/account/password", methods=["POST"])
@login_required("donor", "requester", "hospital", "admin")
def change_password():
    uid = session["user_id"]
    user = query("SELECT * FROM users WHERE user_id=%s", (uid,), one=True)
    cur, new, conf = (request.form.get(k, "") for k in ("current", "new", "confirm"))
    errors = validate_password(new, conf)
    if not check_password_hash(user["password_hash"], cur):
        errors.insert(0, "Current password is incorrect.")
    if errors:
        flash_all(errors)
    else:
        query("UPDATE users SET password_hash=%s WHERE user_id=%s",
              (generate_password_hash(new), uid), commit=True)
        flash("Password changed successfully.", "success")
    target = {"donor": "donor.profile", "requester": "requester.profile",
              "hospital": "hospital.profile", "admin": "admin.dashboard"}[session["role"]]
    return redirect(url_for(target))
