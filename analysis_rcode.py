"""Ekrandaki analizin R karşılığı ve yapay zekâ asistanına yapıştırılacak metin.

Kod, dışa aktarma paketindeki dosyalarla (dataset_raw.csv, load_data.R) çalışır. Hasta değeri içermez: yalnızca değişken
adları, seçenekler, düğüm yerleri ve ekrandaki özet tablolar yazılır. tests/scripts/scenario_rcode.py kodun biçimini denetler.
"""
import re
from typing import List

import export_service
import visit_service
from analysis_data import LOGS, options, Pick, QUANTILES
from analysis_engine import Report
from analysis_request import Request
from analysis_text import SUP

_r = export_service._r_str


def _q(text) -> str:
    return f'"{_r(text)}"'


def _num(x: float) -> str:
    return f"{x:.10g}"


def _vec(items) -> str:
    return "c(" + ", ".join(items) + ")"


class Script:
    def __init__(self, r: Request, rep: Report):
        self.r, self.rep, self.w = r, rep, r.w
        study = r.study
        self.columns = export_service.wide_names(study.project, study.plan)
        self.taken = set(self.columns.values()) | {"df", "d", "fit", "dd"}
        self.names, self.lines, self.packages, self.dictionary = {}, [], [], []

    # ---- değişkenler ----

    def free(self, text: str) -> str:
        base = text if re.fullmatch(r"[a-z][a-z0-9_]*", text) else visit_service.suggest_code(text) or "yeni"
        base = f"x_{base}" if base[0].isdigit() else base
        name, n = base, 2
        while name in self.taken:
            name, n = f"{base}_{n}", n + 1
        self.taken.add(name)
        return name

    def add(self, *lines: str):
        self.lines += lines

    def use(self, *packages: str):
        self.packages += [p for p in packages if p not in self.packages]

    def note(self, name: str, text: str):
        self.dictionary.append((name, text))

    def base(self, p: Pick) -> str:
        """Dönüşümsüz değişkenin df içindeki adı; türetilmişse önce onu tanımlar."""
        key = (p.var.id, p.visit.id)
        if key in self.names:
            return self.names[key]
        if key in self.columns:
            name = self.columns[key]
            kind = {"numeric": f"sayısal{', ' + p.var.unit if p.var.unit else ''}", "date": "tarih"}.get(
                p.var.var_type, "faktör: " + " / ".join(str(o.get("label")) for o in options(p.var)))
            self.note(name, f"{p.name()} ({kind})")
        else:
            name = self.derive(p)
        self.names[key] = name
        return name

    def derive(self, p: Pick) -> str:
        var, kind, item, sources = self.r.study.derived[p.var.id]
        src = [self.base(s) for s in sources]
        name = self.free(var.label)
        if kind in QUANTILES or kind == "cuts":
            labels = _vec(_q(o["label"]) for o in var.options)
            if kind == "cuts":
                breaks = _vec(["-Inf"] + [str(c).strip().replace(",", ".") for c in item["cuts"]] + ["Inf"])
            else:
                parts = QUANTILES[kind]
                breaks = f"c(-Inf, quantile(df${src[0]}, 1:{parts - 1} / {parts}, na.rm = TRUE), Inf)"
            self.add(f"df${name} <- cut(df${src[0]}, breaks = {breaks}, right = FALSE,", f"  labels = {labels})")
            self.note(name, f"{var.label}: {sources[0].name()} değişkeninden gruplandı ({' / '.join(o['label'] for o in var.options)})")
        elif kind == "merge":
            known = {str(o.get("code")): str(o.get("label")) for o in options(sources[0].var)}
            self.add(f"df${name} <- factor(NA, levels = {_vec(_q(o['label']) for o in var.options)})")
            groups = [g for g in item["groups"] if isinstance(g, dict) and g.get("codes")]
            for g, o in zip(groups, var.options):
                self.add(f"df${name}[df${src[0]} %in% {_vec(_q(known[str(c)]) for c in g['codes'] if str(c) in known)}] <- {_q(o['label'])}")
            self.note(name, f"{var.label}: {sources[0].name()} kategorileri birleştirildi ({' / '.join(o['label'] for o in var.options)})")
        elif kind == "change":
            a, b = src
            self.add(f"df${name} <- " + (f"100 * (df${b} - df${a}) / abs(df${a})" if item.get("method") == "percent" else f"df${b} - df${a}"))
            if item.get("method") == "percent":
                self.add(f"df${name}[!is.finite(df${name})] <- NA")
            self.note(name, f"{var.label}: {sources[0].name()} -> {sources[1].name()} değişimi")
        else:
            a, b = src
            self.add(f"df${name} <- as.numeric(df${b} - df${a})" + (" / 30.4375" if item.get("unit") == "months" else ""), f"df${name}[df${name} < 0] <- NA")
            self.note(name, f"{var.label} ({'ay' if item.get('unit') == 'months' else 'gün'})")
        return name

    def name(self, p: Pick) -> str:
        """Dönüşümüyle birlikte df içindeki ad."""
        src = self.base(p)
        if p.transform == "none":
            return src
        key = (p.var.id, p.visit.id, p.transform, p.cut)
        if key in self.names:
            return self.names[key]
        if p.transform in LOGS:
            name = self.free(f"{p.transform}_{src}")
            self.add(f"df${name} <- {'log' if p.transform == 'ln' else p.transform}(df${src} + 1)")
            self.note(name, p.label())
        else:
            name = self.free(f"{src}_{'grup' if p.transform == 'cut' else p.transform}")
            if p.transform == "cut":
                self.add(f"df${name} <- factor(df${src} >= {_num(p.cut)}, levels = c(FALSE, TRUE), labels = {_vec([_q('<' + _num(p.cut)), _q('>=' + _num(p.cut))])})")
            else:
                parts = QUANTILES[p.transform]
                labels = _vec(_q(("T" if parts == 3 else "Q" if parts == 4 else "M") + str(k + 1)) for k in range(parts))
                self.add(f"df${name} <- cut(df${src}, breaks = c(-Inf, quantile(df${src}, 1:{parts - 1} / {parts}, na.rm = TRUE), Inf), right = FALSE,", f"  labels = {labels})")
            self.note(name, f"{p.name()} gruplandı")
        self.names[key] = name
        return name

    def complete(self, names: List[str]):
        """Complete-case alt küme: d"""
        uniq = list(dict.fromkeys(names))
        self.add("", "# Yalnızca seçilen değişkenleri dolu vakalar", f"d <- droplevels(na.omit(df[{_vec(_q(n) for n in uniq)}]))")

    def event(self, p: Pick, code) -> str:
        """Olay: 0/1 sütunu"""
        from analysis_data import build
        from analysis_models import _choose_event
        src = self.name(p)
        rows = [i for i, x in enumerate(p.raw) if x is not None]
        col = build(p, rows, self.w)
        k = _choose_event(col, code)
        name = self.free("olay")
        if p.transform == "none":
            self.add(f"df${name} <- as.integer(df${src} == {_q(col.levels[k])})")
        else:
            self.add(f"df${name} <- as.integer(as.integer(df${src}) == {k + 1})")
        self.note(name, f"{p.label()} = {col.levels[k]} ise 1, değilse 0")
        return name

    # ---- sekmeler ----

    def table1(self):
        r = self.r
        names = [self.name(p) for p in r.picks]
        g = self.name(r.group) if r.group else None
        self.use("tableone")
        if r.data.get("complete"):
            self.complete(names + ([g] if g else []))
        else:
            self.add("", "d <- df" + (f"[!is.na(df${g}), ]" if g else ""))
        cats = [n for n, p in zip(names, r.picks) if p.makes_groups]
        body = [row[0] for row in self.rep.tables[0].rows] if self.rep.tables else []
        median = self.w("median_iqr")
        nonnormal = [n for n, p in zip(names, r.picks) if not p.makes_groups and (r.data.get("numeric") == "median" or any(b.startswith(p.label()) and median in b for b in body))]
        levels = 0
        if g:
            head = self.rep.tables[0].head if self.rep.tables else []
            levels = sum(" (n = " in h for h in head) - 1
        self.add("", f"degiskenler <- {_vec(_q(n) for n in names)}", "tablo <- CreateTableOne(vars = degiskenler" + (f", strata = {_q(g)}, addOverall = TRUE" if g else "") +
                 f", data = d, factorVars = {_vec(_q(n) for n in cats) if cats else 'NULL'},",
                 f"  argsNormal = list(var.equal = {'FALSE' if levels == 2 else 'TRUE'}), testNonNormal = {'wilcox.test' if levels == 2 else 'kruskal.test'}, argsNonNormal = list(), argsApprox = list(correct = FALSE))",
                 f"print(tablo, nonnormal = {_vec(_q(n) for n in nonnormal) if nonnormal else 'NULL'}, showAllLevels = {'TRUE' if r.data.get('both_levels') else 'FALSE'}, missing = TRUE, quote = FALSE, noSpaces = TRUE)")
        if g:
            self.add("# Beklenen sayı 5'in altındaysa Fisher: print(..., exact = c(\"degisken\"))",
                     "# Post-hoc ve p (trend) için Grup karşılaştırması sekmesinin R kodunu kullanın.")

    def describe(self):
        p = self.r.picks[0]
        x = self.name(p)
        self.complete([x])
        if p.makes_groups:
            self.add("", f"table(d${x}); round(100 * prop.table(table(d${x})), 1)", "", "library(ggplot2)", f"ggplot(d, aes({x})) + geom_bar(fill = \"#377eb8\") + theme_classic()")
        else:
            self.add("", f"summary(d${x}); sd(d${x}); quantile(d${x}, c(.25, .5, .75)); shapiro.test(d${x})", "", "library(ggplot2)",
                     f"ggplot(d, aes({x})) + geom_histogram(bins = 20, fill = \"#377eb8\", colour = \"white\") + theme_classic()")

    def compare(self):
        y, g = self.r.picks[0], self.r.group
        yn, gn = self.name(y), self.name(g)
        self.complete([yn, gn])
        ordered = self.r.ordered or g.has_order
        self.add("", f"k <- nlevels(d${gn}); sira <- as.numeric(d${gn})")
        if not y.makes_groups:
            self.use("car", "ggplot2")
            self.add(f"tapply(d${yn}, d${gn}, function(x) c(n = length(x), ort = mean(x), ss = sd(x), quantile(x, c(.25, .5, .75)), shapiro = if (length(x) >= 3) shapiro.test(x)$p.value else NA))",
                     f"leveneTest({yn} ~ {gn}, data = d)", "if (k == 2) {", f"  print(t.test({yn} ~ {gn}, data = d, var.equal = TRUE))", f"  print(t.test({yn} ~ {gn}, data = d))",
                     f"  print(wilcox.test({yn} ~ {gn}, data = d))", "} else {", f"  m <- aov({yn} ~ {gn}, data = d); print(summary(m)); print(TukeyHSD(m))",
                     f"  print(kruskal.test({yn} ~ {gn}, data = d))", f"  print(pairwise.wilcox.test(d${yn}, d${gn}, p.adjust.method = \"bonferroni\"))", "}")
            if ordered:
                self.add("if (k > 2) {  # eğilim (sıralı gruplar)", f"  print(summary(lm(d${yn} ~ sira))$coefficients)",
                         f"  print(cor.test(sira, d${yn}, method = \"kendall\", exact = FALSE))  # z, Jonckheere-Terpstra ile aynıdır", "}")
            self.add("", f"ggplot(d, aes({gn}, {yn}, fill = {gn})) + geom_violin(alpha = .3) + geom_boxplot(width = .15, fill = \"white\") +", "  theme_classic() + theme(legend.position = \"none\")")
            return
        self.use("ggplot2")
        self.add(f"tablo <- table(d${yn}, d${gn}); tablo; round(100 * prop.table(tablo, 2), 1)", "chisq.test(tablo, correct = FALSE)",
                 "fisher.test(tablo, simulate.p.value = any(dim(tablo) > 2), B = 1e5)", "if (k > 2) {  # ikili karşılaştırmalar",
                 "  ikili <- combn(k, 2, function(i) chisq.test(tablo[, i], correct = FALSE)$p.value)", "  print(p.adjust(ikili, \"bonferroni\"))", "}")
        if ordered:
            self.add("if (k > 2) {  # eğilim (sıralı gruplar)", "  if (nrow(tablo) == 2) print(prop.trend.test(tablo[2, ], colSums(tablo))) else {",
                     f"    M2 <- (nrow(d) - 1) * cor(as.numeric(d${yn}), sira)^2; print(c(linear_by_linear = M2, p = pchisq(M2, 1, lower.tail = FALSE)))", "  }", "}")
        self.add("", f"ggplot(d, aes({gn}, fill = {yn})) + geom_bar(position = \"fill\") + scale_y_continuous(labels = scales::percent) + theme_classic()")

    def paired(self):
        a, b = self.r.picks
        x, y = self.name(a), self.name(b)
        self.complete([x, y])
        if a.makes_groups:
            self.add("", f"duzey <- levels(df${x})", f"tablo <- table(factor(d${x}, duzey), factor(d${y}, duzey)); tablo", "if (nrow(tablo) == 2) {", "  print(mcnemar.test(tablo))",
                     "  print(binom.test(tablo[1, 2], tablo[1, 2] + tablo[2, 1]))  # kesin McNemar", "} else {  # Bowker simetri testi",
                     "  a <- tablo[upper.tri(tablo)]; b <- t(tablo)[upper.tri(tablo)]; dolu <- a + b > 0", "  x2 <- sum((a - b)[dolu]^2 / (a + b)[dolu])",
                     "  print(c(chisq = x2, df = sum(dolu), p = pchisq(x2, sum(dolu), lower.tail = FALSE)))", "}")
        else:
            self.add("", f"fark <- d${y} - d${x}; summary(fark); sd(fark); shapiro.test(fark)", f"t.test(d${y}, d${x}, paired = TRUE)", f"wilcox.test(d${y}, d${x}, paired = TRUE)")

    def correlation(self):
        names = [self.name(p) for p in self.r.picks]
        self.complete(names)
        self.add("", "for (y in c(\"pearson\", \"spearman\", \"kendall\")) { cat(\"\\n\", y, \"\\n\"); print(round(cor(d, method = y), 3)) }",
                 "combn(names(d), 2, function(i) c(i, sapply(c(\"pearson\", \"spearman\", \"kendall\"), function(m) signif(suppressWarnings(cor.test(d[[i[1]]], d[[i[2]]], method = m))$p.value, 3))))")
        if len(names) == 2:
            self.add("", "library(ggplot2)", f"ggplot(d, aes({names[0]}, {names[1]})) + geom_point(alpha = .5) + geom_smooth(method = \"lm\") + theme_classic()")

    def _terms(self, specs, rep_terms=None):
        """Formül parçaları. Düğümler rapordaki sayılarla açıkça yazılır ki sonuç aynı çıksın."""
        parts, setup, names = [], [], []
        for s in specs:
            n = self.name(s.pick)
            names.append(n)
            if s.pick.makes_groups:
                setup.append((n, s.ref))
                parts.append(n)
            elif s.knots:
                self.use("rms")
                parts.append(f"rcs({n}, {_vec(_num(k) for k in self.knots[id(s)])})")
            else:
                unit = self.units[id(s)]
                if unit != 1 and self.kind == "ordinal":      # brant paketi formülde I() kabul etmiyor
                    scaled = self.free(f"{n}_birim")
                    self.scaled.append(f"d${scaled} <- d${n} / {_num(unit)}")
                    parts.append(scaled)
                else:
                    parts.append(n if unit == 1 else f"I({n} / {_num(unit)})")
        return parts, setup, names

    def _model(self, kind: str, y: str, specs, extra: List[str]):
        from analysis_data import build
        from analysis_models import make_term
        r = self.r
        self.kind, self.scaled = kind, []
        rows_all = [i for i in range(r.total) if all(p.raw[i] is not None for p in self.targets)]
        both = [i for i in rows_all if all(s.pick.raw[i] is not None for s in specs)]
        self.knots, self.units, terms = {}, {}, []
        for s in specs:
            rows = [i for i in rows_all if s.pick.raw[i] is not None]
            col = build(s.pick, rows, self.w)
            at = {i: k for k, i in enumerate(rows)}
            t = make_term(s, col, col.values[[at[i] for i in both]], self.w)
            terms.append(t)
            self.knots[id(s)], self.units[id(s)] = t.knots, t.unit
        parts, setup, names = self._terms(specs)
        self.complete(extra + names)
        for n, ref in setup:
            t = terms[names.index(n)]
            self.add(f"d${n} <- relevel(factor(d${n}, ordered = FALSE), ref = {_q(t.levels[t.used[0]])})" if specs[names.index(n)].pick.transform == "none"
                     else f"d${n} <- relevel(d${n}, ref = levels(d${n})[{sorted(t.used).index(t.used[0]) + 1}])")
        self.add(*self.scaled)
        return parts, names, terms

    def models(self):
        r = self.r
        cox = r.mode == "cox"
        if cox:
            self.use("survival")
            t = self.time_name()
            e = self.event(r.outcome, r.data.get("event"))
            left, need, kind = f"Surv({t}, {e})", [t, e], "cox"
            self.targets = [r.time, r.outcome]
        else:
            self.targets = [r.outcome]
            p = r.outcome
            levels = 0 if not p.makes_groups else len({x for x in p.raw if x is not None}) if p.transform == "none" else 2
            if not p.makes_groups:
                kind, left = "gaussian", self.name(p)
            elif p.transform == "cut" or p.transform == "median" or (p.transform == "none" and len(options(p.var)) == 2):
                kind, left = "binomial", self.event(p, r.data.get("event"))
            else:
                kind, left = "ordinal", self.name(p)
                self.use("MASS")
            need = [left]
        parts, names, terms = self._model(kind, left, r.specs, need)
        fit = {"gaussian": lambda f: f"lm({f}, data = d)", "binomial": lambda f: f"glm({f}, family = binomial, data = d)",
               "ordinal": lambda f: f"polr({f}, data = d, Hess = TRUE)", "cox": lambda f: f"coxph({f}, data = d)"}[kind]
        if kind == "ordinal":
            self.add(f"d${left} <- factor(d${left}, ordered = TRUE)")
        full = f"{left} ~ " + " + ".join(parts)
        self.add("", f"fit <- {fit(full)}", "summary(fit)")
        if kind == "gaussian":
            self.add("cbind(beta = coef(fit), confint(fit))")
        elif kind == "binomial":
            self.add("round(exp(cbind(OR = coef(fit), confint.default(fit))), 3)")
        elif kind == "ordinal":
            self.add("round(exp(cbind(OR = coef(fit), confint.default(fit)[names(coef(fit)), , drop = FALSE])), 3)")
        else:
            self.add("round(summary(fit)$conf.int[, c(1, 3, 4), drop = FALSE], 3)", "cox.zph(fit)  # orantılı hazard varsayımı", "plot(cox.zph(fit))")
        self.add("AIC(fit); BIC(fit); logLik(fit)")
        if kind == "ordinal":
            self.add("brant::brant(fit)  # orantılı odds varsayımı" if len(parts) > 1 and all(t.kind != "rcs" for t in terms)
                     else "# Orantılı odds varsayımı (Brant) ekranda hesaplandı; brant paketi bu formülü desteklemiyor.")
        elif len(parts) > 1:
            self.add("car::vif(fit)  # GVIF^(1/(2*Df)) sütununun karesi ekrandaki VIF değeridir")
        if r.data.get("nested"):
            steps = sorted({s.step for s in r.specs})
            self.add("", "# Kademeli modeller ve olabilirlik oranı testi (aynı vakalar)")
            made = []
            for k, step in enumerate(steps, start=1):
                rhs = " + ".join(p for p, s in zip(parts, r.specs) if s.step <= step)
                self.add(f"m{k} <- {fit(f'{left} ~ {rhs}')}")
                made.append(f"m{k}")
            joined = ", ".join(made)
            if kind == "gaussian":
                self.add(*[f"anova({a}, {b})  # kısmi F" for a, b in zip(made, made[1:])], f"lmtest::lrtest({joined})  # LRT")
            else:
                self.add(f"anova({joined}" + (", test = \"LRT\")" if kind == "binomial" else ")"))
            self.add(f"sapply(list({joined}), function(m) c(AIC = AIC(m), BIC = BIC(m)))")
        pair = r.interaction
        if pair:
            a, b = pair
            self.add("", "# Etkileşim", f"fit_x <- {fit(full + f' + {parts[a]}:{parts[b]}')}", "anova(fit, fit_x" + (", test = \"LRT\")" if kind == "binomial" else ")"))
        curve = next((i for i, t in enumerate(terms) if t.kind != "cat"), None)
        if curve is not None and kind != "ordinal":
            self.use("rms", "ggplot2")
            plain = f"{left} ~ " + " + ".join(p if not p.startswith("I(") else n for p, n in zip(parts, names))
            call = {"gaussian": f"ols({plain}, data = d)", "binomial": f"Glm({plain}, family = binomial(), data = d)", "cox": f"cph({plain}, data = d, x = TRUE, y = TRUE)"}[kind]
            scale = {"gaussian": "", "binomial": ", fun = plogis", "cox": ", fun = exp, ref.zero = TRUE"}[kind]
            t = terms[curve]
            self.add("", "# Partial effect grafiği (rms)", "dd <- datadist(d); options(datadist = \"dd\")", f"f <- {call}", "anova(f)  # genel ve non-linear testler",
                     f"summary(f, {names[curve]} = c({_num(t.q1)}, {_num(t.q3)}))  # Q3 ile Q1 karşılaştırması", f"ggplot(Predict(f, {names[curve]}{scale})) + theme_classic()",
                     "plot(anova(f), what = \"chisqminusdf\")  # variable importance")

    def time_name(self) -> str:
        r = self.r
        n = self.name(r.time)
        if r.time_item.get("var") == "d_time":
            return n
        name = self.free("sure_gun")
        self.add(f"df${name} <- df${n} * {_num(r.factor)}", f"df${name}[df${name} < 0] <- NA")
        self.note(name, "Takip süresi (gün)")
        return name

    def km(self):
        r = self.r
        self.use("survival", "survminer")
        t, e = self.time_name(), self.event(r.outcome, r.data.get("event"))
        g = self.name(r.group) if r.group else None
        self.complete([t, e] + ([g] if g else []))
        o = r.data.get("options") if isinstance(r.data.get("options"), dict) else {}
        num = lambda key, default: str(o.get(key) or default).replace(",", ".")      # noqa: E731
        times = [str(x).replace(",", ".") for x in o.get("times") or [] if str(x).strip()]
        self.add("", f"d$ay <- d${t} / 30.4375", f"fit <- survfit(Surv(ay, {e}) ~ {g or 1}, data = d)", "fit  # medyan sağkalım")
        if times:
            self.add(f"summary(fit, times = {_vec(times)}, extend = FALSE)")
        self.add(f"survfit(Surv(ay, 1 - {e}) ~ 1, data = d)  # medyan takip (ters Kaplan-Meier)")
        if g:
            self.add(f"fark <- survdiff(Surv(ay, {e}) ~ {g}, data = d); fark")
            self.add(f"if (nlevels(d${g}) > 2) print(pairwise_survdiff(Surv(ay, {e}) ~ {g}, data = d, p.adjust.method = \"bonferroni\"))")
            if r.ordered or r.group.has_order:
                self.add(f"if (nlevels(d${g}) > 2) {{  # eğilim", "  w <- seq_along(fark$obs); x2 <- sum(w * (fark$obs - fark$exp))^2 / drop(t(w) %*% fark$var %*% w)",
                         "  print(c(chisq = x2, p = pchisq(x2, 1, lower.tail = FALSE)))", "}")
        limit = f", xlim = c(0, {num('xlim', '')})" if o.get("xlim") else ""
        self.add("", f"ggsurvplot(fit, data = d, conf.int = {'TRUE' if o.get('ci', True) else 'FALSE'}, risk.table = {'TRUE' if o.get('risk', True) else 'FALSE'}, pval = {'TRUE' if g else 'FALSE'},",
                 f"  break.time.by = {num('tick', '12')}{limit}, xlab = \"Ay\"" + (", fun = \"event\"" if o.get("inverse") else "") + ")")

    def roc(self):
        r = self.r
        self.use("pROC", "ggplot2")
        e = self.event(r.outcome, r.data.get("event"))
        self.targets = [r.outcome] + r.picks
        marks = [self.name(p) for p in r.picks]
        if r.model_specs:
            parts, names, _ = self._model("binomial", e, r.model_specs, [e] + marks)
            self.add(f"d$model <- fitted(glm({e} ~ {' + '.join(parts)}, family = binomial, data = d))")
            marks.append("model")
        else:
            self.complete([e] + marks)
        self.add("", f"egriler <- lapply(d[{_vec(_q(m) for m in marks)}], function(x) roc(d${e}, x, quiet = TRUE))", "lapply(egriler, ci.auc)",
                 "lapply(egriler, coords, x = \"best\", ret = c(\"threshold\", \"sensitivity\", \"specificity\", \"ppv\", \"npv\"))")
        if len(marks) > 1:
            self.add("combn(names(egriler), 2, function(i) c(i, p = signif(roc.test(egriler[[i[1]]], egriler[[i[2]]], method = \"delong\")$p.value, 3)))")
        self.add("ggroc(egriler, legacy.axes = TRUE) + geom_abline(linetype = 2) + theme_classic()")

    # ---- çıktı ----

    def build(self) -> str:
        fn = {"regression": self.models, "cox": self.models}.get(self.r.mode) or getattr(self, self.r.mode)
        fn()
        packages = [f"library({p})" for p in self.packages]
        head = ["# BKLabs: " + _r(self.rep.title), "# Veri: Vaka Matrisi > Tüm Kilitlileri İndir (.zip). Zip'i bir klasöre açın, bu dosyayı aynı klasöre koyup çalıştırın.",
                "# Eksik paket varsa: install.packages(\"paket_adi\")", "", "source(\"load_data.R\")  # df: vaka başına bir satır, yalnızca kilitli veriler", *packages, "", "# Değişkenler"]
        return "\n".join(head + self.lines) + "\n"


def script(r: Request, rep: Report) -> tuple:
    s = Script(r, rep)
    return s.build(), s


def prompt(code: str, s: Script) -> str:
    """Yapay zekâ asistanı için metin. Özet tablolar girer, tek tek hasta değeri girmez."""
    out = ["Klinik bir araştırmanın verisini R ile analiz ediyorum. Bana bu analizde yardım et.", "",
           "Kurallar:", "- Sana hasta düzeyinde veri vermeyeceğim, isteme. Aşağıda yalnızca değişken listesi, özet sonuçlar ve R kodu var.",
           "- Kod yazarsan aşağıdaki değişken adlarını aynen kullan ve baştan sona çalışan tam betik ver. Veri `df` içinde, complete-case alt küme `d` içinde.",
           "- Sonuçları yorumlarken etki büyüklüğünü ve güven aralığını öne çıkar, nedensellik iddia etme, varsayım sorunlarını söyle.",
           "- Emin olmadığın veya verimden bilemeyeceğin bir şey varsa tahmin etme, bana sor.", "",
           f"Analiz: {s.rep.title}", "Hasta akışı: " + "; ".join(f"{a}: {b}" for a, b in s.rep.flow["rows"]) if s.rep.flow else "", "", "Değişkenler:"]
    out += [f"- {name}: {text}" for name, text in s.dictionary]
    out += ["", "Sonuçlar:"]
    for t in s.rep.tables:
        out += ["", f"[{t.title}]", " | ".join(t.head)]
        out += [("  " if i else "") + " | ".join(c.replace(SUP, " ") for c in row) for row, i in zip(t.rows, t.indent)]
        out += [f"Not: {n}" for n in t.notes]
    out += [f"Uyarı: {x}" for x in s.rep.warnings]
    out += ["", "R kodu:", "```r", code.rstrip(), "```", "", "İsteğim: "]
    return "\n".join(out)
