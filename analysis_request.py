"""Analiz isteği (JSON) -> rapor. Hangi sekmenin hangi seçimleri istediği yalnızca burada yazılıdır."""
from typing import List, Optional

from sqlalchemy.orm import Session

import analysis_curves as curves
import analysis_engine as engine
import analysis_models as models
from analysis_data import AnalysisError, number, Pick, Study
from analysis_text import Words

DAYS = {"days": 1.0, "months": 30.4375, "years": 365.25}


class Request:
    """İstekteki değişkenleri okur, verilerini yükler. R kodu üreticisi (analysis_rcode.py) de aynı nesneyi kullanır."""

    def __init__(self, db: Optional[Session], project, data: dict, w: Words, study=None):
        """study: verinin geldiği yer farklıysa (own_data.OwnStudy) onu kuran işlev: study(w, derived)"""
        self.data, self.w, self.mode = data, w, data.get("mode")
        derived = [d for d in data.get("derived") or [] if isinstance(d, dict)] if isinstance(data.get("derived"), list) else []
        self.time_item = None
        if self.mode in ("cox", "km"):
            derived, self.time_item = self._time(data.get("time"), derived)
        self.study = study(w, derived) if study else Study(db, project, w, derived)
        self.items = self._list("vars")
        self.picks: List[Pick] = [self.study.pick(x) for x in self.items]
        self.group = self._one("group")
        self.outcome = self._one("outcome")
        self.time = self.study.pick(self.time_item) if self.time_item else None
        self.model_items = self._list("model")
        self.model_picks = [self.study.pick(x) for x in self.model_items]
        every = self.picks + self.model_picks + [p for p in (self.group, self.outcome, self.time) if p]
        self.total = self.study.load(every)
        self.ordered = bool(data.get("ordered"))
        self.specs = [models.Spec.parse(p, x) for p, x in zip(self.picks, self.items)] if self.mode in ("regression", "cox") else []
        self.model_specs = [models.Spec.parse(p, x) for p, x in zip(self.model_picks, self.model_items)]

    def _list(self, key: str) -> list:
        items = self.data.get(key) if isinstance(self.data.get(key), list) else []
        if len(items) > engine.MAX_TABLE1:
            raise AnalysisError(f"En çok {engine.MAX_TABLE1} değişken seçilebilir.")
        return items

    def _one(self, key: str) -> Optional[Pick]:
        return self.study.pick(self.data[key]) if self.data.get(key) else None

    def _time(self, item, derived):
        """Süre ya iki tarihten (gün olarak türetilir) ya da hazır bir sayısal değişkenden gelir."""
        if not isinstance(item, dict):
            raise AnalysisError("Takip süresini seçin.")
        if item.get("kind") == "dates":
            if not item.get("first") or not item.get("second"):
                raise AnalysisError("Takip süresi için başlangıç ve son görülme tarihlerini seçin.")
            self.factor = 1.0
            name = self.w("months").split(" (")[0]
            extra = {"id": "d_time", "name": name, "kind": "interval", "unit": "days", "first": item.get("first"), "second": item.get("second")}
            return derived + [extra], {"var": "d_time"}
        self.factor = DAYS.get(str(item.get("unit")), 30.4375)
        if not item.get("source"):
            raise AnalysisError("Takip süresi değişkenini seçin.")
        return derived, item["source"]

    @property
    def interaction(self) -> Optional[tuple]:
        """vars içindeki iki değişkenin sırası: [etkisi incelenen, alt gruplar]"""
        pair = self.data.get("interaction")
        if not isinstance(pair, list) or len(pair) != 2:
            return None
        try:
            a, b = int(pair[0]), int(pair[1])
        except (TypeError, ValueError):
            raise AnalysisError("Etkileşim için iki değişken seçin.")
        if a == b or not (0 <= a < len(self.picks) and 0 <= b < len(self.picks)):
            raise AnalysisError("Etkileşim için modeldeki iki farklı değişkeni seçin.")
        return a, b

    def survival(self):
        if not self.outcome:
            raise AnalysisError("Olay değişkenini seçin.")
        out = models.survival_outcome(self.time, self.outcome, self.data.get("event"), self.total, self.w, self.factor)
        for p in self.picks + ([self.group] if self.group else []):
            if p.sources & (self.outcome.sources | self.time.sources):
                raise AnalysisError(f"“{p.name()}” sonucun kendisi veya ondan türetilmiş; açıklayıcı olamaz.")
        return out


    def late_visits(self) -> List[str]:
        """Grubun geldiği, takibin başladığı zaman noktasından sonraki kontroller."""
        item = self.data.get("time") or {}
        if not self.group or item.get("kind") != "dates":
            return []
        start = {visit for _, visit in self.study.pick(item["first"], allow=("date",)).sources}
        used = {visit for _, visit in self.group.sources}
        return [v.name for i, v in self.study.visits.items() if i in used - start]


def run(db: Session, project, data: dict, w: Words) -> engine.Report:
    return report(Request(db, project, data, w))


def report(r: Request) -> engine.Report:
    data, w = r.data, r.w
    n = len(r.picks)
    if r.mode == "table1":
        numeric = data.get("numeric") if data.get("numeric") in ("auto", "mean", "median") else "auto"
        return engine.table1(r.picks, r.group, r.total, w, bool(data.get("complete")), numeric, both_levels=bool(data.get("both_levels")), ordered=r.ordered)
    if r.mode == "describe" and n == 1:
        return engine.describe(r.picks[0], r.total, w)
    if r.mode == "compare" and n == 1 and r.group:
        return engine.compare(r.picks[0], r.group, r.total, w, r.ordered)
    if r.mode == "paired" and n == 2:
        return engine.paired(r.picks[0], r.picks[1], r.total, w)
    if r.mode == "correlation":
        return engine.correlation(r.picks, r.total, w)
    if r.mode == "regression":
        if not r.outcome:
            raise AnalysisError("Sonuç değişkenini seçin.")
        for p in r.picks:
            if p.sources == r.outcome.sources:
                raise AnalysisError(f"“{p.name()}” sonucun kendisi; açıklayıcı olamaz.")
        out = models.outcome_regression(r.outcome, r.total, data.get("event"), w)
        return models.model_report(out, r.specs, r.total, w, bool(data.get("nested")), r.interaction)
    if r.mode == "cox":
        return models.model_report(r.survival(), r.specs, r.total, w, bool(data.get("nested")), r.interaction)
    if r.mode == "km":
        options = {**(data["options"] if isinstance(data.get("options"), dict) else {}), "late_visits": r.late_visits()}
        return curves.kaplan_meier(r.survival(), r.group, r.total, w, options, r.ordered)
    if r.mode == "roc":
        if not r.outcome:
            raise AnalysisError("Sonuç değişkenini seçin.")
        cuts = [number(x["cut_off"], "Eşik değerini sayı olarak yazın.") if str(x.get("cut_off") or "").strip() else None for x in r.items]
        return curves.roc(r.outcome, data.get("event"), r.picks, cuts, r.model_specs, r.total, w)
    raise AnalysisError("Analiz için gerekli değişkenleri seçin.")
