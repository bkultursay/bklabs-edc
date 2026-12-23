/* Kendi verim: Excel (.xlsx), CSV ve SPSS (.sav) dosyalarını tarayıcıda okur. Dosya sunucuya gönderilmez.

   OwnRead.read(File) -> Promise<{ name, kind, sheets: [{ name, rows, nums, columns?, more }], csv?, epoch1904? }>
   rows: hücre dizileri; nums: o satırın dosyadaki numarası. Hücre: null | metin | sayı | OwnRead.Day (tarih) | OwnRead.Bad (Excel hatası).
   columns yalnızca SPSS dosyasında vardır: { name, label, options: [[kod, etiket]], date }. */
var OwnRead = (function () {
    'use strict';
    var MAX_BYTES = 5 * 1024 * 1024, MAX_ROWS = 10000, MAX_COLS = 400, MAX_XML = 160 * 1024 * 1024;
    var TOO_MANY = 'Dosyada 10.000’den fazla satır var. En çok 10.000 satırlık dosya kullanılabilir.', WIDE = 'Dosyada 400’den fazla sütun var. Gerekmeyen sütunları silip yeniden deneyin.';
    function Day(iso) { this.iso = iso; }
    function Bad(text) { this.text = text; }
    function fail(message) { var e = new Error(message); e.shown = true; throw e; }
    function pad(n, k) { return ('0000' + n).slice(-(k || 2)); }
    function isoOf(ms) { var d = new Date(ms); return isNaN(d) ? null : pad(d.getUTCFullYear(), 4) + '-' + pad(d.getUTCMonth() + 1) + '-' + pad(d.getUTCDate()); }

    async function inflate(bytes, format, limit) {
        if (typeof DecompressionStream === 'undefined') fail('Tarayıcınız bu dosyayı açamıyor. Tarayıcınızı güncelleyin veya dosyayı CSV olarak kaydedin.');
        var reader = new Blob([bytes]).stream().pipeThrough(new DecompressionStream(format)).getReader(), parts = [], size = 0;
        for (;;) {
            var step = await reader.read();
            if (step.done) break;
            size += step.value.length;
            if (size > limit) { reader.cancel(); fail('Dosyanın içeriği çok büyük. Gerekmeyen sütunları silip yeniden deneyin.'); }
            parts.push(step.value);
        }
        var all = new Uint8Array(size), at = 0;
        parts.forEach(function (p) { all.set(p, at); at += p.length; });
        return all;
    }

    // ---- Excel ----
    function zipEntries(b) {
        var v = new DataView(b.buffer, b.byteOffset, b.length), end = -1, list = {};
        for (var i = b.length - 22; i >= Math.max(0, b.length - 65557); i--) if (v.getUint32(i, true) === 0x06054b50) { end = i; break; }
        if (end < 0) fail('Dosya açılamadı. Bozuk veya eksik inmiş olabilir.');
        var count = v.getUint16(end + 10, true), at = v.getUint32(end + 16, true), names = new TextDecoder();
        for (var k = 0; k < count; k++) {
            if (v.getUint32(at, true) !== 0x02014b50) break;
            var n = v.getUint16(at + 28, true), extra = v.getUint16(at + 30, true), note = v.getUint16(at + 32, true);
            list[names.decode(b.subarray(at + 46, at + 46 + n)).replace(/\\/g, '/')] = { method: v.getUint16(at + 10, true), size: v.getUint32(at + 20, true), at: v.getUint32(at + 42, true) };
            at += 46 + n + extra + note;
        }
        return async function (name) {
            var e = list[name] || list[Object.keys(list).filter(function (x) { return x.toLowerCase() === name.toLowerCase(); })[0]];
            if (!e) return null;
            var from = e.at + 30 + v.getUint16(e.at + 26, true) + v.getUint16(e.at + 28, true), raw = b.subarray(from, from + e.size);
            return new TextDecoder().decode(e.method === 0 ? raw : await inflate(raw, 'deflate-raw', MAX_XML));
        };
    }
    var ENTITY = { lt: '<', gt: '>', amp: '&', quot: '"', apos: "'" };
    function plain(text) {
        if (text.indexOf('&') >= 0) text = text.replace(/&(#x[0-9a-f]+|#\d+|\w+);/gi, function (all, k) {
            return k[0] === '#' ? String.fromCodePoint(k[1] === 'x' || k[1] === 'X' ? parseInt(k.slice(2), 16) : +k.slice(1)) : ENTITY[k] || all;
        });
        return text.indexOf('_x') < 0 ? text : text.replace(/_x([0-9a-f]{4})_/gi, function (all, k) { return String.fromCharCode(parseInt(k, 16)); });
    }
    function attr(text, name) { var m = new RegExp('(?:^|\\s)(?:\\w+:)?' + name + '\\s*=\\s*("([^"]*)"|\'([^\']*)\')').exec(text); return m ? plain(m[2] !== undefined ? m[2] : m[3]) : null; }
    /** <t> parçalarını birleştirir (zengin metin); okunuş notlarını (rPh) atar. */
    function richText(xml) {
        var out = '', re = /<(?:\w+:)?t(?:\s[^>]*)?>([^<]*)</g, m;
        xml = xml.replace(/<(?:\w+:)?rPh[\s\S]*?<\/(?:\w+:)?rPh>/g, '');
        while ((m = re.exec(xml))) out += m[1];
        return plain(out);
    }
    function dateFormats(xml) {
        var custom = {}, m, re = /<(?:\w+:)?numFmt\s([^>]*)>/g;
        while ((m = re.exec(xml))) custom[attr(m[1], 'numFmtId')] = attr(m[1], 'formatCode') || '';
        var block = /<(?:\w+:)?cellXfs[\s\S]*?<\/(?:\w+:)?cellXfs>/.exec(xml), out = [];
        re = /<(?:\w+:)?xf\s([^>]*)>/g;
        while (block && (m = re.exec(block[0]))) {
            var id = +attr(m[1], 'numFmtId'), code = custom[id];
            if (code === undefined) out.push((id >= 14 && id <= 17) || id === 22 || (id >= 27 && id <= 36) || (id >= 50 && id <= 58));
            else out.push(/[dy]/i.test(code.replace(/"[^"]*"|\\.|\[[^\]]*\]|_.|\*./g, '').split(';')[0]) && !/General/i.test(code));
        }
        return out;
    }
    function excelDay(serial, from1904) {
        var day = Math.floor(serial) + (from1904 ? 1462 : 0);
        if (day < 1 || day > 2958465) return serial;
        return new Day(isoOf((day - 25569 + (day < 60 ? 1 : 0)) * 86400000));
    }
    function columnIndex(ref) { var n = 0; for (var i = 0; i < ref.length; i++) { var c = ref.charCodeAt(i) & 95; if (c < 65 || c > 90) break; n = n * 26 + c - 64; } return n - 1; }
    function blank(row) { return row.every(function (x) { return x === null || (typeof x === 'string' && !x.trim()); }); }
    function sheetRows(xml, strings, dates, from1904) {
        var re = /<(?:\w+:)?row(?=[\s>\/])([^>]*?)(\/?)>|<(?:\w+:)?c(?=[\s>\/])([^>]*?)(?:\/>|>([\s\S]*?)<\/(?:\w+:)?c>)/g, m, rows = [], nums = [], row = null, num = 0, col = 0;
        function close() { if (row && !blank(row)) { rows.push(row); nums.push(num); if (rows.length > MAX_ROWS + 20) fail(TOO_MANY); } }
        while ((m = re.exec(xml))) {
            if (m[1] !== undefined) { close(); num = +attr(m[1], 'r') || num + 1; row = []; col = 0; continue; }
            if (!row) continue;
            var ref = attr(m[3], 'r'), type = attr(m[3], 't'), value = null;
            if (ref) col = columnIndex(ref);
            if (m[4]) {
                if (type === 'inlineStr') value = richText(m[4]);
                else {
                    var v = /<(?:\w+:)?v(?:\s[^>]*)?>([^<]*)</.exec(m[4]);
                    if (v) {
                        if (type === 's') value = strings[+v[1]];
                        else if (type === 'str') value = plain(v[1]);
                        else if (type === 'e') value = new Bad(plain(v[1]));
                        else if (type === 'b') value = +v[1] ? 'TRUE' : 'FALSE';
                        else if (type === 'd') value = new Day(v[1].slice(0, 10));
                        else { value = +v[1]; if (dates[+attr(m[3], 's') || 0]) value = excelDay(value, from1904); }
                    }
                }
            }
            if (value === undefined || value === '') value = null;
            if (value !== null && col >= MAX_COLS) fail(WIDE);
            if (value !== null) { while (row.length < col) row.push(null); row[col] = value; }
            col++;
        }
        close();
        return { rows: rows, nums: nums };
    }
    async function xlsx(bytes) {
        var get = zipEntries(bytes), book = await get('xl/workbook.xml');
        if (!book) fail('Bu dosya Excel çalışma kitabı değil. Dosyayı Excel’de açıp .xlsx olarak kaydedin.');
        var rels = await get('xl/_rels/workbook.xml.rels') || '', target = {}, m, re = /<(?:\w+:)?Relationship\s([^>]*)>/g, sharedPath = 'xl/sharedStrings.xml', stylePath = 'xl/styles.xml';
        function path(t) { return t[0] === '/' ? t.slice(1) : 'xl/' + t.replace(/^\.\//, ''); }
        while ((m = re.exec(rels))) {
            var t = path(attr(m[1], 'Target') || ''), type = attr(m[1], 'Type') || '';
            target[attr(m[1], 'Id')] = /worksheet$/.test(type) ? t : null;
            if (/sharedStrings$/.test(type)) sharedPath = t;
            if (/styles$/.test(type)) stylePath = t;
        }
        var from1904 = /<(?:\w+:)?workbookPr[^>]*date1904\s*=\s*["'](1|true)/.test(book), strings = [], shared = await get(sharedPath) || '';
        re = /<(?:\w+:)?si(?:\s[^>]*)?(?:\/>|>([\s\S]*?)<\/(?:\w+:)?si>)/g;
        while ((m = re.exec(shared))) strings.push(m[1] ? richText(m[1]) : '');
        shared = null;
        var dates = dateFormats(await get(stylePath) || ''), sheets = [];
        re = /<(?:\w+:)?sheet\s([^>]*)>/g;
        var list = [];
        while ((m = re.exec(book))) list.push([attr(m[1], 'name'), target[attr(m[1], 'id')], attr(m[1], 'state')]);
        for (var i = 0; i < list.length; i++) {
            if (!list[i][1] || (list[i][2] && list[i][2] !== 'visible')) continue;
            var xml = await get(list[i][1]);
            if (!xml) continue;
            var got = sheetRows(xml, strings, dates, from1904);
            if (got.rows.length) sheets.push({ name: list[i][0], rows: got.rows, nums: got.nums });
        }
        return { kind: 'xlsx', sheets: sheets, epoch1904: from1904 };
    }

    // ---- CSV ----
    function decode(b) {
        if (b[0] === 0xff && b[1] === 0xfe) return ['UTF-16LE', new TextDecoder('utf-16le').decode(b)];
        if (b[0] === 0xfe && b[1] === 0xff) return ['UTF-16BE', new TextDecoder('utf-16be').decode(b)];
        try { return [b[0] === 0xef && b[1] === 0xbb ? 'UTF-8-BOM' : 'UTF-8', new TextDecoder('utf-8', { fatal: true }).decode(b)]; } catch (e) { return ['windows-1254', new TextDecoder('windows-1254').decode(b)]; }
    }
    function split(text, sep, limit) {
        var rows = [], row = [], cell = '', quoted = false, i = 0, n = text.length;
        for (; i < n; i++) {
            var c = text[i];
            if (quoted) {
                if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else quoted = false; } else cell += c;
            } else if (c === '"' && !cell.trim()) { quoted = true; cell = ''; }
            else if (c === sep) { row.push(cell); cell = ''; }
            else if (c === '\n' || c === '\r') {
                if (c === '\r' && text[i + 1] === '\n') i++;
                row.push(cell); rows.push(row); row = []; cell = '';
                if (limit && rows.length >= limit) return rows;
                if (rows.length > MAX_ROWS + 5000) fail(TOO_MANY);
            } else cell += c;
        }
        if (cell || row.length) { row.push(cell); rows.push(row); }
        return rows;
    }
    function csv(bytes) {
        var d = decode(bytes), text = d[1], skip = 0, sep = null, m = /^\uFEFF?"?sep=(.)"?\r?\n/i.exec(text);
        if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
        if (m) { sep = m[1]; text = text.replace(/^"?sep=.*\r?\n/i, ''); skip = 1; }
        if (/\u0000/.test(text.slice(0, 2000))) fail('Dosya okunamadı. Excel (.xlsx), CSV veya SPSS (.sav) dosyası seçin.');
        if (!sep) {
            var best = 0;
            [';', '\t', ',', '|'].forEach(function (s) {
                var counts = split(text, s, 25).filter(function (r) { return r.length > 1 || r[0].trim(); }).map(function (r) { return r.length; }), head = counts[0] || 0;
                var same = counts.filter(function (k) { return k === head; }).length / (counts.length || 1), score = head > 1 ? same * 100 + Math.min(head, 50) : 0;
                if (score > best) { best = score; sep = s; }
            });
        }
        sep = sep || ';';
        var rows = [], nums = [];
        split(text, sep).forEach(function (r, i) {
            r = r.map(function (x) { return x === '' ? null : x; });
            if (r.length > MAX_COLS) fail(WIDE);
            if (!blank(r)) { rows.push(r); nums.push(i + 1 + skip); }
        });
        if (rows.length > MAX_ROWS + 20) fail(TOO_MANY);
        return { kind: 'csv', csv: { sep: sep, encoding: d[0], skip: skip }, sheets: rows.length ? [{ name: '', rows: rows, nums: nums }] : [] };
    }

    // ---- SPSS ----
    var CODEPAGES = { 65001: 'utf-8', 1254: 'windows-1254', 1252: 'windows-1252', 1250: 'windows-1250', 1251: 'windows-1251', 28599: 'windows-1254', 28591: 'windows-1252', 28605: 'iso-8859-15', 2: 'windows-1252' };
    var DATES = { 20: 1, 22: 1, 23: 1, 24: 1, 28: 1, 29: 1, 30: 1, 38: 1, 39: 1, 41: 1 };
    async function sav(b) {
        var v = new DataView(b.buffer, b.byteOffset, b.length), le = v.getInt32(64, true) === 2 || v.getInt32(64, true) === 3, at = 176;
        function i32() { var x = v.getInt32(at, le); at += 4; return x; }
        function big(p) { return Number(v.getBigInt64(p, le)); }
        function bytes(n) { var x = b.subarray(at, at + n); at += n; return x; }
        var packed = v.getInt32(72, le), bias = v.getFloat64(84, le), vars = [], slots = [], labelSets = [], codepage = null, encoding = null, longNames = null, veryLong = null, longLabels = null;
        for (;;) {
            var rec = i32();
            if (rec === 999) { i32(); break; }
            if (rec === 2) {
                var x = { width: i32() }, hasLabel = i32(), nMissing = i32(), print = i32();
                i32();
                x.rawName = bytes(8); x.format = (print >> 16) & 255;
                if (hasLabel) { var k = i32(); x.rawLabel = bytes(k); at += (4 - k % 4) % 4; }
                x.range = nMissing < 0; x.missing = [];
                for (var q = 0; q < Math.abs(nMissing); q++) { x.missing.push(x.width ? bytes(8) : v.getFloat64(at, le)); if (!x.width) at += 8; }
                if (x.width >= 0) { x.slot = slots.length; vars.push(x); }
                slots.push(x.width >= 0 ? x : null);
            } else if (rec === 3) {
                var set = [], count = i32();
                for (q = 0; q < count; q++) { var raw = bytes(8), n = b[at++], label = bytes(n); at += 7 - n % 8; set.push([raw, label]); }
                if (i32() !== 4) fail('SPSS dosyası okunamadı.');
                count = i32();
                for (q = 0; q < count; q++) labelSets.push([i32() - 1, set]);
            } else if (rec === 6) at += i32() * 80;
            else if (rec === 7) {
                var sub = i32(), size = i32(), items = i32(), from = at;
                at += size * items;
                if (sub === 3 && items >= 8) codepage = v.getInt32(from + 28, le);
                if (sub === 13) longNames = b.subarray(from, at);
                if (sub === 14) veryLong = b.subarray(from, at);
                if (sub === 20) encoding = new TextDecoder('latin1').decode(b.subarray(from, at)).trim();
                if (sub === 21) longLabels = b.subarray(from, at);
            } else fail('SPSS dosyası okunamadı.');
        }
        var decoder;
        try { decoder = new TextDecoder(encoding || CODEPAGES[codepage] || 'windows-1254'); } catch (e) { decoder = new TextDecoder(CODEPAGES[codepage] || 'windows-1254'); }
        function text(x) { return decoder.decode(x).replace(/[\s\0]+$/, ''); }
        function pairs(x) { var out = {}; if (x) text(x).split('\t').forEach(function (p) { var i = p.indexOf('='); if (i > 0) out[p.slice(0, i).toUpperCase()] = p.slice(i + 1).replace(/\0/g, ''); }); return out; }
        var names = pairs(longNames), widths = pairs(veryLong);
        vars.forEach(function (x) { var short = text(x.rawName); x.name = names[short.toUpperCase()] || short; x.wide = +widths[short.toUpperCase()] || 0; x.label = x.rawLabel ? text(x.rawLabel).trim() : ''; });
        // 255 karakterden uzun metinler art arda birkaç değişkene bölünür; yalnızca ilki tutulur (zaten analize girmez)
        vars = vars.filter(function (x) { x.hidden = this.left > 0; if (x.hidden) this.left--; else if (x.wide > 255) this.left = Math.ceil(x.wide / 252) - 1; return !x.hidden; }, { left: 0 });
        labelSets.forEach(function (s) {
            var x = slots[s[0]];
            if (x) x.options = s[1].map(function (o) { return [x.width ? text(o[0]) : new DataView(o[0].buffer, o[0].byteOffset, 8).getFloat64(0, le), text(o[1]).trim()]; });
        });
        if (longLabels) {
            var lv = new DataView(longLabels.buffer, longLabels.byteOffset, longLabels.length), p = 0, piece = function () { var n = lv.getInt32(p, le), s = text(longLabels.subarray(p + 4, p + 4 + n)); p += 4 + n; return s; };
            while (p < longLabels.length) {
                var who = piece(), opts = [], owner = vars.filter(function (x) { return x.name === who; })[0];
                p += 4;
                for (var left = lv.getInt32(p, le), z = (p += 4, 0); z < left; z++) { var a = piece(); opts.push([a, piece().trim()]); }
                if (owner) owner.options = opts;
            }
        }
        if (vars.length > MAX_COLS) fail(WIDE);

        var data = b.subarray(at), per = slots.length;
        if (packed === 2) {
            var tail = big(at + 8), blocks = v.getInt32(tail + 20, le), chunks = [], total = 0;
            for (q = 0; q < blocks; q++) {
                var e = tail + 24 + q * 24, got = await inflate(b.subarray(big(e + 8), big(e + 8) + v.getInt32(e + 20, le)), 'deflate', MAX_XML);
                chunks.push(got); total += got.length;
                if (total > MAX_XML) fail(TOO_MANY);
            }
            data = new Uint8Array(total); total = 0;
            chunks.forEach(function (c) { data.set(c, total); total += c.length; });
        }
        var dv = new DataView(data.buffer, data.byteOffset, data.length), pos = 0, ops = null, op = 8, SPACES = new Uint8Array(8).fill(32), done = false;
        /** Sıradaki 8 baytlık değer: sayı, 8 bayt, null (sistem eksiği) veya undefined (dosya sonu) */
        function next(isText) {
            if (!packed) {
                if (pos + 8 > data.length) return undefined;
                pos += 8;
                return isText ? data.subarray(pos - 8, pos) : dv.getFloat64(pos - 8, le);
            }
            for (;;) {
                if (op === 8) { if (pos + 8 > data.length) return undefined; ops = data.subarray(pos, pos + 8); pos += 8; op = 0; }
                var c = ops[op++];
                if (c === 0) continue;
                if (c === 252) return undefined;
                if (c === 254) return isText ? SPACES : null;
                if (c === 255) return isText ? SPACES : null;
                if (c === 253) { if (pos + 8 > data.length) return undefined; pos += 8; return isText ? data.subarray(pos - 8, pos) : dv.getFloat64(pos - 8, le); }
                return c - bias;
            }
        }
        var rows = [], nums = [], seen = 0, marked = vars.map(function () { return 0; }), index = new Map(vars.map(function (x, i) { return [x.slot, i]; }));
        while (!done) {
            var row = new Array(vars.length).fill(null), s = 0;
            while (s < per) {
                var item = slots[s], isText = item && item.width > 0, cells = isText ? Math.ceil(item.width / 8) : 1, value;
                if (isText) {
                    var buf = new Uint8Array(cells * 8);
                    for (q = 0; q < cells; q++) { value = next(true); if (value === undefined) break; if (typeof value !== 'number') buf.set(value, q * 8); }
                    if (value !== undefined) value = index.has(s) ? text(buf) || null : null;
                } else value = next(false);
                if (value === undefined) { done = true; break; }
                var c = index.get(s);
                if (c !== undefined && value !== null) {
                    if (!isText) {
                        if (value === -Number.MAX_VALUE) value = null;
                        else if (item.missing.length && (item.range ? (value >= item.missing[0] && value <= item.missing[1]) || value === item.missing[2] : item.missing.indexOf(value) >= 0)) { value = null; marked[c]++; }
                        else if (DATES[item.format]) value = new Day(isoOf((Math.floor(value / 86400) - 141428) * 86400000));
                    } else if (item.missing.length && item.width <= 8 && item.missing.some(function (y) { return text(y) === value; })) { value = null; marked[c]++; }
                    row[c] = value;
                }
                s += cells;
            }
            if (done) break;
            seen++;
            if (!blank(row)) { rows.push(row); nums.push(seen); }
            if (seen > MAX_ROWS) fail(TOO_MANY);
        }
        return { kind: 'sav', sheets: rows.length ? [{ name: '', rows: rows, nums: nums, columns: vars.map(function (x, i) {
            var gone = function (o) { return !x.width && x.missing.length && (x.range ? (o[0] >= x.missing[0] && o[0] <= x.missing[1]) || o[0] === x.missing[2] : x.missing.indexOf(o[0]) >= 0); };
            return { name: x.name, label: x.label, date: !!DATES[x.format], marked: marked[i], options: (x.options || []).filter(function (o) { return !gone(o); }).map(function (o) { return [String(o[0]), o[1]]; }) };
        }) }] : [] };
    }

    async function read(file) {
        if (file.size > MAX_BYTES) fail('Dosya 5 MB’tan büyük. Gerekmeyen sütunları silip yeniden deneyin.');
        var b = new Uint8Array(await file.arrayBuffer()), out, head = String.fromCharCode.apply(null, b.subarray(0, 4));
        if (!b.length) fail('Dosya boş.');
        if (/\.(por|sas7bdat|dta|rds|pdf|docx?|numbers|ods)$/i.test(file.name)) fail('Bu dosya türü açılamıyor. Excel (.xlsx), CSV veya SPSS (.sav) olarak kaydedip yeniden deneyin.');
        try {
            if (head === 'PK\x03\x04') out = await xlsx(b);
            else if (head === '\xd0\xcf\x11\xe0') fail('Bu dosya eski Excel biçiminde (.xls) veya şifreli. Excel’de açıp şifresiz .xlsx olarak kaydedin.');
            else if (head === '$FL2' || head === '$FL3') out = await sav(b);
            else out = csv(b);
        } catch (e) {
            if (e.shown) throw e;
            fail('Dosya okunamadı. Dosyayı Excel’de açıp yeniden .xlsx olarak kaydetmeyi deneyin.');
        }
        if (!out.sheets.length) fail('Dosyada veri bulunamadı.');
        out.name = file.name;
        return out;
    }
    return { read: read, Day: Day, Bad: Bad, MAX_ROWS: MAX_ROWS };
})();
if (typeof module !== 'undefined') module.exports = OwnRead;
