"""Regresyon, sağkalım ve ROC hesapları (yalnızca numpy ve scipy; uygulamanın geri kalanına bağlı değildir).

Yöntemler R'daki karşılıklarıyla aynıdır ve tests/scripts/scenario_models.py içinde R sonuçlarıyla karşılaştırılır:
glm/lm, MASS::polr, survival::coxph (Efron), cox.zph, survfit (log GA), survdiff, rms::rcs, brant, car::vif, pROC (DeLong).
"""
import math
from dataclasses import dataclass, field
from itertools import combinations
from typing import List, Optional, Sequence

import numpy as np
from scipy import optimize, stats


class ModelError(Exception):
    """Kod: 'collinear', 'converge', 'separation', 'small'."""


@dataclass
class Fit:
    kind: str                      # gaussian | binomial | ordinal | cox
    b: np.ndarray                  # sabit(ler) + katsayılar
    V: np.ndarray
    lead: int                      # baştaki sabit sayısı (Cox: 0, ordinal: eşik sayısı)
    ll: float
    ll0: float
    n: int
    events: Optional[int] = None
    df_resid: Optional[int] = None
    extra: dict = field(default_factory=dict)

    @property
    def coef(self):
        return self.b[self.lead:]

    @property
    def cov(self):
        return self.V[self.lead:, self.lead:]

    @property
    def params(self) -> int:
        """AIC için parametre sayısı (gaussian modelde varyans da sayılır, R ile aynı)."""
        return len(self.b) + (self.kind == "gaussian")

    @property
    def aic(self) -> float:
        return -2 * self.ll + 2 * self.params

    @property
    def bic(self) -> float:
        return -2 * self.ll + math.log(self.events if self.kind == "cox" else self.n) * self.params

    def quantile(self) -> float:
        return stats.t.ppf(0.975, self.df_resid) if self.kind == "gaussian" else stats.norm.ppf(0.975)

    def contrast(self, c: np.ndarray):
        """Katsayıların doğrusal bileşimi: tahmin, %95 GA, p."""
        est, se = float(c @ self.coef), math.sqrt(max(float(c @ self.cov @ c), 0))
        if se == 0:
            return est, est, est, math.nan
        z, q = est / se, self.quantile()
        p = 2 * (stats.t.sf(abs(z), self.df_resid) if self.kind == "gaussian" else stats.norm.sf(abs(z)))
        return est, est - q * se, est + q * se, float(p)

    def wald(self, idx: Sequence[int]):
        """Birden çok katsayının birlikte testi: ki-kare, sd, p (gaussian modelde F dağılımından)."""
        i = np.asarray(idx)
        chi = float(self.coef[i] @ np.linalg.solve(self.cov[np.ix_(i, i)], self.coef[i]))
        k = len(i)
        p = stats.f.sf(chi / k, k, self.df_resid) if self.kind == "gaussian" else stats.chi2.sf(chi, k)
        return chi, k, float(p)


def lr_test(small: Fit, large: Fit):
    df = large.params - small.params
    chi = max(2 * (large.ll - small.ll), 0.0)
    return chi, df, float(stats.chi2.sf(chi, df))


def f_test(small: Fit, large: Fit):
    df = small.df_resid - large.df_resid
    f = (small.extra["rss"] - large.extra["rss"]) / df / (large.extra["rss"] / large.df_resid)
    return f, df, large.df_resid, float(stats.f.sf(f, df, large.df_resid))


def _check(X: np.ndarray, extra: int = 1):
    """Sütunlar birbirinin tekrarı mı? Ölçekten etkilenmemesi için standartlaştırılmış sütunlara bakılır."""
    if X.shape[1] == 0:
        return
    s = X.std(axis=0)
    if (s == 0).any() or np.linalg.matrix_rank((X - X.mean(axis=0)) / s, tol=1e-7 * math.sqrt(len(X))) < X.shape[1]:
        raise ModelError("collinear")
    if len(X) <= X.shape[1] + extra:
        raise ModelError("small")


def linear(X: np.ndarray, y: np.ndarray) -> Fit:
    _check(X)
    n, A = len(y), np.column_stack([np.ones(len(y)), X])
    q, r = np.linalg.qr(A)
    b = np.linalg.solve(r, q.T @ y)
    fitted = A @ b
    rss, tss = float(((y - fitted) ** 2).sum()), float(((y - y.mean()) ** 2).sum())
    df = n - A.shape[1]
    if rss <= 1e-20 * max(tss, 1e-300):
        raise ModelError("converge")
    ri = np.linalg.inv(r)
    ll = lambda s: -n / 2 * (math.log(2 * math.pi * s / n) + 1)      # noqa: E731
    k = X.shape[1]
    f = ((tss - rss) / k) / (rss / df) if k else math.nan
    hat = (q ** 2).sum(axis=1)
    return Fit("gaussian", b, ri @ ri.T * rss / df, 1, ll(rss), ll(tss), n, df_resid=df, extra={
        "rss": rss, "r2": 1 - rss / tss, "adj_r2": 1 - (rss / df) / (tss / (n - 1)), "sigma": math.sqrt(rss / df), "f": f,
        "f_p": float(stats.f.sf(f, k, df)) if k else math.nan, "fitted": fitted,
        "std_resid": (y - fitted) / np.sqrt(rss / df * np.maximum(1 - hat, 1e-12))})


def _scaled(X):
    s = X.std(axis=0) if X.shape[1] else np.ones(0)
    return X / s, s


def logistic(X: np.ndarray, y: np.ndarray) -> Fit:
    _check(X)
    Z, s = _scaled(X)
    A = np.column_stack([np.ones(len(y)), Z])
    b = np.zeros(A.shape[1])
    b[0] = math.log(y.mean() / (1 - y.mean()))

    def loglik(b):
        eta = A @ b
        return float((y * eta - np.logaddexp(0, eta)).sum())
    b, H, ll = _newton(b, loglik, lambda b: _logit_parts(A, y, b))
    T = np.diag(np.concatenate([[1.0], 1 / s]))
    b, V = T @ b, T @ np.linalg.inv(H) @ T
    p = 1 / (1 + np.exp(-(b[0] + X @ b[1:])))
    m = y.mean()
    ll0 = float(len(y) * (m * math.log(m) + (1 - m) * math.log(1 - m)))
    return Fit("binomial", b, V, 1, ll, ll0, len(y), events=int(y.sum()), extra={"fitted": p, "brier": float(((y - p) ** 2).mean())})


def _logit_parts(A, y, b):
    p = 1 / (1 + np.exp(-(A @ b)))
    return A.T @ (y - p), (A * (p * (1 - p))[:, None]).T @ A


def _newton(b, loglik, parts, steps: int = 60):
    """Adım yarılamalı Newton-Raphson. Katsayı sonsuza gidiyorsa (tam ayrışma) 'separation' bildirir."""
    ll = loglik(b)
    for _ in range(steps):
        g, H = parts(b)
        try:
            step = np.linalg.solve(H, g)
        except np.linalg.LinAlgError:
            raise ModelError("separation")
        size = 1.0
        while size > 1e-8:
            new = loglik(b + size * step)
            if np.isfinite(new) and new >= ll - 1e-12:
                break
            size /= 2
        b = b + size * step
        if np.abs(b).max(initial=0) > 30:            # sütunlar standart; 30 SS'lik log-odds ayrışma demektir
            raise ModelError("separation")
        if abs(new - ll) < 1e-10 * (abs(ll) + 0.1) and np.abs(size * step).max(initial=0) < 1e-6:
            g, H = parts(b)
            return b, H, new
        ll = new
    raise ModelError("converge")


def ordinal(X: np.ndarray, y: np.ndarray) -> Fit:
    """Orantılı odds: logit P(Y <= j) = a_j - x'b (MASS::polr ile aynı). y: 0..K-1, her düzeyde gözlem olmalı."""
    _check(X, int(y.max()))
    Z, s = _scaled(X)
    n, K, k = len(y), int(y.max()) + 1, X.shape[1]
    q = K - 1

    def unpack(t):
        return np.concatenate([[-np.inf], t[:q], [np.inf]]), t[q:]

    def parts(t):
        a, b = unpack(t)
        eta = Z @ b
        hi, lo = a[y + 1] - eta, a[y] - eta
        F = lambda x: 1 / (1 + np.exp(-x))           # noqa: E731
        Fh, Fl = F(hi), F(lo)
        return Fh, Fl, np.maximum(Fh - Fl, 1e-300)

    def neg(t):
        if (np.diff(t[:q]) <= 0).any():
            return np.inf
        return -float(np.log(parts(t)[2]).sum())

    def grad(t):
        Fh, Fl, p = parts(t)
        fh, fl = Fh * (1 - Fh), Fl * (1 - Fl)
        g = np.zeros(q + k)
        for j in range(q):
            g[j] = (fh[y == j] / p[y == j]).sum() - (fl[y == j + 1] / p[y == j + 1]).sum()
        g[q:] = -Z.T @ ((fh - fl) / p)
        return -g

    def hess(t):
        Fh, Fl, p = parts(t)
        fh, fl = Fh * (1 - Fh), Fl * (1 - Fl)
        dh, dl = fh * (1 - 2 * Fh), fl * (1 - 2 * Fl)
        rows = np.arange(n)
        Dh, Dl = np.zeros((n, q + k)), np.zeros((n, q + k))
        m = y < q
        Dh[rows[m], y[m]] = 1
        m = y > 0
        Dl[rows[m], y[m] - 1] = 1
        Dh[:, q:], Dl[:, q:] = -Z, -Z
        G = (fh[:, None] * Dh - fl[:, None] * Dl) / p[:, None]
        return G.T @ G - (Dh * (dh / p)[:, None]).T @ Dh + (Dl * (dl / p)[:, None]).T @ Dl

    cum = np.array([(y <= j).mean() for j in range(q)])
    start = np.concatenate([np.log(cum / (1 - cum)), np.zeros(k)])
    if k:
        t, H, ll = _newton(start, lambda t: -neg(t), lambda t: (-grad(t), hess(t)))
    else:
        t, H, ll = start, hess(start), -neg(start)
    T = np.diag(np.concatenate([np.ones(q), 1 / s]))
    return Fit("ordinal", T @ t, T @ np.linalg.inv(H) @ T, q, ll, -neg(np.concatenate([start[:q], np.zeros(k)])), n)


def brant(X: np.ndarray, y: np.ndarray, groups: Sequence[Sequence[int]]):
    """Orantılı odds varsayımı (Brant 1990): genel ve terim bazında (ki-kare, sd, p)."""
    K, k = int(y.max()) + 1, X.shape[1]
    A = np.column_stack([np.ones(len(y)), X])
    fits = [logistic(X, (y > j).astype(float)) for j in range(K - 1)]
    P = [f.extra["fitted"] for f in fits]
    beta = np.concatenate([f.b[1:] for f in fits])
    W = lambda w: (A * w[:, None]).T @ A             # noqa: E731
    inv = [np.linalg.inv(W(p * (1 - p))) for p in P]
    V = np.zeros((k * (K - 1),) * 2)
    for i in range(K - 1):
        for j in range(i, K - 1):
            cov = inv[i] @ W(P[j] - P[i] * P[j]) @ inv[j]
            V[i * k:(i + 1) * k, j * k:(j + 1) * k] = cov[1:, 1:]
            V[j * k:(j + 1) * k, i * k:(i + 1) * k] = cov[1:, 1:].T

    def test(cols):
        cols = list(cols)
        D = np.zeros((len(cols) * (K - 2), k * (K - 1)))
        for m in range(K - 2):
            for r, c in enumerate(cols):
                D[m * len(cols) + r, c], D[m * len(cols) + r, (m + 1) * k + c] = 1, -1
        d = D @ beta
        chi = float(d @ np.linalg.solve(D @ V @ D.T, d))
        return chi, len(d), float(stats.chi2.sf(chi, len(d)))
    return test(range(k)), [test(g) for g in groups]


# ---- Cox ----

def cox(X: np.ndarray, time: np.ndarray, event: np.ndarray) -> Fit:
    """Cox orantılı hazard, eşit zamanlarda Efron."""
    if X.shape[1]:
        _check(X, 0)
    events = int(event.sum())
    if events < 2:
        raise ModelError("small")
    Z, s = _scaled(X)
    mean = Z.mean(axis=0)
    Z = Z - mean
    order = np.argsort(-time, kind="stable")
    Zs, ts, es = Z[order], time[order], event.astype(bool)[order]
    ends = np.flatnonzero(np.append(np.diff(ts) != 0, True))      # azalan sırada her zamanın son satırı
    starts = np.append(0, ends[:-1] + 1)
    k = X.shape[1]

    def walk(b, derivs=True, collect=None):
        r = np.exp(Zs @ b)
        ll, g, H = 0.0, np.zeros(k), np.zeros((k, k))
        S0, S1, S2 = 0.0, np.zeros(k), np.zeros((k, k))
        for i0, i1 in zip(starts, ends + 1):
            zi, ri, dead = Zs[i0:i1], r[i0:i1], es[i0:i1]
            S0 += ri.sum()
            if derivs:
                S1 = S1 + ri @ zi
                S2 = S2 + (zi * ri[:, None]).T @ zi
            d = int(dead.sum())
            if not d:
                continue
            zd, rd = zi[dead], ri[dead]
            ll += float((zd @ b).sum())
            D0, D1, D2 = rd.sum(), rd @ zd, (zd * rd[:, None]).T @ zd
            xb, vb = np.zeros(k), np.zeros((k, k))
            for m in range(d):
                f = m / d
                s0 = S0 - f * D0
                ll -= math.log(s0)
                if derivs:
                    e = (S1 - f * D1) / s0
                    v = (S2 - f * D2) / s0 - np.outer(e, e)
                    xb, vb = xb + e, vb + v
            if derivs:
                g, H = g + zd.sum(axis=0) - xb, H + vb
                if collect is not None:
                    collect.append((ts[i0], zd, xb / d, vb))
        return ll, g, H

    b = np.zeros(k)
    ll0 = walk(b, False)[0]
    if k:
        b, H, ll = _newton(b, lambda b: walk(b, False)[0], lambda b: walk(b)[1:])
        V = np.linalg.inv(H)
    else:
        ll, V = ll0, np.zeros((0, 0))
    T = np.diag(1 / s) if k else np.zeros((0, 0))
    fit = Fit("cox", T @ b, T @ V @ T, 0, ll, ll0, len(time), events=events, extra={"lp": Z @ b})
    fit.extra["walk"] = lambda: _collect(walk, b, s)
    return fit


def _collect(walk, b, s):
    out: list = []
    walk(b, True, out)
    out.reverse()                                     # artan zaman
    S = np.diag(s)
    return [(t, zd * s, xb * s, S @ v @ S) for t, zd, xb, v in out]


def zph(fit: Fit, time, event, groups: Sequence[Sequence[int]]):
    """cox.zph(transform = "km", terms = TRUE): terim bazında ve genel skor testi; ölçekli Schoenfeld artıkları."""
    steps = fit.extra["walk"]()
    surv, g = 1.0, []
    for t, zd, _, _ in steps:
        g += [1 - surv] * len(zd)
        surv *= 1 - len(zd) / (time >= t).sum()
    g = np.array(g) - np.mean(g)
    k = len(fit.coef)
    U1, I11, I12, I22, resid, times, pos = np.zeros(k), np.zeros((k, k)), np.zeros((k, k)), np.zeros((k, k)), [], [], 0
    for t, zd, xb, v in steps:
        d, gt = len(zd), g[pos]
        pos += d
        res = zd - xb
        U1 += gt * res.sum(axis=0)
        I11 += v
        I12 += gt * v
        I22 += gt * gt * v
        resid.append(res)
        times += [t] * d
    R = np.vstack(resid)

    def test(idx):
        """Terimin zamanla etkileşimi tek yönde: çok sütunlu terimler doğrusal öngörüsüne indirgenmeden, tüm sütunlarıyla."""
        i = np.asarray(idx)
        info = I22[np.ix_(i, i)] - I12[i] @ np.linalg.solve(I11, I12[:, i])
        chi = float(U1[i] @ np.linalg.solve(info, U1[i]))
        return chi, len(i), float(stats.chi2.sf(chi, len(i)))
    # Artık grafiği terim başına tek eğridir: çok sütunlu terim kendi doğrusal öngörüsüne indirgenir (R'daki gibi)
    A, center = np.zeros((k, len(groups))), np.ones(len(groups))
    for j, g_ in enumerate(groups):
        A[list(g_), j] = 1 if len(g_) == 1 else fit.coef[list(g_)]
        if len(g_) == 1:
            center[j] = fit.coef[g_[0]]
    scaled = center + len(R) * (R @ A) @ np.linalg.inv(A.T @ I11 @ A)
    return [test(idx) for idx in groups], test(range(k)), np.array(times), scaled


def concordance(time, event, score) -> float:
    """Harrell C: yüksek skor erken olay demektir. Eşit skor 0,5 sayılır."""
    good = ties = pairs = 0.0
    for i in np.flatnonzero(event):
        later = (time > time[i]) | ((time == time[i]) & (event == 0))
        s = score[later]
        pairs += len(s)
        good += (score[i] > s).sum()
        ties += (score[i] == s).sum()
    return (good + ties / 2) / pairs if pairs else math.nan


def c_statistic(y, score) -> float:
    """İkili sonuçta AUC, sıralı sonuçta Harrell C (rms'teki C; Dxy = 2(C - 0,5))."""
    good = ties = pairs = 0.0
    for a, b in combinations(np.unique(y), 2):
        lo, hi = score[y == a], score[y == b]
        d = np.sign(hi[:, None] - lo[None, :])
        good, ties, pairs = good + (d > 0).sum(), ties + (d == 0).sum(), pairs + d.size
    return (good + ties / 2) / pairs


def gvif(fit: Fit, groups: Sequence[Sequence[int]]) -> List[float]:
    """car::vif: her terim için GVIF^(1/(2 sd)) karesi (tek sütunda klasik VIF)."""
    sd = np.sqrt(np.diag(fit.cov))
    R = fit.cov / np.outer(sd, sd)
    det, out = np.linalg.det(R), []
    for g in groups:
        rest = [i for i in range(len(R)) if i not in g]
        value = np.linalg.det(R[np.ix_(g, g)]) * (np.linalg.det(R[np.ix_(rest, rest)]) if rest else 1) / det
        out.append(value ** (1 / len(g)))
    return out


def nagelkerke(fit: Fit) -> float:
    return (1 - math.exp(2 / fit.n * (fit.ll0 - fit.ll))) / (1 - math.exp(2 / fit.n * fit.ll0))


# ---- kısıtlı kübik spline ----

KNOTS = {3: (.10, .50, .90), 4: (.05, .35, .65, .95), 5: (.05, .275, .50, .725, .95)}


def spline_knots(x: np.ndarray, k: int) -> np.ndarray:
    """Harrell'in önerdiği düğümler (Hmisc::rcspline.eval varsayılanı): 100'den az gözlemde uçlar 5. en küçük ve en büyük değer."""
    t = np.quantile(x, KNOTS[k])
    if 10 <= len(x) < 100:
        t[0], t[-1] = np.sort(x)[[4, -5]]
    if len(np.unique(t)) < k:
        raise ModelError("knots")
    return t


def spline(x: np.ndarray, t: np.ndarray) -> np.ndarray:
    """rms::rcs tabanı: doğrusal sütun + (düğüm - 2) kübik sütun."""
    p = lambda u: np.clip(u, 0, None) ** 3            # noqa: E731
    a, b, scale = t[-2], t[-1], (t[-1] - t[0]) ** 2
    cols = [x] + [(p(x - k) - p(x - a) * (b - k) / (b - a) + p(x - b) * (a - k) / (b - a)) / scale for k in t[:-2]]
    return np.column_stack(cols)


# ---- Kaplan-Meier ----

def km(time: np.ndarray, event: np.ndarray) -> dict:
    """survfit (conf.type = "log")."""
    t = np.unique(time)
    d = np.array([event[time == u].sum() for u in t], float)
    risk = np.array([(time >= u).sum() for u in t], float)
    s = np.cumprod(1 - d / risk)
    with np.errstate(divide="ignore", invalid="ignore"):
        se = np.sqrt(np.cumsum(np.where(risk > d, d / (risk * (risk - d)), np.inf)))
        q = stats.norm.ppf(0.975)
        low, high = s * np.exp(-q * se), np.minimum(1, s * np.exp(q * se))
    low, high = np.where(s > 0, low, np.nan), np.where(s > 0, high, np.nan)
    return {"time": t, "events": d, "risk": risk, "surv": s, "low": low, "high": high}


def km_at(curve: dict, when: float):
    i = np.searchsorted(curve["time"], when, side="right") - 1
    return (1.0, 1.0, 1.0) if i < 0 else tuple(float(curve[k][i]) for k in ("surv", "low", "high"))


def km_median(curve: dict, p: float = 0.5):
    def first(v):
        ok = np.flatnonzero(np.where(np.isnan(v), np.inf, v) <= p + 1e-12)
        if not len(ok):
            return math.nan
        i = ok[0]
        if abs(v[i] - p) < 1e-12:                    # eğri tam 0,5'te düzse R iki ucun ortasını alır
            nxt = np.flatnonzero(v < p - 1e-12)
            if len(nxt):
                return (curve["time"][i] + curve["time"][nxt[0]]) / 2
        return float(curve["time"][i])
    return first(curve["surv"]), first(curve["low"]), first(curve["high"])


def logrank(time, event, group, scores=None):
    """survdiff: ki-kare, sd, p. scores verilirse sıralı gruplar için eğilim testi (sd = 1)."""
    levels = np.unique(group)
    k = len(levels)
    O, E, V = np.zeros(k), np.zeros(k), np.zeros((k, k))
    for u in np.unique(time[event == 1]):
        at = time >= u
        n_g = np.array([(at & (group == g)).sum() for g in levels], float)
        d_g = np.array([((time == u) & (event == 1) & (group == g)).sum() for g in levels], float)
        n, d = n_g.sum(), d_g.sum()
        O, E = O + d_g, E + d * n_g / n
        if n > 1:
            V += d * (n - d) / (n - 1) * (np.diag(n_g / n) - np.outer(n_g, n_g) / n ** 2)
    if scores is not None:
        w = np.asarray(scores, float)
        var = float(w @ V @ w)
        chi = float((w @ (O - E)) ** 2 / var) if var > 0 else math.nan
        return chi, 1, float(stats.chi2.sf(chi, 1))
    keep = E > 0
    k = int(keep.sum())
    if k < 2:
        return math.nan, 0, math.nan
    diff, v = (O - E)[keep][:-1], V[np.ix_(keep, keep)][:-1, :-1]
    chi = float(diff @ np.linalg.solve(v, diff))
    return chi, k - 1, float(stats.chi2.sf(chi, k - 1))


# ---- ROC ----

def roc_curve(y: np.ndarray, x: np.ndarray):
    """x yüksekse olay lehine. Eşikler komşu değerlerin ortasıdır (pROC gibi). Dönen: eşik, duyarlılık, özgüllük."""
    u = np.unique(x)
    cut = np.concatenate([[-np.inf], (u[:-1] + u[1:]) / 2, [np.inf]])
    pos, neg = np.sort(x[y == 1]), np.sort(x[y == 0])
    sens = 1 - np.searchsorted(pos, cut, side="left") / len(pos)
    spec = np.searchsorted(neg, cut, side="left") / len(neg)
    return cut, sens, spec


def delong(y: np.ndarray, scores: Sequence[np.ndarray]):
    """AUC'ler ve ortak kovaryansları (DeLong 1988)."""
    V10, V01, aucs = [], [], []
    for x in scores:
        a, b = x[y == 1], x[y == 0]
        M = (np.sign(a[:, None] - b[None, :]) + 1) / 2
        aucs.append(M.mean())
        V10.append(M.mean(axis=1))
        V01.append(M.mean(axis=0))
    m, n = len(V10[0]), len(V01[0])
    S = np.atleast_2d(np.cov(np.array(V10))) / m + np.atleast_2d(np.cov(np.array(V01))) / n
    return np.array(aucs), S


def delong_test(aucs, S, i: int, j: int):
    var = S[i, i] + S[j, j] - 2 * S[i, j]
    if var <= 1e-15:
        return math.nan, math.nan
    z = (aucs[i] - aucs[j]) / math.sqrt(var)
    return float(z), float(2 * stats.norm.sf(abs(z)))


def exact_ci(k: int, n: int):
    """Clopper-Pearson (binom.test)."""
    if not n:
        return math.nan, math.nan
    low = stats.beta.ppf(0.025, k, n - k + 1) if k else 0.0
    high = stats.beta.ppf(0.975, k + 1, n - k) if k < n else 1.0
    return float(low), float(high)
