"""Vaka listesi, veri girişi ve kilitleme."""
import json
import math
from collections import defaultdict
from datetime import date
from typing import List, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import joinedload, Session

import audit
import auth
import database
import models
from permissions import admin_has_project, can_edit_case, has_project_access, visible_cases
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
    page: int = Query(1),
    error: Optional[str] = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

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

    # --- Özet istatistikler: tüm (merkez filtreli) vakalar üzerinde, SQL ile ---
    ids_stmt = base_query.with_entities(models.Case.id).statement
    total_cases = base_query.count()
    locked_count = base_query.filter(models.Case.is_locked == True).count()

    sections = list(project.sections)
    total_vars = sum(len(sec.variables) for sec in sections)
    sec_filled_totals = {sec.id: 0 for sec in sections}
    filled = defaultdict(dict)  # case_id -> {section_id: dolu değişken sayısı}

    filled_rows = (
        db.query(models.CaseValue.case_id, models.Variable.section_id, func.count(models.CaseValue.id))
        .join(models.Variable, models.Variable.id == models.CaseValue.variable_id)
        .join(models.Section, models.Section.id == models.Variable.section_id)
        .filter(
            models.CaseValue.case_id.in_(ids_stmt),
            models.Section.project_id == project.id,
            models.Section.is_archived == False,
            models.Variable.is_archived == False,
            models.CaseValue.value.isnot(None),
            func.trim(models.CaseValue.value) != "",
        )
        .group_by(models.CaseValue.case_id, models.Variable.section_id)
        .all()
    )
    for case_id, sec_id, n in filled_rows:
        filled[case_id][sec_id] = n
        if sec_id in sec_filled_totals:
            sec_filled_totals[sec_id] += n
    total_filled_all_cases = sum(sec_filled_totals.values())

    max_possible_cells = total_cases * total_vars
    overall_percent = int(round((total_filled_all_cases / max_possible_cells) * 100)) if max_possible_cells > 0 else 0

    lowest_section_name = "-"
    lowest_section_pct = None
    if total_cases > 0 and sections:
        active_secs = [s for s in sections if len(s.variables) > 0]
        if active_secs:
            lowest_sec = min(
                active_secs,
                key=lambda s: sec_filled_totals[s.id] / (total_cases * len(s.variables))
            )
            lowest_section_name = lowest_sec.title
            lowest_section_pct = int(round((sec_filled_totals[lowest_sec.id] / (total_cases * len(lowest_sec.variables))) * 100))

    stats = {
        "total_cases": total_cases,
        "locked_cases": locked_count,
        "overall_percent": overall_percent,
        "lowest_section_name": lowest_section_name,
        "lowest_section_pct": lowest_section_pct
    }

    # --- Liste: arama + durum filtresi + sayfalama ---
    list_query = base_query
    search = (q or "").strip()
    if search:
        list_query = list_query.filter(func.lower(models.Case.case_code).contains(search.lower(), autoescape=True))
    if status == "locked":
        list_query = list_query.filter(models.Case.is_locked == True)
    elif status == "open":
        list_query = list_query.filter(models.Case.is_locked == False)
    else:
        status = None

    filtered_total = list_query.count()
    pages = max(1, math.ceil(filtered_total / CASES_PER_PAGE))
    page = min(max(page, 1), pages)
    cases = (
        list_query.options(joinedload(models.Case.site))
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
    for c in cases:
        section_cells = []
        for sec in sections:
            sec_total = len(sec.variables)
            sec_filled = filled[c.id].get(sec.id, 0)
            if sec_total > 0 and sec_filled == sec_total:
                cell_status = "complete"
            elif sec_filled > 0:
                cell_status = "partial"
            else:
                cell_status = "empty"
            section_cells.append({
                "section_id": sec.id,
                "section_title": sec.title,
                "filled": sec_filled,
                "total": sec_total,
                "status": cell_status
            })
        cases_data.append({
            "case": c,
            "creator_name": users_map.get(c.created_by, "Bilinmiyor"),
            "section_cells": section_cells,
            "can_edit": can_edit_case(user, c)
        })

    return templates.TemplateResponse(
        "cases_list.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "cases_data": cases_data,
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
    request: Request,
    case_code: str = Form(...),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    clean_code = case_code.strip().lower().replace(" ", "-")

    existing = (
        db.query(models.Case)
        .filter(models.Case.project_id == project_id, models.Case.case_code == clean_code)
        .first()
    )
    if existing:
        msg = f"Bu vaka kodu ({clean_code}) zaten kullanılıyor. Lütfen sonuna baş harflerinizi ekleyin."
        return RedirectResponse(
            url=f"/project/{project_id}/cases?error={quote(msg)}",
            status_code=303
        )

    new_case = models.Case(
        project_id=project_id,
        case_code=clean_code,
        created_by=user.id,
        center=user.center,
        site_id=user.site_id,
        is_locked=False
    )
    db.add(new_case)
    db.flush()
    audit.record(db, user, project_id, "case_created", case=new_case)
    db.commit()
    db.refresh(new_case)

    return RedirectResponse(url=f"/project/{project_id}/cases/{new_case.id}", status_code=303)


def _render_case_form(
    request: Request,
    db: Session,
    user: models.User,
    project: models.Project,
    case: models.Case,
    section_id: Optional[int],
    saved: bool = False,
    submitted: Optional[dict] = None,
    errors: Optional[List[str]] = None,
):
    can_edit = can_edit_case(user, case)

    values_map = {cv.variable_id: (cv.value or "") for cv in case.values}

    sections_nav = []
    total_vars = 0
    total_filled = 0

    for sec in project.sections:
        sec_total = len(sec.variables)
        sec_filled = sum(1 for v in sec.variables if values_map.get(v.id, "").strip() != "")
        total_vars += sec_total
        total_filled += sec_filled
        sections_nav.append({
            "section": sec,
            "filled": sec_filled,
            "total": sec_total
        })
        for v in sec.variables:
            v.parsed_choices = json.loads(v.choices_json) if v.choices_json else None

    if submitted:
        values_map.update(submitted)

    active_section = None
    next_section_id = None
    if project.sections:
        if section_id:
            active_section = next((s for s in project.sections if s.id == section_id), project.sections[0])
        else:
            active_section = project.sections[0]

        idx = next((i for i, s in enumerate(project.sections) if s.id == active_section.id), 0)
        if idx + 1 < len(project.sections):
            next_section_id = project.sections[idx + 1].id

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
            "can_edit": can_edit,
            "sections_nav": sections_nav,
            "active_section": active_section,
            "next_section_id": next_section_id,
            "values_map": values_map,
            "total_vars": total_vars,
            "total_filled": total_filled,
            "saved": saved,
            "errors": errors or [],
        },
        status_code=422 if errors else 200,
    )


def _validate_value(var: models.Variable, value: str, range_confirmed: bool):
    if value == "":
        return "", None

    if var.var_type == "numeric":
        normalized = value.replace(",", ".")
        try:
            number = float(normalized)
        except ValueError:
            return value, f"{var.label}: sayısal bir değer girin."
        if not math.isfinite(number):
            return value, f"{var.label}: sayısal bir değer girin."
        out_of_range = (var.min_val is not None and number < var.min_val) or \
                       (var.max_val is not None and number > var.max_val)
        if out_of_range and not range_confirmed:
            return value, f"{var.label}: değer beklenen aralığın dışında. Kontrol edip onay kutusunu işaretleyin."
        return normalized, None

    if var.var_type == "single_choice":
        options = json.loads(var.choices_json).get("options", []) if var.choices_json else []
        if value not in {str(o["code"]) for o in options}:
            return value, f"{var.label}: geçersiz seçenek."
        return value, None

    if var.var_type == "date":
        try:
            if len(value) != 10:
                raise ValueError
            date.fromisoformat(value)
        except ValueError:
            return value, f"{var.label}: geçerli bir tarih girin."
        return value, None

    return value, None


@router.get("/project/{project_id}/cases/{case_id}", response_class=HTMLResponse)
def view_case_form(
    project_id: int,
    case_id: int,
    request: Request,
    section_id: Optional[int] = None,
    saved: Optional[int] = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    case = visible_cases(user, project, db).filter(models.Case.id == case_id).first()
    if not case:
        return RedirectResponse(url=f"/project/{project_id}/cases", status_code=303)

    return _render_case_form(request, db, user, project, case, section_id, saved=(saved == 1))


@router.post("/project/{project_id}/cases/{case_id}/save")
async def save_case_section(
    project_id: int,
    case_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    case = visible_cases(user, project, db).filter(models.Case.id == case_id).first()
    if not case:
        return RedirectResponse(url=f"/project/{project_id}/cases", status_code=303)

    can_edit = can_edit_case(user, case)
    if not can_edit or case.is_locked:
        return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}", status_code=303)

    form_data = await request.form()
    next_action = form_data.get("next_action", "stay")
    try:
        section_id = int(form_data.get("section_id"))
    except (TypeError, ValueError):
        return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}", status_code=303)

    section = next((s for s in project.sections if s.id == section_id), None)
    if not section:
        return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}", status_code=303)

    visit = db.query(models.Visit).filter(models.Visit.project_id == project_id).order_by(models.Visit.order_index).first()
    visit_id = visit.id if visit else None

    existing = {cv.variable_id: cv for cv in case.values}
    submitted = {}
    to_save = {}
    errors = []

    for v in section.variables:
        raw_val = form_data.get(f"var_{v.id}")
        clean_val = str(raw_val).strip() if raw_val is not None else ""
        submitted[v.id] = clean_val

        stored = (existing[v.id].value or "") if v.id in existing else ""
        if clean_val == stored:
            continue

        value, error = _validate_value(v, clean_val, range_confirmed=form_data.get(f"ack_{v.id}") == "1")
        if error:
            errors.append(error)
        else:
            to_save[v.id] = value

    if errors:
        return _render_case_form(request, db, user, project, case, section_id, submitted=submitted, errors=errors)

    vars_by_id = {v.id: v for v in section.variables}
    for var_id, value in to_save.items():
        var = vars_by_id[var_id]
        old_value = (existing[var_id].value or "") if var_id in existing else ""
        if var_id in existing:
            existing[var_id].value = value or None
        elif value != "":
            db.add(models.CaseValue(case_id=case.id, visit_id=visit_id, variable_id=var_id, value=value))
        if old_value == value:
            continue
        event = "value_cleared" if value == "" else ("value_set" if old_value == "" else "value_changed")
        detail = None
        if var.var_type == "numeric" and value != "":
            try:
                num = float(value)
                if (var.min_val is not None and num < var.min_val) or (var.max_val is not None and num > var.max_val):
                    detail = "Beklenen aralığın dışında; kullanıcı değeri doğruladı"
            except ValueError:
                pass
        audit.record(db, user, project_id, event, case=case, var=var, old=old_value, new=value, detail=detail)
    db.commit()

    target_section_id = section_id
    if next_action == "next":
        idx = next((i for i, s in enumerate(project.sections) if s.id == section_id), None)
        if idx is not None and idx + 1 < len(project.sections):
            target_section_id = project.sections[idx + 1].id

    return RedirectResponse(
        url=f"/project/{project_id}/cases/{case_id}?section_id={target_section_id}&saved=1",
        status_code=303
    )


@router.post("/project/{project_id}/cases/{case_id}/toggle-lock")
def toggle_case_lock(
    project_id: int,
    case_id: int,
    request: Request,
    current_section_id: Optional[str] = Form(None),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    if user.role != "admin" or not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    case = db.query(models.Case).filter(models.Case.id == case_id, models.Case.project_id == project_id).first()
    if case:
        case.is_locked = not case.is_locked
        audit.record(db, user, project_id, "case_locked" if case.is_locked else "case_unlocked", case=case)
        db.commit()

    sec_param = f"?section_id={int(current_section_id)}" if current_section_id and current_section_id.isdigit() else ""
    return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}{sec_param}", status_code=303)
