"""Çalışma listesi ve yeni çalışma. Master admin burada ayrıca hiçbir çalışmada olmayan hesapları görür."""
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import joinedload, Session

import database
import models
from guards import current_user, master_user
from member_service import pending_resets
from nav import my_projects
from permissions import visible_cases
from web import public_base_url, templates

router = APIRouter()


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request,
    error: Optional[str] = None,
    msg: Optional[str] = None,
    user: models.User = Depends(current_user),
    db: Session = Depends(database.get_db),
):
    projects = my_projects(user, db)
    if user.role == "admin":
        counts = dict(db.query(models.Case.project_id, func.count(models.Case.id)).group_by(models.Case.project_id).all())
    else:  # araştırmacı yalnızca görebildiği vakaları sayar
        counts = {p.id: visible_cases(user, p, db).count() for p in projects}
    members = dict(
        db.query(models.ProjectMember.project_id, func.count(models.ProjectMember.id))
        .group_by(models.ProjectMember.project_id).all()
    )

    loose = []
    if user.is_master:
        member_ids = db.query(models.ProjectMember.user_id)
        loose = (
            db.query(models.User).options(joinedload(models.User.site))
            .filter(models.User.is_master == False, models.User.id.notin_(member_ids))  # noqa: E712
            .order_by(models.User.full_name).all()
        )
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request, "user": user, "projects": projects, "case_counts": counts, "member_counts": members,
            "loose": loose, "sites": db.query(models.Site).order_by(models.Site.name).all() if loose else [],
            "resets": pending_resets(db, [u.id for u in loose]), "base_url": public_base_url(request),
            "error": error, "msg": msg,
        },
    )


@router.post("/projects/create")
def create_project(
    title: str = Form(...),
    allow_peer_view: Optional[str] = Form(None),
    user: models.User = Depends(master_user),
    db: Session = Depends(database.get_db),
):
    title = " ".join(title.split())
    if not title:
        return RedirectResponse(url=f"/dashboard?error={quote('Çalışmanın adını yazın.')}", status_code=303)
    new_project = models.Project(
        title=title,
        allow_peer_view=(allow_peer_view == "true"),
    )
    db.add(new_project)
    db.commit()
    db.refresh(new_project)

    db.add(models.Visit(project_id=new_project.id, name="Başlangıç", code="baslangic", order_index=1))
    db.commit()

    return RedirectResponse(url=f"/project/{new_project.id}", status_code=303)
