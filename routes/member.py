"""Member home: one account that can both request blood and donate."""
from flask import Blueprint, render_template, session, redirect, url_for

import config
from database import query
from utils import MEMBER_ROLES, login_required, donor_can_donate, eligible_on, donation_code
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


STEPS = ["Donor offered", "Requester confirmed", "Admin approved", "Certificate sent"]


@bp.route("/donation-status")
@login_required(*MEMBER_ROLES)
def donation_status():
    """Where is each donation: confirmed by requester -> waiting for admin -> approved, certificate sent."""
    uid = session["user_id"]
    rows = query(
        "SELECT d.*, du.full_name AS donor_name, q.hospital_name, q.patient_name, q.requester_id, "
        "x.place, x.cert_issued_at, h.org_name, rr.created_at AS offered_at "
        "FROM donations d JOIN users du ON du.user_id=d.donor_id "
        "LEFT JOIN blood_requests q ON q.request_id=d.request_id "
        "LEFT JOIN donation_details x ON x.donation_id=d.donation_id "
        "LEFT JOIN hospital_profiles h ON h.user_id=d.hospital_id "
        "LEFT JOIN request_responses rr ON rr.request_id=d.request_id AND rr.donor_id=d.donor_id "
        "WHERE d.donor_id=%s OR q.requester_id=%s ORDER BY d.donation_id DESC", (uid, uid))
    for d in rows:
        d["code"] = donation_code(d)
        d["as_donor"] = d["donor_id"] == uid
        d["where"] = d["place"] or d["org_name"] or d["hospital_name"] or "Not recorded"
        d["approved"] = bool(d["cert_issued_at"])
        # 1 offered, 2 confirmed, 3 approved, 4 certificate sent (approval sends it at once)
        d["step"] = 4 if d["approved"] else 2
        d["when"] = [d["offered_at"] or d["created_at"], d["created_at"], d["cert_issued_at"], d["cert_issued_at"]]
    pending = sum(1 for d in rows if not d["approved"])
    return render_template("member/donation_status.html", rows=rows, steps=STEPS, pending=pending)


@bp.route("/profile")
@login_required(*MEMBER_ROLES)
def profile():
    if query("SELECT 1 FROM donor_profiles WHERE user_id=%s", (session["user_id"],), one=True):
        return redirect(url_for("donor.profile"))
    return redirect(url_for("requester.profile"))
