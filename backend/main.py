from __future__ import annotations

from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.models import ComparePayload, RuntimeSettingsPayload, SearchPayload
from backend.service import create_comparison, get_stored_comparison, search_catalog
from backend.store import get_runtime_settings, update_runtime_settings

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Buying Assistant")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def read_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/search")
async def search(payload: SearchPayload):
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="Search query is required.")
    try:
        return await search_catalog(payload)
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.post("/api/compare")
async def compare(payload: ComparePayload):
    if len(payload.asins) < 2:
        raise HTTPException(status_code=400, detail="Provide at least two listings to compare.")
    try:
        return await create_comparison(payload)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.get("/api/runtime-settings")
async def runtime_settings():
    return get_runtime_settings()


@app.post("/api/runtime-settings")
async def save_runtime_settings(payload: RuntimeSettingsPayload):
    return update_runtime_settings(payload)


@app.get("/api/comparisons/{comparison_id}")
async def get_comparison(comparison_id: str):
    result = get_stored_comparison(comparison_id)
    if not result:
        raise HTTPException(status_code=404, detail="Comparison not found.")
    return result


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
