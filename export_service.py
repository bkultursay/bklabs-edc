"""Dışa aktarma paketi (.zip): wide ve long tablolar (CSV + SPSS .sav), veri sözlüğü, eksik veri listesi, R betiği.

- Yalnızca KİLİTLİ zaman noktalarının değerleri verilir.
- Wide: vaka başına bir satır. Yalnızca başlangıçta toplanan değişken kendi adıyla, diğerleri zaman noktası ekiyle
  yazılır (crea_baslangic, crea_3_ay). Tek zaman noktalı çalışmada hiçbir ek yoktur.
- Long: vaka x kilitli zaman noktası başına bir satır (yalnızca birden çok zaman noktası varsa üretilir).
"""
import csv
import io
import json
import os
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, List, Optional

import pandas as pd
import pyreadstat
from sqlalchemy.orm import Session

import models
import visit_service

META = ["record_id", "case_code", "entered_by", "created_at"]
LONG_META = META + ["visit_order", "visit_code", "visit_name"]
SPSS_RESERVED = {"all", "and", "by", "eq", "ge", "gt", "le", "lt", "ne", "not", "or", "to", "with"}


@dataclass
class Column:
    name: str                      # dosyadaki sütun adı
    var: models.Variable
    options: list                  # tek seçim: [{"code", "label"}]
    visit: Optional[models.Visit]  # wide: hangi zaman noktası; long: None
    suffixed: bool = False

    @property
    def label(self) -> str:
        text = f"{self.var.label} ({self.var.unit})" if self.var.unit else self.var.label
        return f"{text} - {self.visit.name}" if self.suffixed else text


def _csv_safe(value, numeric: bool = False) -> str:
    """Excel formül enjeksiyonunu önler: =, +, -, @ ile başlayan metinlerin başına ' eklenir."""
    text = "" if value is None else str(value)
    if numeric:
        try:
            float(text)
            return text
        except ValueError:
            pass
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _r_str(text: str) -> str:
    return str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ")


def _csv(rows: List[list]) -> bytes:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def _csv_cell(col: Column, value: Optional[str], labeled: bool) -> str:
    if value is None:
        return "NA"
    if labeled and col.var.var_type == "single_choice":
        return _csv_safe({str(o["code"]): o["label"] for o in col.options}.get(value, value))
    return _csv_safe(value, numeric=col.var.var_type in ("numeric", "single_choice"))


def _spss_names(names: List[str]) -> List[str]:
    """SPSS: en çok 64 karakter, ayrılmış sözcük olamaz, birbirinden farklı."""
    result, seen = [], set()
    for name in names:
        base = (f"{name}_" if name in SPSS_RESERVED else name)[:64]
        candidate, n = base, 2
        while candidate in seen:
            candidate = f"{base[:64 - len(str(n)) - 1]}_{n}"
            n += 1
        seen.add(candidate)
        result.append(candidate)
    return result


def _spss_series(var_type: str, values: List[Optional[str]]) -> pd.Series:
    if var_type in ("numeric", "single_choice"):
        return pd.Series([float(v) if v is not None else None for v in values], dtype="float64")
    if var_type == "date":
        if not any(values):
            return pd.Series([pd.NaT] * len(values), dtype="datetime64[ns]")
        return pd.Series([date.fromisoformat(v) if v is not None else None for v in values], dtype="object")
    return pd.Series([v if v is not None else "" for v in values], dtype="object")


def _sav(meta_names: List[str], meta_rows: List[list], cols: List[Column], value_rows: List[Dict[str, Optional[str]]]) -> bytes:
    names = _spss_names(meta_names + [c.name for c in cols])
    data, labels, value_labels, measures = {}, {}, {}, {}
    for i, meta in enumerate(meta_names):
        values = [row[i] for row in meta_rows]
        numeric = meta in ("record_id", "visit_order")
        data[names[i]] = pd.Series(values, dtype="float64" if numeric else "object")
    for name, col in zip(names[len(meta_names):], cols):
        data[name] = _spss_series(col.var.var_type, [row[col.name] for row in value_rows])
        labels[name] = col.label
        if col.var.var_type == "single_choice":
            value_labels[name] = {float(o["code"]): str(o["label"]) for o in col.options}
            measures[name] = "nominal"
        elif col.var.var_type == "numeric":
            measures[name] = "scale"
    fd, path = tempfile.mkstemp(suffix=".sav")
    os.close(fd)
    try:
        pyreadstat.write_sav(
            pd.DataFrame(data), path, column_labels=labels, variable_value_labels=value_labels, variable_measure=measures
        )
        with open(path, "rb") as fh:
            return fh.read()
    finally:
        os.unlink(path)


def _r_prepare(frame: str, cols: List[Column]) -> List[str]:
    out = []
    for c in cols:
        if c.var.var_type == "single_choice" and c.options:
            levels = ", ".join(str(o["code"]) for o in c.options)
            texts = ", ".join(f'"{_r_str(o["label"])}"' for o in c.options)
            out.append(f"{frame}${c.name} <- factor({frame}${c.name}, levels = c({levels}), labels = c({texts}))")
        elif c.var.var_type == "date":
            out.append(f'{frame}${c.name} <- as.Date({frame}${c.name}, format = "%Y-%m-%d")')
    for c in cols:
        out.append(f'attr({frame}${c.name}, "label") <- "{_r_str(c.label)}"')
    return out


def _r_script(project, wide: List[Column], long: List[Column], n_cases: int, multi: bool, baseline_only: List[tuple]) -> bytes:
    lines = [
        "# ============================================================================",
        "# BKLabs Clinical EDC - Otomatik R Veri Hazirlama Betigi",
        f"# Proje: {_r_str(project.title)}",
        f"# Olusturulma Tarihi: {datetime.now():%Y-%m-%d %H:%M}",
        f"# Disa Aktarilan Vaka Sayisi: {n_cases} (yalnizca kilitli veriler)",
        "# ============================================================================",
        "",
        "# Calisma dizinini bu dosyanin bulundugu klasore ayarlayin (RStudio):",
        "# setwd(dirname(rstudioapi::getActiveDocumentContext()$path))",
        "",
        "oku <- function(dosya) read.csv(dosya, stringsAsFactors = FALSE, na.strings = c(\"\", \"NA\"), fileEncoding = \"UTF-8-BOM\")",
        "",
        "# 1. df: vaka basina bir satir (wide)",
        'df <- oku("dataset_raw.csv")',
    ]
    if multi:
        lines += ["", "# 2. df_long: vaka x zaman noktasi basina bir satir", 'df_long <- oku("dataset_long_raw.csv")']
        if baseline_only:
            in_long = ", ".join(f'"{a}"' for a, _ in baseline_only)
            in_wide = ", ".join(f'"{b}"' for _, b in baseline_only)
            lines += [
                "# Yalnizca baslangicta toplanan degiskenler (yas, cinsiyet gibi) her satira tasinir",
                f"df_long[c({in_long})] <- df[match(df_long$record_id, df$record_id), c({in_wide}), drop = FALSE]",
            ]
    lines += ["", "# Kategorik, tarih ve etiket bilgileri"] + _r_prepare("df", wide)
    if multi:
        lines += ["", "df_long$visit_name <- factor(df_long$visit_name, levels = unique(df_long$visit_name[order(df_long$visit_order)]))"]
        lines += _r_prepare("df_long", long)
    lines += [
        "", "# Kontrol Ozeti", "str(df)",
        'message("BKLabs veri seti yuklendi: ", nrow(df), " vaka, ", ncol(df), " sutun.")', "",
    ]
    return "\n".join(lines).encode("utf-8")


def wide_names(project: models.Project, plan) -> Dict[tuple, str]:
    """(değişken, zaman noktası) -> dataset_raw.csv içindeki sütun adı. R kodu üreticisi de bunu kullanır."""
    visits = visit_service.active_visits(project, plan)
    names, taken = {}, set(META)
    for sec in project.sections:
        for v in sec.variables:
            where = [vis for vis in visits if v.id in plan[vis.id]]
            only_baseline = [vis.id for vis in where] == [visits[0].id]
            for vis in where:
                base = v.var_name if only_baseline else f"{v.var_name}_{vis.code}"
                name, n = base, 2
                while name in taken:  # ör. "crea" + "ay3" ile elle açılmış "crea_ay3" çakışırsa
                    name, n = f"{base}_{n}", n + 1
                taken.add(name)
                names[(v.id, vis.id)] = name
    return names


def build_zip(db: Session, project: models.Project, cases: List[models.Case]) -> bytes:
    plan = visit_service.schedule(db, project)
    visits = visit_service.active_visits(project, plan)
    multi = len(visits) > 1
    baseline = visits[0]
    users = {u.id: u.full_name for u in db.query(models.User).filter(models.User.id.in_({c.created_by for c in cases}))}

    names = wide_names(project, plan)
    wide, long = [], []
    var_visits, dictionary = {}, []
    for sec in project.sections:
        for v in sec.variables:
            options = json.loads(v.choices_json).get("options", []) if v.choices_json else []
            where = [vis for vis in visits if v.id in plan[vis.id]]
            var_visits[v.id] = where
            long.append(Column(v.var_name, v, options, None))
            only_baseline = [vis.id for vis in where] == [baseline.id]
            own = []
            for vis in where:
                own.append(Column(names[(v.id, vis.id)], v, options, vis, suffixed=not only_baseline))
            wide += own
            dictionary.append((sec, v, options, where, own))

    wide_meta, wide_rows, long_meta, long_rows, missing_rows = [], [], [], [], []
    for case in cases:
        locked = {k.visit_id for k in case.locks}
        entries = {(cv.visit_id, cv.variable_id): cv for cv in case.values}

        def value(visit_id: int, var_id: int) -> Optional[str]:
            cv = entries.get((visit_id, var_id))
            return ((cv.value or "").strip() or None) if cv and visit_id in locked else None

        created = case.created_at.strftime("%Y-%m-%d %H:%M") if case.created_at else ""
        meta = [case.id, case.case_code, users.get(case.created_by, ""), created]
        wide_meta.append(meta)
        wide_rows.append({c.name: value(c.visit.id, c.var.id) for c in wide})
        for order, vis in enumerate(visits, start=1):
            if vis.id not in locked:
                missing_rows.append([case.case_code, vis.name, "", "", "Zaman noktası kilitli değil (dışa aktarılmadı)"])
                continue
            long_meta.append(meta + [order, vis.code, vis.name])
            long_rows.append({c.name: value(vis.id, c.var.id) if c.var.id in plan[vis.id] else None for c in long})
            for c in long:
                if c.var.id in plan[vis.id] and value(vis.id, c.var.id) is None:
                    cv = entries.get((vis.id, c.var.id))
                    missing_rows.append(
                        [case.case_code, vis.name, c.name, c.var.label, "Veri yok" if cv and cv.is_missing else "Boş"]
                    )

    def table(meta_names, metas, cols, rows, labeled):
        body = [
            [meta[0]] + [_csv_safe(x) if isinstance(x, str) else x for x in meta[1:]]
            + [_csv_cell(c, row[c.name], labeled) for c in cols]
            for meta, row in zip(metas, rows)
        ]
        return _csv([meta_names + [c.name for c in cols]] + body)

    dict_rows = [["var_name", "section", "label", "var_type", "unit", "min_val", "max_val", "choices", "visits", "wide_columns"]]
    for sec, v, options, where, own in dictionary:
        dict_rows.append([
            v.var_name, _csv_safe(sec.title), _csv_safe(v.label), v.var_type, _csv_safe(v.unit or ""),
            v.min_val if v.min_val is not None else "", v.max_val if v.max_val is not None else "",
            _csv_safe(" | ".join(f"{o['code']}={o['label']}" for o in options)),
            _csv_safe(" | ".join(vis.name for vis in where)), " | ".join(c.name for c in own),
        ])

    baseline_only = [(c.var.var_name, c.name) for c in wide if not c.suffixed]
    files = {
        "dataset_raw.csv": table(META, wide_meta, wide, wide_rows, False),
        "dataset_labeled.csv": table(META, wide_meta, wide, wide_rows, True),
        "dataset.sav": _sav(META, wide_meta, wide, wide_rows),
    }
    if multi:
        files["dataset_long_raw.csv"] = table(LONG_META, long_meta, long, long_rows, False)
        files["dataset_long_labeled.csv"] = table(LONG_META, long_meta, long, long_rows, True)
        files["dataset_long.sav"] = _sav(LONG_META, long_meta, long, long_rows)
    files["data_dictionary.csv"] = _csv(dict_rows)
    files["missing_data.csv"] = _csv(
        [["case_code", "visit", "var_name", "label", "status"]] + [[_csv_safe(x) for x in row] for row in missing_rows]
    )
    files["load_data.R"] = _r_script(project, wide, long, len(cases), multi, baseline_only)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()
