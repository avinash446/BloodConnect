"""Central configuration. Every value can be overridden with an environment variable."""
import os

SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret-key-before-deploying")

# "mysql" (default, used for the project) or "sqlite" (zero-setup, handy for quick demos / testing)
DB_ENGINE = os.getenv("DB_ENGINE", "mysql").lower()
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "bloodconnect")
SQLITE_PATH = os.getenv("SQLITE_PATH", os.path.join(os.path.dirname(__file__), "bloodconnect.db"))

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
