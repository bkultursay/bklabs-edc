"""Çalışmanın üyeleri ve merkezleri: sayfa, üye ekleme/çıkarma, analiz izni, merkezler arası görünüm."""
from typing import Optional

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

import audit
import database
import member_service
import models
from guards import current_user, managed_project, master_user
from permissions import can_manage_account
from web import members_url, public_base_url, templates

router = APIRouter()


def _back(project_id: int, **kwargs) -> RedirectResponse:
    return RedirectResponse(url=members_url(project_id, **kwargs), status_code=303)


def _member(db: Session, project_id: int, user_id: int) -> Optional[models.ProjectMember]:
    return db.query(models.ProjectMember).filter_by(project_id=project_id, user_id=user_id).first()


@router.get("/project/{project_id}/members", response_class=HTMLResponse)
def members_page(
    project_id: int,
    request: Request,
    error: Optional[str] = None,
    msg: Optional[str] = None,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    groups = member_service.groups(db, project)
    people = [m.user for g in groups for m in g["members"]]
    editable = {u.id for u in people if can_manage_account(user, u, db)}
    return templates.TemplateResponse(
        "members.html",
        {
            "request": request, "user": user, "project": project, "groups": groups, "editable": editable,
            "sites": [g["site"] for g in groups if g["site"]], "candidates": member_service.candidates(db, user, project),
            "resets": member_service.pending_resets(db, list(editable)), "base_url": public_base_url(request),
            "error": error, "msg": msg,
        },
    )


@router.post("/projects/{project_id}/members/add")
def add_member(
    project_id: int,
    user_id: int = Form(...),
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    target = next((u for u in member_service.candidates(db, user, project) if u.id == user_id), None)
    if target:
        db.add(models.ProjectMember(project_id=project_id, user_id=target.id))
        audit.record(db, user, project_id, "member_added", detail=f"{target.full_name} ({target.username})")
        db.commit()
        return _back(project_id, msg=f"{target.full_name} çalışmaya eklendi.")
    return _back(project_id)


@router.post("/projects/{project_id}/members/{user_id}/remove")
def remove_member(
    project_id: int,
    user_id: int,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    """Koordinatör yalnızca araştırmacıyı çıkarabilir; koordinatörün yetkisini master admin kaldırır."""
    member = _member(db, project_id, user_id)
    if member and can_manage_account(user, member.user, db):
        name = member.user.full_name
        audit.record(db, user, project_id, "member_removed", detail=f"{name} ({member.user.username})")
        db.delete(member)
        db.commit()
        return _back(project_id, msg=f"{name} çalışmadan çıkarıldı. Girdiği veriler duruyor.")
    return _back(project_id)


@router.post("/projects/{project_id}/members/{user_id}/analysis")
def set_analysis_permission(
    project_id: int,
    user_id: int,
    allow: str = Form(""),
    user: models.User = Depends(master_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    """Analiz izni: yalnızca master admin, yalnızca çalışmanın üyesi olan araştırmacıya verir."""
    member = _member(db, project_id, user_id)
    wanted = allow == "1"
    if member and member.user.role == "researcher" and bool(member.can_analyze) != wanted:
        member.can_analyze = wanted
        audit.record(db, user, project_id, "analysis_granted" if wanted else "analysis_revoked",
                     detail=f"{member.user.full_name} ({member.user.username})")
        db.commit()
    return _back(project_id)


@router.post("/projects/{project_id}/cross-center")
def toggle_cross_center(
    project_id: int,
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    project.allow_peer_view = not project.allow_peer_view
    db.commit()
    return _back(project_id)
