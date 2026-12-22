"""Kontrol paneli, proje oluşturma, proje üyeleri ve merkezler arası görünüm."""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload, Session

import audit
import database
import models
from guards import current_user, managed_project, master_user
from permissions import is_master, managed_users_query, my_project_ids, visible_cases
from web import public_base_url, templates

router = APIRouter()


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request,
    site_error: Optional[str] = None,
    site_msg: Optional[str] = None,
    user: models.User = Depends(current_user),
    db: Session = Depends(database.get_db),
):
    project_loaders = (
        selectinload(models.Project.sections).selectinload(models.Section.variables),
        selectinload(models.Project.members).joinedload(models.ProjectMember.user).joinedload(models.User.site),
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
    title: str = Form(...),
    allow_peer_view: Optional[str] = Form(None),
    user: models.User = Depends(master_user),
    db: Session = Depends(database.get_db),
):
    new_project = models.Project(
        title=title.strip(),
        allow_peer_view=(allow_peer_view == "true"),
    )
    db.add(new_project)
    db.commit()
    db.refresh(new_project)

    db.add(models.Visit(project_id=new_project.id, name="Başlangıç", code="baslangic", order_index=1))
    db.commit()

    return RedirectResponse(url="/dashboard", status_code=303)


@router.post("/projects/{project_id}/members")
def update_project_members(
    project_id: int,
    user_ids: List[int] = Form(default=[]),
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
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


@router.post("/projects/{project_id}/analysts")
def update_project_analysts(
    project_id: int,
    user_ids: List[int] = Form(default=[]),
    user: models.User = Depends(master_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    """Analiz izni: yalnızca master admin, yalnızca çalışmanın üyesi olan araştırmacılara verir."""
    for member in project.members:
        if member.user.role != "researcher":
            continue
        wanted = member.user_id in user_ids
        if bool(member.can_analyze) != wanted:
            member.can_analyze = wanted
            audit.record(db, user, project_id, "analysis_granted" if wanted else "analysis_revoked",
                         detail=f"{member.user.full_name} ({member.user.username})")
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@router.post("/projects/{project_id}/cross-center")
def toggle_cross_center(
    project_id: int,
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    project.allow_peer_view = not project.allow_peer_view
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)
