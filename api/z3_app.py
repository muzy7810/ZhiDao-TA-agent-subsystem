"""Serve the built SPA and API from one loopback-only deployment process."""
import os
from pathlib import Path

from fastapi import HTTPException, status
from fastapi.responses import FileResponse

from app.main import app

dist = Path(os.getenv("WEB_DIST_DIR", "../web/dist")).resolve()
index = dist / "index.html"
if not index.is_file():
    raise RuntimeError(f"WEB_DIST_DIR does not contain index.html: {dist}")


@app.middleware("http")
async def deployment_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; font-src 'self' data:; connect-src 'self'; "
        "object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
    )
    return response


@app.get("/{full_path:path}", include_in_schema=False)
def spa(full_path: str):
    if full_path == "health" or full_path.startswith("api/"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    target = (dist / full_path).resolve()
    if target.is_file() and (target == dist or dist in target.parents):
        return FileResponse(target)
    return FileResponse(index)
