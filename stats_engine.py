import math
from itertools import combinations
import numpy as np
import pandas as pd
from scipy import stats


def fmt_p(p):
    """p-değerini akademik formata çevirir: < 0.001 veya 0.042"""
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "—"
    if p < 0.001:
        return "< 0.001"
    return f"{p:.3f}"


def fmt_num(val, digits=2):
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return "—"
    return f"{float(val):.{digits}f}"


def _skew_se(n):
    if n < 3:
        return None
    return math.sqrt((6 * n * (n - 1)) / ((n - 2) * (n + 1) * (n + 3)))


def _kurt_se(n):
    if n < 4:
        return None
    se_s = _skew_se(n)
    return math.sqrt((4 * (n ** 2 - 1) * (se_s ** 2)) / ((n - 3) * (n + 5)))


def compute_descriptives(series: pd.Series):
    """Tek bir nümerik seri için 14 metrikli Jamovi tarzı tanımlayıcı özet."""
    s_num = pd.to_numeric(series, errors="coerce")
    total_len = len(s_num)
    missing = int(s_num.isna().sum())
    clean = s_num.dropna()
    n = len(clean)

    result = {
        "N": n,
        "Missing": missing,
        "Mean": "—",
        "Median": "—",
        "SD": "—",
        "IQR": "—",
        "Min": "—",
        "Max": "—",
        "Skewness": "—",
        "Skewness SE": "—",
        "Kurtosis": "—",
        "Kurtosis SE": "—",
        "Shapiro-Wilk W": "—",
        "Shapiro-Wilk p": "—",
    }

    if n == 0:
        return result

    arr = clean.to_numpy(dtype=float)
    q1, q3 = np.percentile(arr, [25, 75])

    result["Mean"] = fmt_num(np.mean(arr))
    result["Median"] = fmt_num(np.median(arr))
    result["SD"] = fmt_num(np.std(arr, ddof=1)) if n > 1 else "—"
    result["IQR"] = fmt_num(q3 - q1)
    result["Min"] = fmt_num(np.min(arr))
    result["Max"] = fmt_num(np.max(arr))

    if n >= 3:
        result["Skewness"] = fmt_num(stats.skew(arr, bias=False))
        result["Skewness SE"] = fmt_num(_skew_se(n))
    if n >= 4:
        result["Kurtosis"] = fmt_num(stats.kurtosis(arr, bias=False))
        result["Kurtosis SE"] = fmt_num(_kurt_se(n))
    if 3 <= n <= 5000:
        # Sabit değerlerde shapiro uyarı verebilir
        if np.ptp(arr) == 0:
            result["Shapiro-Wilk W"] = "—"
            result["Shapiro-Wilk p"] = "—"
        else:
            w_stat, p_val = stats.shapiro(arr)
            result["Shapiro-Wilk W"] = fmt_num(w_stat, 3)
            result["Shapiro-Wilk p"] = fmt_p(p_val)

    return result


def analyze_univariate_numeric(series: pd.Series, label: str, unit: str = ""):
    desc = compute_descriptives(series)
    clean_vals = pd.to_numeric(series, errors="coerce").dropna().tolist()
    return {
        "mode": "univariate",
        "var_type": "numeric",
        "label": label,
        "unit": unit,
        "descriptives": desc,
        "values": clean_vals,
    }


def analyze_univariate_categorical(series: pd.Series, label: str, exclude_missing: bool = False):
    total_n = len(series)
    s_clean = series.copy().replace(["", "None", "nan"], np.nan)
    missing_count = int(s_clean.isna().sum())

    if exclude_missing:
        counts = s_clean.dropna().value_counts()
        denom = int(counts.sum()) or 1
    else:
        counts = s_clean.fillna("Eksik (Missing)").value_counts()
        denom = total_n or 1

    rows = []
    for cat, cnt in counts.items():
        pct = (int(cnt) / denom) * 100.0
        rows.append({
            "category": str(cat),
            "n": int(cnt),
            "pct": round(pct, 1),
            "label_text": f"n={int(cnt)} (%{pct:.1f})",
        })

    return {
        "mode": "univariate",
        "var_type": "categorical",
        "label": label,
        "total_n": total_n,
        "missing": missing_count,
        "exclude_missing": exclude_missing,
        "rows": rows,
    }


def analyze_group_comparison(df: pd.DataFrame, group_col: str, target_col: str,
                             target_type: str, group_label: str, target_label: str, target_unit: str = ""):
    work = df[[group_col, target_col]].copy()
    work[group_col] = work[group_col].replace(["", "None", "nan"], np.nan)
    work = work.dropna(subset=[group_col])

    if target_type == "numeric":
        work[target_col] = pd.to_numeric(work[target_col], errors="coerce")
        groups_dict = {}
        descriptives_by_group = {}
        raw_by_group = {}

        for grp_name, sub in work.groupby(group_col, sort=True):
            grp_str = str(grp_name)
            vals = sub[target_col].dropna().to_numpy(dtype=float)
            descriptives_by_group[grp_str] = compute_descriptives(sub[target_col])
            raw_by_group[grp_str] = vals.tolist()
            if len(vals) > 0:
                groups_dict[grp_str] = vals

        group_names = list(groups_dict.keys())
        k = len(group_names)
        tests = []
        posthoc_tukey = []
        posthoc_bonf = []

        if k == 2:
            a, b = groups_dict[group_names[0]], groups_dict[group_names[1]]
            if len(a) >= 2 and len(b) >= 2:
                st_stat, st_p = stats.ttest_ind(a, b, equal_var=True)
                tests.append({"name": "Student t-testi", "stat": fmt_num(st_stat, 3), "p": fmt_p(st_p), "type": "Parametrik"})
                w_stat, w_p = stats.ttest_ind(a, b, equal_var=False)
                tests.append({"name": "Welch t-testi", "stat": fmt_num(w_stat, 3), "p": fmt_p(w_p), "type": "Parametrik (Eşit Olmayan Varyans)"})
            if len(a) >= 1 and len(b) >= 1:
                u_stat, u_p = stats.mannwhitneyu(a, b, alternative="two-sided")
                tests.append({"name": "Mann-Whitney U", "stat": fmt_num(u_stat, 2), "p": fmt_p(u_p), "type": "Non-parametrik"})

        elif k >= 3:
            samples = [groups_dict[g] for g in group_names]
            if all(len(s) >= 2 for s in samples):
                f_stat, f_p = stats.f_oneway(*samples)
                tests.append({"name": "One-way ANOVA", "stat": fmt_num(f_stat, 3), "p": fmt_p(f_p), "type": "Parametrik"})
                # Otomatik Tukey HSD
                if f_p < 0.05:
                    tukey_res = stats.tukey_hsd(*samples)
                    for i, j in combinations(range(k), 2):
                        p_ij = float(tukey_res.pvalue[i, j])
                        diff_ij = float(np.mean(samples[i]) - np.mean(samples[j]))
                        posthoc_tukey.append({
                            "pair": f"{group_names[i]} vs {group_names[j]}",
                            "diff": fmt_num(diff_ij, 2),
                            "p": fmt_p(p_ij),
                            "sig": p_ij < 0.05,
                        })

            if all(len(s) >= 1 for s in samples):
                kw_stat, kw_p = stats.kruskal(*samples)
                tests.append({"name": "Kruskal-Wallis", "stat": fmt_num(kw_stat, 3), "p": fmt_p(kw_p), "type": "Non-parametrik"})
                # Otomatik Bonferroni düzeltmeli ikili Mann-Whitney U
                if kw_p < 0.05:
                    n_pairs = k * (k - 1) / 2
                    for i, j in combinations(range(k), 2):
                        u_stat, u_p = stats.mannwhitneyu(samples[i], samples[j], alternative="two-sided")
                        p_adj = min(1.0, float(u_p) * n_pairs)
                        posthoc_bonf.append({
                            "pair": f"{group_names[i]} vs {group_names[j]}",
                            "u": fmt_num(u_stat, 1),
                            "p_raw": fmt_p(u_p),
                            "p_adj": fmt_p(p_adj),
                            "sig": p_adj < 0.05,
                        })

        return {
            "mode": "group",
            "target_type": "numeric",
            "group_label": group_label,
            "target_label": target_label,
            "target_unit": target_unit,
            "groups": group_names,
            "descriptives": descriptives_by_group,
            "raw_by_group": raw_by_group,
            "tests": tests,
            "posthoc_tukey": posthoc_tukey,
            "posthoc_bonf": posthoc_bonf,
        }

    else:
        # Kategorik x Kategorik -> Ki-kare + (2x2 ise) Fisher Exact
        work[target_col] = work[target_col].replace(["", "None", "nan"], np.nan)
        work = work.dropna(subset=[target_col])
        ct = pd.crosstab(work[group_col].astype(str), work[target_col].astype(str))

        tests = []
        warning = None
        if ct.shape[0] >= 2 and ct.shape[1] >= 2:
            # correction=False: scipy 2x2'de varsayılan olarak Yates düzeltmesi uygular
            chi2, p_chi, dof, expected = stats.chi2_contingency(ct, correction=False)
            low = int((expected < 5).sum())
            if low:
                warning = f"{expected.size} hücrenin {low} tanesinde beklenen frekans 5'in altında; Pearson ki-kare güvenilir olmayabilir."
                if ct.shape == (2, 2):
                    warning += " Fisher's Exact testini tercih edin."
            tests.append({"name": f"Pearson Ki-kare (df={dof})", "stat": fmt_num(chi2, 3), "p": fmt_p(p_chi), "type": "Asimptotik"})
            if ct.shape == (2, 2):
                odds, p_fisher = stats.fisher_exact(ct.to_numpy())
                tests.append({"name": "Fisher's Exact Testi", "stat": f"OR={fmt_num(odds, 2)}", "p": fmt_p(p_fisher), "type": "Exact (2×2)"})

        groups = ct.index.tolist()
        categories = ct.columns.tolist()
        matrix = {g: {c: int(ct.loc[g, c]) for c in categories} for g in groups}

        return {
            "mode": "group",
            "target_type": "categorical",
            "group_label": group_label,
            "target_label": target_label,
            "groups": groups,
            "categories": categories,
            "matrix": matrix,
            "tests": tests,
            "warning": warning,
        }


def analyze_correlation_matrix(df: pd.DataFrame, col_meta: list):
    """
    col_meta: [{"col": "v_1", "label": "Yaş"}, ...]
    Pairwise eksik veri yönetimiyle Pearson, Spearman ve Kendall matrisleri.
    """
    cols = [m["col"] for m in col_meta]
    labels = [m["label"] for m in col_meta]
    k = len(cols)
    num_df = df[cols].apply(pd.to_numeric, errors="coerce")

    pearson_r = np.full((k, k), np.nan)
    pearson_p = np.zeros((k, k))
    spearman_r = np.full((k, k), np.nan)
    spearman_p = np.zeros((k, k))
    kendall_r = np.full((k, k), np.nan)
    kendall_p = np.zeros((k, k))
    n_matrix = np.zeros((k, k), dtype=int)
    pairs = []

    for i in range(k):
        n_matrix[i, i] = int(num_df[cols[i]].dropna().shape[0])
        if n_matrix[i, i] >= 3 and num_df[cols[i]].nunique() > 1:
            pearson_r[i, i] = spearman_r[i, i] = kendall_r[i, i] = 1.0
        for j in range(i + 1, k):
            sub = num_df[[cols[i], cols[j]]].dropna()
            n_ij = len(sub)
            n_matrix[i, j] = n_matrix[j, i] = n_ij

            if n_ij >= 3 and sub[cols[i]].nunique() > 1 and sub[cols[j]].nunique() > 1:
                pr, pp = stats.pearsonr(sub[cols[i]], sub[cols[j]])
                sr, sp = stats.spearmanr(sub[cols[i]], sub[cols[j]])
                kr, kp = stats.kendalltau(sub[cols[i]], sub[cols[j]])
            else:
                pr = pp = sr = sp = kr = kp = np.nan

            pearson_r[i, j] = pearson_r[j, i] = float(pr)
            pearson_p[i, j] = pearson_p[j, i] = float(pp) if not np.isnan(pp) else 1.0
            spearman_r[i, j] = spearman_r[j, i] = float(sr)
            spearman_p[i, j] = spearman_p[j, i] = float(sp) if not np.isnan(sp) else 1.0
            kendall_r[i, j] = kendall_r[j, i] = float(kr)
            kendall_p[i, j] = kendall_p[j, i] = float(kp) if not np.isnan(kp) else 1.0

            pairs.append({
                "var1": labels[i],
                "var2": labels[j],
                "n": n_ij,
                "pearson_r": fmt_num(pr, 3),
                "pearson_p": fmt_p(pp),
                "spearman_r": fmt_num(sr, 3),
                "spearman_p": fmt_p(sp),
                "kendall_tau": fmt_num(kr, 3),
                "kendall_p": fmt_p(kp),
            })

    def to_json_matrix(m):
        # Hesaplanamayan hücreler 0 değil null olarak döner
        return [[None if np.isnan(x) else round(float(x), 3) for x in row] for row in m]

    return {
        "mode": "correlation",
        "labels": labels,
        "pearson_r": to_json_matrix(pearson_r),
        "spearman_r": to_json_matrix(spearman_r),
        "kendall_r": to_json_matrix(kendall_r),
        "pairs": pairs,
        "raw_data": {
    labels[i]: [None if pd.isna(x) else float(x) for x in pd.to_numeric(df[cols[i]], errors="coerce")]
    for i in range(k)
},
    }
