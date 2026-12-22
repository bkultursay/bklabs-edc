"""Uygulamalı Tur sayfası ve demo alanına giriş, rol değiştirme, baştan başlatma, çıkış."""
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

import auth
import database
import demo
import demo_seed
import demo_tour
from middleware import drop_demo_cookies, SPACE_COOKIE
from web import DEMO_MODE, is_https, templates

router = APIRouter()
templates.env.globals["tour_steps"] = demo_tour.steps_for


def _enter(request: Request, area: demo.Area) -> RedirectResponse:
    response = RedirectResponse(url="/dashboard?tur=1", status_code=303)
    options = {"samesite": "lax", "secure": is_https(request), "max_age": demo.LIFETIME}
    response.set_cookie(demo.COOKIE, demo.to_token(area), httponly=True, **options)
    response.set_cookie(SPACE_COOKIE, area.tag, **options)  # sayfadaki betik okur; gizli bilgi içermez
    return response


def _allowed(request: Request, db: Session) -> bool:
    """Demoya hesabı olan herkes girebilir; hesabı olmayanlar yalnızca DEMO_MODE açıkken."""
    return DEMO_MODE or getattr(request.state, "demo", None) is not None or auth.get_current_user(request, db) is not None


@router.get("/tur", response_class=HTMLResponse)
def tour_page(request: Request, full: int = 0, db: Session = Depends(database.get_db)):
    if not _allowed(request, db):
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse(
        "tour.html",
        {
            "request": request, "roles": demo_tour.ROLE_CARDS, "full": full == 1,
            "steps": {role: len(steps) for role, steps in demo_tour.STEPS.items()},
            "citation": demo_seed.load_definition()["citation"],
        },
    )


@router.post("/demo/start")
def start(request: Request, role: str = Form(...), db: Session = Depends(database.get_db)):
    """Role girer: demo alanı varsa aynı verilerle rol değiştirir, yoksa yeni alan açar."""
    if role not in demo.ROLES:
        return RedirectResponse(url="/tur", status_code=303)
    if not _allowed(request, db):
        return RedirectResponse(url="/", status_code=303)
    area = getattr(request.state, "demo", None)
    if area:
        area = demo.Area(area.id, role, area.created)
        demo.restore_role_user(area)
    else:
        try:
            area = demo.create(role)
        except demo.DemoFull:
            return RedirectResponse(url="/tur?full=1", status_code=303)
    return _enter(request, area)


@router.post("/demo/reset")
def reset(request: Request):
    """Aynı rolle temiz bir örnek açar, eskisini siler."""
    area = getattr(request.state, "demo", None)
    if not area:
        return RedirectResponse(url="/", status_code=303)
    demo.discard(area)
    try:
        return _enter(request, demo.create(area.role))
    except demo.DemoFull:
        response = RedirectResponse(url="/tur?full=1", status_code=303)
        drop_demo_cookies(response)
        return response


@router.post("/demo/exit")
def leave(request: Request):
    area = getattr(request.state, "demo", None)
    if area:
        demo.discard(area)
    response = RedirectResponse(url="/", status_code=303)
    drop_demo_cookies(response)
    return response
