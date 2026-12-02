"""Change password (logged in) and Forgot password (e-mail code) - for every role."""
import hmac
import secrets
from datetime import datetime, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import check_password_hash, generate_password_hash

import config
import mailer
from database import query
from routes.verify import _hash, _mask
from utils import login_required, validate_password, flash_all, ROLE_HOME, EMAIL_RE

bp = Blueprint("account", __name__)

LOGIN_EP = {"donor": "public.choose_login", "requester": "public.choose_login", "hospital": "hospital.login", "admin": "admin.login"}


@bp.route("/account/change-password", methods=["GET", "POST"])
@login_required("donor", "requester", "hospital", "admin")
def change_password():
    if request.method == "POST":
        me = query("SELECT * FROM users WHERE user_id=%s", (session["user_id"],), one=True)
        cur, new = request.form.get("current", ""), request.form.get("password", "")
        errors = []
        if not check_password_hash(me["password_hash"], cur):
            errors.append("Current password is incorrect.")
        errors += validate_password(new, request.form.get("confirm", ""))
        if errors:
            flash_all(errors)
        else:
            query("UPDATE users SET password_hash=%s WHERE user_id=%s",
                  (generate_password_hash(new), me["user_id"]), commit=True)
            flash("Password changed.", "success")
            return redirect(url_for(ROLE_HOME[me["role"]]))
    return render_template("account/password.html")


# ------------------------------------------------------------ forgot password
@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        if not EMAIL_RE.match(email) or len(email) > 120:
            flash("Enter a valid email address.", "error")
            return render_template("account/forgot.html", email=email)
        if not mailer.is_configured():
            flash("E-mail service is not set up on this server, so password reset by email is unavailable. "
                  "Please contact the administrator.", "error")
            return render_template("account/forgot.html", email=email)
        user = query("SELECT user_id, full_name FROM users WHERE email=%s", (email,), one=True)
        row = query("SELECT last_sent FROM email_verifications WHERE email=%s", (email,), one=True)
        cooling = row and (datetime.now() - row["last_sent"]).total_seconds() < config.OTP_RESEND_SECONDS
        if user and not cooling:
            code = f"{secrets.randbelow(1000000):06d}"
            now = datetime.now()
            query("DELETE FROM email_verifications WHERE email=%s", (email,), commit=True)
            query("INSERT INTO email_verifications (email, code_hash, payload, attempts, expires_at, last_sent) "
                  "VALUES (%s,%s,%s,0,%s,%s)",
                  (email, _hash(email, code), '{"purpose":"reset"}', now + timedelta(minutes=config.OTP_MINUTES), now),
                  commit=True)
            mailer.send_email(email, f"BloodConnect password reset code: {code}",
                              f"Hello {user['full_name'].split()[0]},\n\nYour password reset code is:\n\n    {code}\n\n"
                              f"Valid for {config.OTP_MINUTES} minutes. If you did not ask for this, ignore this mail.\n\n- BloodConnect")
        # same answer whether or not the email exists (no account enumeration)
        session["reset_email"] = email
        flash("If that email is registered, a 6-digit code has been sent to it.", "info")
        return redirect(url_for("account.reset"))
    return render_template("account/forgot.html", email="")


@bp.route("/forgot/reset", methods=["GET", "POST"])
def reset():
    email = session.get("reset_email")
    if not email:
        return redirect(url_for("account.forgot"))
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        new = request.form.get("password", "")
        errors = validate_password(new, request.form.get("confirm", ""))
        row = query("SELECT * FROM email_verifications WHERE email=%s", (email,), one=True)
        if errors:
            flash_all(errors)
        elif not row or '"reset"' not in row["payload"] or row["expires_at"] < datetime.now() \
                or row["attempts"] >= config.OTP_MAX_ATTEMPTS:
            flash("The code is invalid or expired. Please request a new one.", "error")
            return redirect(url_for("account.forgot"))
        elif not hmac.compare_digest(_hash(email, code), row["code_hash"]):
            query("UPDATE email_verifications SET attempts=attempts+1 WHERE email=%s", (email,), commit=True)
            flash("Wrong code. Check your inbox (and spam folder).", "error")
        else:
            user = query("SELECT user_id, role FROM users WHERE email=%s", (email,), one=True)
            query("DELETE FROM email_verifications WHERE email=%s", (email,), commit=True)
            query("UPDATE users SET password_hash=%s WHERE user_id=%s",
                  (generate_password_hash(new), user["user_id"]), commit=True)
            session.pop("reset_email", None)
            flash("Password updated. Please log in with your new password.", "success")
            return redirect(url_for(LOGIN_EP[user["role"]]))
    return render_template("account/reset.html", email=_mask(email))
