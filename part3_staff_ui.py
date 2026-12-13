import os
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TDIR = os.path.join(BASE_DIR, "templates")

PAGES_3 = {
    "t_login.html": """{% extends "base.html" %}{% set home_url=url_for('tch') %}{% set label='3. Teacher Login' %}{% block body %}
<div class="box" style="max-width:440px;margin:20px auto"><h2>Teacher Login</h2><form method="POST"><div class="field"><label>Username</label><input name="username" required></div><div class="field"><label>Password</label><input type="password" name="password" required></div><button class="btn">Login</button></form></div>{% endblock %}""",

    "t_panel.html": """{% extends "base.html" %}{% set home_url=url_for('tch') %}{% set label='3. Teacher ('+tname+')' %}{% block nav %}<a href="{{ url_for('out') }}">Logout</a>{% endblock %}{% block body %}
<div class="grid"><div class="box"><h2>Add Marks by Roll No</h2><form method="POST"><div class="field"><label>Roll Number</label><input name="roll_number" required></div><div class="field"><label>Test / Subject</label><input name="test_or_subject" required></div><div class="field"><label>Total Marks</label><input type="number" name="total_marks" min="1" required></div><div class="field"><label>Obtained Marks</label><input type="number" name="obtained_marks" min="0" required></div><button class="btn">Save Result</button></form></div>
<div class="box"><h2>Students & Roll Numbers</h2><table><thead><tr><th>Roll No</th><th>Name</th><th>Class</th></tr></thead><tbody>{% for s in students %}<tr><td><b>{{ s.roll_number }}</b></td><td>{{ s.full_name }}</td><td>{{ s.student_class }}</td></tr>{% endfor %}</tbody></table></div></div>
<div class="box"><h2>Saved Results</h2><table><thead><tr><th>Roll No</th><th>Test/Subject</th><th>Marks</th></tr></thead><tbody>{% for r in results %}<tr><td><b>{{ r.roll_number }}</b></td><td>{{ r.test_or_subject }}</td><td>{{ r.obtained_marks }} / {{ r.total_marks }}</td></tr>{% endfor %}</tbody></table></div>{% endblock %}""",

    "a_login.html": """{% extends "base.html" %}{% set home_url=url_for('adm_p') %}{% set label='4. Admin Login' %}{% block body %}
<div class="box" style="max-width:440px;margin:20px auto"><h2>Admin Login</h2><form method="POST"><div class="field"><label>Username</label><input name="username" required></div><div class="field"><label>Password</label><input type="password" name="password" required></div><button class="btn">Login</button></form></div>{% endblock %}""",

    "a_panel.html": """{% extends "base.html" %}{% set home_url=url_for('adm_p') %}{% set label='4. Admin Control' %}{% block nav %}<a href="{{ url_for('out') }}">Logout</a>{% endblock %}{% block body %}
<div class="box"><h2>Admission Requests</h2><table><thead><tr><th>Name</th><th>Father</th><th>Class</th><th>Phone</th><th>Status</th><th>Action</th></tr></thead><tbody>{% for q in reqs %}<tr><td>{{ q.full_name }}</td><td>{{ q.father_name }}</td><td>{{ q.student_class }}</td><td>{{ q.phone }}</td><td>{{ q.status }}</td><td><a class="mini" href="{{ url_for('adm_p', enter_req=q.id) }}#sform">Enter Details</a></td></tr>{% endfor %}</tbody></table></div>
<div class="grid"><div class="box" id="sform"><h2>Neat Student Entry & Roll No</h2><form method="POST"><input type="hidden" name="act" value="stu"><input type="hidden" name="req_id" value="{{ sel.id if sel else '' }}">
<div class="field"><label>Roll Number</label><input name="roll_number" required></div><div class="field"><label>Student Name</label><input name="full_name" value="{{ sel.full_name if sel else '' }}" required></div><div class="field"><label>Father's Name</label><input name="father_name" value="{{ sel.father_name if sel else '' }}" required></div>
<div class="field"><label>Class</label><select name="student_class" required><option value="">-- Select --</option>{% for c in classes %}<option {% if sel and sel.student_class==c %}selected{% endif %}>{{ c }}</option>{% endfor %}</select></div>
<div class="field"><label>Phone</label><input name="phone" value="{{ sel.phone if sel else '' }}" required></div><button class="btn">Save Student</button></form></div>
<div class="box"><h2>Neat Teacher Entry & Password</h2><form method="POST"><input type="hidden" name="act" value="tch">
<div class="field"><label>Teacher Name</label><input name="teacher_name" required></div><div class="field"><label>Username</label><input name="username" required></div><div class="field"><label>Password</label><input name="password" required></div><div class="field"><label>Subject</label><input name="subject_name" required></div><div class="field"><label>Phone</label><input name="phone" required></div><button class="btn">Save Teacher</button></form></div></div>
<div class="box"><h2>Students</h2><table><thead><tr><th>Roll</th><th>Name</th><th>Father</th><th>Class</th><th>Change Roll</th><th>Del</th></tr></thead><tbody>{% for s in students %}<tr><td><b>{{ s.roll_number }}</b></td><td>{{ s.full_name }}</td><td>{{ s.father_name }}</td><td>{{ s.student_class }}</td><td><form method="POST" class="row"><input type="hidden" name="act" value="roll"><input type="hidden" name="sid" value="{{ s.id }}"><input name="new_roll" placeholder="New" required><button class="mini">Set</button></form></td><td><form method="POST"><input type="hidden" name="act" value="del_s"><input type="hidden" name="sid" value="{{ s.id }}"><button class="mini">Del</button></form></td></tr>{% endfor %}</tbody></table></div>
<div class="box"><h2>Teachers</h2><table><thead><tr><th>Name</th><th>Username</th><th>Password</th><th>Subject</th><th>Phone</th><th>Del</th></tr></thead><tbody>{% for t in teachers %}<tr><td>{{ t.teacher_name }}</td><td>{{ t.username }}</td><td>{{ t.password }}</td><td>{{ t.subject_name }}</td><td>{{ t.phone }}</td><td><form method="POST"><input type="hidden" name="act" value="del_t"><input type="hidden" name="tid" value="{{ t.id }}"><button class="mini">Del</button></form></td></tr>{% endfor %}</tbody></table></div>{% endblock %}"""
}

for name, html in PAGES_3.items():
    with open(os.path.join(TDIR, name), "w", encoding="utf-8") as f:
        f.write(html)
print("Part 3 saved.")
