"""Çalışmanın giriş sayfası: bekleyen vakalar ve merkezlere göre kilitli vaka sayıları."""
from collections import defaultdict

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

import database
import models
import protocol_service
import visit_service
from guards import current_user, member_project
from permissions import can_edit_case, visible_cases
from web import get_user_initials, templates

router = APIRouter()

SHOWN = 8  # sayfada gösterilen bekleyen vaka sayısı; kalanı Vakalar sayfasında


@router.get("/project/{project_id}", response_class=HTMLResponse)
def overview(
    project_id: int,
    request: Request,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(member_project),
    db: Session = Depends(database.get_db),
):
    query = visible_cases(user, project, db)
    ids_stmt = query.with_entities(models.Case.id).statement
    cases = query.order_by(models.Case.id.asc()).all()
    plan = visit_service.schedule(db, project)
    visits = visit_service.active_visits(project, plan)
    filled = visit_service.fill_counts(db, ids_stmt, visits)
    locked = visit_service.locked_pairs(db, ids_stmt, visits)

    # Her vaka için sıradaki ilk iş. Hiç başlanmamış takip ziyaretinin zamanı gelmemiş olabilir; listelenmez.
    to_lock, to_fill = [], []
    for case in cases:
        if not can_edit_case(user, case):
            continue
        for i, visit in enumerate(visits):
            if (case.id, visit.id) in locked:
                continue
            total = len(plan[visit.id])
            n = sum(filled.get(case.id, {}).get(visit.id, {}).values())
            status = visit_service.fill_status(n, total)
            row = {"case": case, "visit": visit, "filled": n, "total": total, "status": status}
            if status == "complete":
                if user.role == "admin":  # araştırmacı kilitleyemez
                    to_lock.append(row)
                    break
            elif status == "partial" or (i == 0 and total):
                to_fill.append(row)
                break
    waiting = to_lock + to_fill

    names = {s.id: s.name for s in db.query(models.Site)}
    table = defaultdict(lambda: {"cases": 0, "locked": defaultdict(int)})
    for case in cases:
        row = table[case.site_id]
        row["cases"] += 1
        for visit in visits:
            row["locked"][visit.id] += (case.id, visit.id) in locked
    site_rows = sorted(({"name": names.get(k, "Merkezi yok"), **v} for k, v in table.items()), key=lambda r: r["name"])

    return templates.TemplateResponse(
        "overview.html",
        {
            "request": request, "user": user, "project": project, "visits": visits, "multi_visit": len(visits) > 1,
            "waiting": waiting[:SHOWN], "waiting_count": len(waiting), "site_rows": site_rows, "total_cases": len(cases),
            "locked_totals": {v.id: sum(r["locked"][v.id] for r in site_rows) for v in visits},
            "has_form": any(plan.values()), "news": protocol_service.news(db, user, project),
            "user_initials": get_user_initials(user.full_name),
        },
    )
