/* Form tasarımı: soru ekleme ve düzenleme kutusu. Kutu tektir; listede ilgili satırın yerinde veya sonda açılır. */
(function () {
    "use strict";
    const setup = JSON.parse(document.getElementById("setup").textContent);
    const list = document.getElementById("questions"), addButton = document.getElementById("add-question");
    if (!list) return;
    const base = `/project/${setup.project}`;
    let box = null, dirty = false;

    const TR = { "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u" };
    function suggest(text) {
        const code = text.toLocaleLowerCase("tr").replace(/[çğıöşü]/g, c => TR[c]).normalize("NFKD")
            .replace(/[^\x00-\x7f]/g, "").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 32);
        return /^\d/.test(code) ? "s_" + code : code;
    }

    function close() {
        if (!box) return;
        const row = box.previousElementSibling;
        box.remove();
        if (row) row.hidden = false;
        addButton.hidden = false;
        box = null;
        dirty = false;
    }

    function open(question) {
        if (dirty && !confirm("Açık soruda kaydedilmemiş değişiklikler var. Vazgeçilsin mi?")) return;
        close();
        const form = document.getElementById("question-form").content.firstElementChild.cloneNode(true);
        const $ = sel => form.querySelector(sel), options = $("[data-options]"), problem = $("[data-problem]");
        const q = question || { label: "", code: "", type: "numeric", unit: "", min: "", max: "", options: [], visits: [setup.baseline], fixed_visits: [] };
        let auto = !question;

        $("#q-label").value = q.label; $("#q-code").value = q.code; $("#q-type").value = q.type;
        $("#q-unit").value = q.unit; $("#q-min").value = q.min; $("#q-max").value = q.max;
        form.querySelectorAll("[name=visit_ids]").forEach(v => {
            v.checked = q.visits.includes(Number(v.value));
            if (q.fixed_visits.includes(Number(v.value))) { v.disabled = true; v.parentElement.title = "Veri girilmiş, kaldırılamaz"; }
        });
        if (q.has_data) {                                     // kapalı liste gönderilmez; tür gizli alanla gider
            const keep = document.createElement("input");
            keep.type = "hidden"; keep.name = "var_type"; keep.value = q.type;
            form.append(keep);
            $("#q-type").disabled = true;
            $("[data-type-note]").hidden = false;
        }
        form.action = question ? `${base}/variables/${q.id}/edit` : `${base}/sections/${setup.section}/variables/create`;
        $("[data-save]").textContent = question ? "Değişikliği kaydet" : "Soruyu ekle";
        if (question) {
            const del = $("[data-delete]");
            del.hidden = false;
            del.formAction = `${base}/variables/${q.id}/delete`;
            del.dataset.ask = q.has_data ? `“${q.label}” silinsin mi? Veri girildiği için arşive alınır ve geri yüklenebilir.` : `“${q.label}” silinsin mi?`;
        }

        function addOption(o) {
            const row = document.createElement("div");
            row.className = "ui-set";
            row.style.cssText = "gap: 8px; flex-wrap: nowrap";
            row.innerHTML = '<input name="choice_codes" inputmode="numeric" aria-label="Kod" class="ui-input" style="width: 64px; text-align: center; flex: none">' +
                '<input name="choice_labels" aria-label="Seçenek" placeholder="Seçenek" class="ui-input" style="width: 280px; min-width: 0" maxlength="120"><button type="button" class="ui-act">Kaldır</button>';
            const [code, label, remove] = row.children;
            code.value = o.code; label.value = o.label;
            if (o.used) { code.readOnly = true; code.style.background = "#eef2f5"; remove.disabled = true; remove.textContent = "Kullanılıyor"; remove.title = "Bu seçenekle kayıtlı veri var"; }
            remove.addEventListener("click", () => { row.remove(); dirty = true; });
            options.append(row);
            return label;
        }
        const nextCode = () => Math.max(-1, ...[...options.querySelectorAll("[name=choice_codes]")].map(i => parseInt(i.value, 10) || 0)) + 1;
        q.options.forEach(addOption);
        $("[data-add-option]").addEventListener("click", () => { addOption({ code: nextCode(), label: "" }).focus(); dirty = true; });

        function showType() {
            const type = $("#q-type").value;
            form.querySelectorAll("[data-for]").forEach(d => { d.hidden = d.dataset.for !== type; });
            if (type === "single_choice" && !options.children.length) [{ code: 0, label: "Yok" }, { code: 1, label: "Var" }].forEach(addOption);
        }
        $("#q-type").addEventListener("change", showType);
        showType();

        /* Sunucudaki kuralların aynısı; amaç, sayfa yenilenip yazılanlar kaybolmadan uyarmak */
        function check() {
            const code = $("#q-code").value.trim(), type = $("#q-type").value, num = id => Number($(id).value.trim().replace(",", "."));
            if (!$("#q-label").value.trim()) return ["#q-label", "Sorunun adını yazın."];
            if (!/^[a-z][a-z0-9_]{0,63}$/.test(code)) return ["#q-code", "Değişken adı küçük harfle başlamalı; boşluk ve Türkçe harf olmaz."];
            if (code in setup.names && setup.names[code] !== q.id) return ["#q-code", "Bu değişken adı kullanılıyor, başka bir ad yazın."];
            if (type === "numeric") {
                if (!Number.isFinite(num("#q-min"))) return ["#q-min", "En az sınırı sayı olmalı."];
                if (!Number.isFinite(num("#q-max"))) return ["#q-max", "En çok sınırı sayı olmalı."];
                if ($("#q-min").value.trim() && $("#q-max").value.trim() && num("#q-min") > num("#q-max")) return ["#q-min", "En az sınırı, en çok sınırından büyük olamaz."];
            }
            if (type === "single_choice") {
                const rows = [...options.children].filter(r => r.children[1].value.trim()), codes = rows.map(r => r.children[0].value.trim());
                if (rows.length < 2) return ["[name=choice_labels]", "En az iki seçenek yazın."];
                if (codes.some(c => !/^-?\d+$/.test(c))) return ["[name=choice_codes]", "Seçenek kodları tam sayı olmalı."];
                if (new Set(codes.map(Number)).size < codes.length) return ["[name=choice_codes]", "İki seçeneğin kodu aynı olamaz."];
            }
            const visits = [...form.querySelectorAll("[name=visit_ids]")];
            if (visits.length && !visits.some(v => v.checked)) return ["[name=visit_ids]", "En az bir zaman noktası seçin."];
            return null;
        }
        form.addEventListener("input", e => {
            dirty = true;
            problem.textContent = "";
            if (e.target.id === "q-code") auto = false;
            if (e.target.id === "q-label" && auto) $("#q-code").value = suggest(e.target.value);
        });
        form.addEventListener("submit", e => {
            if (e.submitter && e.submitter.hasAttribute("data-delete")) { dirty = false; return; }
            const bad = check();
            if (bad) { e.preventDefault(); problem.textContent = bad[1]; const el = $(bad[0]); if (el) el.focus(); return; }
            dirty = false;
        });
        $("[data-cancel]").addEventListener("click", close);

        box = form;
        if (question) {
            const row = document.getElementById(`q-${q.id}`);
            row.hidden = true;
            row.after(form);
        } else {
            list.append(form);
            addButton.hidden = true;
        }
        $("#q-label").focus();
    }

    addButton.addEventListener("click", () => open(null));
    list.addEventListener("click", e => {
        const b = e.target.closest("[data-edit]");
        if (b) open(setup.questions.find(q => q.id === Number(b.dataset.edit)));
    });
    window.addEventListener("beforeunload", e => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
})();
