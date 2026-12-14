"""Donation certificates: the admin issues them, the donor can view and print their own."""
from datetime import datetime

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort

from database import query
from utils import login_required, donation_code

bp = Blueprint("certificates", __name__)

SQL = ("SELECT d.*, u.full_name, p.blood_group AS current_group, h.org_name, r.hospital_name, "
       "x.place, x.blood_group AS donated_group, x.cert_issued_at FROM donations d "
       "JOIN users u ON u.user_id=d.donor_id "
       "LEFT JOIN donor_profiles p ON p.user_id=d.donor_id "
       "LEFT JOIN hospital_profiles h ON h.user_id=d.hospital_id "
       "LEFT JOIN blood_requests r ON r.request_id=d.request_id "
       "LEFT JOIN donation_details x ON x.donation_id=d.donation_id")


def _fill(d):
    d["code"] = donation_code(d)
    d["where"] = d["place"] or d["org_name"] or d["hospital_name"] or "Not recorded"
    d["group"] = d["donated_group"] or d["current_group"] or "-"
    return d


def _one(did):
    d = query(SQL + " WHERE d.donation_id=%s", (did,), one=True)
    if not d:
        abort(404)
    return _fill(d)


@bp.route("/admin/certificates")
@login_required("admin")
def index():
    q = request.args.get("q", "").strip()
    show = request.args.get("show", "")
    rows = [_fill(d) for d in query(SQL + " ORDER BY d.donation_id DESC")]
    pending = sum(1 for d in rows if not d["cert_issued_at"])
    if show == "pending":
        rows = [d for d in rows if not d["cert_issued_at"]]
    if q:
        k = q.lower()
        rows = [d for d in rows if k in d["code"].lower() or k in d["full_name"].lower()]
    return render_template("admin/certificates.html", rows=rows[:200], q=q, show=show, pending=pending)


@bp.route("/admin/certificates/<int:did>/issue", methods=["POST"])
@login_required("admin")
def issue(did):
    d = _one(did)
    if not d["cert_issued_at"]:
        now = datetime.now()
        if d["place"] is None:        # donation recorded by a hospital: save the details now
            query("INSERT INTO donation_details (donation_id, place, blood_group, cert_issued_at) VALUES (%s,%s,%s,%s)",
                  (did, d["where"], d["group"], now), commit=True)
        else:
            query("UPDATE donation_details SET cert_issued_at=%s WHERE donation_id=%s", (now, did), commit=True)
        query("INSERT INTO notifications (user_id,title,body,link,is_read,created_at) VALUES (%s,%s,%s,%s,0,%s)",
              (d["donor_id"], "Donation approved: certificate sent to you",
               f"The admin approved donation {d['code']} and sent you your certificate. Open My donations to view or print it.",
               "/donor/history", now), commit=True)
        if d["request_id"]:
            from notify import notify_requester
            notify_requester(d["request_id"], f"Donation approved: {d['code']}",
                             f"The admin approved {d['full_name']}'s donation. A certificate was issued to the donor.")
        flash(f"Donation approved and certificate sent to {d['full_name']}.", "success")
    return redirect(url_for("certificates.view", did=did))


@bp.route("/certificate/<int:did>")
@login_required("admin", "donor", "requester")
def view(did):
    d = _one(did)
    if session["role"] != "admin" and d["donor_id"] != session["user_id"]:
        abort(404)
    if not d["cert_issued_at"]:
        abort(404)
    return render_template("certificate.html", d=d)
