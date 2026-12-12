# Render (free) setup – data permanent aagi ulibeku andre

## Yaake admin login / data poof aagtha ittu?
Render free plan alli file system **temporary**. SQLite file (`bloodconnect.db`) idle aadaga / redeploy aadaga
delete aagutte -> admin account + registered users ella hogtha ittu.
**Fix:** data ge external free database (TiDB Cloud) use madodu. Render restart aadru data ulibutte.

> **Safety guard:** on Render the app now refuses to run (HTTP 503 page) if `DB_ENGINE=sqlite` or `DB_HOST` is
> not set, so you never lose data silently. Open `https://<your-site>.onrender.com/health` to check:
> `"db": "ok"` and `"persistent": true` means data is safe. (`ALLOW_EPHEMERAL_DB=1` overrides - demos only.)

## Step 1 – Free permanent database (TiDB Cloud Starter, MySQL-compatible)
1. https://tidbcloud.com -> sign up (free) -> **Create Starter instance** (region: Singapore / Mumbai).
2. **Connect** button -> "Connect with: General" -> password generate madi. Host, Port (4000), User (`xxxx.root`), Password nodkoli.
3. Database name: `test` (default) – ade use madbahudu.

## Step 2 – Free email sender (Brevo)  (Render free alli SMTP block, so API use madtivi)
1. https://www.brevo.com -> free account.
2. **Senders & IP -> Senders** -> nimma Gmail add madi, verify madi.
3. **SMTP & API -> API keys** -> new key create madi copy madi.

## Step 3 – Render Environment variables
Render -> your service -> **Environment** -> add:

| Key | Value |
|---|---|
| `DB_ENGINE` | `mysql`  (sqlite alli iddre idannu change madi) |
| `DB_HOST` | TiDB host |
| `DB_PORT` | `4000` |
| `DB_USER` | TiDB user (`xxxx.root`) |
| `DB_PASSWORD` | TiDB password |
| `DB_NAME` | `test` |
| `DB_SSL` | `1` |
| `SECRET_KEY` | long random text (ondu sala set madi, matte change madbedi) |
| `FORCE_HTTPS` | `1` |
| `FLASK_DEBUG` | `0` |
| `ADMIN_EMAIL` | nimma admin email |
| `ADMIN_PASSWORD` | strong password (min 8) |
| `BREVO_API_KEY` | Brevo API key |
| `MAIL_FROM` | Brevo alli verify madida sender email |

Start command: `gunicorn wsgi:app`   (Build: `pip install -r requirements.txt`)

Save -> Render auto redeploy aagutte. Start aaguvaaga tables + admin **automatic** create aagutte.
Admin password marthe ba? Login page alli **Forgot password?** (email code) use madi, athava Render alli `ADMIN_PASSWORD` change madi save madi – adu login password aagutte.
Admin app olage password change madidre, restart aadaga adu overwrite aagalla (`ADMIN_PASSWORD` nu change madidaga matra reset aagutte).

## Innu admins add madodu
Admin login -> top menu **Admins** -> name, email, phone, city, password haaki **Add administrator**. Main admin (`ADMIN_EMAIL`) mattu nimmanne neevu remove madlaagalla; kanisha ondu admin irbeku.

## Admin login: `https://<your-site>.onrender.com/admin/login`

## Data delete madodu
Admin -> Users -> trash icon: user + avara ella data permanent delete.
