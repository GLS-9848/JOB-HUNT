import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text

from .config import get_settings
from .db import engine
from .routers import applications, assistant, auth, integrations, jobs, profile
from .services import discovery
from .services.llm import AIUnavailable

logging.basicConfig(level=logging.INFO)
for name in ("httpx", "httpx2"):
    logging.getLogger(name).setLevel(logging.WARNING)  # request lines would log API keys in URLs


@asynccontextmanager
async def lifespan(_: FastAPI):
    discovery.seed_sources()
    yield


app = FastAPI(title="JOB HUNT API", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
for r in (auth, profile, jobs, applications, assistant, integrations):
    app.include_router(r.router)

_CSP = ("default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")


@app.middleware("http")
async def guard(request: Request, call_next):
    # Browsers cannot add this header to a cross-site form or link, so it stops forged requests.
    if request.url.path.startswith("/api") and request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-requested-with") != "jobhunt":
        return JSONResponse({"detail": "This request did not come from the app."}, 403)
    length = request.headers.get("content-length", "0")
    if length.isdigit() and int(length) > (get_settings().max_upload_mb + 1) * 1024 * 1024:
        return JSONResponse({"detail": f"The file is larger than {get_settings().max_upload_mb} MB."}, 413)
    response = await call_next(request)
    h = response.headers
    h["X-Content-Type-Options"], h["Referrer-Policy"], h["X-Frame-Options"] = "nosniff", "no-referrer", "DENY"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api"):
        h.setdefault("Cache-Control", "no-store")
    if request.url.path != "/api/docs":
        h["Content-Security-Policy"] = _CSP
    if get_settings().cookie_secure:
        h["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.exception_handler(AIUnavailable)
async def ai_unavailable(_: Request, e: AIUnavailable):
    return JSONResponse({"detail": str(e), "code": e.code}, 409 if e.code in ("ai_not_configured", "ai_consent", "no_profile", "needs_job") else 502)


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, e: RequestValidationError):
    """One readable sentence, without echoing what was typed."""
    first = e.errors()[0]
    field = str(first["loc"][-1]).replace("_", " ")
    msg = first["msg"].removeprefix("Value error, ")
    return JSONResponse({"detail": msg if first["type"] == "value_error" and "email" not in field else f"Check “{field}”: {msg[0].lower() + msg[1:]}"}, 422)


@app.get("/api/health")
def health():
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def unknown(path: str):
    raise HTTPException(404, "Not found.")


if (static := get_settings().static_dir) and static.is_dir():
    root = static.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        """Serves the built interface. Unknown paths get the app itself, which handles its own routes."""
        f = (root / path).resolve()
        if path and f.is_file() and f.is_relative_to(root):
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(f, headers={"Cache-Control": cache})
        if path.startswith("assets/"):
            raise HTTPException(404)
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})
