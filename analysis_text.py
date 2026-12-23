"""Analiz çıktılarının Türkçe ve İngilizce metinleri (tablo başlıkları, test adları, notlar, grafik eksenleri)."""

LANGS = ("tr", "en")
SUP = "\x1e"          # hücre metninde: bundan sonrası üst simge

TEXT = {
    # anahtar: (Türkçe, İngilizce)
    "variable": ("Değişken", "Variable"),
    "overall": ("Toplam", "Overall"),
    "missing": ("Eksik", "Missing"),
    "p": ("p", "p"),
    "n": ("n", "n"),
    "test": ("Test", "Test"),
    "statistic": ("Test istatistiği", "Statistic"),
    "df": ("sd", "df"),
    "group": ("Grup", "Group"),
    "category": ("Kategori", "Category"),
    "measure": ("Ölçü", "Measure"),
    "value": ("Değer", "Value"),
    "mean": ("Ortalama", "Mean"),
    "sd": ("Standart sapma", "Standard deviation"),
    "mean_sd": ("Ortalama ± SS", "Mean ± SD"),
    "median": ("Medyan", "Median"),
    "iqr": ("Q1–Q3", "Q1–Q3"),
    "median_iqr": ("Medyan [Q1–Q3]", "Median [Q1–Q3]"),
    "min_max": ("En küçük – en büyük", "Min – max"),
    "skewness": ("Çarpıklık", "Skewness"),
    "kurtosis": ("Basıklık", "Excess kurtosis"),
    "shapiro": ("Shapiro-Wilk p", "Shapiro-Wilk p"),
    "levene": ("Levene (varyans eşitliği) p", "Levene (equal variances) p"),
    "count_pct": ("n (%)", "n (%)"),
    "frequency": ("Hasta sayısı", "Number of patients"),
    "percent": ("Yüzde (%)", "Percent (%)"),
    "difference": ("Fark", "Difference"),
    "ci": ("%95 GA", "95% CI"),
    "effect": ("Etki büyüklüğü", "Effect size"),
    "comparison": ("Karşılaştırma", "Comparison"),
    "p_adj": ("Düzeltilmiş p", "Adjusted p"),
    "p_raw": ("Ham p", "Raw p"),
    "pair": ("Değişken çifti", "Variable pair"),
    "vs": ("ile", "vs"),
    # başlıklar
    "title_table1": ("Tablo 1. Temel özellikler", "Table 1. Baseline characteristics"),
    "title_describe": ("Tanımlayıcı istatistikler", "Descriptive statistics"),
    "title_compare": ("Grup karşılaştırması", "Group comparison"),
    "title_paired": ("Eşleştirilmiş karşılaştırma", "Paired comparison"),
    "title_correlation": ("Korelasyon", "Correlation"),
    "sub_groups": ("Gruplara göre özet", "Summary by group"),
    "sub_tests": ("Testler", "Tests"),
    "sub_tukey": ("İkili karşılaştırmalar: Tukey HSD", "Pairwise comparisons: Tukey HSD"),
    "sub_mwu": ("İkili karşılaştırmalar: Mann-Whitney (Bonferroni)", "Pairwise comparisons: Mann-Whitney (Bonferroni)"),
    "sub_cross": ("Çapraz tablo", "Cross-tabulation"),
    "sub_measurements": ("Ölçümler", "Measurements"),
    # testler
    "student": ("Student t-testi", "Student's t-test"),
    "welch": ("Welch t-testi", "Welch's t-test"),
    "mwu": ("Mann-Whitney U", "Mann-Whitney U"),
    "anova": ("Tek yönlü ANOVA", "One-way ANOVA"),
    "kruskal": ("Kruskal-Wallis", "Kruskal-Wallis"),
    "chi2": ("Pearson ki-kare", "Pearson chi-square"),
    "fisher": ("Fisher kesin testi", "Fisher's exact test"),
    "fisher_mc": ("Fisher kesin testi (Monte Carlo)", "Fisher's exact test (Monte Carlo)"),
    "paired_t": ("Eşleştirilmiş t-testi", "Paired t-test"),
    "wilcoxon": ("Wilcoxon işaretli sıralar", "Wilcoxon signed-rank"),
    "mcnemar": ("McNemar (süreklilik düzeltmeli)", "McNemar (continuity corrected)"),
    "mcnemar_exact": ("McNemar kesin testi", "Exact McNemar test"),
    "bowker": ("McNemar-Bowker simetri testi", "McNemar-Bowker symmetry test"),
    "pearson": ("Pearson r", "Pearson r"),
    "spearman": ("Spearman ρ", "Spearman ρ"),
    "kendall": ("Kendall τ", "Kendall τ"),
    "parametric": ("Parametrik", "Parametric"),
    "nonparametric": ("Parametrik olmayan", "Non-parametric"),
    "odds_ratio": ("Odds oranı", "Odds ratio"),
    "mean_diff": ("Ortalama farkı", "Mean difference"),
    "median_diff": ("Farkların medyanı", "Median of differences"),
    # hasta akışı
    "flow_total": ("Çalışmadaki vaka", "Patients in study"),
    "flow_unlocked": ("Kilitli olmadığı için çıkarılan", "Excluded: record not locked"),
    "flow_missing": ("Eksik veri nedeniyle çıkarılan", "Excluded: missing data"),
    "flow_n": ("Analize giren", "Analysed"),
    "source": ("Veri: {t}, kilitli kayıtlar", "Data: {t}, locked records"),
    # hatalar (yalnızca Türkçe)
    "error_outcome": ("Sonuç değişkeninde en az 10 dolu ve kilitli vaka gerekir.",) * 2,
    "error_survival": ("Takip süresi ve olay bilgisi dolu, kilitli yeterli vaka yok.",) * 2,
    # notlar
    "note_complete": (
        "Yalnızca seçilen tüm değişkenleri dolu olan vakalar kullanıldı (complete-case).",
        "Complete-case analysis: only patients with data on all selected variables."),
    "note_available": (
        "Her değişken kendi dolu vakalarıyla hesaplandı; n sütunu dolu vaka sayısıdır.",
        "Each variable uses all patients with available data; column n gives the number available."),
    "note_numeric_mean": ("Sayısal değişkenler: ortalama ± standart sapma.", "Continuous variables: mean ± standard deviation."),
    "note_numeric_median": ("Sayısal değişkenler: medyan [Q1–Q3].", "Continuous variables: median [Q1–Q3]."),
    "note_numeric_auto": (
        "Sayısal değişkenler: normal dağılımda ortalama ± standart sapma, değilse medyan [Q1–Q3] (Shapiro-Wilk p < {a}).",
        "Continuous variables: mean ± SD if normally distributed, otherwise median [Q1–Q3] (Shapiro-Wilk p < {a})."),
    "note_categorical": ("Kategorik değişkenler: n (sütun yüzdesi).", "Categorical variables: n (column percent)."),
    "note_log": ("{f}(x + 1) dönüşümü uygulandı.", "{f}(x + 1) transformation applied."),
    "note_quantile": (
        "{v}: grup sınırları ({c}) kilitli ve dolu tüm vakalardan hesaplandı (n = {n}).",
        "{v}: cut points ({c}) derived from all locked patients with data (n = {n})."),
    "note_bins": ("{v} ({s}): {g}.", "{v} ({s}): {g}."),
    "note_bins_n": (
        "Sınırlar kilitli ve dolu tüm vakalardan hesaplandı (n = {n}).",
        "Cut points derived from all locked patients with data (n = {n})."),
    "note_change": ("{v} = {b} − {a}.", "{v} = {b} − {a}."),
    "note_percent": ("{v} = 100 × ({b} − {a}) / {a}.", "{v} = 100 × ({b} − {a}) / {a}."),
    "note_months": ("1 ay = 30,4375 gün.", "1 month = 30.4375 days."),
    "note_negative": ("{v}: {n} vakada bitiş tarihi başlangıçtan önce olduğu için hesaplanmadı.",
                      "{v}: not computed in {n} patients because the end date precedes the start date."),
    "note_same_source": ("Gruplar bu değişkene göre kurulduğu için {v} satırında p verilmedi.",
                         "No p value for {v} because the groups are defined by it."),
    "note_letters": ("{x} p < {a} (post-hoc, düzeltilmiş).", "{x}, p < {a} (post-hoc, adjusted)."),
    "letter": ("{k}: {g} grubuna göre;", "{k}: vs {g};"),
    "note_corrections": ("Post-hoc düzeltme: {t}.", "Post-hoc correction: {t}."),
    "corr_tukey": ("Tukey HSD (ANOVA)", "Tukey HSD (ANOVA)"),
    "corr_mwu": ("Bonferroni düzeltmeli Mann-Whitney (Kruskal-Wallis)", "Bonferroni-adjusted Mann-Whitney (Kruskal-Wallis)"),
    "corr_cat": ("Bonferroni düzeltmeli ki-kare veya Fisher (kategorik)", "Bonferroni-adjusted chi-square or Fisher (categorical)"),
    "note_trend": ("p (trend): {t}.", "p for trend: {t}."),
    "p_trend": ("p (trend)", "p for trend"),
    "trend_linear": ("grup sırasıyla lineer regresyon", "linear regression on group order"),
    "trend_jt": ("Jonckheere-Terpstra", "Jonckheere-Terpstra"),
    "trend_ca": ("Cochran-Armitage", "Cochran-Armitage"),
    "trend_lbl": ("doğrusal eğilim (linear-by-linear)", "linear-by-linear association"),
    "sub_trend": ("Eğilim testleri (sıralı gruplar)", "Trend tests (ordered groups)"),
    "sub_cat": ("İkili karşılaştırmalar: ki-kare veya Fisher (Bonferroni)", "Pairwise comparisons: chi-square or Fisher (Bonferroni)"),
    "unit_days": ("gün", "days"),
    "unit_months": ("ay", "months"),
    "note_or": ("Odds oranı: {e}; {a} / {b}.", "Odds ratio for {e}: {a} vs {b}."),
    "note_or_zero": ("Boş hücre olduğu için her hücreye 0,5 eklendi.", "0.5 was added to each cell because of an empty cell."),
    "note_diff": ("Fark = {a} − {b}.", "Difference = {a} − {b}."),
    "note_pairwise_bonf": ("p değerleri {k} karşılaştırma için Bonferroni ile düzeltildi.", "p values are Bonferroni-adjusted for {k} comparisons."),
    # uyarılar
    "warn_expected": (
        "{t} hücrenin {k} tanesinde beklenen sayı 5'in altında; ki-kare yerine Fisher testine bakın.",
        "Expected count is below 5 in {k} of {t} cells; prefer Fisher's exact test over chi-square."),
    "warn_small_group": ("{g}: 2'den az vaka var, testlere alınmadı.", "{g}: fewer than 2 patients, not included in the tests."),
    "warn_one_group": ("Karşılaştırma için en az iki grupta veri olmalı; test yapılamadı.", "At least two groups with data are needed; no test was performed."),
    "warn_failed": ("{t} hesaplanamadı (veri yetersiz veya tüm değerler aynı).", "{t} could not be computed (too few data or all values identical)."),
    "warn_no_data": ("Bu seçimle analize giren vaka yok.", "No patients available for this selection."),
    "warn_multiple": (
        "Çok sayıda karşılaştırma yapıldı; p değerleri çoklu test için düzeltilmedi.",
        "Many comparisons were made; p values are not adjusted for multiple testing."),
    "warn_same": ("İki ölçüm arasında değişen vaka yok.", "No patient changed between the two measurements."),
    # dönüşüm etiketleri
    "median_low": ("Medyan altı", "Below median"),
    "median_high": ("Medyan ve üstü", "At or above median"),
    "tertile": ("Tertil", "Tertile"),
    "quartile": ("Quartil", "Quartile"),
    # ---- modeller ----
    "title_gaussian": ("Lineer regresyon (GLM, gaussian)", "Linear regression (GLM, gaussian)"),
    "title_binomial": ("Lojistik regresyon (GLM, binomial)", "Logistic regression (GLM, binomial)"),
    "title_ordinal": ("Ordinal regresyon (orantılı odds)", "Ordinal regression (proportional odds)"),
    "title_cox": ("Cox regresyonu", "Cox regression"),
    "title_km": ("Kaplan-Meier", "Kaplan-Meier"),
    "title_roc": ("ROC analizi", "ROC analysis"),
    "univariable": ("Tek değişkenli", "Univariable"),
    "multivariable": ("Çok değişkenli", "Multivariable"),
    "reference": ("referans", "reference"),
    "nonlinear": ("Non-linearite", "Non-linearity"),
    "events": ("Olay", "Events"),
    "n_events": ("n / olay", "n / events"),
    "patients": ("vaka", "patients"),
    "effective_n": ("etkin vaka", "effective patients"),
    "per_unit": ("{x} birim artış", "per {x}-unit increase"),
    "per_sd": ("1 SS artış ({x})", "per 1-SD increase ({x})"),
    "rcs_contrast": ("{b} → {a}", "{b} → {a}"),
    "model_n": ("Model {k}", "Model {k}"),
    "effect_of": ("{v} etkisi", "Effect of {v}"),
    "subgroup": ("Alt grup", "Subgroup"),
    "adj_r2": ("Düzeltilmiş R²", "Adjusted R²"),
    "rmse": ("Artık standart hata", "Residual standard error"),
    "c_index": ("C-indeksi (Harrell)", "C-index (Harrell)"),
    "c_stat": ("C-istatistiği (AUC)", "C-statistic (AUC)"),
    "brier": ("Brier skoru", "Brier score"),
    "nagelkerke": ("Nagelkerke R²", "Nagelkerke R²"),
    "loglik": ("Log-olabilirlik", "Log-likelihood"),
    "f_overall": ("Genel F testi", "Overall F test"),
    "lr_overall": ("Genel olabilirlik oranı testi", "Overall likelihood ratio test"),
    "lrt": ("Olabilirlik oranı (LRT)", "Likelihood ratio (LRT)"),
    "partial_f": ("Kısmi F", "Partial F"),
    "ph_test": ("Orantılı hazard testi", "Proportional hazards test"),
    "po_test": ("Orantılı odds testi (Brant)", "Proportional odds test (Brant)"),
    "overall_test": ("Genel", "Global"),
    "sub_metrics": ("Model metrikleri", "Model metrics"),
    "sub_nested": ("Kademeli modeller", "Nested models"),
    "sub_lrt": ("Modellerin karşılaştırılması", "Model comparison"),
    "sub_checks": ("Varsayımlar ve model kontrolleri", "Assumptions and model checks"),
    "sub_interaction": ("Etkileşim", "Interaction"),
    "importance": ("Wald χ² − sd", "Wald χ² − df"),
    "fitted": ("Tahmini değer", "Fitted value"),
    "std_resid": ("Standartlaştırılmış artık", "Standardized residual"),
    "theoretical": ("Kuramsal kantil", "Theoretical quantile"),
    "predicted": ("Tahmini {y}", "Predicted {y}"),
    "probability": ("Olasılık: {y}", "Probability: {y}"),
    "relative": ("{e}", "{e}"),
    "effect_ref": (" (referans: {x})", " (reference: {x})"),
    "note_uni": ("Tek değişkenli: her değişken kendi dolu vakalarıyla.", "Univariable: each variable uses its own complete cases."),
    "note_multi": ("Çok değişkenli: tüm değişkenleri dolu {n} vaka.", "Multivariable: {n} patients with data on all variables."),
    "note_effect_gaussian": ("β: sonuçtaki ortalama değişim. GA: güven aralığı.", "β: mean change in the outcome. CI: confidence interval."),
    "note_effect_binomial": ("OR: odds oranı. GA: güven aralığı.", "OR: odds ratio. CI: confidence interval."),
    "note_effect_ordinal": ("OR: bir üst kategoride olma odds oranı (orantılı odds). GA: güven aralığı.", "OR: odds ratio for being in a higher category (proportional odds). CI: confidence interval."),
    "note_effect_cox": ("HR: hazard oranı; eşit zamanlarda Efron yöntemi. GA: güven aralığı.", "HR: hazard ratio; Efron method for ties. CI: confidence interval."),
    "note_order": ("Sıra: {x}.", "Order: {x}."),
    "note_rcs": ("Eğri (RCS) terimlerinde etki Q3 ile Q1 karşılaştırmasıdır; p tüm terimin testidir.", "For restricted cubic splines the effect compares Q3 with Q1; p tests the whole term."),
    "note_knots": ("{v}: {k} düğümlü RCS, düğümler {x}.", "{v}: restricted cubic spline with {k} knots at {x}."),
    "note_nested": ("Tüm modeller aynı {n} vakayla kuruldu.", "All models were fitted to the same {n} patients."),
    "note_metrics": ("AIC ve BIC'te küçük değer daha iyidir.", "Lower AIC and BIC indicate better fit."),
    "note_lrt": ("p, eklenen değişkenlerin modele birlikte katkısını test eder.", "p tests the joint contribution of the added variables."),
    "note_interaction": ("Etkileşim testi: {t}, p {p}.", "Interaction test: {t}, p {p}."),
    "note_interaction_model": ("Etkiler, etkileşim terimi eklenmiş ayrı bir modelden hesaplandı; modeldeki öteki değişkenlere göre ayarlıdır.", "Effects come from a separate model including the interaction term, adjusted for the other variables."),
    "note_vif": ("VIF ≥ 5 değişkenlerin birbirini büyük ölçüde açıkladığını gösterir. Birden çok katsayılı değişkende GVIF^(1/sd) verilir.", "VIF ≥ 5 suggests strong collinearity. Terms with several coefficients show GVIF^(1/df)."),
    "note_ph": ("Schoenfeld artıklarına dayalı test (cox.zph). p < 0,05 etkinin zamanla değiştiğini düşündürür.", "Test based on Schoenfeld residuals (cox.zph). p < 0.05 suggests an effect that changes over time."),
    "note_po": ("p < 0,05 etkinin kategoriler arasında aynı olmadığını düşündürür.", "p < 0.05 suggests the effect differs across category cut points."),
    "note_negative_time": ("{n} vakada süre negatif olduğu için analize alınmadı.", "{n} patients with negative follow-up time were excluded."),
    "warn_uni": ("{v}: tek değişkenli model hesaplanamadı.", "{v}: the univariable model could not be fitted."),
    "warn_epv": ("Katsayı başına {x} {what} düşüyor (önerilen en az 10); sonuçlar kararsız olabilir. Değişken sayısını azaltmayı düşünün.",
                 "Only {x} {what} per coefficient (at least 10 recommended); estimates may be unstable. Consider fewer variables."),
    "warn_vif": ("Yüksek VIF: {v}. Bu değişkenler birbirini büyük ölçüde açıklıyor.", "High VIF: {v}. These variables largely explain each other."),
    "warn_wide": ("{v}: güven aralığı aşırı geniş; bir grupta çok az olay olabilir.", "{v}: extremely wide confidence interval; one group may have too few events."),
    "warn_ph": ("Orantılı hazard varsayımı sağlanmıyor olabilir: {v}. Schoenfeld grafiğine bakın.", "Proportional hazards may not hold for: {v}. See the Schoenfeld plot."),
    "warn_po": ("Orantılı odds varsayımı sağlanmıyor olabilir (Brant testi).", "The proportional odds assumption may not hold (Brant test)."),
    "warn_po_failed": ("Orantılı odds testi hesaplanamadı (bazı kategorilerde az vaka).", "The proportional odds test could not be computed (few patients in some categories)."),
    # ---- Kaplan-Meier ----
    "months": ("Süre (ay)", "Time (months)"),
    "survival": ("Olaysız sağkalım", "Event-free survival"),
    "cumulative": ("Kümülatif olay oranı", "Cumulative event rate"),
    "at_risk": ("Risk altındaki hasta", "Number at risk"),
    "median_survival": ("Medyan sağkalım, ay", "Median survival, months"),
    "survival_at": ("{x}. ay", "{x} months"),
    "not_reached": ("ulaşılmadı", "not reached"),
    "logrank_trend": ("Log-rank (eğilim)", "Log-rank (trend)"),
    "sub_km": ("Sağkalım özeti", "Survival summary"),
    "sub_logrank": ("İkili karşılaştırmalar: log-rank (Bonferroni)", "Pairwise comparisons: log-rank (Bonferroni)"),
    "note_km": ("Kaplan-Meier; güven aralıkları log dönüşümüyle. 1 ay = 30,4375 gün.", "Kaplan-Meier; confidence intervals on the log scale. 1 month = 30.4375 days."),
    "note_follow": ("Medyan takip süresi (ters Kaplan-Meier): {x} ay (%95 GA {ci}).", "Median follow-up (reverse Kaplan-Meier): {x} months (95% CI {ci})."),
    "note_xlim": ("Grafik {x}. ayda kesildi; tüm hesaplar takip süresinin tamamıyla yapıldı.", "The plot is truncated at {x} months; all calculations use the full follow-up."),
    "note_late_group": ("Gruplar {v} verisine göre: yalnızca o kontrole ulaşan hastalar vardır, eğri o tarihe kadar düz görünür.",
                        "Groups are based on {v} data: only patients who reached that visit are included, so the curve is flat until then."),
    # ---- ROC ----
    "marker": ("Belirteç", "Marker"),
    "threshold": ("Eşik", "Threshold"),
    "sensitivity": ("Duyarlılık, %", "Sensitivity, %"),
    "specificity": ("Özgüllük, %", "Specificity, %"),
    "sensitivity_axis": ("Duyarlılık", "Sensitivity"),
    "one_minus_spec": ("1 − Özgüllük", "1 − Specificity"),
    "own_threshold": ("sizin eşiğiniz", "user-defined"),
    "auc_diff": ("AUC farkı", "AUC difference"),
    "model_curve": ("Lojistik model", "Logistic model"),
    "sub_threshold": ("Eşik değerleri", "Thresholds"),
    "sub_delong": ("AUC karşılaştırması (DeLong)", "AUC comparison (DeLong)"),
    "note_auc": ("Olay: {a}, olaysız: {b}. Güven aralığı DeLong yöntemiyle; p, AUC = 0,5 varsayımına karşıdır.", "Events: {a}, non-events: {b}. DeLong confidence interval; p tests AUC = 0.5."),
    "note_direction": ("{v}: düşük değer olay lehinedir.", "{v}: lower values indicate the event."),
    "note_threshold": ("Youden: duyarlılık + özgüllüğün en yüksek olduğu eşik. Parantez içi: %95 kesin GA.", "Youden: threshold maximising sensitivity + specificity. In brackets: exact 95% CI."),
    "note_optimism": ("Eşik aynı veriden bulunduğu için iyimserdir; başka bir hasta grubunda doğrulanmalıdır.", "Thresholds derived from the same data are optimistic and need external validation."),
    "note_model_curve": ("Lojistik model: {v}. AUC, modelin kurulduğu vakalarda hesaplandığı için iyimserdir.", "Logistic model: {v}. Its AUC is optimistic because it is evaluated on the same patients."),
    "note_model_delong": ("Modelin içindeki bir belirteçle karşılaştırmada DeLong testi yaklaşık bir sonuçtur; kademeli modelde LRT kullanın.",
                          "When a marker is part of the model the DeLong test is approximate; prefer the likelihood ratio test of nested models."),
    "report_generated": ("BKLabs ile {d} tarihinde oluşturuldu.", "Generated with BKLabs on {d}."),
}


# Kendi verim (own_data.py): dosyada kilit ve çalışma yoktur
OWN = {
    "flow_total": ("Dosyadaki hasta", "Patients in file"),
    "note_quantile": (
        "{v}: grup sınırları ({c}) dolu tüm vakalardan hesaplandı (n = {n}).",
        "{v}: cut points ({c}) derived from all patients with data (n = {n})."),
    "note_bins_n": (
        "Sınırlar dolu tüm vakalardan hesaplandı (n = {n}).",
        "Cut points derived from all patients with data (n = {n})."),
    "source": ("Veri: {t}", "Data: {t}"),
    "error_outcome": ("Sonuç değişkeninde en az 10 dolu vaka gerekir.",) * 2,
    "error_survival": ("Takip süresi ve olay bilgisi dolu yeterli vaka yok.",) * 2,
}


class Words:
    """w('key') -> seçili dildeki metin. Sayı biçimi de dile göredir (1,25 / 1.25)."""

    def __init__(self, lang: str, own: bool = False):
        self.own = own
        self.lang = lang if lang in LANGS else "tr"
        self._i = LANGS.index(self.lang)

    def __call__(self, key: str, **kw) -> str:
        text = (self.own and OWN.get(key) or TEXT[key])[self._i]
        return text.format(**kw) if kw else text

    def num(self, value, digits: int = 2) -> str:
        if value is None or value != value or value in (float("inf"), float("-inf")):
            return "—"
        text = f"{float(value):.{digits}f}"
        if float(text) == 0:
            text = text.lstrip("-")
        return self._sep(text.replace("-", "−"))

    def plain(self, value: float) -> str:
        """Kullanıcının yazdığı sayı: gereksiz sıfır yok (5, 0,5)."""
        return self._sep(f"{float(value):.6g}".replace("-", "−"))

    def p(self, value) -> str:
        if value is None or value != value:
            return "—"
        return self._sep("<0.001" if value < 0.001 else f"{value:.3f}")

    def level(self, alpha: float) -> str:
        return self._sep(f"{alpha:g}")

    def pct(self, part: int, total: int) -> str:
        return self.num(100 * part / total, 1) if total else "—"

    def count(self, part: int, total: int) -> str:
        return f"{part} ({self.pct(part, total)})"

    def interval(self, low, high, digits: int = 2) -> str:
        """Güven aralığı: Türkçede ondalık virgül olduğu için ayraç noktalı virgüldür."""
        return f"{self.num(low, digits)}{'; ' if self.lang == 'tr' else ', '}{self.num(high, digits)}"

    def span(self, low, high, digits: int = 2) -> str:
        dash = " – " if min(low, high) < 0 else "–"
        return f"{self.num(low, digits)}{dash}{self.num(high, digits)}"

    def sup(self, text: str, marks: str) -> str:
        """Üst simge: ekran, Word ve Excel SUP işaretinden sonrasını üst simge yazar."""
        return f"{text}{SUP}{marks}" if marks else text

    def _sep(self, text: str) -> str:
        return text.replace(".", ",") if self.lang == "tr" else text
