# FocusFingerprint

Personal Productivity Pattern Analyzer built with Flask, SQLite, HTML, CSS and Chart.js.

## Run locally
1. Install Python 3.10 or later.
2. Open a terminal in this folder.
3. Create a virtual environment:
   - Windows: `py -m venv venv`
   - macOS/Linux: `python3 -m venv venv`
4. Activate it:
   - Windows PowerShell: `.\venv\Scripts\Activate.ps1`
   - Windows CMD: `venv\Scripts\activate`
   - macOS/Linux: `source venv/bin/activate`
5. Install packages: `pip install -r requirements.txt`
6. Start: `python app.py`
7. Open `http://127.0.0.1:5000`

Register an account first. The SQLite database is created automatically in `instance/focus.db`.

## Important
- This is a two-day MVP. Analytics are based on the activity recorded in the app.
- Before public deployment, set a strong SECRET_KEY using an environment variable and turn off Flask debug mode.
