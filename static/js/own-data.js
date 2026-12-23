/* Kendi verim: dosya, sütunlar ve kontrol adımları. Dosya yalnızca bu sekmenin belleğinde durur; tarayıcıya veya sunucuya
   yazılmaz. Okuma: own-read.js, hazırlık: own-prep.js, analiz ekranı: analysis.js (startAnalysis). */
(function () {
    'use strict';
    var SETUP = JSON.parse(document.getElementById('own-setup').textContent), MANY = 30;
    var body = document.getElementById('own-body'), steps = document.getElementById('own-steps'), view = document.getElementById('own-view'), fileBox = document.getElementById('own-file');
    var file = null, sheet = 0, header = 0, table = null, answers = {}, step = 1, agreed = false, sample = false, open = {}, query = '', made = '', checked = null, listed = 0;

    function h(tag, attrs) {
        var el = document.createElement(tag);
        Object.keys(attrs || {}).forEach(function (k) {
            var v = attrs[k];
            if (k.slice(0, 2) === 'on') el.addEventListener(k.slice(2), v);
            else if (v === true) el.setAttribute(k, '');
            else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v);
        });
        for (var i = 2; i < arguments.length; i++) [].concat(arguments[i]).forEach(function (c) { if (c !== null && c !== undefined && c !== false && c !== '') el.append(c); });
        return el;
    }
    function button(text, on, cls, more) { return h('button', Object.assign({ type: 'button', class: cls || 'ui-btn', onclick: on }, more), text); }
    function link(text, on) { return button(text, on, 'ui-link', { style: 'font-size: 15px' }); }
    function save(blob, name) { var a = h('a', { href: URL.createObjectURL(blob), download: name }); document.body.append(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 10000); }

    // ---- sayfadan ayrılma ----
    window.addEventListener('beforeunload', function (e) { if (file && !sample) { e.preventDefault(); e.returnValue = ''; } });
    window.addEventListener('pagehide', function () { file = table = checked = null; });
    window.addEventListener('pageshow', function (e) { if (e.persisted) location.reload(); });

    function forget() {
        if (file && !sample && !confirm('Yüklediğiniz dosya ve hazırlık bu sayfadan silinecek. Devam edilsin mi?')) return;
        file = table = checked = null; answers = {}; open = {}; query = ''; made = ''; sample = false;
        view.replaceChildren(); go(1);
    }
    function go(n) {
        step = n;
        view.hidden = n !== 4; body.hidden = n === 4; steps.hidden = n === 4;
        steps.replaceChildren.apply(steps, ['Dosya', 'Sütunlar', 'Kontrol'].map(function (t, i) {
            return button((i + 1) + '. ' + t, function () { if (step !== i + 1) go(i + 1); }, 'ui-tab', { 'aria-current': step === i + 1 ? 'step' : null, 'aria-selected': step === i + 1 ? 'true' : null, disabled: i > 0 && !file });
        }));
        fileBox.hidden = !file || n === 1;
        if (file && n > 1) fileBox.replaceChildren(h('div', { style: 'font-weight: 600; overflow-wrap: anywhere' }, file.name), h('div', { class: 'ui-muted', style: 'font-size: 15px' }, table.n + ' hasta, ' + table.cols.length + ' sütun'),
            h('div', { class: 'ui-set', style: 'gap: 0 20px' }, n === 4 ? link('Hazırlığa dön', function () { go(3); }) : null, link('Başka dosya', forget)));
        if (n === 1) (file ? preview : choose)();
        if (n === 2) columns();
        if (n === 3) control();
        window.scrollTo(0, 0);
        window.dispatchEvent(new Event('resize'));
    }

    // ---- 1. dosya ----
    async function take(f, isSample, status) {
        status.textContent = 'Dosya okunuyor…';
        try {
            var got = await OwnRead.read(f);
            file = got; sample = isSample; answers = {}; open = {}; query = ''; made = ''; view.replaceChildren();
            sheet = 0; pickSheet(0); go(1);
        } catch (e) { status.textContent = ''; status.className = 'ui-error'; status.textContent = e.shown ? e.message : 'Dosya okunamadı.'; }
    }
    function pickSheet(i) { sheet = i; header = file.kind === 'sav' ? 0 : OwnPrep.guessHeader(file.sheets[i]); build(); }
    function build() { table = OwnPrep.table(file.sheets[sheet], header); answers = {}; open = {}; made = ''; }
    async function trySample(status) {
        try {
            var r = await fetch(SETUP.sample);
            if (!r.ok) throw new Error();
            await take(new File([await r.blob()], SETUP.sample.split('/').pop()), true, status);
        } catch (e) { status.textContent = 'Örnek dosya açılamadı. Biraz sonra yeniden deneyin.'; }
    }
    function choose() {
        var status = h('div', { role: 'status' }), input = h('input', { type: 'file', accept: '.xlsx,.csv,.txt,.tsv,.sav,.zsav', hidden: true, onchange: function () { if (input.files[0]) take(input.files[0], false, status); input.value = ''; } });
        var left, sampleLink = h('a', { class: 'ui-link', style: 'font-size: 15px', href: SETUP.sample, download: true }, 'Örnek Excel’i indir');
        if (SETUP.demo) {
            left = h('section', {}, h('div', { class: 'own-drop ready' }, h('b', {}, 'Örnek dosyayla deneyin'), h('div', { class: 'ui-muted', style: 'font-size: 15px' }, 'Demoda dosya yüklenmez. Kendi hesabınızla Excel (.xlsx), CSV veya SPSS (.sav) yükleyebilirsiniz.'),
                button('Örnek dosyayla dene', function () { trySample(status); }, 'ui-btn ui-btn-main'), status), h('div', {}, sampleLink));
        } else {
            var pick = button('Dosya seç', function () { input.click(); }, 'ui-btn ui-btn-main'), zone = h('div', { class: 'own-drop' }, h('b', {}, 'Dosyayı buraya bırakın'),
                h('div', { class: 'ui-muted', style: 'font-size: 15px' }, 'Excel (.xlsx), CSV veya SPSS (.sav). En çok 5 MB ve 10.000 satır.'), pick, status, input);
            var box = h('input', { type: 'checkbox', class: 'ui-check', onchange: function () { agreed = box.checked; ready(); } });
            var ready = function () { box.checked = agreed; pick.disabled = !agreed; zone.classList.toggle('ready', agreed); status.className = ''; status.textContent = agreed ? '' : 'Önce yukarıdaki kutuyu işaretleyin'; };
            zone.addEventListener('dragover', function (e) { e.preventDefault(); if (agreed) zone.classList.add('over'); });
            zone.addEventListener('dragleave', function () { zone.classList.remove('over'); });
            zone.addEventListener('drop', function (e) { e.preventDefault(); zone.classList.remove('over'); if (agreed && e.dataTransfer.files[0]) take(e.dataTransfer.files[0], false, status); });
            left = h('section', {}, h('label', { class: 'own-ok' }, box, h('span', {}, 'Bu dosyada hastaların kimlik bilgisi yok ve bu veriyi kullanma yetkim var.')), zone,
                h('div', { class: 'ui-set', style: 'gap: 0 26px' }, link('Örnek dosyayla dene', function () { trySample(status); }), sampleLink));
            ready();
        }
        body.replaceChildren(h('div', { class: 'own-two' }, left, guide()));
    }
    // Dosya kutunun dışına bırakılırsa tarayıcı sayfadan ayrılmasın
    ['dragover', 'drop'].forEach(function (n) { window.addEventListener(n, function (e) { e.preventDefault(); }); });

    function guide() {
        function mini(rows, bad) {
            return h('div', { class: 'an-scroll' }, h('table', { class: 'own-mini' }, rows.map(function (r, i) {
                return h('tr', {}, r.map(function (x, j) { return h(i ? 'td' : 'th', { class: bad && bad[i] && bad[i].indexOf(j) >= 0 ? 'bad' : null }, x); }));
            })));
        }
        return h('section', {}, h('h2', { class: 'ui-h2', style: 'margin-bottom: 12px' }, 'Dosyanızı hazırlarken'),
            h('ul', { class: 'own-rules' }, [['İlk satır sütun adları', 'Üstte başlık veya birleştirilmiş hücre olmasın.'], ['Her satır bir hasta', '3. ay ölçümü yeni satıra değil, yeni sütuna yazılır.'], ['Var için 1, yok için 0', 'Boş hücre “yok” değil, eksik veri sayılır.'],
                ['Her hücrede tek bilgi', '120/80 yerine iki ayrı sütun kullanın.'], ['Sayı sütununda yalnızca sayı', 'Birimi hücreye değil sütun adına yazın.'], ['Kimlik bilgisi yok', 'Ad, T.C. no, telefon, e-posta ve adres sütunlarını silin.']].map(function (r) { return h('li', {}, h('b', {}, r[0]), h('div', {}, r[1])); })),
            h('div', { style: 'margin: 24px 0 4px; font-size: 15px; font-weight: 600; color: #0b7a52' }, 'Doğru'),
            mini([['no', 'diyabet', 'sistolik', 'diyastolik', 'kreatinin (mg/dL)', 'kreatinin_3ay (mg/dL)'], ['1', '1', '120', '80', '1,1', '1,0'], ['2', '0', '135', '85', '1,4', ''], ['3', '0', '110', '70', '0,9', '0,9']]),
            h('div', { style: 'margin: 18px 0 4px; font-size: 15px; font-weight: 600; color: var(--danger)' }, 'Yanlış'),
            mini([['Ad Soyad', 'Diyabet', 'Tansiyon', 'Kreatinin'], ['A. Yılmaz', 'var', '120/80', '1,1 mg/dL'], ['A. Yılmaz', '', '118/76', '3. ay: 1,0']], { 0: [0], 1: [0, 1, 2, 3], 2: [0, 1, 2, 3] }));
    }
    function preview() {
        var s = file.sheets[sheet], sav = file.kind === 'sav', names = table.cols, show = names.slice(0, 8), status = h('span', { class: 'ui-muted', style: 'font-size: 15px' }, 'İlk 5 satır gösteriliyor. Dosya şu an yalnızca tarayıcınızda.');
        function field(id, label, list, value, set) {
            var sel = h('select', { id: id, class: 'ui-input', style: 'min-width: 200px; max-width: 100%', onchange: function () { set(+sel.value); go(1); } }, list.map(function (x, i) { return h('option', { value: i }, x); }));
            sel.value = value;
            return h('div', {}, h('label', { class: 'ui-label', for: id }, label), sel);
        }
        var good = table.n >= 2 && table.cols.length > 0;
        body.replaceChildren(h('div', { class: 'ui-row' }, h('h2', { class: 'ui-h2', style: 'overflow-wrap: anywhere' }, file.name + ' ', h('span', { class: 'ui-muted', style: 'font-weight: 400; font-size: 15px' }, table.n + ' satır, ' + names.length + ' sütun')), link('Başka dosya seç', forget)),
            sav ? '' : h('div', { class: 'ui-set', style: 'gap: 16px 24px; align-items: flex-end' }, file.kind === 'xlsx' ? field('own-sheet', 'Excel sayfası', file.sheets.map(function (x) { return x.name; }), sheet, pickSheet) : null,
                field('own-header', 'Sütun adları hangi satırda?', s.nums.slice(0, 10).map(function (n) { return n + '. satır'; }), header, function (i) { header = i; build(); })),
            h('div', { class: 'an-scroll' }, h('table', { class: 'own-view' }, h('tr', {}, show.map(function (c) { return h('th', {}, c.name); }), names.length > 8 ? h('th', { style: 'font-weight: 400; color: var(--ink-2)' }, '+' + (names.length - 8) + ' sütun') : null),
                [0, 1, 2, 3, 4].filter(function (i) { return i < table.n; }).map(function (i) { return h('tr', {}, show.map(function (c) { return h('td', {}, c.cells[i] ? c.cells[i].k === 'n' ? c.cells[i].s.replace('.', ',') : c.cells[i].k === 'd' ? c.cells[i].s.split('-').reverse().join('.') : c.cells[i].s : ''); }), names.length > 8 ? h('td') : null); }))),
            good ? '' : h('p', { class: 'ui-error' }, 'Seçilen satırın altında yeterli veri yok. Başka bir satır veya sayfa seçin.'),
            h('div', { class: 'ui-row' }, status, button('Sütunlara geç', function () { go(2); }, 'ui-btn ui-btn-main', { disabled: !good })));
    }

    // ---- 2. sütunlar ----
    var TYPES = [['numeric', 'Sayı'], ['single_choice', 'Kategori'], ['date', 'Tarih'], ['text', 'Metin']];
    var UNUSED = { patient: 'Hasta numarası. Analize girmez ve sunucuya gönderilmez; yalnızca yinelenen hastayı bulmak için bakılır.', text: 'Serbest metin analiz edilemez.', empty: 'Bütün hücreleri boş.', single: 'Bütün hastalarda aynı değer var.' };
    function columns() {
        var ids = table.cols.filter(function (c) { return c.id && !c.cleared; }), objected = table.cols.filter(function (c) { return c.id && c.cleared; });
        var list = table.cols.filter(OwnPrep.isOpen), rest = table.cols.filter(function (c) { return !(c.id && (c.id.sure || !c.cleared)) && c.reason; }), simple = list.length > MANY;
        var status = h('span', { role: 'status', class: 'ui-muted' }), next = button('Kontrole geç', function () { go(3); }, 'ui-btn ui-btn-main'), all = link('', function () { var on = !list.some(OwnPrep.isUsed); list.forEach(function (c) { c.use = on; }); columns(); });
        function tell() {
            var n = list.filter(OwnPrep.isUsed).length;
            status.textContent = n + ' sütun seçili, ' + table.n + ' hasta'; next.disabled = !n; all.textContent = n ? 'Hiçbirini seçme' : 'Hepsini seç';
        }
        var rows = list.map(function (c) { return row(c, simple, tell); }), none = h('p', { class: 'ui-muted', hidden: true }, 'Bu adla sütun yok.');
        var search = h('input', { type: 'search', class: 'ui-input', placeholder: 'Sütun ara', 'aria-label': 'Sütun ara', value: query, oninput: filter });
        function filter() {
            var found = 0; query = search.value; var q = query.trim().toLocaleLowerCase('tr');
            list.forEach(function (c, i) { var ok = (c.name + ' ' + c.label).toLocaleLowerCase('tr').indexOf(q) >= 0; rows[i].hidden = !ok; if (ok) found++; });
            none.hidden = !!found || !list.length;
        }
        var head = simple ? ['', 'Sütun', 'Tür', 'Örnek değerler', 'Eksik', ''] : ['', 'Dosyadaki adı', 'Tabloda görünecek ad', 'Birim', 'Tür', 'Örnek değerler', 'Eksik'];
        body.replaceChildren.apply(body, [
            ids.length + objected.length ? h('section', { class: 'own-id' }, ids.length ? 'Kimlik bilgisi olabilecek ' + ids.length + ' sütun çıkarıldı. Bu sütunlar sunucuya gönderilmez.' : 'Kimlik bilgisi olmadığını belirttiğiniz sütunlar:', ids.concat(objected).map(function (c) {
                return h('div', {}, h('b', {}, c.name), h('span', {}, c.cleared ? 'Kimlik bilgisi olmadığını belirttiniz.' + (c.reason === 'text' ? ' Metin olduğu için yine de analize girmez.' : '') : c.id.why),
                    c.id.sure ? null : link(c.cleared ? 'Geri al' : 'Bu kimlik bilgisi değil', function () { c.cleared = !c.cleared; columns(); }));
            })) : '',
            h('div', { class: 'ui-row' }, h('h2', { class: 'ui-h2' }, 'Kullanılacak sütunlar'), h('div', { class: 'ui-set', style: 'gap: 8px 20px' }, all, search)),
            simple ? h('p', { class: 'ui-hint', style: 'margin-top: -14px' }, 'Adını, birimini, türünü veya kategori etiketlerini değiştirmek için satırdaki “Düzenle”ye basın.') : '',
            list.length ? h('div', { class: 'own-list' + (simple ? ' simple' : '') }, h('div', {}, h('div', { class: 'own-grid own-head' }, head.map(function (t) { return h('span', { class: simple && !t ? 'act' : null, style: simple && t === 'Eksik' ? 'text-align: right' : null }, t); })), rows, none)) : h('p', { class: 'ui-muted' }, 'Analize girebilecek sütun yok.'),
            rest.length ? h('section', {}, h('h2', { class: 'ui-h2', style: 'margin-bottom: 6px' }, 'Kullanılmayanlar'), rest.map(function (c) {
                return h('div', { class: 'ui-line', style: 'font-size: 15px' }, h('span', { style: 'min-width: 130px; font-weight: 600' }, c.name), h('span', { class: 'ui-muted', style: 'flex: 1 1 260px' }, UNUSED[c.reason]),
                    c.reason === 'empty' || c.reason === 'single' || (c.reason === 'patient' && /protokol|dosya/i.test(c.name)) ? null : link('Yine de kullan', function () { OwnPrep.setType(c, c.type === 'text' ? 'single_choice' : c.type); open[c.i] = true; columns(); }));
            })) : '',
            h('div', { class: 'ui-row own-foot' }, status, h('div', { class: 'ui-set' }, button('Geri', function () { go(1); }), next))
        ].filter(Boolean));
        tell(); filter();
    }
    function row(c, simple, tell) {
        var el = h('div', { class: 'own-row' });
        function draw() {
            var huge = OwnPrep.tooMany(c), on = OwnPrep.isUsed(c), box = h('input', { type: 'checkbox', class: 'ui-check', 'aria-label': c.name + ' kullanılsın', disabled: huge || c.type === 'text', onchange: function () { c.use = box.checked; draw(); tell(); } });
            box.checked = on; el.className = 'own-row' + (on ? '' : ' off');
            var name = h('input', { type: 'text', class: 'ui-input wide', maxlength: 120, 'aria-label': c.name + ': görünecek ad', value: c.label, oninput: function () { c.label = name.value; } });
            var unit = c.type === 'numeric' ? h('input', { type: 'text', class: 'ui-input', maxlength: 20, 'aria-label': c.name + ': birim', value: c.unit, oninput: function () { c.unit = unit.value; } }) : '';
            var type = h('select', { class: 'ui-input', 'aria-label': c.name + ': tür', onchange: function () { OwnPrep.setType(c, type.value); c.reason = ''; if (type.value !== 'text') c.use = true; draw(); tell(); } }, TYPES.map(function (t) { return h('option', { value: t[0] }, t[1]); }));
            type.value = c.type;
            var src = h('span', { class: 'src', title: c.name }, c.name), eg = h('span', { class: 'eg', title: c.samples.join('; ') }, c.samples.join('; ')), miss = h('span', { class: 'miss' }, c.missing ? String(c.missing) : '');
            var line = simple ? h('div', { class: 'own-grid' }, box, src, h('span', {}, TYPES.filter(function (t) { return t[0] === c.type; })[0][1]), eg, miss, button(open[c.i] ? 'Kapat' : 'Düzenle', function () { open[c.i] = !open[c.i]; draw(); }, 'ui-act ui-act-main', { 'aria-expanded': open[c.i] ? 'true' : 'false', 'aria-label': c.name + ': düzenle' }))
                : h('div', { class: 'own-grid' }, box, src, name, unit || h('span'), type, eg, miss);
            var more = [];
            if (simple && open[c.i]) more.push(h('div', { class: 'own-more' }, h('label', {}, 'Ad', name), unit ? h('label', {}, 'Birim', unit) : null, h('label', {}, 'Tür', h('span', { style: 'width: 130px' }, type))));
            if (huge) more.push(h('div', { class: 'own-more', style: 'color: var(--amber)' }, OwnPrep.options(c).length + ' farklı değer var; en çok ' + OwnPrep.MAX_LEVELS + ' kategori olabilir. Türünü Sayı yapın veya bu sütunu kullanmayın.'));
            else if (on && c.type === 'single_choice' && !c.list && (!simple || open[c.i])) more.push(labels());
            el.replaceChildren.apply(el, [line].concat(more));
        }
        function labels() {
            var opts = OwnPrep.options(c), sorted = h('input', { type: 'checkbox', class: 'ui-check', onchange: function () { c.ordered = sorted.checked; draw(); } });
            sorted.checked = c.ordered;
            function forward(i) { var ks = opts.map(function (o) { return o.key; }); ks.splice(i - 1, 0, ks.splice(i, 1)[0]); c.order = ks; draw(); }
            return h('div', { class: 'own-more' }, opts.map(function (o, i) {
                var coded = o.coded, input = h('input', { type: 'text', class: 'ui-input', maxlength: 120, 'aria-label': c.name + ' ' + o.key + ': etiket', value: o.label, oninput: function () { c.labels[o.key] = input.value; } });
                return h('span', { class: 'ui-set', style: 'gap: 4px' }, c.ordered && i ? button('↤', function () { forward(i); }, 'ui-act ui-act-main', { title: 'Öne al', 'aria-label': o.key + ': öne al' }) : null, h('label', {}, coded ? h('span', {}, o.key.replace('.', ',') + ' =') : null, input));
            }), opts.length > 2 ? h('label', {}, sorted, 'Sıralı') : null);
        }
        draw();
        return el;
    }

    // ---- 3. kontrol ----
    function control() {
        checked = OwnPrep.check(table, answers); listed = checked.list.length;
        var r = checked, n = r.left, status = n ? 'Başlamak için ' + n + ' konuyu daha yanıtlayın' : r.vars.length ? table.n + ' hasta, ' + r.vars.length + ' değişken hazır' : 'Analize girecek sütun kalmadı';
        function notes(title, items) { return h('section', {}, h('h2', { class: 'ui-h2', style: 'margin-bottom: 4px' }, title), items.length ? items.map(function (x) { return h('div', {}, h('b', { style: 'font-weight: 600' }, x[0] + ': '), x[1]); }) : h('p', { class: 'ui-muted', style: 'margin: 8px 0 0; font-size: 15px' }, 'Yok.')); }
        body.replaceChildren(
            h('section', {}, h('div', { class: 'ui-row' }, h('h2', { class: 'ui-h2' }, 'Yanıtınız gerekenler ', h('span', { style: 'font-weight: 400; font-size: 15px; color: ' + (n ? 'var(--amber)' : 'var(--ink-2)') }, !r.questions.length ? 'yok' : n ? n + ' tanesi bekliyor' : 'hepsi yanıtlandı')), listed ? link('Satır listesini indir', rowList) : null),
                r.questions.map(function (q) {
                    var many = q.rows.length > 6;
                    return h('div', { class: 'own-q' + (q.answer ? ' done' : '') }, h('div', {}, h('b', {}, q.name + ': '), q.text,
                        q.rows.length ? h('div', { class: 'own-cells' }, q.rows.slice(0, 6).map(function (x) { return h('span', {}, x[0] ? h('i', {}, 'Satır ' + x[0] + ': ') : null, x[1].slice(0, 60)); }), many ? h('i', {}, 've ' + (q.rows.length - 6) + (q.rows[0][0] ? ' satır daha' : ' yazım daha')) : null) : null,
                        q.note ? h('p', {}, q.note) : null),
                        h('div', { class: 'acts', role: 'group', 'aria-label': q.name + ': ' + q.text }, q.options.map(function (o) {
                            return button(o[1], function () {
                                answers[q.id] = q.answer === o[0] ? '' : o[0];
                                var top = window.scrollY; control(); window.scrollTo(0, top);
                                var again = body.querySelector('[data-q="' + CSS.escape(q.id + '=' + o[0]) + '"]'); if (again) again.focus({ preventScroll: true });
                            }, '', { 'aria-pressed': q.answer === o[0] ? 'true' : 'false', 'data-q': q.id + '=' + o[0], class: null });
                        })));
                })),
            h('div', { class: 'own-notes' }, notes('Kendiliğinden düzeltilenler', r.fixed), notes('Bilginiz olsun', r.info)),
            h('div', { class: 'ui-row own-foot' }, h('span', { role: 'status', style: n ? 'color: var(--amber)' : 'color: var(--ink-2)' }, status), h('div', { class: 'ui-set' }, button('Geri', function () { go(2); }), button('Analize başla', start, 'ui-btn ui-btn-main', { disabled: n > 0 || !r.vars.length }))));
    }
    function rowList() {
        function cell(x) { x = String(x); if (/^[=@\t\r]|^[+-](?![\d.,])/.test(x)) x = "'" + x; return '"' + x.replace(/"/g, '""') + '"'; }
        save(new Blob(['\ufeff' + [['Sütun', 'Satır', 'Hücredeki değer', 'Konu']].concat(checked.list).map(function (r) { return r.map(cell).join(';'); }).join('\r\n')], { type: 'text/csv;charset=utf-8' }), 'kontrol-listesi.csv');
    }

    // ---- analiz ----
    function start() {
        var cols = OwnPrep.columns(checked), mark = JSON.stringify(cols), s = file.sheets[sheet], twice = {};
        table.cols.forEach(function (c) { twice[c.src] = (twice[c.src] || 0) + 1; });
        cols.forEach(function (c) { if (twice[c.name] > 1) c.name = ''; });
        if (mark === made && view.childNodes.length) { go(4); return; }      // hazırlık değişmediyse analiz olduğu gibi durur
        made = mark;
        var info = { name: file.name, kind: file.kind, sheet: s.name, header: file.kind === 'sav' ? 1 : s.nums[header], sep: file.csv ? file.csv.sep : '', encoding: file.csv ? file.csv.encoding : '', epoch1904: !!file.epoch1904, rows: table.n }, byId = {};
        cols.forEach(function (c) { byId[c.id] = c; });
        /** İsteğe yalnızca o analizde geçen sütunlar eklenir */
        function pack(request) {
            var ids = {};
            (function walk(x) { if (x && typeof x === 'object') { if (typeof x.var === 'number' || /^\d+$/.test(x.var)) ids[x.var] = true; Object.keys(x).forEach(function (k) { walk(x[k]); }); } })(request);
            return Object.assign({}, request, { file: Object.assign({}, info, { columns: Object.keys(ids).filter(function (i) { return byId[i]; }).map(function (i) { return byId[i]; }) }) });
        }
        view.replaceChildren(document.getElementById('own-view-tpl').content.cloneNode(true));
        go(4);
        startAnalysis({ base: '/kendi-verim', own: true, space: '', pack: pack, visits: [{ id: 1, name: '' }], examples: {},
            variables: cols.map(function (c) { return { id: c.id, label: c.label, unit: c.unit, section: 'Dosyadaki sütunlar', type: c.type, visits: [1], ordered: c.ordered, options: c.options.map(function (o) { return [o.code, o.label]; }) }; }) });
    }
    go(1);
})();
