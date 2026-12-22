"""Kaplan-Meier ve ROC raporları. Hesaplar stats_models.py içindedir."""
import math
from itertools import combinations
from typing import List, Optional

import numpy as np
from scipy import stats

import stats_models as sm
from analysis_data import AnalysisError, build, complete_rows, DAYS_PER_MONTH, number, Pick
from analysis_engine import _flow, _unique, Report, Table
from analysis_models import _choose_event, _eq, Design, guarded, make_term, Outcome, Spec
from analysis_text import Words

MAX_MARKERS = 8
MAX_TICKS = 40


def _months(options: dict, key: str, message: str) -> Optional[float]:
    if options.get(key) in (None, ""):
        return None
    x = number(options[key], message)
    if x <= 0:
        raise AnalysisError(message)
    return x


def kaplan_meier(out: Outcome, group: Optional[Pick], total: int, w: Words, options: dict, ordered: bool) -> Report:
    tick = _months(options, "tick", "Eksen aralığını ay olarak, 0'dan büyük bir sayı yazın.") or 12.0
    limit = _months(options, "xlim", "Eksen sınırını ay olarak, 0'dan büyük bir sayı yazın.")
    times = [number(x, "Sağkalım ayları sayı olmalı (ör. 12; 24).") for x in options.get("times") or [] if str(x).strip()]
    if len(times) > 8 or any(x <= 0 for x in times):
        raise AnalysisError("Sağkalım ayları için en çok 8 pozitif sayı yazın (ör. 12; 24).")

    rows = [i for i in out.rows if group is None or group.raw[i] is not None]
    locked = [ok and (group is None or group.locked[i]) for i, ok in enumerate(out.locked)]
    flow = complete_rows([], total)[1]
    flow.unlocked, flow.n = total - sum(locked), len(rows)
    flow.missing, flow.by_var = sum(locked) - len(rows), []
    rep = Report(w("title_km") + f": {out.label}" + (f" / {group.label()}" if group else ""), flow=_flow(flow, w))
    if len(rows) < 5:
        rep.warnings.append(w("warn_no_data"))
        return rep
    data = np.array([out.data[i] for i in rows], float)
    t, e = data[:, 0], data[:, 1].astype(int)
    g = build(group, rows, w) if group else None
    if g and g.numeric:
        raise AnalysisError("Grup değişkeni sayısalsa önce bölme değeri, medyan, tertil veya quartil seçin.")
    codes = g.values if g else np.zeros(len(rows), int)
    used = [k for k in range(len(g.levels)) if (codes == k).any()] if g else [0]
    names = [g.levels[k] for k in used] if g else [w("overall")]
    curves = [sm.km(t[codes == k], e[codes == k]) for k in used]
    month = lambda x: x / DAYS_PER_MONTH             # noqa: E731

    summary = Table(w("sub_km"), [g.label if g else "", w("n"), w("events"), f"{w('median_survival')} ({w('ci')})"] +
                    [f"{w('survival_at', x=w.plain(m))} ({w('ci')})" for m in times])
    everyone = [(n, codes == k, c) for n, k, c in zip(names, used, curves)]
    for name, mask, c in everyone:
        med = [month(x) for x in sm.km_median(c)]
        cells = [f"{w.num(med[0], 1)} ({w.interval(med[1], med[2], 1)})" if math.isfinite(med[0]) else
                 w("not_reached") + (f" ({w.interval(med[1], med[2], 1)})" if math.isfinite(med[1]) else "")]
        for m in times:
            if m * DAYS_PER_MONTH > c["time"][-1]:
                cells.append("—")
                continue
            s, lo, hi = sm.km_at(c, m * DAYS_PER_MONTH)
            cells.append(f"%{w.num(100 * s, 1)} ({w.interval(100 * lo, 100 * hi, 1)})" if w.lang == "tr" else f"{w.num(100 * s, 1)}% ({w.interval(100 * lo, 100 * hi, 1)})")
        summary.add(name, int(mask.sum()), int(e[mask].sum()), *cells)
    follow = [month(x) for x in sm.km_median(sm.km(t, 1 - e))]
    summary.notes += [w("note_km"), w("note_follow", x=w.num(follow[0], 1), ci=w.interval(follow[1], follow[2], 1))]
    summary.notes += _unique(out.notes + (g.notes if g else []))
    late = options.get("late_visits") or []          # grup, kayıttan sonraki bir kontrolün verisinden geliyorsa
    if late:
        summary.notes.append(w("note_late_group", v=", ".join(late)))
    rep.tables.append(summary)

    p_text = ""
    if len(used) > 1:
        chi, df, p = sm.logrank(t, e, codes)
        if math.isfinite(p):
            p_text = f"log-rank p {_eq(w.p(p))}"
            tests = Table(w("sub_tests"), [w("test"), w("statistic"), w("df"), w("p")])
            tests.add("Log-rank", f"χ² = {w.num(chi, 3)}", df, w.p(p))
            if len(used) > 2 and (ordered or group.has_order):
                chi, df, p = sm.logrank(t, e, codes, used)
                tests.add(w("logrank_trend"), f"χ² = {w.num(chi, 3)}", df, w.p(p))
            rep.tables.append(tests)
            if len(used) > 2:
                pairs = list(combinations(range(len(used)), 2))
                pw = Table(w("sub_logrank"), [w("comparison"), w("p_raw"), w("p_adj")], notes=[w("note_pairwise_bonf", k=len(pairs))])
                for i, j in pairs:
                    m = np.isin(codes, [used[i], used[j]])
                    raw = sm.logrank(t[m], e[m], codes[m])[2]
                    pw.add(f"{names[i]} − {names[j]}", w.p(raw), w.p(min(1, raw * len(pairs)) if math.isfinite(raw) else None))
                rep.tables.append(pw)
        else:
            rep.warnings.append(w("warn_failed", t="Log-rank"))

    last = month(t.max())
    end = limit or math.ceil(last / tick) * tick
    if end / tick > MAX_TICKS:
        raise AnalysisError(f"Eksen aralığı çok küçük: en çok {MAX_TICKS} bölme çizilebilir. Aralığı büyütün.")
    ticks = [round(k * tick, 6) for k in range(int(end / tick + 1e-9) + 1)]
    series = []
    for name, mask, c in everyone:
        gt, ge = t[mask], e[mask]
        cens = np.unique(gt[ge == 0])
        series.append({
            "name": name, "time": [0.0] + [month(x) for x in c["time"]], "surv": [1.0] + c["surv"].tolist(),
            "low": [1.0] + np.nan_to_num(c["low"]).tolist(), "high": [1.0] + np.where(np.isnan(c["high"]), c["surv"], c["high"]).tolist(),
            "cens": [month(x) for x in cens], "cens_y": [sm.km_at(c, x)[0] for x in cens],
            "risk": [int((gt >= x * DAYS_PER_MONTH).sum()) for x in ticks]})
    rep.figures.append({"kind": "km", "x": w("months"), "y": w("survival"), "y_inverse": w("cumulative"), "risk_title": w("at_risk"),
                        "ticks": ticks, "end": end, "p": p_text, "legend": g.label if g else "", "groups": series})
    if limit and limit < last:
        summary.notes.append(w("note_xlim", x=w.plain(limit)))
    return rep


def roc(outcome: Pick, event, markers: List[Pick], cuts: List[Optional[float]], model: List[Spec], total: int, w: Words) -> Report:
    if not markers and not model:
        raise AnalysisError("En az bir belirteç seçin.")
    if len(markers) + bool(model) > MAX_MARKERS:
        raise AnalysisError(f"En çok {MAX_MARKERS} eğri çizilebilir.")
    if any(p.makes_groups for p in markers):
        raise AnalysisError("ROC belirteci sayısal olmalı; gruplanmış değişken kullanılamaz.")
    if any(p.sources == outcome.sources for p in markers + [s.pick for s in model]):
        raise AnalysisError("Belirteç, sonuç değişkeninin kendisi olamaz.")
    rows, flow = complete_rows([outcome] + markers + [s.pick for s in model], total)
    rep = Report(f"{w('title_roc')}: ", flow=_flow(flow, w))
    if len(rows) < 10:
        rep.title = w("title_roc")
        rep.warnings.append(w("warn_no_data"))
        return rep
    col = build(outcome, rows, w)
    if col.numeric or len(col.levels) != 2:
        raise AnalysisError("ROC için iki seçenekli bir sonuç gerekir. Daha fazla seçenek varsa “Değişken türet” ile birleştirin.")
    k = _choose_event(col, event)
    y = (col.values == k).astype(int)
    if y.min() == y.max():
        raise AnalysisError("Sonuç tek bir değer alıyor; ROC çizilemez.")
    rep.title += f"{col.label} = {col.levels[k]}"
    names, scores, signs, notes = [], [], [], list(col.notes)
    for p in markers:
        c = build(p, rows, w)
        up = np.median(c.values[y == 1]) >= np.median(c.values[y == 0])
        names.append(c.label)
        scores.append(c.values)
        signs.append(1 if up else -1)
        notes += c.notes
        if not up:
            notes.append(w("note_direction", v=c.label))
    if model:
        cols = [build(s.pick, rows, w) for s in model]
        terms = [make_term(s, c, c.values, w) for s, c in zip(model, cols)]
        fit = guarded(lambda: sm.logistic(Design(terms, [c.values for c in cols]).X, y.astype(float)))
        names.append(w("model_curve"))
        scores.append(fit.extra["fitted"])
        signs.append(1)
        notes += [w("note_model_curve", v=", ".join(t.label for t in terms))] + [n for c in cols for n in c.notes]
    cuts = list(cuts) + [None] * (len(names) - len(cuts))

    aucs, S = sm.delong(y, [s * x for s, x in zip(signs, scores)])
    q = stats.norm.ppf(0.975)
    pos, neg = int(y.sum()), int((1 - y).sum())
    t1 = Table("AUC", [w("marker"), f"AUC ({w('ci')})", w("p")], notes=[w("note_auc", a=pos, b=neg)])
    t2 = Table(w("sub_threshold"), [w("marker"), w("threshold"), w("sensitivity"), w("specificity"), "PPV", "NPV"], notes=[w("note_threshold"), w("note_optimism")])
    curves = []
    for j, (name, x, sign) in enumerate(zip(names, scores, signs)):
        se = math.sqrt(S[j, j])
        p = 2 * stats.norm.sf(abs(aucs[j] - 0.5) / se) if se > 0 else math.nan
        text = f"{w.num(aucs[j], 3)} ({w.interval(max(0, aucs[j] - q * se), min(1, aucs[j] + q * se), 3)})"
        t1.add(name, text, w.p(p))
        cut, sens, spec = sm.roc_curve(y, sign * x)
        best = int(np.argmax(np.round(sens + spec, 12)))
        curves.append({"name": name, "text": f"AUC {text}", "x": (1 - spec).tolist(), "y": sens.tolist(), "best": [float(1 - spec[best]), float(sens[best])]})
        lines = [(sign * cut[best], "Youden")]
        if cuts[j] is not None:
            lines.append((cuts[j], w("own_threshold")))
        for value, kind in lines:
            test = (x >= value) if sign > 0 else (x <= value)
            tp, fp = int((test & (y == 1)).sum()), int((test & (y == 0)).sum())
            fn, tn = pos - tp, neg - fp
            t2.add(name, f"{'≥' if sign > 0 else '≤'} {w.plain(round(value, 4))} ({kind})",
                   *[f"{w.num(100 * a / b, 1)} ({w.interval(*(100 * v for v in sm.exact_ci(a, b)), 1)})" if b else "—" for a, b in ((tp, pos), (tn, neg), (tp, tp + fp), (tn, tn + fn))])
    t1.notes += _unique(notes)
    rep.tables += [t1, t2]
    if len(names) > 1:
        pairs = list(combinations(range(len(names)), 2))
        t3 = Table(w("sub_delong"), [w("comparison"), w("auc_diff"), "Z", w("p")] + ([w("p_adj")] if len(pairs) > 1 else []))
        for i, j in pairs:
            z, p = sm.delong_test(aucs, S, i, j)
            t3.add(f"{names[i]} − {names[j]}", w.num(aucs[i] - aucs[j], 3), w.num(z, 3), w.p(p), *([w.p(min(1, p * len(pairs)))] if len(pairs) > 1 else []))
        if len(pairs) > 1:
            t3.notes.append(w("note_pairwise_bonf", k=len(pairs)))
        if model:
            t3.notes.append(w("note_model_delong"))
        rep.tables.insert(1, t3)
    rep.figures.append({"kind": "roc", "x": w("one_minus_spec"), "y": w("sensitivity_axis"), "curves": curves})
    return rep
