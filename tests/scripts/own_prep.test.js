/* Kendi verim'in tarayıcıda çalışan bölümünü Node ile dener: node tests/scripts/own_prep.test.js (test_scripts.py çağırır) */
const fs = require('fs'), path = require('path'), assert = require('assert');
const root = path.join(__dirname, '..', '..'), Read = require(root + '/static/js/own-read.js'), Prep = require(root + '/static/js/own-prep.js');
const file = (text, name = 'a.csv') => new File([text], name);
async function load(text, name) { const f = await Read.read(typeof text === 'string' || text instanceof Uint8Array ? file(text, name) : text), s = f.sheets[0]; return [Prep.table(s, Prep.guessHeader(s)), f]; }
const col = (t, name) => t.cols.find((c) => c.name === name);
const lines = (head, n, make) => [head.join(';')].concat(Array.from({ length: n }, (_, i) => make(i).join(';'))).join('\n');
const values = (r, name) => r.vars.find((v) => v.col.name === name).values;
const question = (r, name, kind) => r.questions.find((q) => q.name === name && q.id.split('|')[1].startsWith(kind));
let done = 0;
async function test(name, run) { try { await run(); done++; } catch (e) { console.error('HATA: ' + name + '\n', e); process.exitCode = 1; } }

(async () => {
    await test('örnek Excel', async () => {
        const [t, f] = await load(new File([fs.readFileSync(root + '/static/ornek/bklabs-ornek.xlsx')], 'bklabs-ornek.xlsx'));
        assert.equal(t.n, 186); assert.equal(f.sheets.length, 2);
        assert.ok(col(t, 'telefon').id.sure); assert.ok(!col(t, 'ad_soyad').id.sure);
        const r = Prep.check(t, {});
        assert.deepEqual(r.questions.map((q) => q.name), ['NYHA', 'LVEF', 'Troponin', 'Kan basıncı']);
        assert.deepEqual(question(r, 'LVEF', 'code').rows, [[62, '999'], [141, '999']]);
        const sent = JSON.stringify(Prep.columns(Prep.check(t, Object.fromEntries(r.questions.map((q) => [q.id, q.options[0][0]])))));
        assert.ok(!/0555|Örnek Hasta/.test(sent), 'kimlik sütunları gönderilmez');
        assert.ok(!/telefon|ad_soyad|notlar|"no"/.test(sent));
    });
    await test('kimlik bilgisi', async () => {
        assert.ok(Prep.validTc('10000000146')); assert.ok(!Prep.validTc('10000000147'));
        const [t] = await load(lines(['a', 'b', 'c', 'd', 'hasta_adi', 'ilac_adi', 'x'], 12, (i) => ['10000000146', '+90 532 111 22 ' + (10 + i), i === 5 ? 'yaz: a.b@c.com' : '', 5321112200 + i, 'x' + i, i % 2 ? 'aspirin' : 'yok', ['Ahmet Kaya', 'Ayşe Nur Demir', 'Mehmet Öz'][i % 3]]));
        ['a', 'b', 'c', 'd'].forEach((n) => assert.ok(col(t, n).id && col(t, n).id.sure, n));
        assert.ok(col(t, 'hasta_adi').id && !col(t, 'hasta_adi').id.sure); assert.equal(col(t, 'ilac_adi').id, null); assert.ok(col(t, 'x').id);
        assert.ok(!t.cols.filter(Prep.isOpen).some((c) => c.name === 'x')); col(t, 'x').cleared = true; assert.ok(Prep.isOpen(col(t, 'x')));
        const [n] = await load(lines(['v'], 30, (i) => ['0.5' + (321112200 + i)])); assert.equal(col(n, 'v').id, null, 'ondalık sayı telefon değildir');
    });
    await test('ondalık ve binlik ayırıcı', async () => {
        const num = async (list, answer) => { const [t] = await load(['no;v', ...list.map((x, i) => i + ';"' + x + '"')].join('\n')); Prep.setType(col(t, 'v'), 'numeric'); const id = col(t, 'v').i + '|big', r = Prep.check(t, answer ? { [id]: answer } : {}); return [values(r, 'v'), r]; };
        assert.deepEqual((await num(['1,5', '2,25', '3']))[0], ['1.5', '2.25', '3']);
        assert.deepEqual((await num(['1.234,5', '980,1', '2.000']))[0], ['1234.5', '980.1', '2000']);
        assert.deepEqual((await num(['1,234.5', '980.1', '2,000']))[0], ['1234.5', '980.1', '2000']);
        assert.deepEqual((await num(['1.5', '1.234']))[0], ['1.5', '1.234']);
        assert.deepEqual((await num(['0,123', '1,234', '2,5']))[0], ['0.123', '1.234', '2.5']);
        let [v, r] = await num(['1.234', '689', '15.230']); assert.equal(r.questions.length, 1); assert.deepEqual(r.questions[0].options.map((o) => o[1]), ['1234', '1,234']);
        [v, r] = await num(['1.234', '689', '15.230'], 'big'); assert.deepEqual(v, ['1234', '689', '15230']); assert.equal(r.left, 0);
        [v, r] = await num(['1.234', '689', '15.230'], 'dec'); assert.deepEqual(v, ['1.234', '689', '15.23']); assert.equal(r.left, 0);
        assert.deepEqual((await num(['1.234.567', '12']))[0], ['1234567', '12']);
    });
    await test('tarihler', async () => {
        let [t] = await load(lines(['t', 'u'], 5, (i) => ['0' + (i + 1) + '/04/2024', '2024-05-0' + (i + 1)]));
        let r = Prep.check(t, {}); assert.equal(r.left, 1); assert.deepEqual(r.questions[0].options.map((o) => o[1]), ['1 Nisan 2024', '4 Ocak 2024']);
        assert.equal(values(Prep.check(t, { 'date|order': 'mdy' }), 't')[0], '2024-01-04'); assert.equal(values(Prep.check(t, { 'date|order': 'dmy' }), 't')[1], '2024-04-02');
        [t] = await load(lines(['t', 'u'], 5, (i) => ['0' + (i + 1) + '/04/2024', '2' + i + '/05/2024'])); r = Prep.check(t, {}); assert.equal(r.left, 0, 'öteki sütun sırayı belli eder'); assert.equal(values(r, 't')[0], '2024-04-01');
        [t] = await load(lines(['t'], 8, (i) => [i === 3 ? '31.02.2024' : '0' + (i + 1) + '.04.2024 10:30'])); r = Prep.check(t, {}); assert.deepEqual(r.questions[0].rows, [[5, '31.02.2024']]); assert.equal(values(Prep.check(t, { [r.questions[0].id]: 'skip' }), 't')[0], '2024-04-01');
    });
    await test('kategoriler', async () => {
        let [t] = await load(lines(['c', 'e', 'd', 'k', 's'], 40, (i) => [['Erkek', 'erkek', 'E', 'Kadın', 'K'][i % 5], ['var', '1', '0', 'yok'][i % 4], ['hafif', 'orta', 'ağır'][i % 3], ['0', '1', '9'][i % 13 ? i % 2 : 2], ['Grup A1', 'Grup A2'][i % 2]]));
        let r = Prep.check(t, {}); assert.equal(r.questions.filter((q) => q.name === 'C').length, 2); assert.equal(r.questions.filter((q) => q.name === 'E').length, 2);
        assert.ok(question(r, 'K', 'code')); assert.ok(!r.questions.some((q) => q.name === 'S'), 'A1 ile A2 farklı gruptur');
        assert.deepEqual(Prep.options(col(t, 'd')).map((o) => o.label), ['hafif', 'orta', 'ağır']); assert.ok(col(t, 'd').ordered);
        const a = Object.fromEntries(r.questions.map((q) => [q.id, q.options[0][0]])); r = Prep.check(t, a); assert.equal(r.left, 0);
        assert.deepEqual(r.vars.map((v) => v.options.length), [2, 2, 3, 2, 2]);
        col(t, 'd').labels.hafif = 'orta'; assert.equal(Prep.check(t, a).vars[2].options.length, 2, 'aynı etiket aynı gruptur');
        [t] = await load(lines(['tanı', 'not'], 30, (i) => [['HT', 'DM', 'HT, DM', 'KAH', 'KAH, HT'][i % 5], 'hasta ' + i + ' geldi, gitti']).replace(/;hasta/g, ';hasta'));
        assert.ok(question(Prep.check(t, {}), 'Tanı', 'two')); assert.equal(col(t, 'not').reason, 'text');
    });
    await test('sayıya yakın metin ve benzer adlar', async () => {
        const [t] = await load(lines(['crp', 'grade', 'il', 'grup'], 24, (i) => [['1,24', '<0,5', '3,1 mg', '12'][i % 4], ['Grade I', 'grade i', 'Grade II'][i % 3], ['Ankara', 'Ankra', 'İzmir'][i % 3], ['Grup A', 'Grup B'][i % 2]]));
        assert.equal(col(t, 'crp').type, 'numeric'); const q = Prep.check(t, {}).questions;
        assert.deepEqual(q.filter((x) => x.name === 'Grade').map((x) => x.rows.length), [2]); assert.equal(q.filter((x) => x.name === 'İl').length, 1); assert.equal(q.filter((x) => x.name === 'Grup').length, 0);
        const own = q.find((x) => x.name === 'CRP'); assert.equal(own.rows.length, 12); assert.ok(own.note.includes('0,5'));
    });
    await test('yinelenen hasta, boş ve tek değerli sütun, başlık satırı', async () => {
        const text = 'Kalp çalışması;;;;\n;;;;\nhasta no;yaş;yaş;boş;hep\n' + Array.from({ length: 20 }, (_, i) => [i === 9 ? 4 : i + 1, 50 + i, 60 + i * 2, '', 1].join(';')).join('\n');
        const [t] = await load(text); assert.equal(t.n, 20); assert.ok(col(t, 'yaş (2)')); assert.equal(col(t, 'boş').reason, 'empty'); assert.equal(col(t, 'hep').reason, 'single'); assert.equal(col(t, 'hasta no').reason, 'patient');
        assert.ok(Prep.check(t, {}).info.some((x) => x[0] === 'hasta no' && x[1].includes('satır 7, 13')));
    });
    await test('dosya sınırları ve hatalar', async () => {
        const fails = async (content, name, part) => { try { await Read.read(file(content, name)); } catch (e) { assert.ok(e.shown && e.message.includes(part), e.message); return; } assert.fail(name + ' kabul edildi'); };
        await fails('', 'a.csv', 'boş'); await fails(new Uint8Array(5 * 1024 * 1024 + 1), 'a.csv', '5 MB'); await fails('a\n' + '1\n'.repeat(10050), 'a.csv', '10.000');
        await fails(new Uint8Array([0xd0, 0xcf, 0x11, 0xe0, 1]), 'a.xls', '.xls'); await fails(new Uint8Array([0x50, 0x4b, 3, 4, 1, 2, 3]), 'a.xlsx', 'açılamadı'); await fails('x', 'a.pdf', 'tür');
        await fails('$FL2' + 'x'.repeat(300), 'a.sav', 'okunamadı');
    });
    await test('CSV biçimleri', async () => {
        const enc = (s) => Uint8Array.from([...s].map((c) => ({ ş: 0xfe, ı: 0xfd, ğ: 0xf0, İ: 0xdd }[c] || c.charCodeAt(0))));
        let [t, f] = await load(enc('yaş;ağrı\n1,5;İyi\n2,5;kötü')); assert.equal(f.csv.encoding, 'windows-1254'); assert.ok(col(t, 'ağrı'));
        [t, f] = await load('a,b\n"x, y\nz",1\n"q ""w""",2'); assert.equal(f.csv.sep, ','); assert.equal(t.cols[0].cells[1].s, 'q "w"'); assert.equal(t.n, 2);
    });
    if (process.argv[2]) {                      // test_scripts: Python ile yazılmış gerçek dosyalar
        for (const c of JSON.parse(fs.readFileSync(process.argv[2]))) await test(c.file, async () => {
            const f = await Read.read(new File([fs.readFileSync(c.file)], path.basename(c.file))), s = f.sheets[0], rows = s.columns ? s.rows : s.rows.slice(1);
            assert.deepEqual(rows.map((r) => c.rows[0].map((_, j) => { const x = r[j] === undefined ? null : r[j]; return x instanceof Read.Day ? x.iso : x; })), c.rows);
            if (c.columns) assert.deepEqual(s.columns.map((x) => [x.name, x.label, x.options]), c.columns);
        });
    }
    if (!process.exitCode) console.log('TAMAM ' + done);
})();
