"""Shared helpers: validation, CSRF, role-based access, blood compatibility."""
import re
import secrets
from datetime import date, datetime, timedelta
from functools import wraps
from urllib.parse import urlparse

from flask import session, request, redirect, url_for, flash, abort

import config
from database import query

PHONE_RE = re.compile(r"^[6-9]\d{9}$")           # 10-digit Indian mobile number
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# "donor" and "requester" are ONE kind of account (a member): every member can request blood AND donate.
MEMBER_ROLES = ("donor", "requester")

ROLE_HOME = {
    "donor": "member.home",
    "requester": "member.home",
    "hospital": "hospital.dashboard",
    "admin": "admin.dashboard",
}

# Which donor blood groups can give to a patient of the key group
CAN_RECEIVE_FROM = {
    "A+": ["A+", "A-", "O+", "O-"],
    "A-": ["A-", "O-"],
    "B+": ["B+", "B-", "O+", "O-"],
    "B-": ["B-", "O-"],
    "AB+": ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"],
    "AB-": ["A-", "B-", "AB-", "O-"],
    "O+": ["O+", "O-"],
    "O-": ["O-"],
}


def compatible_donor_groups(patient_group):
    return CAN_RECEIVE_FROM.get(patient_group, [])


def can_donate_to(donor_group):
    return [p for p, donors in CAN_RECEIVE_FROM.items() if donor_group in donors]


# ---------------------------------------------------------------- CSRF
def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        if not sent or not secrets.compare_digest(sent, session.get("_csrf", "")):
            abort(400, "Your session expired. Please go back, refresh the page and try again.")


# ---------------------------------------------------------------- Auth
def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return query("SELECT * FROM users WHERE user_id=%s", (uid,), one=True)


def login_required(*roles):
    """Allow only logged-in users with one of the given roles."""
    def deco(f):
        @wraps(f)
        def wrapper(*a, **kw):
            if not session.get("user_id"):
                flash("Please log in to continue.", "info")
                login_ep = f"{roles[0]}.login" if len(roles) == 1 else "public.choose_login"
                nxt = request.full_path.rstrip("?") if request.method == "GET" else None
                return redirect(url_for(login_ep, next=nxt) if nxt else url_for(login_ep))
            if roles and session.get("role") not in roles:
                abort(403)
            user = current_user()
            if not user or user["status"] == "blocked":
                session.clear()
                flash("Your account is not active.", "error")
                return redirect(url_for("public.choose_login"))
            return f(*a, **kw)
        return wrapper
    return deco


def donor_profile_of(uid):
    return query("SELECT * FROM donor_profiles WHERE user_id=%s", (uid,), one=True)


def donor_required(f):
    """Members only, and they must have a donor profile. Others are sent to the 'become a donor' page."""
    base = login_required(*MEMBER_ROLES)

    @wraps(f)
    def wrapper(*a, **kw):
        if session.get("user_id") and session.get("role") in MEMBER_ROLES and not donor_profile_of(session["user_id"]):
            flash("Add your donor details to start donating. It takes a minute.", "info")
            return redirect(url_for("donor.join"))
        return f(*a, **kw)
    return base(wrapper)


def start_session(user):
    session.clear()
    session.permanent = True
    session["user_id"] = user["user_id"]
    session["role"] = user["role"]
    session["name"] = user["full_name"]
    query("UPDATE users SET last_login=%s WHERE user_id=%s",
          (datetime.now(), user["user_id"]), commit=True)


# Simple in-memory brute-force protection (fine for a single-process app)
_failed = {}


def _key(email):
    return f"{request.remote_addr}|{email.lower()}"


def is_locked(email):
    rec = _failed.get(_key(email))
    return bool(rec and rec[0] >= config.MAX_LOGIN_ATTEMPTS and rec[1] > datetime.now())


def register_failure(email):
    n = _failed.get(_key(email), (0, None))[0] + 1
    _failed[_key(email)] = (n, datetime.now() + timedelta(minutes=config.LOCKOUT_MINUTES))


def clear_failures(email):
    _failed.pop(_key(email), None)


def safe_next(default):
    nxt = request.args.get("next") or request.form.get("next") or ""
    p = urlparse(nxt)
    return nxt if nxt.startswith("/") and not nxt.startswith("//") and not p.netloc else default


# ---------------------------------------------------------------- Validation
def form(*names):
    return {k: request.form.get(k, "").strip() for k in names}


def validate_password(pw, confirm=None):
    errors = []
    if len(pw) < 8:
        errors.append("Password must be at least 8 characters.")
    elif not (re.search(r"[A-Za-z]", pw) and re.search(r"\d", pw)):
        errors.append("Password must contain both letters and numbers.")
    if confirm is not None and pw != confirm:
        errors.append("Passwords do not match.")
    return errors


def validate_account(f, check_email=True, exclude_id=None):
    """Common checks for name / email / phone / city."""
    errors = []
    if len(f["full_name"]) < 2:
        errors.append("Enter your full name.")
    if check_email:
        if not EMAIL_RE.match(f["email"]):
            errors.append("Enter a valid email address.")
        else:
            row = query("SELECT user_id FROM users WHERE email=%s", (f["email"].lower(),), one=True)
            if row and row["user_id"] != exclude_id:
                errors.append("This email is already registered. Please log in instead.")
    if not PHONE_RE.match(f["phone"]):
        errors.append("Enter a valid 10-digit mobile number.")
    if len(f["city"]) < 2:
        errors.append("Enter your city.")
    return errors


def flash_all(errors):
    for e in errors:
        flash(e, "error")


def eligible_on(last_donation):
    if not last_donation:
        return None
    return last_donation + timedelta(days=config.DONATION_GAP_DAYS)


def donor_can_donate(profile):
    """Returns (ok, reason)."""
    if not profile["availability"]:
        return False, "You are marked as unavailable. Switch to available to respond."
    nxt = eligible_on(profile["last_donation"])
    if nxt and nxt > date.today():
        return False, f"You can donate again from {nxt.strftime('%d %b %Y')}."
    return True, ""


def donation_code(d):
    """Donation ID shown to people, e.g. BCD-2026-00012 (d = a donations row)."""
    return f"BCD-{d['donated_on'].year}-{d['donation_id']:05d}"


def mask_name(name):
    parts = name.split()
    return parts[0] + (f" {parts[1][0]}." if len(parts) > 1 else "")
