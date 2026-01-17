from __future__ import annotations

import io
import os
import sys
import json
from contextlib import asynccontextmanager, contextmanager
from typing import Any, Dict, List, Optional

# Make imports work in BOTH modes:
#  - python3 -m api.api
#  - python3 api/api.py  (IDE Run)
THIS_DIR = os.path.dirname(os.path.abspath(__file__))   # .../indexation/api
PROJECT_ROOT = os.path.dirname(THIS_DIR)               # .../indexation
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from openpyxl import load_workbook, Workbook

from core.db import (
    init_database,
    get_db,
    build_doctor_id,
    reset_doctor_codes,
    display_doctor_id,
)


@contextmanager
def db_conn():
    db = get_db()
    try:
        yield db
    finally:
        try:
            db.close()
        except Exception:
            pass


def _to_float(v: Any, default: float = 1.0) -> float:
    try:
        if v is None:
            return default
        s = str(v).strip().replace(",", ".")
        if not s:
            return default
        return float(s)
    except Exception:
        return default


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    yield


app = FastAPI(title="Indexation API — Final index", version="1.0", lifespan=lifespan)


# =========================================================
# HEALTH
# =========================================================
@app.get("/api/health")
def health():
    try:
        with db_conn() as db:
            db.execute("SELECT 1")
        return {"status": "ok", "db": "connected"}
    except Exception as e:
        return JSONResponse({"status": "error", "error": str(e)}, status_code=500)


# =========================================================
# DOCTORS — LIST
# =========================================================
@app.get("/api/doctors")
def api_get_doctors():
    with db_conn() as db:
        rows = db.execute("""
            SELECT id, doctor, object, spec, kat, city, region,
                   coefficient, tel, birthday, status
            FROM doctors_base
            ORDER BY id
        """).fetchall()

    out: List[Dict[str, Any]] = []
    for r in rows:
        fid = (r["id"] or "").strip()
        out.append({
            "id_full": fid,
            "id_display": display_doctor_id(fid),
            "doctor": r["doctor"] or "",
            "object": r["object"] or "",
            "spec": r["spec"] or "",
            "kat": r["kat"] or "",
            "city": r["city"] or "",
            "region": r["region"] or "",
            "coefficient": r["coefficient"] if r["coefficient"] is not None else "",
            "tel": r["tel"] or "",
            "birthday": r["birthday"] or "",
            "status": r["status"] or "active",
        })

    return {"rows": out}


# =========================================================
# DOCTORS — DELETE
# =========================================================
@app.post("/api/doctors/delete")
def api_delete_doctors(payload: Dict[str, Any]):
    ids: List[str] = payload.get("ids") or []
    ids = [str(x).strip() for x in ids if str(x).strip()]
    if not ids:
        return {"deleted": 0}

    with db_conn() as db:
        try:
            db.execute("BEGIN")
            for fid in ids:
                db.execute("DELETE FROM doctors_base WHERE id=?", (fid,))
            db.commit()
            return {"deleted": len(ids)}
        except Exception as e:
            db.rollback()
            return JSONResponse({"error": str(e)}, status_code=400)


# =========================================================
# DOCTORS — CLEAR ALL (reset engine + delete doctors)
# =========================================================
@app.post("/api/doctors/clear_all")
def api_clear_all():
    with db_conn() as db:
        try:
            db.execute("BEGIN")
            reset_doctor_codes(db)
            db.commit()
            return {"ok": True}
        except Exception as e:
            db.rollback()
            return JSONResponse({"error": str(e)}, status_code=400)


# =========================================================
# DOCTORS — SAVE (atomic replace)
# =========================================================
@app.post("/api/doctors/save")
def api_save_doctors(payload: Dict[str, Any]):
    rows: List[Dict[str, Any]] = payload.get("rows") or []
    if not isinstance(rows, list):
        return JSONResponse({"error": "rows must be a list"}, status_code=400)

    warnings: List[str] = []

    with db_conn() as db:
        try:
            db.execute("BEGIN")

            used_ids = set()
            saved_rows: List[Dict[str, Any]] = []

            for i, r in enumerate(rows):
                city = str(r.get("city", "") or "").strip()
                region = str(r.get("region", "") or "").strip()

                full_id = str(r.get("id_full", "") or "").strip()
                if not full_id:
                    full_id = build_doctor_id(db, city, region)

                if full_id in used_ids:
                    warnings.append(f"Duplicate ID auto-fixed at row {i+1}: {full_id}")
                    full_id = build_doctor_id(db, city, region)

                used_ids.add(full_id)

                saved_rows.append({
                    "id_full": full_id,
                    "id_display": display_doctor_id(full_id),
                    "doctor": str(r.get("doctor", "") or ""),
                    "object": str(r.get("object", "") or ""),
                    "spec": str(r.get("spec", "") or ""),
                    "kat": str(r.get("kat", "") or ""),
                    "city": city,
                    "region": region,
                    "coefficient": _to_float(r.get("coefficient", ""), 1.0),
                    "tel": str(r.get("tel", "") or ""),
                    "birthday": str(r.get("birthday", "") or ""),
                    "status": str(r.get("status", "") or "active"),
                })

            db.execute("DELETE FROM doctors_base")
            for r in saved_rows:
                db.execute("""
                    INSERT INTO doctors_base
                    (id, doctor, object, spec, kat, city, region, coefficient, tel, birthday, status)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    r["id_full"],
                    r["doctor"], r["object"], r["spec"], r["kat"],
                    r["city"], r["region"], r["coefficient"],
                    r["tel"], r["birthday"], r["status"],
                ))

            db.commit()
            return {"ok": True, "rows": saved_rows, "warnings": sorted(set(warnings))}

        except Exception as e:
            db.rollback()
            return JSONResponse({"error": str(e)}, status_code=400)


# =========================================================
# DOCTORS — IMPORT PREVIEW (Excel -> rows, NO DB write, NO ID gen)
# =========================================================
@app.post("/api/doctors/import_preview")
async def api_import_preview(file: UploadFile = File(...)):
    try:
        content = await file.read()
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active

        header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
        header = [("" if v is None else str(v)).strip() for v in (header_row or [])]

        def col_idx(name: str) -> Optional[int]:
            name = name.lower().strip()
            for i, h in enumerate(header):
                if h.lower().strip() == name:
                    return i
            return None

        idx_doctor = col_idx("Doctor")
        idx_object = col_idx("Object")
        idx_spec = col_idx("Spec")
        idx_kat = col_idx("Kat")
        idx_city = col_idx("City")
        idx_region = col_idx("Region")
        idx_coef = col_idx("Coefficient")
        idx_tel = col_idx("Tel")
        idx_bday = col_idx("Birthday")
        idx_status = col_idx("Status")

        def get(row, i: Optional[int]) -> str:
            if i is None or i >= len(row):
                return ""
            v = row[i]
            return "" if v is None else str(v).strip()

        out: List[Dict[str, Any]] = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row or not any(row):
                continue
            out.append({
                "id_full": "",
                "id_display": "",
                "doctor": get(row, idx_doctor),
                "object": get(row, idx_object),
                "spec": get(row, idx_spec),
                "kat": get(row, idx_kat),
                "city": get(row, idx_city),
                "region": get(row, idx_region),
                "coefficient": get(row, idx_coef) or "1.0",
                "tel": get(row, idx_tel),
                "birthday": get(row, idx_bday),
                "status": get(row, idx_status) or "active",
            })

        return {"rows": out, "imported": len(out)}

    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=400)


# =========================================================
# DOCTORS — EXPORT (DB truth)
# =========================================================
@app.get("/api/doctors/export")
def api_export_excel():
    with db_conn() as db:
        rows = db.execute("""
            SELECT id, doctor, object, spec, kat, city, region,
                   coefficient, tel, birthday, status
            FROM doctors_base
            ORDER BY id
        """).fetchall()

    wb = Workbook()
    ws = wb.active
    headers = ["ID", "Doctor", "Object", "Spec", "Kat", "City", "Region", "Coefficient", "Tel", "Birthday", "Status"]
    ws.append(headers)

    for r in rows:
        ws.append([
            r["id"],
            r["doctor"], r["object"], r["spec"], r["kat"],
            r["city"], r["region"], r["coefficient"],
            r["tel"], r["birthday"], r["status"]
        ])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="doctors_base_export.xlsx"'}
    )


if __name__ == "__main__":
    import uvicorn
    host = os.environ.get("FINAL_INDEX_HOST", "127.0.0.1")
    port = int(os.environ.get("FINAL_INDEX_API_PORT", "8001"))
    reload_flag = os.environ.get("FINAL_INDEX_RELOAD", "0") == "1"
    uvicorn.run("api.api:app", host=host, port=port, reload=reload_flag)
