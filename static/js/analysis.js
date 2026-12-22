/* Analiz sayfası: seçim paneli, sonuç tabloları ve grafikler.
   Hesap sunucuda yapılır (analysis_engine.py). Sunucudan gelen metinler yalnızca textContent ile basılır. */
(function () {
    'use strict';
    var S = JSON.parse(document.getElementById('an-setup').textContent);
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
        correlation: { vars: {} }
    };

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
    function checklist(t, allowed, transforms, title) {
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
            if (p) row.append(extras(p, transforms, function (redraw) { changed(); if (redraw) draw(); }) || '');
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
        box.append(h('button', { type: 'button', class: 'an-link', onclick: function () { openDerive(null, function (d) { t.group = pick(VARS[d.id], 'median'); t.ordered = false; t.vars && (t.vars[d.id] = null); }); } }, 'Yeni gruplama türet'));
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
        }
    };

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
        ['table1', 'describe', 'compare', 'paired', 'correlation'].forEach(function (m) {
            var t = state[m];
            if (t.vars && t.vars[id]) { t.vars[id] = gone || (m === 'correlation' && !isNum(VARS[id])) ? null : pick(VARS[id]); }
            ['a', 'b', 'group'].forEach(function (k) {
                if (t[k] && t[k].var === id) t[k] = !gone ? pick(VARS[id], k === 'group' ? 'median' : 'none') : k === 'group' && m === 'table1' ? null : initial(firstVar(isNum) || firstVar(isCat), k === 'group' ? 'median' : 'none');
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
        var form = h('form', { class: 'an-panel an-dlg' }, h('h3', { class: 'text-sm font-semibold text-slate-900' }, edit ? 'Türetilen değişkeni düzenle' : 'Değişken türet'),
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
        if (t.group) body.group = t.group;
        if (t.ordered) body.ordered = true;
        if (state.mode === 'table1') { body.complete = t.complete; body.numeric = t.numeric; body.both_levels = t.both; }
        body.derived = needed(body.vars.concat(t.group || []).map(function (p) { return p.var; }));
        return JSON.parse(JSON.stringify(body));
    }
    function post(path, body) {
        return fetch('/project/' + S.project + '/analysis/' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(function (r) {
            if (r.redirected) throw new Error('Oturumunuz kapanmış veya analiz izniniz kaldırılmış. Sayfayı yenileyin.');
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
            var a = h('a', { href: URL.createObjectURL(b), download: 'bklabs-' + last.mode + '-' + last.lang + '.' + kind });
            document.body.append(a); a.click(); a.remove();
            setTimeout(function () { URL.revokeObjectURL(a.href); }, 10000);
        }).catch(function (e) { alert(e.message); }).finally(function () { button.disabled = false; });
    }

    // ---- sonuç ----
    /** Çok gruplu tablolarda sonuç alanını genişletir. */
    function hidePanel() {
        var grid = panel.parentNode, b = h('button', { type: 'button', class: 'an-btn an-wide-btn', onclick: function () { grid.classList.toggle('wide'); label(); out.querySelectorAll('.an-plot').forEach(function (p) { Plotly.Plots.resize(p); }); } });
        function label() { var on = grid.classList.contains('wide'); b.textContent = on ? 'Paneli göster' : 'Paneli gizle'; b.setAttribute('aria-expanded', on ? 'false' : 'true'); }
        label();
        return b;
    }
    function render(rep) {
        out.classList.remove('an-stale');
        var lang = h('div', { class: 'an-seg', role: 'group', 'aria-label': 'Tablo ve grafik dili' });
        [['tr', 'Türkçe'], ['en', 'English']].forEach(function (l) {
            lang.append(h('button', { type: 'button', 'aria-pressed': last.lang === l[0] ? 'true' : 'false', onclick: function () {
                if (last.lang === l[0]) return;
                state.lang = l[0];
                run(Object.assign({}, last, { lang: l[0] }));
            } }, l[1]));
        });
        function dl(kind, text) { var b = h('button', { type: 'button', class: 'an-btn', onclick: function () { download(kind, b); } }, text); return b; }
        var flow = h('div', { class: 'an-flow' });
        rep.flow.rows.forEach(function (r) { flow.append(h('span', {}, r[0] + ': ', h('b', {}, String(r[1])))); });
        var head = h('div', { class: 'an-card' }, h('div', { class: 'an-bar' }, h('h3', { class: 'text-sm font-semibold text-slate-900' }, rep.title),
            h('div', { class: 'an-bar' }, hidePanel(), lang, rep.tables.length ? h('span', {}, dl('docx', 'Word indir'), ' ', dl('xlsx', 'Excel indir')) : null)), h('div', { class: 'an-note' }, flow));
        if (rep.flow.missing.length) {
            head.append(h('p', { class: 'an-note' }, (last.lang === 'en' ? 'Missing values: ' : 'Eksik değer: ') + rep.flow.missing.map(function (m) { return m[0] + ' ' + m[1]; }).join(', ')));
        }
        var parts = [head];
        if (rep.warnings.length) parts.push(h.apply(null, ['div', { class: 'an-warn' }].concat(rep.warnings.map(function (t) { return h('div', {}, t); }))));
        if (rep.figures.length) parts.push(h.apply(null, ['div', { class: 'an-figs' }].concat(rep.figures.map(figure))));
        rep.tables.forEach(function (t) { parts.push(table(t)); });
        // Tablo 1 ve testlerde önce tablo gelsin
        if (rep.tables.length && last.mode !== 'describe' && rep.figures.length) { var fig = parts.splice(rep.warnings.length ? 2 : 1, 1)[0]; parts.push(fig); }
        out.replaceChildren.apply(out, parts);
        out.querySelectorAll('.an-plot').forEach(function (p) { p.paint(); });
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
        var card = h('div', { class: 'an-card' }, h('h4', { class: 'text-xs font-semibold text-slate-900 mb-2' }, t.title), h('div', { class: 'an-scroll' }, h('table', { class: 'an-table' + (t.head.length > 6 ? ' many' : '') }, h('thead', {}, head), body)));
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
        }
    };
    var chosenStyle = {};
    function figure(f, index) {
        var plot = h('div', { class: 'an-plot' }), styles = STYLES[f.kind], style = styles && (chosenStyle[f.kind] || styles.tr[0][0]);
        plot.paint = function () { var d = DRAW[f.kind](f, style); Plotly.react(plot, d[0], d[1], { responsive: true, displayModeBar: false }); };
        function save(format) {
            var d = DRAW[f.kind](f, style);
            Plotly.downloadImage({ data: d[0], layout: d[1] }, { format: format, width: 900, height: 620, scale: format === 'png' ? 4 : 1, filename: 'bklabs-' + last.mode + '-' + (index + 1) + '-' + last.lang });
        }
        return h('div', { class: 'an-card' }, h('div', { class: 'an-bar' },
            styles ? h('div', { style: 'width: 11rem' }, select(styles[last.lang], style, function (x) { style = chosenStyle[f.kind] = x; plot.paint(); }, { 'aria-label': 'Grafik türü' })) : h('span'),
            h('span', {}, h('button', { type: 'button', class: 'an-btn', onclick: function () { save('png'); } }, 'PNG'), ' ', h('button', { type: 'button', class: 'an-btn', onclick: function () { save('svg'); } }, 'SVG'))), plot);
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
        out.replaceChildren(h('div', { class: 'an-card an-hint text-xs' }, S.variables.some(function (v) { return !reason(v); })
            ? 'Soldan değişkenleri seçip “Analiz et” deyin.' : 'Bu çalışmada analiz edilebilecek sayısal veya tek seçimli değişken yok.'));
    }
    draw(); hello();
})();
