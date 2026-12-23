/* Veri girişi: bölüm sekmeleri, değişiklik sayacı, aralık uyarısı ve kaydetme.
   Her alanın kayıtlı değeri data-saved içindedir; yalnızca ondan farklı olan alanlar sunucuya gönderilir. */
const form = document.getElementById("case-data-form");
const fields = form ? [...form.querySelectorAll("[data-field]")] : [];
const editable = !!document.getElementById("save");
const preview = !!form && "preview" in form.dataset;
const field = id => form.querySelector(`[data-field="${id}"]`);

function showTab(id, focus) {
    document.querySelectorAll("[role=tab]").forEach(t => t.setAttribute("aria-selected", t.id === `tab-${id}`));
    form.querySelectorAll("[role=tabpanel]").forEach(p => { p.hidden = p.id !== `panel-${id}`; });
    document.querySelectorAll("[data-active]").forEach(i => { i.value = id; });
    const url = new URL(location.href);
    url.searchParams.set("section_id", id);
    url.searchParams.delete("saved");
    history.replaceState(null, "", url);
    if (focus) {
        window.scrollTo({ top: 0 });
        const first = document.querySelector(`#panel-${id} .a :is(input, select):not(:disabled)`);
        if (first) first.focus({ preventScroll: true });
    }
}

/* ---- alan okuma ve yazma ---- */
const inputs = f => [...f.querySelectorAll(`[name="var_${f.dataset.field}"]`)];
const naBox = f => f.querySelector(".na input");
const ackBox = f => f.querySelector(".ui-warn input");
function valueOf(f) {
    const all = inputs(f);
    if (all[0] && all[0].type === "radio") return (all.find(i => i.checked) || { value: "" }).value;
    return all[0] ? all[0].value.trim() : "";
}
function setValue(f, value) {
    inputs(f).forEach(i => { if (i.type === "radio") i.checked = i.value === value; else i.value = value; });
    refresh();
}
const toNumber = text => Number(text.replace(",", "."));
function isChanged(f) {
    const na = naBox(f).checked, saved = f.dataset.saved;
    if (na !== (f.dataset.savedNa === "1")) return true;
    if (na) return false;
    const value = valueOf(f);
    if (f.dataset.type === "numeric" && value && saved && toNumber(value) === toNumber(saved)) return false;
    return value !== saved;
}
/* "" sorun yok; "number" sayı değil; "range" beklenen aralığın dışında */
function problemOf(f) {
    const value = valueOf(f);
    if (f.dataset.type !== "numeric" || naBox(f).checked || value === "") return "";
    const n = toNumber(value), { min, max } = f.dataset;
    if (!Number.isFinite(n)) return "number";
    return (min !== "" && n < Number(min)) || (max !== "" && n > Number(max)) ? "range" : "";
}
function rangeText({ min, max }) {
    const show = x => String(Number(x)).replace(".", ",");
    if (min !== "" && max !== "") return `Beklenen aralık ${show(min)} - ${show(max)}.`;
    return min !== "" ? `En az ${show(min)} bekleniyor.` : `En çok ${show(max)} bekleniyor.`;
}
const isBlocking = f => { const p = isChanged(f) && problemOf(f); return p === "number" || (p === "range" && !ackBox(f).checked); };
const changed = () => fields.filter(isChanged);

/* ---- ekranı güncel duruma getirir ---- */
function refresh() {
    if (!editable) return;
    fields.forEach(f => {
        const na = naBox(f).checked, clear = f.querySelector("[data-clear]"), warn = f.querySelector(".ui-warn");
        inputs(f).forEach(i => { i.disabled = na; });
        if (clear) clear.hidden = na || valueOf(f) === "";
        if (warn) {
            const problem = problemOf(f);
            warn.hidden = !problem || (problem === "range" && !isChanged(f));    // kayıtlı değer daha önce onaylandı
            const text = problem === "number" ? "Sayısal bir değer girin." : problem ? `${rangeText(f.dataset)} Lütfen kontrol edin.` : "";
            if (warn.firstElementChild.textContent !== text) warn.firstElementChild.textContent = text;
            warn.querySelector("label").hidden = problem !== "range";
        }
        f.classList.toggle("is-changed", isChanged(f));
    });
    const n = changed().length, status = document.getElementById("save-status");
    form.querySelectorAll("[role=tabpanel]").forEach(p => {
        const own = fields.filter(f => p.contains(f)), full = own.filter(f => naBox(f).checked || valueOf(f)).length;
        const tab = document.getElementById(p.id.replace("panel", "tab"));
        tab.querySelector(".dot").className = "dot dot-" + (own.length && full === own.length ? "complete" : full ? "partial" : "empty");
        tab.querySelector(".n").textContent = `${full} / ${own.length}`;
        tab.querySelector(".warn").hidden = !own.some(isBlocking);
    });
    document.getElementById("save").disabled = !n;
    document.getElementById("undo").hidden = !n;
    if (preview) return;
    if (n) status.textContent = `${n} değişiklik kaydedilmedi`;
    else if (status.classList.contains("is-dirty")) status.textContent = "Kaydedilmemiş değişiklik yok";
    status.classList.toggle("is-dirty", n > 0);
}
function undoAll() {
    fields.forEach(f => {
        naBox(f).checked = f.dataset.savedNa === "1";
        if (ackBox(f)) ackBox(f).checked = false;
        inputs(f).forEach(i => { if (i.type === "radio") i.checked = i.value === f.dataset.saved; else i.value = f.dataset.saved; });
    });
    refresh();
}
function confirmLock(empty) {
    if (editable && changed().length) {
        document.getElementById("save-status").textContent = "Kilitlemeden önce değişiklikleri kaydedin";
        document.getElementById("save").focus();
        return false;
    }
    return !empty || confirm(empty + " alan boş. Yine de kilitlensin mi?\n\nVerisi olmayan alanlar için kilitlemeden önce \"Veri yok\" işaretleyebilirsiniz.");
}

if (editable) {
    form.addEventListener("input", e => {
        const f = e.target.closest("[data-field]");
        if (e.target === naBox(f)) {
            if (e.target.checked && valueOf(f) && !confirm("Bu alandaki değer silinip \"Veri yok\" olarak işaretlenecek. Emin misiniz?")) e.target.checked = false;
            else if (e.target.checked) setValue(f, "");
        } else if (e.target !== ackBox(f) && ackBox(f)) {
            ackBox(f).checked = false;                       // değer değişti: önceki onay geçersiz
        }
        refresh();
    });
    form.addEventListener("submit", e => {
        const bad = fields.find(isBlocking);
        if (preview) { e.preventDefault(); return; }
        if (bad || !changed().length) {
            e.preventDefault();
            if (!bad) return;
            showTab(bad.closest("[role=tabpanel]").id.replace("panel-", ""));
            (problemOf(bad) === "range" ? ackBox(bad) : inputs(bad)[0]).focus();
            document.getElementById("save-status").textContent = problemOf(bad) === "range" ? "Aralık dışındaki değeri önce onaylayın" : "Sayı olmayan değeri düzeltin";
            return;
        }
        form.elements.fields.value = changed().map(f => f.dataset.field).join(",");
        window.onbeforeunload = null;
    });
    window.onbeforeunload = e => { if (changed().length && !preview) { e.preventDefault(); return ""; } };
    document.addEventListener("keydown", e => {
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
            e.preventDefault();
            form.requestSubmit();
        }
    });
    window.addEventListener("pageshow", refresh);            // geri tuşuyla dönülünce tarayıcı eski değerleri doldurabilir
    refresh();
}
