"""Zaman noktaları: ekleme, sıralama ve hangi değişkenin ne zaman toplanacağı tablosu (yalnızca yetkili yöneticiler)."""
from typing import List, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

import database
import models
import visit_service
from guards import current_user, managed_project
from web import templates

router = APIRouter()


def _back(project_id: int, error: Optional[str] = None, saved: bool = False):
    suffix = f"?error={quote(error)}" if error else "?saved=1" if saved else ""
    return RedirectResponse(url=f"/project/{project_id}/visits{suffix}", status_code=303)


def _find(project: models.Project, visit_id: int) -> Optional[models.Visit]:
    return next((v for v in project.visits if v.id == visit_id), None)


@router.get("/project/{project_id}/visits", response_class=HTMLResponse)
def visits_page(
    project_id: int,
    request: Request,
    error: Optional[str] = None,
    saved: Optional[int] = None,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    return templates.TemplateResponse(
        "visits.html",
        {
            "request": request, "user": user, "project": project, "error": error, "saved": saved == 1,
            "plan": visit_service.schedule(db, project),
            "data_cells": visit_service.cells_with_data(db, project),
            "has_variables": any(sec.variables for sec in project.sections),
        },
    )


@router.post("/project/{project_id}/visits/create")
def create_visit(
    project_id: int,
    name: str = Form(""),
    code: str = Form(""),
    copy_from: str = Form(""),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    try:
        visit_service.create(db, project, name, code, int(copy_from) if copy_from.isdigit() else None)
    except visit_service.VisitError as exc:
        return _back(project_id, str(exc))
    db.commit()
    return _back(project_id)


# "schedule" adresi, {visit_id} içeren adreslerden önce tanımlanmalıdır
@router.post("/project/{project_id}/visits/schedule")
def save_schedule(
    project_id: int,
    cell: List[str] = Form(default=[]),
    shown_visits: List[int] = Form(default=[]),
    shown_vars: List[int] = Form(default=[]),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    wanted = set()
    for item in cell:
        visit_id, _, var_id = item.partition(":")
        if visit_id.isdigit() and var_id.isdigit():
            wanted.add((int(visit_id), int(var_id)))
    try:
        visit_service.update_schedule(db, project, {(a, b) for a in shown_visits for b in shown_vars}, wanted)
    except visit_service.VisitError as exc:
        return _back(project_id, str(exc))
    db.commit()
    return _back(project_id, saved=True)


@router.post("/project/{project_id}/visits/{visit_id}/edit")
def edit_visit(
    project_id: int,
    visit_id: int,
    name: str = Form(""),
    code: str = Form(""),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    visit = _find(project, visit_id)
    if visit:
        try:
            visit_service.rename(project, visit, name, code)
        except visit_service.VisitError as exc:
            return _back(project_id, str(exc))
        db.commit()
    return _back(project_id)


@router.post("/project/{project_id}/visits/{visit_id}/move")
def move_visit(
    project_id: int,
    visit_id: int,
    direction: str = Form(...),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    visit = _find(project, visit_id)
    if visit:
        visit_service.move(project, visit, direction)
        db.commit()
    return _back(project_id)


@router.post("/project/{project_id}/visits/{visit_id}/delete")
def delete_visit(
    project_id: int,
    visit_id: int,
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    visit = _find(project, visit_id)
    if visit:
        try:
            visit_service.delete(db, project, visit)
        except visit_service.VisitError as exc:
            return _back(project_id, str(exc))
        db.commit()
    return _back(project_id)
