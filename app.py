from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os
from datetime import datetime

app = Flask(__name__)
app.secret_key = "career_academy_full_system_2026"

# Sirf Admin Password (username kahin show nahi hoga)
ADMIN_PASS = "admin@career2026"

def get_db():
    db_path = "/tmp/academy.db" if os.environ.get("VERCEL") else "academy.db"
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS admissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_name TEXT NOT NULL,
        father_name TEXT NOT NULL,
        program TEXT NOT NULL,
        phone TEXT NOT NULL,
        submitted_at TEXT NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        details TEXT NOT NULL,
        date_posted TEXT NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        class_name TEXT NOT NULL,
        subject TEXT NOT NULL,
        title TEXT NOT NULL,
        link TEXT NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS students (
        roll_no TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        father_name TEXT NOT NULL,
        program TEXT NOT NULL,
        phone TEXT DEFAULT ''
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS teachers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        name TEXT NOT NULL,
        subject TEXT NOT NULL,
        password TEXT NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS test_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        roll_no TEXT NOT NULL,
        subject TEXT NOT NULL,
        test_title TEXT NOT NULL,
        obtained_marks REAL NOT NULL,
        total_marks REAL NOT NULL,
        test_date TEXT NOT NULL,
        teacher_name TEXT NOT NULL
    )''')

    if c.execute("SELECT COUNT(*) FROM announcements").fetchone()[0] == 0:
        c.execute("INSERT INTO announcements (title, details, date_posted) VALUES (?, ?, ?)",
                  ("Admissions Open 2026-27",
                   "Matric, Inter (F.Sc, ICS, I.Com, FA) aur ADP classes (4:00 PM - 9:00 PM) ke liye dakhlay jari hain.",
                   datetime.now().strftime("%d %b, %Y")))

    if c.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
        c.execute("INSERT INTO students (roll_no, name, father_name, program, phone) VALUES (?, ?, ?, ?, ?)",
                  ("101", "Ali Raza", "Tariq Mahmood", "Matric (Science)", "0300-0000000"))

    if c.execute("SELECT COUNT(*) FROM teachers").fetchone()[0] == 0:
        c.execute("INSERT INTO teachers (username, name, subject, password) VALUES (?, ?, ?, ?)",
                  ("ahmed_phy", "Sir Ahmed", "Physics", "physics123"))

    conn.commit()
    conn.close()

init_db()

# --- 1. ADMISSION & ACADEMY HOME ---
@app.route("/", methods=["GET", "POST"])
def home_admission():
    conn = get_db()
    if request.method == "POST":
        student_name = request.form.get("student_name", "").strip()
        father_name = request.form.get("father_name", "").strip()
        program = request.form.get("program", "").strip()
        phone = request.form.get("phone", "").strip()
        submitted_at = datetime.now().strftime("%d %b, %Y %I:%M %p")
        conn.execute("INSERT INTO admissions (student_name, father_name, program, phone, submitted_at) VALUES (?, ?, ?, ?, ?)",
                     (student_name, father_name, program, phone, submitted_at))
        conn.commit()
        flash("Aapki admission request submit ho gayi hai! Academy jald rabta karegi.", "success")
        conn.close()
        return redirect(url_for("home_admission"))

    announcements = conn.execute("SELECT * FROM announcements ORDER BY id DESC").fetchall()
    notes = conn.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("home.html", active_tab="admission", announcements=announcements, notes=notes)

# --- 2. STUDENT INTERFACE (Sirf Student Report) ---
@app.route("/student", methods=["GET", "POST"])
def student_report():
    student = None
    results = []
    overall_pct = None
    searched_roll = ""

    if request.method == "POST":
        searched_roll = request.form.get("roll_no", "").strip()
        conn = get_db()
        student = conn.execute("SELECT * FROM students WHERE roll_no = ?", (searched_roll,)).fetchone()
        results = conn.execute("SELECT * FROM test_results WHERE roll_no = ? ORDER BY id DESC", (searched_roll,)).fetchall()
        conn.close()

        if results:
            tot_obt = sum(r["obtained_marks"] for r in results)
            tot_max = sum(r["total_marks"] for r in results)
            if tot_max > 0:
                overall_pct = round((tot_obt / tot_max) * 100, 1)

        if not student and not results:
            flash("Is Roll Number ka koi record nahi mila.", "error")

    return render_template("student.html", active_tab="student", student=student,
                           results=results, overall_pct=overall_pct, searched_roll=searched_roll)

# --- 3. TEACHER INTERFACE (Sirf Teacher Book Test Entry) ---
@app.route("/teacher", methods=["GET", "POST"])
def teacher_portal():
    conn = get_db()

    if request.method == "POST" and request.form.get("form_type") == "login":
        username_or_subj = request.form.get("login_key", "").strip()
        password = request.form.get("password", "").strip()
        teacher = conn.execute(
            "SELECT * FROM teachers WHERE (LOWER(username) = LOWER(?) OR LOWER(subject) = LOWER(?)) AND password = ?",
            (username_or_subj, username_or_subj, password)
        ).fetchone()
        if teacher:
            session["teacher_id"] = teacher["id"]
            session["teacher_name"] = teacher["name"]
            session["teacher_subject"] = teacher["subject"]
        else:
            flash("Galat Teacher Username/Book ya Password!", "error")
        conn.close()
        return redirect(url_for("teacher_portal"))

    if not session.get("teacher_id"):
        teachers_list = conn.execute("SELECT username, subject FROM teachers").fetchall()
        conn.close()
        return render_template("teacher.html", active_tab="teacher", logged_in=False, teachers_list=teachers_list)

    t_subject = session["teacher_subject"]
    t_name = session["teacher_name"]

    if request.method == "POST" and request.form.get("form_type") == "add_result":
        roll_no = request.form.get("roll_no", "").strip()
        test_title = request.form.get("test_title", "").strip()
        obtained = float(request.form.get("obtained_marks"))
        total = float(request.form.get("total_marks"))
        test_date = request.form.get("test_date") or datetime.now().strftime("%d %b, %Y")

        if total <= 0 or obtained < 0 or obtained > total:
            flash("Marks sahi enter karein (0 se Total Marks ke darmiyan).", "error")
        else:
            conn.execute('''INSERT INTO test_results (roll_no, subject, test_title, obtained_marks, total_marks, test_date, teacher_name)
                          VALUES (?, ?, ?, ?, ?, ?, ?)''',
                         (roll_no, t_subject, test_title, obtained, total, test_date, t_name))
            conn.commit()
            flash(f"{t_subject} ka test result Roll #{roll_no} ke liye add ho gaya!", "success")
        conn.close()
        return redirect(url_for("teacher_portal"))

    my_tests = conn.execute("SELECT * FROM test_results WHERE LOWER(subject) = LOWER(?) ORDER BY id DESC", (t_subject,)).fetchall()
    conn.close()
    return render_template("teacher.html", active_tab="teacher", logged_in=True,
                           teacher_name=t_name, teacher_subject=t_subject, my_tests=my_tests)

@app.route("/teacher/logout")
def teacher_logout():
    session.pop("teacher_id", None)
    session.pop("teacher_name", None)
    session.pop("teacher_subject", None)
    return redirect(url_for("teacher_portal"))

# --- 4. ADMIN INTERFACE (Sirf Password Login, Username Hide, Full Control) ---
@app.route("/admin", methods=["GET", "POST"])
def admin_portal():
    if request.method == "POST" and request.form.get("form_type") == "admin_login":
        pw = request.form.get("password", "")
        if pw == ADMIN_PASS:
            session["admin_auth"] = True
        else:
            flash("Admin password galat hai!", "error")
        return redirect(url_for("admin_portal"))

    if not session.get("admin_auth"):
        return render_template("admin.html", active_tab="admin", logged_in=False)

    conn = get_db()

    if request.method == "POST":
        action = request.form.get("action")
        if action == "add_student":
            conn.execute("INSERT OR REPLACE INTO students (roll_no, name, father_name, program, phone) VALUES (?, ?, ?, ?, ?)",
                         (request.form.get("roll_no").strip(), request.form.get("name").strip(),
                          request.form.get("father_name").strip(), request.form.get("program"),
                          request.form.get("phone", "").strip()))
            flash("Student record save ho gaya.", "success")
        elif action == "remove_student":
            rno = request.form.get("roll_no")
            conn.execute("DELETE FROM students WHERE roll_no = ?", (rno,))
            conn.execute("DELETE FROM test_results WHERE roll_no = ?", (rno,))
            flash(f"Student Roll #{rno} aur uske test records remove kar diye gaye.", "success")
        elif action == "add_teacher":
            conn.execute("INSERT INTO teachers (username, name, subject, password) VALUES (?, ?, ?, ?)",
                         (request.form.get("t_user").strip(), request.form.get("t_name").strip(),
                          request.form.get("t_subject").strip(), request.form.get("t_pass").strip()))
            flash("Teacher account ban gaya.", "success")
        elif action == "remove_teacher":
            tid = request.form.get("teacher_id")
            conn.execute("DELETE FROM teachers WHERE id = ?", (tid,))
            flash("Teacher account remove kar diya gaya.", "success")
        elif action == "admin_add_result":
            roll_no = request.form.get("roll_no").strip()
            subj = request.form.get("subject").strip()
            title = request.form.get("test_title").strip()
            obt = float(request.form.get("obtained_marks"))
            tot = float(request.form.get("total_marks"))
            tdate = request.form.get("test_date") or datetime.now().strftime("%d %b, %Y")
            conn.execute('''INSERT INTO test_results (roll_no, subject, test_title, obtained_marks, total_marks, test_date, teacher_name)
                          VALUES (?, ?, ?, ?, ?, ?, ?)''',
                         (roll_no, subj, title, obt, tot, tdate, "Admin"))
            flash("Admin ne test result add kar diya.", "success")
        elif action == "add_announcement":
            conn.execute("INSERT INTO announcements (title, details, date_posted) VALUES (?, ?, ?)",
                         (request.form.get("title").strip(), request.form.get("details").strip(),
                          datetime.now().strftime("%d %b, %Y")))
            flash("Announcement add ho gayi.", "success")
        elif action == "add_note":
            conn.execute("INSERT INTO notes (class_name, subject, title, link) VALUES (?, ?, ?, ?)",
                         (request.form.get("class_name").strip(), request.form.get("subject").strip(),
                          request.form.get("title").strip(), request.form.get("link").strip()))
            flash("Notes link add ho gaya.", "success")
        elif action == "delete_result":
            conn.execute("DELETE FROM test_results WHERE id = ?", (request.form.get("id"),))
            flash("Test record delete ho gaya.", "success")
        conn.commit()
        return redirect(url_for("admin_portal"))

    students = conn.execute("SELECT * FROM students ORDER BY roll_no").fetchall()
    teachers = conn.execute("SELECT * FROM teachers ORDER BY id DESC").fetchall()
    all_results = conn.execute("SELECT * FROM test_results ORDER BY id DESC").fetchall()
    admissions = conn.execute("SELECT * FROM admissions ORDER BY id DESC").fetchall()

    progress_list = []
    for s in students:
        rno = s["roll_no"]
        s_tests = [r for r in all_results if r["roll_no"] == rno]
        if s_tests:
            obt = sum(x["obtained_marks"] for x in s_tests)
            mx = sum(x["total_marks"] for x in s_tests)
            pct = round((obt / mx) * 100, 1) if mx > 0 else 0
            status = "Excellent" if pct >= 80 else ("Good" if pct >= 60 else "Needs Improvement")
        else:
            obt, mx, pct, status = 0, 0, 0, "No Tests Yet"

        progress_list.append({
            "roll_no": rno,
            "name": s["name"],
            "father_name": s["father_name"],
            "program": s["program"],
            "phone": s["phone"],
            "tests_count": len(s_tests),
            "obtained": obt,
            "total": mx,
            "percentage": pct,
            "status": status
        })

    conn.close()
    return render_template("admin.html", active_tab="admin", logged_in=True,
                           progress_list=progress_list, teachers=teachers,
                           all_results=all_results, admissions=admissions)

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_auth", None)
    return redirect(url_for("admin_portal"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
