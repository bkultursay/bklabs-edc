"""İstatistik motoru: Tablo 1, tanımlayıcı, grup karşılaştırması, eşleştirilmiş testler, korelasyon.

Her işlev dile göre hazırlanmış bir rapor (Report) döndürür; ekran, Word ve Excel aynı rapordan üretilir.
Test seçenekleri R'ın varsayılanlarıyla aynıdır; karşılaştırma değerleri tests/scripts/scenario_analysis.py içindedir.
"""
import math
import warnings
from dataclasses import asdict, dataclass, field
from itertools import combinations
from typing import Callable, List, Optional, Sequence

import numpy as np
from scipy import stats

from analysis_data import AnalysisError, build, Column, complete_rows, Flow, Pick
from analysis_text import SUP, Words

ALPHA = 0.05
MAX_TABLE1 = 60
MAX_CORRELATION = 12


@dataclass
class Table:
    title: str
    head: List[str]
    rows: List[list] = field(default_factory=list)       # her satır: hücre metinleri
    indent: List[int] = field(default_factory=list)      # 1: alt satır (kategori)
    notes: List[str] = field(default_factory=list)

    def add(self, *cells, indent: int = 0):
        self.rows.append([str(c) for c in cells])
        self.indent.append(indent)


@dataclass
class Report:
    title: str
    tables: List[Table] = field(default_factory=list)
    figures: List[dict] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    flow: Optional[dict] = None
    source: str = ""                    # hangi verinin analiz edildiği (indirilen dosyalarda yazar)

    def as_dict(self) -> dict:
        return asdict(self)


def _flow(flow: Flow, w: Words) -> dict:
    rows = [[w("flow_total"), flow.total], [w("flow_unlocked"), flow.unlocked], [w("flow_missing"), flow.missing], [w("flow_n"), flow.n]]
    return {
        "rows": [r for k, r in enumerate(rows) if k != 1 or not w.own],
        "counts": [n for _, n in rows],
        "missing": [[name, k] for name, k in flow.by_var],
    }


def _p(fn: Callable):
    """Testi çalıştırır; hesaplanamıyorsa (sabit değer, yetersiz veri) None döner."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = fn()
        return res if math.isfinite(float(res[1])) else None
    except (ValueError, ZeroDivisionError, FloatingPointError):
        return None


# ---- testler (R varsayılanlarıyla) ----

def _ties(x) -> bool:
    return len(np.unique(x)) < len(x)


def mann_whitney(a, b):
    """wilcox.test: iki grup da 50'den küçükse ve eşit değer yoksa kesin, değilse süreklilik düzeltmeli yaklaşık p."""
    if np.ptp(np.concatenate([a, b])) == 0:
        return None
    exact = len(a) < 50 and len(b) < 50 and not _ties(np.concatenate([a, b]))
    return _p(lambda: stats.mannwhitneyu(a, b, alternative="two-sided", method="exact" if exact else "asymptotic"))


def wilcoxon(diff):
    nonzero = diff[diff != 0]
    if not len(nonzero):
        return None
    exact = len(diff) < 50 and len(nonzero) == len(diff) and not _ties(np.abs(diff))
    if exact:
        return _p(lambda: stats.wilcoxon(nonzero, method="exact"))
    return _p(lambda: stats.wilcoxon(nonzero, correction=True, method="asymptotic"))


def shapiro(x) -> Optional[float]:
    if not 3 <= len(x) <= 5000 or np.ptp(x) == 0:
        return None
    return float(stats.shapiro(x)[1])


def looks_normal(x) -> bool:
    p = shapiro(x)
    return p is None or p >= ALPHA


def crosstab(rows: np.ndarray, cols: np.ndarray, n_rows: int, n_cols: int) -> np.ndarray:
    table = np.zeros((n_rows, n_cols), dtype=int)
    np.add.at(table, (rows, cols), 1)
    return table


def _drop_empty(table: np.ndarray) -> np.ndarray:
    return table[table.sum(axis=1) > 0][:, table.sum(axis=0) > 0]


def chi_square(table: np.ndarray):
    t = _drop_empty(table)
    if min(t.shape) < 2:
        return None
    res = stats.chi2_contingency(t, correction=False)
    return res.statistic, res.pvalue, res.dof, int((res.expected_freq < 5).sum()), t.size


def fisher(table: np.ndarray):
    t = _drop_empty(table)
    if min(t.shape) < 2:
        return None
    if t.shape == (2, 2):
        return float(stats.fisher_exact(t)[1]), "fisher"
    # 2x2'den büyük tabloda sabit tohumlu Monte Carlo: aynı veri her zaman aynı p değerini verir
    method = stats.MonteCarloMethod(n_resamples=49999, rng=np.random.default_rng(2026))
    return float(stats.fisher_exact(t, method=method).pvalue), "fisher_mc"


# ---- sıralı gruplarda eğilim, ikili karşılaştırmalar ----

def trend_linear(xs: Sequence[np.ndarray], scores: Sequence[int]):
    """lm(y ~ sıra): eğimin t testi."""
    x, y = np.repeat(scores, [len(v) for v in xs]).astype(float), np.concatenate(xs)
    res = _p(lambda: (lambda f: (f.slope / f.stderr if f.stderr else math.nan, f.pvalue))(stats.linregress(x, y)))
    return res


def trend_jonckheere(xs: Sequence[np.ndarray]):
    """Jonckheere-Terpstra, eşit değer düzeltmeli normal yaklaşım (iki yönlü)."""
    j = 0.0
    for a, b in combinations(xs, 2):
        diff = np.sign(b[:, None] - a[None, :])
        j += (diff > 0).sum() + 0.5 * (diff == 0).sum()
    n, t = np.array([len(x) for x in xs], float), np.unique(np.concatenate(xs), return_counts=True)[1].astype(float)
    N = n.sum()
    if N < 3:
        return None

    def three(v):
        return (v * (v - 1) * (2 * v + 5)).sum()
    var = (N * (N - 1) * (2 * N + 5) - three(n) - three(t)) / 72
    var += (n * (n - 1) * (n - 2)).sum() * (t * (t - 1) * (t - 2)).sum() / (36 * N * (N - 1) * (N - 2))
    var += (n * (n - 1)).sum() * (t * (t - 1)).sum() / (8 * N * (N - 1))
    if var <= 0:
        return None
    z = (j - (N ** 2 - (n ** 2).sum()) / 4) / math.sqrt(var)
    return z, 2 * stats.norm.sf(abs(z))


def trend_table(ct: np.ndarray, scores: Sequence[int]):
    """Satır: sonuç, sütun: sıralı grup. İki satırda Cochran-Armitage (prop.trend.test), daha fazlasında linear-by-linear."""
    t = ct[ct.any(axis=1)]
    if len(t) < 2:
        return None
    rows, cols = np.indices(t.shape)
    x, y = np.repeat(np.asarray(scores)[cols.ravel()], t.ravel()).astype(float), np.repeat(rows.ravel(), t.ravel()).astype(float)
    if np.ptp(x) == 0 or np.ptp(y) == 0:
        return None
    r2, two = np.corrcoef(x, y)[0, 1] ** 2, len(t) == 2
    chi = r2 * (len(x) if two else len(x) - 1)
    return chi, float(stats.chi2.sf(chi, 1)), "trend_ca" if two else "trend_lbl"


def pairwise_categorical(ct: np.ndarray) -> dict:
    """Her grup çifti için ki-kare; beklenen sayı 5'in altındaysa Fisher. Bonferroni ile düzeltilir."""
    pairs = list(combinations(range(ct.shape[1]), 2))
    out = {}
    for i, j in pairs:
        sub = ct[:, [i, j]]
        chi = chi_square(sub)
        raw = None if not chi else fisher(sub)[0] if chi[3] else chi[1]
        out[(i, j)] = (raw, None if raw is None else min(1.0, raw * len(pairs)))
    return out


def pairwise_numeric(xs: Sequence[np.ndarray], normal: bool) -> dict:
    pairs = list(combinations(range(len(xs)), 2))
    if normal:
        p = stats.tukey_hsd(*xs).pvalue
        return {(i, j): (None, float(p[i, j])) for i, j in pairs}
    out = {}
    for i, j in pairs:
        res = mann_whitney(xs[i], xs[j])
        out[(i, j)] = (res[1], min(1.0, res[1] * len(pairs))) if res else (None, None)
    return out


# ---- özetler ve grafik verisi ----

def _mean_sd(x, d, w: Words) -> str:
    return f"{w.num(np.mean(x), d)} ± {w.num(np.std(x, ddof=1), d) if len(x) > 1 else '—'}" if len(x) else "—"


def _median_iqr(x, d, w: Words) -> str:
    if not len(x):
        return "—"
    q1, q2, q3 = np.quantile(x, [.25, .5, .75])
    return f"{w.num(q2, d)} [{w.span(q1, q3, d)}]"


def _box(name: str, x: np.ndarray) -> dict:
    """Kutu ve violin için hazır ölçüler: tarayıcıya hasta değerleri değil, yalnızca özet ve uç değerler gider."""
    q1, q2, q3 = np.quantile(x, [.25, .5, .75])
    inside = x[(x >= q1 - 1.5 * (q3 - q1)) & (x <= q3 + 1.5 * (q3 - q1))]
    kde = None
    if len(x) >= 5 and np.ptp(x) > 0:
        grid = np.linspace(x.min(), x.max(), 60)
        kde = {"y": grid.round(5).tolist(), "d": stats.gaussian_kde(x)(grid).tolist()}
    out = x[(x < inside.min()) | (x > inside.max())]
    return {
        "name": name, "n": len(x), "q1": float(q1), "median": float(q2), "q3": float(q3), "low": float(inside.min()),
        "high": float(inside.max()), "out": sorted(set(out.tolist())), "mean": float(x.mean()),
        "sd": float(x.std(ddof=1)) if len(x) > 1 else 0.0, "kde": kde,
    }


def _hist(x: np.ndarray, label: str, w: Words) -> dict:
    edges = np.histogram_bin_edges(x, "auto")
    if np.ptp(x) > 0 and (x == np.round(x)).all():     # tam sayılı veride her aralık eşit sayıda değer kapsasın
        step = max(1, round(edges[1] - edges[0]))
        edges = np.arange(x.min() - 0.5, x.max() + 0.5 + step, step)
    if len(edges) > 41:
        edges = np.histogram_bin_edges(x, 40)
    counts, edges = np.histogram(x, edges)
    return {"kind": "hist", "x": label, "y": w("frequency"), "edges": edges.tolist(), "counts": counts.tolist()}


def _bar(col: Column, table: np.ndarray, series: Sequence[str], legend: str, w: Words) -> dict:
    totals = table.sum(axis=0)
    return {
        "kind": "bar", "x": col.label, "y": w("percent"), "y_count": w("frequency"), "legend": legend, "categories": col.levels,
        "series": [{"name": name, "n": table[:, j].tolist(), "pct": (100 * table[:, j] / max(totals[j], 1)).tolist()}
                   for j, name in enumerate(series)],
    }


def _unique(items: Sequence[str]) -> List[str]:
    return list(dict.fromkeys(items))


# ---- analizler ----

LETTERS = "abcdefgh"
YES = {"evet", "var", "yes", "present", "pozitif", "positive", "true", "1"}


def _single_row(levels: List[str]):
    """İki seçenekli değişkende tek satırda gösterilecek seçenek: "Var/Evet" varsa o, yoksa ikincisi."""
    plain = [x.casefold().strip() for x in levels]
    shown = next((k for k, x in enumerate(plain) if x in YES), None)
    return (1, f": {levels[1]}") if shown is None else (shown, "")


def table1(picks: List[Pick], group: Optional[Pick], total: int, w: Words, complete: bool, numeric: str,
           both_levels: bool = False, ordered: bool = False) -> Report:
    if not picks:
        raise AnalysisError("Tablo 1 için en az bir değişken seçin.")
    if len(picks) > MAX_TABLE1:
        raise AnalysisError(f"Bir tabloya en çok {MAX_TABLE1} değişken eklenebilir.")
    if group and any(p.var.id == group.var.id and p.visit.id == group.visit.id and not p.is_numeric for p in picks):
        raise AnalysisError("Grup değişkeni aynı zamanda tabloda satır olamaz; işaretini kaldırın.")
    rows, flow = complete_rows(picks + ([group] if group else []), total)
    if not complete:
        rows = [i for i in range(total)
                if (group is None or group.raw[i] is not None) and any(p.locked[i] for p in picks)]
        usable = [any(p.locked[i] for p in picks) and (group is None or group.locked[i]) for i in range(total)]
        flow = Flow(total, total - sum(usable), sum(usable) - len(rows), len(rows), [])
    report = Report(w("title_table1"), flow=_flow(flow, w))
    if not rows:
        report.warnings.append(w("warn_no_data"))
        return report

    g = build(group, rows, w) if group else None
    codes = g.values if g else np.zeros(len(rows), dtype=int)
    used = [k for k in range(len(g.levels)) if (codes == k).any()] if g else []
    many = len(used) > 2
    trend = many and (ordered or group.has_order)
    head = [w("variable")] + ([] if complete else [w("n")]) + [f"{w('overall')} (n = {len(rows)})"]
    if g:
        head += [f"{g.levels[k]} (n = {int((codes == k).sum())})" for k in used] + [w("p")] + ([w("p_trend")] if trend else [])
    table = Table(w("title_table1") + (f" ({g.label})" if g else ""), head)
    tests_used, trends_used, corrections, letters_used, notes, same = [], [], [], set(), [], []

    def once(items: list, key: str) -> int:
        if key not in items:
            items.append(key)
        return items.index(key) + 1

    def letters(pairs: dict, index: Sequence[int]) -> List[str]:
        """Her grup için: hangi önceki gruplardan anlamlı farklı? (harf = o grubun sırası)"""
        marks = [""] * len(used)
        for (i, j), (_, p_adj) in pairs.items():
            if p_adj is not None and p_adj < ALPHA:
                marks[index[j]] += LETTERS[index[i]]
                letters_used.add(index[i])
        return marks

    tested = 0
    for pick in picks:
        have = [k for k, i in enumerate(rows) if pick.raw[i] is not None]
        col = build(pick, [rows[k] for k in have], w)
        gc = codes[have]
        notes += col.notes
        n_cell = [] if complete else [len(have)]
        # Gruplar bu değişkenden kurulduysa p anlamsızdır
        testing = bool(g) and pick.sources != group.sources
        if g and not testing:
            same.append(col.pick.name())
        p_text, trend_text, marks = "—", "—", [""] * len(used)
        if col.numeric:
            parts = [col.values[gc == k] for k in used]
            samples = parts if g else [col.values]
            normal = numeric == "mean" or (numeric == "auto" and all(looks_normal(s) for s in samples))
            show = _mean_sd if normal else _median_iqr
            index = [k for k, s in enumerate(parts) if len(s) >= 2]
            ok = [parts[k] for k in index]
            if testing and len(ok) >= 2:
                if len(ok) == 2:
                    name = "welch" if normal else "mwu"
                    res = _p(lambda: stats.ttest_ind(*ok, equal_var=False)) if normal else mann_whitney(*ok)
                else:
                    name = "anova" if normal else "kruskal"
                    res = _p(lambda: (stats.f_oneway if normal else stats.kruskal)(*ok))
                if res is not None:
                    tested += 1
                    p_text = w.sup(w.p(res[1]), str(once(tests_used, name)))
                    if len(ok) > 2 and res[1] < ALPHA:
                        once(corrections, "corr_tukey" if normal else "corr_mwu")
                        marks = letters(pairwise_numeric(ok, normal), index)
                    if trend and len(ok) > 2:
                        tr = trend_linear(ok, index) if normal else trend_jonckheere(ok)
                        if tr:
                            trend_text = w.sup(w.p(tr[1]), str(once(trends_used, "trend_linear" if normal else "trend_jt") + 10))
            cells = [show(col.values, col.digits, w)] + [w.sup(show(s, col.digits, w), m) for s, m in zip(parts, marks)]
            suffix = "" if numeric != "auto" else f", {w('mean_sd') if normal else w('median_iqr')}"
            table.add(col.label + suffix, *n_cell, *cells, *([p_text] if g else []), *([trend_text] if trend else []))
            continue

        ct = crosstab(col.values, gc, len(col.levels), len(g.levels) if g else 1)
        shown = ct[:, used] if g else ct
        if testing:
            chi = chi_square(shown)
            if chi:
                exact = fisher(shown) if chi[3] else None
                p_value, name = exact if exact else (chi[1], "chi2")
                tested += 1
                p_text = w.sup(w.p(p_value), str(once(tests_used, name)))
                if many and p_value < ALPHA:
                    once(corrections, "corr_cat")
                    marks = letters(pairwise_categorical(shown), list(range(len(used))))
                tr = trend_table(shown, used) if trend else None
                if tr:
                    trend_text = w.sup(w.p(tr[1]), str(once(trends_used, tr[2]) + 10))
        ends = ([p_text] if g else []) + ([trend_text] if trend else [])
        sums = shown.sum(axis=0) if g else []
        if len(col.levels) == 2 and not both_levels:
            r, extra = _single_row(col.levels)
            cells = [w.count(int(ct[r].sum()), len(have))]
            cells += [w.sup(w.count(int(shown[r, k]), int(sums[k])), marks[k]) for k in range(len(used))]
            table.add(f"{col.label}{extra}, {w('count_pct')}", *n_cell, *cells, *ends)
            continue
        table.add(f"{col.label}, {w('count_pct')}", *n_cell, "", *[w.sup("", m) for m in marks], *ends)
        for r, level in enumerate(col.levels):
            if ct[r].any():
                cells = [w.count(int(ct[r].sum()), len(have))]
                cells += [w.count(int(shown[r, k]), int(sums[k])) for k in range(len(used))]
                table.add(level, *[""] * len(n_cell), *cells, *[""] * len(ends), indent=1)

    # p sütunlarındaki rakamlar: önce genel testler, sonra eğilim testleri
    shift = len(tests_used) - 10
    if trends_used:
        for row in table.rows:
            text, _, mark = row[-1].partition(SUP)
            if mark:
                row[-1] = w.sup(text, str(int(mark) + shift))

    table.notes.append(w("note_complete") if complete else w("note_available"))
    if any(not p.makes_groups for p in picks):
        table.notes.append(w({"mean": "note_numeric_mean", "median": "note_numeric_median"}.get(numeric, "note_numeric_auto"),
                             **({"a": w.level(ALPHA)} if numeric == "auto" else {})))
    if any(p.makes_groups for p in picks):
        table.notes.append(w("note_categorical"))
    if letters_used:
        keys = " ".join(w("letter", k=LETTERS[k], g=g.levels[used[k]]) for k in sorted(letters_used)).rstrip(";")
        table.notes.append(w("note_letters", x=keys, a=w.level(ALPHA)))
    if corrections:
        table.notes.append(w("note_corrections", t="; ".join(w(c) for c in corrections)))
    if tests_used or trends_used:
        every = [w(x) for x in tests_used] + [f"{w('p_trend')}, {w(x)}" for x in trends_used]
        table.notes.append("; ".join(f"{i}: {x}" for i, x in enumerate(every, start=1)) + ".")
    if same:
        table.notes.append(w("note_same_source", v=", ".join(same)))
    table.notes += _unique(notes + (g.notes if g else []))
    if tested >= 10:
        report.warnings.append(w("warn_multiple"))
    report.tables.append(table)
    return report


def describe(pick: Pick, total: int, w: Words) -> Report:
    rows, flow = complete_rows([pick], total)
    report = Report(f"{w('title_describe')}: {pick.label()}", flow=_flow(flow, w))
    if not rows:
        report.warnings.append(w("warn_no_data"))
        return report
    col = build(pick, rows, w)
    if col.numeric:
        x, d = col.values, col.digits
        t = Table(col.label, [w("measure"), w("value")], notes=list(col.notes))
        t.add(w("n"), len(x))
        t.add(w("mean_sd"), _mean_sd(x, d, w))
        t.add(w("median_iqr"), _median_iqr(x, d, w))
        t.add(w("min_max"), w.span(x.min(), x.max(), d))
        varied = np.ptp(x) > 0
        t.add(w("skewness"), w.num(stats.skew(x, bias=False)) if len(x) >= 3 and varied else "—")
        t.add(w("kurtosis"), w.num(stats.kurtosis(x, bias=False)) if len(x) >= 4 and varied else "—")
        t.add(w("shapiro"), w.p(shapiro(x)))
        report.figures += [_hist(x, col.label, w), {"kind": "box", "x": "", "y": col.label, "groups": [_box("", x)]}]
    else:
        counts = np.bincount(col.values, minlength=len(col.levels))
        t = Table(col.label, [w("category"), w("count_pct")], notes=list(col.notes))
        for level, k in zip(col.levels, counts):
            t.add(level, w.count(int(k), len(rows)))
        report.figures.append(_bar(col, counts[:, None], [w("overall")], "", w))
    report.tables.append(t)
    return report


def compare(outcome: Pick, group: Pick, total: int, w: Words, ordered: bool = False) -> Report:
    if outcome.sources == group.sources:
        raise AnalysisError("Sonuç ve grup için farklı değişkenler seçin: grup sonuçtan türetilmişse testin anlamı kalmaz.")
    if not group.makes_groups:
        raise AnalysisError("Grup değişkeni sayısalsa önce bölme değeri, medyan, tertil veya quartil seçin.")
    rows, flow = complete_rows([outcome, group], total)
    report = Report(f"{w('title_compare')}: {outcome.label()} / {group.label()}", flow=_flow(flow, w))
    if not rows:
        report.warnings.append(w("warn_no_data"))
        return report
    y, g = build(outcome, rows, w), build(group, rows, w)
    (_compare_numeric if y.numeric else _compare_categorical)(report, y, g, w, ordered or group.has_order)
    report.tables[0].notes += _unique(y.notes + g.notes)
    return report


def _compare_numeric(report: Report, y: Column, g: Column, w: Words, ordered: bool):
    d = y.digits
    groups = [(g.levels[k], y.values[g.values == k]) for k in range(len(g.levels)) if (g.values == k).any()]
    t = Table(f"{w('sub_groups')}: {y.label}", [g.label, w("n"), w("mean_sd"), w("median_iqr"), w("min_max"), w("shapiro")])
    for name, x in groups:
        t.add(name, len(x), _mean_sd(x, d, w), _median_iqr(x, d, w), w.span(x.min(), x.max(), d), w.p(shapiro(x)))
    report.tables.append(t)
    report.figures.append({"kind": "box", "x": g.label, "y": y.label, "groups": [_box(n, x) for n, x in groups]})

    for name, x in groups:
        if len(x) < 2:
            report.warnings.append(w("warn_small_group", g=name))
    groups = [(n, x) for n, x in groups if len(x) >= 2]
    if len(groups) < 2:
        report.warnings.append(w("warn_one_group"))
        return
    names, xs = [n for n, _ in groups], [x for _, x in groups]
    tests = Table(w("sub_tests"), [w("test"), "", w("statistic"), w("df"), w("p")])

    def add(key, kind, symbol, res, df="", digits=3):
        if res is None:
            report.warnings.append(w("warn_failed", t=w(key)))
        else:
            tests.add(w(key), w(kind), f"{symbol} = {w.num(res[0], digits)}", df, w.p(res[1]))

    if len(xs) == 2:
        a, b = xs
        student, welch = _p(lambda: stats.ttest_ind(a, b)), _p(lambda: stats.ttest_ind(a, b, equal_var=False))
        add("student", "parametric", "t", student, len(a) + len(b) - 2)
        add("welch", "parametric", "t", welch, w.num(welch.df, 1) if welch else "")
        add("mwu", "nonparametric", "U", mann_whitney(a, b), digits=1)
        if welch:
            ci = welch.confidence_interval(0.95)
            effect = Table(w("effect"), [w("measure"), w("value"), w("ci")])
            effect.add(w("mean_diff"), w.num(a.mean() - b.mean(), d), w.interval(ci.low, ci.high, d))
            effect.notes.append(w("note_diff", a=names[0], b=names[1]))
            report.tables += [tests, effect]
        else:
            report.tables.append(tests)
    else:
        n, k = sum(map(len, xs)), len(xs)
        anova, kruskal = _p(lambda: stats.f_oneway(*xs)), _p(lambda: stats.kruskal(*xs))
        add("anova", "parametric", "F", anova, f"{k - 1}, {n - k}")
        add("kruskal", "nonparametric", "H", kruskal, k - 1)
        report.tables.append(tests)
        if anova:
            tukey = stats.tukey_hsd(*xs)
            ci = tukey.confidence_interval(0.95)
            t = Table(w("sub_tukey"), [w("comparison"), w("mean_diff"), w("ci"), w("p_adj")])
            for i, j in combinations(range(k), 2):
                t.add(f"{names[i]} − {names[j]}", w.num(tukey.statistic[i, j], d), w.interval(ci.low[i, j], ci.high[i, j], d), w.p(tukey.pvalue[i, j]))
            report.tables.append(t)
        if kruskal:
            pairs = list(combinations(range(k), 2))
            t = Table(w("sub_mwu"), [w("comparison"), w("p_raw"), w("p_adj")], notes=[w("note_pairwise_bonf", k=len(pairs))])
            for i, j in pairs:
                res = mann_whitney(xs[i], xs[j])
                t.add(f"{names[i]} − {names[j]}", w.p(res[1] if res else None), w.p(min(1, res[1] * len(pairs)) if res else None))
            report.tables.append(t)
        if ordered:
            t = Table(w("sub_trend"), [w("test"), w("statistic"), w("p")])
            linear, jt = trend_linear(xs, range(k)), trend_jonckheere(xs)
            if linear:
                t.add(w("trend_linear")[:1].upper() + w("trend_linear")[1:], f"t = {w.num(linear[0], 3)}", w.p(linear[1]))
            if jt:
                t.add(w("trend_jt"), f"Z = {w.num(jt[0], 3)}", w.p(jt[1]))
            if t.rows:
                report.tables.append(t)
    levene = _p(lambda: stats.levene(*xs))
    if levene:
        tests.notes.append(f"{w('levene')}: {w.p(levene[1])}")
    if not tests.rows:
        report.tables.remove(tests)


def _odds_ratio(ct: np.ndarray, w: Words):
    t = ct.astype(float)
    corrected = (t == 0).any()
    if corrected:
        t = t + 0.5
    # satır: sonuç (0: yok, 1: var), sütun: grup (0: referans, 1)
    log_or = math.log(t[1, 1] * t[0, 0] / (t[0, 1] * t[1, 0]))
    se = math.sqrt((1 / t).sum())
    z = stats.norm.ppf(0.975)
    return math.exp(log_or), math.exp(log_or - z * se), math.exp(log_or + z * se), corrected


def _compare_categorical(report: Report, y: Column, g: Column, w: Words, ordered: bool):
    ct = crosstab(y.values, g.values, len(y.levels), len(g.levels))
    if len(y.levels) > 2:                # hiç görülmeyen seçenekler tabloyu ve grafiği doldurmasın
        seen = ct.any(axis=1)
        ct, y.levels = ct[seen], [name for name, ok in zip(y.levels, seen) if ok]
    used = [k for k in range(len(g.levels)) if ct[:, k].any()]
    shown, names = ct[:, used], [g.levels[k] for k in used]
    t = Table(f"{y.label} / {g.label}", [y.label] + [f"{n} (n = {int(shown[:, j].sum())})" for j, n in enumerate(names)] + [f"{w('overall')} (n = {int(ct.sum())})"],
              notes=[w("note_categorical")])
    for r, level in enumerate(y.levels):
        t.add(level, *[w.count(int(shown[r, j]), int(shown[:, j].sum())) for j in range(len(names))], w.count(int(shown[r].sum()), int(ct.sum())))
    report.tables.append(t)
    report.figures.append(_bar(y, shown, names, g.label, w))
    chi = chi_square(ct)
    if not chi:
        report.warnings.append(w("warn_one_group"))
        return
    tests = Table(w("sub_tests"), [w("test"), w("statistic"), w("df"), w("p")])
    tests.add(w("chi2"), f"χ² = {w.num(chi[0], 3)}", chi[2], w.p(chi[1]))
    p_value, key = fisher(ct)
    tests.add(w(key), "", "", w.p(p_value))
    if chi[3]:
        report.warnings.append(w("warn_expected", k=chi[3], t=chi[4]))
    report.tables.append(tests)
    if len(used) > 2:
        t = Table(w("sub_cat"), [w("comparison"), w("p_raw"), w("p_adj")], notes=[w("note_pairwise_bonf", k=len(used) * (len(used) - 1) // 2)])
        for (i, j), (raw, adjusted) in pairwise_categorical(shown).items():
            t.add(f"{names[i]} − {names[j]}", w.p(raw), w.p(adjusted))
        report.tables.append(t)
        tr = trend_table(shown, used) if ordered else None
        if tr:
            t = Table(w("sub_trend"), [w("test"), w("statistic"), w("p")])
            t.add(w(tr[2])[:1].upper() + w(tr[2])[1:], f"χ² = {w.num(tr[0], 3)}", w.p(tr[1]))
            report.tables.append(t)
    if shown.shape == (2, 2):
        value, low, high, corrected = _odds_ratio(shown, w)
        effect = Table(w("effect"), [w("measure"), w("value"), w("ci")],
                       notes=[w("note_or", e=f"{y.label} = {y.levels[1]}", a=names[1], b=names[0])])
        effect.add(w("odds_ratio"), w.num(value), w.interval(low, high))
        if corrected:
            effect.notes.append(w("note_or_zero"))
        report.tables.append(effect)


def paired(first: Pick, second: Pick, total: int, w: Words) -> Report:
    if first.sources == second.sources:
        raise AnalysisError("İki farklı ölçüm seçin (ör. aynı değişkenin iki zaman noktası).")
    if any(p.transform in ("median", "tertile", "quartile") for p in (first, second)):
        raise AnalysisError("Eşleştirilmiş testte medyan, tertil veya quartil kullanılamaz: sınırlar iki ölçümde farklı olur. Bölme değeri yazın.")
    if first.makes_groups != second.makes_groups or (first.transform != second.transform) or first.cut != second.cut:
        raise AnalysisError("İki ölçümün tipi ve dönüşümü aynı olmalı.")
    first.show_visit = second.show_visit = first.show_visit or second.show_visit or first.visit.id != second.visit.id
    rows, flow = complete_rows([first, second], total)
    report = Report(f"{w('title_paired')}: {first.name()} / {second.name()}", flow=_flow(flow, w))
    if len(rows) < 2:
        report.warnings.append(w("warn_no_data"))
        return report
    a, b = build(first, rows, w), build(second, rows, w)
    if a.numeric:
        d = max(a.digits, b.digits)
        diff = b.values - a.values
        t = Table(w("sub_measurements"), ["", w("n"), w("mean_sd"), w("median_iqr")], notes=_unique(a.notes + b.notes))
        for col in (a, b):
            t.add(col.label, len(rows), _mean_sd(col.values, d, w), _median_iqr(col.values, d, w))
        t.add(w("difference"), len(rows), _mean_sd(diff, d, w), _median_iqr(diff, d, w))
        t.notes.append(w("note_diff", a=second.name(), b=first.name()))
        tests = Table(w("sub_tests"), [w("test"), "", w("statistic"), w("df"), w("p")])
        pt = _p(lambda: stats.ttest_rel(b.values, a.values)) if np.ptp(diff) > 0 else None
        wx = wilcoxon(diff)
        if pt:
            tests.add(w("paired_t"), w("parametric"), f"t = {w.num(pt[0], 3)}", len(rows) - 1, w.p(pt[1]))
            ci = pt.confidence_interval(0.95)
            tests.notes.append(f"{w('mean_diff')}: {w.num(diff.mean(), d)} ({w('ci')}: {w.interval(ci.low, ci.high, d)})")
        else:
            report.warnings.append(w("warn_failed", t=w("paired_t")))
        if wx:
            tests.add(w("wilcoxon"), w("nonparametric"), f"W = {w.num(wx[0], 1)}", "", w.p(wx[1]))
        else:
            report.warnings.append(w("warn_same"))
        tests.notes.append(f"{w('shapiro')} ({w('difference').lower() if w.lang == 'en' else 'fark'}): {w.p(shapiro(diff))}")
        report.tables += [t] + ([tests] if tests.rows else [])
        axis = first.var.label + (f" ({first.var.unit})" if first.var.unit else "") if first.var.id == second.var.id and first.transform == "none" else ""
        names = [first.visit.name, second.visit.name] if first.var.id == second.var.id else [a.label, b.label]
        report.figures.append({"kind": "box", "x": "", "y": axis or a.label, "groups": [_box(n, c.values) for n, c in zip(names, (a, b))]})
        report.figures.append(_hist(diff, f"{w('difference')}: {second.name()} − {first.name()}", w))
        return report

    if a.levels != b.levels:
        raise AnalysisError("İki ölçümün seçenekleri aynı olmalı.")
    k = len(a.levels)
    ct = crosstab(a.values, b.values, k, k)
    t = Table(w("sub_cross"), [f"{a.label} ↓ / {b.label} →"] + b.levels + [w("overall")], notes=[w("count_pct")])
    for r, level in enumerate(a.levels):
        t.add(level, *[w.count(int(v), len(rows)) for v in ct[r]], w.count(int(ct[r].sum()), len(rows)))
    t.add(w("overall"), *[w.count(int(v), len(rows)) for v in ct.sum(axis=0)], w.count(len(rows), len(rows)))
    report.tables.append(t)
    counts = np.column_stack([ct.sum(axis=1), ct.sum(axis=0)])
    names = [first.visit.name, second.visit.name] if first.var.id == second.var.id else [first.name(), second.name()]
    figure = _bar(a, counts, names, "", w)
    figure["x"] = first.var.label if first.var.id == second.var.id else ""
    report.figures.append(figure)
    upper = [(ct[i, j], ct[j, i]) for i, j in combinations(range(k), 2) if ct[i, j] + ct[j, i]]
    if not upper:
        report.warnings.append(w("warn_same"))
        return report
    tests = Table(w("sub_tests"), [w("test"), w("statistic"), w("df"), w("p")])
    if k == 2:
        x, y = map(int, upper[0])
        stat = max(abs(x - y) - 1, 0) ** 2 / (x + y)
        tests.add(w("mcnemar"), f"χ² = {w.num(stat, 3)}", 1, w.p(stats.chi2.sf(stat, 1)))
        tests.add(w("mcnemar_exact"), "", "", w.p(stats.binomtest(x, x + y, 0.5).pvalue))
    else:
        stat = sum((x - y) ** 2 / (x + y) for x, y in upper)
        tests.add(w("bowker"), f"χ² = {w.num(stat, 3)}", len(upper), w.p(stats.chi2.sf(stat, len(upper))))
    report.tables.append(tests)
    return report


def correlation(picks: List[Pick], total: int, w: Words) -> Report:
    if len(picks) < 2:
        raise AnalysisError("Korelasyon için en az iki sayısal değişken seçin.")
    if len(picks) > MAX_CORRELATION:
        raise AnalysisError(f"Korelasyona en çok {MAX_CORRELATION} değişken eklenebilir.")
    if any(p.makes_groups for p in picks):
        raise AnalysisError("Korelasyon yalnızca sayısal değişkenlerle yapılır (log dönüşümü uygulanabilir).")
    rows, flow = complete_rows(picks, total)
    report = Report(w("title_correlation"), flow=_flow(flow, w))
    if len(rows) < 3:
        report.warnings.append(w("warn_no_data"))
        return report
    cols = [build(p, rows, w) for p in picks]
    k = len(cols)
    matrix = {m: [[1.0 if i == j else None for j in range(k)] for i in range(k)] for m in ("pearson", "spearman")}
    t = Table(f"{w('title_correlation')} (n = {len(rows)})",
              [w("pair"), w("pearson"), w("p"), w("spearman"), w("p"), w("kendall"), w("p")], notes=_unique([x for c in cols for x in c.notes]))
    for i, j in combinations(range(k), 2):
        a, b, cells = cols[i].values, cols[j].values, []
        for key, fn in (("pearson", stats.pearsonr), ("spearman", stats.spearmanr), ("kendall", stats.kendalltau)):
            res = _p(lambda: fn(a, b)) if np.ptp(a) > 0 and np.ptp(b) > 0 else None
            cells += [w.num(res[0], 3) if res else "—", w.p(res[1] if res else None)]
            if key in matrix and res:
                matrix[key][i][j] = matrix[key][j][i] = float(res[0])
        t.add(f"{cols[i].label} – {cols[j].label}", *cells)
    t.notes.append(w("note_complete"))
    report.tables.append(t)
    labels = [c.label for c in cols]
    if k == 2:
        a, b = cols[0].values, cols[1].values
        line = None
        if np.ptp(a) > 0:
            fit = stats.linregress(a, b)
            grid = np.linspace(a.min(), a.max(), 50)
            half = stats.t.ppf(0.975, len(a) - 2) * math.sqrt(((b - fit.intercept - fit.slope * a) ** 2).sum() / (len(a) - 2)) * np.sqrt(
                1 / len(a) + (grid - a.mean()) ** 2 / ((a - a.mean()) ** 2).sum())
            mid = fit.intercept + fit.slope * grid
            line = {"x": grid.tolist(), "y": mid.tolist(), "low": (mid - half).tolist(), "high": (mid + half).tolist()}
        report.figures.append({"kind": "scatter", "x": labels[0], "y": labels[1], "px": a.tolist(), "py": b.tolist(), "line": line})
    else:
        for key in ("pearson", "spearman"):
            report.figures.append({"kind": "heatmap", "title": w(key), "labels": labels, "z": matrix[key]})
    return report
