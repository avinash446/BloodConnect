"""One login routine shared by the four role-specific login pages."""
from flask import render_template, request, redirect, url_for, flash
from werkzeug.security import check_password_hash

import config
from database import query
from utils import (start_session, is_locked, register_failure, clear_failures, safe_next, ROLE_HOME)


def role_login(role, template):
    roles = (role,) if isinstance(role, str) else tuple(role)
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if is_locked(email):
            flash(f"Too many failed attempts. Try again in {config.LOCKOUT_MINUTES} minutes.", "error")
            return render_template(template, email=email)
        ph = ",".join(["%s"] * len(roles))
        user = query(f"SELECT * FROM users WHERE email=%s AND role IN ({ph})", (email, *roles), one=True)
        if not user or not check_password_hash(user["password_hash"], password):
            register_failure(email)
            flash("Incorrect email or password.", "error")
            return render_template(template, email=email)
        if user["status"] == "blocked":
            flash("This account has been blocked. Please contact the administrator.", "error")
            return render_template(template, email=email)
        if user["status"] == "pending":
            flash("Your registration is waiting for admin approval. You can log in once it is approved.", "info")
            return render_template(template, email=email)
        clear_failures(email)
        start_session(user)
        flash(f"Welcome back, {user['full_name'].split()[0]}!", "success")
        return redirect(safe_next(url_for(ROLE_HOME[user["role"]])))
    return render_template(template, email="")
