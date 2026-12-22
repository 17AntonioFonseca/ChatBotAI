"""Aplicação FastAPI: autenticação, rotas por área e ficheiros da PWA."""

from __future__ import annotations

import mimetypes
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from docuchat.config import Settings, load_settings
from docuchat.errors import DocuChatError, explain_error
from docuchat.vault import WrongPassphraseError

from .push import PushService, start_scheduler, webpush_sender
from .state import AppState, Throttled

COOKIE = "dc_session"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
mimetypes.add_type("application/manifest+json", ".webmanifest")  # o Windows não conhece este tipo
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"


def authed(request: Request) -> AppState:
    """Exige sessão válida; pedidos que alteram dados têm de trazer o cabeçalho próprio (anti-CSRF)."""
    state: AppState = request.app.state.dc
    if not state.valid(request.cookies.get(COOKIE)):
        raise HTTPException(401, "Sessão terminada. Entra de novo.")
    if request.method not in SAFE_METHODS and request.headers.get("x-requested-with") != "docuchat":
        raise HTTPException(403, "Pedido recusado.")
    return state


def _csrf(request: Request) -> None:
    if request.method not in SAFE_METHODS and request.headers.get("x-requested-with") != "docuchat":
        raise HTTPException(403, "Pedido recusado.")


def _auth_router() -> APIRouter:
    router = APIRouter(prefix="/api/auth")

    @router.get("/status")
    def status(request: Request):
        s: AppState = request.app.state.dc
        return {"exists": s.exists, "unlocked": s.valid(request.cookies.get(COOKIE)), "provider": s.settings.provider,
                "ready": s.settings.ready, "chat_model": s.settings.active_chat_model}

    def _start(response: Response, token: str) -> dict:
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=60 * 60 * 24 * 30)
        return {"ok": True}

    @router.post("/create", dependencies=[Depends(_csrf)])
    def create(request: Request, response: Response, body: dict = Body(...)):
        return _start(response, request.app.state.dc.create(str(body.get("passphrase", ""))))

    @router.post("/unlock", dependencies=[Depends(_csrf)])
    def unlock(request: Request, response: Response, body: dict = Body(...)):
        return _start(response, request.app.state.dc.unlock(str(body.get("passphrase", ""))))

    @router.post("/lock", dependencies=[Depends(_csrf)])
    def lock(request: Request, response: Response):
        request.app.state.dc.lock()
        response.delete_cookie(COOKIE)
        return {"ok": True}

    return router


def create_app(settings: Settings | None = None, *, llm_factory=None, embeddings_factory=None, idle_seconds: int = 1800, clock=time.monotonic, static_dir: Path | None = WEB_DIST, push_sender=None, push_interval: float | None = 30) -> FastAPI:
    from . import routes_agenda, routes_assistant, routes_docs, routes_push, routes_today, routes_training

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        stop = start_scheduler(app.state.push, push_interval) if push_interval else None
        yield
        if stop:
            stop()

    app = FastAPI(title="Personal Goat", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.dc = AppState(settings or load_settings(), llm_factory, embeddings_factory, idle_seconds, clock)
    app.state.push = PushService(lambda: app.state.dc.vault, push_sender or webpush_sender)

    @app.exception_handler(Throttled)
    async def _throttled(_: Request, exc: Throttled):
        return JSONResponse({"detail": str(exc)}, status_code=429)

    @app.exception_handler(WrongPassphraseError)
    async def _wrong(_: Request, exc: WrongPassphraseError):
        return JSONResponse({"detail": str(exc)}, status_code=401)

    @app.exception_handler(DocuChatError)
    async def _domain(_: Request, exc: DocuChatError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception):
        return JSONResponse({"detail": explain_error(exc)}, status_code=502)

    app.include_router(_auth_router())
    for module in (routes_docs, routes_agenda, routes_training, routes_today, routes_assistant, routes_push):
        app.include_router(module.router)
    app.include_router(routes_agenda.feed_router)

    if static_dir and Path(static_dir).is_dir():
        static = Path(static_dir)
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            file = (static / path).resolve()
            if path and file.is_file() and static.resolve() in file.parents:
                # nomes fixos (sw.js, manifesto, ícones): o navegador confirma sempre se mudaram
                return FileResponse(file, headers={"Cache-Control": "no-cache"})
            if Path(path).suffix:
                raise HTTPException(404, "Ficheiro não encontrado.")  # nunca devolver a página no lugar de um ícone ou script
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})

    return app
