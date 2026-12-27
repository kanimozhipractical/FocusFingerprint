from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from database import init_db, get_db
from datetime import datetime, date
import csv
import io
from flask import Response
from datetime import datetime, date, timedelta
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER
from flask import make_response
import sqlite3

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-secret-key-before-deployment"
init_db()

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Enter your name, a valid email and a password with at least 6 characters.", "danger")
            return render_template("register.html")
        db = get_db()
        try:
            db.execute("INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                       (name, email, generate_password_hash(password)))
            db.commit()
        except Exception:
            flash("That email may already be registered. Try logging in.", "danger")
            return render_template("register.html")
        flash("Account created. You can now log in.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("dashboard"))
        flash("Email or password is incorrect.", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    uid = session["user_id"]
    today = date.today().isoformat()
    tasks = db.execute("SELECT * FROM tasks WHERE user_id=? ORDER BY id DESC LIMIT 5", (uid,)).fetchall()
    completed = db.execute("SELECT COUNT(*) AS n FROM tasks WHERE user_id=? AND status='Completed'", (uid,)).fetchone()["n"]
    total = db.execute("SELECT COUNT(*) AS n FROM tasks WHERE user_id=?", (uid,)).fetchone()["n"]
    focus = db.execute("SELECT COALESCE(SUM(duration_minutes),0) AS n FROM focus_sessions WHERE user_id=? AND session_date=?",
                       (uid, today)).fetchone()["n"]
    distractions = db.execute("SELECT COUNT(*) AS n FROM distractions WHERE user_id=? AND distraction_date=?",
                              (uid, today)).fetchone()["n"]
    return render_template("dashboard.html", tasks=tasks, completed=completed, total=total,
                           focus=focus, distractions=distractions)

@app.route("/tasks", methods=["GET", "POST"])
@login_required
def tasks_page():
    db = get_db()
    uid = session["user_id"]
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if title:
            db.execute("INSERT INTO tasks (user_id,title,status,created_at) VALUES (?,?,?,?)",
                       (uid, title, "Pending", datetime.now().isoformat(timespec="minutes")))
            db.commit()
            flash("Task added.", "success")
        return redirect(url_for("tasks_page"))
    tasks = db.execute("SELECT * FROM tasks WHERE user_id=? ORDER BY id DESC", (uid,)).fetchall()
    return render_template("tasks.html", tasks=tasks)

@app.route("/tasks/<int:task_id>/toggle", methods=["POST"])
@login_required
def toggle_task(task_id):
    db = get_db()
    task = db.execute("SELECT * FROM tasks WHERE id=? AND user_id=?", (task_id, session["user_id"])).fetchone()
    if task:
        new_status = "Completed" if task["status"] == "Pending" else "Pending"
        db.execute("UPDATE tasks SET status=? WHERE id=?", (new_status, task_id))
        db.commit()
    return redirect(url_for("tasks_page"))

@app.route("/tasks/<int:task_id>/delete", methods=["POST"])
@login_required
def delete_task(task_id):
    db = get_db()
    db.execute("DELETE FROM tasks WHERE id=? AND user_id=?", (task_id, session["user_id"]))
    db.commit()
    flash("Task deleted.", "success")
    return redirect(url_for("tasks_page"))

@app.route("/focus", methods=["GET", "POST"])
@login_required
def focus_page():
    if request.method == "POST":
        minutes = request.form.get("minutes", type=int)
        note = request.form.get("note", "").strip()
        if minutes and 1 <= minutes <= 240:
            db = get_db()
            db.execute("INSERT INTO focus_sessions (user_id,duration_minutes,note,session_date,created_at) VALUES (?,?,?,?,?)",
                       (session["user_id"], minutes, note, date.today().isoformat(), datetime.now().isoformat(timespec="minutes")))
            db.commit()
            flash(f"{minutes} focus minutes saved.", "success")
        else:
            flash("Enter a duration between 1 and 240 minutes.", "danger")
        return redirect(url_for("focus_page"))
    return render_template("focus.html")

@app.route("/distractions", methods=["GET", "POST"])
@login_required
def distractions_page():
    db = get_db()
    uid = session["user_id"]
    if request.method == "POST":
        category = request.form.get("category", "Other")
        note = request.form.get("note", "").strip()
        db.execute("INSERT INTO distractions (user_id,category,note,distraction_date,created_at) VALUES (?,?,?,?,?)",
                   (uid, category, note, date.today().isoformat(), datetime.now().isoformat(timespec="minutes")))
        db.commit()
        flash("Distraction recorded.", "success")
        return redirect(url_for("distractions_page"))
    entries = db.execute("SELECT * FROM distractions WHERE user_id=? ORDER BY id DESC LIMIT 30", (uid,)).fetchall()
    return render_template("distractions.html", entries=entries)


@app.route("/analytics")
@login_required
def analytics():
    db = get_db()
    uid = session["user_id"]

    # Last 7 recorded focus days
    rows = db.execute("""
        SELECT session_date,
               SUM(duration_minutes) AS minutes
        FROM focus_sessions
        WHERE user_id=?
        GROUP BY session_date
        ORDER BY session_date DESC
        LIMIT 7
    """, (uid,)).fetchall()

    labels = [r["session_date"] for r in reversed(rows)]
    values = [r["minutes"] for r in reversed(rows)]

    # Focus statistics
    stats = db.execute("""
        SELECT
            COUNT(*) AS sessions,
            COALESCE(SUM(duration_minutes), 0) AS total_minutes,
            COALESCE(AVG(duration_minutes), 0) AS avg_minutes
        FROM focus_sessions
        WHERE user_id=?
    """, (uid,)).fetchone()

    total_minutes = stats["total_minutes"]
    session_count = stats["sessions"]
    average_session = round(stats["avg_minutes"], 1)
    active_days = len(rows)

    # Best recorded focus day
    best_day = ""
    best_minutes = 0

    if rows:
        best = max(rows, key=lambda r: r["minutes"])
        best_day = best["session_date"]
        best_minutes = best["minutes"]

    # Distraction statistics
    categories = db.execute("""
        SELECT category, COUNT(*) AS total
        FROM distractions
        WHERE user_id=?
        GROUP BY category
        ORDER BY total DESC
    """, (uid,)).fetchall()

    # Productivity fingerprint
    if session_count == 0:
        fingerprint = "Needs More Data"
        description = "Start recording focus sessions."

    elif total_minutes >= 180 and active_days >= 3:
        fingerprint = "Consistent Builder"
        description = "You are building a consistent focus habit."

    elif average_session >= 45:
        fingerprint = "Deep Focus Performer"
        description = "Your recorded sessions show longer focus periods."

    else:
        fingerprint = "Focus Starter"
        description = "You are developing your productivity routine."


    # Smart Productivity Recommendations

    recommendations = []

    if session_count == 0:
        recommendations.append({
            "title": "Start Your Focus Journey",
            "message": "Record your first focus session to understand your productivity pattern.",
            "icon": "🚀"
        })

    elif average_session < 25:
        recommendations.append({
            "title": "Improve Focus Duration",
            "message": "Try a 25-minute uninterrupted focus session using the Pomodoro technique.",
            "icon": "🎯"
        })

    else:
        recommendations.append({
            "title": "Maintain Deep Focus",
            "message": "Your average focus duration is promising. Maintain a consistent daily routine.",
            "icon": "🔥"
        })

    if active_days < 3:
        recommendations.append({
            "title": "Build Consistency",
            "message": "Try recording focus sessions on at least 3 different days each week.",
            "icon": "📅"
        })

    if categories:
        top_category = categories[0]["category"]

        recommendations.append({
            "title": "Reduce Your Top Distraction",
            "message": f"Your most recorded distraction is {top_category}. Try reducing it during focus sessions.",
            "icon": "⚡"
        })
    else:
        recommendations.append({
            "title": "Track Your Distractions",
            "message": "Record distractions when they happen to discover what interrupts your focus.",
            "icon": "🧠"
        })

    # Weekly Productivity Report

    from datetime import date, timedelta

    today = date.today()
    week_start = today - timedelta(days=6)

    weekly_rows = db.execute("""
        SELECT session_date,
               SUM(duration_minutes) AS minutes,
               COUNT(*) AS sessions
        FROM focus_sessions
        WHERE user_id=?
          AND session_date BETWEEN ? AND ?
        GROUP BY session_date
        ORDER BY session_date
    """, (uid, week_start.isoformat(), today.isoformat())).fetchall()

    weekly_total = sum(row["minutes"] for row in weekly_rows)
    weekly_sessions = sum(row["sessions"] for row in weekly_rows)
    weekly_average = round(weekly_total / 7, 1)

    weekly_best_day = ""
    weekly_best_minutes = 0

    if weekly_rows:
        best_week_day = max(weekly_rows, key=lambda row: row["minutes"])
        weekly_best_day = best_week_day["session_date"]
        weekly_best_minutes = best_week_day["minutes"]

    if weekly_total == 0:
        weekly_summary = "Start recording your focus sessions to build your weekly report."
    elif weekly_total >= 300:
        weekly_summary = "Excellent work! You maintained strong focus activity this week."
    elif weekly_total >= 120:
        weekly_summary = "Good progress! Keep improving your daily focus routine."
    else:
        weekly_summary = "You have started building your focus habit. Try to be more consistent."


    return render_template(
        "analytics.html",
        labels=labels,
        values=values,
        categories=categories,
        fingerprint=fingerprint,
        description=description,
        total_minutes=total_minutes,
        session_count=session_count,
        average_session=average_session,
        active_days=active_days,
        best_day=best_day,
        best_minutes=best_minutes,
        recommendations=recommendations,
        weekly_total=weekly_total,
weekly_sessions=weekly_sessions,
weekly_average=weekly_average,
weekly_best_day=weekly_best_day,
weekly_best_minutes=weekly_best_minutes,
weekly_summary=weekly_summary

    )
@app.route("/export-analytics")
@login_required
def export_analytics():

    db = get_db()
    uid = session["user_id"]

    rows = db.execute("""
        SELECT session_date, duration_minutes
        FROM focus_sessions
        WHERE user_id=?
        ORDER BY session_date DESC
    """, (uid,)).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["Session Date", "Focus Duration (Minutes)"])

    for row in rows:
        writer.writerow([
            row["session_date"],
            row["duration_minutes"]
        ])

    csv_data = "\ufeff" + output.getvalue()

    return Response(
        csv_data,
        mimetype="text/csv",
        headers={
            "Content-Disposition":
            "attachment; filename=FocusFingerprint_Report.csv"
        }
    )

# =====================================
# PRODUCTIVITY GOAL TRACKER
# =====================================

@app.route("/goals", methods=["GET", "POST"])
@login_required
def goals_page():

    db = get_db()
    uid = session["user_id"]

    # Create goal table automatically
    db.execute("""
        CREATE TABLE IF NOT EXISTS productivity_goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            daily_goal INTEGER NOT NULL DEFAULT 120
        )
    """)

    # Create default goal for new users
    db.execute("""
        INSERT OR IGNORE INTO productivity_goals
        (user_id, daily_goal)
        VALUES (?, 120)
    """, (uid,))

    db.commit()

    # Update daily goal
    if request.method == "POST":

        new_goal = request.form.get("daily_goal", type=int)

        if new_goal and 1 <= new_goal <= 1440:

            db.execute("""
                UPDATE productivity_goals
                SET daily_goal=?
                WHERE user_id=?
            """, (new_goal, uid))

            db.commit()

            flash("Daily productivity goal updated!", "success")

        else:
            flash("Enter a goal between 1 and 1440 minutes.", "danger")

        return redirect(url_for("goals_page"))

    # Get daily goal
    goal_data = db.execute("""
        SELECT daily_goal
        FROM productivity_goals
        WHERE user_id=?
    """, (uid,)).fetchone()

    daily_goal = goal_data["daily_goal"]

    # Today's focus time
    today = date.today().isoformat()

    today_focus = db.execute("""
        SELECT COALESCE(SUM(duration_minutes), 0) AS total
        FROM focus_sessions
        WHERE user_id=? AND session_date=?
    """, (uid, today)).fetchone()["total"]

    # Calculate progress
    progress = round((today_focus / daily_goal) * 100, 1)
    progress = min(progress, 100)

    remaining = max(daily_goal - today_focus, 0)

    # Goal status
    if today_focus >= daily_goal:
        goal_status = "Daily Goal Completed!"
        goal_message = "Excellent! You achieved your daily focus target."
    else:
        goal_status = "Goal In Progress"
        goal_message = f"You need {remaining} more minutes to reach your goal."

    return render_template(
        "goals.html",
        daily_goal=daily_goal,
        today_focus=today_focus,
        progress=progress,
        remaining=remaining,
        goal_status=goal_status,
        goal_message=goal_message
    )

# =====================================
# FOCUS STREAK TRACKER
# =====================================

@app.route("/streak")
@login_required
def streak_page():

    db = get_db()
    uid = session["user_id"]

    # Get all unique focus dates
    rows = db.execute("""
        SELECT DISTINCT session_date
        FROM focus_sessions
        WHERE user_id=?
        ORDER BY session_date ASC
    """, (uid,)).fetchall()

    focus_dates = {
        date.fromisoformat(row["session_date"])
        for row in rows
    }

    today = date.today()

    # Calculate current streak
    if today in focus_dates:
        current_date = today
    elif today - timedelta(days=1) in focus_dates:
        current_date = today - timedelta(days=1)
    else:
        current_date = None

    current_streak = 0

    while current_date and current_date in focus_dates:
        current_streak += 1
        current_date -= timedelta(days=1)

    # Calculate longest streak
    longest_streak = 0
    running_streak = 0
    previous_date = None

    for focus_date in sorted(focus_dates):

        if previous_date and focus_date == previous_date + timedelta(days=1):
            running_streak += 1
        else:
            running_streak = 1

        longest_streak = max(longest_streak, running_streak)
        previous_date = focus_date

    # Total active days
    active_days = len(focus_dates)

    # Weekly activity
    week_start = today - timedelta(days=today.weekday())

    weekly_rows = db.execute("""
        SELECT DISTINCT session_date
        FROM focus_sessions
        WHERE user_id=?
          AND session_date BETWEEN ? AND ?
    """, (
        uid,
        week_start.isoformat(),
        today.isoformat()
    )).fetchall()

    weekly_active_days = len(weekly_rows)

    # Streak message
    if current_streak == 0:
        streak_message = "Start today and build your focus habit!"
    elif current_streak >= 7:
        streak_message = "Amazing! You are building a strong focus habit."
    else:
        streak_message = "Great progress! Keep your streak alive."

    return render_template(
        "streak.html",
        current_streak=current_streak,
        longest_streak=longest_streak,
        active_days=active_days,
        weekly_active_days=weekly_active_days,
        streak_message=streak_message
    )

@app.route("/calendar")
@login_required
def calendar_page():
    import calendar as cal

    db = get_db()
    uid = session["user_id"]

    today = date.today()
    year = today.year
    month = today.month

    rows = db.execute("""
        SELECT session_date, SUM(duration_minutes) AS total_minutes
        FROM focus_sessions
        WHERE user_id=?
          AND strftime('%Y', session_date)=?
          AND strftime('%m', session_date)=?
        GROUP BY session_date
    """, (uid, str(year), f"{month:02d}")).fetchall()

    focus_data = {
        row["session_date"]: row["total_minutes"]
        for row in rows
    }

    total_minutes = sum(focus_data.values())
    active_days = len(focus_data)

    average_minutes = (
        round(total_minutes / active_days, 1)
        if active_days > 0 else 0
    )

    first_weekday, days_in_month = cal.monthrange(year, month)

    # Convert Monday-first to Sunday-first
    starting_spaces = (first_weekday + 1) % 7

    calendar_days = []

    for _ in range(starting_spaces):
        calendar_days.append({
            "day": 0,
            "minutes": 0,
            "level": ""
        })

    for day in range(1, days_in_month + 1):
        session_date = date(year, month, day).isoformat()
        minutes = focus_data.get(session_date, 0)

        if minutes == 0:
            level = ""
        elif minutes <= 30:
            level = "level-1"
        elif minutes <= 60:
            level = "level-2"
        elif minutes <= 120:
            level = "level-3"
        else:
            level = "level-4"

        calendar_days.append({
            "day": day,
            "minutes": minutes,
            "level": level
        })

    return render_template(
        "calendar.html",
        year=year,
        month=month,
        calendar_days=calendar_days,
        total_minutes=total_minutes,
        active_days=active_days,
        average_minutes=average_minutes
    )

@app.route("/insights")
@login_required
def insights_page():
    db = get_db()
    uid = session["user_id"]

    # Total focus statistics
    stats = db.execute("""
        SELECT
            COUNT(*) AS total_sessions,
            COALESCE(SUM(duration_minutes), 0) AS total_minutes,
            COALESCE(AVG(duration_minutes), 0) AS average_minutes
        FROM focus_sessions
        WHERE user_id=?
    """, (uid,)).fetchone()

    total_sessions = stats["total_sessions"]
    total_minutes = stats["total_minutes"]
    average_minutes = round(stats["average_minutes"], 1)

    # Most productive day
    productive_day = db.execute("""
        SELECT
            CASE CAST(strftime('%w', session_date) AS INTEGER)
                WHEN 0 THEN 'Sunday'
                WHEN 1 THEN 'Monday'
                WHEN 2 THEN 'Tuesday'
                WHEN 3 THEN 'Wednesday'
                WHEN 4 THEN 'Thursday'
                WHEN 5 THEN 'Friday'
                WHEN 6 THEN 'Saturday'
            END AS day_name,
            SUM(duration_minutes) AS minutes
        FROM focus_sessions
        WHERE user_id=?
        GROUP BY strftime('%w', session_date)
        ORDER BY minutes DESC
        LIMIT 1
    """, (uid,)).fetchone()

    best_day = productive_day["day_name"] if productive_day else "Not enough data"
    best_day_minutes = productive_day["minutes"] if productive_day else 0

    # Most common distraction
    distraction = db.execute("""
        SELECT category, COUNT(*) AS total
        FROM distractions
        WHERE user_id=?
        GROUP BY category
        ORDER BY total DESC
        LIMIT 1
    """, (uid,)).fetchone()

    top_distraction = distraction["category"] if distraction else "No distractions recorded"

    # Productivity score (rule-based)
    score = min(round((total_minutes / 300) * 100), 100)

    if total_sessions == 0:
        score_message = "Start your first focus session!"
    elif score >= 80:
        score_message = "Excellent productivity!"
    elif score >= 50:
        score_message = "Good progress! Keep improving."
    else:
        score_message = "Build your focus habit step by step."

    insights = []

    if total_sessions == 0:
        insights.append("Complete a focus session to unlock your personal insights.")
    else:
        insights.append(
            f"Your most productive weekday is {best_day}."
        )
        insights.append(
            f"Your average focus session is {average_minutes} minutes."
        )
        insights.append(
            f"Your total recorded focus time is {total_minutes} minutes."
        )

    if distraction:
        insights.append(
            f"Your most frequently recorded distraction is {top_distraction}."
        )

    return render_template(
        "insights.html",
        total_sessions=total_sessions,
        total_minutes=total_minutes,
        average_minutes=average_minutes,
        best_day=best_day,
        best_day_minutes=best_day_minutes,
        top_distraction=top_distraction,
        score=score,
        score_message=score_message,
        insights=insights
    )

@app.route("/export-pdf")
@login_required
def export_pdf():
    from io import BytesIO

    db = get_db()
    uid = session["user_id"]

    # Focus statistics
    stats = db.execute("""
        SELECT
            COUNT(*) AS total_sessions,
            COALESCE(SUM(duration_minutes), 0) AS total_minutes,
            COALESCE(AVG(duration_minutes), 0) AS average_minutes
        FROM focus_sessions
        WHERE user_id=?
    """, (uid,)).fetchone()

    # Daily focus activity
    daily_rows = db.execute("""
        SELECT session_date, SUM(duration_minutes) AS minutes
        FROM focus_sessions
        WHERE user_id=?
        GROUP BY session_date
        ORDER BY session_date DESC
        LIMIT 10
    """, (uid,)).fetchall()

    # Distraction summary
    distraction_rows = db.execute("""
        SELECT category, COUNT(*) AS total
        FROM distractions
        WHERE user_id=?
        GROUP BY category
        ORDER BY total DESC
    """, (uid,)).fetchall()

    # Goal information
    goal_table = db.execute("""
        SELECT daily_goal
        FROM productivity_goals
        WHERE user_id=?
    """, (uid,)).fetchone()

    daily_goal = goal_table["daily_goal"] if goal_table else 120

    # Streak information
    date_rows = db.execute("""
        SELECT DISTINCT session_date
        FROM focus_sessions
        WHERE user_id=?
        ORDER BY session_date ASC
    """, (uid,)).fetchall()

    focus_dates = {
        date.fromisoformat(row["session_date"])
        for row in date_rows
    }

    today = date.today()

    current_date = (
        today if today in focus_dates
        else today - timedelta(days=1)
        if today - timedelta(days=1) in focus_dates
        else None
    )

    current_streak = 0

    while current_date and current_date in focus_dates:
        current_streak += 1
        current_date -= timedelta(days=1)

    total_sessions = stats["total_sessions"]
    total_minutes = stats["total_minutes"]
    average_minutes = round(stats["average_minutes"], 1)

    score = min(round((total_minutes / 300) * 100), 100)

    # Create PDF
    buffer = BytesIO()

    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        textColor=colors.HexColor("#5546a8"),
        alignment=TA_CENTER,
        fontSize=22,
        spaceAfter=20
    )

    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#5546a8"),
        spaceBefore=18,
        spaceAfter=10
    )

    story = []

    story.append(Paragraph(
        "FocusFingerprint Productivity Report",
        title_style
    ))

    story.append(Paragraph(
        f"Generated on: {today.strftime('%d-%m-%Y')}",
        styles["Normal"]
    ))

    story.append(Spacer(1, 20))

    story.append(Paragraph(
        "Productivity Overview",
        section_style
    ))

    overview_data = [
        ["Metric", "Value"],
        ["Total Focus Time", f"{total_minutes} minutes"],
        ["Total Focus Sessions", str(total_sessions)],
        ["Average Session", f"{average_minutes} minutes"],
        ["Productivity Score", f"{score}%"],
        ["Current Focus Streak", f"{current_streak} days"],
        ["Daily Focus Goal", f"{daily_goal} minutes"]
    ]

    overview_table = Table(
        overview_data,
        colWidths=[250, 220]
    )

    overview_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5546a8")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("PADDING", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f1effa")])
    ]))

    story.append(overview_table)

    story.append(Paragraph(
        "Recent Daily Focus Activity",
        section_style
    ))

    daily_data = [["Date", "Focus Minutes"]]

    for row in daily_rows:
        daily_data.append([
            row["session_date"],
            str(row["minutes"])
        ])

    if len(daily_data) == 1:
        daily_data.append(["No activity", "0"])

    daily_table = Table(
        daily_data,
        colWidths=[250, 220]
    )

    daily_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#26734d")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("PADDING", (0, 0), (-1, -1), 8)
    ]))

    story.append(daily_table)

    story.append(Paragraph(
        "Distraction Summary",
        section_style
    ))

    distraction_data = [["Category", "Occurrences"]]

    for row in distraction_rows:
        distraction_data.append([
            str(row["category"]),
            str(row["total"])
        ])

    if len(distraction_data) == 1:
        distraction_data.append(["No distractions recorded", "0"])

    distraction_table = Table(
        distraction_data,
        colWidths=[250, 220]
    )

    distraction_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#b36a32")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("PADDING", (0, 0), (-1, -1), 8)
    ]))

    story.append(distraction_table)

    story.append(Spacer(1, 25))

    story.append(Paragraph(
        "Keep focusing. Small improvements create big results!",
        styles["Italic"]
    ))

    pdf.build(story)

    buffer.seek(0)

    response = make_response(buffer.getvalue())

    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = (
        "attachment; filename=FocusFingerprint_Report.pdf"
    )

    return response

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile_page():
    db = get_db()
    uid = session["user_id"]

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()

        if not name or not email:
            flash("Name and email are required.", "danger")
        else:
            try:
                db.execute("""
                    UPDATE users
                    SET name=?, email=?
                    WHERE id=?
                """, (name, email, uid))

                db.commit()
                flash("Profile updated successfully!", "success")

            except sqlite3.IntegrityError:
                flash("This email is already registered.", "danger")

        db.close()
        return redirect(url_for("profile_page"))

    user = db.execute("""
        SELECT name, email
        FROM users
        WHERE id=?
    """, (uid,)).fetchone()

    db.close()

    return render_template(
        "profile.html",
        user=user
    )

@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    db = get_db()
    uid = session["user_id"]

    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        user = db.execute("""
            SELECT password_hash
            FROM users
            WHERE id=?
        """, (uid,)).fetchone()

        if not check_password_hash(
            user["password_hash"], current_password
        ):
            flash("Current password is incorrect.", "danger")

        elif len(new_password) < 8:
            flash("New password must contain at least 8 characters.", "danger")

        elif new_password != confirm_password:
            flash("New passwords do not match.", "danger")

        elif check_password_hash(user["password_hash"], new_password):
            flash("Choose a different password.", "danger")

        else:
            new_hash = generate_password_hash(new_password)

            db.execute("""
                UPDATE users
                SET password_hash=?
                WHERE id=?
            """, (new_hash, uid))

            db.commit()
            db.close()

            flash("Password changed successfully!", "success")
            return redirect(url_for("profile_page"))

        db.close()
        return redirect(url_for("change_password"))

    db.close()

    return render_template("change_password.html")
@app.route("/pomodoro")
@login_required
def pomodoro_page():
    return render_template("pomodoro.html")
@app.route("/save-pomodoro", methods=["POST"])
@login_required
def save_pomodoro():
    db = get_db()
    uid = session["user_id"]

    db.execute("""
        INSERT INTO pomodoro_sessions
        (user_id, duration_minutes, session_date, created_at)
        VALUES (?, ?, ?, ?)
    """, (
        uid,
        25,
        date.today().isoformat(),
        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ))

    db.commit()
    db.close()

    return jsonify({
        "success": True,
        "message": "Focus session saved successfully!"
    })

@app.route("/pomodoro-stats")
@login_required
def pomodoro_stats():
    db = get_db()
    uid = session["user_id"]

    total = db.execute("""
        SELECT COUNT(*) AS sessions,
               COALESCE(SUM(duration_minutes), 0) AS minutes
        FROM pomodoro_sessions
        WHERE user_id=?
    """, (uid,)).fetchone()

    today = db.execute("""
        SELECT COUNT(*) AS sessions
        FROM pomodoro_sessions
        WHERE user_id=? AND session_date=?
    """, (uid, date.today().isoformat())).fetchone()

    db.close()

    return render_template(
        "pomodoro_stats.html",
        total_sessions=total["sessions"],
        total_minutes=total["minutes"],
        today_sessions=today["sessions"]
    )

if __name__ == "__main__":
    app.run(debug=True)
