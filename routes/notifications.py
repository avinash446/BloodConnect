"""In-app notification list (the bell in the sidebar)."""
from flask import Blueprint, render_template, session, jsonify

from database import query
from utils import login_required

bp = Blueprint("notifications", __name__, url_prefix="/notifications")


@bp.route("/")
@login_required("donor", "requester", "hospital")
def index():
    uid = session["user_id"]
    items = query("SELECT * FROM notifications WHERE user_id=%s ORDER BY notification_id DESC LIMIT 50", (uid,))
    query("UPDATE notifications SET is_read=1 WHERE user_id=%s AND is_read=0", (uid,), commit=True)
    return render_template("notifications/list.html", items=items)


@bp.route("/poll")
@login_required("donor", "requester", "hospital")
def poll():
    """Tiny JSON feed used by the Android app to raise a phone notification for new alerts."""
    uid = session["user_id"]
    rows = query("SELECT notification_id, title, body, link FROM notifications "
                 "WHERE user_id=%s AND is_read=0 ORDER BY notification_id DESC LIMIT 10", (uid,))
    resp = jsonify(items=rows)
    resp.headers["Cache-Control"] = "no-store"
    return resp
