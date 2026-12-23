/* Kendi verim: okunan dosyanın hazırlanması. Kimlik denetimi, sütun türü tahmini, sorunların bulunması ve temiz sütunların
   kurulması. Ekrana dokunmaz (ekran: own-data.js); tests/scripts/own_prep.test.js Node ile dener. */
var OwnPrep = (function () {
    'use strict';
    var Read = typeof OwnRead !== 'undefined' ? OwnRead : require('./own-read.js');
    var MAX_LEVELS = 30;
    var EMPTY = { 'na': 1, 'n/a': 1, '#n/a': 1, 'null': 1, 'nan': 1, '.': 1, '#yok': 1 };
    function lower(t) { return String(t).toLocaleLowerCase('tr'); }
    function fold(t) { return lower(t).replace(/[ıîïíì]/g, 'i').replace(/ş/g, 's').replace(/ğ/g, 'g').replace(/[üúùû]/g, 'u').replace(/[öóòô]/g, 'o').replace(/ç/g, 'c').replace(/[âáàä]/g, 'a').normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }
    function words(t) { return fold(String(t).replace(/([a-zçğışöü])([A-ZÇĞİŞÖÜ])/g, '$1 $2')).split(/[^a-z0-9]+/).filter(Boolean); }
    function distinct(list) { return Array.from(new Set(list)); }
    function count(list) { var m = new Map(); list.forEach(function (x) { m.set(x, (m.get(x) || 0) + 1); }); return m; }

    // ---- tablo ----
    /** Hücreyi metne çevirir. kind: n sayı hücresi, d tarih hücresi, t metin, e Excel hatası */
    function cell(x) {
        if (x === null || x === undefined) return null;
        if (x instanceof Read.Day) return x.iso ? { s: x.iso, k: 'd' } : null;
        if (x instanceof Read.Bad) return { s: x.text, k: 'e' };
        if (typeof x === 'number') return isFinite(x) ? { s: String(x), k: 'n' } : null;
        var s = String(x).replace(/\u00a0/g, ' '), t = s.trim();
        return t ? { s: t, k: 't', cut: t.length !== s.length } : null;
    }
    function shown(x) { var c = cell(x); return c ? c.k === 'd' ? dayText(c.s) : c.k === 'n' ? c.s.replace('.', ',') : c.s : ''; }
    function dayText(iso) { return iso.slice(8, 10) + '.' + iso.slice(5, 7) + '.' + iso.slice(0, 4); }
    /** Başlık satırı tahmini: ilk satırlar içinde yeterince dolu ve çoğu metin olan ilk satır. */
    function guessHeader(sheet) {
        var top = sheet.rows.slice(0, 15), full = top.map(function (r) { return r.filter(function (x) { return cell(x); }).length; }), wide = Math.max.apply(null, full);
        for (var i = 0; i < Math.min(top.length, 10); i++) {
            var text = top[i].filter(function (x) { return typeof x === 'string' && x.trim() && !readNumber(x.trim(), {}); }).length;
            if (full[i] >= wide * .6 && text >= full[i] * .6) return i;
        }
        return 0;
    }
    function letters(i) { var s = ''; i++; while (i) { s = String.fromCharCode(65 + (i - 1) % 26) + s; i = Math.floor((i - 1) / 26); } return s; }
    function table(sheet, header) {
        var rows = sheet.rows.slice(header + 1), nums = sheet.nums.slice(header + 1), width = 0, seen = {}, cols = [], head = sheet.columns ? null : sheet.rows[header];
        if (sheet.columns) { rows = sheet.rows; nums = sheet.nums; }
        rows.concat(head ? [head] : []).forEach(function (r) { width = Math.max(width, r.length); });
        for (var i = 0; i < width; i++) {
            var info = sheet.columns && sheet.columns[i], cells = rows.map(function (r) { return cell(r[i]); }), c0 = head && cell(head[i]);
            var raw = info ? info.name : c0 ? c0.s : '', name = raw.replace(/\s+/g, ' ') || 'Sütun ' + letters(i);
            if (!raw && cells.every(function (c) { return !c; })) continue;
            if (seen[name]) name += ' (' + (++seen[name]) + ')'; else seen[name] = 1;
            cols.push({ i: i, src: raw, name: name, cells: cells, info: info || null });
        }
        var t = { cols: cols, nums: nums, n: rows.length };
        cols.forEach(function (c) { guess(c, t); });
        return t;
    }

    // ---- kimlik bilgisi ----
    function validTc(s) {
        if (!/^[1-9]\d{10}$/.test(s)) return false;
        var d = s.split('').map(Number), odd = d[0] + d[2] + d[4] + d[6] + d[8], even = d[1] + d[3] + d[5] + d[7];
        return ((odd * 7 - even) % 10 + 10) % 10 === d[9] && (odd + even + d[9]) % 10 === d[10];
    }
    var PHONE = /(?:^|[^\d.,])(?:\+?90|0)?[ (]*5\d{2}[) ]*[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?![\d.,]*\d)/, MAIL = /[^\s@<>;,]+@[^\s@<>;,]+\.[a-z]{2,}/i;
    var NAMES = new Set(('ahmet mehmet mustafa ali huseyin hasan ibrahim ismail osman yusuf murat omer ramazan halil suleyman abdullah mahmut recep salih fatih kadir emre hakan adem kemal yasar bekir musa metin orhan burak ' +
        'serkan furkan gokhan onur ugur volkan tolga cem can deniz selim sinan tuncay erkan ercan bulent cengiz levent erdal ilhan fikret nuri cemal sukru riza baris kaan arda eren kerem enes emir yigit ' +
        'fatma ayse emine hatice zeynep elif meryem serife zehra sultan hanife merve havva zeliha esra fadime ozlem hacer yasemin hulya melek leyla sevgi gulsen songul sibel dilek kubra aysel sevim nurcan tugba busra seda ' +
        'pinar gamze ebru derya gul nur aynur nermin nuray filiz gonul sema meral selma perihan nesrin turkan melike rabia hilal ece irem beyza ozge cansu gizem asli').split(' '));
    var ID_WORDS = { ad: 'isim', adi: 'isim', soyad: 'isim', soyadi: 'isim', adsoyad: 'isim', isim: 'isim', ismi: 'isim', name: 'isim', surname: 'isim', firstname: 'isim', lastname: 'isim', adres: 'adres', adresi: 'adres', address: 'adres',
        tc: 'kimlik numarası', tckn: 'kimlik numarası', tcno: 'kimlik numarası', kimlik: 'kimlik numarası', telefon: 'telefon', telefonu: 'telefon', tel: 'telefon', gsm: 'telefon', cep: 'telefon', phone: 'telefon', eposta: 'e-posta', email: 'e-posta', mail: 'e-posta' };
    var NOT_PERSON = /^(ilac|ilaci|merkez|hastane|klinik|bolum|servis|ulke|sehir|il|ilce|etken|test|cihaz|marka|drug|file|hospital|center|centre|site|variable)$/;
    function identity(col) {
        var hit = '';
        col.cells.some(function (c) {
            if (!c || c.k === 'd' || c.k === 'e' || (c.k === 'n' && !/^\d+$/.test(c.s))) return false;
            var s = c.s;
            if (validTc(s) || (c.k === 't' && (s.match(/(?:^|[^\d.,])\d{11}(?!\d)/g) || []).some(function (x) { return validTc(x.replace(/\D/g, '')); }))) hit = 'T.C. kimlik numarası içeriyor, kullanılamaz.';
            else if (PHONE.test(s)) hit = 'Telefon numarası içeriyor, kullanılamaz.';
            else if (c.k === 't' && MAIL.test(s)) hit = 'E-posta adresi içeriyor, kullanılamaz.';
            return !!hit;
        });
        if (hit) return { sure: true, why: hit };
        var w = words(col.name), found = w.map(function (x) { return ID_WORDS[x]; }).filter(Boolean)[0];
        if (found === 'isim' && /degisken|alan|kisa/.test(w.join(' '))) found = '';
        if (/^t ?c( |$)/.test(w.join(' '))) found = found || 'kimlik numarası';
        if (/^e posta|e mail/.test(w.join(' '))) found = 'e-posta';
        if (found && !w.some(function (x) { return NOT_PERSON.test(x); })) return { sure: false, why: found === 'isim' ? 'Başlığı kişi adına benziyor.' : 'Başlığı ' + ({ adres: 'adres', telefon: 'telefon', 'e-posta': 'e-posta' }[found] || found) + ' bilgisine benziyor.' };
        var texts = col.cells.filter(function (c) { return c && c.k === 't'; }), persons = texts.filter(function (c) {
            var p = c.s.split(/\s+/);
            return p.length >= 2 && p.length <= 4 && NAMES.has(fold(p[0])) && p.every(function (x) { return /^[\p{L}.'-]+$/u.test(x); });
        }).length;
        if (persons >= 3 && persons >= texts.length * .4) return { sure: false, why: 'Hücreleri kişi adına benziyor.' };
        return null;
    }

    // ---- sayı ve tarih okuma ----
    var AMBIGUOUS = /^[-+]?[1-9]\d{0,2}([.,])\d{3}$/, BIG_DOT = /^[-+]?[1-9]\d{0,2}(\.\d{3})+(,\d+)?$/, BIG_COMMA = /^[-+]?[1-9]\d{0,2}(,\d{3})+(\.\d+)?$/;
    /** Sütundaki metinlere bakıp binlik ve ondalık ayırıcıyı bulur. ask: "1.234" gibi iki türlü okunabilen örnek */
    function numberMode(cells, answer) {
        var comma = false, dot = false, big = '', doubt = {};
        cells.forEach(function (c) {
            if (!c || c.k === 'd' || c.k === 'e') return;
            var s = c.s, m;
            if (c.k === 'n') return;
            if ((m = AMBIGUOUS.exec(s))) { doubt[m[1]] = doubt[m[1]] || s; return; }
            if (BIG_DOT.test(s)) { big = big || '.'; if (s.indexOf(',') > 0) comma = true; } else if (BIG_COMMA.test(s)) { big = big || ','; if (s.indexOf('.') > 0) dot = true; }
            else if (/^[-+]?\d*,\d+$/.test(s)) comma = true;
            else if (/^[-+]?\d*\.\d+$/.test(s)) dot = true;
        });
        var mode = { big: big, ask: '' };
        ['.', ','].forEach(function (sign) {
            if (!doubt[sign]) return;
            var own = sign === '.' ? dot : comma, other = sign === '.' ? comma : dot;
            if (big === sign || (other && !own)) mode.big = sign;
            else if (own && !other) return;
            else if (answer === 'big') mode.big = sign;
            else if (!mode.ask) mode.ask = doubt[sign];
        });
        return mode;
    }
    /** "1,24" -> {x: 1.24}; okunamazsa null */
    function readNumber(s, mode) {
        s = s.replace(/^\u2212/, '-');
        var t = s, how = '';
        if (mode.big && (mode.big === '.' ? BIG_DOT : BIG_COMMA).test(s)) { t = s.split(mode.big).join(''); how = 'big'; }
        if (/^[-+]?(\d+[.,]?\d*|[.,]\d+)(e[-+]?\d+)?$/i.test(t)) {
            if (t.indexOf(',') >= 0) { t = t.replace(',', '.'); how = how || 'comma'; }
            var x = Number(t);
            if (isFinite(x)) return { x: x, how: how };
        }
        return null;
    }
    var MONTH = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    function iso(y, m, d) { return m >= 1 && m <= 12 && d >= 1 && d <= MONTH[m - 1] && !(m === 2 && d === 29 && (y % 4 || (!(y % 100) && y % 400))) && y >= 1880 && y <= 2200 ? y + '-' + ('0' + m).slice(-2) + '-' + ('0' + d).slice(-2) : null; }
    /** Tarih metni -> { iso } | { a, b, y } (gün/ay sırası belirsiz) | null */
    function readDate(c, order) {
        if (c.k === 'd') return { iso: c.s };
        if (c.k === 'n' || /^\d{5}$/.test(c.s)) { var x = Number(c.s); return x >= 3654 && x < 109575 ? { iso: new Date((Math.floor(x) - 25569) * 86400000).toISOString().slice(0, 10), serial: true } : null; }
        var s = c.s.replace(/[ T]\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?( ?[ap]m)?$/i, ''), m = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/.exec(s);
        if (m) { var v = iso(+m[1], +m[2], +m[3]); return v && { iso: v }; }
        m = /^(\d{1,2})([-/.])(\d{1,2})\2(\d{4})$/.exec(s);
        if (!m) return null;
        var a = +m[1], b = +m[3], y = +m[4], dmy = iso(y, b, a), mdy = m[2] === '.' ? null : iso(y, a, b);
        if (!dmy && !mdy) return null;
        if (dmy && mdy && dmy !== mdy) { if (!order) return { doubt: true, dmy: dmy, mdy: mdy }; return { iso: order === 'mdy' ? mdy : dmy }; }
        if (order === 'mdy' && !mdy) return null;
        if (order === 'dmy' && !dmy) return null;
        return { iso: dmy || mdy, only: dmy === mdy || m[2] === '.' ? '' : dmy ? 'dmy' : 'mdy' };
    }
    /** Dosyadaki bütün tarih sütunlarına birlikte bakar: { order, ask } */
    function dateOrder(cols, answer) {
        var dmy = 0, mdy = 0, doubt = null;
        cols.forEach(function (col) {
            col.cells.forEach(function (c) {
                if (!c || c.k !== 't') return;
                var d = readDate(c);
                if (!d) return;
                if (d.only === 'dmy') dmy++;
                if (d.only === 'mdy') mdy++;
                if (d.doubt && !doubt) doubt = { text: c.s, dmy: d.dmy, mdy: d.mdy };
            });
        });
        if (dmy && !mdy) return { order: 'dmy' };
        if (mdy && !dmy) return { order: 'mdy' };
        if (!doubt) return { order: 'dmy' };
        return { order: answer || '', ask: doubt };
    }

    // ---- sütun türü tahmini ----
    var SHORT = { dm: 'DM', ht: 'HT', kah: 'KAH', kbh: 'KBH', koah: 'KOAH', af: 'AF', lvef: 'LVEF', ef: 'EF', bmi: 'BMI', vki: 'VKİ', nyha: 'NYHA', sbp: 'SBP', dbp: 'DBP', crp: 'CRP', bnp: 'BNP', inr: 'INR', ldl: 'LDL', hdl: 'HDL', gfr: 'GFR',
        egfr: 'eGFR', ast: 'AST', alt: 'ALT', wbc: 'WBC', plt: 'PLT', hb: 'Hb', hba1c: 'HbA1c', tsh: 'TSH', icd: 'ICD', crt: 'CRT', lvad: 'LVAD', sgk: 'SGK', mi: 'MI', svo: 'SVO', asa: 'ASA', bun: 'BUN', tg: 'TG', lab: 'Lab', ntprobnp: 'NT-proBNP' };
    // Türkçe harf kullanılmadan yazılmış sık sütun adları: görünecek ad düzgün gelsin
    var SPELL = { yas: 'yaş', yasi: 'yaşı', olum: 'ölüm', kayit: 'kayıt', gorulme: 'görülme', basinci: 'basıncı', basinc: 'basınç', agirlik: 'ağırlık', sure: 'süre', suresi: 'süresi', ilac: 'ilaç', tani: 'tanı', hastalik: 'hastalık', hastaligi: 'hastalığı',
        yatis: 'yatış', cikis: 'çıkış', dogum: 'doğum', nabiz: 'nabız', ates: 'ateş', tumor: 'tümör', nuks: 'nüks', baslangic: 'başlangıç', odem: 'ödem', degisim: 'değişim', olcum: 'ölçüm', evre: 'evre', ozgecmis: 'özgeçmiş', cap: 'çap', capi: 'çapı', kanama: 'kanama', yil: 'yıl', gun: 'gün', sinif: 'sınıf', sinifi: 'sınıfı' };
    var PATIENT = /^(no|sira|sira no|sno|s no|id|kod|kodu|hasta|hasta no|hasta id|hasta kodu|hasta numarasi|vaka|vaka no|vaka kodu|denek no|katilimci no|olgu no|case id|case no|record id|patient id|patient no|subject|subject id|protokol|protokol no|dosya|dosya no|kayit no|study id)$/;
    function nameParts(col) {
        var text = (col.info && col.info.label) || col.name, unit = '', m = /^(.*\S)\s*[([]([^()[\]]{1,15})[)\]]\s*$/.exec(text);
        if (m && /[%/°µμ]|^(kg|g|gr|mg|cm|mm|m|ml|l|dl|yıl|yil|ay|gün|gun|saat|dk|sn|ms|mmhg|bpm|iu|u|meq|mmol|ng|pg|kcal|year|years|day|days|month|months)\b/i.test(m[2])) { text = m[1]; unit = m[2]; }
        text = text.replace(/_+/g, ' ').replace(/\s+/g, ' ').trim();
        if (text === text.toLocaleLowerCase('tr') || text === text.toLowerCase()) {
            text = text.split(' ').map(function (w) { return SHORT[w.toLowerCase()] || SPELL[w] || w; }).join(' ').replace(/(^|\s)(\d{1,3})\s?(ay|hafta|yıl|yil|gün|gun)$/, function (all, a, b, c) { return a + b + '. ' + (SPELL[c] || c); });
            if (!SHORT[fold(text.split(' ')[0])]) text = text.charAt(0).toLocaleUpperCase('tr') + text.slice(1);
        }
        return { label: text.slice(0, 120), unit: unit };
    }
    var ALMOST = /^(?:[<>≤≥~=]+\s*)?[-+]?\d+(?:[.,]\d+)*\s*(?:%|[a-zµ/]{1,8})?$/i;      // "<0,01", "1,1 mg/dL"
    var LISTS = /\s*(?:[,;+/&\n]|\sve\s)\s*/, PAIR = /^\d+(?:[.,]\d+)?\s*[/\\]\s*\d+(?:[.,]\d+)?$/;
    function usable(c) { return c && c.k !== 'e' && !(c.k === 't' && EMPTY[lower(c.s)]); }
    /** "HT, DM" gibi: başka hücrelerde de geçen seçeneklerin birlikte yazılması */
    function isList(texts) {
        var many = texts.filter(function (s) { return s.split(LISTS).filter(function (p) { return /^\p{L}/u.test(p); }).length > 1; });
        if (many.length < Math.max(2, texts.length * .05)) return false;
        var parts = count([].concat.apply([], distinct(texts).map(function (s) { return distinct(s.split(LISTS).filter(Boolean).map(fold)); })));
        return parts.size <= 20 && Array.from(parts.values()).filter(function (k) { return k >= 2; }).length >= parts.size * .6 && many.some(function (s) { return s.split(LISTS).some(function (p) { return parts.get(fold(p)) > 1; }); });
    }
    function guess(col, t) {
        var names = nameParts(col), good = col.cells.filter(usable), texts = good.map(function (c) { return c.s; }), all = distinct(texts), w = words(col.name).join(' ');
        col.label = names.label; col.unit = names.unit; col.missing = t.n - good.length; col.ordered = false; col.labels = {}; col.order = null; col.use = true;
        col.id = identity(col); col.cleared = false; col.reason = '';
        var nums = good.map(function (c) { var x = c.k === 'd' ? null : readNumber(c.s, numberMode([c], 'big')); return x ? x.x : null; }), known = nums.filter(function (x) { return x !== null; });
        var dates = good.filter(function (c) { return c.k === 'd' || (c.k === 't' && !/^\d{5}$/.test(c.s) && readDate(c)); }).length, pairs = good.filter(function (c) { return c.k === 't' && PAIR.test(c.s); }).length;
        col.pair = pairs >= Math.max(1, good.length * .3); col.list = !col.pair && dates < good.length / 2 && isList(texts);
        var levels = distinct(known), whole = known.every(function (x) { return x === Math.floor(x); }), plain = levels.filter(function (x) { return CODES.indexOf(x) < 0 || x === 9 && levels.indexOf(8) >= 0; });
        var small = whole && plain.length <= 6 && plain.every(function (x) { return x >= 0 && x <= 10; });
        var tagged = col.info && col.info.options.length >= 2 && all.length <= MAX_LEVELS && all.filter(function (s) { return col.info.options.some(function (o) { return o[0] === s; }); }).length >= all.length * .6;
        if (col.info && col.info.date || dates > good.length * .6 || (/tarih|date/.test(w) && good.length && known.length === good.length && known.every(function (x) { return x > 3654 && x < 109575 && x > 2200; }))) col.type = 'date';
        else if (col.pair) col.type = 'numeric';
        else if (tagged) col.type = 'single_choice';
        else if (good.length && (known.length >= good.length * .7 || (known.length >= good.length * .3 && known.length && texts.filter(function (s) { return ALMOST.test(s); }).length >= good.length * .7))) col.type = small ? 'single_choice' : 'numeric';
        else if (known.length && known.length >= good.length * .4 && distinct(texts.filter(function (s, i) { return nums[i] === null; })).length > 6) col.type = 'numeric';
        else col.type = col.list || all.length <= 12 || (all.length <= MAX_LEVELS && all.length <= good.length * .2) ? 'single_choice' : 'text';
        if (col.type === 'text' && distinct(texts.map(key)).length <= 12) col.type = 'single_choice';
        if (tagged) col.info.options.forEach(function (o) { if (o[1]) col.labels[o[0]] = o[1]; });
        if (!good.length) col.reason = 'empty';
        else if (all.length === 1) col.reason = 'single';
        else if (PATIENT.test(w) && all.length >= good.length * .5) col.reason = 'patient';
        else if (col.type === 'text') col.reason = 'text';
        col.samples = all.slice(0, 3).map(function (s) { var c = good.filter(function (g) { return g.s === s; })[0]; return shown(c.k === 'n' ? +c.s : c.k === 'd' ? new Read.Day(c.s) : c.s).slice(0, 28); });
        if (col.type === 'single_choice') col.ordered = isRanked(options(col));
    }
    /** Kullanıcı türü değiştirince */
    function setType(col, type) { col.type = type; col.reason = type === 'text' ? 'text' : ''; col.order = null; if (type === 'single_choice') col.ordered = isRanked(options(col)); }

    // ---- kategoriler ----
    var ROMAN = { i: 1, ii: 2, iii: 3, iv: 4, v: 5, vi: 6 }, RANKS = [['yok', 'hafif', 'orta', 'agir', 'cokagir'], ['none', 'mild', 'moderate', 'severe'], ['dusuk', 'orta', 'yuksek', 'cokyuksek'], ['low', 'medium', 'high'], ['kotu', 'orta', 'iyi', 'cokiyi']];
    var YES = { true: 1, false: 0, var: 1, evet: 1, yes: 1, yok: 0, hayir: 0, no: 0 };
    /** Yazım farkını yok sayan anahtar: "Erkek " = "erkek", "II" = "ii" */
    function key(s) { return s === '+' || s === '-' ? s : fold(s).replace(/[^a-z0-9+]+/g, '') || s; }
    function isRanked(opts) {
        var ks = opts.map(function (o) { return key(o.label); });
        return opts.length > 2 && ((ks.every(function (k) { return ROMAN[k] || /^[1-6]$/.test(k); }) && ks.filter(function (k) { return ROMAN[k]; }).length > 1) || RANKS.some(function (r) { return ks.every(function (k) { return r.indexOf(k) >= 0; }); }));
    }
    function rank(label) {
        var k = key(label), i;
        if (ROMAN[k]) return ROMAN[k];
        if (YES[k] !== undefined) return YES[k];
        for (i = 0; i < RANKS.length; i++) if (RANKS[i].indexOf(k) >= 0) return RANKS[i].indexOf(k);
        return null;
    }
    /** Sütundaki farklı değerler: [{ key, label, raws, n }]. Sayılar "1", "1.0", "1,0" aynı sayılır. */
    function options(col) {
        var groups = new Map(), mode = numberMode(col.cells, 'big');
        col.cells.forEach(function (c) {
            if (!usable(c)) return;
            var x = c.k === 'd' ? null : readNumber(c.s, mode), k = x ? String(x.x) : c.s, g = groups.get(k);
            if (!g) groups.set(k, g = { key: k, num: x ? x.x : null, raws: [], n: 0 });
            if (g.raws.indexOf(c.s) < 0) g.raws.push(c.s);
            g.n++;
        });
        var list = Array.from(groups.values()), codes = list.map(function (g) { return g.key; }), yesNo = list.length <= 3 && codes.indexOf('0') >= 0 && codes.indexOf('1') >= 0 && codes.every(function (k) { return k === '0' || k === '1' || CODES.indexOf(+k) >= 0; }) && !/cins|sex|gender|kadin|erkek/.test(fold(col.name));
        list.forEach(function (g) {
            g.label = col.labels[g.key] !== undefined ? col.labels[g.key] : yesNo && (g.key === '0' || g.key === '1') ? (g.key === '1' ? 'Var' : 'Yok') : g.num !== null ? g.key.replace('.', ',') : g.key;
            g.coded = g.num !== null;
        });
        var ranks = list.map(function (g) { return g.num !== null ? g.num : rank(g.key); }), ranked = ranks.every(function (r) { return r !== null; });
        list = list.map(function (g, i) { g.r = ranks[i]; return g; }).sort(function (a, b) { return ranked ? a.r - b.r || (a.key < b.key ? -1 : 1) : (a.num === null) - (b.num === null) || (a.num !== null ? a.num - b.num : a.key.localeCompare(b.key, 'tr')); });
        if (col.order) list.sort(function (a, b) { var x = col.order.indexOf(a.key), y = col.order.indexOf(b.key); return (x < 0 ? 99 : x) - (y < 0 ? 99 : y); });
        return list;
    }

    // ---- sorunlar ----
    var CODES = [9, 99, 999, 9999, -1, -9, -99, -999, 88, 888];
    var UNKNOWN = /^(bilinm|belirsiz|belli degil|bakilmad|yapilmad|unknown|not known|missing|eksik|\?+$)/;
    /** Tek harflik yazım farkı. Yalnızca bir sözcük farklıysa: "Grup A" / "Grup B" veya "Grade I" / "Grade II" yazım hatası değildir. */
    function near(a, b) {
        var x = words(a), y = words(b), odd = x.map(function (w, i) { return w === y[i] ? -1 : i; }).filter(function (i) { return i >= 0; });
        return x.length === y.length && odd.length === 1 && nearWord(x[odd[0]], y[odd[0]]);
    }
    function nearWord(a, b) {
        if (Math.min(a.length, b.length) < 4 || Math.abs(a.length - b.length) > 1 || a.replace(/\D/g, '') !== b.replace(/\D/g, '')) return false;
        var i = 0; while (i < a.length && a[i] === b[i]) i++;
        return a.slice(i + 1) === b.slice(i + 1) || a.slice(i) === b.slice(i + 1) || a.slice(i + 1) === b.slice(i) || (a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2));
    }
    function lookalikes(opts) {
        var ks = opts.map(function (o) { return key(o.key); }), roman = ks.filter(function (k) { return ROMAN[k]; }).length > 1, bits = ks.indexOf('0') >= 0 || ks.indexOf('1') >= 0;
        ks = ks.map(function (k) { return roman && ROMAN[k] ? String(ROMAN[k]) : bits && YES[k] !== undefined ? String(YES[k]) : k === 'pozitif' && ks.indexOf('+') >= 0 ? '+' : k === 'negatif' && ks.indexOf('-') >= 0 ? '-' : k; });
        var home = ks.map(function (k, i) { return ks.indexOf(k); });
        ks.forEach(function (k, i) {
            if (home[i] !== i) return;
            for (var j = 0; j < i; j++) if (near(opts[j].key, opts[i].key)) { home[i] = home[j]; return; }
            if (k.length === 1 && /[a-z]/.test(k)) { var full = ks.map(function (x, j) { return x.length > 2 && x[0] === k ? home[j] : -1; }).filter(function (j) { return j >= 0; }); if (distinct(full).length === 1) home[i] = full[0]; }
        });
        var out = {};
        home.forEach(function (h, i) { (out[h] = out[h] || []).push(opts[i]); });
        return Object.keys(out).map(function (h) { return out[h]; }).filter(function (g) { return g.length > 1 && distinct(g.map(function (o) { return o.label; })).length > 1; });
    }
    function median(sorted, p) { var i = (sorted.length - 1) * p, a = Math.floor(i); return sorted[a] + (sorted[Math.min(a + 1, sorted.length - 1)] - sorted[a]) * (i - a); }
    function strange(list) {                    // [{x, i}] içinde eksik veri kodu olabilecek değerler
        var levels = distinct(list.map(function (p) { return p.x; }));
        return CODES.filter(function (code) {
            if (levels.indexOf(code) < 0) return false;
            var rest = list.filter(function (p) { return CODES.indexOf(p.x) < 0; }).map(function (p) { return p.x; });
            if (rest.length < 5) return false;
            var max = Math.max.apply(null, rest), min = Math.min.apply(null, rest);
            return code < 0 ? min >= 0 : Math.abs(code) >= 88 ? code > max * 1.5 : false;
        });
    }
    function num(x) { return String(x).replace('.', ','); }

    /** Seçili sütunları okur; soruları, kendiliğinden düzeltilenleri, bilgileri ve temiz sütunları döndürür. */
    function check(t, answers) {
        var used = t.cols.filter(function (c) { return isUsed(c); }), questions = [], fixed = [], info = [], vars = [], list = [];
        var dates = used.filter(function (c) { return c.type === 'date'; }), order = dateOrder(dates, answers['date|order']);
        function at(i) { return t.nums[i]; }
        function ask(col, kind, q) {
            q.id = (col ? col.i : 'date') + '|' + kind; q.name = col ? col.label : q.name; q.rows = q.rows || []; q.answer = q.options.some(function (o) { return o[0] === answers[q.id]; }) ? answers[q.id] : '';
            questions.push(q);
            q.rows.forEach(function (r) { if (r[0]) list.push([col ? col.name : q.name, r[0], r[1], q.text]); });
            return q.answer;
        }
        if (order.ask) ask(null, 'order', { name: dates.length === 1 ? dates[0].label : 'Tarih sütunları', text: order.ask.text + ' hangi gün?', note: dates.length > 1 ? 'Seçiminiz bütün tarih sütunlarına uygulanır.' : '',
            options: [['dmy', longDay(order.ask.dmy)], ['mdy', longDay(order.ask.mdy)]] });

        used.forEach(function (col) {
            var values = new Array(t.n).fill(null), errors = 0, tokens = 0, cut = 0, comma = 0, serial = 0, example = '', bad = [], v = { col: col, missing: [], big: '' };
            col.cells.forEach(function (c) { if (!c) return; if (c.k === 'e') errors++; else if (!usable(c)) { tokens++; if (v.missing.indexOf(c.s) < 0) v.missing.push(c.s); } else if (c.cut) cut++; });
            if (col.pair || col.list) {
                var rows = [];
                col.cells.forEach(function (c, i) { if (c && c.k === 't' && (col.pair ? PAIR.test(c.s) : c.s.split(LISTS).filter(Boolean).length > 1)) rows.push([at(i), c.s]); });
                ask(col, 'two', { text: 'Bir hücrede birden çok bilgi var', rows: rows, options: [['drop', 'Sütunu çıkar']],
                    note: col.pair ? 'Kullanmak isterseniz Excel’de iki ayrı sütuna bölüp yeniden yükleyin.' : 'Kullanmak isterseniz Excel’de her bilgi için ayrı bir sütun açıp 1 / 0 yazın ve yeniden yükleyin.' });
                return;
            }
            if (col.type === 'numeric') {
                var id = col.i + '|big', mode = numberMode(col.cells, answers[id]), pairs = [];
                if (mode.ask || (answers[id] && numberMode(col.cells).ask)) {
                    var sample = mode.ask || numberMode(col.cells).ask, sign = AMBIGUOUS.exec(sample)[1];
                    ask(col, 'big', { text: '“' + sample + '” hangi sayı?', options: [['big', sample.replace(sign, '')], ['dec', sample.replace(sign, ',')]], note: 'Seçiminiz sütundaki bütün benzer değerlere uygulanır.' });
                }
                v.big = mode.big;
                col.cells.forEach(function (c, i) {
                    if (!usable(c)) return;
                    var r = c.k === 'd' ? null : readNumber(c.s, mode);
                    if (!r) { bad.push([at(i), c.k === 'd' ? dayText(c.s) : c.s]); if (/^[-+]?[\d.,]+$/.test(c.s) && v.missing.indexOf(c.s) < 0) v.missing.push(c.s); return; }
                    if (r.how) { comma++; example = example || '“' + c.s + '” → ' + num(r.x); }
                    values[i] = String(r.x); pairs.push({ x: r.x, i: i });
                });
                strange(pairs).forEach(function (code) {
                    var hit = pairs.filter(function (p) { return p.x === code; });
                    if (ask(col, 'code' + code, { text: code + ' değeri eksik veri kodu olabilir', rows: hit.map(function (p) { return [at(p.i), num(p.x)]; }), options: [['skip', 'Eksik veri say'], ['keep', 'Gerçek değer']] }) === 'skip') {
                        hit.forEach(function (p) { values[p.i] = null; });
                        distinct(hit.map(function (p) { return col.cells[p.i].s; })).forEach(function (s) { v.missing.push(s); });
                        pairs = pairs.filter(function (p) { return p.x !== code; });
                    } else if (!answers[col.i + '|code' + code]) pairs = pairs.filter(function (p) { return p.x !== code; });
                });
                outliers(col, pairs);
            } else if (col.type === 'date') {
                col.cells.forEach(function (c, i) {
                    if (!usable(c)) return;
                    var d = readDate(c, order.order || 'dmy');
                    if (!d) { bad.push([at(i), c.s]); return; }
                    if (d.serial) serial++;
                    values[i] = d.iso;
                });
                v.order = order.order || 'dmy';
            } else {
                var opts = options(col), merged = {};
                opts.filter(function (o) { return UNKNOWN.test(fold(o.key)) || (o.num !== null && CODES.indexOf(o.num) >= 0 && opts.filter(function (p) { return p.num !== null && CODES.indexOf(p.num) < 0; }).every(function (p) { return Math.abs(p.num) < 8 || Math.abs(o.num) > 80; }) && opts.length > 2); }).forEach(function (o) {
                    var hit = [];
                    col.cells.forEach(function (c, i) { if (c && o.raws.indexOf(c.s) >= 0) hit.push([at(i), c.s]); });
                    if (ask(col, 'code' + o.key, { text: '“' + o.key + '” eksik veri mi?', rows: hit, options: [['skip', 'Eksik veri say'], ['keep', 'Ayrı grup kalsın']] }) === 'skip') { o.gone = true; v.missing = v.missing.concat(o.raws); }
                });
                opts = opts.filter(function (o) { return !o.gone; });
                lookalikes(opts).forEach(function (g) {
                    var top = g.slice().sort(function (a, b) { return (a.label.length < 2) - (b.label.length < 2) || b.n - a.n; })[0];
                    if (ask(col, 'same' + g.map(function (o) { return o.key; }).join('='), { text: 'Aynı grup farklı yazılmış olabilir', rows: g.slice().sort(function (a, b) { return b.n - a.n; }).map(function (o) { return ['', o.key + ' (' + o.n + ' hasta)']; }), options: [['join', 'Hepsini “' + top.label + '” yap'], ['keep', 'Ayrı gruplar kalsın']] }) === 'join')
                        g.forEach(function (o) { merged[o.key] = top; });
                });
                // Aynı etiketi taşıyan seçenekler tek gruptur
                var final = [], where = {};
                opts.forEach(function (o) {
                    var home = merged[o.key] || o, label = (home.label.trim() || home.key).slice(0, 120), g = final.filter(function (f) { return f.label === label; })[0];
                    if (!g) final.push(g = { label: label, raws: [], first: o === home, n: 0 });
                    g.raws = g.raws.concat(o.raws); g.n += o.n;
                    o.raws.forEach(function (r) { where[r] = g; });
                });
                final.forEach(function (g, k) { g.code = String(k); });
                col.cells.forEach(function (c, i) { if (usable(c) && where[c.s]) values[i] = where[c.s].code; });
                v.options = final;
            }
            if (bad.length) {
                var less = bad.filter(function (b) { return /^[<>≤≥]/.test(b[1]); }), isDate = col.type === 'date';
                var gone = ask(col, 'text' + bad.length, { text: isDate ? bad.length + ' hücre tarih olarak okunamadı' : 'Sayı sütununda ' + bad.length + ' hücre sayı değil', rows: bad, options: [['skip', bad.length === 1 ? 'Bu hücreyi yok say' : 'Bu ' + bad.length + ' hücreyi yok say'], ['drop', 'Sütunu çıkar']],
                    note: less.length && !isDate ? '“' + less[0][1][0] + '” ile yazılanlar sınırın ötesindeki değerlerdir; yok sayarsanız ortalama kayabilir. Excel’de yerine sınır değerini (' + less[0][1].replace(/^[<>≤≥=\s]+/, '') + ') yazıp yeniden yükleyebilirsiniz.' : isDate && bad.some(function (b) { return /\D\d{2}$/.test(b[1]); }) ? 'Tarihleri 03.04.2024 gibi, yılı dört haneli yazın.' : '' });
                if (gone === 'drop') return;
            }
            if (comma) fixed.push([col.label, comma + ' hücre sayıya çevrildi, ör. ' + example + '.']);
            if (serial) fixed.push([col.label, serial + ' hücrede Excel’in sayı olarak tuttuğu tarih çözüldü.']);
            if (cut) fixed.push([col.label, cut + ' hücrede baştaki veya sondaki boşluk silindi.']);
            if (tokens) fixed.push([col.label, tokens + ' hücredeki “' + v.missing[0] + '” eksik veri sayıldı.']);
            if (errors) fixed.push([col.label, errors + ' hücredeki Excel hatası (#) eksik veri sayıldı.']);
            if (col.info && col.info.marked) fixed.push([col.label, col.info.marked + ' hücre SPSS dosyasında eksik veri olarak tanımlı.']);
            v.values = values; v.missing = distinct(v.missing);
            v.n = values.filter(function (x) { return x !== null; }).length;
            if (!v.n || (col.type === 'single_choice' && v.options.filter(function (g) { return g.n; }).length < 2)) { info.push([col.label, v.n ? 'Tek bir grup kaldı, analizlerde işe yaramaz.' : 'Kullanılabilir değer kalmadı.']); if (!v.n) return; }
            vars.push(v);
        });

        function outliers(col, pairs) {
            if (pairs.length < 15) return;
            var xs = pairs.map(function (p) { return p.x; }).sort(function (a, b) { return a - b; }), a = median(xs, .25), b = median(xs, .75), gap = b - a || Math.abs(b) * .1 || 1, log = xs[0] > 0;
            var la = log && Math.log(a), lb = log && Math.log(b), lg = log && Math.max(lb - la, .05), found = pairs.filter(function (p) {
                return (p.x > b + 4 * gap && (!log || Math.log(p.x) > lb + 2.5 * lg)) || (p.x < a - 4 * gap) || (log && p.x < a && Math.log(p.x) < la - 4 * lg && p.x < a / 5);
            });
            if (found.length && found.length <= Math.max(3, pairs.length * .02)) info.push([col.label, found.slice(0, 3).map(function (p) { return num(p.x) + ' (satır ' + at(p.i) + ')'; }).join(', ') + ' öteki değerlerden çok uzak. Yazım hatası olabilir.']);
        }
        t.cols.filter(function (c) { return c.reason === 'patient' && !(c.id && c.id.sure); }).forEach(function (col) {
            var seen = new Map();
            col.cells.forEach(function (c, i) { if (c) seen.set(c.s, (seen.get(c.s) || []).concat(at(i))); });
            var twice = Array.from(seen).filter(function (e) { return e[1].length > 1; });
            if (twice.length) info.push([col.name, twice.slice(0, 3).map(function (e) { return e[0] + ' (satır ' + e[1].slice(0, 4).join(', ') + ')'; }).join('; ') + (twice.length > 3 ? ' ve ' + (twice.length - 3) + ' numara daha' : '') + ' birden çok satırda. Her hasta bir satır olmalı.']);
        });
        if (used.length >= 5) {
            var lines = new Map(), same = [];
            for (var i = 0; i < t.n; i++) { var line = used.map(function (c) { return c.cells[i] ? c.cells[i].s : ''; }).join('\u0001'); if (!line.replace(/\u0001/g, '')) continue; if (lines.has(line)) same.push(lines.get(line) + ' ve ' + at(i)); else lines.set(line, at(i)); }
            if (same.length) info.push(['Aynı satırlar', 'Satır ' + same.slice(0, 3).join('; ') + (same.length > 3 ? ' ve ' + (same.length - 3) + ' çift daha' : '') + ' birebir aynı. Aynı hasta iki kez girilmiş olabilir.']);
        }
        return { questions: questions, left: questions.filter(function (q) { return !q.answer; }).length, fixed: fixed, info: info, vars: vars, list: list };
    }
    var MONTHS = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık'];
    function longDay(iso) { return +iso.slice(8) + ' ' + MONTHS[+iso.slice(5, 7) - 1] + ' ' + iso.slice(0, 4); }
    function tooMany(col) { return col.type === 'single_choice' && options(col).length > MAX_LEVELS; }
    /** Analize girebilecek sütun (kimlik değil, ayrılmamış) */
    function isOpen(c) { return !(c.id && (c.id.sure || !c.cleared)) && !c.reason; }
    function isUsed(c) { return isOpen(c) && c.use && c.type !== 'text' && !tooMany(c); }

    /** Sunucuya gidecek sütunlar. Kimlik, hasta numarası ve kullanılmayan sütunlar burada yoktur. */
    function columns(result) {
        return result.vars.map(function (v) {
            var c = v.col;
            return { id: c.i + 1, name: c.src, label: c.label.trim() || c.name, unit: c.type === 'numeric' ? c.unit.trim() : '', type: c.type, ordered: c.type === 'single_choice' && c.ordered && v.options.length > 2,
                options: (v.options || []).map(function (g) { return { code: g.code, label: g.label, raws: g.raws }; }), missing: v.missing.slice(0, 200), big: v.big, order: v.order || '', values: v.values };
        });
    }
    return { table: table, guessHeader: guessHeader, shown: shown, check: check, options: options, setType: setType, isOpen: isOpen, isUsed: isUsed, tooMany: tooMany, columns: columns, validTc: validTc, MAX_LEVELS: MAX_LEVELS };
})();
if (typeof module !== 'undefined') module.exports = OwnPrep;
