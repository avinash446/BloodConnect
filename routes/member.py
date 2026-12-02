"""Member home: one account that can both request blood and donate."""
from flask import Blueprint, render_template, session, redirect, url_for

import config
from database import query
from utils import MEMBER_ROLES, login_required, donor_can_donate, eligible_on
from routes.donor import _profile, _matching_requests

bp = Blueprint("member", __name__, url_prefix="/member")


@bp.route("/home")
@login_required(*MEMBER_ROLES)
def home():
    uid = session["user_id"]
    reqs = query("SELECT r.*, (SELECT COUNT(*) FROM request_responses x WHERE x.request_id=r.request_id) AS offers "
                 "FROM blood_requests r WHERE r.requester_id=%s ORDER BY r.request_id DESC", (uid,))
    open_reqs = [r for r in reqs if r["status"] in config.OPEN_STATUSES]
    p = _profile(uid)
    ctx = dict(reqs=reqs[:3], open_count=len(open_reqs), total=len(reqs),
               offers=sum(r["offers"] for r in reqs), p=p)
    if p:
        from datetime import date
        ok, reason = donor_can_donate(p)
        stats = query("SELECT COUNT(*) AS n, COALESCE(SUM(units),0) AS units FROM donations WHERE donor_id=%s",
                      (uid,), one=True)
        nxt = eligible_on(p["last_donation"])
        ctx.update(ok=ok, reason=reason, stats=stats, lives=stats["units"] * 3,
                   requests=_matching_requests(p, 3), next_date=(nxt if nxt and nxt > date.today() else None))
    return render_template("member/home.html", **ctx)


@bp.route("/profile")
@login_required(*MEMBER_ROLES)
def profile():
    if query("SELECT 1 FROM donor_profiles WHERE user_id=%s", (session["user_id"],), one=True):
        return redirect(url_for("donor.profile"))
    return redirect(url_for("requester.profile"))
