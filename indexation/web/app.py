from __future__ import annotations

import os
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, UploadFile, Request as FRequest
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from openpyxl import load_workbook


APP_TITLE = "Final index — Web (UI)"

WEB_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(WEB_DIR, "static")
TEMPLATES_DIR = os.path.join(WEB_DIR, "templates")
os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)

API_URL = os.environ.get("FINAL_INDEX_API_URL") or f"http://127.0.0.1:{os.environ.get('FINAL_INDEX_API_PORT','8001')}"
API_URL = API_URL.rstrip("/")


def _api_call(method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> JSONResponse:
    url = API_URL + path
    headers = {"Accept": "application/json"}
    data = None

    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = Request(url, data=data, headers=headers, method=method.upper())

    try:
        with urlopen(req, timeout=30) as resp:
            body = resp.read() or b"{}"
            try:
                obj = json.loads(body.decode("utf-8"))
            except Exception:
                obj = {"raw": body.decode("utf-8", "ignore")}
            return JSONResponse(obj, status_code=getattr(resp, "status", 200))

    except HTTPError as e:
        try:
            b = e.read()
            msg = b.decode("utf-8", "ignore") if b else str(e)
            try:
                obj = json.loads(msg)
            except Exception:
                obj = {"error": msg}
        except Exception:
            obj = {"error": str(e)}
        obj["api_url"] = url
        return JSONResponse(obj, status_code=getattr(e, "code", 502))

    except URLError as e:
        return JSONResponse({"error": str(e), "api_url": url}, status_code=502)

    except Exception as e:
        return JSONResponse({"error": str(e), "api_url": url}, status_code=502)


app = FastAPI(title=APP_TITLE)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/doctors")


@app.get("/doctors", response_class=HTMLResponse)
def doctors_page(request: FRequest):
    return templates.TemplateResponse(
        "doctors.html",
        {"request": request, "title": "Doctors Base — Final index (Web)"}
    )


# =========================================================
# PROXY API — same endpoints for the browser (NO CORS issues)
# =========================================================

@app.get("/api/health")
def proxy_health():
    return _api_call("GET", "/api/health")


@app.get("/api/doctors")
def proxy_get_doctors():
    return _api_call("GET", "/api/doctors")


@app.post("/api/doctors/save")
def proxy_save_doctors(payload: Dict[str, Any]):
    return _api_call("POST", "/api/doctors/save", payload)


@app.post("/api/doctors/delete")
def proxy_delete_doctors(payload: Dict[str, Any]):
    return _api_call("POST", "/api/doctors/delete", payload)


@app.post("/api/doctors/clear_all")
def proxy_clear_all():
    return _api_call("POST", "/api/doctors/clear_all", {})


# Import preview — stays in WEB (no DB write, no ID gen)
@app.post("/api/doctors/import_preview")
async def import_preview(file: UploadFile = File(...)):
    try:
        content = await file.read()
        wb = load_workbook(filename=content, read_only=True, data_only=True)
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

        out: List[Dict[str, Any]] = []

        def get(row, i: Optional[int]) -> str:
            if i is None or i >= len(row):
                return ""
            v = row[i]
            return "" if v is None else str(v).strip()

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


# Export — redirect straight to API (download)
@app.get("/api/doctors/export")
def export_redirect():
    return RedirectResponse(f"{API_URL}/api/doctors/export")


if __name__ == "__main__":
    import uvicorn
    host = os.environ.get("FINAL_INDEX_HOST", "127.0.0.1")
    port = int(os.environ.get("FINAL_INDEX_WEB_PORT", "5000"))
    reload_flag = os.environ.get("FINAL_INDEX_RELOAD", "0") == "1"
    uvicorn.run("web.app:app", host=host, port=port, reload=reload_flag)
