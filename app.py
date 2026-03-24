from flask import Flask, render_template_string, request, redirect, url_for, session, make_response
import sqlite3
import csv
import io
import json
import random
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "sal_fitness_dashboard_secret_key"

DB_NAME = "fitness_dashboard.db"


def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def column_exists(conn, table_name, column_name):
    cols = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return any(col["name"] == column_name for col in cols)


def init_db():
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS fitness_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            workout TEXT,
            miles REAL,
            weight REAL,
            calories INTEGER,
            pace TEXT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """)

    if not column_exists(conn, "fitness_entries", "workout_date"):
        cur.execute("ALTER TABLE fitness_entries ADD COLUMN workout_date TEXT")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS user_goals (
            user_id INTEGER PRIMARY KEY,
            weekly_miles_goal REAL DEFAULT 20,
            calorie_goal INTEGER DEFAULT 3000,
            target_weight REAL DEFAULT 190,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS nutrition_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            entry_date TEXT,
            meal_name TEXT,
            calories INTEGER,
            protein REAL,
            carbs REAL,
            fat REAL,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """)

    conn.commit()
    conn.close()


init_db()


def require_login():
    return "user_id" in session


def get_or_create_goals(user_id):
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM user_goals WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        conn.execute("""
            INSERT INTO user_goals (user_id, weekly_miles_goal, calorie_goal, target_weight)
            VALUES (?, 20, 3000, 190)
        """, (user_id,))
        conn.commit()
        row = conn.execute("SELECT * FROM user_goals WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    return row


def get_user_entries(user_id):
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT * FROM fitness_entries
        WHERE user_id = ?
        ORDER BY COALESCE(workout_date, substr(created_at,1,10)) DESC, id DESC
    """, (user_id,)).fetchall()
    conn.close()
    return rows


def get_filtered_entries(user_id, range_filter):
    entries = get_user_entries(user_id)
    if range_filter == "all":
        return entries

    today = datetime.today().date()
    days = 7 if range_filter == "7" else 30

    filtered = []
    for e in entries:
        date_str = e["workout_date"] or e["created_at"][:10]
        try:
            entry_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            if entry_date >= today - timedelta(days=days - 1):
                filtered.append(e)
        except:
            pass
    return filtered


def get_user_nutrition(user_id):
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT * FROM nutrition_entries
        WHERE user_id = ?
        ORDER BY entry_date DESC, id DESC
    """, (user_id,)).fetchall()
    conn.close()
    return rows


def nav_html(active_page):
    user_name = session.get("user_name", "User")
    initials = "".join([part[0].upper() for part in user_name.split()[:2]]) or "U"

    items = [
        ("dashboard", "Dashboard"),
        ("history", "History"),
        ("charts", "Charts"),
        ("goals", "Goals"),
        ("nutrition", "Nutrition"),
        ("account", "Account"),
    ]

    links = ""
    for endpoint, label in items:
        cls = "nav-link active" if active_page == endpoint else "nav-link"
        links += f'<a class="{cls}" href="/{endpoint}">{label}</a>'

    return f"""
    <div class="topbar">
        <div class="brand-wrap">
            <div class="logo-box">FP</div>
            <div class="brand-text">
                <div class="brand-title">Fitness Progress Tracker</div>
                <div class="brand-sub">Personal Dashboard</div>
            </div>
        </div>

        <button class="menu-toggle" onclick="toggleMenu()">☰</button>

        <div class="nav-links" id="navMenu">
            {links}
        </div>

        <div class="topbar-actions">
            <div class="avatar">{initials}</div>
            <a class="top-btn export-btn" href="/export">Export CSV</a>
            <a class="top-btn" href="/logout">Log Out</a>
        </div>
    </div>
    """


def base_page(title, subtitle, content, active_page="dashboard", extra_scripts=""):
    nav = nav_html(active_page) if require_login() else ""

    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{title}</title>
        <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
        <style>
            * {{
                box-sizing: border-box;
                margin: 0;
                padding: 0;
            }}

            body {{
                font-family: Arial, sans-serif;
                background: #eef3f8;
                color: #1c1c1c;
            }}

            .container {{
                width: 92%;
                max-width: 1450px;
                margin: 24px auto 40px;
            }}

            .topbar {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 18px;
                padding: 18px 24px;
                background: #0f2742;
                border-radius: 20px;
                margin-bottom: 20px;
                flex-wrap: wrap;
            }}

            .brand-wrap {{
                display: flex;
                align-items: center;
                gap: 12px;
            }}

            .logo-box {{
                width: 48px;
                height: 48px;
                border-radius: 14px;
                background: linear-gradient(135deg, #2f80ed, #143d6b);
                color: white;
                display: flex;
                align-items: center;
                justify-content: center;
                font-weight: 800;
                font-size: 18px;
            }}

            .brand-title {{
                color: white;
                font-size: 24px;
                font-weight: 800;
                line-height: 1;
            }}

            .brand-sub {{
                color: #bfd2e7;
                font-size: 12px;
                margin-top: 4px;
            }}

            .nav-links {{
                display: flex;
                gap: 10px;
                flex-wrap: wrap;
            }}

            .nav-link {{
                color: #dbe7f5;
                text-decoration: none;
                padding: 10px 14px;
                border-radius: 12px;
                font-weight: 700;
            }}

            .nav-link:hover,
            .nav-link.active {{
                background: #1c4a7d;
                color: white;
            }}

            .topbar-actions {{
                display: flex;
                gap: 10px;
                flex-wrap: wrap;
                align-items: center;
            }}

            .avatar {{
                width: 42px;
                height: 42px;
                border-radius: 50%;
                background: #1c4a7d;
                color: white;
                display: flex;
                align-items: center;
                justify-content: center;
                font-weight: 800;
            }}

            .top-btn {{
                text-decoration: none;
                background: #143d6b;
                color: white;
                padding: 11px 16px;
                border-radius: 12px;
                font-weight: 700;
            }}

            .top-btn:hover {{
                background: #0f2e50;
            }}

            .export-btn {{
                background: #2c7a4b;
            }}

            .export-btn:hover {{
                background: #215c39;
            }}

            .menu-toggle {{
                display: none;
                background: #1c4a7d;
                color: white;
                border: none;
                border-radius: 10px;
                padding: 10px 14px;
                font-size: 20px;
                cursor: pointer;
            }}

            .hero {{
                background: linear-gradient(135deg, #143d6b, #255b94);
                color: white;
                border-radius: 28px;
                padding: 40px 34px;
                box-shadow: 0 10px 24px rgba(0,0,0,0.12);
                margin-bottom: 24px;
            }}

            .hero h1 {{
                font-size: 48px;
                font-weight: 800;
                margin-bottom: 12px;
                line-height: 1.05;
            }}

            .hero p {{
                font-size: 18px;
                opacity: 0.96;
            }}

            .grid-4 {{
                display: grid;
                grid-template-columns: repeat(4, 1fr);
                gap: 18px;
                margin-bottom: 24px;
            }}

            .grid-2 {{
                display: grid;
                grid-template-columns: 2fr 1fr;
                gap: 24px;
                margin-bottom: 24px;
            }}

            .grid-half {{
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 24px;
                margin-bottom: 24px;
            }}

            .card {{
                background: white;
                border-radius: 20px;
                padding: 26px;
                box-shadow: 0 6px 16px rgba(0,0,0,0.08);
            }}

            .section-title {{
                font-size: 24px;
                font-weight: 800;
                margin-bottom: 20px;
                color: #143d6b;
            }}

            .stat-title {{
                font-size: 14px;
                color: #6b7280;
                margin-bottom: 10px;
                text-transform: uppercase;
                letter-spacing: 0.4px;
            }}

            .stat-value {{
                font-size: 34px;
                font-weight: 800;
                color: #143d6b;
                margin-bottom: 8px;
            }}

            .stat-sub {{
                color: #4b5563;
                font-size: 14px;
            }}

            form {{
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 18px 22px;
            }}

            .field-group {{
                display: flex;
                flex-direction: column;
                gap: 8px;
            }}

            .field-group label {{
                font-size: 14px;
                font-weight: 700;
                color: #143d6b;
            }}

            input, select, textarea {{
                width: 100%;
                padding: 15px 16px;
                border: 1px solid #d1d5db;
                border-radius: 14px;
                font-size: 15px;
                background: #fafafa;
                outline: none;
            }}

            textarea {{
                min-height: 120px;
                resize: vertical;
            }}

            .full {{
                grid-column: span 2;
            }}

            input:focus, select:focus, textarea:focus {{
                border-color: #255b94;
                box-shadow: 0 0 0 3px rgba(37,91,148,0.12);
            }}

            button {{
                background: #143d6b;
                color: white;
                border: none;
                border-radius: 14px;
                padding: 15px 24px;
                font-size: 16px;
                font-weight: 700;
                cursor: pointer;
            }}

            button:hover {{
                background: #0f2e50;
            }}

            .secondary-btn {{
                display: inline-block;
                text-decoration: none;
                background: #eef4fa;
                color: #143d6b;
                padding: 10px 14px;
                border-radius: 12px;
                font-weight: 700;
                margin-right: 8px;
            }}

            .danger-btn {{
                display: inline-block;
                text-decoration: none;
                background: #b91c1c;
                color: white;
                padding: 10px 14px;
                border-radius: 12px;
                font-weight: 700;
            }}

            .note-box {{
                background: #f5f8fc;
                padding: 18px;
                border-radius: 16px;
                margin-top: 18px;
                border-left: 5px solid #255b94;
                color: #374151;
                font-size: 16px;
            }}

            .progress-block {{
                margin-bottom: 24px;
            }}

            .progress-label {{
                display: flex;
                justify-content: space-between;
                margin-bottom: 8px;
                font-size: 15px;
                color: #374151;
            }}

            .progress-bar {{
                width: 100%;
                height: 14px;
                background: #e5e7eb;
                border-radius: 999px;
                overflow: hidden;
            }}

            .progress-fill {{
                height: 100%;
                background: linear-gradient(90deg, #1f5e9c, #4f8fcb);
                border-radius: 999px;
            }}

            .record {{
                display: flex;
                justify-content: space-between;
                padding: 15px 0;
                border-bottom: 1px solid #e5e7eb;
                font-size: 15px;
            }}

            .record:last-child {{
                border-bottom: none;
            }}

            .record span:first-child {{
                color: #6b7280;
            }}

            .record span:last-child {{
                font-weight: 700;
                color: #143d6b;
            }}

            table {{
                width: 100%;
                border-collapse: collapse;
            }}

            th, td {{
                text-align: left;
                padding: 14px 10px;
                border-bottom: 1px solid #e5e7eb;
                font-size: 15px;
                vertical-align: top;
            }}

            th {{
                color: #6b7280;
                font-size: 13px;
                text-transform: uppercase;
            }}

            .badge {{
                display: inline-block;
                background: #e8f1fb;
                color: #143d6b;
                padding: 6px 10px;
                border-radius: 999px;
                font-size: 13px;
                font-weight: 700;
            }}

            .chart-wrap {{
                position: relative;
                height: 340px;
            }}

            .filter-bar {{
                display: flex;
                gap: 10px;
                margin-bottom: 18px;
                flex-wrap: wrap;
            }}

            .filter-btn {{
                text-decoration: none;
                padding: 10px 14px;
                border-radius: 12px;
                background: #eef4fa;
                color: #143d6b;
                font-weight: 700;
            }}

            .filter-btn.active {{
                background: #143d6b;
                color: white;
            }}

            .popup-overlay {{
                position: fixed;
                inset: 0;
                background: rgba(0,0,0,0.35);
                display: none;
                align-items: center;
                justify-content: center;
                z-index: 999;
                padding: 20px;
            }}

            .popup-card {{
                background: white;
                max-width: 460px;
                width: 100%;
                border-radius: 22px;
                padding: 28px;
                box-shadow: 0 16px 30px rgba(0,0,0,0.18);
                text-align: center;
            }}

            .popup-card h3 {{
                color: #143d6b;
                margin-bottom: 12px;
                font-size: 28px;
            }}

            .popup-card p {{
                color: #374151;
                font-size: 18px;
                line-height: 1.5;
                margin-bottom: 20px;
            }}

            .landing-wrap {{
                min-height: 100vh;
                display: flex;
                justify-content: center;
                align-items: center;
                padding: 40px;
            }}

            .landing-card {{
                width: 100%;
                max-width: 1100px;
                background: white;
                border-radius: 28px;
                box-shadow: 0 14px 35px rgba(0,0,0,0.12);
                overflow: hidden;
                display: grid;
                grid-template-columns: 1.2fr 0.8fr;
            }}

            .landing-left {{
                background: linear-gradient(135deg, #143d6b, #255b94);
                color: white;
                padding: 60px 50px;
            }}

            .landing-left h1 {{
                font-size: 56px;
                line-height: 1.05;
                margin-bottom: 20px;
            }}

            .landing-left p {{
                font-size: 20px;
                line-height: 1.6;
                margin-bottom: 18px;
                opacity: 0.96;
            }}

            .landing-right {{
                padding: 50px 40px;
                display: flex;
                flex-direction: column;
                justify-content: center;
            }}

            .landing-right h2 {{
                font-size: 32px;
                margin-bottom: 10px;
                color: #143d6b;
            }}

            .landing-right p {{
                color: #555;
                margin-bottom: 30px;
            }}

            .button-group {{
                display: flex;
                flex-direction: column;
                gap: 16px;
            }}

            .btn {{
                text-decoration: none;
                text-align: center;
                padding: 16px;
                border-radius: 14px;
                font-size: 17px;
                font-weight: 700;
            }}

            .btn-primary {{
                background: #143d6b;
                color: white;
            }}

            .btn-secondary {{
                background: #eef4fa;
                color: #143d6b;
            }}

            .auth-wrap {{
                display: flex;
                justify-content: center;
                align-items: center;
                min-height: 100vh;
                padding: 24px;
            }}

            .auth-card {{
                width: 100%;
                max-width: 460px;
                background: white;
                padding: 36px;
                border-radius: 22px;
                box-shadow: 0 10px 24px rgba(0,0,0,0.1);
            }}

            .auth-card h1 {{
                color: #143d6b;
                margin-bottom: 10px;
            }}

            .auth-card p {{
                color: #666;
                margin-bottom: 24px;
            }}

            .auth-card input {{
                margin-bottom: 14px;
            }}

            .message {{
                color: #b91c1c;
                margin-bottom: 14px;
                font-weight: 700;
            }}

            .link {{
                margin-top: 18px;
                text-align: center;
            }}

            .link a {{
                color: #143d6b;
                text-decoration: none;
                font-weight: 700;
            }}

            @media (max-width: 1200px) {{
                .grid-4 {{
                    grid-template-columns: repeat(2, 1fr);
                }}
                .grid-2,
                .grid-half,
                .landing-card {{
                    grid-template-columns: 1fr;
                }}
                .hero h1,
                .landing-left h1 {{
                    font-size: 42px;
                }}
            }}

            @media (max-width: 900px) {{
                .menu-toggle {{
                    display: inline-block;
                }}

                .nav-links {{
                    display: none;
                    width: 100%;
                    flex-direction: column;
                }}

                .nav-links.show {{
                    display: flex;
                }}

                .topbar {{
                    align-items: flex-start;
                }}
            }}

            @media (max-width: 700px) {{
                .grid-4 {{
                    grid-template-columns: 1fr;
                }}

                form {{
                    grid-template-columns: 1fr;
                }}

                .full {{
                    grid-column: span 1;
                }}

                .hero h1 {{
                    font-size: 34px;
                }}
            }}
        </style>
    </head>
    <body>
        <div class="container">
            {nav}
            <div class="hero">
                <h1>{title}</h1>
                <p>{subtitle}</p>
            </div>
            {content}
        </div>

        <script>
            function toggleMenu() {{
                const menu = document.getElementById("navMenu");
                if (menu) {{
                    menu.classList.toggle("show");
                }}
            }}
        </script>
        {extra_scripts}
    </body>
    </html>
    """


@app.route("/")
def landing():
    if require_login():
        return redirect(url_for("dashboard"))

    html = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Fitness Progress Tracker</title>
        <style>
            * { box-sizing: border-box; margin: 0; padding: 0; }
            body { font-family: Arial, sans-serif; background: linear-gradient(135deg, #eaf1f8, #dce8f4); }
            .landing-wrap { min-height: 100vh; display: flex; justify-content: center; align-items: center; padding: 40px; }
            .landing-card { width: 100%; max-width: 1100px; background: white; border-radius: 28px; box-shadow: 0 14px 35px rgba(0,0,0,0.12); overflow: hidden; display: grid; grid-template-columns: 1.2fr 0.8fr; }
            .landing-left { background: linear-gradient(135deg, #143d6b, #255b94); color: white; padding: 60px 50px; }
            .landing-left h1 { font-size: 56px; line-height: 1.05; margin-bottom: 20px; }
            .landing-left p { font-size: 20px; line-height: 1.6; margin-bottom: 18px; opacity: 0.96; }
            .landing-right { padding: 50px 40px; display: flex; flex-direction: column; justify-content: center; }
            .landing-right h2 { font-size: 32px; margin-bottom: 10px; color: #143d6b; }
            .landing-right p { color: #555; margin-bottom: 30px; }
            .button-group { display: flex; flex-direction: column; gap: 16px; }
            .btn { text-decoration: none; text-align: center; padding: 16px; border-radius: 14px; font-size: 17px; font-weight: 700; }
            .btn-primary { background: #143d6b; color: white; }
            .btn-secondary { background: #eef4fa; color: #143d6b; }
            @media (max-width: 900px) { .landing-card { grid-template-columns: 1fr; } .landing-left h1 { font-size: 42px; } }
        </style>
    </head>
    <body>
        <div class="landing-wrap">
            <div class="landing-card">
                <div class="landing-left">
                    <h1>Fitness Progress Tracker</h1>
                    <p>Created by Sal Figueroa as a personal fitness dashboard focused on performance, consistency, and progress.</p>
                    <p>Track workouts, see charts, review history, manage goals, and export your data.</p>
                </div>
                <div class="landing-right">
                    <h2>Welcome</h2>
                    <p>Create an account or log in to access your personal dashboard.</p>
                    <div class="button-group">
                        <a class="btn btn-primary" href="/signup">Create Account</a>
                        <a class="btn btn-secondary" href="/login">Log In</a>
                    </div>
                </div>
            </div>
        </div>
    </body>
    </html>
    """
    return render_template_string(html)


@app.route("/signup", methods=["GET", "POST"])
def signup():
    message = ""

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "").strip()

        if not name or not email or not password:
            message = "Please fill in all fields."
        else:
            conn = get_db_connection()
            existing_user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if existing_user:
                message = "That email is already registered."
            else:
                hashed_password = generate_password_hash(password)
                conn.execute("INSERT INTO users (name, email, password) VALUES (?, ?, ?)", (name, email, hashed_password))
                conn.commit()
                conn.close()
                return redirect(url_for("login"))
            conn.close()

    html = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Sign Up</title>
        <style>
            body {{ font-family: Arial, sans-serif; background: #eef3f8; }}
            .auth-wrap {{ display: flex; justify-content: center; align-items: center; min-height: 100vh; padding: 24px; }}
            .auth-card {{ width: 100%; max-width: 460px; background: white; padding: 36px; border-radius: 22px; box-shadow: 0 10px 24px rgba(0,0,0,0.1); }}
            .auth-card h1 {{ color: #143d6b; margin-bottom: 10px; }}
            .auth-card p {{ color: #666; margin-bottom: 24px; }}
            .auth-card input {{ width: 100%; padding: 14px; margin-bottom: 14px; border: 1px solid #d1d5db; border-radius: 12px; font-size: 16px; }}
            .auth-card button {{ width: 100%; padding: 14px; background: #143d6b; color: white; border: none; border-radius: 12px; font-size: 16px; font-weight: 700; cursor: pointer; }}
            .message {{ color: #b91c1c; margin-bottom: 14px; font-weight: 700; }}
            .link {{ margin-top: 18px; text-align: center; }}
            .link a {{ color: #143d6b; text-decoration: none; font-weight: 700; }}
        </style>
    </head>
    <body>
        <div class="auth-wrap">
            <div class="auth-card">
                <h1>Create Account</h1>
                <p>Sign up to start tracking your fitness data.</p>
                <div class="message">{message}</div>
                <form method="POST">
                    <input type="text" name="name" placeholder="Full Name">
                    <input type="email" name="email" placeholder="Email Address">
                    <input type="password" name="password" placeholder="Password">
                    <button type="submit">Create Account</button>
                </form>
                <div class="link"><a href="/login">Already have an account? Log in</a></div>
            </div>
        </div>
    </body>
    </html>
    """
    return render_template_string(html)


@app.route("/login", methods=["GET", "POST"])
def login():
    message = ""

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "").strip()

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("dashboard"))
        else:
            message = "Invalid email or password."

    html = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Log In</title>
        <style>
            body {{ font-family: Arial, sans-serif; background: #eef3f8; }}
            .auth-wrap {{ display: flex; justify-content: center; align-items: center; min-height: 100vh; padding: 24px; }}
            .auth-card {{ width: 100%; max-width: 460px; background: white; padding: 36px; border-radius: 22px; box-shadow: 0 10px 24px rgba(0,0,0,0.1); }}
            .auth-card h1 {{ color: #143d6b; margin-bottom: 10px; }}
            .auth-card p {{ color: #666; margin-bottom: 24px; }}
            .auth-card input {{ width: 100%; padding: 14px; margin-bottom: 14px; border: 1px solid #d1d5db; border-radius: 12px; font-size: 16px; }}
            .auth-card button {{ width: 100%; padding: 14px; background: #143d6b; color: white; border: none; border-radius: 12px; font-size: 16px; font-weight: 700; cursor: pointer; }}
            .message {{ color: #b91c1c; margin-bottom: 14px; font-weight: 700; }}
            .link {{ margin-top: 18px; text-align: center; }}
            .link a {{ color: #143d6b; text-decoration: none; font-weight: 700; }}
        </style>
    </head>
    <body>
        <div class="auth-wrap">
            <div class="auth-card">
                <h1>Log In</h1>
                <p>Access your personal dashboard.</p>
                <div class="message">{message}</div>
                <form method="POST">
                    <input type="email" name="email" placeholder="Email Address">
                    <input type="password" name="password" placeholder="Password">
                    <button type="submit">Log In</button>
                </form>
                <div class="link"><a href="/signup">Need an account? Sign up</a></div>
            </div>
        </div>
    </body>
    </html>
    """
    return render_template_string(html)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/export")
def export_data():
    if not require_login():
        return redirect(url_for("login"))

    user_id = session["user_id"]
    entries = list(reversed(get_user_entries(user_id)))

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Workout Date", "Workout", "Miles", "Weight", "Calories", "Pace", "Notes"])

    for entry in entries:
        writer.writerow([
            entry["workout_date"] or entry["created_at"][:10],
            entry["workout"],
            entry["miles"],
            entry["weight"],
            entry["calories"],
            entry["pace"],
            entry["notes"]
        ])

    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=fitness_progress_tracker_export.csv"
    response.headers["Content-type"] = "text/csv"
    return response


@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if not require_login():
        return redirect(url_for("login"))

    user_id = session["user_id"]
    user_name = session.get("user_name", "User")

    motivational_comments = [
        "Great work. Every workout moves you forward.",
        "You showed up today. That matters.",
        "Progress is built one session at a time.",
        "Strong effort. Keep stacking good days.",
        "You are building discipline, not just fitness.",
        "Another workout logged. Stay consistent.",
        "You are getting better every time you show up.",
        "Keep pushing. Your future self will thank you."
    ]

    if request.method == "POST":
        workout_date = request.form.get("workout_date", "")
        workout = request.form.get("workout", "")
        miles = request.form.get("miles", "")
        weight = request.form.get("weight", "")
        calories = request.form.get("calories", "")
        pace = request.form.get("pace", "")
        notes = request.form.get("notes", "")

        conn = get_db_connection()
        conn.execute("""
            INSERT INTO fitness_entries (user_id, workout, miles, weight, calories, pace, notes, workout_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, workout, miles or 0, weight or 0, calories or 0, pace, notes, workout_date))
        conn.commit()
        conn.close()

        session["motivation_message"] = random.choice(motivational_comments)
        return redirect(url_for("dashboard"))

    entries = get_user_entries(user_id)
    latest = entries[0] if entries else None
    goals = get_or_create_goals(user_id)

    workout_display = latest["workout"] if latest and latest["workout"] else "--"
    miles_num = float(latest["miles"]) if latest and latest["miles"] is not None else 0
    weight_num = float(latest["weight"]) if latest and latest["weight"] is not None else 0
    calories_num = int(latest["calories"]) if latest and latest["calories"] is not None else 0
    pace_display = latest["pace"] if latest and latest["pace"] else "--"
    notes_display = latest["notes"] if latest and latest["notes"] else "--"

    weekly_goal = float(goals["weekly_miles_goal"] or 20)
    calorie_goal = int(goals["calorie_goal"] or 3000)
    target_weight = float(goals["target_weight"] or 190)

    weekly_progress = min((miles_num / weekly_goal) * 100, 100) if miles_num and weekly_goal else 0
    calorie_progress = min((calories_num / calorie_goal) * 100, 100) if calories_num and calorie_goal else 0

    longest_run = max([float(e["miles"] or 0) for e in entries], default=0)
    total_entries = len(entries)
    total_calories = sum([int(e["calories"] or 0) for e in entries]) if entries else 0

    content = f"""
    <div class="grid-4">
        <div class="card">
            <div class="stat-title">Today's Workout</div>
            <div class="stat-value">{workout_display}</div>
            <div class="stat-sub">Primary training session</div>
        </div>

        <div class="card">
            <div class="stat-title">Miles Completed</div>
            <div class="stat-value">{miles_num if latest else "--"}</div>
            <div class="stat-sub">Distance logged today</div>
        </div>

        <div class="card">
            <div class="stat-title">Calories Burned</div>
            <div class="stat-value">{calories_num if latest else "--"}</div>
            <div class="stat-sub">Energy burned today</div>
        </div>

        <div class="card">
            <div class="stat-title">Current Weight</div>
            <div class="stat-value">{weight_num if latest else "--"}</div>
            <div class="stat-sub">Latest weigh-in</div>
        </div>
    </div>

    <div class="grid-2">
        <div class="card">
            <div class="section-title">Log New Activity</div>
            <form method="POST">
                <div class="field-group">
                    <label for="workout_date">Workout Date</label>
                    <input id="workout_date" type="date" name="workout_date" value="{datetime.today().strftime('%Y-%m-%d')}">
                </div>

                <div class="field-group">
                    <label for="workout">Workout Type</label>
                    <select id="workout" name="workout">
                        <option value="">Select Activity</option>
                        <option value="Running">Running</option>
                        <option value="Walking">Walking</option>
                        <option value="Cycling">Cycling</option>
                        <option value="Strength Training">Strength Training</option>
                        <option value="Boxing">Boxing</option>
                        <option value="Jump Rope">Jump Rope</option>
                        <option value="HIIT">HIIT</option>
                        <option value="Rest Day">Rest Day</option>
                    </select>
                </div>

                <div class="field-group">
                    <label for="miles">Distance (Miles)</label>
                    <input id="miles" type="text" name="miles" placeholder="Enter miles">
                </div>

                <div class="field-group">
                    <label for="weight">Current Weight</label>
                    <input id="weight" type="text" name="weight" placeholder="Enter weight">
                </div>

                <div class="field-group">
                    <label for="calories">Calories Burned</label>
                    <input id="calories" type="text" name="calories" placeholder="Enter calories burned">
                </div>

                <div class="field-group">
                    <label for="pace">Average Pace</label>
                    <input id="pace" type="text" name="pace" placeholder="Enter average pace">
                </div>

                <div class="field-group full">
                    <label for="notes">Workout Notes</label>
                    <textarea id="notes" name="notes" placeholder="Add workout notes"></textarea>
                </div>

                <div class="full">
                    <button type="submit">Update Dashboard</button>
                </div>
            </form>

            <div class="note-box">
                <strong>Latest Note:</strong> {notes_display}
            </div>
        </div>

        <div class="card">
            <div class="section-title">Goal Progress</div>

            <div class="progress-block">
                <div class="progress-label">
                    <span>Weekly Miles Goal</span>
                    <span>{miles_num:.1f} / {weekly_goal}</span>
                </div>
                <div class="progress-bar">
                    <div class="progress-fill" style="width:{weekly_progress}%;"></div>
                </div>
            </div>

            <div class="progress-block">
                <div class="progress-label">
                    <span>Calories Burn Goal</span>
                    <span>{calories_num} / {calorie_goal}</span>
                </div>
                <div class="progress-bar">
                    <div class="progress-fill" style="width:{calorie_progress}%;"></div>
                </div>
            </div>

            <div class="record">
                <span>Average Pace</span>
                <span>{pace_display}</span>
            </div>
            <div class="record">
                <span>Training Status</span>
                <span>{"On Track" if latest else "--"}</span>
            </div>
            <div class="record">
                <span>Current Streak</span>
                <span>{len(entries)} Days</span>
            </div>
            <div class="record">
                <span>Total Entries</span>
                <span>{total_entries}</span>
            </div>
            <div class="record">
                <span>Longest Run</span>
                <span>{longest_run}</span>
            </div>
            <div class="record">
                <span>Total Calories Logged</span>
                <span>{total_calories}</span>
            </div>
            <div class="record">
                <span>Target Weight</span>
                <span>{target_weight}</span>
            </div>
        </div>
    </div>
    """

    motivation_message = session.pop("motivation_message", "")

    scripts = f"""
    <div class="popup-overlay" id="motivationPopup">
        <div class="popup-card">
            <h3>Workout Logged</h3>
            <p>{motivation_message}</p>
            <button onclick="closePopup()">Keep Going</button>
        </div>
    </div>
    <script>
        function closePopup() {{
            document.getElementById("motivationPopup").style.display = "none";
        }}
        const motivationMessage = {json.dumps(motivation_message)};
        if (motivationMessage) {{
            document.getElementById("motivationPopup").style.display = "flex";
        }}
    </script>
    """

    return render_template_string(
        base_page(
            "Fitness Progress Tracker",
            f"Welcome back, {user_name}. Log your workout and track your progress.",
            content,
            active_page="dashboard",
            extra_scripts=scripts
        )
    )


@app.route("/history")
def history():
    if not require_login():
        return redirect(url_for("login"))

    user_id = session["user_id"]
    entries = get_user_entries(user_id)

    rows = ""
    for entry in entries:
        entry_date = entry["workout_date"] or entry["created_at"][:10]
        rows += f"""
        <tr>
            <td>{entry_date}</td>
            <td>{entry["workout"] or "--"}</td>
            <td>{entry["miles"] or 0}</td>
            <td>{entry["weight"] or 0}</td>
            <td>{entry["calories"] or 0}</td>
            <td>{entry["pace"] or "--"}</td>
            <td>{entry["notes"] or "--"}</td>
            <td>
                <a class="secondary-btn" href="/history/edit/{entry["id"]}">Edit</a>
                <a class="danger-btn" href="/history/delete/{entry["id"]}" onclick="return confirm('Delete this workout?');">Delete</a>
            </td>
        </tr>
        """

    if not rows:
        rows = """
        <tr>
            <td>--</td><td>--</td><td>--</td><td>--</td><td>--</td><td>--</td><td>--</td><td>--</td>
        </tr>
        """

    content = f"""
    <div class="card">
        <div class="section-title">Workout History</div>
        <table>
            <thead>
                <tr>
                    <th>Date</th>
                    <th>Workout</th>
                    <th>Miles</th>
                    <th>Weight</th>
                    <th>Calories</th>
                    <th>Pace</th>
                    <th>Notes</th>
                    <th>Actions</th>
                </tr>
            </thead>
            <tbody>
                {rows}
            </tbody>
        </table>
    </div>
    """
    return render_template_string(base_page("Workout History", "Review, edit, and delete saved workout entries.", content, active_page="history"))


@app.route("/history/edit/<int:entry_id>", methods=["GET", "POST"])
def edit_history(entry_id):
    if not require_login():
        return redirect(url_for("login"))

    user_id = session["user_id"]
    conn = get_db_connection()
    entry = conn.execute("SELECT * FROM fitness_entries WHERE id = ? AND user_id = ?", (entry_id, user_id)).fetchone()

    if not entry:
        conn.close()
        return redirect(url_for("history"))

    if request.method == "POST":
        workout_date = request.form.get("workout_date", "")
        workout = request.form.get("workout", "")
        miles = request.form.get("miles", "")
        weight = request.form.get("weight", "")
        calories = request.form.get("calories", "")
        pace = request.form.get("pace", "")
        notes = request.form.get("notes", "")

        conn.execute("""
            UPDATE fitness_entries
            SET workout_date = ?, workout = ?, miles = ?, weight = ?, calories = ?, pace = ?, notes = ?
            WHERE id = ? AND user_id = ?
        """, (workout_date, workout, miles or 0, weight or 0, calories or 0, pace, notes, entry_id, user_id))
        conn.commit()
        conn.close()
        return redirect(url_for("history"))

    conn.close()

    selected = entry["workout"] or ""
    options = ["Running", "Walking", "Cycling", "Strength Training", "Boxing", "Jump Rope", "HIIT", "Rest Day"]
    option_html = '<option value="">Select Activity</option>'
    for opt in options:
        sel = "selected" if opt == selected else ""
        option_html += f'<option value="{opt}" {sel}>{opt}</option>'

    content = f"""
    <div class="card">
        <div class="section-title">Edit Workout Entry</div>
        <form method="POST">
            <div class="field-group">
                <label>Workout Date</label>
                <input type="date" name="workout_date" value="{entry["workout_date"] or entry["created_at"][:10]}">
            </div>

            <div class="field-group">
                <label>Workout Type</label>
                <select name="workout">
                    {option_html}
                </select>
            </div>

            <div class="field-group">
                <label>Distance (Miles)</label>
                <input type="text" name="miles" value="{entry["miles"] or ''}">
            </div>

            <div class="field-group">
                <label>Current Weight</label>
                <input type="text" name="weight" value="{entry["weight"] or ''}">
            </div>

            <div class="field-group">
                <label>Calories Burned</label>
                <input type="text" name="calories" value="{entry["calories"] or ''}">
            </div>

            <div class="field-group">
                <label>Average Pace</label>
                <input type="text" name="pace" value="{entry["pace"] or ''}">
            </div>

            <div class="field-group full">
                <label>Workout Notes</label>
                <textarea name="notes">{entry["notes"] or ""}</textarea>
            </div>

            <div class="full">
                <button type="submit">Save Changes</button>
                <a class="secondary-btn" href="/history">Cancel</a>
            </div>
        </form>
    </div>
    """
    return render_template_string(base_page("Edit Workout", "Update an existing workout entry.", content, active_page="history"))


@app.route("/history/delete/<int:entry_id>")
def delete_history(entry_id):
    if not require_login():
        return redirect(url_for("login"))

    user_id = session["user_id"]
    conn = get_db_connection()
    conn.execute("DELETE FROM fitness_entries WHERE id = ? AND user_id = ?", (entry_id, user_id))
    conn.commit()
    conn.close()
    return redirect(url_for("history"))


@app.route("/charts")
def charts():
    if not require_login():
        return redirect(url_for("login"))

    user_id = session["user_id"]
    range_filter = request.args.get("range", "30")
    entries = list(reversed(get_filtered_entries(user_id, range_filter)))

    chart_labels = [(e["workout_date"] or e["created_at"][:10]) for e in entries]
    chart_miles = [float(e["miles"] or 0) for e in entries]
    chart_calories = [int(e["calories"] or 0) for e in entries]
    chart_weight = [float(e["weight"] or 0) for e in entries]

    def active_btn(val):
        return "filter-btn active" if range_filter == val else "filter-btn"

    content = f"""
    <div class="filter-bar">
        <a class="{active_btn('7')}" href="/charts?range=7">Last 7 Days</a>
        <a class="{active_btn('30')}" href="/charts?range=30">Last 30 Days</a>
        <a class="{active_btn('all')}" href="/charts?range=all">All Time</a>
    </div>

    <div class="grid-half">
        <div class="card">
            <div class="section-title">Distance Trend</div>
            <div class="chart-wrap"><canvas id="distanceChart"></canvas></div>
        </div>
        <div class="card">
            <div class="section-title">Calories Trend</div>
            <div class="chart-wrap"><canvas id="calorieChart"></canvas></div>
        </div>
    </div>

    <div class="card">
        <div class="section-title">Weight Trend</div>
        <div class="chart-wrap"><canvas id="weightChart"></canvas></div>
    </div>
    """

    scripts = f"""
    <script>
        const chartLabels = {json.dumps(chart_labels)};
        const milesData = {json.dumps(chart_miles)};
        const calorieData = {json.dumps(chart_calories)};
        const weightData = {json.dumps(chart_weight)};

        new Chart(document.getElementById("distanceChart"), {{
            type: "line",
            data: {{
                labels: chartLabels,
                datasets: [{{
                    label: "Miles",
                    data: milesData,
                    borderColor: "#143d6b",
                    backgroundColor: "rgba(20, 61, 107, 0.15)",
                    tension: 0.35,
                    fill: true
                }}]
            }},
            options: {{ responsive: true, maintainAspectRatio: false }}
        }});

        new Chart(document.getElementById("calorieChart"), {{
            type: "line",
            data: {{
                labels: chartLabels,
                datasets: [{{
                    label: "Calories",
                    data: calorieData,
                    borderColor: "#2c7a4b",
                    backgroundColor: "rgba(44, 122, 75, 0.15)",
                    tension: 0.35,
                    fill: true
                }}]
            }},
            options: {{ responsive: true, maintainAspectRatio: false }}
        }});

        new Chart(document.getElementById("weightChart"), {{
            type: "line",
            data: {{
                labels: chartLabels,
                datasets: [{{
                    label: "Weight",
                    data: weightData,
                    borderColor: "#8b5cf6",
                    backgroundColor: "rgba(139, 92, 246, 0.15)",
                    tension: 0.35,
                    fill: true
                }}]
            }},
            options: {{ responsive: true, maintainAspectRatio: false }}
        }});
    </script>
    """
    return render_template_string(base_page("Progress Charts", "Visualize workout performance over time.", content, active_page="charts", extra_scripts=scripts))


@app.route("/goals", methods=["GET", "POST"])
def goals():
    if not require_login():
        return redirect(url_for("login"))

    user_id = session["user_id"]

    if request.method == "POST":
        weekly_miles_goal = request.form.get("weekly_miles_goal", "20")
        calorie_goal = request.form.get("calorie_goal", "3000")
        target_weight = request.form.get("target_weight", "190")

        conn = get_db_connection()
        existing = conn.execute("SELECT * FROM user_goals WHERE user_id = ?", (user_id,)).fetchone()
        if existing:
            conn.execute("""
                UPDATE user_goals
                SET weekly_miles_goal = ?, calorie_goal = ?, target_weight = ?
                WHERE user_id = ?
            """, (weekly_miles_goal or 20, calorie_goal or 3000, target_weight or 190, user_id))
        else:
            conn.execute("""
                INSERT INTO user_goals (user_id, weekly_miles_goal, calorie_goal, target_weight)
                VALUES (?, ?, ?, ?)
            """, (user_id, weekly_miles_goal or 20, calorie_goal or 3000, target_weight or 190))
        conn.commit()
        conn.close()
        return redirect(url_for("goals"))

    goals_row = get_or_create_goals(user_id)
    entries = get_user_entries(user_id)
    latest = entries[0] if entries else None
    miles_num = float(latest["miles"]) if latest and latest["miles"] is not None else 0
    calories_num = int(latest["calories"]) if latest and latest["calories"] is not None else 0
    weight_num = float(latest["weight"]) if latest and latest["weight"] is not None else 0

    weekly_goal = float(goals_row["weekly_miles_goal"] or 20)
    calorie_goal = int(goals_row["calorie_goal"] or 3000)
    target_weight = float(goals_row["target_weight"] or 190)

    weekly_progress = min((miles_num / weekly_goal) * 100, 100) if weekly_goal else 0
    calorie_progress = min((calories_num / calorie_goal) * 100, 100) if calorie_goal else 0

    weight_to_goal = round(weight_num - target_weight, 1) if weight_num else "--"

    content = f"""
    <div class="grid-half">
        <div class="card">
            <div class="section-title">Update Goals</div>
            <form method="POST">
                <div class="field-group">
                    <label>Weekly Miles Goal</label>
                    <input type="text" name="weekly_miles_goal" value="{weekly_goal}">
                </div>

                <div class="field-group">
                    <label>Calories Burn Goal</label>
                    <input type="text" name="calorie_goal" value="{calorie_goal}">
                </div>

                <div class="field-group full">
                    <label>Target Weight</label>
                    <input type="text" name="target_weight" value="{target_weight}">
                </div>

                <div class="full">
                    <button type="submit">Save Goals</button>
                </div>
            </form>
        </div>

        <div class="card">
            <div class="section-title">Goal Progress</div>

            <div class="progress-block">
                <div class="progress-label">
                    <span>Weekly Miles Goal</span>
                    <span>{miles_num:.1f} / {weekly_goal}</span>
                </div>
                <div class="progress-bar">
                    <div class="progress-fill" style="width:{weekly_progress}%;"></div>
                </div>
            </div>

            <div class="progress-block">
                <div class="progress-label">
                    <span>Calories Burn Goal</span>
                    <span>{calories_num} / {calorie_goal}</span>
                </div>
                <div class="progress-bar">
                    <div class="progress-fill" style="width:{calorie_progress}%;"></div>
                </div>
            </div>

            <div class="record">
                <span>Current Weight</span>
                <span>{weight_num if latest else "--"}</span>
            </div>
            <div class="record">
                <span>Target Weight</span>
                <span>{target_weight}</span>
            </div>
            <div class="record">
                <span>Difference to Goal</span>
                <span>{weight_to_goal}</span>
            </div>
        </div>
    </div>
    """
    return render_template_string(base_page("Goals", "Track and update your fitness targets.", content, active_page="goals"))


@app.route("/nutrition", methods=["GET", "POST"])
def nutrition():
    if not require_login():
        return redirect(url_for("login"))

    user_id = session["user_id"]

    if request.method == "POST":
        entry_date = request.form.get("entry_date", "")
        meal_name = request.form.get("meal_name", "")
        calories = request.form.get("calories", "")
        protein = request.form.get("protein", "")
        carbs = request.form.get("carbs", "")
        fat = request.form.get("fat", "")
        notes = request.form.get("notes", "")

        conn = get_db_connection()
        conn.execute("""
            INSERT INTO nutrition_entries (user_id, entry_date, meal_name, calories, protein, carbs, fat, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, entry_date, meal_name, calories or 0, protein or 0, carbs or 0, fat or 0, notes))
        conn.commit()
        conn.close()
        return redirect(url_for("nutrition"))

    entries = get_user_nutrition(user_id)
    total_calories = sum([int(e["calories"] or 0) for e in entries]) if entries else 0
    total_protein = round(sum([float(e["protein"] or 0) for e in entries]), 1) if entries else 0

    rows = ""
    for entry in entries[:10]:
        rows += f"""
        <tr>
            <td>{entry["entry_date"] or "--"}</td>
            <td>{entry["meal_name"] or "--"}</td>
            <td>{entry["calories"] or 0}</td>
            <td>{entry["protein"] or 0}</td>
            <td>{entry["carbs"] or 0}</td>
            <td>{entry["fat"] or 0}</td>
            <td>{entry["notes"] or "--"}</td>
        </tr>
        """

    if not rows:
        rows = """
        <tr>
            <td>--</td><td>--</td><td>--</td><td>--</td><td>--</td><td>--</td><td>--</td>
        </tr>
        """

    content = f"""
    <div class="grid-half">
        <div class="card">
            <div class="section-title">Log Nutrition</div>
            <form method="POST">
                <div class="field-group">
                    <label>Date</label>
                    <input type="date" name="entry_date" value="{datetime.today().strftime('%Y-%m-%d')}">
                </div>

                <div class="field-group">
                    <label>Meal Name</label>
                    <input type="text" name="meal_name" placeholder="Breakfast, Lunch, Protein Shake...">
                </div>

                <div class="field-group">
                    <label>Calories</label>
                    <input type="text" name="calories" placeholder="Enter calories">
                </div>

                <div class="field-group">
                    <label>Protein (g)</label>
                    <input type="text" name="protein" placeholder="Enter protein">
                </div>

                <div class="field-group">
                    <label>Carbs (g)</label>
                    <input type="text" name="carbs" placeholder="Enter carbs">
                </div>

                <div class="field-group">
                    <label>Fat (g)</label>
                    <input type="text" name="fat" placeholder="Enter fat">
                </div>

                <div class="field-group full">
                    <label>Notes</label>
                    <textarea name="notes" placeholder="Add notes about this meal"></textarea>
                </div>

                <div class="full">
                    <button type="submit">Save Nutrition Entry</button>
                </div>
            </form>
        </div>

        <div class="card">
            <div class="section-title">Nutrition Summary</div>
            <div class="record">
                <span>Total Nutrition Entries</span>
                <span>{len(entries)}</span>
            </div>
            <div class="record">
                <span>Total Calories Logged</span>
                <span>{total_calories}</span>
            </div>
            <div class="record">
                <span>Total Protein Logged</span>
                <span>{total_protein} g</span>
            </div>
        </div>
    </div>

    <div class="card">
        <div class="section-title">Recent Nutrition Entries</div>
        <table>
            <thead>
                <tr>
                    <th>Date</th>
                    <th>Meal</th>
                    <th>Calories</th>
                    <th>Protein</th>
                    <th>Carbs</th>
                    <th>Fat</th>
                    <th>Notes</th>
                </tr>
            </thead>
            <tbody>
                {rows}
            </tbody>
        </table>
    </div>
    """
    return render_template_string(base_page("Nutrition", "Track meals, calories, and macros.", content, active_page="nutrition"))


@app.route("/account")
def account():
    if not require_login():
        return redirect(url_for("login"))

    name = session.get("user_name", "User")
    user_id = session["user_id"]

    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()

    email = user["email"] if user else "--"

    content = f"""
    <div class="card">
        <div class="section-title">Account Information</div>
        <div class="record">
            <span>Name</span>
            <span>{name}</span>
        </div>
        <div class="record">
            <span>Email</span>
            <span>{email}</span>
        </div>
        <div class="record">
            <span>Product</span>
            <span>Fitness Progress Tracker</span>
        </div>
    </div>
    """
    return render_template_string(base_page("Account", "Manage your personal Fitness Progress Tracker profile.", content, active_page="account"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=3000, debug=True)