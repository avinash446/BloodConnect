"""E-mail verification (6-digit code) for every registration. The account is created ONLY after the code is typed,
so nobody can register with an e-mail address that is not theirs."""
import hmac
import json
import secrets
from datetime import datetime, timedelta
from hashlib import sha256

from flask import Blueprint, render_template, request, redirect, url_for, session, flash

import config
import mailer
from database import query, create_user, transaction
from utils import start_session

bp = Blueprint("verify", __name__)


def _hash(email, code):
    return hmac.new(config.SECRET_KEY.encode(), f"{email}|{code}".encode(), sha256).hexdigest()


def _mask(email):
    name, _, dom = email.partition("@")
    return name[:2] + "*" * max(len(name) - 2, 1) + "@" + dom


def _send_code(email, payload):
    code = f"{secrets.randbelow(1000000):06d}"
    now = datetime.now()
    query("DELETE FROM email_verifications WHERE email=%s", (email,), commit=True)
    query("INSERT INTO email_verifications (email, code_hash, payload, attempts, expires_at, last_sent) "
          "VALUES (%s,%s,%s,0,%s,%s)",
          (email, _hash(email, code), json.dumps(payload), now + timedelta(minutes=config.OTP_MINUTES), now),
          commit=True)
    ok = mailer.send_email(
        email, f"Your BloodConnect verification code: {code}",
        f"Hello {payload['full_name'].split()[0]},\n\nYour BloodConnect verification code is:\n\n    {code}\n\n"
        f"It is valid for {config.OTP_MINUTES} minutes. If you did not try to register, ignore this mail.\n\n- BloodConnect")
    if not ok:
        query("DELETE FROM email_verifications WHERE email=%s", (email,), commit=True)
    return ok


def begin_verification(role, f, password_hash, extra=None):
    """Called by the three register pages after the form passed validation. Returns a redirect or None."""
    email = f["email"].lower()
    payload = {"role": role, "full_name": f["full_name"], "email": email, "phone": f["phone"], "city": f["city"],
               "password_hash": password_hash, "extra": extra or {}}
    if not mailer.is_configured():
        flash("E-mail service is not set up on this server yet, so registration is temporarily unavailable.", "error")
        return None
    if not _send_code(email, payload):
        flash("We could not send the verification e-mail. Please check the address and try again.", "error")
        return None
    session["verify_email"] = email
    session["verify_role"] = role
    flash(f"We sent a 6-digit code to {_mask(email)}. Enter it below to finish registering.", "info")
    return redirect(url_for("verify.verify"))


def _finalize(p):
    """Create the real account from the verified payload."""
    if query("SELECT 1 FROM users WHERE email=%s", (p["email"],), one=True):
        return None
    status = "pending" if p["role"] == "hospital" else "active"
    uid = query("INSERT INTO users (role, full_name, email, phone, password_hash, city, status, created_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (p["role"], p["full_name"], p["email"], p["phone"], p["password_hash"], p["city"], status,
                 datetime.now()), commit=True)
    x = p["extra"]
    if p["role"] == "donor":
        query("INSERT INTO donor_profiles (user_id, age, gender, blood_group, area, availability) "
              "VALUES (%s,%s,%s,%s,%s,1)", (uid, int(x["age"]), x["gender"], x["blood_group"], x.get("area") or None),
              commit=True)
    elif p["role"] == "hospital":
        query("INSERT INTO hospital_profiles (user_id, org_name, org_type, license_no, address) VALUES (%s,%s,%s,%s,%s)",
              (uid, x["org_name"], x["org_type"], x["license_no"], x["address"]), commit=True)
    return uid


def _pending_row():
    email = session.get("verify_email")
    return query("SELECT * FROM email_verifications WHERE email=%s", (email,), one=True) if email else None


@bp.route("/verify", methods=["GET", "POST"])
def verify():
    row = _pending_row()
    role = session.get("verify_role", "donor")
    if not row:
        flash("Your verification session expired. Please register again.", "error")
        return redirect(url_for("public.choose_register"))
    email = row["email"]
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        if row["expires_at"] < datetime.now():
            query("DELETE FROM email_verifications WHERE email=%s", (email,), commit=True)
            flash("That code has expired. Please register again to get a new one.", "error")
            return redirect(url_for(f"{role}.register"))
        if row["attempts"] >= config.OTP_MAX_ATTEMPTS:
            query("DELETE FROM email_verifications WHERE email=%s", (email,), commit=True)
            flash("Too many wrong codes. Please register again.", "error")
            return redirect(url_for(f"{role}.register"))
        if not hmac.compare_digest(_hash(email, code), row["code_hash"]):
            query("UPDATE email_verifications SET attempts=attempts+1 WHERE email=%s", (email,), commit=True)
            flash("Wrong code. Check your inbox (and spam folder) and try again.", "error")
            return render_template("auth/verify.html", email=_mask(email), role=role)
        p = json.loads(row["payload"])
        query("DELETE FROM email_verifications WHERE email=%s", (email,), commit=True)
        uid = _finalize(p)
        session.pop("verify_email", None)
        session.pop("verify_role", None)
        if not uid:
            flash("This email is already registered. Please log in.", "info")
            return redirect(url_for(f"{p['role']}.login"))
        if p["role"] == "hospital":
            f = {**p["extra"], "email": p["email"]}
            return render_template("hospital/registered.html", f=f)
        start_session(query("SELECT * FROM users WHERE user_id=%s", (uid,), one=True))
        if p["role"] == "donor":
            flash("Email verified. Thank you for joining as a donor!", "success")
            return redirect(url_for("donor.dashboard"))
        flash("Email verified. You can now post a blood request.", "success")
        return redirect(url_for("requester.dashboard"))
    return render_template("auth/verify.html", email=_mask(email), role=role)


@bp.route("/verify/resend", methods=["POST"])
def resend():
    row = _pending_row()
    if not row:
        return redirect(url_for("public.choose_register"))
    wait = config.OTP_RESEND_SECONDS - (datetime.now() - row["last_sent"]).total_seconds()
    if wait > 0:
        flash(f"Please wait {int(wait) + 1} seconds before asking for a new code.", "error")
    elif _send_code(row["email"], json.loads(row["payload"])):
        flash("A new code has been sent.", "success")
    else:
        flash("Could not send the e-mail. Please register again.", "error")
        return redirect(url_for("public.choose_register"))
    return redirect(url_for("verify.verify"))
