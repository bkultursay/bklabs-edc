"""Keşifçi veri analizi ve istatistik ekranı."""
import json
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.orm import selectinload, Session

import auth
import database
import models
import stats_engine
import visit_service
from guards import current_user, member_project
from permissions import has_project_access, visible_cases
from web import templates

router = APIRouter()


def _parse_choice_map(var):
    mapping = {}
    if getattr(var, "choices_json", None):
        try:
            parsed = json.loads(var.choices_json)
            for opt in parsed.get("options", []):
                mapping[str(opt.get("code"))] = opt.get("label", str(opt.get("code")))
        except (ValueError, TypeError):
            pass
    return mapping


@router.get("/project/{project_id}/analysis", response_class=HTMLResponse)
def project_analysis_page(
    project_id: int,
    request: Request,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(member_project),
    db: Session = Depends(database.get_db),
):
    numeric_vars = []
    choice_vars = []
    all_vars_list = []

    baseline = visit_service.baseline(project)
    collected = visit_service.schedule(db, project)[baseline.id]  # analiz yalnızca başlangıç verisini kullanır
    for sec in project.sections:
        for v in sec.variables:
            if v.id not in collected:
                continue
            item = {
                "id": v.id,
                "label": v.label,
                "var_name": v.var_name,
                "section": sec.title,
                "unit": v.unit or "",
                "var_type": v.var_type,
            }
            if v.var_type == "numeric":
                numeric_vars.append(item)
                all_vars_list.append(item)
            elif v.var_type == "single_choice":
                choice_vars.append(item)
                all_vars_list.append(item)

    return templates.TemplateResponse(
        "analysis.html",
        {
            "request": request,
            "user": user,
            "baseline_only": baseline.name if len(project.visits) > 1 else None,
            "project": project,
            "numeric_vars": numeric_vars,
            "choice_vars": choice_vars,
            "all_vars": all_vars_list,
            "total_cases": visible_cases(user, project, db).count(),
        },
    )


@router.get("/project/{project_id}/analysis/data")
def project_analysis_data(
    project_id: int,
    request: Request,
    mode: str = Query("univariate"),
    locked_only: bool = Query(False),
    exclude_missing: bool = Query(False),
    var_id: Optional[int] = Query(None),
    group_var_id: Optional[int] = Query(None),
    target_var_id: Optional[int] = Query(None),
    corr_var_ids: str = Query(""),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Oturum gerekli"}, status_code=401)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not has_project_access(user, project, db):
        return JSONResponse({"error": "Proje bulunamadı veya erişim izniniz yok"}, status_code=404)

    baseline = visit_service.baseline(project)
    collected = visit_service.schedule(db, project)[baseline.id]
    case_query = visible_cases(user, project, db).options(selectinload(models.Case.values))
    if locked_only:
        case_query = case_query.filter(models.Case.locks.any(models.VisitLock.visit_id == baseline.id))
    cases = case_query.order_by(models.Case.id.asc()).all()
    all_vars = {v.id: v for sec in project.sections for v in sec.variables if v.id in collected}

    records = []
    for c in cases:
        row = {"_case_id": c.id, "_case_code": c.case_code}
        cv_map = {cv.variable_id: cv.value for cv in c.values if cv.visit_id == baseline.id}
        for vid, v in all_vars.items():
            raw = cv_map.get(vid, None)
            if v.var_type == "single_choice" and raw is not None and str(raw).strip() != "":
                cmap = _parse_choice_map(v)
                row[f"v_{vid}"] = cmap.get(str(raw), str(raw))
            else:
                row[f"v_{vid}"] = raw
        records.append(row)

    df = pd.DataFrame(records) if records else pd.DataFrame(columns=[f"v_{vid}" for vid in all_vars])

    if mode == "univariate":
        v = all_vars.get(var_id)
        if not v:
            return JSONResponse({"error": "Lütfen analiz edilecek bir değişken seçin."}, status_code=400)
        col = f"v_{v.id}"
        if col not in df.columns:
            df[col] = pd.Series(dtype="object")

        if v.var_type == "numeric":
            res = stats_engine.analyze_univariate_numeric(df[col], v.label, v.unit or "")
        else:
            res = stats_engine.analyze_univariate_categorical(df[col], v.label, exclude_missing=exclude_missing)
        res["total_cases"] = len(cases)
        return JSONResponse(res)

    elif mode == "group":
        gv = all_vars.get(group_var_id)
        tv = all_vars.get(target_var_id)
        if not gv or not tv:
            return JSONResponse({"error": "Grup ve hedef değişken seçilmelidir."}, status_code=400)
        g_col, t_col = f"v_{gv.id}", f"v_{tv.id}"
        if g_col not in df.columns or t_col not in df.columns:
            return JSONResponse({"error": "Seçilen değişkenlerde veri bulunamadı."}, status_code=400)

        t_type = "numeric" if tv.var_type == "numeric" else "categorical"
        res = stats_engine.analyze_group_comparison(
            df=df,
            group_col=g_col,
            target_col=t_col,
            target_type=t_type,
            group_label=gv.label,
            target_label=tv.label,
            target_unit=tv.unit or "",
        )
        return JSONResponse(res)

    elif mode == "correlation":
        ids = [int(x.strip()) for x in corr_var_ids.split(",") if x.strip().isdigit()]
        col_meta = []
        for vid in ids:
            v = all_vars.get(vid)
            if v and v.var_type == "numeric" and f"v_{vid}" in df.columns:
                col_meta.append({"col": f"v_{vid}", "label": v.label})
        if len(col_meta) < 2:
            return JSONResponse({"error": "Korelasyon matrisi için en az 2 sayısal değişken seçin."}, status_code=400)

        res = stats_engine.analyze_correlation_matrix(df, col_meta)
        return JSONResponse(res)

    return JSONResponse({"error": "Geçersiz analiz modu."}, status_code=400)
