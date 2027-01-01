"""Study Planner: accounts, tasks, due dates, priorities and progress."""
import os
import secrets
import sqlite3
from datetime import date
from functools import wraps

from flask import Flask, abort, flash, g, redirect, render_template_string, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE="RENDER" in os.environ,  # HTTPS only on Render
)
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "planner.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, title TEXT NOT NULL,
  subject TEXT, due TEXT, priority INTEGER NOT NULL, done INTEGER NOT NULL DEFAULT 0);
"""

with sqlite3.connect(DB) as con:
    con.executescript(SCHEMA)


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    if "db" in g:
        g.db.close()


# ---------- security helpers ----------
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def check_csrf():
    if request.method == "POST" and request.form.get("csrf") != session.get("csrf", object()):
        abort(400, "Form expired. Go back, refresh and try again.")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


# ---------- pages ----------
LAYOUT = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Study Planner</title>
<style>
 :root{color-scheme:light dark}
 body{font-family:Verdana,sans-serif;max-width:42rem;margin:1.5rem auto;padding:0 1rem}
 h1{border-left:.5rem solid #2a7f62;padding-left:.6rem}
 input,select,button{font:inherit;padding:.45rem;margin:.2rem 0}
 li{list-style:none;border-bottom:1px solid #8886;padding:.6rem 0}
 li form{display:inline}
 .done b{text-decoration:line-through;opacity:.6}
 .late{color:#d33}
 progress{width:100%;accent-color:#2a7f62}
</style>
<h1>Study Planner</h1>
{% for m in get_flashed_messages() %}<p role="alert"><b>{{ m }}</b></p>{% endfor %}
"""

AUTH = LAYOUT + """
<h2>{{ title }}</h2>
<form method="post">
 <input type="hidden" name="csrf" value="{{ csrf_token() }}">
 <input name="username" placeholder="Username" required maxlength="30">
 <input name="password" type="password" placeholder="Password (8+ characters)" required>
 <button>{{ title }}</button>
</form>
<p><a href="{{ url_for('register') }}">Create account</a> | <a href="{{ url_for('login') }}">Log in</a></p>
"""

HOME = LAYOUT + """
<form method="post" action="{{ url_for('logout') }}">
 <input type="hidden" name="csrf" value="{{ csrf_token() }}">
 Hello, {{ session['username'] }} <button>Log out</button>
</form>
<p>{{ done }} of {{ total }} done</p>
<progress value="{{ done }}" max="{{ total or 1 }}"></progress>
<form method="post" action="{{ url_for('add') }}">
 <input type="hidden" name="csrf" value="{{ csrf_token() }}">
 <input name="title" placeholder="Task" required maxlength="100">
 <input name="subject" placeholder="Subject" maxlength="40">
 <input name="due" type="date" aria-label="Due date">
 <select name="priority" aria-label="Priority">
  <option value="1">High</option><option value="2" selected>Medium</option><option value="3">Low</option>
 </select>
 <button>Add task</button>
</form>
<p><a href="/">All</a> | <a href="/?show=pending">Pending</a> | <a href="/?show=done">Done</a></p>
<ul style="padding:0">
{% for t in tasks %}
 <li class="{{ 'done' if t['done'] }}">
  <b>{{ t['title'] }}</b> {{ t['subject'] }}
  <small>({{ {1:'High',2:'Medium',3:'Low'}[t['priority']] }})</small>
  {% if t['due'] %}<small class="{{ 'late' if t['due'] < today and not t['done'] }}">Due {{ t['due'] }}</small>{% endif %}
  <br>
  {% for action, label in [('toggle', 'Undo' if t['done'] else 'Done'), ('delete', 'Delete')] %}
  <form method="post" action="/{{ action }}/{{ t['id'] }}">
   <input type="hidden" name="csrf" value="{{ csrf_token() }}"><button>{{ label }}</button>
  </form>
  {% endfor %}
 </li>
{% else %}<p>No tasks here yet.</p>{% endfor %}
</ul>
"""


def sign_in(user_id, username):
    session.clear()
    session.update(user_id=user_id, username=username)
    return redirect(url_for("home"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["username"].strip()
        password = request.form["password"]
        if not name or len(password) < 8:
            flash("Enter a username and a password of at least 8 characters.")
        else:
            try:
                cur = db().execute("INSERT INTO users(username,password) VALUES(?,?)",
                                   (name, generate_password_hash(password)))
                db().commit()
                return sign_in(cur.lastrowid, name)
            except sqlite3.IntegrityError:
                flash("That username is taken.")
    return render_template_string(AUTH, title="Register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = db().execute("SELECT * FROM users WHERE username=?",
                            (request.form["username"].strip(),)).fetchone()
        if user and check_password_hash(user["password"], request.form["password"]):
            return sign_in(user["id"], user["username"])
        flash("Wrong username or password.")
    return render_template_string(AUTH, title="Log in")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def home():
    rows = db().execute("SELECT * FROM tasks WHERE user_id=? ORDER BY done, priority, due",
                        (session["user_id"],)).fetchall()
    show = request.args.get("show")
    tasks = [t for t in rows if show not in ("done", "pending") or t["done"] == (show == "done")]
    return render_template_string(HOME, tasks=tasks, total=len(rows),
                                  done=sum(t["done"] for t in rows), today=date.today().isoformat())


@app.post("/add")
@login_required
def add():
    f = request.form
    title = f.get("title", "").strip()[:100]
    priority = f.get("priority")
    if title and priority in ("1", "2", "3"):
        db().execute("INSERT INTO tasks(user_id,title,subject,due,priority) VALUES(?,?,?,?,?)",
                     (session["user_id"], title, f.get("subject", "")[:40], f.get("due", ""), int(priority)))
        db().commit()
    return redirect(url_for("home"))


@app.post("/<any(toggle,delete):action>/<int:task_id>")
@login_required
def change(action, task_id):
    sql = ("UPDATE tasks SET done = 1 - done" if action == "toggle" else "DELETE FROM tasks")
    # user_id check: nobody can change another person's task
    db().execute(sql + " WHERE id=? AND user_id=?", (task_id, session["user_id"]))
    db().commit()
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run()
