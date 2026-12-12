"""Database layer.

* MySQL is the main database (mysql-connector-python).
* SQLite is supported through the same `query()` helper so the project can also run
  with zero setup:  set DB_ENGINE=sqlite

Run `python database.py` once to create the tables and the first admin account.
"""
import os
import queue
import sqlite3
import getpass
import time
from datetime import date, datetime

import config

IS_SQLITE = config.DB_ENGINE == "sqlite"

if IS_SQLITE:
    sqlite3.register_adapter(date, lambda d: d.isoformat())
    sqlite3.register_adapter(datetime, lambda d: d.isoformat(sep=" "))
    sqlite3.register_converter("DATE", lambda b: date.fromisoformat(b.decode()))
    sqlite3.register_converter("DATETIME", lambda b: datetime.fromisoformat(b.decode()))


def _mysql_args(database=None):
    args = dict(host=config.DB_HOST, port=config.DB_PORT, user=config.DB_USER,
                password=config.DB_PASSWORD, connection_timeout=15)
    if database:
        args["database"] = database
    if config.DB_SSL:
        args["ssl_disabled"] = False
        if config.DB_SSL_CA:
            args["ssl_ca"] = config.DB_SSL_CA
    return args


def get_connection():
    if IS_SQLITE:
        conn = sqlite3.connect(config.SQLITE_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = lambda cur, row: {c[0]: v for c, v in zip(cur.description, row)}
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    import mysql.connector  # imported lazily so SQLite mode works without it
    return mysql.connector.connect(**_mysql_args(database=config.DB_NAME))


# Opening a MySQL/TiDB connection (network + TLS) is slow, so open ones are kept and re-used.
_pool = queue.LifoQueue(maxsize=8)


def _acquire():
    if IS_SQLITE:
        return get_connection()
    while True:
        try:
            conn, used = _pool.get_nowait()
        except queue.Empty:
            conn = get_connection()
            conn.autocommit = True          # every read sees the newest data
            return conn
        if time.time() - used < 30 or conn.is_connected():
            return conn
        _discard(conn)


def _discard(conn):
    try:
        conn.close()
    except Exception:
        pass


def _release(conn, broken=False):
    if IS_SQLITE or broken:
        _discard(conn)
        return
    try:
        _pool.put_nowait((conn, time.time()))
    except queue.Full:
        _discard(conn)


def query(sql, params=(), one=False, commit=False):
    """Run ONE parameterised query (placeholders are %s). Prevents SQL injection.

    * SELECT  -> list of dicts (or a single dict / None when one=True)
    * commit=True (INSERT/UPDATE/DELETE) -> last inserted id for INSERT, else affected rows
    """
    conn = _acquire()
    broken = True
    try:
        if IS_SQLITE:
            cur = conn.execute(sql.replace("%s", "?"), tuple(params))
        else:
            cur = conn.cursor(dictionary=True)
            cur.execute(sql, tuple(params))
        if commit:
            if IS_SQLITE:
                conn.commit()
            result = cur.lastrowid if sql.lstrip().upper().startswith("INSERT") else cur.rowcount
        else:
            rows = cur.fetchall()
            result = (rows[0] if rows else None) if one else rows
        broken = False
        return result
    finally:
        _release(conn, broken)


def transaction(statements):
    """Run several (sql, params) statements atomically: all succeed or none do."""
    conn = _acquire()
    broken = True
    try:
        if not IS_SQLITE:
            conn.start_transaction()
        cur = conn if IS_SQLITE else conn.cursor(dictionary=True)
        for sql, params in statements:
            cur.execute(sql.replace("%s", "?") if IS_SQLITE else sql, tuple(params))
        conn.commit()
        broken = False
    except Exception:
        conn.rollback()
        raise
    finally:
        _release(conn, broken)


def _split_sql(text):
    return [s.strip() for s in text.split(";") if s.strip()]


def init_db():
    """Create all tables (safe to run many times - uses CREATE TABLE IF NOT EXISTS)."""
    here = os.path.dirname(os.path.abspath(__file__))
    if IS_SQLITE:
        conn = get_connection()
        for stmt in _split_sql(open(os.path.join(here, "schema_sqlite.sql")).read()):
            conn.execute(stmt)
        conn.commit()
        conn.close()
        return
    import mysql.connector
    try:
        conn = mysql.connector.connect(**_mysql_args(database=config.DB_NAME))
    except mysql.connector.Error as e:
        if e.errno != 1049:          # 1049 = unknown database -> try to create it (local MySQL only)
            raise
        tmp = mysql.connector.connect(**_mysql_args())
        tmp.cursor().execute("CREATE DATABASE IF NOT EXISTS `%s` CHARACTER SET utf8mb4" % config.DB_NAME)
        tmp.close()
        conn = mysql.connector.connect(**_mysql_args(database=config.DB_NAME))
    cur = conn.cursor()
    for stmt in _split_sql(open(os.path.join(here, "schema_mysql.sql")).read()):
        head = stmt.upper().lstrip()
        # the database itself already exists / is selected, so skip these two lines of the schema file
        if head.startswith("CREATE DATABASE") or head.startswith("USE "):
            continue
        cur.execute(stmt)
    conn.commit()
    conn.close()


def ensure_admin():
    """Create the primary admin from ADMIN_EMAIL / ADMIN_PASSWORD.
    The password is re-synced ONLY when you change ADMIN_PASSWORD in the environment (forgot-password rescue).
    If the admin later changes the password inside the app, restarts do not overwrite it."""
    import hashlib
    from werkzeug.security import generate_password_hash
    email, pw = config.ADMIN_EMAIL, config.ADMIN_PASSWORD
    if not email or not pw:
        return
    if "@" not in email or len(pw) < 8:
        print("ADMIN_EMAIL must be a valid email and ADMIN_PASSWORD at least 8 characters - admin not created.")
        return
    fp = hashlib.sha256(pw.encode()).hexdigest()
    row = query("SELECT user_id, role FROM users WHERE email=%s", (email,), one=True)
    if row and row["role"] != "admin":
        print("ADMIN_EMAIL is already used by a non-admin account; use a different email for the admin.")
        return
    stored = query("SELECT svalue FROM app_settings WHERE skey='admin_pw_fp'", one=True)
    try:
        if row:
            if not stored or stored["svalue"] != fp:
                query("UPDATE users SET password_hash=%s, status='active' WHERE user_id=%s",
                      (generate_password_hash(pw), row["user_id"]), commit=True)
        else:
            create_user("admin", config.ADMIN_NAME, email, "0000000000", pw, "Bengaluru")
            print("Admin account created:", email)
        query("DELETE FROM app_settings WHERE skey='admin_pw_fp'", commit=True)
        query("INSERT INTO app_settings (skey, svalue) VALUES ('admin_pw_fp', %s)", (fp,), commit=True)
    except Exception as e:           # two gunicorn workers starting together -> the other one won
        print("Admin sync skipped:", e)


_ready = False
_last_try = 0.0


def config_problem():
    """Return a message if the DB setup would silently lose data, else None."""
    if config.ON_RENDER and not config.ALLOW_EPHEMERAL_DB:
        if IS_SQLITE:
            return ("DB_ENGINE is 'sqlite' on Render. Render's disk is temporary, so all registered data "
                    "would be erased on restart. Use an external MySQL/TiDB database (see DEPLOY_RENDER.md).")
        if config.DB_HOST in ("", "localhost", "127.0.0.1"):
            return ("DB_HOST is not set (still 'localhost') on Render. Add DB_HOST, DB_PORT, DB_USER, "
                    "DB_PASSWORD, DB_NAME and DB_SSL=1 in Render > Environment (see DEPLOY_RENDER.md).")
    return None


def is_ready():
    return _ready


def bootstrap():
    """Called on app start (and retried on requests until it works): tables + admin.
    Never crashes the website if the DB is briefly down."""
    global _ready, _last_try
    import time
    _last_try = time.time()
    problem = config_problem()
    if problem:
        print("=" * 70, "\nDATABASE CONFIG PROBLEM:", problem, "\n" + "=" * 70)
        _ready = False
        return False
    try:
        init_db()
        ensure_admin()
        _ready = True
        print("Database ready (%s)." % ("sqlite" if IS_SQLITE else "mysql @ %s" % config.DB_HOST))
    except Exception as e:
        _ready = False
        print("DATABASE BOOTSTRAP FAILED:", repr(e))
    return _ready


def retry_bootstrap(min_gap=10):
    """Re-run bootstrap at most every `min_gap` seconds (used when the DB was down at startup)."""
    import time
    if _ready:
        return True
    if time.time() - _last_try < min_gap:
        return False
    return bootstrap()


def health():
    """Info for the /health page: is the DB reachable and is it permanent?"""
    info = {"engine": config.DB_ENGINE, "host": None if IS_SQLITE else config.DB_HOST,
            "persistent": not (IS_SQLITE and config.ON_RENDER), "problem": config_problem()}
    try:
        info["users"] = query("SELECT COUNT(*) AS n FROM users", one=True)["n"]
        info["db"] = "ok"
    except Exception as e:
        info["db"] = "error: %r" % (e,)
    return info


def create_user(role, full_name, email, phone, password, city, status="active"):
    from werkzeug.security import generate_password_hash
    return query(
        "INSERT INTO users (role, full_name, email, phone, password_hash, city, status, created_at) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (role, full_name, email.lower(), phone, generate_password_hash(password), city,
         status, datetime.now()), commit=True)


def create_admin():
    print("Create the administrator account")
    name = input("Full name: ").strip() or "Administrator"
    email = input("Admin email: ").strip().lower()
    password = getpass.getpass("Admin password (min 8 chars): ")
    if "@" not in email or len(password) < 8:
        raise SystemExit("Enter a valid email and a password of at least 8 characters.")
    if query("SELECT 1 FROM users WHERE email=%s", (email,), one=True):
        raise SystemExit("That email is already registered.")
    create_user("admin", name, email, "0000000000", password, "Bengaluru")
    print("Admin created. Log in at /admin/login")


if __name__ == "__main__":
    init_db()
    print("Tables are ready.")
    ensure_admin()
    if not query("SELECT 1 FROM users WHERE role='admin'", one=True):
        create_admin()
    else:
        print("An admin account already exists.")
