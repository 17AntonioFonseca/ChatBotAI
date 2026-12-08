"""Subscrição de notificações no aparelho (iPhone: a app tem de estar no ecrã principal)."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Request

from .app import authed
from .state import AppState

router = APIRouter(prefix="/api/push")


def service(request: Request):
    return request.app.state.push


@router.get("/key")
def key(state: AppState = Depends(authed), svc=Depends(service)):
    return {"key": svc.public_key(), "subscriptions": svc.count()}


@router.post("/subscribe")
def subscribe(body: dict = Body(...), state: AppState = Depends(authed), svc=Depends(service)):
    if not body.get("endpoint") or "keys" not in body:
        raise HTTPException(422, "Subscrição inválida.")
    return {"subscriptions": svc.subscribe({"endpoint": body["endpoint"], "keys": body["keys"]})}


@router.post("/unsubscribe")
def unsubscribe(body: dict = Body(...), state: AppState = Depends(authed), svc=Depends(service)):
    return {"subscriptions": svc.unsubscribe(str(body.get("endpoint", "")))}


@router.post("/test")
def test(state: AppState = Depends(authed), svc=Depends(service)):
    return {"sent": svc.send_test()}
