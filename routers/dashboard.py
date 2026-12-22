"""Kontrol paneli, proje oluşturma, proje üyeleri ve merkezler arası görünüm."""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload, Session

import auth
import database
import models
from permissions import admin_has_project, is_master, managed_users_query, my_project_ids, visible_cases
from web import public_base_url, templates

router = APIRouter()


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request,
    site_error: Optional[str] = None,
    site_msg: Optional[str] = None,
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project_loaders = (
        selectinload(models.Project.sections).selectinload(models.Section.variables),
        selectinload(models.Project.members),
    )
    resets = []
    site_user_counts = {}
    site_case_counts = {}

    if user.role == "admin":
        project_query = db.query(models.Project).options(*project_loaders)
        if not user.is_master:
            project_query = project_query.filter(models.Project.id.in_(my_project_ids(user, db) or [-1]))
        projects = project_query.order_by(models.Project.created_at.desc()).all()
        project_ids = [p.id for p in projects]
        all_users = (
            managed_users_query(user, db).options(joinedload(models.User.site))
            .order_by(models.User.created_at.desc()).all()
        )
        managed_ids = [u.id for u in all_users]
        sites = db.query(models.Site).order_by(models.Site.name.asc()).all()
        invites = (
            db.query(models.InviteToken)
            .options(joinedload(models.InviteToken.project), joinedload(models.InviteToken.site))
            .filter(models.InviteToken.project_id.in_(project_ids or [-1]))
            .order_by(models.InviteToken.created_at.desc()).limit(30).all()
        )
        resets = (
            db.query(models.PasswordResetToken)
            .options(joinedload(models.PasswordResetToken.user))
            .filter(
                models.PasswordResetToken.used_at.is_(None),
                models.PasswordResetToken.expires_at > datetime.utcnow(),
                models.PasswordResetToken.user_id.in_(managed_ids or [-1]),
            )
            .order_by(models.PasswordResetToken.created_at.desc()).all()
        )
        site_user_counts = {}
        for u in all_users:
            site_user_counts[u.site_id] = site_user_counts.get(u.site_id, 0) + 1
        site_case_query = db.query(models.Case.site_id, func.count(models.Case.id))
        if not user.is_master:
            site_case_query = site_case_query.filter(models.Case.project_id.in_(project_ids or [-1]))
        site_case_counts = dict(site_case_query.group_by(models.Case.site_id).all())
    else:
        projects = (
            db.query(models.Project).options(*project_loaders)
            .join(models.ProjectMember)
            .filter(models.ProjectMember.user_id == user.id)
            .order_by(models.Project.created_at.desc())
            .all()
        )
        all_users = []
        sites = []
        invites = []

    # Vaka sayıları SQL ile hesaplanır; araştırmacı yalnızca görebildiği vakaları sayar
    total_counts = dict(
        db.query(models.Case.project_id, func.count(models.Case.id)).group_by(models.Case.project_id).all()
    )
    if user.role == "admin":
        case_counts = total_counts  # projeler zaten yetkiye göre süzüldü
    else:
        case_counts = {p.id: visible_cases(user, p, db).count() for p in projects}
    project_has_cases = {p.id: total_counts.get(p.id, 0) > 0 for p in projects}

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "user": user,
            "projects": projects,
            "all_users": all_users,
            "sites": sites,
            "invites": invites,
            "resets": resets,
            "case_counts": case_counts,
            "project_has_cases": project_has_cases,
            "site_user_counts": site_user_counts,
            "site_case_counts": site_case_counts,
            "site_error": site_error,
            "site_msg": site_msg,
            "base_url": public_base_url(request),
            "now": datetime.utcnow(),
        }
    )


@router.post("/projects/create")
def create_project(
    request: Request,
    title: str = Form(...),
    allow_peer_view: Optional[str] = Form(None),
    is_longitudinal: Optional[str] = Form(None),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or not is_master(user):
        return RedirectResponse(url="/dashboard", status_code=303)

    new_project = models.Project(
        title=title.strip(),
        allow_peer_view=(allow_peer_view == "true"),
        is_longitudinal=(is_longitudinal == "true")
    )
    db.add(new_project)
    db.commit()
    db.refresh(new_project)

    default_visit = models.Visit(project_id=new_project.id, name="Ana Form", order_index=1)
    db.add(default_visit)
    db.commit()

    return RedirectResponse(url="/dashboard", status_code=303)


@router.post("/projects/{project_id}/members")
def update_project_members(
    project_id: int,
    request: Request,
    user_ids: List[int] = Form(default=[]),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    # Aktörün yönetebildiği kullanıcılar dışındaki üyelikler korunur (ör. koordinatör, master'ın verdiği
    # koordinatör yetkilerini veya başka projelerin kişilerini silemez).
    candidates = {u.id: u for u in managed_users_query(user, db).filter(models.User.is_master == False).all()}  # noqa: E712
    if not is_master(user):
        candidates = {i: u for i, u in candidates.items() if u.role == "researcher"}
    current = {m.user_id for m in db.query(models.ProjectMember).filter(models.ProjectMember.project_id == project_id).all()}
    wanted = {uid for uid in user_ids if uid in candidates}
    to_remove = (current & set(candidates)) - wanted
    to_add = wanted - current
    if to_remove:
        db.query(models.ProjectMember).filter(
            models.ProjectMember.project_id == project_id, models.ProjectMember.user_id.in_(to_remove)
        ).delete(synchronize_session=False)
    for uid in to_add:
        db.add(models.ProjectMember(project_id=project_id, user_id=uid))
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@router.post("/projects/{project_id}/cross-center")
def toggle_cross_center(project_id: int, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if project:
        project.allow_peer_view = not project.allow_peer_view
        db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)
