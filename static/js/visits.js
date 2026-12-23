/* Zaman noktaları: ekleme/düzenleme kutusu ve işaretleme tablosu */
(function () {
    "use strict";
    const setup = JSON.parse(document.getElementById("setup").textContent), $ = id => document.getElementById(id);
    const form = $("visit-form"), table = $("schedule-form");
    let auto = false;

    /* visit_service.suggest_code ile aynı kural: "12. ay" -> ay12 */
    function suggest(text) {
        const t = text.toLocaleLowerCase("tr").replace(/[çğıöşü]/g, c => ({ "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u" })[c]);
        const m = t.match(/^\s*(\d+)[^a-z0-9]*(ay|hafta|yil|gun)\s*$/);
        return m ? m[2] + m[1] : t.replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 20);
    }
    const sample = () => { $("z-ornek").textContent = $("z-kod").value || "ay12"; };
    function open(visit) {
        const d = visit ? visit.dataset : {};
        auto = !visit;
        form.hidden = false;
        form.action = visit ? `${setup.base}/${d.visit}/edit` : `${setup.base}/create`;
        $("z-ad").value = d.name || ""; $("z-kod").value = d.code || "";
        $("z-save").textContent = visit ? "Değişikliği kaydet" : "Ekle";
        form.querySelectorAll("[data-new]").forEach(n => { n.hidden = !!visit; });
        const first = !visit || d.index === "0";              // ilk zaman noktasının yeri değişmez ve silinmez
        $("z-extra").hidden = first;
        if (!first) form.querySelectorAll("[data-go]").forEach(b => {
            b.formAction = `${setup.base}/${d.visit}/${b.dataset.go}`;
            if (b.value === "up") b.disabled = d.index === "1";
            else if (b.value === "down") b.disabled = d.last === "1";
            else { b.disabled = d.hasData === "1"; b.textContent = b.disabled ? "Veri girilmiş, silinemez" : "Sil"; b.dataset.ask = `${d.name} silinsin mi?`; }
        });
        sample();
        form.scrollIntoView({ block: "nearest" });
        $("z-ad").focus();
    }
    $("add-visit").addEventListener("click", () => open(null));
    $("z-close").addEventListener("click", () => { form.hidden = true; });
    table.addEventListener("click", e => { const b = e.target.closest("[data-visit]"); if (b) open(b); });
    form.addEventListener("input", e => {
        if (e.target.id === "z-kod") auto = false;
        if (e.target.id === "z-ad" && auto) $("z-kod").value = suggest(e.target.value);
        sample();
    });

    /* ---- işaretleme tablosu ---- */
    if (!$("save")) return;
    const boxes = [...table.querySelectorAll("[name=cell]")];
    const changed = () => boxes.filter(b => b.checked !== b.defaultChecked).length;
    const group = b => boxes.filter(x => x.dataset.group === b.dataset.all && !x.disabled);
    function refresh() {
        const n = changed(), status = $("save-status");
        status.textContent = n ? `${n} değişiklik kaydedilmedi` : setup.saved ? "Kaydedildi" : boxes.some(b => b.disabled) ? "Soluk işaretlerde veri var, kaldırılamaz." : "Kaydedilmemiş değişiklik yok";
        status.classList.toggle("is-dirty", n > 0);
        $("save").disabled = !n;
        $("undo").hidden = !n;
        table.querySelectorAll("[data-all]").forEach(b => { const free = group(b); b.hidden = !free.length; b.textContent = free.every(x => x.checked) ? "Hiçbiri" : "Tümü"; });
    }
    table.addEventListener("change", refresh);
    table.addEventListener("reset", () => setTimeout(refresh));
    table.addEventListener("click", e => {
        const b = e.target.closest("[data-all]");
        if (!b) return;
        const free = group(b), on = !free.every(x => x.checked);
        free.forEach(x => { x.checked = on; });
        refresh();
    });
    table.addEventListener("submit", e => {
        const empty = [...table.querySelectorAll("tbody tr:not(.group)")].find(r => !r.querySelector("input:checked"));
        if (empty) {
            e.preventDefault();
            $("save-status").textContent = `“${empty.querySelector("th").textContent.trim()}” en az bir zaman noktasında işaretli olmalı`;
            empty.scrollIntoView({ block: "center" });
            return;
        }
        window.onbeforeunload = null;
    });
    window.onbeforeunload = e => { if (changed()) { e.preventDefault(); return ""; } };
    window.addEventListener("pageshow", refresh);
    refresh();
})();
