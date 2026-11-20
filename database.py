"""Database layer.

* MySQL is the main database (mysql-connector-python).
* SQLite is supported through the same `query()` helper so the project can also run
  with zero setup:  set DB_ENGINE=sqlite

Run `python database.py` once to create the tables and the first admin account.
"""
import os
import sqlite3
import getpass
from datetime import date, datetime

import config

IS_SQLITE = config.DB_ENGINE == "sqlite"

if IS_SQLITE:
    sqlite3.register_adapter(date, lambda d: d.isoformat())
    sqlite3.register_adapter(datetime, lambda d: d.isoformat(sep=" "))
    sqlite3.register_converter("DATE", lambda b: date.fromisoformat(b.decode()))
    sqlite3.register_converter("DATETIME", lambda b: datetime.fromisoformat(b.decode()))


def get_connection():
    if IS_SQLITE:
        conn = sqlite3.connect(config.SQLITE_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = lambda cur, row: {c[0]: v for c, v in zip(cur.description, row)}
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    import mysql.connector  # imported lazily so SQLite mode works without it
    return mysql.connector.connect(
        host=config.DB_HOST, user=config.DB_USER,
        password=config.DB_PASSWORD, database=config.DB_NAME,
    )


def query(sql, params=(), one=False, commit=False):
    """Run ONE parameterised query (placeholders are %s). Prevents SQL injection.

    * SELECT  -> list of dicts (or a single dict / None when one=True)
    * commit=True (INSERT/UPDATE/DELETE) -> last inserted id for INSERT, else affected rows
    """
    conn = get_connection()
    try:
        if IS_SQLITE:
            cur = conn.execute(sql.replace("%s", "?"), tuple(params))
        else:
            cur = conn.cursor(dictionary=True)
            cur.execute(sql, tuple(params))
        if commit:
            conn.commit()
            if sql.lstrip().upper().startswith("INSERT"):
                return cur.lastrowid
            return cur.rowcount
        rows = cur.fetchall()
        return (rows[0] if rows else None) if one else rows
    finally:
        conn.close()


def transaction(statements):
    """Run several (sql, params) statements atomically: all succeed or none do."""
    conn = get_connection()
    try:
        cur = conn if IS_SQLITE else conn.cursor(dictionary=True)
        for sql, params in statements:
            if IS_SQLITE:
                conn.execute(sql.replace("%s", "?"), tuple(params))
            else:
                cur.execute(sql, tuple(params))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _split_sql(text):
    return [s.strip() for s in text.split(";") if s.strip()]


def init_db():
    here = os.path.dirname(os.path.abspath(__file__))
    if IS_SQLITE:
        conn = get_connection()
        for stmt in _split_sql(open(os.path.join(here, "schema_sqlite.sql")).read()):
            conn.execute(stmt)
        conn.commit()
        conn.close()
    else:
        import mysql.connector
        conn = mysql.connector.connect(host=config.DB_HOST, user=config.DB_USER,
                                       password=config.DB_PASSWORD)
        cur = conn.cursor()
        sql = open(os.path.join(here, "schema_mysql.sql")).read()
        # backticks allow names like  user$bloodconnect  (PythonAnywhere style)
        sql = sql.replace("bloodconnect", "`%s`" % config.DB_NAME)
        for stmt in _split_sql(sql):
            try:
                cur.execute(stmt)
            except mysql.connector.Error:
                # Hosting providers don't allow CREATE DATABASE (you create it in their dashboard).
                if stmt.upper().startswith("CREATE DATABASE"):
                    continue
                raise
        conn.commit()
        conn.close()
    print("Tables are ready.")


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
    if not query("SELECT 1 FROM users WHERE role='admin'", one=True):
        create_admin()
    else:
        print("An admin account already exists.")
