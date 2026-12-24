import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .database import UPLOAD_DIR, Base, engine, migrate
from .routers import archived, books, borrowed, data, ocr, sync

Base.metadata.create_all(bind=engine)
migrate()

app = FastAPI(title="Babel", description="Library Catalogue Manager API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",  # SvelteKit dev server
        "http://localhost:3000",  # SvelteKit production
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(books.router)
app.include_router(borrowed.router)
app.include_router(archived.router)
app.include_router(ocr.router)
app.include_router(data.router)
app.include_router(sync.router)

# Serve uploaded files (covers, etc.)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


@app.get("/api/health")
def health():
    return {"status": "ok"}


# The macOS app (app/desktop.py) also serves the static frontend build from
# here, so one local server answers both the UI and the API. Docker and dev
# leave BABEL_FRONTEND_DIR unset and serve the frontend from SvelteKit.
FRONTEND_DIR = os.environ.get("BABEL_FRONTEND_DIR")
if FRONTEND_DIR:
    frontend_root = Path(FRONTEND_DIR).resolve()
    index_html = frontend_root / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        # Unknown /api paths are API errors, not pages.
        if path == "api" or path.startswith(("api/", "uploads/")):
            raise HTTPException(status_code=404)
        file = (frontend_root / path).resolve()
        if path and file.is_file() and file.is_relative_to(frontend_root):
            return FileResponse(file)
        # Client-side route such as /books/12: the SPA shell renders it.
        return FileResponse(index_html)
