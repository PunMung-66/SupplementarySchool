from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .controllers import attendance, auth, cleanup, courses, dashboard, payments, reports, schedule, settings as settings_ctl, students
from .errors import DomainError


def create_app() -> FastAPI:
    app = FastAPI(title="KM Attendance", version="0.1.0")
    for r in (auth.router, students.router, courses.router, schedule.router, payments.router, reports.router, attendance.router, dashboard.router, settings_ctl.router, cleanup.router):
        app.include_router(r)

    @app.exception_handler(DomainError)
    def domain_error(_: Request, exc: DomainError):
        return JSONResponse({"detail": exc.message}, status_code=exc.status_code)

    @app.get("/api/health")
    def health():
        return {"ok": True, "version": settings.version}

    # Production: serve the built React app on the same port.
    dist = Path(settings.frontend_dist)
    if (dist / "index.html").exists():
        if (dist / "assets").exists():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                raise HTTPException(404)
            f = (dist / path).resolve()
            if path and f.is_file() and dist.resolve() in f.parents:
                return FileResponse(f)
            return FileResponse(dist / "index.html")

    return app


app = create_app()
