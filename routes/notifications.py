"""In-app notification list (the bell in the sidebar)."""
from flask import Blueprint, render_template, session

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
