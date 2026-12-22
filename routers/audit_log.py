"""Denetim izi ekranı (yalnızca yetkili yöneticiler; salt okunur). Kayıt yazan kod: audit.py"""
from datetime import datetime, timedelta
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

import audit
import auth
import database
import models
from permissions import admin_has_project
from web import templates

router = APIRouter()

AUDIT_PER_PAGE = 50


@router.get("/project/{project_id}/audit", response_class=HTMLResponse)
def view_audit(
    project_id: int,
    request: Request,
    q: str = "",
    event: str = "",
    user_id: str = "",
    date_from: str = "",
    date_to: str = "",
    page: int = 1,
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    if user.role != "admin" or not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)
    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project:
        return RedirectResponse(url="/dashboard", status_code=303)

    A = models.AuditLog
    query = db.query(A).filter(A.project_id == project_id)
    q = q.strip().lower()
    if q:
        query = query.filter(A.case_code.contains(q, autoescape=True))
    if event in audit.EVENTS:
        query = query.filter(A.event == event)
    if user_id.isdigit():
        query = query.filter(A.user_id == int(user_id))
    try:
        if date_from:
            d0 = datetime.strptime(date_from, "%Y-%m-%d")
            query = query.filter(A.created_at >= d0 - timedelta(hours=3))
        if date_to:
            d1 = datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1)
            query = query.filter(A.created_at < d1 - timedelta(hours=3))
    except ValueError:
        date_from = date_to = ""

    total = query.count()
    pages = max(1, -(-total // AUDIT_PER_PAGE))
    page = min(max(page, 1), pages)
    rows = (
        query.order_by(A.created_at.desc(), A.id.desc())
        .offset((page - 1) * AUDIT_PER_PAGE).limit(AUDIT_PER_PAGE).all()
    )
    actors = (
        db.query(A.user_id, A.user_name, A.user_username)
        .filter(A.project_id == project_id, A.user_id.isnot(None))
        .distinct().all()
    )
    seen, actor_opts = set(), []
    for uid, name, uname in sorted(actors, key=lambda a: (a[1] or "").lower()):
        if uid not in seen:
            seen.add(uid)
            actor_opts.append({"id": uid, "label": f"{name or '?'} ({uname or '?'})"})
    qs = urlencode({k: v for k, v in {"q": q, "event": event, "user_id": user_id,
                                      "date_from": date_from, "date_to": date_to}.items() if v})
    return templates.TemplateResponse(
        "audit.html",
        {
            "request": request, "user": user, "project": project,
            "rows": [{"r": r, "time": audit.to_local(r.created_at), "event_label": audit.EVENTS.get(r.event, r.event)} for r in rows],
            "total": total, "page": page, "pages": pages, "per_page": AUDIT_PER_PAGE,
            "q": q, "event": event, "user_id": user_id, "date_from": date_from, "date_to": date_to,
            "events": audit.EVENTS, "actors": actor_opts, "qs": ("&" + qs) if qs else "",
            "active_nav": "audit",
        },
    )
