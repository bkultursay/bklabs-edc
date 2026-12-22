"""Vaka listesi, veri girişi ve kilitleme."""
import json
import math
from collections import defaultdict
from typing import List, Optional
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import and_, func
from sqlalchemy.orm import joinedload, selectinload, Session

import audit
import case_service
import database
import models
import visit_service
from guards import current_user, managed_project, member_project
from permissions import can_edit_case, visible_cases
from web import get_user_initials, templates

router = APIRouter()

CASES_PER_PAGE = 50


@router.get("/project/{project_id}/cases", response_class=HTMLResponse)
def list_cases(
    project_id: int,
    request: Request,
    site_id: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    visit_id: Optional[str] = Query(None),
    page: int = Query(1),
    error: Optional[str] = None,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(member_project),
    db: Session = Depends(database.get_db),
):
    base_query = visible_cases(user, project, db)

    # Merkez filtresi (Admin veya cross-center açıkken kullanılabilir)
    sites = db.query(models.Site).order_by(models.Site.name.asc()).all()
    selected_site_id = int(site_id) if site_id and site_id.isdigit() else None
    selected_site = None
    site_contacts = []

    if selected_site_id:
        selected_site = next((s for s in sites if s.id == selected_site_id), None)
        if selected_site:
            base_query = base_query.filter(models.Case.site_id == selected_site.id)
            site_contacts = db.query(models.User).filter(models.User.site_id == selected_site.id).all()
    elif user.role != "admin" and user.site_id:
        selected_site = next((s for s in sites if s.id == user.site_id), None)
        if selected_site:
            site_contacts = db.query(models.User).filter(models.User.site_id == selected_site.id).all()

    # --- Zaman noktası seçimi: seçilirse sütunlar bölümler, "tümü"nde sütunlar zaman noktalarıdır ---
    plan = visit_service.schedule(db, project)
    visits = visit_service.active_visits(project, plan)
    multi_visit = len(visits) > 1
    selected_visit = visits[0]
    if multi_visit:
        selected_visit = next((v for v in visits if str(v.id) == visit_id), None)
    scope = [selected_visit] if selected_visit else visits
    scope_ids = [v.id for v in scope]
    sections = list(project.sections)
    section_of = {v.id: sec.id for sec in sections for v in sec.variables}

    # Sütun = (başlık, anahtar, o sütunda doldurulması beklenen alan sayısı, bağlantı parametresi)
    columns = []
    if selected_visit:
        for sec in sections:
            expected = sum(1 for v in sec.variables if v.id in plan[selected_visit.id])
            if expected or not multi_visit:
                columns.append({"title": sec.title, "key": sec.id, "total": expected,
                                "qs": f"visit_id={selected_visit.id}&section_id={sec.id}"})
    else:
        columns = [{"title": v.name, "key": v.id, "total": len(plan[v.id]), "qs": f"visit_id={v.id}"} for v in visits]

    # --- Özet istatistikler: tüm (merkez filtreli) vakalar üzerinde, SQL ile ---
    ids_stmt = base_query.with_entities(models.Case.id).statement
    locked_ids = visit_service.fully_locked_case_ids(db, scope).scalar_subquery()
    total_cases = base_query.count()
    locked_count = base_query.filter(models.Case.id.in_(locked_ids)).count()

    # Doluluk: yalnızca o zaman noktasında toplanması istenen alanlar sayılır; "Veri yok" da doludur
    CV, VV = models.CaseValue, models.VisitVariable
    filled_rows = (
        db.query(CV.case_id, CV.visit_id, models.Variable.section_id, func.count(CV.id))
        .join(models.Variable, models.Variable.id == CV.variable_id)
        .join(VV, and_(VV.visit_id == CV.visit_id, VV.variable_id == CV.variable_id))
        .filter(
            CV.case_id.in_(ids_stmt),
            CV.visit_id.in_(scope_ids),
            models.Variable.section_id.in_([s.id for s in sections]),
            models.Variable.is_archived == False,
            visit_service.has_entry(),
        )
        .group_by(CV.case_id, CV.visit_id, models.Variable.section_id)
        .all()
    )
    filled = defaultdict(lambda: defaultdict(int))  # case_id -> {sütun anahtarı: dolu alan sayısı}
    section_filled = defaultdict(int)
    for case_id, row_visit_id, sec_id, n in filled_rows:
        filled[case_id][sec_id if selected_visit else row_visit_id] += n
        section_filled[sec_id] += n

    section_expected = defaultdict(int)
    for vid in scope_ids:
        for var_id in plan[vid]:
            section_expected[section_of[var_id]] += 1
    cells = total_cases * sum(section_expected.values())
    overall_percent = int(round(sum(section_filled.values()) / cells * 100)) if cells else 0

    lowest_section_name, lowest_section_pct = "-", None
    candidates = [s for s in sections if section_expected[s.id]]
    if total_cases and candidates:
        def ratio(s):
            return section_filled[s.id] / (total_cases * section_expected[s.id])
        lowest = min(candidates, key=ratio)
        lowest_section_name, lowest_section_pct = lowest.title, int(round(ratio(lowest) * 100))

    stats = {
        "total_cases": total_cases,
        "locked_cases": locked_count,
        "overall_percent": overall_percent,
        "lowest_section_name": lowest_section_name,
        "lowest_section_pct": lowest_section_pct
    }
    any_locked = (
        db.query(models.VisitLock.id)
        .filter(models.VisitLock.visit_id.in_([v.id for v in visits]), models.VisitLock.case_id.in_(ids_stmt)).first()
        is not None
    )

    # --- Liste: arama + durum filtresi + sayfalama ---
    list_query = base_query
    search = (q or "").strip()
    if search:
        list_query = list_query.filter(func.lower(models.Case.case_code).contains(search.lower(), autoescape=True))
    if status == "locked":
        list_query = list_query.filter(models.Case.id.in_(locked_ids))
    elif status == "open":
        list_query = list_query.filter(models.Case.id.notin_(locked_ids))
    else:
        status = None

    filtered_total = list_query.count()
    pages = max(1, math.ceil(filtered_total / CASES_PER_PAGE))
    page = min(max(page, 1), pages)
    cases = (
        list_query.options(joinedload(models.Case.site), selectinload(models.Case.locks))
        .order_by(models.Case.id.asc())
        .offset((page - 1) * CASES_PER_PAGE).limit(CASES_PER_PAGE)
        .all()
    )

    creator_ids = {c.created_by for c in cases}
    users_map = (
        {u.id: u.full_name for u in db.query(models.User).filter(models.User.id.in_(creator_ids)).all()}
        if creator_ids else {}
    )

    cases_data = []
    active_ids = {v.id for v in visits}
    for c in cases:
        locked_visits = {k.visit_id for k in c.locks} & active_ids
        row_cells = []
        for col in columns:
            n = filled[c.id].get(col["key"], 0)
            row_cells.append({
                "title": col["title"], "qs": col["qs"], "filled": n, "total": col["total"],
                "status": "complete" if col["total"] and n == col["total"] else "partial" if n else "empty",
                "locked": not selected_visit and col["key"] in locked_visits,
            })
        scope_locked = sum(1 for vid in scope_ids if vid in locked_visits)
        cases_data.append({
            "case": c,
            "creator_name": users_map.get(c.created_by, "Bilinmiyor"),
            "cells": row_cells,
            "lock_state": "locked" if scope_locked == len(scope_ids) else "partial" if scope_locked else "open",
            "locked_count": scope_locked,
            "exportable": bool(locked_visits),
        })

    return templates.TemplateResponse(
        "cases_list.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "cases_data": cases_data,
            "columns": columns,
            "visits": visits,
            "multi_visit": multi_visit,
            "selected_visit": selected_visit,
            "any_locked": any_locked,
            "stats": stats,
            "sites": sites,
            "selected_site_id": selected_site_id,
            "selected_site": selected_site,
            "site_contacts": site_contacts,
            "user_initials": get_user_initials(user.full_name),
            "error": error,
            "q": search,
            "status": status,
            "page": page,
            "pages": pages,
            "filtered_total": filtered_total,
            "per_page": CASES_PER_PAGE,
        }
    )


@router.post("/project/{project_id}/cases/create")
def create_case(
    project_id: int,
    case_code: str = Form(...),
    user: models.User = Depends(current_user),
    project: models.Project = Depends(member_project),
    db: Session = Depends(database.get_db),
):
    try:
        case = case_service.create_case(db, user, project_id, case_code)
    except case_service.CaseCodeTaken as exc:
        msg = f"Bu vaka kodu ({exc.code}) zaten kullanılıyor. Lütfen sonuna baş harflerinizi ekleyin."
        return RedirectResponse(url=f"/project/{project_id}/cases?error={quote(msg)}", status_code=303)
    db.commit()
    return RedirectResponse(url=f"/project/{project_id}/cases/{case.id}", status_code=303)


def _visit_sections(project: models.Project, plan: dict, visit: models.Visit) -> list:
    """Bir zaman noktasında doldurulacak bölümler: [(bölüm, o ziyarette toplanan değişkenler)]."""
    is_baseline = visit.id == visit_service.baseline(project).id
    result = []
    for sec in project.sections:
        variables = [v for v in sec.variables if v.id in plan[visit.id]]
        if variables or (is_baseline and not sec.variables):  # boş bölüm başlangıçta görünmeye devam eder
            result.append((sec, variables))
    return result


def _pick_visit(visits: list, visit_id: Optional[int]) -> models.Visit:
    return next((v for v in visits if v.id == visit_id), visits[0])


def _case_url(project_id: int, case_id: int, visit: Optional[models.Visit] = None, section_id=None, saved=False) -> str:
    params = {}
    if visit:
        params["visit_id"] = visit.id
    if section_id:
        params["section_id"] = section_id
    if saved:
        params["saved"] = 1
    return f"/project/{project_id}/cases/{case_id}" + (f"?{urlencode(params)}" if params else "")


def _render_case_form(
    request: Request,
    db: Session,
    user: models.User,
    project: models.Project,
    case: models.Case,
    visit_id: Optional[int],
    section_id: Optional[int],
    saved: bool = False,
    submitted: Optional[dict] = None,
    submitted_missing: Optional[set] = None,
    errors: Optional[List[str]] = None,
):
    plan = visit_service.schedule(db, project)
    visits = visit_service.active_visits(project, plan)
    visit = _pick_visit(visits, visit_id)
    locked_ids = {k.visit_id for k in case.locks}
    entries = {(cv.visit_id, cv.variable_id): cv for cv in case.values}

    visits_nav = [
        {
            "visit": v, "locked": v.id in locked_ids, "total": len(plan[v.id]),
            "filled": sum(1 for var_id in plan[v.id] if visit_service.is_filled(entries.get((v.id, var_id)))),
        }
        for v in visits
    ]

    sections = _visit_sections(project, plan, visit)
    sections_nav = [
        {
            "section": sec, "total": len(variables),
            "filled": sum(1 for v in variables if visit_service.is_filled(entries.get((visit.id, v.id)))),
        }
        for sec, variables in sections
    ]

    active_section, active_variables, next_section_id = None, [], None
    if sections:
        idx = next((i for i, (sec, _) in enumerate(sections) if sec.id == section_id), 0)
        active_section, active_variables = sections[idx]
        if idx + 1 < len(sections):
            next_section_id = sections[idx + 1][0].id
    for v in active_variables:
        v.parsed_choices = json.loads(v.choices_json) if v.choices_json else None

    values_map = {var_id: cv.value or "" for (vid, var_id), cv in entries.items() if vid == visit.id}
    missing_ids = {var_id for (vid, var_id), cv in entries.items() if vid == visit.id and cv.is_missing}
    if submitted is not None:
        values_map.update(submitted)
        missing_ids = (missing_ids - set(submitted)) | (submitted_missing or set())

    creator = db.query(models.User).filter(models.User.id == case.created_by).first()
    creator_name = creator.full_name if creator else "Bilinmiyor"

    return templates.TemplateResponse(
        "case_form.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "case": case,
            "creator_name": creator_name,
            "can_edit": can_edit_case(user, case),
            "sections_nav": sections_nav,
            "active_section": active_section,
            "active_variables": active_variables,
            "next_section_id": next_section_id,
            "values_map": values_map,
            "missing_ids": missing_ids,
            "visits_nav": visits_nav,
            "visit": visit,
            "visit_locked": visit.id in locked_ids,
            "total_vars": sum(s["total"] for s in sections_nav),
            "total_filled": sum(s["filled"] for s in sections_nav),
            "saved": saved,
            "errors": errors or [],
        },
        status_code=422 if errors else 200,
    )


@router.get("/project/{project_id}/cases/{case_id}", response_class=HTMLResponse)
def view_case_form(
    project_id: int,
    case_id: int,
    request: Request,
    visit_id: Optional[int] = None,
    section_id: Optional[int] = None,
    saved: Optional[int] = None,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(member_project),
    db: Session = Depends(database.get_db),
):
    case = visible_cases(user, project, db).filter(models.Case.id == case_id).first()
    if not case:
        return RedirectResponse(url=f"/project/{project_id}/cases", status_code=303)

    return _render_case_form(request, db, user, project, case, visit_id, section_id, saved=(saved == 1))


@router.post("/project/{project_id}/cases/{case_id}/save")
async def save_case_section(
    project_id: int,
    case_id: int,
    request: Request,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(member_project),
    db: Session = Depends(database.get_db),
):
    case = visible_cases(user, project, db).filter(models.Case.id == case_id).first()
    if not case:
        return RedirectResponse(url=f"/project/{project_id}/cases", status_code=303)

    form_data = await request.form()

    def to_int(name: str) -> Optional[int]:
        try:
            return int(form_data.get(name))
        except (TypeError, ValueError):
            return None

    plan = visit_service.schedule(db, project)
    visits = visit_service.active_visits(project, plan)
    visit_id, section_id = to_int("visit_id"), to_int("section_id")
    # Zaman noktası gönderilmediyse yalnızca tek zaman noktalı çalışmada varsayılana düşülür; yanlış ziyarete yazılmasın
    visit = visits[0] if visit_id is None and len(visits) == 1 else next((v for v in visits if v.id == visit_id), None)
    if not visit:
        return RedirectResponse(url=_case_url(project_id, case_id), status_code=303)
    if not can_edit_case(user, case) or visit.id in {k.visit_id for k in case.locks}:
        return RedirectResponse(url=_case_url(project_id, case_id, visit, section_id), status_code=303)

    sections = _visit_sections(project, plan, visit)
    idx = next((i for i, (sec, _) in enumerate(sections) if sec.id == section_id), None)
    if idx is None:
        return RedirectResponse(url=_case_url(project_id, case_id, visit), status_code=303)

    variables = sections[idx][1]
    missing = {v.id for v in variables if form_data.get(f"na_{v.id}") == "1"}
    result = case_service.save_values(
        db, user, case, visit, variables,
        raw_values={v.id: form_data.get(f"var_{v.id}") for v in variables},
        range_confirmed={v.id for v in variables if form_data.get(f"ack_{v.id}") == "1"},
        missing=missing,
    )
    if result.errors:
        return _render_case_form(
            request, db, user, project, case, visit.id, section_id,
            submitted=result.submitted, submitted_missing=missing, errors=result.errors,
        )
    db.commit()

    if form_data.get("next_action") == "next" and idx + 1 < len(sections):
        section_id = sections[idx + 1][0].id
    return RedirectResponse(url=_case_url(project_id, case_id, visit, section_id, saved=True), status_code=303)


@router.post("/project/{project_id}/cases/{case_id}/toggle-lock")
def toggle_case_lock(
    project_id: int,
    case_id: int,
    visit_id: Optional[int] = Form(None),
    current_section_id: Optional[str] = Form(None),
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    """Vakanın bir zaman noktasını kilitler veya kilidini açar."""
    case = db.query(models.Case).filter(models.Case.id == case_id, models.Case.project_id == project_id).first()
    visits = visit_service.active_visits(project, visit_service.schedule(db, project))
    visit = visits[0] if visit_id is None and len(visits) == 1 else next((v for v in visits if v.id == visit_id), None)
    if case and visit:
        lock = next((k for k in case.locks if k.visit_id == visit.id), None)
        if lock:
            db.delete(lock)
        else:
            db.add(models.VisitLock(case_id=case.id, visit_id=visit.id, locked_by=user.id))
        audit.record(db, user, project_id, "case_unlocked" if lock else "case_locked", case=case, visit=visit)
        db.commit()

    section_id = int(current_section_id) if current_section_id and current_section_id.isdigit() else None
    return RedirectResponse(url=_case_url(project_id, case_id, visit, section_id), status_code=303)
