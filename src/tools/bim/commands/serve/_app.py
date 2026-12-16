from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from buvis.pybase.adapters import console
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from bim.commands.serve._routes import router as api_router
from bim.commands.serve._security import install_security
from bim.commands.serve._sse import router as sse_router, start_watcher, stop_watcher

if TYPE_CHECKING:
    from bim.settings import BimSettings

STATIC_DIR = Path(__file__).parent / "static"


def create_app(
    default_directory: str,
    archive_directory: str | None = None,
    host: str = "127.0.0.1",
    business_triage_root: str | None = None,
    doc_settings: object = None,
    path_projects: str | None = None,
    path_daily: str | None = None,
    path_articles: str | None = None,
    jira_config: dict[str, Any] | None = None,
    mirrors: dict[str, str | None] | None = None,
    mirror_articles_root: str | None = None,
    bim_settings: BimSettings | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await start_watcher(default_directory)
        try:
            yield
        finally:
            await stop_watcher()

    app = FastAPI(title="bim dashboard", lifespan=_lifespan)
    app.state.default_directory = default_directory
    app.state.archive_directory = archive_directory
    app.state.business_triage_root = business_triage_root
    app.state.doc_settings = doc_settings
    app.state.path_projects = path_projects
    app.state.path_daily = path_daily
    app.state.path_articles = path_articles
    app.state.jira_config = jira_config
    app.state.mirrors = mirrors
    app.state.mirror_articles_root = mirror_articles_root
    app.state.bim_settings = bim_settings if bim_settings is not None else _load_bim_settings()

    install_security(app, host)

    app.include_router(api_router, prefix="/api")
    app.include_router(sse_router, prefix="/api")

    _mount_frontend(app)
    return app


def _load_bim_settings() -> BimSettings | None:
    """Load the server's own bim config (config file + ``BUVIS_BIM_*`` env) as the CLI does.

    Any load failure gives None: the server still starts and the tx actions refuse.
    """
    try:
        from buvis.pybase.configuration import ConfigResolver

        from bim.settings import BimSettings

        return ConfigResolver().resolve(BimSettings)
    except Exception as exc:  # a broken config must never stop the server
        console.warning(f"bim serve: bim settings could not be loaded; tx actions are unavailable: {exc}")
        return None


def _mount_frontend(app: FastAPI) -> None:
    if STATIC_DIR.is_dir() and any(STATIC_DIR.iterdir()):

        @app.get("/", response_class=HTMLResponse, include_in_schema=False)
        async def _index() -> HTMLResponse:
            index_path = STATIC_DIR / "index.html"
            if not index_path.is_file():
                raise HTTPException(status_code=404, detail="index.html not found")
            html = index_path.read_text(encoding="utf-8")
            if app.state.token_in_page:
                script = f'<script>window.__BUVIS_TOKEN__ = "{app.state.buvis_token}";</script>'
                if "</head>" in html:
                    html = html.replace("</head>", f"{script}</head>", 1)
                else:
                    console.warning("bim serve: index.html has no </head>; auth token was not injected")
            return HTMLResponse(html, headers={"Cache-Control": "no-store"})

        app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
    else:
        from fastapi.responses import PlainTextResponse

        @app.get("/{path:path}")
        async def _fallback(path: str) -> PlainTextResponse:
            return PlainTextResponse(
                "Frontend not built. Run: cd src/tools/bim/commands/serve/frontend && npm ci && npm run build"
            )
