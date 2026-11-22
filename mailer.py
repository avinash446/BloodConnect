"""Sending e-mail.

Order of preference:
  1. Brevo HTTPS API   (BREVO_API_KEY + MAIL_FROM)  <- use this on Render free plan (SMTP ports are blocked there)
  2. Plain SMTP        (SMTP_HOST ...)              <- laptop / paid hosting
  3. EMAIL_DEV=1       prints the mail in the console (local testing only)
"""
import json
import smtplib
import ssl
import urllib.request
import urllib.error
from email.message import EmailMessage

import config


def is_configured():
    return bool((config.BREVO_API_KEY and config.MAIL_FROM) or config.SMTP_HOST or config.EMAIL_DEV)


def send_email(to, subject, text, html=None):
    """Returns True when the mail was handed over to the provider."""
    try:
        if config.BREVO_API_KEY and config.MAIL_FROM:
            body = {
                "sender": {"name": config.MAIL_FROM_NAME, "email": config.MAIL_FROM},
                "to": [{"email": to}],
                "subject": subject,
                "textContent": text,
            }
            if html:
                body["htmlContent"] = html
            req = urllib.request.Request(
                "https://api.brevo.com/v3/smtp/email", data=json.dumps(body).encode(),
                headers={"api-key": config.BREVO_API_KEY, "content-type": "application/json",
                         "accept": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=15) as r:
                return 200 <= r.status < 300
        if config.SMTP_HOST:
            msg = EmailMessage()
            msg["From"] = f"{config.MAIL_FROM_NAME} <{config.MAIL_FROM or config.SMTP_USER}>"
            msg["To"] = to
            msg["Subject"] = subject
            msg.set_content(text)
            if html:
                msg.add_alternative(html, subtype="html")
            with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as s:
                s.starttls(context=ssl.create_default_context())
                if config.SMTP_USER:
                    s.login(config.SMTP_USER, config.SMTP_PASSWORD)
                s.send_message(msg)
            return True
        if config.EMAIL_DEV:
            print(f"\n=== DEV EMAIL to {to} ===\n{subject}\n{text}\n=========================\n", flush=True)
            return True
    except urllib.error.HTTPError as e:
        print("MAIL ERROR (Brevo):", e.code, e.read()[:300], flush=True)
    except Exception as e:
        print("MAIL ERROR:", repr(e), flush=True)
    return False
