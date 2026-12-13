import os, sqlite3
from flask import Flask

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "career-academy-4-interfaces-2026")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "career_academy.db")

ALLOWED_CLASSES = [
    "Matric (Science)", "Matric (Arts)",
    "Inter (F.Sc Pre-Medical)", "Inter (F.Sc Pre-Engineering)",
    "Inter (I.C.S)", "Inter (I.Com)", "Inter (F.A)",
    "ADP (B.A)", "ADP (B.Com)"
]

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS academy_info (id INTEGER PRIMARY KEY CHECK (id = 1), name TEXT, location TEXT, timings TEXT, email TEXT, facebook TEXT, instagram TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS admin_account (id INTEGER PRIMARY KEY CHECK (id = 1), admin_name TEXT, username TEXT UNIQUE, password TEXT, phone TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS admission_requests (id INTEGER PRIMARY KEY AUTOINCREMENT, full_name TEXT, father_name TEXT, student_class TEXT, phone TEXT, status TEXT DEFAULT 'Pending')")
    cur.execute("CREATE TABLE IF NOT EXISTS students (id INTEGER PRIMARY KEY AUTOINCREMENT, roll_number TEXT UNIQUE, full_name TEXT, father_name TEXT, student_class TEXT, phone TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS teachers (id INTEGER PRIMARY KEY AUTOINCREMENT, teacher_name TEXT, username TEXT UNIQUE, password TEXT, subject_name TEXT, phone TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS results (id INTEGER PRIMARY KEY AUTOINCREMENT, roll_number TEXT, test_or_subject TEXT, total_marks INTEGER, obtained_marks INTEGER, entered_by TEXT)")
    if cur.execute("SELECT COUNT(*) FROM academy_info WHERE id = 1").fetchone()[0] == 0:
        cur.execute("INSERT INTO academy_info VALUES (1, ?, ?, ?, ?, ?, ?)", ("Career Academy", "Karim Park, Lahore, Pakistan", "Fri - Mon: 4:00 PM - 9:00 PM", "careergroupofacademies@gmail.com", "Career Academy of Science and Commerce", "@careeracademy2022"))
    if cur.execute("SELECT COUNT(*) FROM admin_account WHERE id = 1").fetchone()[0] == 0:
        cur.execute("INSERT INTO admin_account VALUES (1, ?, ?, ?, ?)", ("Admin", "admin", "admin123", "0300-0000000"))
    conn.commit()
    conn.close()

BASE_HTML = """<!DOCTYPE html><html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"><title>{{ academy.name }}</title><style>
:root{--bg:#0b111a;--panel:#131c28;--inp:#1b2738;--blue:#1e3a5f;--blue2:#2b5487;--gold:#d4af37;--gold2:#e5c158;--txt:#f1f5f9;--sub:#94a3b8}
*{box-sizing:border-box;margin:0;padding:0}body{background:linear-gradient(160deg,#0b111a,#101b29 60%,#0b111a);color:var(--txt);font-family:system-ui,sans-serif;min-height:100vh}
.top{background:#080d14;border-bottom:2px solid var(--gold);padding:14px 20px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px}
.brand{display:flex;align-items:center;gap:10px;text-decoration:none}.logo{width:38px;height:38px;border-radius:8px;background:var(--blue);border:1.5px solid var(--gold);color:var(--gold2);font-weight:800;display:grid;place-items:center}
.bname{color:var(--gold2);font-size:18px;font-weight:800}.btag{color:var(--sub);font-size:12px}
.nav a{text-decoration:none;padding:8px 13px;border-radius:6px;background:var(--blue);color:var(--gold2);border:1px solid var(--gold);font-size:13px;font-weight:700}
.nav a:hover{background:var(--gold);color:#0b111a}
.wrap{max-width:1120px;margin:22px auto;padding:0 16px 36px}.box{background:var(--panel);border:1px solid var(--gold);border-top:3px solid var(--blue2);border-radius:10px;padding:18px;margin-bottom:18px}
.box h2{color:var(--gold2);font-size:18px;margin-bottom:12px;padding-bottom:8px;border-bottom:1px solid var(--blue2)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:18px}.field{margin-bottom:11px}
label{display:block;color:var(--gold);font-size:13px;font-weight:600;margin-bottom:4px}
input,select{width:100%;padding:10px;border-radius:7px;border:1px solid var(--blue2);background:var(--inp);color:var(--txt);font-size:14px}
.btn{width:100%;padding:11px;border-radius:7px;border:1px solid var(--gold);background:var(--blue);color:var(--gold2);font-weight:700;cursor:pointer}
.btn:hover{background:var(--gold);color:#0b111a}.mini{display:inline-block;text-decoration:none;padding:6px 10px;border-radius:5px;background:var(--blue);color:var(--gold2);border:1px solid var(--gold);font-size:12px;font-weight:700;cursor:pointer}
.msg{padding:11px 14px;border-radius:8px;margin-bottom:12px;font-weight:600;background:rgba(212,175,55,.15);border:1px solid var(--gold);color:var(--gold2)}
table{width:100%;border-collapse:collapse;margin-top:8px;font-size:13px}th,td{padding:9px;border-bottom:1px solid #243447;text-align:left}th{background:var(--blue);color:var(--gold2)}
.row{display:flex;gap:6px;align-items:center}.row input{width:105px;padding:6px;font-size:12px}
.foot{text-align:center;color:var(--sub);font-size:12px;padding:14px;border-top:1px solid #1e293b}
</style></head><body>
<header class="top"><a class="brand" href="{{ home_url }}"><div class="logo">CA</div><div><div class="bname">{{ academy.name }}</div><div class="btag">{{ label }}</div></div></a><nav class="nav">{% block nav %}{% endblock %}</nav></header>
<main class="wrap">{% for _,m in get_flashed_messages(with_categories=true) %}<div class="msg">{{ m }}</div>{% endfor %}{% block body %}{% endblock %}</main>
<footer class="foot">{{ academy.name }} • {{ academy.location }} • {{ academy.email }} • {{ academy.timings }}</footer></body></html>"""

with open(os.path.join(BASE_DIR, "templates", "base.html"), "w", encoding="utf-8") as f:
    f.write(BASE_HTML)
print("Part 1 saved.")
