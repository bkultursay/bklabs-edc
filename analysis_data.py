"""Analize girecek verinin hazırlanması: kilitli değerlerin okunması, dönüşümler ve hangi vakanın neden çıktığı.

- Yalnızca KİLİTLİ zaman noktalarının değerleri okunur.
- Kullanıcının seçimi (Pick) = değişken + zaman noktası + dönüşüm. Türetilmiş değişkenler Study içinde hesaplanır. Vaka kodu veya kişi bilgisi buraya hiç girmez.
"""
import json
import math
from dataclasses import dataclass, field
from datetime import date
from types import SimpleNamespace
from typing import Dict, List, Optional, Sequence

import numpy as np
from sqlalchemy.orm import Session

import export_service
import models
import visit_service
from analysis_text import Words

LOGS = {"log10": np.log10, "ln": np.log, "log2": np.log2}
QUANTILES = {"median": 2, "tertile": 3, "quartile": 4}
TRANSFORMS = {"none", "cut", *LOGS, *QUANTILES}
GROUPING = {"cut", *QUANTILES}           # sayısal değişkeni gruplara ayıran dönüşümler
MAX_DERIVED, MAX_CUTS = 30, 7
DAYS_PER_MONTH = 30.4375
NO_VISIT = SimpleNamespace(id=0, name="")   # türetilmiş değişkenin zaman noktası yoktur
_NEEDS = {("numeric",): "sayısal değişken gerekir", ("single_choice",): "tek seçimli değişken gerekir", ("date",): "tarih alanı gerekir"}


class AnalysisError(Exception):
    """Kullanıcıya gösterilecek açıklama taşır."""


@dataclass
class Pick:
    """Kullanıcının seçimi. Türetilmiş değişkende var, veritabanında olmayan geçici bir nesnedir (bkz. Study)."""
    var: object
    visit: object
    transform: str = "none"
    cut: Optional[float] = None
    show_visit: bool = False
    raw: List[Optional[str]] = field(default_factory=list)      # vaka sırasıyla; None = boş
    locked: List[bool] = field(default_factory=list)
    sources: frozenset = frozenset()                            # hangi (değişken, zaman noktası) çiftlerinden geliyor
    ordered: bool = False                                       # kategorileri sıralı (tertil gibi)
    notes: List[str] = field(default_factory=list)              # türetilmişse nasıl türetildiği

    def __post_init__(self):
        self.sources = self.sources or frozenset([(self.var.id, self.visit.id)])

    @property
    def is_numeric(self) -> bool:
        return self.var.var_type == "numeric"

    @property
    def makes_groups(self) -> bool:
        return not self.is_numeric or self.transform in GROUPING

    @property
    def has_order(self) -> bool:
        return self.ordered or self.transform in GROUPING

    def name(self) -> str:
        """Birimsiz ad: "LVEF, 3. ay" """
        return f"{self.var.label}, {self.visit.name}" if self.show_visit and self.visit.name else self.var.label

    def digits(self, raw: Sequence[str], x: np.ndarray) -> int:
        fixed = getattr(self.var, "digits", None)       # türetilmişte basamak sayısı bellidir
        return _digits(raw, x) if fixed is None else min(3, fixed + 1)

    def label(self) -> str:
        if self.transform in LOGS:
            return f"{self.transform}({self.name()} + 1)"
        unit = f" ({self.var.unit})" if self.var.unit and self.is_numeric and self.transform == "none" else ""
        return self.name() + unit


@dataclass
class Column:
    """Dönüşümü uygulanmış, analize hazır sütun."""
    pick: Pick
    numeric: bool
    values: np.ndarray                  # sayısal: float; kategorik: levels içindeki sıra (0, 1, ..)
    levels: List[str] = field(default_factory=list)
    digits: int = 2                     # özet istatistiklerin ondalık basamağı
    notes: List[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.pick.label()


@dataclass
class Flow:
    total: int
    unlocked: int
    missing: int
    n: int
    by_var: List[tuple]                 # (etiket, eksik sayısı)


def options(var) -> List[dict]:
    if hasattr(var, "options"):
        return var.options
    try:
        return json.loads(var.choices_json).get("options", []) if var.choices_json else []
    except (ValueError, AttributeError):
        return []


def number(value, message: str) -> float:
    try:
        x = float(str(value).strip().replace(",", "."))
    except ValueError:
        x = math.nan
    if not math.isfinite(x):
        raise AnalysisError(message)
    return x


def _text(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


class Study:
    """Bir isteğin veri kaynağı: formdaki değişkenler ve o istekle gelen türetilmiş değişken tanımları.

    Türetilmiş değişkenler saklanmaz; tanımı her istekle gelir ve o an kilitli olan TÜM vakalardan hesaplanır. Bu yüzden
    aynı hasta her analizde aynı gruptadır; seçilen öteki değişkenlerin eksiği sınırları değiştirmez.
    """

    def __init__(self, db: Session, project: models.Project, w: Words, derived=None):
        self.db, self.project = db, project
        plan = visit_service.schedule(db, project)
        self._start(w, plan, {v.id: v for sec in project.sections for v in sec.variables},
                    {v.id: v for v in visit_service.active_visits(project, plan)}, derived)

    def _start(self, w: Words, plan: dict, variables: dict, visits: dict, derived) -> None:
        self.w, self.plan, self.variables, self.visits = w, plan, variables, visits
        self.base: Dict[tuple, Pick] = {}
        self.total = 0
        self.derived: Dict[str, tuple] = {}
        items = derived if isinstance(derived, list) else []
        if len(items) > MAX_DERIVED:
            raise AnalysisError(f"En çok {MAX_DERIVED} değişken türetilebilir.")
        self._defs = [self._define(item) for item in items]

    # ---- tanımların okunması ----

    def _define(self, item) -> str:
        if not isinstance(item, dict) or not str(item.get("id", "")).startswith("d"):
            raise AnalysisError("Türetilen değişken okunamadı. Sayfayı yenileyip yeniden deneyin.")
        key, kind, name = str(item["id"])[:20], item.get("kind"), _text(item.get("name"), 80)
        if not name:
            raise AnalysisError("Türetilen değişkene bir ad verin.")
        if kind in QUANTILES or kind == "cuts":
            sources, wanted = [item.get("source")], "numeric"
        elif kind == "merge":
            sources, wanted = [item.get("source")], "single_choice"
        elif kind == "change":
            sources, wanted = [item.get("first"), item.get("second")], "numeric"
        elif kind == "interval":
            sources, wanted = [item.get("first"), item.get("second")], "date"
        else:
            raise AnalysisError("Türetme türünü seçin.")
        picks = []
        for source in sources:
            p = self.pick(source, allow=(wanted,))
            if p.transform != "none":
                raise AnalysisError("Kaynak değişken dönüşümsüz seçilmeli.")
            picks.append(p)
        if len(picks) == 2 and picks[0].sources == picks[1].sources:
            raise AnalysisError("İki farklı ölçüm seçin.")
        numeric = kind in ("change", "interval")
        unit = ""
        if kind == "change":
            unit = "%" if item.get("method") == "percent" else (picks[1].var.unit or "")
        elif kind == "interval":
            unit = self.w("unit_months" if item.get("unit") == "months" else "unit_days")
        var = SimpleNamespace(id=key, label=name, unit=unit, var_type="numeric" if numeric else "single_choice", choices_json=None, options=[])
        self.derived[key] = (var, kind, item, picks)
        return key

    def pick(self, data, allow=("numeric", "single_choice")) -> Pick:
        if not isinstance(data, dict):
            raise AnalysisError("Değişken seçin.")
        if str(data.get("var", "")).startswith("d"):
            if data["var"] not in self.derived:
                raise AnalysisError("Türetilen değişken bulunamadı. Sayfayı yenileyip yeniden deneyin.")
            var, kind, _, sources = self.derived[data["var"]]
            visit, many = NO_VISIT, False
            extra = {"sources": frozenset().union(*(p.sources for p in sources)), "ordered": kind in QUANTILES or kind == "cuts"}
        else:
            try:
                var, visit = self.variables[int(data["var"])], self.visits[int(data["visit"])]
            except (KeyError, TypeError, ValueError):
                raise AnalysisError("Seçilen değişken bulunamadı. Sayfayı yenileyip yeniden deneyin.")
            if var.id not in self.plan[visit.id]:
                raise AnalysisError(f"“{var.label}” {visit.name} zaman noktasında toplanmıyor.")
            many, extra = sum(var.id in ids for ids in self.plan.values()) > 1, {"ordered": bool(getattr(var, "ordered", False))}
        if var.var_type not in allow:
            raise AnalysisError(f"“{var.label}” burada kullanılamaz: {_NEEDS.get(allow, 'yalnızca sayısal ve tek seçimli değişkenler analiz edilebilir')}.")
        transform = str(data.get("transform") or "none")
        if transform not in TRANSFORMS or (transform != "none" and var.var_type != "numeric"):
            raise AnalysisError(f"“{var.label}” için bu dönüşüm uygulanamaz.")
        cut = number(data.get("cut"), f"“{var.label}” için bölme değerini sayı olarak yazın.") if transform == "cut" else None
        p = Pick(var, visit, transform, cut, show_visit=many, **extra)
        if visit is not NO_VISIT:
            self.base.setdefault((var.id, visit.id), p)
        return p

    # ---- değerlerin okunması ve türetme ----

    def load(self, picks: Sequence[Pick]) -> int:
        """Seçimlerin değerlerini ve kilit durumunu doldurur; çalışmadaki vaka sayısını döndürür."""
        base = {(p.var.id, p.visit.id): p for p in self.base.values()}
        self.total = self.read(list(base.values()))
        done = {key: (p.raw, p.locked, []) for key, p in base.items()}
        for key in self._defs:
            var, kind, item, sources = self.derived[key]
            for p in sources:
                p.raw, p.locked, _ = done[(p.var.id, p.visit.id)]
            locked = [all(p.locked[i] for p in sources) for i in range(self.total)]
            full = [ok and all(p.raw[i] is not None for p in sources) for i, ok in enumerate(locked)]
            raw, notes = self._derive(var, kind, item, sources, full)
            done[(key, NO_VISIT.id)] = (raw, locked, notes)
        for p in picks:
            p.raw, p.locked, notes = done[(p.var.id, p.visit.id)]
            p.notes = list(notes)
        return self.total

    def read(self, picks: Sequence[Pick]) -> int:
        """Değerlerin geldiği yer. Kendi verim için own_data.OwnStudy bunu değiştirir."""
        return _read(self.db, self.project, picks)

    def r_names(self) -> dict:
        """(değişken, zaman noktası) -> R'daki sütun adı"""
        return export_service.wide_names(self.project, self.plan)

    def r_head(self) -> List[str]:
        return ["# Veri: Vakalar > Kilitlileri indir (.zip). Zip'i bir klasöre açın, bu dosyayı aynı klasöre koyup çalıştırın.",
                "# Eksik paket varsa: install.packages(\"paket_adi\")", "",
                "source(\"load_data.R\")  # df: vaka başına bir satır, yalnızca kilitli veriler"]

    def _derive(self, var, kind, item, sources, full):
        w, rows, first = self.w, [i for i, ok in enumerate(full) if ok], sources[0]
        raw: List[Optional[str]] = [None] * self.total
        labels = [_text(x, 40) for x in item.get("labels") or []] if isinstance(item.get("labels"), list) else []

        if kind in QUANTILES or kind == "cuts":
            x = np.array([float(first.raw[i]) for i in rows])
            digits = first.digits([first.raw[i] for i in rows], x)
            if kind == "cuts":
                given = item.get("cuts") if isinstance(item.get("cuts"), list) else []
                cuts = [number(c, "Sınır değerlerini sayı olarak yazın.") for c in given]
                if not cuts or len(cuts) > MAX_CUTS or sorted(set(cuts)) != cuts:
                    raise AnalysisError(f"En az bir, en çok {MAX_CUTS} sınır değeri yazın; değerler küçükten büyüğe sıralı ve birbirinden farklı olmalı.")
                digits = _decimals([repr(c) for c in cuts])
            else:
                cuts = quantile_cuts(x, kind, first.name())
            ranges = _ranges(cuts, digits, w)
            defaults = ranges if kind == "cuts" else [f"{n} ({r})" for n, r in zip(_quantile_names(kind, w), ranges)]
            names = [labels[k] if k < len(labels) and labels[k] else d for k, d in enumerate(defaults)]
            for i, code in zip(rows, (x[:, None] >= np.array(cuts)).sum(axis=1)):
                raw[i] = str(code)
            var.options = [{"code": k, "label": n, "range": r} for k, (n, r) in enumerate(zip(names, ranges))]
            parts = "; ".join(f"{n}: {r}" if r not in n else n for n, r in zip(names, ranges))
            notes = [w("note_bins", v=var.label, s=first.name(), g=parts)]
            if kind != "cuts":
                notes[0] += " " + w("note_bins_n", n=len(rows))
        elif kind == "merge":
            groups = [g for g in item.get("groups") or [] if isinstance(g, dict) and isinstance(g.get("codes"), list) and g["codes"]]
            known = {str(o.get("code")): str(o.get("label")) for o in options(first.var)}
            of, texts = {}, []
            for k, g in enumerate(groups):
                codes = [str(c) for c in g["codes"] if str(c) in known]
                of.update({c: str(k) for c in codes})
                texts.append((_text(g.get("label"), 40) or " + ".join(known[c] for c in codes), ", ".join(known[c] for c in codes)))
            if len(groups) < 2:
                raise AnalysisError("Kategorileri en az iki gruba dağıtın.")
            for i in rows:
                raw[i] = of.get(first.raw[i])
            var.options = [{"code": k, "label": n, "range": m} for k, (n, m) in enumerate(texts)]
            notes = [w("note_bins", v=var.label, s=first.name(), g="; ".join(f"{n}: {m}" for n, m in texts))]
        elif kind == "change":
            second, percent = sources[1], item.get("method") == "percent"
            var.digits = 0 if percent else _decimals([p.raw[i] for p in sources for i in rows])
            for i in rows:
                a, b = float(first.raw[i]), float(second.raw[i])
                if not percent or a != 0:
                    raw[i] = repr(round(100 * (b - a) / abs(a) if percent else b - a, 6))
            notes = [w("note_percent" if percent else "note_change", v=var.label, a=first.name(), b=second.name())]
        else:
            second, months, wrong = sources[1], item.get("unit") == "months", 0
            var.digits = 0
            for i in rows:
                try:
                    days = (date.fromisoformat(second.raw[i]) - date.fromisoformat(first.raw[i])).days
                except ValueError:
                    continue
                if days < 0:
                    wrong += 1
                else:
                    raw[i] = repr(days / DAYS_PER_MONTH if months else days)
            notes = [w("note_change", v=var.label, a=first.name(), b=second.name()) + (" " + w("note_months") if months else "")]
            if wrong:
                notes.append(w("note_negative", v=var.label, n=wrong))
        return raw, notes

    def preview(self, key: str) -> dict:
        """Türetme penceresi: gruplar, sınırlar ve hasta sayıları."""
        p = self.pick({"var": key})
        self.load([p])
        have = [x for x in p.raw if x is not None]
        out = {"n": len(have), "total": self.total, "unlocked": self.total - sum(p.locked), "numeric": p.is_numeric, "groups": []}
        if p.is_numeric and have:
            x = np.array([float(t) for t in have])
            d = min(3, p.var.digits + 1)
            out["summary"] = f"{self.w('median_iqr')}: {self.w.num(np.median(x), d)} [{self.w.span(*np.quantile(x, [.25, .75]), d)}]; {self.w('min_max')}: {self.w.span(x.min(), x.max(), p.var.digits)}"
        for o in p.var.options:
            out["groups"].append({"label": o["label"], "range": o["range"], "n": have.count(str(o["code"]))})
        return out


def _read(db: Session, project: models.Project, picks: Sequence[Pick]) -> int:
    case_ids = [i for (i,) in db.query(models.Case.id).filter(models.Case.project_id == project.id).order_by(models.Case.id)]
    visit_ids = {p.visit.id for p in picks}
    locks = set(
        db.query(models.VisitLock.case_id, models.VisitLock.visit_id)
        .join(models.Case, models.Case.id == models.VisitLock.case_id)
        .filter(models.Case.project_id == project.id, models.VisitLock.visit_id.in_(visit_ids)).tuples()
    )
    CV = models.CaseValue
    values = {
        (case, visit, var): (text or "").strip()
        for case, visit, var, text in db.query(CV.case_id, CV.visit_id, CV.variable_id, CV.value)
        .filter(CV.visit_id.in_(visit_ids), CV.variable_id.in_({p.var.id for p in picks}))
    }
    for p in picks:
        p.locked = [(c, p.visit.id) in locks for c in case_ids]
        p.raw = [_clean(p, values.get((c, p.visit.id, p.var.id))) if ok else None for c, ok in zip(case_ids, p.locked)]
    return len(case_ids)


def _clean(pick: Pick, text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    if pick.is_numeric:
        try:
            return text if math.isfinite(float(text)) else None
        except ValueError:
            return None
    return text


def complete_rows(picks: Sequence[Pick], total: int):
    """Tüm seçimleri kilitli ve dolu olan vakaların sırası ile hasta akışı."""
    locked = [all(p.locked[i] for p in picks) for i in range(total)]
    rows = [i for i in range(total) if locked[i] and all(p.raw[i] is not None for p in picks)]
    by_var = list(dict.fromkeys((p.name(), sum(1 for i in range(total) if locked[i] and p.raw[i] is None)) for p in picks))
    unlocked = total - sum(locked)
    return rows, Flow(total, unlocked, total - unlocked - len(rows), len(rows), [x for x in by_var if x[1]])


def _decimals(raw: Sequence[str]) -> int:
    return min(3, max((len(t.split(".")[1].rstrip("0")) for t in raw if "." in t and "e" not in t.lower()), default=0))


def _digits(raw: Sequence[str], x: np.ndarray) -> int:
    """Özetlerde veriden bir basamak fazla; binli değerlerde fazladan basamak yok (1431,5 değil 1432)."""
    return min(3, _decimals(raw) + (0 if len(x) and np.median(np.abs(x)) >= 1000 else 1))


def quantile_cuts(x: np.ndarray, kind: str, name: str) -> List[float]:
    parts = QUANTILES[kind]
    cuts = np.quantile(x, [k / parts for k in range(1, parts)]) if len(x) else np.array([])
    codes = (x[:, None] >= cuts).sum(axis=1)
    if len(set(cuts)) < parts - 1 or len(set(codes)) < parts:
        raise AnalysisError(f"“{name}” bu şekilde bölünemiyor: veri yetersiz veya aynı değer çok sık tekrarlanıyor. Bölme değerini kendiniz yazın.")
    return cuts.tolist()


def _ranges(cuts: Sequence[float], digits: int, w: Words) -> List[str]:
    t = [w.num(c, _decimals([repr(round(float(c), digits))])) for c in cuts]      # 21,0 değil 21
    return [f"<{t[0]}"] + [f"{a} – <{b}" for a, b in zip(t, t[1:])] + [f"≥{t[-1]}"]


def _quantile_names(kind: str, w: Words) -> List[str]:
    if kind == "median":
        return [w("median_low"), w("median_high")]
    return [f"{'T' if kind == 'tertile' else 'Q'}{k + 1}" for k in range(QUANTILES[kind])]


def build(pick: Pick, rows: Sequence[int], w: Words) -> Column:
    """Seçilen vakalar için sütunu kurar. Medyan/tertil/quartil sınırları kilitli ve dolu tüm vakalardan hesaplanır."""
    raw = [pick.raw[i] for i in rows]
    if not pick.is_numeric:
        opts = options(pick.var)
        codes = [str(o.get("code")) for o in opts]
        names = [str(o.get("label") or o.get("code")) for o in opts]
        for text in raw:                # seçenek sonradan silinmişse değer kaybolmasın
            if text not in codes:
                codes.append(text)
                names.append(text)
        order = {c: i for i, c in enumerate(codes)}
        return Column(pick, False, np.array([order[t] for t in raw], dtype=int), names, notes=list(pick.notes))

    x = np.array([float(t) for t in raw], dtype=float)
    digits = pick.digits(raw, x)
    if pick.transform == "none":
        return Column(pick, True, x, digits=digits, notes=list(pick.notes))
    if pick.transform in LOGS:
        if (x < 0).any():
            raise AnalysisError(f"“{pick.name()}” negatif değer içeriyor; logaritması alınamaz.")
        return Column(pick, True, LOGS[pick.transform](x + 1), digits=2,
                      notes=pick.notes + [f"{pick.name()}: " + w("note_log", f=pick.transform)])
    if pick.transform == "cut":
        levels = _ranges([pick.cut], _decimals([repr(pick.cut)]), w)
        return Column(pick, False, (x >= pick.cut).astype(int), levels, notes=list(pick.notes))
    everyone = np.array([float(t) for t in pick.raw if t is not None], dtype=float)
    cuts = quantile_cuts(everyone, pick.transform, pick.name())
    ranges = _ranges(cuts, digits, w)
    levels = [f"{n} ({r})" for n, r in zip(_quantile_names(pick.transform, w), ranges)]
    note = w("note_quantile", v=pick.name(), c="; ".join(r.split("–")[0].lstrip("≥").strip() for r in ranges[1:]), n=len(everyone))
    return Column(pick, False, (x[:, None] >= np.array(cuts)).sum(axis=1), levels, notes=pick.notes + [note])


def catalogue(project: models.Project, plan) -> List[dict]:
    """Arayüzdeki seçim listesi: uygun olmayan değişkenler de nedeniyle birlikte gösterilir."""
    visits = visit_service.active_visits(project, plan)
    items = []
    for sec in project.sections:
        for v in sec.variables:
            where = [vis.id for vis in visits if v.id in plan[vis.id]]
            if where:
                items.append({
                    "id": v.id, "label": v.label, "unit": v.unit or "", "section": sec.title, "type": v.var_type,
                    "visits": where, "options": [[str(o.get("code")), str(o.get("label"))] for o in options(v)],
                })
    return items
