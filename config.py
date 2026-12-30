"""Central configuration. Every value can be overridden with an environment variable."""
import os

SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret-key-before-deploying")

# "mysql" (default, used for the project) or "sqlite" (zero-setup, handy for quick demos / testing)
DB_ENGINE = os.getenv("DB_ENGINE", "mysql").lower()
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))          # TiDB Cloud uses 4000
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "bloodconnect")
DB_SSL = os.getenv("DB_SSL", "0") == "1"                # set 1 for TiDB Cloud / Aiven (they require TLS)
DB_SSL_CA = os.getenv("DB_SSL_CA", "")                  # optional path to CA file
SQLITE_PATH = os.getenv("SQLITE_PATH", os.path.join(os.path.dirname(__file__), "bloodconnect.db"))

# Render sets RENDER=true automatically. Its free file system is wiped on every restart/redeploy,
# so SQLite / localhost DB there means registered data is LOST. We block that unless you opt in.
# Cloud Run (Firebase) sets K_SERVICE; its disk is temporary too, so the same guard applies.
ON_RENDER = bool(os.getenv("RENDER") or os.getenv("K_SERVICE"))
ALLOW_EPHEMERAL_DB = os.getenv("ALLOW_EPHEMERAL_DB", "0") == "1"   # only for throw-away demos

APP_NAME = "BloodConnect"

# Business rules
BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
DONATION_GAP_DAYS = 90          # minimum days between two donations
MIN_DONOR_AGE, MAX_DONOR_AGE = 18, 65
URGENCY_LEVELS = ["Normal", "Urgent", "Critical"]
REQUEST_STATUSES = ["Pending", "In Progress", "Fulfilled", "Closed"]
OPEN_STATUSES = ("Pending", "In Progress")
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 5


# ---- Admin account is (re)created automatically on every start from these two variables,
# ---- so it can never be lost (no shell / command line needed on Render free plan).
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
ADMIN_NAME = os.getenv("ADMIN_NAME", "Administrator")

# ---- Email (OTP verification + request alerts)
# Render free plan blocks SMTP ports, so we use Brevo's HTTPS API (free: 300 mails/day).
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "")
MAIL_FROM = os.getenv("MAIL_FROM", "")                  # a sender email verified in Brevo
MAIL_FROM_NAME = os.getenv("MAIL_FROM_NAME", "BloodConnect")
# Optional plain SMTP (works on your laptop / paid hosting, NOT on Render free)
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
# Local testing only: print OTP in the console instead of emailing it
EMAIL_DEV = os.getenv("EMAIL_DEV", "0") == "1"

OTP_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 45
MAX_ALERT_DONORS = 60           # at most this many donors are e-mailed per blood request
