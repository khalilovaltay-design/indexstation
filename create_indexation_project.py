#!/usr/bin/env python3
# =========================================================
# CREATE INDEXATION PROJECT (AUTO GENERATOR)
# =========================================================

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR / "indexation"

FILES = {
    "core/db.py": """# core/db.py
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "indexation.db"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_database():
    with get_db() as db:
        db.execute(\"\"\"
        CREATE TABLE IF NOT EXISTS doctors_base (
            id TEXT PRIMARY KEY,
            doctor TEXT,
            object TEXT,
            city TEXT,
            region TEXT,
            status TEXT
        )
        \"\"\")
""",

    "web/__init__.py": "",

    "web/app.py": """# web/app.py
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from core.db import init_database

app = FastAPI(title="Final index")

app.mount("/static", StaticFiles(directory="web/static", check_dir=False), name="static")
templates = Jinja2Templates(directory="web/templates")

@app.on_event("startup")
def startup():
    init_database()

@app.get("/doctors", response_class=HTMLResponse)
def doctors_page(request: Request):
    return templates.TemplateResponse(
        "doctors.html",
        {"request": request, "title": "Doctors Base"}
    )
""",

    "web/static/doctors.js": """// doctors.js
console.log("Doctors JS loaded");
""",

    "web/static/styles.css": """/* styles.css */
body {
  background: #0b0f14;
  color: #e8eef6;
  font-family: Arial, sans-serif;
}
""",

    "web/templates/base.html": """<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>{{ title }}</title>
  <link rel="stylesheet" href="/static/styles.css">
</head>
<body>
  {% block content %}{% endblock %}
</body>
</html>
""",

    "web/templates/doctors.html": """{% extends "base.html" %}
{% block content %}
<h2>Doctors Base (Web)</h2>
<p>If you see this page, web works.</p>
{% endblock %}
""",
}

def main():
    print("📦 Creating INDEXATION project...")

    for rel_path, content in FILES.items():
        full_path = PROJECT_DIR / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)

        if not full_path.exists():
            full_path.write_text(content, encoding="utf-8")
            print(f"✅ Created: {full_path}")
        else:
            print(f"⚠️ Exists: {full_path}")

    print("\\n🎉 Project structure ready:")
    print(PROJECT_DIR)

if __name__ == "__main__":
    main()
