"""Regresyon ve Cox raporları: tek/çok değişkenli tablo, kademeli modeller, etkileşim, varsayımlar, grafikler.

Hesaplar stats_models.py içindedir; burada kullanıcının seçimi model terimlerine çevrilir ve rapor kurulur.
"""
import math
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence

import numpy as np
from scipy import stats

import stats_models as sm
from analysis_data import AnalysisError, build, Column, complete_rows, number, Pick
from analysis_engine import _flow, _unique, ALPHA, Report, Table
from analysis_text import Words

MAX_TERMS = 25
MAX_STEPS = 4
MESSAGES = {
    "collinear": "Değişkenlerden biri diğerlerinin tekrarı (ör. aynı bilginin iki hâli veya boş bir grup). Birini çıkarıp yeniden deneyin.",
    "converge": "Model hesaplanamadı. Değişken sayısını azaltıp yeniden deneyin.",
    "separation": "Model hesaplanamadı: bir değişken sonucu tam olarak ayırıyor (ör. bir grupta hiç olay yok). O değişkeni çıkarın veya gruplarını birleştirin.",
    "small": "Bu kadar değişken için vaka veya olay sayısı yetersiz.",
    "knots": "Aynı değer çok sık tekrarlandığı için eğri (RCS) kurulamıyor. Daha az düğüm seçin veya doğrusal kullanın.",
}


def guarded(fn: Callable):
    try:
        with np.errstate(all="ignore"):
            return fn()
    except sm.ModelError as exc:
        raise AnalysisError(MESSAGES[str(exc)])
    except np.linalg.LinAlgError:
        raise AnalysisError(MESSAGES["collinear"])


@dataclass
class Spec:
    """Açıklayıcı değişken için kullanıcı ayarları."""
    pick: Pick
    knots: int = 0                       # 0: doğrusal
    unit: object = 1.0                   # sayı veya "sd"
    ref: int = 0
    step: int = 1

    @classmethod
    def parse(cls, pick: Pick, item: dict) -> "Spec":
        spec = cls(pick)
        if not pick.makes_groups:
            form = str(item.get("form") or "linear")
            if form not in ("linear", "rcs3", "rcs4", "rcs5"):
                raise AnalysisError(f"“{pick.name()}” için eğri seçeneği geçersiz.")
            spec.knots = 0 if form == "linear" else int(form[-1])
            unit = str(item.get("unit") or "1")
            if unit == "sd":
                spec.unit = "sd"
            elif unit == "custom":
                spec.unit = number(item.get("unit_value"), f"“{pick.name()}” için etki birimini sayı olarak yazın.")
                if spec.unit == 0:
                    raise AnalysisError(f"“{pick.name()}” için etki birimi 0 olamaz.")
        for name in ("ref", "step"):
            try:
                value = int(item.get(name) or getattr(spec, name))
            except (TypeError, ValueError):
                value = getattr(spec, name)
            setattr(spec, name, value)
        if not 1 <= spec.step <= MAX_STEPS or spec.ref < 0:
            raise AnalysisError("Model adımı geçersiz.")
        return spec


@dataclass
class Term:
    spec: Spec
    label: str
    kind: str                            # linear | rcs | cat
    levels: List[str] = field(default_factory=list)
    used: List[int] = field(default_factory=list)       # kategoride modele giren düzeyler; ilki referans
    knots: Optional[np.ndarray] = None
    unit: float = 1.0
    unit_text: str = ""
    q1: float = 0.0
    q3: float = 0.0
    digits: int = 2
    typical: float = 0.0                 # partial effect grafiklerinde sabit tutulan değer

    @property
    def df(self) -> int:
        return {"linear": 1, "rcs": len(self.knots) - 1 if self.knots is not None else 0}.get(self.kind, len(self.used) - 1)

    def encode(self, v) -> np.ndarray:
        v = np.asarray(v, dtype=float).ravel()
        if self.kind == "linear":
            return v[:, None]
        if self.kind == "rcs":
            return sm.spline(v, self.knots)
        return np.column_stack([(v == k).astype(float) for k in self.used[1:]])

    def contrasts(self, w: Words) -> List[tuple]:
        """Tabloda gösterilecek karşılaştırmalar: (satır adı, tasarım farkı)"""
        if self.kind == "linear":
            return [(self.unit_text, self.encode([self.unit])[0])]
        if self.kind == "rcs":
            return [(w("rcs_contrast", a=w.num(self.q3, self.digits), b=w.num(self.q1, self.digits)), (self.encode([self.q3]) - self.encode([self.q1]))[0])]
        return [(self.levels[k], self.encode([k])[0]) for k in self.used[1:]]


def make_term(spec: Spec, wide: Column, codes: np.ndarray, w: Words) -> Term:
    """wide: değişkenin sonucu dolu tüm vakalardaki hâli (düğümler buradan). codes: çok değişkenli modeldeki değerler."""
    if wide.numeric:
        x = codes
        if not len(x) or np.ptp(x) == 0:
            raise AnalysisError(f"“{wide.label}” modele giren vakalarda tek bir değer alıyor; çıkarın.")
        term = Term(spec, wide.label, "rcs" if spec.knots else "linear", digits=max(wide.digits - 1, 0), typical=float(np.median(x)))
        term.q1, term.q3 = (float(q) for q in np.quantile(x, [.25, .75]))
        if spec.knots:
            term.knots = guarded(lambda: sm.spline_knots(wide.values, spec.knots))
            if term.q1 == term.q3:
                term.q1, term.q3 = float(x.min()), float(x.max())
        elif spec.unit == "sd":
            term.unit = float(np.std(x, ddof=1))
            term.unit_text = w("per_sd", x=w.num(term.unit, wide.digits))
        else:
            term.unit = float(spec.unit)
            term.unit_text = w("per_unit", x=w.plain(term.unit))
        return term
    counts = np.bincount(codes, minlength=len(wide.levels))
    present = [k for k in range(len(wide.levels)) if counts[k]]
    if len(present) < 2:
        raise AnalysisError(f"“{wide.label}” modele giren vakalarda tek bir grup içeriyor; çıkarın.")
    ref = spec.ref if spec.ref in present else present[0]
    used = [ref] + [k for k in present if k != ref]
    return Term(spec, wide.label, "cat", levels=wide.levels, used=used, typical=float(np.argmax(counts)))


# ---- sonuç türleri ----

@dataclass
class Outcome:
    kind: str
    label: str
    effect: str                          # tablo başlığı: β, OR, HR
    ratio: bool
    fit: Callable                        # (X, satırlar) -> Fit
    rows: List[int]                      # sonucu dolu vakalar
    data: dict                           # satır -> değer(ler)
    locked: List[bool]                   # sonuç değişkeni kilitli mi (vaka sırasıyla)
    levels: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def _choose_event(col: Column, event) -> int:
    from analysis_engine import YES
    if event is not None and str(event).isdigit() and int(event) < 2:
        return int(event)
    plain = [x.casefold().strip() for x in col.levels]
    return next((k for k, x in enumerate(plain) if x in YES), 1)


def outcome_regression(pick: Pick, total: int, event, w: Words) -> Outcome:
    rows = [i for i in range(total) if pick.raw[i] is not None]
    if len(rows) < 10:
        raise AnalysisError("Sonuç değişkeninde en az 10 dolu ve kilitli vaka gerekir.")
    col = build(pick, rows, w)
    if col.numeric:
        y = dict(zip(rows, col.values))
        return Outcome("gaussian", col.label, "β", False, lambda X, r: sm.linear(X, np.array([y[i] for i in r])), rows, y, pick.locked, notes=list(col.notes))
    if len(col.levels) == 2:
        k = _choose_event(col, event)
        y = {i: float(c == k) for i, c in zip(rows, col.values)}
        if len(set(y.values())) < 2:
            raise AnalysisError("Sonuç tek bir değer alıyor; model kurulamaz.")
        label = f"{col.label} = {col.levels[k]}"
        return Outcome("binomial", label, "OR", True, lambda X, r: _binary(X, np.array([y[i] for i in r])), rows, y, pick.locked, notes=list(col.notes))
    present = sorted(set(col.values.tolist()))
    if len(present) < 3:
        raise AnalysisError("Sıralı sonuçta en az üç seçenek görülmeli. İki seçenek varsa “Değişken türet” ile kategorileri birleştirin.")
    index = {k: j for j, k in enumerate(present)}
    y = {i: index[c] for i, c in zip(rows, col.values)}

    def fit(X, r):
        v = np.array([y[i] for i in r])
        if len(np.unique(v)) < len(present):
            raise AnalysisError("Bazı sonuç seçenekleri modele giren vakalarda hiç görülmüyor. Kategorileri birleştirin veya değişken çıkarın.")
        return sm.ordinal(X, v)
    levels = [col.levels[k] for k in present]
    return Outcome("ordinal", col.label, "OR", True, fit, rows, y, pick.locked, levels=levels, notes=list(col.notes) + [w("note_order", x=" < ".join(levels))])


def _binary(X, y):
    if len(np.unique(y)) < 2:
        raise AnalysisError("Modele giren vakalarda sonuç tek bir değer alıyor.")
    return sm.logistic(X, y)


def survival_outcome(time: Pick, event: Pick, code, total: int, w: Words, factor: float = 1.0) -> Outcome:
    """Süre gün cinsine çevrilir (factor: bir birimin kaç gün olduğu)."""
    if event.is_numeric and not event.makes_groups:
        raise AnalysisError("Olay değişkeni iki seçenekli olmalı (ör. Hayır / Evet).")
    rows = [i for i in range(total) if time.raw[i] is not None and event.raw[i] is not None]
    if len(rows) < 5:
        raise AnalysisError("Takip süresi ve olay bilgisi dolu, kilitli yeterli vaka yok.")
    col = build(event, rows, w)
    if len(col.levels) != 2:
        raise AnalysisError("Olay değişkeni iki seçenekli olmalı (ör. Hayır / Evet). Daha fazla seçenek varsa “Değişken türet” ile birleştirin.")
    k = _choose_event(col, code)
    t = [float(time.raw[i]) * factor for i in rows]
    keep = [j for j, x in enumerate(t) if x >= 0]
    notes = [n for n in time.notes if n] + list(col.notes)
    if len(keep) < len(rows):
        notes.append(w("note_negative_time", n=len(rows) - len(keep)))
    y = {rows[j]: (t[j], int(col.values[j] == k)) for j in keep}
    rows = [rows[j] for j in keep]

    def fit(X, r):
        v = np.array([y[i] for i in r], float)
        return sm.cox(X, v[:, 0], v[:, 1])
    return Outcome("cox", f"{col.label} = {col.levels[k]}", "HR", True, fit, rows, y, [a and b for a, b in zip(time.locked, event.locked)], notes=notes)


# ---- rapor ----

class Design:
    """Terimlerin ortak vakalardaki tasarım matrisi ve sütun yerleri."""

    def __init__(self, terms: Sequence[Term], values: Sequence[np.ndarray]):
        self.terms = list(terms)
        self.blocks = [t.encode(v) for t, v in zip(terms, values)]
        self.X = np.hstack(self.blocks) if self.blocks else np.zeros((len(values[0]) if values else 0, 0))
        self.index, at = [], 0
        for b in self.blocks:
            self.index.append(list(range(at, at + b.shape[1])))
            at += b.shape[1]

    def lift(self, j: int, c: np.ndarray) -> np.ndarray:
        full = np.zeros(self.X.shape[1])
        full[self.index[j]] = c
        return full


def _effect(res, out: Outcome, w: Words) -> str:
    """Tahmin (%95 GA). Küçük etkilerde (ör. BNP'nin 1 birimi) basamak sayısı artar ki 1,00 (1,00; 1,00) görünmesin."""
    est, low, high, _ = res
    if out.ratio:
        est, low, high = (math.exp(min(v, 700)) for v in (est, low, high))
    size = max(abs(v - (1 if out.ratio else 0)) for v in (low, high))
    d = 2 if size >= (0.05 if out.ratio else 0.1) else 3 if size >= (0.005 if out.ratio else 0.01) else 4
    return f"{w.num(est, d)} ({w.interval(low, high, d)})"


def _metrics(out: Outcome, fit: sm.Fit, y, w: Words) -> List[tuple]:
    rows = [(w("n"), str(fit.n))]
    if out.kind == "gaussian":
        rows += [("R²", w.num(fit.extra["r2"], 3)), (w("adj_r2"), w.num(fit.extra["adj_r2"], 3)), (w("rmse"), w.num(fit.extra["sigma"], 3))]
    elif out.kind == "cox":
        t = np.array(y, float)
        rows += [(w("events"), str(fit.events)), (w("c_index"), w.num(sm.concordance(t[:, 0], t[:, 1], fit.extra["lp"]), 3))]
    else:
        if out.kind == "binomial":
            rows += [(w("events"), str(fit.events)), (w("c_stat"), w.num(sm.c_statistic(np.array(y), fit.extra["fitted"]), 3)), (w("brier"), w.num(fit.extra["brier"], 3))]
        rows += [(w("nagelkerke"), w.num(sm.nagelkerke(fit), 3))]
    return rows + [("AIC", w.num(fit.aic, 1)), ("BIC", w.num(fit.bic, 1)), (w("loglik"), w.num(fit.ll, 2))]


def model_report(out: Outcome, specs: List[Spec], total: int, w: Words, nested: bool = False, interaction=None) -> Report:
    if not specs:
        raise AnalysisError("En az bir açıklayıcı değişken seçin.")
    if len(specs) > MAX_TERMS:
        raise AnalysisError(f"Modele en çok {MAX_TERMS} değişken eklenebilir.")
    ok = set(out.rows)
    rows = [i for i in out.rows if all(s.pick.raw[i] is not None for s in specs)]
    _, flow = complete_rows([s.pick for s in specs], total)
    shell = Report(w("title_cox" if out.kind == "cox" else "title_" + out.kind) + f": {out.label}")
    unlocked = sum(1 for i in range(total) if not all(s.pick.locked[i] for s in specs) or not out.locked[i])
    flow.unlocked, flow.n = unlocked, len(rows)
    flow.missing = total - unlocked - len(rows)
    flow.by_var = [(s.pick.name(), sum(1 for i in ok if s.pick.raw[i] is None)) for s in specs]
    flow.by_var = [x for x in flow.by_var if x[1]]
    shell.flow = _flow(flow, w)
    if len(rows) < 10:
        shell.warnings.append(w("warn_no_data"))
        return shell

    wide_rows = [[i for i in out.rows if s.pick.raw[i] is not None] for s in specs]
    wides = [build(s.pick, r, w) for s, r in zip(specs, wide_rows)]
    where = [{i: k for k, i in enumerate(r)} for r in wide_rows]
    values = [c.values[[m[i] for i in rows]] for c, m in zip(wides, where)]
    terms = [make_term(s, c, v, w) for s, c, v in zip(specs, wides, values)]
    design = Design(terms, values)
    fit = guarded(lambda: out.fit(design.X, rows))
    y = [out.data[i] for i in rows]

    # tek değişkenli modeller: her değişken kendi dolu vakalarıyla
    uni = []
    for t, c, r in zip(terms, wides, wide_rows):
        keep = np.isin(c.values, t.used) if t.kind == "cat" else np.ones(len(r), bool)
        rr, X = [i for i, k in zip(r, keep) if k], t.encode(c.values[keep])
        try:
            uni.append((guarded(lambda: out.fit(X, rr)), rr))
        except AnalysisError:
            uni.append((None, rr))
            shell.warnings.append(w("warn_uni", v=t.label))

    head = [w("variable"), w("n") if out.kind != "cox" else w("n_events"), f"{w('univariable')}: {out.effect} ({w('ci')})", w("p"),
            f"{w('multivariable')}: {out.effect} ({w('ci')})", w("p")]
    main = Table(f"{shell.title}", head)
    forest = []
    for j, (t, (u, rr)) in enumerate(zip(terms, uni)):
        n = str(len(rr)) if out.kind != "cox" else f"{len(rr)} / {sum(out.data[i][1] for i in rr)}"
        idx = design.index[j]
        cons = t.contrasts(w)
        own = Design([t], [np.zeros(1)])
        if t.kind == "cat":
            many = len(cons) > 1
            main.add(t.label, n, "", w.p(u.wald(range(t.df))[2]) if many and u else "", "", w.p(fit.wald(idx)[2]) if many else "")
            main.add(f"{t.levels[t.used[0]]} ({w('reference')})", "", "1" if out.ratio else "0", "", "1" if out.ratio else "0", "", indent=1)
            for name, c in cons:
                a, b = u.contrast(own.lift(0, c)) if u else None, fit.contrast(design.lift(j, c))
                main.add(name, "", _effect(a, out, w) if a else "—", w.p(a[3]) if a else "—", _effect(b, out, w), w.p(b[3]), indent=1)
                forest.append((f"{t.label}: {name} / {t.levels[t.used[0]]}", b, b[3]))
            continue
        name, c = cons[0]
        a, b = u.contrast(own.lift(0, c)) if u else None, fit.contrast(design.lift(j, c))
        pa, pb = (a[3] if a else None, b[3]) if t.kind == "linear" else (u.wald(range(t.df))[2] if u else None, fit.wald(idx)[2])
        main.add(f"{t.label}, {name}", n, _effect(a, out, w) if a else "—", w.p(pa), _effect(b, out, w), w.p(pb))
        forest.append((f"{t.label}, {name}", b, pb))
        if t.kind == "rcs":
            main.add(w("nonlinear"), "", "", w.p(u.wald(range(1, t.df))[2]) if u else "—", "", w.p(fit.wald(idx[1:])[2]), indent=1)
    main.notes += [w("note_uni"), w("note_multi", n=len(rows)), w("note_effect_" + out.kind)]
    if any(t.kind == "rcs" for t in terms):
        main.notes.append(w("note_rcs"))
        for t in terms:
            if t.kind == "rcs":
                main.notes.append(w("note_knots", v=t.label, k=len(t.knots), x="; ".join(w.num(v, t.digits + 1) for v in t.knots)))
    main.notes += _unique([n for c in wides for n in c.notes] + out.notes)
    shell.tables.append(main)

    if not nested:
        metrics = Table(w("sub_metrics"), [w("measure"), w("value")])
        for name, value in _metrics(out, fit, y, w):
            metrics.add(name, value)
        if out.kind == "gaussian":
            metrics.add(w("f_overall"), f"{w.num(fit.extra['f'], 2)} (sd {design.X.shape[1]}, {fit.df_resid}); p {_eq(w.p(fit.extra['f_p']))}" if w.lang == "tr"
                        else f"{w.num(fit.extra['f'], 2)} (df {design.X.shape[1]}, {fit.df_resid}); p {_eq(w.p(fit.extra['f_p']))}")
        else:
            chi, k, p = sm.lr_test(_null(fit), fit)
            metrics.add(w("lr_overall"), f"χ² = {w.num(chi, 2)}, {w('df')} = {k}, p {_eq(w.p(p))}")
        shell.tables.append(metrics)
    else:
        _nested(shell, out, design, rows, y, w)
    if interaction:
        _interaction(shell, out, design, fit, rows, values, interaction, w)

    _diagnostics(shell, out, design, fit, rows, y, w)
    shell.figures.insert(0, {
        "kind": "forest", "x": f"{out.effect} ({w('ci')})", "log": out.ratio, "null": 1.0 if out.ratio else 0.0,
        "rows": [{"name": name, "est": _back(r[0], out), "low": _back(r[1], out), "high": _back(r[2], out), "text": _effect(r, out, w), "p": w.p(p)} for name, r, p in forest],
    })
    effects = {"kind": "effects", "items": [_partial(out, design, fit, j, w) for j in range(len(terms))]}
    shell.figures.insert(1, effects)
    if len(terms) > 1:
        imp = sorted(((t.label, fit.wald(idx)) for t, idx in zip(terms, design.index)), key=lambda v: v[1][0] - v[1][1])
        shell.figures.insert(2, {"kind": "importance", "x": w("importance"), "names": [n for n, _ in imp], "values": [r[0] - r[1] for _, r in imp], "p": [w.p(r[2]) for _, r in imp]})
    return shell


def _eq(p: str) -> str:
    return p if p.startswith("<") else f"= {p}"


def _back(v: float, out: Outcome) -> float:
    return float(math.exp(min(v, 700)) if out.ratio else v)


def _null(fit: sm.Fit) -> sm.Fit:
    k = len(fit.coef)
    return sm.Fit(fit.kind, fit.b[:fit.lead], np.zeros((fit.lead, fit.lead)), fit.lead, fit.ll0, fit.ll0, fit.n, fit.events, None if fit.df_resid is None else fit.df_resid + k)


def _nested(rep: Report, out: Outcome, design: Design, rows, y, w: Words):
    steps = sorted({t.spec.step for t in design.terms})
    if len(steps) < 2:
        raise AnalysisError("Kademeli model için değişkenleri en az iki modele dağıtın (Model 1, Model 2...).")
    fits, members = [], []
    for s in steps:
        who = [j for j, t in enumerate(design.terms) if t.spec.step <= s]
        cols = [c for j in who for c in design.index[j]]
        fits.append(guarded(lambda: out.fit(design.X[:, cols], rows)))
        members.append((who, cols))
    names = [w("model_n", k=k + 1) for k in range(len(steps))]
    head = [w("variable")]
    for n in names:
        head += [f"{n}: {out.effect} ({w('ci')})", w("p")]
    t1 = Table(w("sub_nested"), head)

    def cells(j, fn):
        """Terim modelde yoksa boş; varsa fn(fit, sütunların o modeldeki yeri)."""
        line = []
        for f, (who, cols) in zip(fits, members):
            line += list(fn(f, [cols.index(c) for c in design.index[j]], len(cols))) if j in who else ["", ""]
        return line

    def effect(c):
        def one(f, at, k):
            full = np.zeros(k)
            full[at] = c
            r = f.contrast(full)
            return _effect(r, out, w), w.p(r[3])
        return one
    for j, t in enumerate(design.terms):
        cons = t.contrasts(w)
        if t.kind == "cat":
            t1.add(t.label, *cells(j, lambda f, at, k: ("", w.p(f.wald(at)[2]) if len(at) > 1 else "")))
            t1.add(f"{t.levels[t.used[0]]} ({w('reference')})", *cells(j, lambda f, at, k: ("1" if out.ratio else "0", "")), indent=1)
            for name, c in cons:
                t1.add(name, *cells(j, effect(c)), indent=1)
        elif t.kind == "linear":
            t1.add(f"{t.label}, {cons[0][0]}", *cells(j, effect(cons[0][1])))
        else:
            t1.add(f"{t.label}, {cons[0][0]}", *cells(j, lambda f, at, k: (effect(cons[0][1])(f, at, k)[0], w.p(f.wald(at)[2]))))
            t1.add(w("nonlinear"), *cells(j, lambda f, at, k: ("", w.p(f.wald(at[1:])[2]))), indent=1)
    t1.notes.append(w("note_nested", n=len(rows)))
    for k, (who, _) in enumerate(members):
        new = [design.terms[j].label for j in who if design.terms[j].spec.step == steps[k]]
        t1.notes.append(f"{names[k]}: {'+ ' if k else ''}{', '.join(new)}.")

    t2 = Table(w("sub_metrics"), [w("measure")] + names)
    for line in zip(*[_metrics(out, f, y, w) for f in fits]):
        t2.add(line[0][0], *[v for _, v in line])
    t2.notes.append(w("note_metrics"))
    gauss = out.kind == "gaussian"
    t3 = Table(w("sub_lrt"), [w("comparison"), w("lrt"), w("df"), w("p")] + ([w("partial_f"), w("p")] if gauss else []))
    for k in range(1, len(fits)):
        chi, df, p = sm.lr_test(fits[k - 1], fits[k])
        extra = []
        if gauss:
            f, a, b, pf = sm.f_test(fits[k - 1], fits[k])
            extra = [f"F({a}, {b}) = {w.num(f, 2)}", w.p(pf)]
        t3.add(f"{names[k - 1]} → {names[k]}", f"χ² = {w.num(chi, 2)}", df, w.p(p), *extra)
    t3.notes.append(w("note_lrt"))
    rep.tables += [t1, t2, t3]


def _interaction(rep: Report, out: Outcome, design: Design, base: sm.Fit, rows, values, pair, w: Words):
    a, b = pair
    ta, tb = design.terms[a], design.terms[b]
    A, B = design.blocks[a], design.blocks[b]
    cross = np.hstack([A[:, [i]] * B for i in range(A.shape[1])])
    if (cross.std(axis=0) == 0).any():
        raise AnalysisError("Etkileşim hesaplanamadı: iki değişkenin bazı grupları birlikte hiç görülmüyor. Grupları birleştirip yeniden deneyin.")
    X = np.hstack([design.X, cross])
    fit = guarded(lambda: out.fit(X, rows))
    at, k = design.X.shape[1], X.shape[1]
    chi, df, p = sm.lr_test(base, fit)
    test = f"LRT χ² = {w.num(chi, 2)}, {w('df')} = {df}"
    if out.kind == "gaussian":
        f, x, z, p = sm.f_test(base, fit)
        test = f"F({x}, {z}) = {w.num(f, 2)}"
    table = Table(f"{w('sub_interaction')}: {ta.label} × {tb.label}", [w("subgroup"), w("n"), w("effect_of", v=ta.label), f"{out.effect} ({w('ci')})", w("p")])

    def design_row(va, vb):
        full = np.zeros(k)
        ea, eb = ta.encode([va])[0], tb.encode([vb])[0]
        full[design.index[a]], full[design.index[b]] = ea, eb
        full[at:] = np.concatenate([x * eb for x in ea])
        return full
    if tb.kind == "cat":
        groups = [(f"{tb.label}: {tb.levels[g]}", g, int((values[b] == g).sum())) for g in tb.used]
    else:
        med = float(np.median(values[b]))
        groups = [(f"{tb.label} = {w.num(v, tb.digits)} ({q})", v, None) for v, q in ((tb.q1, "Q1"), (med, w("median")), (tb.q3, "Q3"))]
    if ta.kind == "cat":
        pairs = [(f"{ta.levels[g]} / {ta.levels[ta.used[0]]}", g, ta.used[0]) for g in ta.used[1:]]
    elif ta.kind == "linear":
        pairs = [(ta.unit_text, ta.unit, 0.0)]
    else:
        pairs = [(ta.contrasts(w)[0][0], ta.q3, ta.q1)]
    for name, g, n in groups:
        for label, hi, lo in pairs:
            r = fit.contrast(design_row(hi, g) - design_row(lo, g))
            table.add(name, "" if n is None else n, label, _effect(r, out, w), w.p(r[3]))
    table.notes += [w("note_interaction", t=test, p=_eq(w.p(p))), w("note_interaction_model")]
    rep.tables.append(table)

    # etkileşim grafiği: ta ekseni, tb'nin düzeylerine göre ayrı eğri
    if ta.kind != "cat":
        lo, hi = np.quantile(values[a], [.025, .975])
        grid = np.linspace(lo, hi, 60)
    else:
        grid = np.array(ta.used, float)
    others = np.zeros(k)
    for j, t in enumerate(design.terms):
        if j not in (a, b):
            others[design.index[j]] = t.encode([t.typical])[0]
    ref = design_row(ta.typical if ta.kind != "cat" else ta.used[0], tb.typical if tb.kind != "cat" else tb.used[0])
    series = []
    for name, g, _ in groups:
        points = [_predict(out, fit, others + design_row(v, g), others + ref) for v in grid]
        series.append({"name": name, "fit": [p_[0] for p_ in points], "low": [p_[1] for p_ in points], "high": [p_[2] for p_ in points]})
    rep.figures.append({"kind": "effects", "items": [{
        "name": f"{ta.label} × {tb.label}", "x": ta.label, "y": _axis(out, w), "log": out.kind in ("ordinal", "cox"), "band": len(series) <= 3,
        "cats": [ta.levels[int(g)] for g in grid] if ta.kind == "cat" else None, "grid": grid.tolist(), "series": series}]})


def _axis(out: Outcome, w: Words) -> str:
    return {"gaussian": w("predicted", y=out.label), "binomial": w("probability", y=out.label)}.get(out.kind, w("relative", e=out.effect))


def _predict(out: Outcome, fit: sm.Fit, row: np.ndarray, ref: np.ndarray):
    """Gaussian: tahmini değer; binomial: olasılık; ordinal ve Cox: referans hastaya göre oran."""
    q = fit.quantile()
    if out.kind in ("gaussian", "binomial"):
        c = np.concatenate([[1.0], row])
        est, se = float(c @ fit.b), math.sqrt(max(float(c @ fit.V @ c), 0))
        values = (est, est - q * se, est + q * se)
        return values if out.kind == "gaussian" else tuple(1 / (1 + math.exp(-v)) for v in values)
    est, low, high, _ = fit.contrast(row - ref)
    return tuple(math.exp(max(min(v, 50), -50)) for v in (est, low, high))


def _partial(out: Outcome, design: Design, fit: sm.Fit, j: int, w: Words) -> dict:
    t = design.terms[j]
    base = np.zeros(design.X.shape[1])
    for i, other in enumerate(design.terms):
        if i != j:
            base[design.index[i]] = other.encode([other.typical])[0]
    if t.kind == "cat":
        grid, ref = [float(k) for k in t.used], float(t.used[0])
    else:
        x = design.blocks[j][:, 0]
        lo, hi = np.quantile(x, [.025, .975])
        grid, ref = np.linspace(lo, hi, 60).tolist(), t.typical

    def row(v):
        full = base.copy()
        full[design.index[j]] = t.encode([v])[0]
        return full
    pts = [_predict(out, fit, row(v), row(ref)) for v in grid]
    note = w("effect_ref", x=t.levels[t.used[0]] if t.kind == "cat" else w.num(ref, t.digits + 1)) if out.kind in ("ordinal", "cox") else ""
    return {"name": t.label, "x": t.label, "y": _axis(out, w) + note, "log": out.kind in ("ordinal", "cox"), "band": True,
            "cats": [t.levels[int(k)] for k in grid] if t.kind == "cat" else None, "grid": grid,
            "series": [{"name": "", "fit": [p[0] for p in pts], "low": [p[1] for p in pts], "high": [p[2] for p in pts]}]}


def _diagnostics(rep: Report, out: Outcome, design: Design, fit: sm.Fit, rows, y, w: Words):
    terms, idx, params = design.terms, design.index, design.X.shape[1]
    if out.kind == "gaussian":
        per, what = fit.n / params, w("patients")
        limit = 10
    elif out.kind == "binomial":
        per, what, limit = min(fit.events, fit.n - fit.events) / params, w("events"), 10
    elif out.kind == "cox":
        per, what, limit = fit.events / params, w("events"), 10
    else:
        counts = np.bincount(y)
        per, what, limit = (fit.n - (counts.astype(float) ** 3).sum() / fit.n ** 2) / params, w("effective_n"), 10
    if per < limit:
        rep.warnings.append(w("warn_epv", x=w.num(per, 1), what=what.lower()))
    big = [t.label for t, i in zip(terms, idx) if out.ratio and np.sqrt(np.diag(fit.cov))[i].max() * (np.ptp(design.X[:, i], axis=0).min() or 1) > 10]
    if big:
        rep.warnings.append(w("warn_wide", v=", ".join(big)))
    head, cols = [w("variable")], []
    if len(terms) > 1:
        vif = sm.gvif(fit, idx)
        head.append("VIF")
        cols.append([w.num(v, 2) for v in vif])
        if max(vif) >= 5:
            rep.warnings.append(w("warn_vif", v=", ".join(t.label for t, v in zip(terms, vif) if v >= 5)))
    notes, overall = [w("note_vif")] if len(terms) > 1 else [], None
    if out.kind == "cox":
        v = np.array(y, float)
        per_term, overall, times, resid = guarded(lambda: sm.zph(fit, v[:, 0], v[:, 1], idx))
        head += [w("ph_test"), w("p")]
        cols += [[f"χ² = {w.num(r[0], 2)}, {w('df')} = {r[1]}" for r in per_term], [w.p(r[2]) for r in per_term]]
        notes.append(w("note_ph"))
        bad = [t.label for t, r in zip(terms, per_term) if r[2] < ALPHA]
        if bad:
            rep.warnings.append(w("warn_ph", v=", ".join(bad)))
        rep.figures.append({"kind": "schoenfeld", "items": [_smooth(times / 30.4375, resid[:, j], t.label, r[2], w) for j, (t, r) in enumerate(zip(terms, per_term))]})
    elif out.kind == "ordinal":
        try:
            overall, per_term = sm.brant(design.X, np.array(y), idx)
            head += [w("po_test"), w("p")]
            cols += [[f"χ² = {w.num(r[0], 2)}, {w('df')} = {r[1]}" for r in per_term], [w.p(r[2]) for r in per_term]]
            notes.append(w("note_po"))
            if overall[2] < ALPHA:
                rep.warnings.append(w("warn_po"))
        except (sm.ModelError, np.linalg.LinAlgError):
            rep.warnings.append(w("warn_po_failed"))
            overall = None
    if cols:
        table = Table(w("sub_checks"), head, notes=notes)
        for t, *cells in zip(terms, *cols):
            table.add(t.label, *cells)
        if overall:
            table.add(w("overall_test"), *([""] if len(terms) > 1 else []), f"χ² = {w.num(overall[0], 2)}, {w('df')} = {overall[1]}", w.p(overall[2]))
        rep.tables.append(table)
    if out.kind == "gaussian":
        r = fit.extra["std_resid"]
        osm, osr = stats.probplot(r, fit=False)
        rep.figures += [{"kind": "resid", "x": w("fitted"), "y": w("std_resid"), "px": fit.extra["fitted"].tolist(), "py": r.tolist()},
                        {"kind": "qq", "x": w("theoretical"), "y": w("std_resid"), "px": osm.tolist(), "py": osr.tolist()}]


def _smooth(x, y, name, p, w: Words) -> dict:
    """Schoenfeld artıkları ve 4 düğümlü spline ile yumuşatılmış eğri (%95 GA)."""
    item = {"name": name, "x": w("months"), "y": f"β(t): {name}", "px": x.tolist(), "py": y.tolist(), "p": f"p {_eq(w.p(p))}", "line": None}
    try:
        t = sm.spline_knots(x, 4)
        f = sm.linear(sm.spline(x, t), y)
        grid = np.linspace(x.min(), x.max(), 50)
        rows = np.column_stack([np.ones(50), sm.spline(grid, t)])
        mid, se = rows @ f.b, np.sqrt(np.einsum("ij,jk,ik->i", rows, f.V, rows))
        q = f.quantile()
        item["line"] = {"x": grid.tolist(), "y": mid.tolist(), "low": (mid - q * se).tolist(), "high": (mid + q * se).tolist()}
    except (sm.ModelError, np.linalg.LinAlgError):
        pass
    return item
