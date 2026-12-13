import os
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TDIR = os.path.join(BASE_DIR, "templates")

PAGES_2 = {
    "admission.html": """{% extends "base.html" %}{% set home_url=url_for('adm') %}{% set label='1. Student Admission' %}{% block nav %}<a href="{{ url_for('adm') }}">Admission</a>{% endblock %}{% block body %}
<div class="box" style="max-width:600px;margin:0 auto"><h2>Student Admission Request</h2>
<form method="POST"><div class="field"><label>Student Name</label><input name="full_name" required></div>
<div class="field"><label>Father's Name</label><input name="father_name" required></div>
<div class="field"><label>Class</label><select name="student_class" required><option value="">-- Select Class --</option>{% for c in classes %}<option>{{ c }}</option>{% endfor %}</select></div>
<div class="field"><label>Phone</label><input name="phone" required></div><button class="btn">Send Admission Request</button></form></div>{% endblock %}""",

    "result.html": """{% extends "base.html" %}{% set home_url=url_for('res') %}{% set label='2. Student Result' %}{% block nav %}<a href="{{ url_for('res') }}">Result</a>{% endblock %}{% block body %}
<div class="box"><h2>Student Result Card</h2><form method="GET" class="row"><input name="roll_number" value="{{ roll }}" placeholder="Enter Roll Number" style="flex:1;padding:10px" required><button class="btn" style="width:auto;padding:10px 20px">Check Result</button></form></div>
{% if student %}<div class="box"><h2>Result — Roll No: {{ student.roll_number }}</h2><p><b>Name:</b> {{ student.full_name }} | <b>Father:</b> {{ student.father_name }} | <b>Class:</b> {{ student.student_class }}</p>
<table><thead><tr><th>#</th><th>Test / Subject</th><th>Total</th><th>Obtained</th></tr></thead><tbody>{% for r in rows %}<tr><td>{{ loop.index }}</td><td>{{ r.test_or_subject }}</td><td>{{ r.total_marks }}</td><td><b>{{ r.obtained_marks }}</b></td></tr>{% endfor %}</tbody></table>
<p style="margin-top:12px;color:var(--gold2);font-weight:700">Total: {{ got }} / {{ tot }} ({{ pct }}%)</p></div>{% endif %}{% endblock %}"""
}

for name, html in PAGES_2.items():
    with open(os.path.join(TDIR, name), "w", encoding="utf-8") as f:
        f.write(html)
print("Part 2 saved.")
