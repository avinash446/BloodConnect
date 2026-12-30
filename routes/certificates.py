"""Donation certificates: the admin issues them, the donor can view and print their own."""
from datetime import datetime

import io

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort, send_file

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


@bp.route("/donor/certificates")
@login_required("donor", "requester")
def mine():
    """Donor: look up my own certificate by Donation ID and download it."""
    q = request.args.get("q", "").strip()
    rows = [_fill(d) for d in query(SQL + " WHERE d.donor_id=%s ORDER BY d.donation_id DESC", (session["user_id"],))]
    ready = [d for d in rows if d["cert_issued_at"]]
    waiting = len(rows) - len(ready)
    result = None
    if q:
        k = q.replace(" ", "").upper()
        result = next((d for d in rows if d["code"].upper() == k or k in (str(d["donation_id"]), f"{d['donation_id']:05d}")), None)
        if not result:
            flash("No donation of yours has that Donation ID. Check the ID (example: BCD-2026-00012).", "error")
    return render_template("donor/certificates.html", q=q, result=result, ready=ready, waiting=waiting)


@bp.route("/certificate/<int:did>/download")
@login_required("admin", "donor", "requester")
def download(did):
    d = _one(did)
    if session["role"] != "admin" and d["donor_id"] != session["user_id"]:
        abort(404)
    if not d["cert_issued_at"]:
        abort(404)
    buf = io.BytesIO()
    _pdf(buf, d)
    buf.seek(0)
    return send_file(buf, mimetype="application/pdf", as_attachment=True,
                     download_name=f"Certificate-{d['code']}.pdf")


def _pdf(buf, d):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.colors import HexColor
    from reportlab.pdfgen import canvas
    W, H = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle(f"Blood donation certificate {d['code']}")
    red, ink, grey, green = HexColor("#c0102f"), HexColor("#1c1b1f"), HexColor("#6b6b73"), HexColor("#1a7f37")
    c.setStrokeColor(red); c.setLineWidth(4); c.rect(24, 24, W - 48, H - 48)
    c.setLineWidth(1); c.rect(34, 34, W - 68, H - 68)
    # blood drop
    cx, top = W / 2, H - 80
    p = c.beginPath(); p.moveTo(cx, top); p.curveTo(cx + 22, top - 30, cx + 20, top - 52, cx, top - 52)
    p.curveTo(cx - 20, top - 52, cx - 22, top - 30, cx, top); c.setFillColor(red); c.drawPath(p, fill=1, stroke=0)
    c.setFillColor(red); c.setFont("Helvetica-Bold", 14); c.drawCentredString(cx, H - 160, "BloodConnect".upper())
    c.setFillColor(ink); c.setFont("Times-Bold", 34); c.drawCentredString(cx, H - 205, "Certificate of Blood Donation")
    c.setFont("Helvetica", 13); c.setFillColor(grey); c.drawCentredString(cx, H - 240, "This is to certify that")
    c.setFillColor(red); c.setFont("Times-BoldItalic", 38); c.drawCentredString(cx, H - 290, d["full_name"])
    c.setFillColor(ink); c.setFont("Helvetica", 14)
    units = f"{d['units']} unit{'s' if d['units'] > 1 else ''}"
    c.drawCentredString(cx, H - 330, f"donated {units} of {d['group']} blood")
    c.drawCentredString(cx, H - 352, f"at {d['where']}"[:90])
    c.drawCentredString(cx, H - 374, f"on {d['donated_on'].strftime('%d %b %Y')}.")
    c.setFillColor(grey); c.setFont("Helvetica-Oblique", 12); c.drawCentredString(cx, H - 408, "Thank you for helping to save lives.")
    y = 96
    c.setFillColor(ink); c.setFont("Helvetica", 10)
    c.drawString(80, y + 14, "Donation ID"); c.setFont("Helvetica-Bold", 13); c.drawString(80, y - 2, d["code"])
    c.setFont("Helvetica", 10); c.drawString(280, y + 14, "Issued on"); c.setFont("Helvetica-Bold", 13)
    c.drawString(280, y - 2, d["cert_issued_at"].strftime("%d %b %Y"))
    sx = W - 80
    c.setFillColor(green); c.setFont("Helvetica-BoldOblique", 20); c.drawRightString(sx, y + 6, "Admin Approved")
    c.setStrokeColor(ink); c.setLineWidth(1); c.line(sx - 190, y, sx, y)
    c.setFillColor(grey); c.setFont("Helvetica", 10); c.drawRightString(sx, y - 14, "Admin signature")
    c.showPage(); c.save()
