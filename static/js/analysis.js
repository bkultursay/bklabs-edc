/* Analiz sayfası: seçim paneli, sonuç tabloları ve grafikler.
   Hesap sunucuda yapılır (analysis_engine.py). Sunucudan gelen metinler yalnızca textContent ile basılır. */
/** S: { base, space, visits, variables, examples } ve yalnızca Kendi verim'de own: true, pack: isteğe dosyanın sütunlarını ekler (own-data.js) */
function startAnalysis(S) {
    'use strict';
    var panel = document.getElementById('an-panel'), out = document.getElementById('an-out');
    var VARS = {}, VISITS = { 0: '' };
    S.variables.forEach(function (v) { VARS[v.id] = v; });
    S.visits.forEach(function (v) { VISITS[v.id] = v.name; });

    // Türetilen değişkenler yalnızca bu sayfada durur; tanımları her istekle sunucuya gider (analysis_data.Study)
    var derived = [], serial = 0;
    function all() { return S.variables.concat(derived.map(function (d) { return VARS[d.id]; })); }
    function sourcesOf(d) { return [d.source, d.first, d.second].filter(Boolean).map(function (p) { return p.var; }); }
    /** Verilen değişkenlerin gerektirdiği tanımlar (türetilenden türetilenler dahil), sırayla. */
    function needed(ids) {
        var want = {}, grown = true;
        ids.forEach(function (i) { want[i] = 1; });
        while (grown) {
            grown = false;
            derived.forEach(function (d) { if (want[d.id]) sourcesOf(d).forEach(function (i) { if (!want[i]) { want[i] = 1; grown = true; } }); });
        }
        return derived.filter(function (d) { return want[d.id]; });
    }

    var LOG = [['log10', 'log10(x + 1)'], ['ln', 'ln(x + 1)'], ['log2', 'log2(x + 1)']];
    var GROUP = [['cut', 'Değere göre ikiye böl'], ['median', 'Medyandan böl'], ['tertile', 'Tertil (3 grup)'], ['quartile', 'Quartil (4 grup)']];
    var CUT = [GROUP[0]], NONE = [['none', 'Dönüşüm yok']];
    var PALETTE = ['#377eb8', '#d9722e', '#4b9b6e', '#8a6bb8', '#b39324', '#5a6472', '#c2577f', '#2f9aa0'];

    var SUP = '\x1e';            // hücre metninde bundan sonrası üst simgedir (analysis_text.SUP)

    // ---- küçük yardımcılar ----
    function h(tag, attrs) {
        var e = document.createElement(tag), i, kids = Array.prototype.slice.call(arguments, 2);
        for (var k in attrs || {}) {
            if (k === 'class') e.className = attrs[k];
            else if (k.slice(0, 2) === 'on') e.addEventListener(k.slice(2), attrs[k]);
            else if (attrs[k] === true) e.setAttribute(k, '');
            else if (attrs[k] !== false && attrs[k] != null) e.setAttribute(k, attrs[k]);
        }
        for (i = 0; i < kids.length; i++) if (kids[i] != null) e.append(kids[i]);
        return e;
    }
    var uid = 0;
    function select(options, value, onchange, attrs) {
        var s = h('select', attrs);
        options.forEach(function (o) { s.append(h('option', { value: o[0], selected: String(o[0]) === String(value) }, o[1])); });
        s.addEventListener('change', function () { onchange(s.value); });
        return s;
    }
    function reason(v) {
        return v.type === 'date' ? 'tarih' : v.type === 'text' ? 'metin' : null;
    }

    // ---- seçimler: { var, visit, transform, cut } ----
    function pick(v, transform, visit) {
        return { var: v.id, visit: visit || v.visits[0], transform: v.type === 'numeric' ? transform || 'none' : 'none', cut: '' };
    }
    function firstVar(test) { return S.variables.filter(function (v) { return !reason(v) && test(v); })[0]; }
    var isNum = function (v) { return v.type === 'numeric'; }, isCat = function (v) { return v.type === 'single_choice'; };
    var twice = firstVar(function (v) { return isNum(v) && v.visits.length > 1; }) || firstVar(function (v) { return v.visits.length > 1; });
    function initial(v, transform) { return v ? pick(v, transform) : null; }
    var state = {
        mode: 'table1', lang: 'tr',
        table1: { vars: {}, order: [], group: null, ordered: false, complete: false, numeric: 'auto', both: false },
        describe: { a: initial(firstVar(isNum) || firstVar(isCat)) },
        compare: { a: initial(firstVar(isNum) || firstVar(isCat)), group: initial(firstVar(isCat) || firstVar(isNum), 'median'), ordered: false },
        paired: { a: initial(twice), b: twice ? pick(twice, 'none', twice.visits[1]) : null },
        correlation: { vars: {} },
        regression: model({ outcome: initial(firstVar(isNum) || firstVar(isCat)), event: '' }),
        cox: model({}),
        km: { group: null, ordered: false, tick: '12', xlim: '', times: '12; 24', show: { ci: true, risk: true, cens: true, inverse: false } },
        roc: { outcome: initial(firstVar(binary)), event: '', vars: {}, order: [], model: { vars: {}, order: [], open: false } }
    };
    function binary(v) { return isCat(v) && v.options.length === 2; }
    function model(more) { return Object.assign({ vars: {}, order: [], nested: false, inter: null }, more); }
    // Takip süresi ve olay, Cox ile Kaplan-Meier sekmelerinde ortaktır
    var surv = { time: { kind: 'dates', first: null, second: null, source: null, unit: 'days' }, outcome: initial(S.own && firstVar(function (v) { return binary(v) && /ölüm|ölen|eksitus|exitus|mortalite|olay|sonlan|nüks|death|died|event/i.test(v.label); }) || firstVar(binary)), event: '' };
    (function () {
        var dates = S.variables.filter(function (v) { return v.type === 'date'; });
        if (dates.length > 1) {
            var last = dates[dates.length - 1];
            surv.time.first = { var: dates[0].id, visit: dates[0].visits[0] };
            surv.time.second = { var: last.id, visit: last.visits[last.visits.length - 1] };
        } else surv.time.kind = 'variable';
    })();

    /** Bir değişkenin zaman noktası, dönüşüm ve bölme değeri kontrolleri. */
    function extras(p, transforms, change) {
        var v = VARS[p.var], box = h('div', { class: 'an-extra' });
        if (v.visits.length > 1) {
            box.append(select(v.visits.map(function (i) { return [i, VISITS[i]]; }), p.visit, function (x) { p.visit = +x; change(); }, { 'aria-label': v.label + ': zaman noktası' }));
        }
        if (isNum(v) && transforms) {
            box.append(select(transforms, p.transform, function (x) { p.transform = x; change(true); }, { 'aria-label': v.label + ': dönüşüm', class: v.visits.length > 1 ? '' : 'wide' }));
            if (p.transform === 'cut') {
                var input = h('input', { type: 'text', inputmode: 'decimal', class: 'wide', placeholder: 'Bölme değeri, ör. 1,5', value: p.cut, 'aria-label': v.label + ': bölme değeri',
                    oninput: function () { p.cut = input.value; change(); } });
                box.append(input);
                box.append(h('div', { class: 'an-hint wide' }, 'Bu değer ve üstü ikinci gruptur.'));
            }
        }
        return box.childNodes.length ? box : null;
    }

    /** Tek değişken seçici. opts: label, get, set, none (boş seçenek metni), transforms, groups */
    function slot(opts) {
        var p = opts.get(), id = 'an-' + (++uid), wrap = h('div'), sel = h('select', { id: id });
        if (opts.none) sel.append(h('option', { value: '' }, opts.none));
        var groups = {};
        all().forEach(function (v) {
            if (!groups[v.section]) { groups[v.section] = h('optgroup', { label: v.section }); sel.append(groups[v.section]); }
            var why = reason(v);
            groups[v.section].append(h('option', { value: v.id, disabled: !!why }, v.label + (why ? ' (' + why + ', analiz edilemez)' : '')));
        });
        sel.value = p ? p.var : '';
        sel.addEventListener('change', function () { opts.set(sel.value ? pick(VARS[sel.value], opts.groups ? 'median' : 'none') : null); draw(); });
        wrap.append(h('label', { class: 'an-label', for: id }, opts.label), sel);
        if (p) wrap.append(extras(p, opts.transforms, function (redraw) { if (opts.after) opts.after(); changed(); if (redraw) draw(); }) || '');
        return wrap;
    }

    /** Çoklu seçim listesi. */
    function checklist(t, allowed, transforms, title, more) {
        var chosen = t.vars;
        function mark(v, on) {
            chosen[v.id] = on ? chosen[v.id] || pick(v) : null;
            if (t.order) { t.order = t.order.filter(function (i) { return i !== v.id; }).concat(on ? [v.id] : []); }
        }
        var search = h('input', { type: 'search', placeholder: 'Değişken ara', 'aria-label': 'Değişken ara' }), list = h('div', { class: 'an-list' }), section = '';
        all().forEach(function (v) {
            if (v.section !== section) { section = v.section; list.append(h('div', { class: 'an-sec' }, section)); }
            var why = reason(v) || allowed(v), p = chosen[v.id], row = h('div', { class: 'an-row' + (why ? ' off' : ''), 'data-text': (v.label + ' ' + v.section).toLocaleLowerCase('tr') });
            var box = h('input', { type: 'checkbox', disabled: !!why, onchange: function () { mark(v, box.checked); changed(); draw(); } });
            box.checked = !!p;
            row.append(h('label', {}, box, h('span', {}, v.label + (why ? ' (' + why + ')' : ''))));
            if (p) row.append(extras(p, transforms, function (redraw) { changed(); if (redraw) draw(); }) || '', more ? more(p, v) : '');
            list.append(row);
        });
        search.addEventListener('input', function () {
            var q = search.value.trim().toLocaleLowerCase('tr');
            list.querySelectorAll('.an-row').forEach(function (r) { r.hidden = q && r.dataset.text.indexOf(q) < 0; });
        });
        function every(on) {
            all().forEach(function (v) { if (!reason(v) && !allowed(v) && !!chosen[v.id] !== on) mark(v, on); });
            changed(); draw();
        }
        var count = Object.keys(chosen).filter(function (k) { return chosen[k]; }).length;
        return h('div', {}, h('span', { class: 'an-label' }, title + (count ? ' (' + count + ' seçili)' : '')), search,
            h('div', { class: 'an-links' }, h('button', { type: 'button', onclick: function () { every(true); } }, 'Tümünü seç'), h('button', { type: 'button', onclick: function () { every(false); } }, 'Temizle')), list);
    }
    function none() { return null; }

    /** Gruplamanın altındaki kontroller: sıralı mı, yeni gruplama türet. */
    function groupExtras(t) {
        var box = h('div', { class: 'an-tight' }), v = t.group && VARS[t.group.var];
        if (v && isCat(v) && !v.ordered && v.options.length > 2) {
            var c = h('input', { type: 'checkbox', onchange: function () { t.ordered = c.checked; changed(); } });
            c.checked = t.ordered;
            box.append(h('label', { class: 'an-check' }, c, h('span', {}, 'Gruplar sıralı: p (trend) hesapla')));
        }
        box.append(h('button', { type: 'button', class: 'an-link', onclick: function () { openDerive(null, function (d) { t.group = pick(VARS[d.id], 'median'); t.ordered = false; if (t.vars) t.vars[d.id] = null; }); } }, 'Yeni gruplama türet'));
        return box;
    }
    function rowOrder(t) {
        var ids = t.order.filter(function (i) { return t.vars[i]; });
        if (ids.length < 2) return null;
        var list = h('ol', { class: 'an-order' });
        ids.forEach(function (id, i) {
            function move(step) { return function () { ids.splice(i, 1); ids.splice(i + step, 0, id); t.order = ids; t.open = true; changed(); draw(); }; }
            var name = VARS[id].label;
            list.append(h('li', {}, h('span', {}, name),
                h('button', { type: 'button', disabled: i === 0, 'aria-label': name + ': yukarı taşı', onclick: move(-1) }, '↑'),
                h('button', { type: 'button', disabled: i === ids.length - 1, 'aria-label': name + ': aşağı taşı', onclick: move(1) }, '↓')));
        });
        var box = h('details', { open: !!t.open, ontoggle: function () { t.open = box.open; } }, h('summary', { class: 'an-label' }, 'Satır sırası'), list);
        return box;
    }

    // ---- sekmelerin panelleri ----
    var PANELS = {
        table1: function (t) {
            return [
                checklist(t, function (v) { return t.group && t.group.var === v.id && isCat(v) && v.visits.length === 1 ? 'grup değişkeni' : null; }, NONE.concat(LOG, GROUP), 'Tablodaki değişkenler'),
                rowOrder(t),
                slot({ label: 'Gruplara ayır (isteğe bağlı)', none: 'Gruplama yok', get: function () { return t.group; }, transforms: GROUP, groups: true,
                    set: function (p) { t.group = p; t.ordered = false; if (p && isCat(VARS[p.var]) && VARS[p.var].visits.length === 1) { t.vars[p.var] = null; t.order = t.order.filter(function (i) { return i !== p.var; }); } changed(); } }),
                groupExtras(t),
                h('div', {}, h('label', { class: 'an-label', for: 'an-numeric' }, 'Sayısal değişkenlerin gösterimi'),
                    select([['auto', 'Dağılıma göre otomatik'], ['mean', 'Ortalama ± standart sapma'], ['median', 'Medyan [Q1–Q3]']], t.numeric, function (x) { t.numeric = x; changed(); }, { id: 'an-numeric' })),
                h('div', {}, h('label', { class: 'an-label', for: 'an-complete' }, 'Eksik veri'),
                    select([['', 'Her değişken kendi dolu vakalarıyla'], ['1', 'Yalnızca tüm değişkenleri dolu vakalar']], t.complete ? '1' : '', function (x) { t.complete = !!x; changed(); }, { id: 'an-complete' })),
                h('div', {}, h('label', { class: 'an-label', for: 'an-both' }, 'İki seçenekli değişkenler'),
                    select([['', 'Tek satır (ör. Kadın, n (%))'], ['1', 'İki seçenek ayrı satırda']], t.both ? '1' : '', function (x) { t.both = !!x; changed(); }, { id: 'an-both' }))
            ];
        },
        describe: function (t) {
            return [slot({ label: 'Değişken', get: function () { return t.a; }, set: function (p) { t.a = p; changed(); }, transforms: NONE.concat(LOG, GROUP) })];
        },
        compare: function (t) {
            return [
                slot({ label: 'Sonuç değişkeni', get: function () { return t.a; }, set: function (p) { t.a = p; changed(); }, transforms: NONE.concat(LOG, GROUP) }),
                slot({ label: 'Grup değişkeni', get: function () { return t.group; }, set: function (p) { t.group = p; t.ordered = false; changed(); }, transforms: GROUP, groups: true }),
                groupExtras(t),
                h('p', { class: 'an-hint' }, 'Testler seçiminize göre belirlenir: sayısal sonuçta iki grup için t-testi ve Mann-Whitney, daha fazla grup için ANOVA ve Kruskal-Wallis; kategorik sonuçta ki-kare ve Fisher.')
            ];
        },
        paired: function (t) {
            function mirror() { if (t.a && t.b) { t.b.transform = isNum(VARS[t.b.var]) ? t.a.transform : 'none'; t.b.cut = t.a.cut; } }
            return [
                slot({ label: 'İlk ölçüm', get: function () { return t.a; }, transforms: NONE.concat(LOG, CUT), after: mirror,
                    set: function (p) { t.a = p; var v = VARS[p.var]; if (v.visits.length > 1) t.b = pick(v, 'none', v.visits[1]); mirror(); changed(); } }),
                slot({ label: 'İkinci ölçüm', get: function () { return t.b; }, set: function (p) { t.b = p; mirror(); changed(); } }),
                h('p', { class: 'an-hint' }, 'Aynı hastanın iki ölçümü karşılaştırılır. Dönüşüm iki ölçüme de uygulanır.')
            ];
        },
        correlation: function (t) {
            return [checklist(t, function (v) { return isNum(v) ? null : 'sayısal değil'; }, NONE.concat(LOG), 'Sayısal değişkenler'),
                h('p', { class: 'an-hint' }, 'İki değişken seçerseniz saçılım grafiği çizilir.')];
        },
        regression: function (t) {
            var o = t.outcome && VARS[t.outcome.var], levels = o ? levelsOf(t.outcome) : [];
            var kind = !o ? '' : !levels.length ? 'Sayısal sonuç: lineer regresyon (GLM, gaussian), β.' : levels.length === 2 ? 'İki seçenekli sonuç: lojistik regresyon (GLM, binomial), OR.' : 'Sıralı sonuç: ordinal regresyon (orantılı odds), OR. Seçeneklerin sırası formdaki sıradır.';
            return [
                slot({ label: 'Sonuç değişkeni', get: function () { return t.outcome; }, set: function (p) { t.outcome = p; t.event = ''; changed(); }, transforms: NONE.concat(LOG, GROUP) }),
                eventPick(t, t.outcome),
                h('p', { class: 'an-hint an-tight-top' }, kind)
            ].concat(modelPanel(t, t.outcome));
        },
        cox: function (t) { return survivalPanel().concat(modelPanel(t, surv.outcome)); },
        km: function (t) {
            return survivalPanel().concat([
                slot({ label: 'Gruplara ayır (isteğe bağlı)', none: 'Gruplama yok', get: function () { return t.group; }, set: function (p) { t.group = p; t.ordered = false; changed(); }, transforms: GROUP, groups: true }),
                groupExtras(t),
                h('div', { class: 'an-extra' }, text('Eksen aralığı (ay)', t, 'tick', '12'), text('Eksen sonu (ay)', t, 'xlim', 'tümü')),
                text('Sağkalım yüzdesi verilecek aylar', t, 'times', 'ör. 12; 24'),
                h('p', { class: 'an-hint' }, 'Eksen sonu yalnızca grafiği keser; hesaplar tüm takip süresiyle yapılır.')
            ]);
        },
        roc: function (t) {
            var m = t.model;
            var box = h('details', { open: m.open, ontoggle: function () { m.open = box.open; } }, h('summary', { class: 'an-label' }, 'Lojistik modelin ROC eğrisini ekle'),
                checklist(m, function (v) { return same(v, t.outcome); }, NONE.concat(LOG, GROUP), 'Modeldeki değişkenler', termExtras(m)));
            return [
                slot({ label: 'Sonuç (iki seçenekli)', get: function () { return t.outcome; }, set: function (p) { t.outcome = p; t.event = ''; changed(); }, transforms: CUT.concat(GROUP[1]), groups: true }),
                eventPick(t, t.outcome),
                checklist(t, function (v) { return isNum(v) ? same(v, t.outcome) : 'sayısal değil'; }, null, 'Belirteçler', function (p, v) {
                    return h('div', { class: 'an-extra' }, input(p, 'cut_off', { placeholder: 'Kendi eşiğim (isteğe bağlı)', 'aria-label': v.label + ': kendi eşik değeriniz', class: 'wide' }));
                }),
                box
            ];
        }
    };

    // ---- regresyon, Cox, Kaplan-Meier: ortak parçalar ----
    function input(obj, key, attrs) {
        var e = h('input', Object.assign({ type: 'text', inputmode: 'decimal', value: obj[key] || '', oninput: function () { obj[key] = e.value; changed(); } }, attrs));
        return e;
    }
    function text(label, obj, key, hint) { var id = 'an-' + (++uid); return h('div', {}, h('label', { class: 'an-label', for: id }, label), input(obj, key, { id: id, placeholder: hint, inputmode: 'text' })); }
    function same(v, p) { return p && p.var === v.id && v.visits.length === 1 ? 'sonuç değişkeni' : null; }
    /** Seçimin grupları: tek seçimde seçenekler, bölünmüş sayısalda grup adları. Sayısalda boş. */
    function levelsOf(p) {
        var v = VARS[p.var];
        if (isCat(v)) return v.options.map(function (o) { return o[1]; });
        return { cut: ['<' + (p.cut || 'değer'), '≥' + (p.cut || 'değer')], median: ['Medyan altı', 'Medyan ve üstü'], tertile: ['T1', 'T2', 'T3'], quartile: ['Q1', 'Q2', 'Q3', 'Q4'] }[p.transform] || [];
    }
    function eventPick(t, p) {
        var levels = p ? levelsOf(p) : [], id = 'an-' + (++uid);
        if (levels.length !== 2) return null;
        if (t.event === '') t.event = String(Math.max(0, /^(yok|hayır|no|0)$/i.test(levels[1]) ? 0 : 1));
        return h('div', {}, h('label', { class: 'an-label', for: id }, 'Olay sayılan seçenek'), select(levels.map(function (l, i) { return [i, l]; }), t.event, function (x) { t.event = x; changed(); }, { id: id }));
    }
    function dateSelect(label, key) {
        var list = measures('date'), p = surv.time[key], id = 'an-' + (++uid);
        return h('div', {}, h('label', { class: 'an-label', for: id }, label), select([['', 'Seçin']].concat(list), p ? p.var + '|' + p.visit : '', function (x) {
            var a = x.split('|'); surv.time[key] = x ? { var: VARS[a[0]].id, visit: +a[1] } : null; changed();
        }, { id: id }));
    }
    function survivalPanel() {
        var t = surv.time, id = 'an-' + (++uid);
        var parts = [h('div', {}, h('label', { class: 'an-label', for: id }, 'Takip süresi'), select([['dates', 'İki tarih arasındaki süre'], ['variable', 'Hazır süre değişkeni']], t.kind, function (x) { t.kind = x; changed(); draw(); }, { id: id }))];
        if (t.kind === 'dates') parts.push(dateSelect('Başlangıç (kayıt) tarihi', 'first'), dateSelect('Son görülme tarihi', 'second'));
        else {
            var list = measures('numeric'), uid1 = 'an-' + (++uid), uid2 = 'an-' + (++uid);
            parts.push(h('div', {}, h('label', { class: 'an-label', for: uid1 }, 'Süre değişkeni'), select([['', 'Seçin']].concat(list), t.source ? t.source.var + '|' + t.source.visit : '', function (x) {
                var a = x.split('|'); t.source = x ? { var: VARS[a[0]].id, visit: +a[1] } : null; changed(); }, { id: uid1 })),
                h('div', {}, h('label', { class: 'an-label', for: uid2 }, 'Sürenin birimi'), select([['days', 'Gün'], ['months', 'Ay'], ['years', 'Yıl']], t.unit, function (x) { t.unit = x; changed(); }, { id: uid2 })));
        }
        parts.push(slot({ label: 'Olay değişkeni', get: function () { return surv.outcome; }, set: function (p) { surv.outcome = p; surv.event = ''; changed(); }, transforms: CUT, groups: true }), eventPick(surv, surv.outcome));
        return parts;
    }
    /** Modeldeki bir değişkenin ayarları: eğri, etki birimi veya referans; kademeli modelde adımı. */
    function termExtras(t) {
        return function (p, v) {
            var levels = levelsOf(p), box = h('div', { class: 'an-extra' });
            function put(options, key, label, redraw, cls) { box.append(select(options, p[key] || options[0][0], function (x) { p[key] = x; changed(); if (redraw) draw(); }, { 'aria-label': v.label + ': ' + label, class: cls || '' })); }
            if (levels.length) {
                if (+p.ref >= levels.length) p.ref = '0';
                put(levels.map(function (l, i) { return [String(i), 'Referans: ' + l]; }), 'ref', 'referans grup', false, 'wide');
            } else {
                put([['linear', 'Doğrusal'], ['rcs3', 'Eğri (RCS), 3 düğüm'], ['rcs4', 'Eğri (RCS), 4 düğüm'], ['rcs5', 'Eğri (RCS), 5 düğüm']], 'form', 'ilişkinin biçimi', true, p.form && p.form !== 'linear' ? 'wide' : '');
                if (!p.form || p.form === 'linear') put([['1', '1 birim artış'], ['sd', '1 SS artış'], ['custom', 'Başka birim']], 'unit', 'etki birimi', true);
                if ((!p.form || p.form === 'linear') && p.unit === 'custom') box.append(input(p, 'unit_value', { placeholder: 'Kaç birimlik artış? ör. 10', 'aria-label': v.label + ': kaç birimlik artış', class: 'wide' }));
            }
            if (t.nested) put([['1', 'Model 1’den itibaren'], ['2', 'Model 2’de eklenir'], ['3', 'Model 3’te eklenir'], ['4', 'Model 4’te eklenir']], 'step', 'eklendiği model', false, 'wide');
            return box;
        };
    }
    function check(label, on, change) {
        var c = h('input', { type: 'checkbox', onchange: function () { change(c.checked); } });
        c.checked = on;
        return h('label', { class: 'an-check' }, c, h('span', {}, label));
    }
    function modelPanel(t, outcome) {
        var ids = t.order.filter(function (i) { return t.vars[i]; }), inter = null;
        if (t.inter && t.inter.some(function (i) { return ids.indexOf(i) < 0; })) t.inter = null;
        if (ids.length > 1) {
            var names = ids.map(function (i) { return [i, VARS[i].label]; });
            var pickOne = function (k, label) { return select(names, t.inter[k], function (x) { var i = VARS[x].id; if (t.inter[1 - k] === i) t.inter[1 - k] = t.inter[k]; t.inter[k] = i; changed(); draw(); }, { 'aria-label': label }); };
            inter = h('div', { class: 'an-tight' }, check('Etkileşim (interaction) incele', !!t.inter, function (on) { t.inter = on ? [ids[0], ids[1]] : null; changed(); draw(); }),
                t.inter ? h('div', {}, h('span', { class: 'an-hint' }, 'Etkisi incelenen'), pickOne(0, 'Etkisi incelenen değişken'), h('span', { class: 'an-hint' }, 'Hangi alt gruplarda?'), pickOne(1, 'Alt grupları oluşturan değişken')) : null);
        }
        return [
            checklist(t, function (v) { return same(v, outcome); }, NONE.concat(LOG, GROUP), 'Açıklayıcı değişkenler', termExtras(t)),
            rowOrder(t),
            h('div', { class: 'an-tight' }, check('Kademeli modeller (Model 1, 2, 3…)', t.nested, function (on) { t.nested = on; changed(); draw(); }),
                t.nested ? h('p', { class: 'an-hint' }, 'Her değişkenin hangi modelde ekleneceğini yukarıdaki listeden seçin. Modeller LRT ile karşılaştırılır.') : null),
            inter
        ];
    }

    // ---- değişken türetme ----
    var KINDS = [['tertile', 'Tertil (3 grup)'], ['median', 'Medyan (2 grup)'], ['quartile', 'Quartil (4 grup)'], ['cuts', 'Kendi sınır değerlerim'], ['merge', 'Kategorileri birleştir'],
        ['change', 'İki ölçüm arasındaki değişim'], ['interval', 'İki tarih arasındaki süre']];
    var SIZE = { median: 2, tertile: 3, quartile: 4 }, SUFFIX = { tertile: 'tertil', median: 'medyan', quartile: 'quartil', cuts: 'grup', merge: 'grup' };

    function derivedList() {
        var box = h('div', { class: 'an-derived' }, h('button', { type: 'button', class: 'an-btn', onclick: function () { openDerive(null); } }, 'Değişken türet'));
        derived.forEach(function (d) {
            box.append(h('div', { class: 'an-chip' }, h('span', {}, d.name),
                h('button', { type: 'button', class: 'an-link', 'aria-label': d.name + ': düzenle', onclick: function () { openDerive(d); } }, 'Düzenle'),
                h('button', { type: 'button', class: 'an-link', 'aria-label': d.name + ': sil', onclick: function () { removeDerived(d); } }, 'Sil')));
        });
        return box;
    }
    function removeDerived(d) {
        var user = derived.filter(function (x) { return sourcesOf(x).indexOf(d.id) >= 0; })[0];
        if (user) { alert('“' + d.name + '” silinemez: “' + user.name + '” ondan türetildi.'); return; }
        derived = derived.filter(function (x) { return x !== d; });
        delete VARS[d.id];
        forget(d.id, true);
        changed(); draw();
    }
    /** Silinen veya tipi değişen değişkeni seçimlerden çıkarır. */
    function forget(id, gone) {
        surv.time.source = surv.time.source && surv.time.source.var === id ? null : surv.time.source;
        [state.table1, state.describe, state.compare, state.paired, state.correlation, state.regression, state.cox, state.km, state.roc, state.roc.model, surv].forEach(function (t) {
            var m = t === state.correlation || t === state.roc ? 'numeric' : t === state.table1 || t === state.km ? 'optional' : '';
            if (t.vars && t.vars[id]) { t.vars[id] = gone || (m === 'numeric' && !isNum(VARS[id])) ? null : pick(VARS[id]); }
            ['a', 'b', 'group', 'outcome'].forEach(function (k) {
                if (t[k] && t[k].var === id) t[k] = !gone ? pick(VARS[id], k === 'group' ? 'median' : 'none') : k === 'group' && m === 'optional' ? null : initial(firstVar(isNum) || firstVar(isCat), k === 'group' ? 'median' : 'none');
                if (k === 'outcome' && t[k]) t.event = '';
            });
        });
    }
    /** Bir tipteki tüm ölçümler: "LVEF, 3. ay" gibi. */
    function measures(type, except) {
        var list = [];
        all().forEach(function (v) {
            if (v.type !== type || v.id === except) return;
            v.visits.forEach(function (i) { list.push([v.id + '|' + i, v.label + (v.visits.length > 1 ? ', ' + VISITS[i] : '')]); });
        });
        return list;
    }

    function openDerive(edit, done) {
        var id = edit ? edit.id : 'd' + (++serial);
        var d = edit ? JSON.parse(JSON.stringify(edit)) : { id: id, name: '', kind: 'tertile', labels: [] }, named = !!edit, timer, turnNo = 0;
        d.labels = d.labels || [];
        var body = h('div', { class: 'an-dlg-body' }), info = h('div', { class: 'an-dlg-info', 'aria-live': 'polite' }), name = h('input', { type: 'text', id: 'an-d-name', maxlength: 80, value: d.name });
        var save = h('button', { type: 'submit', class: 'an-run btn-primary' }, edit ? 'Kaydet' : 'Ekle');
        name.addEventListener('input', function () { named = true; d.name = name.value; });
        var kind = select(KINDS, d.kind, function (k) { d.kind = k; d.labels = []; d.groups = null; rebuild(); }, { id: 'an-d-kind' });
        var form = h('form', { class: 'an-panel an-dlg' }, h('h3', { class: 'an-title' }, edit ? 'Türetilen değişkeni düzenle' : 'Değişken türet'),
            h('p', { class: 'an-hint' }, 'Yalnızca bu sayfada kullanılır, kaydedilmez. Sayfa yenilenince silinir.'),
            field('Tür', kind), body, field('Yeni değişkenin adı', name), info,
            h('div', { class: 'an-dlg-foot' }, h('button', { type: 'button', class: 'an-btn', onclick: function () { dialog.close(); } }, 'Vazgeç'), save));
        var dialog = h('dialog', { class: 'an-dialog', 'aria-label': 'Değişken türet' }, form);
        dialog.addEventListener('close', function () { clearTimeout(timer); dialog.remove(); });

        function field(label, control) { if (!control.id) control.id = 'an-d-' + (++uid); return h('div', {}, h('label', { class: 'an-label', for: control.id }, label), control); }
        function value(p) { return p ? p.var + '|' + p.visit : ''; }
        function measure(key, type, label) {
            var list = measures(type, id), has = list.some(function (o) { return o[0] === value(d[key]); });
            if (!has) {
                var at = key === 'second' ? Math.min(1, list.length - 1) : 0;
                if (key === 'second' && d.first) {      // ikinci ölçüm: aynı değişkenin sonraki zaman noktası
                    var same = list.filter(function (o) { return o[0].split('|')[0] === String(d.first.var) && o[0] !== value(d.first); })[0];
                    if (same) at = list.indexOf(same);
                }
                set(key, list.length ? list[at][0] : '');
            }
            return field(label, select(list, value(d[key]), function (x) { set(key, x); if (d.kind === 'merge') { d.groups = null; } if (key === 'first' && d.kind === 'change') d.second = null; rebuild(); }));
        }
        function set(key, x) { var a = x.split('|'); d[key] = x ? { var: VARS[a[0]].id, visit: +a[1] } : null; }
        function title(p) { return p ? VARS[p.var].label + (VARS[p.var].visits.length > 1 ? ', ' + VISITS[p.visit] : '') : ''; }
        function suggest() {
            if (named) return;
            d.name = d.kind === 'change' ? (d.first ? VARS[d.first.var].label + ' değişimi' : '') : d.kind === 'interval' ? 'Takip süresi' : d.source ? title(d.source) + ' (' + SUFFIX[d.kind] + ')' : '';
            name.value = d.name;
        }
        var rows = [];
        function labels(count, fixed) {
            rows = [];
            var grid = h('div', { class: 'an-groups' }, h('span', { class: 'an-hint' }, 'Grup adı (isteğe bağlı)'), h('span', { class: 'an-hint' }, 'Aralık'), h('span', { class: 'an-hint' }, 'Hasta'));
            for (var i = 0; i < count; i++) (function (i) {
                var input = h('input', { type: 'text', maxlength: 40, 'aria-label': (i + 1) + '. grubun adı', placeholder: (i + 1) + '. grup', value: d.labels[i] || '', oninput: function () { d.labels[i] = input.value; if (fixed) fixed(i, input.value); } });
                var range = h('span', {}, '…'), n = h('b', {}, '…');
                rows.push({ range: range, n: n });
                grid.append(input, range, n);
            })(i);
            return grid;
        }
        function cutsList() { return (d.cutsText || '').split(';').map(function (x) { return x.trim(); }).filter(Boolean); }
        var groupBox;
        function drawGroups() {
            var count = SIZE[d.kind] || (d.kind === 'cuts' ? cutsList().length + 1 : d.groups ? d.groups.length : 0), next;
            if (d.kind === 'cuts' && count < 2) next = h('div');
            else next = labels(count, d.kind === 'merge' ? function (i, x) { d.groups[i].label = x; } : null);
            groupBox.replaceWith(next); groupBox = next;
        }
        function rebuild() {
            var parts = [];
            if (d.kind !== 'cuts') { delete d.cuts; }
            if (d.kind === 'change' || d.kind === 'interval') {
                delete d.source; d.labels = [];
                var type = d.kind === 'change' ? 'numeric' : 'date';
                [d.first, d.second].forEach(function (p, i) { if (p && VARS[p.var].type !== type) d[i ? 'second' : 'first'] = null; });
                parts.push(measure('first', type, d.kind === 'change' ? 'İlk ölçüm' : 'Başlangıç tarihi'), measure('second', type, d.kind === 'change' ? 'İkinci ölçüm' : 'Bitiş tarihi'));
                if (d.kind === 'change') parts.push(field('Hesap', select([['diff', 'Fark (ikinci − ilk)'], ['percent', 'Yüzde değişim']], d.method || 'diff', function (x) { d.method = x; look(); })));
                else parts.push(field('Birim', select([['days', 'Gün'], ['months', 'Ay (gün / 30,44)']], d.unit || 'days', function (x) { d.unit = x; look(); })));
                rows = [];
            } else {
                delete d.first; delete d.second;
                var want = d.kind === 'merge' ? 'single_choice' : 'numeric';
                if (d.source && VARS[d.source.var].type !== want) d.source = null;
                parts.push(measure('source', want, 'Kaynak değişken'));
                if (d.kind === 'cuts') {
                    if (d.cutsText === undefined) d.cutsText = (d.cuts || []).join('; ');
                    var input = h('input', { type: 'text', placeholder: 'ör. 30; 40', value: d.cutsText, oninput: function () { d.cutsText = input.value; drawGroups(); look(); } });
                    parts.push(field('Sınır değerleri (noktalı virgülle ayırın)', input), h('p', { class: 'an-hint' }, 'Yazdığınız değer üst gruba girer: 30; 40 yazarsanız gruplar <30, 30 – <40 ve ≥40 olur.'));
                }
                if (d.kind === 'merge' && d.source) {
                    var opts = VARS[d.source.var].options, where = {};
                    if (d.groups) d.groups.forEach(function (g, k) { g.codes.forEach(function (c) { where[c] = k; }); });
                    else opts.forEach(function (o, i) { where[o[0]] = i < opts.length / 2 ? 0 : 1; });
                    var table = h('div', { class: 'an-merge' });
                    var regroup = function () {
                        var old = d.groups || [], groups = [], max = Math.max.apply(null, Object.keys(where).map(function (c) { return where[c]; }));
                        for (var k = 0; k <= max; k++) groups.push({ label: (old[k] || {}).label || '', codes: opts.filter(function (o) { return where[o[0]] === k; }).map(function (o) { return o[0]; }) });
                        d.groups = groups.filter(function (g) { return g.codes.length; });
                        d.labels = d.groups.map(function (g) { return g.label; });
                    };
                    regroup();
                    opts.forEach(function (o) {
                        var choice = opts.map(function (_, k) { return [k, (k + 1) + '. grup']; }).concat([['-1', 'Dahil etme']]);
                        table.append(h('span', {}, o[1]), select(choice, where[o[0]] === undefined ? -1 : where[o[0]], function (x) { where[o[0]] = +x; regroup(); drawGroups(); look(); }, { 'aria-label': o[1] + ': grubu' }));
                    });
                    parts.push(h('div', {}, h('span', { class: 'an-label' }, 'Hangi seçenek hangi gruba?'), table));
                }
                groupBox = h('div');
                parts.push(groupBox);
            }
            body.replaceChildren.apply(body, parts);
            if (d.kind !== 'change' && d.kind !== 'interval') drawGroups();
            suggest(); look();
        }
        function definition() {
            var x = { id: id, name: d.name.trim(), kind: d.kind };
            ['source', 'first', 'second', 'method', 'unit', 'groups'].forEach(function (k) { if (d[k]) x[k] = d[k]; });
            if (d.kind === 'cuts') x.cuts = cutsList();
            if (SIZE[d.kind] || d.kind === 'cuts') x.labels = d.labels;
            return x;
        }
        function ask(def) { return post('derive', { space: S.space, id: id, derived: needed(sourcesOf(def)).filter(function (x) { return x.id !== id; }).concat(def) }).then(function (r) { return r.json(); }); }
        function show(message, bad) { info.replaceChildren(message ? h('div', { class: bad ? 'an-error' : 'an-hint' }, message) : ''); }
        function look() {
            clearTimeout(timer);
            var def = definition(), mine = ++turnNo;
            def.name = def.name || 'x';
            rows.forEach(function (r) { r.range.textContent = r.n.textContent = '…'; });
            if (d.kind === 'cuts' && !def.cuts.length) { show(''); return; }
            timer = setTimeout(function () {
                ask(def).then(function (a) {
                    if (mine !== turnNo) return;
                    rows.forEach(function (r, i) { var g = a.groups[i]; if (g) { r.range.textContent = g.range; r.n.textContent = g.n; } });
                    show((a.summary ? a.summary + '. ' : '') + a.n + ' vakada hesaplandı' + (a.unlocked ? '; ' + a.unlocked + ' vaka kilitli değil' : '') + '.');
                }).catch(function (e) { if (mine === turnNo) show(e.message, true); });
            }, 300);
        }
        form.addEventListener('submit', function (e) {
            e.preventDefault();
            var def = definition();
            clearTimeout(timer); turnNo++;
            save.disabled = true;
            ask(def).then(function (a) {
                VARS[id] = { id: id, label: def.name, unit: '', section: 'Türetilen değişkenler', type: a.numeric ? 'numeric' : 'single_choice', visits: [0],
                    ordered: !!SIZE[def.kind] || def.kind === 'cuts', options: a.groups.map(function (g, i) { return [String(i), g.label]; }) };
                if (edit) { derived[derived.indexOf(edit)] = def; forget(id, false); } else derived.push(def);
                if (done) done(def);
                dialog.close(); changed(); draw();
            }).catch(function (e) { save.disabled = false; show(e.message, true); });
        });
        document.body.append(dialog);
        rebuild();
        dialog.showModal();
        kind.focus();
    }

    function draw() {
        var list = panel.querySelector('.an-list'), top = list ? list.scrollTop : 0, focus = document.activeElement && document.activeElement.getAttribute('aria-label');
        document.querySelectorAll('.an-tab').forEach(function (b) { b.setAttribute('aria-selected', b.dataset.mode === state.mode ? 'true' : 'false'); });
        panel.replaceChildren.apply(panel, [derivedList()].concat(PANELS[state.mode](state[state.mode]).filter(Boolean), h('button', { type: 'submit', class: 'an-run btn-primary' }, 'Analiz et')));
        if (panel.querySelector('.an-list')) panel.querySelector('.an-list').scrollTop = top;
        if (focus) panel.querySelectorAll('[aria-label]').forEach(function (e) { if (e.getAttribute('aria-label') === focus) e.focus(); });
    }
    function changed() { if (last) out.classList.add('an-stale'); }

    // ---- istek ----
    var last = null, turn = 0;
    function request() {
        var t = state[state.mode], body = { mode: state.mode, lang: state.lang, space: S.space, vars: [] };
        if (t.vars) body.vars = (t.order || all().map(function (v) { return v.id; })).map(function (i) { return t.vars[i]; }).filter(Boolean);
        else [t.a, t.b].forEach(function (p) { if (p) body.vars.push(p); });
        var used = body.vars.concat(t.group || []), out = state.mode === 'cox' || state.mode === 'km' ? surv : t;
        if (out.outcome) { body.outcome = out.outcome; used.push(out.outcome); if (out.event !== '') body.event = out.event; }
        if (out === surv) {
            body.time = surv.time.kind === 'dates' ? { kind: 'dates', first: surv.time.first, second: surv.time.second } : { kind: 'variable', source: surv.time.source, unit: surv.time.unit };
            if (surv.time.kind !== 'dates' && surv.time.source) used.push(surv.time.source);
        }
        if (state.mode === 'regression' || state.mode === 'cox') {
            body.nested = t.nested;
            if (t.inter) body.interaction = t.inter.map(function (i) { return body.vars.indexOf(t.vars[i]); });
        }
        if (state.mode === 'km') body.options = Object.assign({ tick: t.tick, xlim: t.xlim, times: t.times.split(';').map(function (x) { return x.trim(); }).filter(Boolean) }, t.show);
        if (state.mode === 'roc') { body.model = t.model.order.map(function (i) { return t.model.vars[i]; }).filter(Boolean); used = used.concat(body.model); }
        if (t.group) body.group = t.group;
        if (t.ordered) body.ordered = true;
        if (state.mode === 'table1') { body.complete = t.complete; body.numeric = t.numeric; body.both_levels = t.both; }
        body.derived = needed(used.map(function (p) { return p.var; }));
        return JSON.parse(JSON.stringify(body));
    }
    function post(path, body) {
        return fetch(S.base + '/' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(S.pack ? S.pack(body) : body) }).then(function (r) {
            if (r.redirected) throw new Error(S.own ? 'Oturumunuz kapanmış. Yeni bir sekmede giriş yapıp bu sayfada devam edin; bu sayfayı yenilerseniz hazırlık silinir.' : 'Oturumunuz kapanmış veya analiz izniniz kaldırılmış. Sayfayı yenileyin.');
            if (!r.ok) return r.json().then(function (d) { throw new Error(d.error); }, function () { throw new Error('Sunucu yanıt vermedi. Biraz sonra yeniden deneyin.'); });
            return r;
        }, function () { throw new Error('Sunucuya ulaşılamadı. Bağlantınızı kontrol edip yeniden deneyin.'); });
    }
    function run(body) {
        var mine = ++turn, button = panel.querySelector('.an-run');
        button.disabled = true;
        post('run', body).then(function (r) { return r.json(); }).then(function (report) {
            if (mine !== turn) return;
            last = body;
            render(report);
        }).catch(function (e) {
            if (mine !== turn) return;
            last = null;
            out.classList.remove('an-stale');
            out.replaceChildren(h('div', { class: 'an-error', role: 'alert' }, e.message));
        }).finally(function () { var b = panel.querySelector('.an-run'); if (b && mine === turn) b.disabled = false; });
    }
    panel.addEventListener('submit', function (e) { e.preventDefault(); run(request()); });

    function download(kind, button) {
        button.disabled = true;
        post('download/' + kind, last).then(function (r) { return r.blob(); }).then(function (b) {
            give(b, 'bklabs-' + last.mode + '-' + last.lang + '.' + kind);
        }).catch(function (e) { alert(e.message); }).finally(function () { button.disabled = false; });
    }
    function give(blob, name) {
        var a = h('a', { href: URL.createObjectURL(blob), download: name });
        document.body.append(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 10000);
    }

    // ---- sonuç ----
    /** Çok gruplu tablolarda sonuç alanını genişletir. */
    function hidePanel() {
        var grid = panel.parentNode, b = h('button', { type: 'button', class: 'an-btn an-wide-btn', onclick: function () { grid.classList.toggle('wide'); label(); out.querySelectorAll('.an-plot').forEach(function (p) { Plotly.Plots.resize(p); }); } });
        function label() { var on = grid.classList.contains('wide'); b.textContent = on ? 'Paneli göster' : 'Paneli gizle'; b.setAttribute('aria-expanded', on ? 'false' : 'true'); }
        label();
        return b;
    }
    /** Sonuç dili; başlığın sağında durur. */
    function drawLang() {
        var now = last ? last.lang : state.lang;
        document.getElementById('an-lang').replaceChildren.apply(document.getElementById('an-lang'), [['tr', 'Türkçe'], ['en', 'English']].map(function (l) {
            return h('button', { type: 'button', 'aria-pressed': now === l[0] ? 'true' : 'false', onclick: function () {
                if (now === l[0]) return;
                state.lang = l[0];
                if (last) run(Object.assign({}, last, { lang: l[0] })); else drawLang();
            } }, l[1]);
        }));
    }
    /** Vaka akışı tek cümle: [çalışmadaki, kilitli olmayan, eksik verili, analize giren] */
    function flowText(n) {
        var en = last.lang === 'en', out = n[1] || n[2], bold = h('b', {}, n[3] + (en ? ' cases' : ' vaka'));
        var rest = en ? ' analysed.' + (out ? ' Of ' + n[0] + ' cases in the ' + (S.own ? 'file' : 'study') + ', ' + [n[1] ? n[1] + ' not locked' : '', n[2] ? n[2] + ' with missing data' : ''].filter(Boolean).join(' and ') + ' were excluded.' : '')
            : ' analize girdi.' + (out ? (S.own ? ' Dosyadaki ' : ' Çalışmadaki ') + n[0] + ' vakadan ' + [n[1] ? 'kilitli olmayan ' + n[1] : '', n[2] ? 'verisi eksik ' + n[2] : ''].filter(Boolean).join(' ve ') + ' vaka çıkarıldı.' : '');
        return h('p', { class: 'an-flow' }, bold, rest);
    }
    function render(rep) {
        out.classList.remove('an-stale');
        drawLang();
        function dl(kind, text) { var b = h('button', { type: 'button', class: 'an-btn', onclick: function () { download(kind, b); } }, text); return b; }
        var head = h('div', { class: 'an-card' }, h('h2', { class: 'an-title' }, rep.title), flowText(rep.flow.counts),
            h('div', { class: 'an-acts' }, rep.tables.length ? h('span', { class: 'an-acts' }, dl('docx', 'Word indir'), dl('xlsx', 'Excel indir'), codeButton('R kodu', 'code'), codeButton('Yapay zekâ için kopyala', 'prompt')) : null, hidePanel()));
        if (rep.flow.missing.length) {
            head.append(h('p', { class: 'an-note' }, (last.lang === 'en' ? 'Missing values: ' : 'Eksik değer: ') + rep.flow.missing.map(function (m) { return m[0] + ' ' + m[1]; }).join(', ')));
        }
        var parts = [head];
        if (rep.warnings.length) parts.push(h.apply(null, ['div', { class: 'an-warn' }].concat(rep.warnings.map(function (t) { return h('div', {}, t); }))));
        if (rep.figures.length) parts.push(h.apply(null, ['div', { class: 'an-figs' }].concat(rep.figures.map(figure))));
        rep.tables.forEach(function (t) { parts.push(table(t)); });
        // Tablo 1 ve testlerde önce tablo gelsin
        if (rep.tables.length && ['describe', 'km', 'roc'].indexOf(last.mode) < 0 && rep.figures.length) { var fig = parts.splice(rep.warnings.length ? 2 : 1, 1)[0]; parts.push(fig); }
        out.replaceChildren.apply(out, parts);
        out.querySelectorAll('.an-plot').forEach(function (p) { p.paint(); });
        window.dispatchEvent(new Event('resize'));       // rehberli tur kutusu yeni sonuca göre yerleşsin
    }

    // ---- R kodu ve yapay zekâ metni ----
    var CODE = {
        code: ['R kodu', 'Vakalar sayfasında “Kilitlileri indir” ile inen paketi (.zip) açın, bu kodu aynı klasörde çalıştırın. Dışa aktarmayı çalışmanın koordinatörü yapabilir. Kod hasta verisi içermez.', 'Kodu kopyala'],
        prompt: ['Yapay zekâ için metin', 'Kullandığınız yapay zekâ asistanına yapıştırıp sonuna isteğinizi yazın. Metinde değişken adları, özet sonuçlar ve R kodu vardır; hasta düzeyinde veri yoktur. Göndermeden önce gözden geçirin.', 'Metni kopyala']
    };
    function codeButton(text, kind) {
        var b = h('button', { type: 'button', class: 'an-btn', 'data-tour': 'r-' + kind, onclick: function () {
            b.disabled = true;
            post('code', last).then(function (r) { return r.json(); }).then(function (a) { showCode(kind, a[kind]); }).catch(function (e) { alert(e.message); }).finally(function () { b.disabled = false; });
        } }, text);
        return b;
    }
    function showCode(kind, content) {
        var t = CODE[kind], area = h('textarea', { class: 'an-code' + (kind === 'prompt' ? ' wrap' : ''), readonly: true, spellcheck: 'false', 'aria-label': t[0] }), done = h('span', { class: 'an-hint', role: 'status' });
        area.value = content;
        function copied(good) { done.textContent = good ? 'Kopyalandı.' : 'Kopyalanamadı. Metni seçip elle kopyalayın.'; }
        function copy() {
            function old() { area.focus(); area.select(); try { copied(document.execCommand('copy')); } catch (e) { copied(false); } }
            if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(content).then(function () { copied(true); }, old); else old();
        }
        var main = h('button', { type: 'button', class: 'an-run btn-primary', onclick: copy }, t[2]);
        var save = kind === 'code' ? h('button', { type: 'button', class: 'an-btn', onclick: function () { give(new Blob([content], { type: 'text/plain;charset=utf-8' }), 'bklabs-' + last.mode + '.R'); } }, '.R dosyası indir') : null;
        var dialog = h('dialog', { class: 'an-dialog an-wide-dlg', 'aria-label': t[0] }, h('div', { class: 'an-panel an-dlg' }, h('h3', { class: 'an-title' }, t[0]), h('p', { class: 'an-hint' }, S.own && kind === 'code' ? 'Kod, yüklediğiniz dosyayı okuyup hazırlıktaki seçimlerinizi uygular. İkisini aynı klasöre koyup çalıştırın.' : t[1]), area,
            h('div', { class: 'an-dlg-foot' }, done, h('button', { type: 'button', class: 'an-btn', onclick: function () { dialog.close(); } }, 'Kapat'), save, main)));
        dialog.addEventListener('close', function () { dialog.remove(); });
        document.body.append(dialog);
        dialog.showModal();
        area.scrollTop = 0; main.focus();
    }
    function table(t) {
        var head = h('tr'), body = h('tbody');
        t.head.forEach(function (x) {
            var cut = x.indexOf(' (n = ');
            head.append(cut < 0 ? h('th', { scope: 'col' }, x) : h('th', { scope: 'col' }, x.slice(0, cut), ' ', h('span', { class: 'nw' }, x.slice(cut + 1))));
        });
        t.rows.forEach(function (cells, i) {
            var tr = h('tr', { class: t.indent[i] ? 'sub' : '' });
            cells.forEach(function (x, k) {
                var c = x.split(SUP), sup = c[1] ? h('sup', {}, c[1]) : null, cut = k ? c[0].indexOf(' [') : -1;
                // Dar ekranda "medyan [Q1–Q3]" yalnızca köşeli parantezden önce bölünür
                tr.append(cut < 0 ? h('td', {}, k ? h('span', { class: 'nw' }, c[0], sup) : c[0], k ? null : sup)
                    : h('td', {}, h('span', { class: 'nw' }, c[0].slice(0, cut)), ' ', h('span', { class: 'nw' }, c[0].slice(cut + 1), sup)));
            });
            body.append(tr);
        });
        var card = h('div', { class: 'an-card' }, h('h3', { class: 'an-sub' }, t.title), h('div', { class: 'an-scroll' }, h('table', { class: 'an-table' + (t.head.length > (last.mode === 'roc' ? 5 : 6) ? ' many' : '') }, h('thead', {}, head), body)));
        t.notes.forEach(function (n) { card.append(h('div', { class: 'an-note' }, n)); });
        return card;
    }

    // ---- grafikler ----
    function safe(text) { return String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
    function wrap(text, width) {
        var lines = [''];
        String(text).split(' ').forEach(function (word) {
            var i = lines.length - 1;
            if (lines[i] && (lines[i] + ' ' + word).length > width) lines.push(word); else lines[i] += (lines[i] ? ' ' : '') + word;
        });
        return lines.map(safe).join('<br>');
    }
    function axis(title, more) {
        return Object.assign({ title: { text: wrap(title || '', 48), standoff: 12 }, showgrid: false, zeroline: false, showline: true, linecolor: '#0f172a', linewidth: 1, ticks: 'outside', tickcolor: '#0f172a', automargin: true, exponentformat: 'none' }, more);
    }
    function layout(more) {
        return Object.assign({ font: { family: 'Inter, Arial, sans-serif', size: 14, color: '#0f172a' }, paper_bgcolor: '#fff', plot_bgcolor: '#fff', margin: { t: 24, r: 20, b: 56, l: 64 },
            showlegend: false, separators: last.lang === 'tr' ? ',.' : '.,' }, more);
    }
    function rgba(hex, a) { return 'rgba(' + [1, 3, 5].map(function (i) { return parseInt(hex.slice(i, i + 2), 16); }).join(',') + ',' + a + ')'; }
    var STYLES = {
        box: { tr: [['both', 'Kutu ve violin'], ['box', 'Kutu'], ['violin', 'Violin'], ['mean', 'Ortalama ± SS']], en: [['both', 'Box and violin'], ['box', 'Box'], ['violin', 'Violin'], ['mean', 'Mean ± SD']] },
        bar: { tr: [['pct', 'Yüzde'], ['n', 'Hasta sayısı']], en: [['pct', 'Percent'], ['n', 'Number of patients']] }
    };
    var DRAW = {
        hist: function (f) {
            var x = [], w = [];
            f.counts.forEach(function (c, i) { x.push((f.edges[i] + f.edges[i + 1]) / 2); w.push(f.edges[i + 1] - f.edges[i]); });
            return [[{ type: 'bar', x: x, y: f.counts, width: w, marker: { color: PALETTE[0], line: { color: '#fff', width: 1 } }, hovertemplate: '%{y}<extra></extra>' }], layout({ bargap: 0, xaxis: axis(f.x), yaxis: axis(f.y, { rangemode: 'tozero' }) })];
        },
        box: function (f, style) {
            var data = [], max = Math.max.apply(null, f.groups.map(function (g) { return g.kde ? Math.max.apply(null, g.kde.d) : 0; }));
            f.groups.forEach(function (g, i) {
                var color = PALETTE[i % PALETTE.length];
                if (style === 'mean') {
                    data.push({ type: 'bar', x: [i], y: [g.mean], width: 0.55, error_y: { type: 'data', array: [g.sd], color: '#0f172a', thickness: 1.5, width: 6 }, marker: { color: rgba(color, 0.75) }, hoverinfo: 'y' });
                    return;
                }
                var violin = style !== 'box' && g.kde;
                if (violin) {
                    var half = g.kde.d.map(function (d) { return 0.4 * d / max; });
                    data.push({ type: 'scatter', mode: 'lines', x: half.map(function (d) { return i - d; }).concat(half.slice().reverse().map(function (d) { return i + d; })), y: g.kde.y.concat(g.kde.y.slice().reverse()),
                        fill: 'toself', fillcolor: rgba(color, 0.3), line: { color: color, width: 1.2 }, hoverinfo: 'skip' });
                }
                if (style === 'violin' && violin) {
                    data.push({ type: 'scatter', mode: 'markers', x: [i], y: [g.median], marker: { color: '#0f172a', size: 8 }, hoverinfo: 'y' });
                    return;
                }
                data.push({ type: 'box', x: [i], q1: [g.q1], median: [g.median], q3: [g.q3], lowerfence: [g.low], upperfence: [g.high], width: violin ? 0.14 : 0.5, boxpoints: false,
                    fillcolor: violin ? '#fff' : rgba(color, 0.35), line: { color: violin ? '#0f172a' : color, width: 1.5 }, hoverinfo: 'y' });
                if (!violin && g.out.length) data.push({ type: 'scatter', mode: 'markers', x: g.out.map(function () { return i; }), y: g.out, marker: { color: color, size: 5, opacity: 0.7 }, hoverinfo: 'y' });
            });
            return [data, layout({ xaxis: axis(f.x, { tickvals: f.groups.map(function (g, i) { return i; }), ticktext: f.groups.map(function (g) { return wrap(g.name, 18) + (g.name ? '<br>' : '') + 'n = ' + g.n; }), range: [-0.6, f.groups.length - 0.4] }),
                yaxis: axis(f.y, style === 'mean' ? { rangemode: 'tozero' } : {}) })];
        },
        bar: function (f, style) {
            var many = f.series.length > 1;
            return [f.series.map(function (s, i) {
                return { type: 'bar', name: safe(s.name), x: f.categories.map(function (c) { return wrap(c, 18); }), y: s[style], marker: { color: PALETTE[i % PALETTE.length] },
                    text: s.pct.map(function (p, k) { var v = style === 'n' ? String(s.n[k]) : p.toFixed(1); return last.lang === 'tr' ? v.replace('.', ',') : v; }), textposition: 'outside', cliponaxis: false, hovertemplate: '%{y}<extra></extra>' };
            }), layout({ barmode: 'group', bargap: 0.35, xaxis: axis(f.x, { type: 'category' }), yaxis: axis(style === 'n' ? f.y_count : f.y, { rangemode: 'tozero' }),
                showlegend: many, legend: { title: { text: wrap(f.legend || '', 30) }, orientation: 'h', y: 1.02, yanchor: 'bottom', x: 0 }, margin: { t: many ? 64 : 30, r: 20, b: 56, l: 64 } })];
        },
        scatter: function (f) {
            var data = [];
            if (f.line) {
                data.push({ type: 'scatter', mode: 'lines', x: f.line.x.concat(f.line.x.slice().reverse()), y: f.line.low.concat(f.line.high.slice().reverse()), fill: 'toself', fillcolor: rgba(PALETTE[0], 0.18), line: { width: 0 }, hoverinfo: 'skip' });
                data.push({ type: 'scatter', mode: 'lines', x: f.line.x, y: f.line.y, line: { color: PALETTE[0], width: 2 }, hoverinfo: 'skip' });
            }
            data.push({ type: 'scatter', mode: 'markers', x: f.px, y: f.py, marker: { color: '#0f172a', size: 6, opacity: 0.5 }, hoverinfo: 'x+y' });
            return [data, layout({ xaxis: axis(f.x), yaxis: axis(f.y) })];
        },
        heatmap: function (f) {
            var names = f.labels.map(function (l) { return wrap(l, 20); }), notes = [];
            f.z.forEach(function (row, i) { row.forEach(function (v, j) {
                if (v !== null) notes.push({ x: j, y: i, text: last.lang === 'tr' ? v.toFixed(2).replace('.', ',') : v.toFixed(2), showarrow: false, font: { size: 13, color: Math.abs(v) > 0.6 ? '#fff' : '#0f172a' } });
            }); });
            var ticks = names.map(function (n, i) { return i; });
            return [[{ type: 'heatmap', z: f.z, zmin: -1, zmax: 1, colorscale: [[0, '#b5473f'], [0.5, '#f8fafc'], [1, '#2b6594']], xgap: 2, ygap: 2, showscale: false, hoverinfo: 'z' }],
                layout({ title: { text: safe(f.title), font: { size: 14 } }, annotations: notes, margin: { t: 48, r: 20, b: 56, l: 64 },
                    xaxis: axis('', { tickvals: ticks, ticktext: names, showline: false, ticks: '' }), yaxis: axis('', { tickvals: ticks, ticktext: names, autorange: 'reversed', showline: false, ticks: '' }) })];
        },
        forest: function (f) {
            var L = f.log ? Math.log10 : function (v) { return v; }, rows = f.rows, n = rows.length, cap = f.log ? [0.02, 50] : [-Infinity, Infinity];
            var lo = Math.max(cap[0], Math.min.apply(null, rows.map(function (r) { return r.low; }).concat(f.null))), hi = Math.min(cap[1], Math.max.apply(null, rows.map(function (r) { return r.high; }).concat(f.null)));
            var pad = (L(hi) - L(lo)) * 0.06 || 0.1, y = rows.map(function (r, i) { return i; }), notes = [];
            function clip(v) { return Math.min(Math.max(v, lo), hi); }
            rows.forEach(function (r, i) {
                notes.push({ xref: 'paper', x: 0.62, y: i, text: safe(r.text), showarrow: false, xanchor: 'left', font: { size: 12.5 } }, { xref: 'paper', x: 1, y: i, text: safe(r.p), showarrow: false, xanchor: 'right', font: { size: 12.5 } });
            });
            notes.push({ xref: 'paper', x: 0.62, y: -0.85, text: '<b>' + safe(f.x) + '</b>', showarrow: false, xanchor: 'left', font: { size: 12.5 } }, { xref: 'paper', x: 1, y: -0.85, text: '<b>p</b>', showarrow: false, xanchor: 'right', font: { size: 12.5 } });
            return [[{ type: 'scatter', mode: 'markers', x: rows.map(function (r) { return clip(r.est); }), y: y, marker: { symbol: 'square', size: 9, color: PALETTE[0] }, hoverinfo: 'x',
                error_x: { type: 'data', symmetric: false, array: rows.map(function (r) { return clip(r.high) - clip(r.est); }), arrayminus: rows.map(function (r) { return clip(r.est) - clip(r.low); }), color: '#0f172a', thickness: 1.4, width: 4 } }],
                layout({ annotations: notes, margin: { t: 12, r: 12, b: 52, l: 40 }, shapes: [{ type: 'line', x0: f.null, x1: f.null, y0: -0.5, y1: n - 0.5, line: { color: '#94a3b8', width: 1, dash: 'dash' } }],
                    xaxis: axis(f.x, Object.assign({ domain: [0, 0.59], range: [L(lo) - pad, L(hi) + pad] }, f.log ? logTicks(lo, hi) : {})),
                    yaxis: axis('', { range: [n - 0.5, -1.3], tickvals: y, ticktext: rows.map(function (r) { return wrap(r.name, 36); }), showline: false, ticks: '', tickfont: { size: 12.5 } }) })];
        },
        effects: function (f) {
            // Aynı eksendeki etkiler karşılaştırılabilsin diye tüm küçük grafikler ortak dikey aralık kullanır
            var lows = [], highs = [], log = f.items[0].log;
            f.items.forEach(function (g) { g.series.forEach(function (s) { var band = g.band || g.cats; lows = lows.concat(band ? s.low : s.fit); highs = highs.concat(band ? s.high : s.fit); }); });
            var lo = Math.min.apply(null, lows), hi = Math.max.apply(null, highs), room = (hi - lo) * 0.04, common = { range: [lo - room, hi + room] };
            if (log) { lo = Math.max(0.05, Math.min(lo, 0.8)); hi = Math.min(20, Math.max(hi, 1.25)); common = Object.assign({ range: [Math.log10(lo) - 0.05, Math.log10(hi) + 0.05] }, logTicks(lo, hi)); }
            return grid(f.items, function (g, i, ax, data, shapes) {
                var many = g.series.length > 1;
                g.series.forEach(function (s, k) {
                    var color = PALETTE[k % PALETTE.length], x = g.cats ? g.grid.map(function (_, j) { return j + (many ? (k - (g.series.length - 1) / 2) * 0.16 : 0); }) : g.grid;
                    if (g.cats) {
                        data.push({ type: 'scatter', mode: 'markers', x: x, y: s.fit, marker: { color: color, size: 8 }, name: safe(s.name), legend: 'legend', showlegend: many, hoverinfo: 'y',
                            error_y: { type: 'data', symmetric: false, array: s.high.map(function (v, j) { return v - s.fit[j]; }), arrayminus: s.fit.map(function (v, j) { return v - s.low[j]; }), color: color, thickness: 1.5, width: 5 } });
                        return;
                    }
                    if (g.band) data.push({ type: 'scatter', mode: 'lines', x: x.concat(x.slice().reverse()), y: s.low.concat(s.high.slice().reverse()), fill: 'toself', fillcolor: rgba(color, 0.18), line: { width: 0 }, hoverinfo: 'skip', showlegend: false });
                    data.push({ type: 'scatter', mode: 'lines', x: x, y: s.fit, line: { color: color, width: 2.2 }, name: safe(s.name), showlegend: many, hoverinfo: 'x+y' });
                });
                if (g.log) shapes.push({ x0: 0, x1: 1, y0: 1, y1: 1, xdomain: true });
                ax.x = g.cats ? { tickvals: g.grid.map(function (_, j) { return j; }), ticktext: g.cats.map(function (c) { return wrap(c, 14); }), range: [-0.5, g.cats.length - 0.5] } : {};
                ax.y = common;
                return [g.x, g.y];
            });
        },
        schoenfeld: function (f) {
            return grid(f.items, function (g, i, ax, data, shapes) {
                data.push({ type: 'scatter', mode: 'markers', x: g.px, y: g.py, marker: { color: '#0f172a', size: 4.5, opacity: 0.4 }, hoverinfo: 'x+y', showlegend: false });
                if (g.line) {
                    data.push({ type: 'scatter', mode: 'lines', x: g.line.x.concat(g.line.x.slice().reverse()), y: g.line.low.concat(g.line.high.slice().reverse()), fill: 'toself', fillcolor: rgba(PALETTE[0], 0.18), line: { width: 0 }, hoverinfo: 'skip', showlegend: false });
                    data.push({ type: 'scatter', mode: 'lines', x: g.line.x, y: g.line.y, line: { color: PALETTE[0], width: 2.2 }, hoverinfo: 'skip', showlegend: false });
                }
                ax.y = {}; ax.x = {};
                return [g.x, g.y, g.p];
            });
        },
        importance: function (f) {
            var min = Math.min.apply(null, f.values), max = Math.max.apply(null, f.values), span = (max - min) || 1;
            return [[{ type: 'scatter', mode: 'markers', x: f.values, y: f.names.map(function (_, i) { return i; }), marker: { color: PALETTE[0], size: 11 }, hoverinfo: 'x' }],
                layout({ margin: { t: 16, r: 24, b: 56, l: 40 }, annotations: f.p.map(function (p, i) { return { xref: 'paper', x: 1, y: i, xanchor: 'right', text: 'p ' + (p.charAt(0) === '<' ? safe(p) : '= ' + p), showarrow: false, font: { size: 11, color: '#475569' } }; }),
                    shapes: f.names.map(function (_, i) { return { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: i, y1: i, line: { color: '#e2e8f0', width: 1 }, layer: 'below' }; }),
                    xaxis: axis(f.x, { range: [min - span * 0.06, max + span * 0.24] }), yaxis: axis('', { tickvals: f.names.map(function (_, i) { return i; }), ticktext: f.names.map(function (n) { return wrap(n, 26); }), range: [-0.6, f.names.length - 0.4], ticks: '' }) })];
        },
        resid: function (f) {
            return [[{ type: 'scatter', mode: 'markers', x: f.px, y: f.py, marker: { color: '#0f172a', size: 6, opacity: 0.45 }, hoverinfo: 'x+y' }],
                layout({ shapes: [0, 2, -2].map(function (v) { return { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: v, y1: v, line: { color: v ? '#cbd5e1' : PALETTE[0], width: 1.2, dash: v ? 'dash' : 'solid' } }; }), xaxis: axis(f.x), yaxis: axis(f.y) })];
        },
        qq: function (f) {
            var a = Math.min(f.px[0], f.py[0]), b = Math.max(f.px[f.px.length - 1], f.py[f.py.length - 1]);
            return [[{ type: 'scatter', mode: 'lines', x: [a, b], y: [a, b], line: { color: PALETTE[0], width: 1.5 }, hoverinfo: 'skip' }, { type: 'scatter', mode: 'markers', x: f.px, y: f.py, marker: { color: '#0f172a', size: 6, opacity: 0.45 }, hoverinfo: 'x+y' }],
                layout({ xaxis: axis(f.x), yaxis: axis(f.y) })];
        },
        km: function (f) {
            var o = state.km.show, data = [], notes = [], many = f.groups.length > 1, n = f.groups.length;
            function turn(v) { return 100 * (o.inverse ? 1 - v : v); }
            var share = o.risk ? Math.min(0.46, 0.13 + 0.055 * n) : 0, bottom = o.risk ? share + 0.1 : 0;
            f.groups.forEach(function (g, i) {
                var color = PALETTE[i % PALETTE.length], up = o.inverse ? g.low : g.high, down = o.inverse ? g.high : g.low;
                if (o.ci) {
                    data.push({ type: 'scatter', mode: 'lines', x: g.time, y: down.map(turn), line: { width: 0, shape: 'hv' }, hoverinfo: 'skip', showlegend: false });
                    data.push({ type: 'scatter', mode: 'lines', x: g.time, y: up.map(turn), line: { width: 0, shape: 'hv' }, fill: 'tonexty', fillcolor: rgba(color, many ? 0.13 : 0.18), hoverinfo: 'skip', showlegend: false });
                }
                data.push({ type: 'scatter', mode: 'lines', x: g.time, y: g.surv.map(turn), line: { color: color, width: 2.2, shape: 'hv' }, name: safe(g.name), showlegend: many, hovertemplate: '%{x:.1f}: %{y:.1f}%<extra></extra>' });
                if (o.cens) data.push({ type: 'scatter', mode: 'markers', x: g.cens, y: g.cens_y.map(turn), marker: { symbol: 'line-ns-open', size: 7, color: color, line: { width: 1.2 } }, hoverinfo: 'skip', showlegend: false });
                if (o.risk) data.push({ type: 'scatter', mode: 'text', x: f.ticks, y: f.ticks.map(function () { return i; }), text: g.risk.map(String), textfont: { size: 12.5, color: many ? color : '#0f172a' }, yaxis: 'y2', hoverinfo: 'skip', showlegend: false, cliponaxis: false });
            });
            if (o.risk) notes.push({ xref: 'paper', x: 0, yref: 'paper', y: share - 0.035, xanchor: 'left', yanchor: 'bottom', text: safe(f.risk_title), showarrow: false, font: { size: 12.5 } });
            if (f.p) notes.push({ x: f.end * 0.01, y: o.inverse ? 99 : 3, xanchor: 'left', yanchor: o.inverse ? 'top' : 'bottom', text: safe(f.p), showarrow: false, font: { size: 13.5 } });
            var shown = [-f.end * 0.02, f.end * 1.02];
            var made = layout({ showlegend: many, legend: { traceorder: 'normal', title: { text: wrap(f.legend || '', 40) + '  ' }, orientation: 'h', y: 1.02, yanchor: 'bottom', x: 0 }, margin: { t: many ? 56 : 20, r: 24, b: o.risk ? 12 : 56, l: 40 }, annotations: notes,
                xaxis: axis(f.x, { range: shown, tickvals: f.ticks, anchor: 'y' }), yaxis: axis((o.inverse ? f.y_inverse : f.y) + ' (%)', { domain: [bottom ? bottom + 0.08 : 0, 1], range: [-1, 102], tickvals: [0, 20, 40, 60, 80, 100] }) });
            if (o.risk) made.yaxis2 = axis('', { domain: [0, share - 0.05], range: [n - 0.5, -0.5], tickvals: f.groups.map(function (_, i) { return i; }), ticktext: f.groups.map(function (g, i) { return many ? '<span style="color:' + PALETTE[i % PALETTE.length] + '">' + wrap(g.name, 22) + '</span>   ' : ''; }), showline: false, ticks: '', anchor: 'x' });
            return [data, made];
        },
        roc: function (f) {
            var data = [{ type: 'scatter', mode: 'lines', x: [0, 1], y: [0, 1], line: { color: '#94a3b8', width: 1, dash: 'dash' }, hoverinfo: 'skip', showlegend: false }];
            f.curves.forEach(function (c, i) {
                var color = PALETTE[i % PALETTE.length];
                data.push({ type: 'scatter', mode: 'lines', x: c.x, y: c.y, line: { color: color, width: 2.2 }, name: wrap(c.name, 60) + '<br>' + safe(c.text), hoverinfo: 'x+y' });
                data.push({ type: 'scatter', mode: 'markers', x: [c.best[0]], y: [c.best[1]], marker: { color: '#fff', size: 9, line: { color: color, width: 2 } }, hoverinfo: 'x+y', showlegend: false });
            });
            return [data, layout({ showlegend: true, legend: { traceorder: 'normal', x: 1.03, y: 0.5, yanchor: 'middle', font: { size: 13 }, tracegroupgap: 10 }, margin: { t: 16, r: 16, b: 56, l: 64 },
                xaxis: axis(f.x, { range: [-0.02, 1.02], tickvals: [0, 0.2, 0.4, 0.6, 0.8, 1], constrain: 'domain' }), yaxis: axis(f.y, { range: [-0.02, 1.02], tickvals: [0, 0.2, 0.4, 0.6, 0.8, 1], scaleanchor: 'x', constrain: 'domain' }) })];
        }
    };
    /** Oran eksenleri: 0,5 1 2 gibi okunur işaretler. */
    function logTicks(lo, hi) {
        var all = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100], pick = all.filter(function (v) { return v >= lo * 0.9 && v <= hi * 1.1; });
        if (hi / lo < 5) pick = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.25, 1.5, 2, 2.5, 3].filter(function (v) { return v >= lo * 0.97 && v <= hi * 1.03; });
        return { type: 'log', tickvals: pick, ticktext: pick.map(function (v) { return last.lang === 'tr' ? String(v).replace('.', ',') : String(v); }) };
    }
    /** Birden çok küçük grafiği tek görselde toplar (rms'in ggplot(Predict()) düzeni gibi). */
    function grid(items, paint) {
        var cols = columns(items), rows = Math.ceil(items.length / cols), data = [], more = { annotations: [], shapes: [] }, gapX = 0.085, w = (1 - gapX * (cols - 1)) / cols, gapY = rows > 1 ? 0.3 / rows : 0, hh = (1 - gapY * (rows - 1)) / rows;
        items.forEach(function (g, i) {
            var c = i % cols, r = Math.floor(i / cols), n = i ? i + 1 : '', ax = {}, mine = [], shapes = [];
            var t = paint(g, i, ax, mine, shapes), x0 = c * (w + gapX), y1 = 1 - r * (hh + gapY);
            mine.forEach(function (d) { d.xaxis = 'x' + n; d.yaxis = 'y' + n; data.push(d); });
            shapes.forEach(function (s) { more.shapes.push({ type: 'line', xref: 'x' + n + ' domain', yref: 'y' + n, x0: s.x0, x1: s.x1, y0: s.y0, y1: s.y1, line: { color: '#94a3b8', width: 1, dash: 'dash' } }); });
            var width = cols > 1 ? 30 : 60;
            more['xaxis' + n] = axis('', Object.assign({ domain: [x0, x0 + w], anchor: 'y' + n, title: { text: wrap(t[0], width), standoff: 8, font: { size: 13 } }, tickfont: { size: 12 } }, ax.x));
            more['yaxis' + n] = axis('', Object.assign({ domain: [y1 - hh, y1], anchor: 'x' + n, title: { text: c === 0 || t[1] !== items[i - 1].y ? wrap(t[1], rows > 1 ? 30 : 34) : '', standoff: 6, font: { size: 12.5 } }, tickfont: { size: 12 } }, ax.y));
            if (t[2]) more.annotations.push({ xref: 'x' + n + ' domain', yref: 'y' + n + ' domain', x: 0, y: 1.02, xanchor: 'left', yanchor: 'bottom', text: safe(t[2]), showarrow: false, font: { size: 12, color: '#475569' } });
        });
        more.showlegend = data.some(function (d) { return d.showlegend; });
        more.legend = { traceorder: 'normal', orientation: 'h', y: 1.03, yanchor: 'bottom', x: 0 };
        more.margin = { t: more.showlegend ? 60 : 28, r: 16, b: 60, l: 66 };
        return [data, layout(more)];
    }
    function columns(items) { return items.length === 4 ? 2 : Math.min(items.length, 3); }
    /** Grafiğin yüksekliği (px) ve satırın tamamını kaplayıp kaplamadığı. */
    function shape(f) {
        if (f.kind === 'forest') return { h: Math.max(240, 110 + 40 * f.rows.length), wide: true, w: 1100 };
        if (f.kind === 'effects' || f.kind === 'schoenfeld') return f.items.length === 1 ? { h: 400, w: 900 } : { h: 70 + 290 * Math.ceil(f.items.length / columns(f.items)), wide: true, w: 1250 };
        if (f.kind === 'km') return { h: 460 + (state.km.show.risk ? 40 + 26 * f.groups.length : 0), wide: true, w: 1000 };
        if (f.kind === 'roc') return { h: 480, wide: true, w: 1000 };
        return { h: 368, w: 900 };
    }
    var chosenStyle = {};
    var NAMES = { forest: { tr: 'Forest plot', en: 'Forest plot' }, effects: { tr: 'Partial effect', en: 'Partial effects' }, importance: { tr: 'Variable importance', en: 'Variable importance' },
        schoenfeld: { tr: 'Schoenfeld artıkları', en: 'Schoenfeld residuals' }, resid: { tr: 'Artıklar', en: 'Residuals' }, qq: { tr: 'Q-Q grafiği', en: 'Q-Q plot' }, roc: { tr: 'ROC eğrisi', en: 'ROC curve' } };
    function figure(f, index) {
        var plot = h('div', { class: 'an-plot' }), styles = STYLES[f.kind], style = styles && (chosenStyle[f.kind] || styles.tr[0][0]);
        plot.paint = function () { var d = DRAW[f.kind](f, style); var tall = shape(f).h + 'px', resized = plot.style.height && plot.style.height !== tall; plot.style.height = tall; Plotly.react(plot, d[0], d[1], { responsive: true, displayModeBar: false }); if (resized) Plotly.Plots.resize(plot); };
        function save(format) {
            var d = DRAW[f.kind](f, style), size = shape(f);
            Plotly.downloadImage({ data: d[0], layout: d[1] }, { format: format, width: size.w, height: Math.max(size.h, size.w === 900 ? 620 : 0), scale: format === 'png' ? 4 : 1, filename: 'bklabs-' + last.mode + '-' + (index + 1) + '-' + last.lang });
        }
        var left = h('h3', { class: 'an-sub', style: 'margin: 0' }, (NAMES[f.kind] || { tr: '', en: '' })[last.lang] + (f.kind === 'effects' && f.items.length === 1 && last.interaction && f.items[0].name.indexOf(' × ') > 0 ? ': ' + f.items[0].name : ''));
        if (styles) left = h('div', { style: 'width: 11rem' }, select(styles[last.lang], style, function (x) { style = chosenStyle[f.kind] = x; plot.paint(); }, { 'aria-label': 'Grafik türü' }));
        if (f.kind === 'km') {
            left = h('div', { class: 'an-opts' });
            [['ci', 'Güven aralığı'], ['risk', 'Risk tablosu'], ['cens', 'Sansür işaretleri'], ['inverse', 'Kümülatif olay oranı']].forEach(function (o) {
                left.append(check(o[1], state.km.show[o[0]], function (on) { state.km.show[o[0]] = on; if (last.options) last.options[o[0]] = on; plot.paint(); }));
            });
        }
        return h('div', { class: 'an-card' + (shape(f).wide ? ' full' : '') }, h('div', { class: 'an-bar' }, left,
            h('span', { class: 'an-acts' }, h('button', { type: 'button', class: 'an-btn plain', onclick: function () { save('png'); } }, 'PNG'), h('button', { type: 'button', class: 'an-btn plain', onclick: function () { save('svg'); } }, 'SVG'))), plot);
    }

    // ---- başlangıç ----
    document.querySelectorAll('.an-tab').forEach(function (b) {
        b.addEventListener('click', function () {
            if (state.mode === b.dataset.mode) return;
            state.mode = b.dataset.mode; turn++; panel.parentNode.classList.remove('wide'); last = null; draw(); hello();
        });
    });
    function hello() {
        out.classList.remove('an-stale');
        out.replaceChildren(h('div', { class: 'an-card an-hint' }, S.variables.some(function (v) { return !reason(v); })
            ? 'Soldan değişkenleri seçip “Analiz et” deyin.' : (S.own ? 'Bu dosyada' : 'Bu çalışmada') + ' analiz edilebilecek sayısal veya tek seçimli değişken yok.'));
    }
    /** Demo turunda hazır gelen seçimler (demo_tour.EXAMPLES). */
    function apply(mode, ex) {
        var t = state[mode];
        function many(list, target) { target.vars = {}; target.order = []; list.forEach(function (p) { target.vars[p.var] = Object.assign(pick(VARS[p.var]), p); target.order.push(p.var); }); }
        if (ex.vars) many(ex.vars, t);
        if (ex.model) { many(ex.model, t.model); t.model.open = true; }
        if (ex.group) t.group = Object.assign(pick(VARS[ex.group.var], 'median'), ex.group);
        if (ex.outcome) { var o = mode === 'cox' || mode === 'km' ? surv : t; o.outcome = Object.assign(pick(VARS[ex.outcome.var]), ex.outcome); o.event = ''; }
        ['nested', 'tick', 'xlim', 'times'].forEach(function (k) { if (ex[k] !== undefined) t[k] = ex[k]; });
    }
    var wanted = location.hash.slice(1), example = PANELS[wanted] && (S.examples || {})[wanted];
    if (PANELS[wanted]) state.mode = wanted;
    if (example) apply(wanted, example);
    draw(); drawLang(); hello();
    if (example) run(request());
}
if (document.getElementById('an-setup')) startAnalysis(JSON.parse(document.getElementById('an-setup').textContent));
