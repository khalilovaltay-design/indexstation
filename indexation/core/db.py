# =========================================================
# FINAL INDEX — CORE DATABASE (B VARIANT)
# DB: city_code = 5 digits (00001..)
# DB: doctor_id  = 10 digits (00001 + 01 + 001 = 0000101001)
# UI: displays short city_code (01) => display_id like 0101001
# Also keeps Products/Recepts/History helpers
# =========================================================

import os
import re
import sqlite3
from typing import Iterable, List, Tuple



BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "indexation.db")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=60)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    # IMPORTANT: OFF to allow deleting doctors without touching recepts/history
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    with get_db() as db:
        _create_meta(db)
        _create_app_sequence(db)

        # ID ENGINE
        _create_cities_base(db)
        _create_doctor_seq(db)

        # MAIN TABLES
        _create_doctors_base(db)
        _create_products_base(db)
        _create_recepts_base(db)
        _create_recepts_history(db)


# =========================================================
# META + SEQUENCES
# =========================================================

def _create_meta(db: sqlite3.Connection):
    db.execute("""
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    db.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('schema_version','5')")


def _create_app_sequence(db: sqlite3.Connection):
    db.execute("""
        CREATE TABLE IF NOT EXISTS app_sequence (
            name TEXT PRIMARY KEY,
            value INTEGER
        )
    """)
    db.execute("INSERT OR IGNORE INTO app_sequence (name, value) VALUES ('city_code', 0)")
    db.execute("INSERT OR IGNORE INTO app_sequence (name, value) VALUES ('product_col', 0)")


def next_sequence(db: sqlite3.Connection, name: str) -> int:
    row = db.execute("SELECT value FROM app_sequence WHERE name=?", (name,)).fetchone()
    if not row:
        db.execute("INSERT INTO app_sequence (name, value) VALUES (?,0)", (name,))
        cur = 0
    else:
        cur = int(row["value"])
    nxt = cur + 1
    db.execute("UPDATE app_sequence SET value=? WHERE name=?", (nxt, name))
    return nxt


# =========================================================
# ID ENGINE: CITY(00001) + REGION(01..20) + DOC(001..400)
# =========================================================

def _create_cities_base(db: sqlite3.Connection):
    db.execute("""
        CREATE TABLE IF NOT EXISTS cities_base (
            city_name TEXT PRIMARY KEY,
            city_code TEXT UNIQUE NOT NULL
        )
    """)


def _create_doctor_seq(db: sqlite3.Connection):
    db.execute("""
        CREATE TABLE IF NOT EXISTS doctor_seq (
            city_code TEXT NOT NULL,
            region_code TEXT NOT NULL,
            value INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (city_code, region_code)
        )
    """)


def get_or_create_city_code(db: sqlite3.Connection, city_name: str) -> str:
    city_name = (city_name or "").strip()
    if not city_name:
        raise ValueError("City is empty")

    row = db.execute("SELECT city_code FROM cities_base WHERE city_name=?", (city_name,)).fetchone()
    if row:
        return row["city_code"]

    code_int = next_sequence(db, "city_code")
    city_code = f"{code_int:05d}"  # 00001.. supports 100000+ cities
    db.execute("INSERT INTO cities_base (city_name, city_code) VALUES (?,?)", (city_name, city_code))
    return city_code


def normalize_region(region_value: str) -> str:
    s = (region_value or "").strip()
    if not s:
        raise ValueError("Region is empty")
    try:
        n = int(s)
    except Exception:
        raise ValueError("Region must be numeric 1..20")
    if n < 1 or n > 20:
        raise ValueError("Region must be 1..20")
    return f"{n:02d}"


def next_doctor_seq(db: sqlite3.Connection, city_code: str, region_code: str) -> str:
    row = db.execute(
        "SELECT value FROM doctor_seq WHERE city_code=? AND region_code=?",
        (city_code, region_code)
    ).fetchone()

    if not row:
        cur = 0
        db.execute(
            "INSERT INTO doctor_seq (city_code, region_code, value) VALUES (?,?,0)",
            (city_code, region_code)
        )
    else:
        cur = int(row["value"])

    nxt = cur + 1
    if nxt > 400:
        raise ValueError(f"Max 400 doctors reached for city_code={city_code} region={region_code}")

    db.execute(
        "UPDATE doctor_seq SET value=? WHERE city_code=? AND region_code=?",
        (nxt, city_code, region_code)
    )
    return f"{nxt:03d}"


def build_doctor_id(db: sqlite3.Connection, city_name: str, region_value: str) -> str:
    city_code = get_or_create_city_code(db, city_name)      # 00001
    region_code = normalize_region(region_value)            # 01..20
    doc_seq = next_doctor_seq(db, city_code, region_code)   # 001..400
    return f"{city_code}{region_code}{doc_seq}"             # 0000101001


def reset_doctor_codes(db: sqlite3.Connection):
    """
    Clear doctors and reset ONLY doctor code engine.
    (Does NOT delete products/recepts/history.)
    """
    db.execute("DELETE FROM doctors_base")
    db.execute("DELETE FROM doctor_seq")
    db.execute("DELETE FROM cities_base")
    db.execute("UPDATE app_sequence SET value=0 WHERE name='city_code'")


# =========================================================
# TABLES
# =========================================================

def _create_doctors_base(db: sqlite3.Connection):
    db.execute("""
        CREATE TABLE IF NOT EXISTS doctors_base (
            id TEXT PRIMARY KEY,
            doctor TEXT,
            object TEXT,
            spec TEXT,
            kat TEXT,
            city TEXT,
            region TEXT,
            coefficient REAL DEFAULT 1.0,
            tel TEXT,
            birthday TEXT,
            status TEXT DEFAULT 'active'
        )
    """)


def _create_products_base(db: sqlite3.Connection):
    db.execute("""
        CREATE TABLE IF NOT EXISTS products_base (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            display_name TEXT NOT NULL UNIQUE,
            col_key TEXT NOT NULL UNIQUE,
            is_active INTEGER DEFAULT 1,
            sort_order INTEGER DEFAULT 0
        )
    """)


def _create_recepts_base(db: sqlite3.Connection):
    db.execute("""
        CREATE TABLE IF NOT EXISTS recepts_base (
            doctor_id TEXT NOT NULL,
            doctor TEXT,
            date TEXT NOT NULL,
            ts TEXT NOT NULL,
            summary REAL DEFAULT 0
        )
    """)


def _create_recepts_history(db: sqlite3.Connection):
    db.execute("""
        CREATE TABLE IF NOT EXISTS recepts_history (
            doctor_id TEXT,
            doctor TEXT,
            object TEXT,
            spec TEXT,
            kat TEXT,
            city TEXT,
            region TEXT,
            coefficient REAL,
            status TEXT,
            summary REAL,
            date TEXT,
            ts TEXT
        )
    """)


# =========================================================
# UI DISPLAY HELPERS (B variant)
# =========================================================

def display_city_code(city_code_5: str, min_width: int = 2) -> str:
    """
    '00001' -> '01'
    '00123' -> '123'
    '12345' -> '12345'
    """
    s = (city_code_5 or "").strip()
    if not s.isdigit():
        return s
    short = s.lstrip("0") or "0"
    if len(short) < min_width:
        short = short.zfill(min_width)
    return short


def display_doctor_id(full_id: str, min_city_width: int = 2) -> str:
    """
    full 10-digit -> UI display without leading zeros in city_code (but at least 2 digits).
    '0000101001' -> '0101001'
    '0012301001' -> '12301001'
    '1234501001' -> '1234501001'
    """
    s = (full_id or "").strip()
    if not s.isdigit() or len(s) != 10:
        return s
    city_code = s[:5]
    rest = s[5:]  # region(2)+doc(3)
    return display_city_code(city_code, min_width=min_city_width) + rest


def normalize_doctor_id_input(id_text: str) -> str:
    """
    Accepts BOTH:
      - full id:    0000101001 (10 digits)
      - display id: 0101001     (7+ digits)
    Returns full 10-digit id (city padded to 5).
    """
    raw = (id_text or "").strip()
    # allow spaces/dashes; keep digits only
    s = "".join(ch for ch in raw if ch.isdigit())

    if not s:
        raise ValueError("Doctor ID is empty")

    if len(s) == 10:
        return s

    # format: [city_part][region2][doc3] => last5 = region+doc
    if len(s) < 6 or len(s) > 10:
        raise ValueError("Doctor ID must be 6..10 digits (display) or 10 digits (full)")

    city_part = s[:-5]
    region = s[-5:-3]
    doc = s[-3:]

    if not (city_part.isdigit() and region.isdigit() and doc.isdigit()):
        raise ValueError("Doctor ID must be numeric")

    full_city = city_part.zfill(5)
    full = full_city + region + doc

    if len(full) != 10:
        raise ValueError("Failed to normalize Doctor ID to 10 digits")

    return full


# =========================================================
# PRODUCTS HELPERS
# =========================================================

def _slugify(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s or "item"


def make_unique_product_col_key(db: sqlite3.Connection, display_name: str) -> str:
    base = "product_" + _slugify(display_name)
    if not base.startswith("product_"):
        base = "product_" + base

    key = base
    i = 2
    while db.execute("SELECT 1 FROM products_base WHERE col_key = ?", (key,)).fetchone():
        key = f"{base}_{i}"
        i += 1

    if key == "product_item":
        key = f"product_{next_sequence(db, 'product_col'):05d}"

    return key


def list_active_products(db: sqlite3.Connection) -> List[Tuple[str, str]]:
    rows = db.execute("""
        SELECT display_name, col_key
        FROM products_base
        WHERE is_active = 1
        ORDER BY sort_order ASC, display_name ASC
    """).fetchall()
    return [(r["display_name"], r["col_key"]) for r in rows]


def add_column_if_missing(db: sqlite3.Connection, table: str, column: str, col_type: str = "REAL"):
    existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


def ensure_columns(db: sqlite3.Connection, table: str, columns: Iterable[str], col_type: str = "REAL"):
    for col in columns:
        add_column_if_missing(db, table, col, col_type)
