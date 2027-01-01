# Study Planner
Flask + SQLite app with accounts, tasks, subjects, due dates, priorities and progress.

## Run on Windows
    py -m pip install -r requirements.txt
    py app.py
Open http://127.0.0.1:5000

## Deploy on Render
1. Create a GitHub repo `study-planner` and upload `app.py`, `requirements.txt`, `README.md`.
2. Render: New > Web Service > connect the repo.
3. Build: `pip install -r requirements.txt`  Start: `gunicorn app:app`  Plan: Free
4. Add an environment variable `SECRET_KEY` (use Render's Generate button).

Note: on the free plan the SQLite file is erased on restart or redeploy. Use test data only.

## Security features to study
Password hashing, CSRF tokens, parameterised SQL, per-user access checks, escaped output.
