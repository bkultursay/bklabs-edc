"""Vaka listesi, veri girişi ve kilitleme."""
import json
import math
from typing import List, Optional
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import joinedload, Session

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
    # Merkez süzgeci yalnızca birden çok merkezi görebilen kişide vardır
    all_sites = user.role == "admin" or bool(project.allow_peer_view)
    sites = db.query(models.Site).order_by(models.Site.name.asc()).all() if all_sites else []
    selected_site = next((s for s in sites if str(s.id) == site_id), None)
    base_query = visible_cases(user, project, db)
    site_contacts = []
    if selected_site:
        base_query = base_query.filter(models.Case.site_id == selected_site.id)
        site_contacts = (
            db.query(models.User).join(models.ProjectMember)
            .filter(models.User.site_id == selected_site.id, models.ProjectMember.project_id == project.id)
            .order_by(models.User.full_name).all()
        )

    # Sütunlar zaman noktalarıdır; tek zaman noktasında (veya biri seçilince) onun bölümleri
    plan = visit_service.schedule(db, project)
    visits = visit_service.active_visits(project, plan)
    multi_visit = len(visits) > 1
    selected_visit = next((v for v in visits if str(v.id) == visit_id), None) if multi_visit else visits[0]
    scope = [selected_visit] if selected_visit else visits
    if selected_visit:
        columns = []
        for sec in project.sections:
            total = sum(1 for v in sec.variables if v.id in plan[selected_visit.id])
            if total or not multi_visit:
                columns.append({"title": sec.title, "key": sec.id, "total": total,
                                "qs": f"visit_id={selected_visit.id}&section_id={sec.id}"})
    else:
        columns = [{"title": v.name, "key": v.id, "total": len(plan[v.id]), "qs": f"visit_id={v.id}"} for v in visits]

    search = (q or "").strip()
    query = base_query
    if search:
        query = query.filter(func.lower(models.Case.case_code).contains(search.lower(), autoescape=True))
    ids_stmt = query.with_entities(models.Case.id).statement
    ids = [i for (i,) in query.with_entities(models.Case.id).order_by(models.Case.id.asc())]
    filled = visit_service.fill_counts(db, ids_stmt, visits)
    locked = visit_service.locked_pairs(db, ids_stmt, visits)

    def visit_state(case_id: int, visit: models.Visit):
        """(kilitli mi, doluluk) - durum süzgeçleri ve hücreler buradan beslenir."""
        n = sum(filled.get(case_id, {}).get(visit.id, {}).values())
        return (case_id, visit.id) in locked, visit_service.fill_status(n, len(plan[visit.id])), n

    # Bir vaka birden çok gruba girebilir: Başlangıç kilit beklerken 3. ay eksik olabilir
    groups = {"incomplete": [], "waiting": [], "locked": []}
    for case_id in ids:
        states = [visit_state(case_id, v) for v in scope]
        if all(is_locked for is_locked, _, _ in states):
            groups["locked"].append(case_id)
        if any(not is_locked and fill == "complete" for is_locked, fill, _ in states):
            groups["waiting"].append(case_id)
        if any(not is_locked and fill != "complete" for is_locked, fill, _ in states):
            groups["incomplete"].append(case_id)
    if status not in groups:
        status = None
    listed = groups[status] if status else ids

    pages = max(1, math.ceil(len(listed) / CASES_PER_PAGE))
    page = min(max(page, 1), pages)
    page_ids = listed[(page - 1) * CASES_PER_PAGE:page * CASES_PER_PAGE]
    cases = (
        db.query(models.Case).options(joinedload(models.Case.site), joinedload(models.Case.creator))
        .filter(models.Case.id.in_(page_ids)).order_by(models.Case.id.asc()).all()
    )

    rows = []
    for c in cases:
        cells = []
        for col in columns:
            if selected_visit:
                n, is_locked = filled.get(c.id, {}).get(selected_visit.id, {}).get(col["key"], 0), False
            else:
                is_locked, _, n = visit_state(c.id, next(v for v in visits if v.id == col["key"]))
            cells.append({**col, "filled": n, "locked": is_locked, "status": visit_service.fill_status(n, col["total"])})
        is_locked, fill, _ = visit_state(c.id, selected_visit) if selected_visit else (False, None, 0)
        rows.append({
            "case": c, "cells": cells, "locked": is_locked, "waiting": not is_locked and fill == "complete",
            "exportable": any((c.id, v.id) in locked for v in visits),
        })

    def url(**changes) -> str:
        """Seçili süzgeçleri koruyarak bu sayfanın adresini kurar."""
        now = {
            "status": status, "q": search, "site_id": selected_site.id if selected_site else None,
            "visit_id": selected_visit.id if multi_visit and selected_visit else None, **changes,
        }
        params = {k: v for k, v in now.items() if v}
        return f"/project/{project_id}/cases" + (f"?{urlencode(params)}" if params else "")

    return templates.TemplateResponse(
        "cases_list.html",
        {
            "request": request, "user": user, "project": project,
            "rows": rows, "columns": columns, "multi_visit": multi_visit, "selected_visit": selected_visit,
            "counts": {None: len(ids), **{k: len(v) for k, v in groups.items()}}, "status": status,
            "any_locked": bool(locked), "sites": sites, "selected_site": selected_site, "site_contacts": site_contacts,
            "all_sites": all_sites, "user_initials": get_user_initials(user.full_name),
            "error": error, "q": search, "page": page, "pages": pages, "total": len(listed), "url": url,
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
    confirmed: Optional[set] = None,
    preview: bool = False,
):
    plan = visit_service.schedule(db, project)
    visits = visit_service.active_visits(project, plan)
    visit = _pick_visit(visits, visit_id)
    locked_ids = {k.visit_id for k in case.locks}
    entries = {(cv.visit_id, cv.variable_id): cv for cv in case.values}

    visits_nav = []
    for v in visits:
        n = sum(1 for var_id in plan[v.id] if visit_service.is_filled(entries.get((v.id, var_id))))
        visits_nav.append({
            "visit": v, "locked": v.id in locked_ids, "total": len(plan[v.id]), "filled": n,
            "status": visit_service.fill_status(n, len(plan[v.id])),
        })

    # Bütün bölümler aynı sayfada durur; sekmeler yalnızca görünürlüğü değiştirir
    tabs = []
    for sec, variables in _visit_sections(project, plan, visit):
        for v in variables:
            v.parsed_choices = json.loads(v.choices_json) if v.choices_json else None
        n = sum(1 for v in variables if visit_service.is_filled(entries.get((visit.id, v.id))))
        tabs.append({"section": sec, "variables": variables, "total": len(variables), "filled": n,
                     "status": visit_service.fill_status(n, len(variables))})
    active_id = next((t["section"].id for t in tabs if t["section"].id == section_id), tabs[0]["section"].id if tabs else None)

    values_map = {var_id: cv.value or "" for (vid, var_id), cv in entries.items() if vid == visit.id}
    missing_ids = {var_id for (vid, var_id), cv in entries.items() if vid == visit.id and cv.is_missing}
    saved_values, saved_missing = dict(values_map), set(missing_ids)
    if submitted is not None:
        values_map.update(submitted)
        missing_ids = (missing_ids - set(submitted)) | (submitted_missing or set())

    neighbours = visible_cases(user, project, db)
    prev_case = next_case = None
    if not preview:
        prev_case = neighbours.filter(models.Case.id < case.id).order_by(models.Case.id.desc()).first()
        next_case = neighbours.filter(models.Case.id > case.id).order_by(models.Case.id.asc()).first()
    now = next(n for n in visits_nav if n["visit"] is visit)

    return templates.TemplateResponse(
        "case_form.html",
        {
            "request": request, "user": user, "project": project, "case": case,
            "can_edit": can_edit_case(user, case) and not now["locked"],
            "tabs": tabs, "active_id": active_id, "visits_nav": visits_nav, "visit": visit,
            "visit_locked": now["locked"], "empty_count": now["total"] - now["filled"],
            "values_map": values_map, "missing_ids": missing_ids,
            "saved_values": saved_values, "saved_missing": saved_missing, "confirmed": confirmed or set(),
            "preview": preview, "prev_case": prev_case, "next_case": next_case, "saved": saved, "errors": errors or [],
        },
        status_code=422 if errors else 200,
    )


@router.get("/project/{project_id}/builder/preview", response_class=HTMLResponse)
def preview_form(
    project_id: int,
    request: Request,
    visit_id: Optional[int] = None,
    section_id: Optional[int] = None,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    """Veri girişi ekranının aynısı, boş ve kaydetmeyen hâliyle. Vaka nesnesi veritabanına eklenmez."""
    return _render_case_form(request, db, user, project, models.Case(id=0, case_code="Form önizleme"), visit_id, section_id,
                             preview=True)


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
        return _render_case_form(
            request, db, user, project, case, visit.id, section_id,
            errors=["Bu kayıt düzenlemeye kapalı (kilitlenmiş olabilir); değişiklikleriniz kaydedilmedi."],
        )

    # Sayfa yalnızca değiştirilen alanların listesini gönderir (`fields`); böylece aynı vakanın başka alanlarına
    # aynı anda girilen değerlerin üstüne eski değer yazılmaz. Liste yoksa section_id bölümünün tamamı kaydedilir.
    sections = _visit_sections(project, plan, visit)
    if "fields" in form_data:
        wanted = set(str(form_data["fields"]).split(","))
        variables = [v for _, group in sections for v in group if str(v.id) in wanted]
    else:
        variables = next((group for sec, group in sections if sec.id == section_id), None)
        if variables is None:
            return RedirectResponse(url=_case_url(project_id, case_id, visit), status_code=303)

    missing = {v.id for v in variables if form_data.get(f"na_{v.id}") == "1"}
    confirmed = {v.id for v in variables if form_data.get(f"ack_{v.id}") == "1"}
    result = case_service.save_values(
        db, user, case, visit, variables,
        raw_values={v.id: form_data.get(f"var_{v.id}") for v in variables},
        range_confirmed=confirmed, missing=missing,
    )
    if result.errors:
        return _render_case_form(
            request, db, user, project, case, visit.id, section_id,
            submitted=result.submitted, submitted_missing=missing, errors=result.errors, confirmed=confirmed,
        )
    db.commit()
    return RedirectResponse(url=_case_url(project_id, case_id, visit, section_id, saved=True), status_code=303)


@router.post("/project/{project_id}/cases/{case_id}/toggle-lock")
def toggle_case_lock(
    project_id: int,
    case_id: int,
    visit_id: Optional[int] = Form(None),
    current_section_id: Optional[str] = Form(None),
    want: Optional[str] = Form(None),
    back: Optional[str] = Form(None),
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
        # want: düğmenin üzerinde yazan işlem. O sırada başkası kilitlediyse "Kilitle" kilidi açmasın.
        if want not in ("lock", "unlock") or want == ("unlock" if lock else "lock"):
            if lock:
                db.delete(lock)
            else:
                db.add(models.VisitLock(case_id=case.id, visit_id=visit.id, locked_by=user.id))
            audit.record(db, user, project_id, "case_unlocked" if lock else "case_locked", case=case, visit=visit)
            db.commit()
    if back == "overview":
        return RedirectResponse(url=f"/project/{project_id}", status_code=303)

    section_id = int(current_section_id) if current_section_id and current_section_id.isdigit() else None
    return RedirectResponse(url=_case_url(project_id, case_id, visit, section_id), status_code=303)
