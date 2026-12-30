"""BloodConnect - Blood Donor & Emergency Blood Availability Portal.

Run:  python app.py      (after `python database.py` has created the tables)
"""
from datetime import date, timedelta

import os
from flask import Flask, render_template, session, request, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix

import config
from utils import csrf_token, check_csrf, current_user, donation_code, ROLE_HOME


def create_app():
    app = Flask(__name__)
    app.secret_key = config.SECRET_KEY
    app.permanent_session_lifetime = timedelta(hours=8)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                      SESSION_COOKIE_SECURE=os.getenv("FORCE_HTTPS", "0") == "1",
                      # Firebase Hosting only forwards a cookie named __session to Cloud Run
                      SESSION_COOKIE_NAME="__session")
    # hosting platforms put a proxy in front of the app; trust its https / host headers
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # Old installs of the app registered a service worker; this one removes itself.
    @app.route("/sw.js")
    def service_worker():
        resp = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    from routes.public import bp as public_bp
    from routes.donor import bp as donor_bp
    from routes.requester import bp as requester_bp
    from routes.hospital import bp as hospital_bp
    from routes.admin import bp as admin_bp
    from routes.verify import bp as verify_bp
    from routes.notifications import bp as notif_bp
    from routes.account import bp as account_bp
    from routes.member import bp as member_bp
    from routes.certificates import bp as cert_bp
    for bp in (public_bp, donor_bp, requester_bp, hospital_bp, admin_bp, verify_bp, notif_bp, account_bp, member_bp, cert_bp):
        app.register_blueprint(bp)

    @app.after_request
    def no_shared_cache(resp):
        """Firebase's CDN must never cache a logged-in page and show it to somebody else."""
        if not request.path.startswith("/static") and "Cache-Control" not in resp.headers:
            resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.route("/live")
    def live():
        """Asked every few seconds by the browser, so status and notification changes show at once."""
        from notify import live_state
        if not session.get("user_id"):
            return {}, 401
        return live_state(session["user_id"], session.get("role"))

    @app.route("/health")
    def health():
        from database import health as db_health
        info = db_health()
        return info, (200 if info["db"] == "ok" and not info["problem"] else 503)

    @app.before_request
    def db_guard():
        """Never accept registrations while the database is mis-configured or down."""
        if request.endpoint in ("static", "service_worker", "health"):
            return None
        import database
        if database.config_problem():
            return render_template("public/error.html", code=503, title="Database not configured",
                message="The site owner must connect a permanent database (see DEPLOY_RENDER.md). "
                        "Registration is disabled so that no data is lost."), 503
        if not database.retry_bootstrap():
            return render_template("public/error.html", code=503, title="Temporarily unavailable",
                message="The database is not reachable right now. Please try again in a minute."), 503
        return None

    app.before_request(check_csrf)
    # globals (not only context) so imported macros can use them too
    app.jinja_env.globals.update(csrf_token=csrf_token, groups=config.BLOOD_GROUPS, donation_code=donation_code)

    @app.context_processor
    def inject():
        pending = unread = 0
        is_donor = False
        if session.get("role") == "admin":
            from database import query
            pending = query("SELECT COUNT(*) AS n FROM users WHERE status='pending'", one=True)["n"]
        elif session.get("user_id"):
            from database import query
            unread = query("SELECT COUNT(*) AS n FROM notifications WHERE user_id=%s AND is_read=0",
                           (session["user_id"],), one=True)["n"]
            if session.get("role") in ("donor", "requester"):
                is_donor = bool(query("SELECT 1 FROM donor_profiles WHERE user_id=%s", (session["user_id"],), one=True))
        from notify import live_state
        return dict(
            live_sig=live_state(session["user_id"], session.get("role"))["sig"] if session.get("user_id") else "",
            pending_count=pending, unread_count=unread, is_donor=is_donor,
            csrf_token=csrf_token, app_name=config.APP_NAME, groups=config.BLOOD_GROUPS,
            role=session.get("role"), user_name=session.get("name"),
            role_home=ROLE_HOME.get(session.get("role"), "public.index"),
            today=date.today(), year=date.today().year,
        )

    @app.after_request
    def security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        if request.endpoint == "static":
            resp.headers["Cache-Control"] = "public, max-age=86400"   # css / js / icons load once
        elif session.get("user_id"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.template_filter("dmy")
    def dmy(d):
        return d.strftime("%d %b %Y") if d else "—"

    @app.template_filter("ago")
    def ago(dt):
        if not dt:
            return "—"
        from datetime import datetime
        s = (datetime.now() - dt).total_seconds()
        if s < 60: return "just now"
        if s < 3600: return f"{int(s // 60)} min ago"
        if s < 86400: return f"{int(s // 3600)} h ago"
        if s < 86400 * 7: return f"{int(s // 86400)} d ago"
        return dt.strftime("%d %b %Y")

    for code, title, msg in [
        (400, "Request could not be processed", None),
        (403, "Access denied", "You do not have permission to open this page."),
        (404, "Page not found", "The page you are looking for does not exist or was moved."),
        (500, "Something went wrong", "An unexpected error occurred. Please try again in a moment."),
    ]:
        def handler(e, code=code, title=title, msg=msg):
            return render_template("public/error.html", code=code, title=title,
                                   message=msg or getattr(e, "description", "")), code
        app.register_error_handler(code, handler)

    return app


app = create_app()

# create tables + admin account on every start (data itself lives in the external database)
from database import bootstrap
bootstrap()

if __name__ == "__main__":
    # debug only on your own laptop; hosting uses wsgi.py (gunicorn / PythonAnywhere)
    app.run(debug=os.getenv("FLASK_DEBUG", "1") == "1")
