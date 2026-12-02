# BloodConnect – Blood Donor & Emergency Blood Availability Portal

Flask + MySQL + HTML/CSS/JS. A role-based web application where donors, patients/families,
hospitals/blood banks and administrators each get their own registration, login and dashboard.

> **Update:** donor and patient/family are now ONE account (`/register`, `/login`). Every member can request blood and donate; non-donors can tap "Become a donor" any time.

## User roles
| Role | Register | Login | What they can do |
|---|---|---|---|
| **Donor** | `/donor/register` | `/donor/login` | See requests compatible with their blood group, offer to donate, toggle availability, track donations and next eligible date (90-day rule), edit profile |
| **Patient / family** | `/requester/register` | `/requester/login` | Post blood requests (with urgency), see which donors offered (with phone), mark fulfilled/closed, search donors |
| **Hospital / blood bank** | `/hospital/register` (needs admin approval) | `/hospital/login` | Manage blood stock per group, fulfil requests from stock, record donations (updates stock + donor eligibility) |
| **Admin** | `ADMIN_EMAIL`/`ADMIN_PASSWORD` env vars (or `python database.py`); more admins from the Admins page | `/admin/login` | Approve hospitals, block/delete users, manage all requests, platform statistics |

Public pages: `/` home, `/availability` (live stock of all hospitals), `/find-donors` (contacts visible only to logged-in patients/hospitals).

## Setup (MySQL – the main database)
1. Install Python 3.10+ and MySQL, then `pip install -r requirements.txt`
2. Set the DB password (PowerShell: `$env:DB_PASSWORD="yourpass"` · Linux/Mac: `export DB_PASSWORD=yourpass`).
   Optional variables: `DB_HOST`, `DB_USER`, `DB_NAME`, `SECRET_KEY`.
3. `python database.py` – creates the tables and asks for the admin email/password.
4. *(Optional)* `python seed_demo.py` – adds demo donors, hospitals and requests (password `Demo@1234`).
5. `python app.py` → open http://127.0.0.1:5000

### Quick demo without MySQL
`DB_ENGINE=sqlite` (PowerShell: `$env:DB_ENGINE="sqlite"`) runs everything on a local SQLite file – no install needed.

## Demo logins (after `seed_demo.py`, password `Demo@1234`)
`donor1@demo.in` · `requester1@demo.in` · `hospital1@demo.in` · `admin@demo.in`
(`hospital4@demo.in` is still pending – approve it from the admin panel.)

## Project structure
```
app.py            app factory, error pages, security headers
config.py         settings and business rules (donation gap, age limits ...)
database.py       DB connection, query helper, table creation, admin creation
schema_mysql.sql  MySQL tables          schema_sqlite.sql  SQLite tables
utils.py          validation, CSRF, role-based access, blood compatibility
routes/           public.py donor.py requester.py hospital.py admin.py
templates/        one folder per role + shared layouts (base, auth_base, app_base)
static/           css/style.css  js/app.js
```

## Security & quality
- Passwords hashed (werkzeug); all SQL parameterised; CSRF token on every POST
- Role-based access control (a donor cannot open admin pages) – 403 page
- Login lock-out after 5 wrong attempts (5 minutes); safe redirects
- Server-side validation of every form (client-side checks only for speed)
- Donor phone shown only to logged-in patients/hospitals, or to a requester after the donor offers
- A match does not confirm medical eligibility; hospitals must verify.

## Team
Mounika M L (26-1265), Preetham K (26-1257), Avinash T (26-1256), Kishore Kumar H B (26-1263)
