import os
import re
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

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
app.secret_key = os.environ.get("SECRET_KEY", "career_academy_final_clean_2026")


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
        conn = psycopg2.connect(DATABASE_URL, sslmode="require")
        return PgConnWrapper(conn)
    db_path = os.path.join("/tmp", "academy.db") if os.environ.get("VERCEL") else "academy.db"
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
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

    if c.execute("SELECT COUNT(*) AS cnt FROM announcements").fetchone()["cnt"] == 0:
        c.execute(
            "INSERT INTO announcements (title, details, date_posted) VALUES (?, ?, ?)",
            (
                "Admissions Open 2026-27",
                "Matric, Intermediate (F.Sc, I.C.S, I.Com, F.A) aur ADP (B.A, B.Com) classes ke dakhlay jari hain. Timings: 4:00 PM - 9:00 PM.",
                datetime.now().strftime("%d %b, %Y"),
            ),
        )

    conn.commit()
    conn.close()


def safe_float(val, default=-1.0):
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


try:
    init_db()
except Exception as e:
    print("DB init warning:", e)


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
                flash("Aapki admission request submit ho gayi hai! Academy jald rabta karegi.", "success")
            else:
                flash("Barah-e-karam sab fields mukammal karein.", "error")
            conn.close()
            return redirect(url_for("home", tab="admission"))

        elif form_action == "check_report":
            active_tab = "report"
            searched_roll = request.form.get("roll_no", "").strip()
            if searched_roll:
                student = conn.execute(
                    "SELECT roll_no, name, father_name, program, phone FROM students WHERE roll_no = ?",
                    (searched_roll,),
                ).fetchone()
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

            if not student and not results:
                flash("Is Roll Number ka koi student ya test record nahi mila.", "error")

    announcements = conn.execute("SELECT * FROM announcements ORDER BY id DESC").fetchall()
    notes = conn.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()
    conn.close()

    return render_template(
        "index.html",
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

    if request.method == "POST" and request.form.get("form_type") == "login":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        teacher = conn.execute("SELECT * FROM teachers WHERE username = ?", (username,)).fetchone()
        if teacher and check_password_hash(teacher["password_hash"], password):
            session["t_id"] = teacher["id"]
            session["t_name"] = teacher["name"]
            session["t_subject"] = teacher["subject"]
            flash(f"Welcome {teacher['name']} ({teacher['subject']})", "success")
        else:
            flash("Galat Teacher Username ya Password!", "error")
        conn.close()
        return redirect(url_for("teacher_portal"))

    if not session.get("t_id"):
        conn.close()
        return render_template("teacher.html", logged_in=False)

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
            flash(f"Roll No {roll_no} system mein registered nahi hai. Pehle Admin se roll number assign karwayein.", "error")
        elif not test_title or total <= 0 or obtained < 0 or obtained > total:
            flash("Test title aur marks sahi enter karein (0 se Total Marks ke darmiyan).", "error")
        else:
            conn.execute(
                """INSERT INTO test_results (roll_no, subject, test_title, obtained_marks, total_marks, test_date, teacher_name)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (roll_no, t_subject, test_title, obtained, total, test_date, t_name),
            )
            conn.commit()
            flash(f"{t_subject} ka test result Roll #{roll_no} ke liye save ho gaya.", "success")
        conn.close()
        return redirect(url_for("teacher_portal"))

    my_tests = conn.execute(
        "SELECT * FROM test_results WHERE LOWER(subject) = LOWER(?) ORDER BY id DESC",
        (t_subject,),
    ).fetchall()
    conn.close()
    return render_template(
        "teacher.html",
        logged_in=True,
        teacher_name=t_name,
        teacher_subject=t_subject,
        my_tests=my_tests,
    )


@app.route("/teacher/logout")
def teacher_logout():
    for k in ["t_id", "t_name", "t_subject"]:
        session.pop(k, None)
    return redirect(url_for("teacher_portal"))


@app.route("/admin", methods=["GET", "POST"])
def admin_portal():
    conn = get_db()
    cfg = conn.execute("SELECT password_hash FROM admin_config WHERE id = 1").fetchone()
    needs_setup = cfg is None

    if request.method == "POST":
        form_type = request.form.get("form_type", "")

        if form_type == "set_admin_password" and needs_setup:
            new_pw = request.form.get("new_password", "").strip()
            confirm_pw = request.form.get("confirm_password", "").strip()
            if len(new_pw) < 4:
                flash("Password kam az kam 4 characters ka rakhein.", "error")
            elif new_pw != confirm_pw:
                flash("Dono passwords match nahi kar rahe.", "error")
            else:
                conn.execute(
                    "INSERT INTO admin_config (id, password_hash) VALUES (1, ?)",
                    (generate_password_hash(new_pw),),
                )
                conn.commit()
                session["admin_ok"] = True
                flash("Admin password set ho gaya!", "success")
            conn.close()
            return redirect(url_for("admin_portal"))

        if form_type == "admin_login" and not needs_setup:
            pw = request.form.get("password", "")
            if pw and check_password_hash(cfg["password_hash"], pw):
                session["admin_ok"] = True
            else:
                flash("Galat admin password!", "error")
            conn.close()
            return redirect(url_for("admin_portal"))

    if needs_setup:
        conn.close()
        return render_template("admin.html", needs_setup=True, logged_in=False)

    if not session.get("admin_ok"):
        conn.close()
        return render_template("admin.html", needs_setup=False, logged_in=False)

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
                flash(f"Student {name} ko Roll #{rno} assign ho gaya!", "success")
            else:
                flash("Roll No, Name aur Father Name zaroori hain.", "error")

        elif action == "delete_admission":
            adm_id = request.form.get("adm_id", "").strip()
            if adm_id:
                conn.execute("DELETE FROM admissions WHERE id = ?", (adm_id,))
                conn.commit()
                flash("Admission request remove kar di gayi.", "success")

        elif action == "remove_student":
            rno = request.form.get("roll_no", "").strip()
            if rno:
                conn.execute("DELETE FROM students WHERE roll_no = ?", (rno,))
                conn.execute("DELETE FROM test_results WHERE roll_no = ?", (rno,))
                conn.commit()
                flash(f"Student Roll #{rno} remove kar diya gaya.", "success")

        elif action == "add_teacher":
            t_name = request.form.get("t_name", "").strip()
            t_subject = request.form.get("t_subject", "").strip()
            t_user = request.form.get("t_user", "").strip()
            t_pass = request.form.get("t_pass", "").strip()
            if t_name and t_subject and t_user and t_pass:
                try:
                    conn.execute(
                        "INSERT INTO teachers (username, password_hash, password_plain, name, subject) VALUES (?, ?, ?, ?, ?)",
                        (t_user, generate_password_hash(t_pass), t_pass, t_name, t_subject),
                    )
                    conn.commit()
                    flash(f"Teacher '{t_name}' ({t_subject}) add ho gaya.", "success")
                except PgIntegrityError:
                    conn.rollback()
                    flash("Yeh teacher username pehle se mojood hai.", "error")
            else:
                flash("Teacher ki sab details darj karein.", "error")

        elif action == "remove_teacher":
            tid = request.form.get("teacher_id", "").strip()
            if tid:
                conn.execute("DELETE FROM teachers WHERE id = ?", (tid,))
                conn.commit()
                flash("Teacher remove kar diya gaya.", "success")

        elif action == "admin_add_test":
            rno = request.form.get("roll_no", "").strip()
            subj = request.form.get("subject", "").strip()
            title = request.form.get("test_title", "").strip()
            obt = safe_float(request.form.get("obtained_marks"), -1)
            tot = safe_float(request.form.get("total_marks"), -1)
            if rno and subj and title and tot > 0 and 0 <= obt <= tot:
                conn.execute(
                    """INSERT INTO test_results (roll_no, subject, test_title, obtained_marks, total_marks, test_date, teacher_name)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (rno, subj, title, obt, tot, datetime.now().strftime("%d %b, %Y"), "Admin"),
                )
                conn.commit()
                flash("Test result add ho gaya.", "success")
            else:
                flash("Test details ya marks sahi nahi hain.", "error")

        elif action == "delete_test":
            tid = request.form.get("id", "").strip()
            if tid:
                conn.execute("DELETE FROM test_results WHERE id = ?", (tid,))
                conn.commit()
                flash("Test record delete ho gaya.", "success")

        elif action == "add_announcement":
            title = request.form.get("title", "").strip()
            details = request.form.get("details", "").strip()
            if title and details:
                conn.execute(
                    "INSERT INTO announcements (title, details, date_posted) VALUES (?, ?, ?)",
                    (title, details, datetime.now().strftime("%d %b, %Y")),
                )
                conn.commit()
                flash("Announcement publish ho gayi.", "success")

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
            if cls_name and subj and title and link:
                conn.execute(
                    "INSERT INTO notes (class_name, subject, title, link) VALUES (?, ?, ?, ?)",
                    (cls_name, subj, title, link),
                )
                conn.commit()
                flash("Note add ho gaya.", "success")

        elif action == "delete_note":
            nid = request.form.get("id", "").strip()
            if nid:
                conn.execute("DELETE FROM notes WHERE id = ?", (nid,))
                conn.commit()

        conn.close()
        return redirect(url_for("admin_portal"))

    students = conn.execute(
        "SELECT roll_no, name, father_name, program, phone FROM students ORDER BY roll_no"
    ).fetchall()
    teachers = conn.execute(
        "SELECT id, username, password_plain, name, subject FROM teachers ORDER BY id DESC"
    ).fetchall()
    all_tests = conn.execute("SELECT * FROM test_results ORDER BY id DESC").fetchall()
    admissions = conn.execute("SELECT * FROM admissions ORDER BY id DESC").fetchall()
    announcements = conn.execute("SELECT * FROM announcements ORDER BY id DESC").fetchall()
    notes = conn.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()

    520     student_reports = []
521     for s in studentsflask
522 rkzeug
523 ycopg2-binary
524 nicorn

