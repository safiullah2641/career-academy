import base64
import csv
import hashlib
import io
import json
import math
import os
import re
import secrets
import time
from datetime import datetime, timedelta
from urllib.parse import urlsplit
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
import segno
from flask import Flask, Response, jsonify, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf.csrf import CSRFProtect, CSRFError

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_POSTGRES = bool(DATABASE_URL)

if USE_POSTGRES:
    import psycopg2
    from psycopg2 import IntegrityError as PgIntegrityError
    from psycopg2.extras import RealDictCursor
else:
    import sqlite3
    from sqlite3 import IntegrityError as PgIntegrityError

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")),
    PERMANENT_SESSION_LIFETIME=timedelta(hours=2),
    WTF_CSRF_TIME_LIMIT=None,  # token session ke saath hi khatam hota hai
)
csrf = CSRFProtect(app)


@app.errorhandler(CSRFError)
def csrf_failed(error):
    flash("Page expired. Please try again.", "error")
    return redirect(request.path)


# Sirf in jagahon se script, style aur font load ho sakte hain
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://cdnjs.cloudflare.com",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com data:",
    "img-src 'self' data: blob:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


@app.after_request
def security_headers(response):
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = CSP
    return response


PROGRAMS = [
    "9th (Science)", "9th (Arts)", "10th (Science)", "10th (Arts)",
    *[f"{year} {group}" for group in ("F.Sc Pre-Medical", "F.Sc Pre-Engineering", "I.C.S", "I.Com", "F.A")
      for year in ("1st Year", "2nd Year")],
    "ADP (B.A / B.Com)",
]


DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
NOTE_CLASSES = ["9th", "10th", "1st Year", "2nd Year", "ADP"]


# Har class ki alag roll number line
ROLL_SERIES = {
    "9th": (1001, 1999),
    "10th": (2640, 2999),
    "1st Year": (3001, 3999),
    "2nd Year": (4001, 4999),
    "ADP": (5001, 5999),
}


def class_group(program):
    for group in ROLL_SERIES:
        if program.startswith(group):
            return group
    return "Other"


def next_roll_numbers(rolls):
    taken = [int(r) for r in rolls if r.isdecimal()]
    result = {}
    for group, (start, end) in ROLL_SERIES.items():
        result[group] = max((r for r in taken if start <= r <= end), default=start - 1) + 1
    return result


def whatsapp_number(phone):
    digits = re.sub(r"[^0-9]", "", phone or "")
    if digits.startswith("0092"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = "92" + digits[1:]
    return digits if len(digits) == 12 and digits.startswith("92") else ""


app.jinja_env.filters["whatsapp"] = whatsapp_number


@app.context_processor
def inject_programs():
    return {"programs": PROGRAMS, "note_classes": NOTE_CLASSES}


class DictRow(dict):
    """Allows both row['col'] and row[0] access."""
    def __init__(self, mapping):
        super().__init__(mapping)
        self._values = list(mapping.values())

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class PgCursorWrapper:
    def __init__(self, cur):
        self._cur = cur

    def execute(self, query, params=()):
        sql = query.replace("?", "%s")
        sql = re.sub(
            r"\bid INTEGER PRIMARY KEY AUTOINCREMENT\b",
            "id SERIAL PRIMARY KEY",
            sql,
            flags=re.IGNORECASE,
        )
        sql = re.sub(r"\bREAL\b", "DOUBLE PRECISION", sql, flags=re.IGNORECASE)
        self._cur.execute(sql, params)
        return self

    def fetchone(self):
        row = self._cur.fetchone()
        if row is None:
            return None
        return DictRow(row)

    def fetchall(self):
        return [DictRow(r) for r in self._cur.fetchall()]


class PgConnWrapper:
    def __init__(self, conn):
        self._conn = conn

    def cursor(self):
        return PgCursorWrapper(self._conn.cursor(cursor_factory=RealDictCursor))

    def execute(self, query, params=()):
        cur = self.cursor()
        return cur.execute(query, params)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def get_db():
    if USE_POSTGRES:
        conn = psycopg2.connect(DATABASE_URL, sslmode="require", connect_timeout=10)
        return PgConnWrapper(conn)
    db_path = os.path.join("/tmp", "academy.db") if os.environ.get("VERCEL") else "academy.db"
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    try:
        c = conn.cursor()

        c.execute("""CREATE TABLE IF NOT EXISTS admin_config (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            password_hash TEXT NOT NULL
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            details TEXT NOT NULL,
            date_posted TEXT NOT NULL
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            class_name TEXT NOT NULL,
            subject TEXT NOT NULL,
            title TEXT NOT NULL,
            link TEXT NOT NULL
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS admission_board (
            adm_id INTEGER PRIMARY KEY,
            status TEXT NOT NULL,
            name TEXT NOT NULL,
            program TEXT NOT NULL
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS timetable (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            class_name TEXT NOT NULL,
            day TEXT NOT NULL,
            start_time TEXT NOT NULL,
            subject TEXT NOT NULL
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS admissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_name TEXT NOT NULL,
            father_name TEXT NOT NULL,
            program TEXT NOT NULL,
            phone TEXT NOT NULL,
            submitted_at TEXT NOT NULL
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS students (
            roll_no TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            father_name TEXT NOT NULL,
            program TEXT NOT NULL,
            phone TEXT NOT NULL DEFAULT ''
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS teachers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            password_plain TEXT NOT NULL,
            name TEXT NOT NULL,
            subject TEXT NOT NULL
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS test_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roll_no TEXT NOT NULL,
            subject TEXT NOT NULL,
            test_title TEXT NOT NULL,
            obtained_marks REAL NOT NULL,
            total_marks REAL NOT NULL,
            test_date TEXT NOT NULL,
            teacher_name TEXT NOT NULL
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS failed_attempts (
            attempt_key TEXT NOT NULL,
            attempted_at REAL NOT NULL
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS login_locks (
            attempt_key TEXT PRIMARY KEY,
            fails INTEGER NOT NULL,
            locked_until INTEGER NOT NULL
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS fingerprints (
            credential_id TEXT PRIMARY KEY,
            owner TEXT NOT NULL,
            public_key TEXT NOT NULL,
            sign_count INTEGER NOT NULL
        )""")

        if c.execute("SELECT COUNT(*) AS cnt FROM announcements").fetchone()["cnt"] == 0:
            c.execute(
                "INSERT INTO announcements (title, details, date_posted) VALUES (?, ?, ?)",
                (
                    "Admissions Open 2026-27",
                    "Matric, Intermediate (F.Sc, I.C.S, I.Com, F.A) and ADP (B.A, B.Com) classes: admissions are open. Timings: 4:00 PM - 9:00 PM.",
                    datetime.now().strftime("%d %b, %Y"),
                ),
            )

        # Purane plain-text passwords saaf karein
        c.execute("UPDATE teachers SET password_plain = ''")

        conn.commit()
    finally:
        conn.close()


ATTEMPT_LIMIT = 5
ATTEMPT_WINDOW = 15 * 60


def too_many_attempts(conn, key):
    # REAL is single precision on some databases, so keep the numbers small
    cutoff = time.time() - 1700000000 - ATTEMPT_WINDOW
    conn.execute("DELETE FROM failed_attempts WHERE attempted_at < ?", (cutoff,))
    conn.commit()
    row = conn.execute("SELECT COUNT(*) AS cnt FROM failed_attempts WHERE attempt_key = ?", (key,)).fetchone()
    return row["cnt"] >= ATTEMPT_LIMIT


def record_failure(conn, key):
    conn.execute(
        "INSERT INTO failed_attempts (attempt_key, attempted_at) VALUES (?, ?)",
        (key, time.time() - 1700000000),
    )
    conn.commit()


# Admin aur teacher login: 6 ghalat password ke baad kuch second ka timer
LOGIN_TRIES = 6
LOCK_SECONDS = 30


def lock_remaining(conn, key):
    row = conn.execute("SELECT locked_until FROM login_locks WHERE attempt_key = ?", (key,)).fetchone()
    return max(0, row["locked_until"] - int(time.time())) if row else 0


def login_failed(conn, key, role):
    conn.execute(
        """INSERT INTO login_locks (attempt_key, fails, locked_until) VALUES (?, 1, 0)
           ON CONFLICT(attempt_key) DO UPDATE SET fails = login_locks.fails + 1""",
        (key,),
    )
    fails = conn.execute("SELECT fails FROM login_locks WHERE attempt_key = ?", (key,)).fetchone()["fails"]
    if fails >= LOGIN_TRIES:
        until = int(time.time()) + LOCK_SECONDS
        conn.execute("UPDATE login_locks SET fails = 0, locked_until = ? WHERE attempt_key = ?", (until, key))
        session["lock_" + role] = until
        flash(f"Too many wrong attempts. Please wait {LOCK_SECONDS} seconds.", "error")
    else:
        flash(f"Wrong username or password! {LOGIN_TRIES - fails} tries left." if role == "teacher"
              else f"Wrong admin password! {LOGIN_TRIES - fails} tries left.", "error")
    conn.commit()


def login_passed(conn, key, role):
    conn.execute("DELETE FROM login_locks WHERE attempt_key = ?", (key,))
    conn.commit()
    session.pop("lock_" + role, None)


def lock_seconds_left(role):
    return max(0, session.get("lock_" + role, 0) - int(time.time()))


def client_ip():
    return request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip()


def safe_float(val, default=-1.0):
    try:
        number = float(val)
        return number if math.isfinite(number) else default
    except (TypeError, ValueError):
        return default


_DB_INITIALIZED = False


def ensure_db():
    global _DB_INITIALIZED
    if _DB_INITIALIZED:
        return
    try:
        init_db()
        _DB_INITIALIZED = True
    except Exception as e:
        print("DB init warning:", e)


@app.before_request
def before_any_request():
    ensure_db()


@app.before_request
def portal_by_domain():
    # A domain such as academy-teacher.vercel.app opens its own portal directly
    name = request.host.split(".")[0].lower()
    if request.method == "GET" and request.path == "/":
        if "teacher" in name:
            return redirect(url_for("teacher_portal"))
        if "admin" in name:
            return redirect(url_for("admin_portal"))


@app.before_request
def lock_admin():
    # Public home page khulte hi, ya 10 minute istemal na ho to, admin logout
    if not session.get("admin_ok"):
        return
    now = time.time()
    if request.path == "/" or now - session.get("admin_seen", now) > 600:
        session.pop("admin_ok", None)
        session.pop("admin_seen", None)
    elif request.path.startswith("/admin"):
        session["admin_seen"] = now


@app.route("/", methods=["GET", "POST"])
def home():
    active_tab = request.args.get("tab", "admission")
    if active_tab not in ("admission", "report"):
        active_tab = "admission"

    searched_roll = ""
    student = None
    results = []
    overall_pct = None
    weak_subjects = []

    conn = get_db()
    try:
        if request.method == "POST":
            form_action = request.form.get("form_action", "")

            if form_action == "admission":
                student_name = request.form.get("student_name", "").strip()
                father_name = request.form.get("father_name", "").strip()
                program = request.form.get("program", "").strip()
                phone = request.form.get("phone", "").strip()
                if student_name and father_name and program and phone:
                    submitted_at = datetime.now().strftime("%d %b, %Y %I:%M %p")
                    conn.execute(
                        "INSERT INTO admissions (student_name, father_name, program, phone, submitted_at) VALUES (?, ?, ?, ?, ?)",
                        (student_name, father_name, program, phone, submitted_at),
                    )
                    conn.commit()
                    flash("Your admission request has been submitted! The academy will contact you soon.", "success")
                else:
                    flash("Please fill in all fields.", "error")
                return redirect(url_for("home", tab="admission"))

            elif form_action == "check_report":
                active_tab = "report"
                searched_roll = request.form.get("roll_no", "").strip()
                pin = request.form.get("phone_last4", "").strip()
                key = "report:" + searched_roll
                allowed = False
                if too_many_attempts(conn, key):
                    flash("Too many wrong attempts. Please try again after 15 minutes.", "error")
                else:
                    record = conn.execute(
                        "SELECT roll_no, name, father_name, program, phone FROM students WHERE roll_no = ?",
                        (searched_roll,),
                    ).fetchone()
                    digits = re.sub(r"[^0-9]", "", record["phone"]) if record else ""
                    if len(digits) >= 4 and digits[-4:] == pin:
                        allowed = True
                        student = record
                    else:
                        record_failure(conn, key)
                        flash("Roll Number or phone digits do not match. Please contact the academy if you need help.", "error")

                if allowed:
                    results = conn.execute(
                        "SELECT * FROM test_results WHERE roll_no = ? ORDER BY id DESC",
                        (searched_roll,),
                    ).fetchall()

                    if results:
                        tot_obt = sum(r["obtained_marks"] for r in results)
                        tot_max = sum(r["total_marks"] for r in results)
                        if tot_max > 0:
                            overall_pct = round((tot_obt / tot_max) * 100, 1)

                        subj_map = {}
                        for r in results:
                            sn = r["subject"]
                            if sn not in subj_map:
                                subj_map[sn] = {"obt": 0.0, "max": 0.0}
                            subj_map[sn]["obt"] += r["obtained_marks"]
                            subj_map[sn]["max"] += r["total_marks"]

                        for sn, vals in subj_map.items():
                            if vals["max"] > 0 and (vals["obt"] / vals["max"]) * 100 < 60:
                                weak_subjects.append(sn)

        announcements = conn.execute("SELECT * FROM announcements ORDER BY id DESC").fetchall()
        notes = conn.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()
    finally:
        conn.close()

    qr_code = None
    if student:
        lines = ["CAREER ACADEMY - RESULT", f"Name: {student['name']}", f"Roll No: {student['roll_no']}",
                 f"Father: {student['father_name']}", f"Class: {student['program']}"]
        if overall_pct is not None:
            lines += [f"Percentage: {overall_pct}%", "Status: " + ("PASS" if overall_pct >= 33 else "FAIL")]
        qr_code = segno.make("\n".join(lines), error="m", micro=False).png_data_uri(scale=5, border=4)

    return render_template(
        "index.html",
        qr_code=qr_code,
        active_tab=active_tab,
        announcements=announcements,
        notes=notes,
        searched_roll=searched_roll,
        student=student,
        results=results,
        overall_pct=overall_pct,
        weak_subjects=weak_subjects,
    )


@app.route("/teacher", methods=["GET", "POST"])
def teacher_portal():
    conn = get_db()
    try:
        if request.method == "POST" and request.form.get("form_type") == "login":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "").strip()
            teacher = conn.execute("SELECT * FROM teachers WHERE username = ?", (username,)).fetchone()
            key = "teacher:" + client_ip() + ":" + username.lower()
            wait = lock_remaining(conn, key)
            if wait:
                session["lock_teacher"] = int(time.time()) + wait
                flash(f"Too many wrong attempts. Please wait {wait} seconds.", "error")
            elif teacher and check_password_hash(teacher["password_hash"], password):
                login_passed(conn, key, "teacher")
                sign_in_teacher(teacher)
            else:
                login_failed(conn, key, "teacher")
            return redirect(url_for("teacher_portal"))

        if session.get("t_id") and not conn.execute("SELECT id FROM teachers WHERE id = ?", (session["t_id"],)).fetchone():
            for k in ["t_id", "t_name", "t_subject"]:
                session.pop(k, None)

        if not session.get("t_id"):
            return render_template("teacher.html", logged_in=False, lock_seconds=lock_seconds_left("teacher"))

        t_subject = session.get("t_subject", "")
        t_name = session.get("t_name", "")

        if request.method == "POST" and request.form.get("form_type") == "add_test":
            roll_no = request.form.get("roll_no", "").strip()
            test_title = request.form.get("test_title", "").strip()
            obtained = safe_float(request.form.get("obtained_marks"), -1)
            total = safe_float(request.form.get("total_marks"), -1)
            test_date = request.form.get("test_date", "").strip() or datetime.now().strftime("%d %b, %Y")

            stu_exists = conn.execute("SELECT roll_no FROM students WHERE roll_no = ?", (roll_no,)).fetchone()
            if not stu_exists:
                flash(f"Roll No {roll_no} is not registered. Please ask the Admin to assign the roll number first.", "error")
            elif not test_title or total <= 0 or obtained < 0 or obtained > total:
                flash("Enter a valid test title and marks (between 0 and Total Marks).", "error")
            else:
                conn.execute(
                    """INSERT INTO test_results (roll_no, subject, test_title, obtained_marks, total_marks, test_date, teacher_name)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (roll_no, t_subject, test_title, obtained, total, test_date, t_name),
                )
                conn.commit()
                flash(f"{t_subject} test result saved for Roll #{roll_no}.", "success")
            return redirect(url_for("teacher_portal"))

        if request.method == "POST" and request.form.get("form_type") == "add_note":
            cls_name = request.form.get("class_name", "").strip()
            title = request.form.get("title", "").strip()
            link = request.form.get("link", "").strip()
            if cls_name in NOTE_CLASSES and title and link.startswith(("http://", "https://")):
                conn.execute(
                    "INSERT INTO notes (class_name, subject, title, link) VALUES (?, ?, ?, ?)",
                    (cls_name, t_subject, title, link),
                )
                conn.commit()
                flash("Notes saved.", "success")
            else:
                flash("Enter all note details and a valid link (https://...).", "error")
            return redirect(url_for("teacher_portal"))

        my_tests = conn.execute(
            "SELECT * FROM test_results WHERE LOWER(subject) = LOWER(?) ORDER BY id DESC",
            (t_subject,),
        ).fetchall()
    finally:
        conn.close()

    return render_template(
        "teacher.html",
        logged_in=True,
        teacher_name=t_name,
        teacher_subject=t_subject,
        my_tests=my_tests,
    )


def sign_in_teacher(teacher):
    session.permanent = True
    session["t_id"] = teacher["id"]
    session["t_name"] = teacher["name"]
    session["t_subject"] = teacher["subject"]
    flash(f"Welcome {teacher['name']} ({teacher['subject']})", "success")


# ---------- Fingerprint login (WebAuthn) ----------
# Fingerprint phone ke andar hi rehta hai; server sirf public key save karta hai.

def b64u(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64u(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def rp_id():
    return urlsplit("//" + request.host).hostname


def check_client_data(raw, expected_type, challenge):
    data = json.loads(raw)
    origin = urlsplit(data["origin"])
    secure = origin.scheme == "https" or origin.hostname == "localhost"
    if data["type"] != expected_type or data["challenge"] != challenge or origin.netloc != request.host or not secure:
        raise ValueError("client data")


def check_auth_data(auth):
    # rpId hash, user present (0x01) aur user verified (0x04) zaroori hain
    if len(auth) < 37 or auth[:32] != hashlib.sha256(rp_id().encode()).digest() or auth[32] & 0x05 != 0x05:
        raise ValueError("authenticator data")
    return int.from_bytes(auth[33:37], "big")


@app.route("/<any(admin, teacher):role>/webauthn/<any(register, login):mode>/options", methods=["POST"])
def fingerprint_options(role, mode):
    challenge = b64u(secrets.token_bytes(32))
    if mode == "login":
        session["wa_" + role + mode] = [challenge, int(time.time())]
        return jsonify(challenge=challenge, rpId=rp_id(), userVerification="required", timeout=60000)

    if role == "admin":
        if not session.get("admin_ok"):
            return jsonify(error="Pehle password se login karo."), 401
        owner, name = "admin", "Career Academy Admin"
    else:
        if not session.get("t_id"):
            return jsonify(error="Pehle password se login karo."), 401
        owner, name = "teacher:" + str(session["t_id"]), session.get("t_name", "Teacher") + " (Teacher)"
    conn = get_db()
    try:
        saved = conn.execute("SELECT credential_id FROM fingerprints WHERE owner = ?", (owner,)).fetchall()
    finally:
        conn.close()
    session["wa_" + role + mode] = [challenge, int(time.time())]
    return jsonify(
        challenge=challenge,
        rp={"id": rp_id(), "name": "Career Academy"},
        user={"id": b64u(owner.encode()), "name": name, "displayName": name},
        pubKeyCredParams=[{"type": "public-key", "alg": -7}, {"type": "public-key", "alg": -257}],
        authenticatorSelection={"authenticatorAttachment": "platform", "residentKey": "required",
                                "requireResidentKey": True, "userVerification": "required"},
        excludeCredentials=[{"type": "public-key", "id": r["credential_id"]} for r in saved],
        attestation="none",
        timeout=60000,
    )


@app.route("/<any(admin, teacher):role>/webauthn/<any(register, login):mode>/verify", methods=["POST"])
def fingerprint_verify(role, mode):
    challenge, made_at = session.pop("wa_" + role + mode, ("", 0))
    if mode == "register" and not session.get("admin_ok" if role == "admin" else "t_id"):
        return jsonify(error="Pehle password se login karo."), 401
    if not challenge or time.time() - made_at > 120:
        return jsonify(error="Time khatam ho gaya, dobara try karo."), 400

    conn = get_db()
    try:
        body = request.get_json()
        client_data = unb64u(body["clientDataJSON"])
        auth = unb64u(body["authenticatorData"])
        check_client_data(client_data, "webauthn.create" if mode == "register" else "webauthn.get", challenge)
        count = check_auth_data(auth)

        if mode == "register":
            if not auth[32] & 0x40:
                raise ValueError("no credential")
            length = int.from_bytes(auth[53:55], "big")
            credential_id = b64u(auth[55:55 + length])
            public_key = unb64u(body["publicKey"])
            if not isinstance(serialization.load_der_public_key(public_key), (ec.EllipticCurvePublicKey, rsa.RSAPublicKey)):
                raise ValueError("key type")
            owner = "admin" if role == "admin" else "teacher:" + str(session["t_id"])
            conn.execute(
                "INSERT INTO fingerprints (credential_id, owner, public_key, sign_count) VALUES (?, ?, ?, ?)",
                (credential_id, owner, b64u(public_key), count),
            )
            conn.commit()
            return jsonify(ok=True)

        saved = conn.execute("SELECT * FROM fingerprints WHERE credential_id = ?", (body["id"],)).fetchone()
        if not saved or (saved["owner"] == "admin") != (role == "admin"):
            return jsonify(error="Ye fingerprint yahan register nahi hai. Password se login karke add karo."), 400
        key = serialization.load_der_public_key(unb64u(saved["public_key"]))
        signed = auth + hashlib.sha256(client_data).digest()
        signature = unb64u(body["signature"])
        if isinstance(key, ec.EllipticCurvePublicKey):
            key.verify(signature, signed, ec.ECDSA(hashes.SHA256()))
        else:
            key.verify(signature, signed, padding.PKCS1v15(), hashes.SHA256())
        if saved["sign_count"] and count <= saved["sign_count"]:
            raise ValueError("sign count")
        conn.execute("UPDATE fingerprints SET sign_count = ? WHERE credential_id = ?", (count, body["id"]))
        conn.commit()

        if role == "admin":
            session.permanent = True
            session["admin_ok"] = True
        else:
            teacher = conn.execute("SELECT * FROM teachers WHERE id = ?",
                                   (int(saved["owner"].split(":")[1]),)).fetchone()
            if not teacher:
                return jsonify(error="Teacher account nahi mila."), 400
            sign_in_teacher(teacher)
        return jsonify(ok=True)
    except (KeyError, TypeError, ValueError, IndexError, InvalidSignature, PgIntegrityError):
        return jsonify(error="Fingerprint verify nahi hua, dobara try karo."), 400
    finally:
        conn.close()


@app.route("/teacher/export")
def teacher_export():
    if not session.get("t_id"):
        return redirect(url_for("teacher_portal"))
    columns = EXPORTS["marks"][1]
    conn = get_db()
    try:
        if not conn.execute("SELECT id FROM teachers WHERE id = ?", (session["t_id"],)).fetchone():
            return redirect(url_for("teacher_portal"))
        rows = conn.execute(
            f"SELECT {', '.join(columns)} FROM test_results WHERE LOWER(subject) = LOWER(?) ORDER BY roll_no",
            (session.get("t_subject", ""),),
        ).fetchall()
    finally:
        conn.close()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([csv_safe(row[c]) for c in columns])
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=my-tests.csv"})


@app.route("/teacher/logout")
def teacher_logout():
    for k in ["t_id", "t_name", "t_subject"]:
        session.pop(k, None)
    return redirect(url_for("teacher_portal"))


@app.route("/admin", methods=["GET", "POST"])
def admin_portal():
    conn = get_db()
    try:
        cfg = conn.execute("SELECT password_hash FROM admin_config WHERE id = 1").fetchone()
        needs_setup = cfg is None

        if request.method == "POST":
            form_type = request.form.get("form_type", "")

            if form_type == "set_admin_password" and needs_setup:
                new_pw = request.form.get("new_password", "").strip()
                confirm_pw = request.form.get("confirm_password", "").strip()
                if len(new_pw) < 8:
                    flash("Password must be at least 8 characters.", "error")
                elif new_pw != confirm_pw:
                    flash("The two passwords do not match.", "error")
                else:
                    conn.execute(
                        "INSERT INTO admin_config (id, password_hash) VALUES (1, ?)",
                        (generate_password_hash(new_pw),),
                    )
                    conn.commit()
                    session.permanent = True
                    session["admin_ok"] = True
                    flash("Admin password has been set!", "success")
                return redirect(url_for("admin_portal"))

            if form_type == "admin_login" and not needs_setup:
                pw = request.form.get("password", "")
                key = "admin:" + client_ip()
                wait = lock_remaining(conn, key)
                if wait:
                    session["lock_admin"] = int(time.time()) + wait
                    flash(f"Too many wrong attempts. Please wait {wait} seconds.", "error")
                elif pw and check_password_hash(cfg["password_hash"], pw):
                    login_passed(conn, key, "admin")
                    session.permanent = True
                    session["admin_ok"] = True
                else:
                    login_failed(conn, key, "admin")
                return redirect(url_for("admin_portal"))

        if needs_setup:
            return render_template("admin.html", needs_setup=True, logged_in=False)

        if not session.get("admin_ok"):
            return render_template("admin.html", needs_setup=False, logged_in=False,
                                   lock_seconds=lock_seconds_left("admin"))

        if request.method == "POST":
            action = request.form.get("action", "")

            if action == "add_student":
                rno = request.form.get("roll_no", "").strip()
                name = request.form.get("name", "").strip()
                father_name = request.form.get("father_name", "").strip()
                program = request.form.get("program", "").strip()
                phone = request.form.get("phone", "").strip()
                adm_id = request.form.get("from_adm_id", "").strip()

                if rno and name and father_name:
                    conn.execute(
                        """INSERT INTO students (roll_no, name, father_name, program, phone)
                           VALUES (?, ?, ?, ?, ?)
                           ON CONFLICT(roll_no) DO UPDATE SET
                           name=excluded.name, father_name=excluded.father_name,
                           program=excluded.program, phone=excluded.phone""",
                        (rno, name, father_name, program, phone),
                    )
                    if adm_id:
                        conn.execute("DELETE FROM admissions WHERE id = ?", (adm_id,))
                    conn.commit()
                    flash(f"Student {name} has been assigned Roll #{rno}!", "success")
                else:
                    flash("Roll No, Name and Father Name are required.", "error")

            elif action == "approve_admission":
                adm_id = request.form.get("adm_id", "").strip()
                rno = request.form.get("roll_no", "").strip()
                adm = None
                if adm_id.isdigit():
                    adm = conn.execute("SELECT * FROM admissions WHERE id = ?", (adm_id,)).fetchone()

                if not adm:
                    flash("Request not found. It may already be approved or deleted.", "error")
                elif not rno:
                    flash("Enter a Roll No to approve.", "error")
                elif conn.execute("SELECT roll_no FROM students WHERE roll_no = ?", (rno,)).fetchone():
                    flash(f"Roll #{rno} already belongs to a student. Enter a different number.", "error")
                else:
                    try:
                        conn.execute(
                            "INSERT INTO students (roll_no, name, father_name, program, phone) VALUES (?, ?, ?, ?, ?)",
                            (rno, adm["student_name"], adm["father_name"], adm["program"], adm["phone"]),
                        )
                        conn.execute("""INSERT INTO admission_board (adm_id, status, name, program) VALUES (?, ?, ?, ?)
                        ON CONFLICT(adm_id) DO UPDATE SET status=excluded.status, name=excluded.name, program=excluded.program""",
                        (adm["id"], "Admitted", adm["student_name"], adm["program"]))
                        conn.execute("DELETE FROM admissions WHERE id = ?", (adm_id,))
                        conn.commit()
                        flash(f"{adm['student_name']} has been approved. Roll #{rno}", "success")
                    except PgIntegrityError:
                        conn.rollback()
                        flash(f"Roll #{rno} already exists. Enter a different number.", "error")

            elif action == "change_password":
                old_pw = request.form.get("old_password", "")
                new_pw = request.form.get("new_password", "").strip()
                if not check_password_hash(cfg["password_hash"], old_pw):
                    flash("Current password is wrong.", "error")
                elif len(new_pw) < 8:
                    flash("New password must be at least 8 characters.", "error")
                else:
                    conn.execute("UPDATE admin_config SET password_hash = ? WHERE id = 1", (generate_password_hash(new_pw),))
                    conn.execute("DELETE FROM fingerprints WHERE owner = ?", ("admin",))
                    conn.commit()
                    flash("Admin password changed.", "success")

            elif action == "reset_teacher":
                tid = request.form.get("teacher_id", "").strip()
                new_pw = request.form.get("new_password", "").strip()
                if tid.isdigit() and len(new_pw) >= 6:
                    conn.execute("UPDATE teachers SET password_hash = ? WHERE id = ?", (generate_password_hash(new_pw), tid))
                    conn.execute("DELETE FROM fingerprints WHERE owner = ?", ("teacher:" + tid,))
                    conn.commit()
                    flash("Teacher password changed.", "success")
                else:
                    flash("Teacher password must be at least 6 characters.", "error")

            elif action == "promote":
                if request.form.get("confirm_word", "").strip().upper() != "PROMOTE":
                    flash("Type PROMOTE to confirm.", "error")
                else:
                    for old, new in (("9th ", "10th "), ("1st Year ", "2nd Year ")):
                        for program in PROGRAMS:
                            if program.startswith(old):
                                conn.execute("UPDATE students SET program = ? WHERE program = ?", (new + program[len(old):], program))
                    conn.commit()
                    flash("Students promoted: 9th to 10th, 1st Year to 2nd Year.", "success")

            elif action == "delete_admission":
                adm_id = request.form.get("adm_id", "").strip()
                if adm_id:
                    conn.execute("DELETE FROM admissions WHERE id = ?", (adm_id,))
                    conn.commit()
                    flash("Admission request removed.", "success")

            elif action == "remove_student":
                rno = request.form.get("roll_no", "").strip()
                if rno:
                    conn.execute("DELETE FROM students WHERE roll_no = ?", (rno,))
                    conn.execute("DELETE FROM test_results WHERE roll_no = ?", (rno,))
                    conn.commit()
                    flash(f"Student Roll #{rno} has been removed.", "success")

            elif action == "add_teacher":
                t_name = request.form.get("t_name", "").strip()
                t_subject = request.form.get("t_subject", "").strip()
                t_user = request.form.get("t_user", "").strip()
                t_pass = request.form.get("t_pass", "").strip()
                if t_name and t_subject and t_user and t_pass:
                    try:
                        conn.execute(
                            "INSERT INTO teachers (username, password_hash, password_plain, name, subject) VALUES (?, ?, ?, ?, ?)",
                            (t_user, generate_password_hash(t_pass), "", t_name, t_subject),
                        )
                        conn.commit()
                        flash(f"Teacher '{t_name}' ({t_subject}) has been added.", "success")
                    except PgIntegrityError:
                        conn.rollback()
                        flash("This teacher username already exists.", "error")
                else:
                    flash("Enter all teacher details.", "error")

            elif action == "remove_teacher":
                tid = request.form.get("teacher_id", "").strip()
                if tid:
                    conn.execute("DELETE FROM teachers WHERE id = ?", (tid,))
                    conn.execute("DELETE FROM fingerprints WHERE owner = ?", ("teacher:" + tid,))
                    conn.commit()
                    flash("Teacher removed.", "success")

            elif action == "admin_add_test":
                rno = request.form.get("roll_no", "").strip()
                subj = request.form.get("subject", "").strip()
                title = request.form.get("test_title", "").strip()
                obt = safe_float(request.form.get("obtained_marks"), -1)
                tot = safe_float(request.form.get("total_marks"), -1)
                if not conn.execute("SELECT roll_no FROM students WHERE roll_no = ?", (rno,)).fetchone():
                    flash(f"Roll No {rno} does not belong to any student.", "error")
                elif subj and title and tot > 0 and 0 <= obt <= tot:
                    conn.execute(
                        """INSERT INTO test_results (roll_no, subject, test_title, obtained_marks, total_marks, test_date, teacher_name)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (rno, subj, title, obt, tot, datetime.now().strftime("%d %b, %Y"), "Admin"),
                    )
                    conn.commit()
                    flash("Test result added.", "success")
                else:
                    flash("Test details or marks are invalid.", "error")

            elif action == "delete_test":
                tid = request.form.get("id", "").strip()
                if tid:
                    conn.execute("DELETE FROM test_results WHERE id = ?", (tid,))
                    conn.commit()
                    flash("Test record deleted.", "success")

            elif action == "add_announcement":
                title = request.form.get("title", "").strip()
                details = request.form.get("details", "").strip()
                if title and details:
                    conn.execute(
                        "INSERT INTO announcements (title, details, date_posted) VALUES (?, ?, ?)",
                        (title, details, datetime.now().strftime("%d %b, %Y")),
                    )
                    conn.commit()
                    flash("Announcement published.", "success")

            elif action == "delete_announcement":
                aid = request.form.get("id", "").strip()
                if aid:
                    conn.execute("DELETE FROM announcements WHERE id = ?", (aid,))
                    conn.commit()

            elif action == "add_note":
                cls_name = request.form.get("class_name", "").strip()
                subj = request.form.get("subject", "").strip()
                title = request.form.get("title", "").strip()
                link = request.form.get("link", "").strip()
                if cls_name and subj and title and link.startswith(("http://", "https://")):
                    conn.execute(
                        "INSERT INTO notes (class_name, subject, title, link) VALUES (?, ?, ?, ?)",
                        (cls_name, subj, title, link),
                    )
                    conn.commit()
                    flash("Note added.", "success")
                else:
                    flash("Enter all note details and a valid link (https://...).", "error")

            elif action == "delete_note":
                nid = request.form.get("id", "").strip()
                if nid:
                    conn.execute("DELETE FROM notes WHERE id = ?", (nid,))
                    conn.commit()
                    flash("Note deleted.", "success")

            elif action == "move_admission":
                aid = request.form.get("adm_id", "")
                st = request.form.get("status", "")
                adm = conn.execute("SELECT * FROM admissions WHERE id = ?", (aid,)).fetchone() if aid.isdigit() else None
                if adm and st in ("New", "Contacted"):
                    conn.execute("""INSERT INTO admission_board (adm_id, status, name, program) VALUES (?, ?, ?, ?)
                    ON CONFLICT(adm_id) DO UPDATE SET status=excluded.status, name=excluded.name, program=excluded.program""",
                    (adm["id"], st, adm["student_name"], adm["program"]))
                    conn.commit()

            elif action == "add_period":
                f = [request.form.get(k, "").strip() for k in ("class_name", "day", "start_time", "subject")]
                if f[0] in PROGRAMS and f[1] in DAYS and re.fullmatch(r"\d\d:\d\d", f[2]) and 0 < len(f[3]) <= 40:
                    conn.execute("DELETE FROM timetable WHERE class_name = ? AND day = ? AND start_time = ?", tuple(f[:3]))
                    conn.execute("INSERT INTO timetable (class_name, day, start_time, subject) VALUES (?, ?, ?, ?)", tuple(f))
                    conn.commit()
                    flash("Period saved.", "success")
                else:
                    flash("Fill all timetable fields.", "error")

            elif action == "delete_period":
                conn.execute("DELETE FROM timetable WHERE id = ?", (request.form.get("id", ""),))
                conn.commit()

            return redirect(url_for("admin_portal"))

        stages = {r["adm_id"]: r["status"] for r in conn.execute("SELECT * FROM admission_board").fetchall()}
        admitted = conn.execute("SELECT * FROM admission_board WHERE status = 'Admitted' ORDER BY adm_id DESC LIMIT 20").fetchall()
        periods = conn.execute("SELECT * FROM timetable ORDER BY start_time").fetchall()
        students = conn.execute("SELECT * FROM students ORDER BY roll_no").fetchall()
        all_tests = conn.execute("SELECT * FROM test_results ORDER BY id DESC").fetchall()
        teachers = conn.execute("SELECT id, username, name, subject FROM teachers ORDER BY id DESC").fetchall()
        admissions = conn.execute("SELECT * FROM admissions ORDER BY id DESC").fetchall()
        announcements = conn.execute("SELECT * FROM announcements ORDER BY id DESC").fetchall()
        notes = conn.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()
    finally:
        conn.close()

    student_reports = []
    for stu in students:
        tests = [t for t in all_tests if t["roll_no"] == stu["roll_no"]]
        obtained = sum(t["obtained_marks"] for t in tests)
        total = sum(t["total_marks"] for t in tests)

        subjects = {}
        for t in tests:
            marks = subjects.setdefault(t["subject"], [0.0, 0.0])
            marks[0] += t["obtained_marks"]
            marks[1] += t["total_marks"]
        weak = [name for name, (o, m) in subjects.items() if m > 0 and o / m * 100 < 60]

        report = dict(
            roll_no=stu["roll_no"],
            name=stu["name"],
            father_name=stu["father_name"],
            program=stu["program"],
            phone=stu["phone"],
            obtained=obtained,
            total=total,
            tests_count=len(tests),
            percentage=round(obtained / total * 100, 1) if total > 0 else 0,
            tests=tests,
            group=class_group(stu["program"]),
            weak_books=", ".join(weak) or "None",
        )
        student_reports.append(report)

    top_students = sorted(
        (r for r in student_reports if r["total"] > 0),
        key=lambda r: (r["percentage"], r["total"]),
        reverse=True,
    )[:5]

    next_rolls = next_roll_numbers([s["roll_no"] for s in students])
    order = list(ROLL_SERIES) + ["Other"]
    for r in student_reports:
        r["group"] = class_group(r["program"])
    student_reports.sort(key=lambda r: (order.index(r["group"]), r["roll_no"].zfill(8)))
    roll_by_program = {p: next_rolls[class_group(p)] for p in PROGRAMS}

    timetable = {}
    for p in periods:
        timetable.setdefault(p["class_name"], {}).setdefault(p["start_time"], {})[p["day"]] = p
    strength = {}
    for r in student_reports:
        strength[r["program"]] = strength.get(r["program"], 0) + 1
    marked = [r["percentage"] for r in student_reports if r["total"] > 0]
    grades = [sum(x >= 80 for x in marked), sum(60 <= x < 80 for x in marked), sum(x < 60 for x in marked)]

    classes = {}
    for r in student_reports:
        if r["total"] > 0:
            classes.setdefault(r["program"], []).append(r["percentage"])
    class_avg = {k: round(sum(v) / len(v), 1) for k, v in classes.items()}

    return render_template(
        "admin_panel.html",
        stages=stages,
        admitted=admitted,
        class_avg=class_avg,
        timetable=timetable,
        days=DAYS,
        strength=strength,
        grades=grades,
        roll_by_program=roll_by_program,
        top_students=top_students,
        student_reports=student_reports,
        teachers=teachers,
        all_tests=all_tests,
        admissions=admissions,
        announcements=announcements,
        notes=notes,
    )


def csv_safe(value):
    # Stop spreadsheet apps running a typed value as a formula
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


EXPORTS = {
    "students": ("students", ["roll_no", "name", "father_name", "program", "phone"]),
    "marks": ("test_results", ["roll_no", "subject", "test_title", "obtained_marks", "total_marks", "test_date", "teacher_name"]),
}


@app.route("/admin/export/<what>")
def admin_export(what):
    if not session.get("admin_ok"):
        return redirect(url_for("admin_portal"))
    if what not in EXPORTS:
        return "Not found", 404
    table, columns = EXPORTS[what]
    conn = get_db()
    try:
        rows = conn.execute(f"SELECT {', '.join(columns)} FROM {table} ORDER BY roll_no").fetchall()
    finally:
        conn.close()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([csv_safe(row[c]) for c in columns])
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={what}.csv"})


@app.route("/<any(admin, teacher):role>/keepalive")
def keepalive(role):
    # Kaam ke dauran page session zinda rakhne ke liye yahan ping karta hai
    ok = session.get("admin_ok" if role == "admin" else "t_id")
    return ("", 204 if ok else 401)


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_ok", None)
    return redirect(url_for("admin_portal"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
