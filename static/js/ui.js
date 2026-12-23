/* Bütün sayfaların ortak davranışları. HTML'de yalnızca data-* yazılır:
   data-ask="..."        formu veya düğmeyi göndermeden önce sorar
   data-toggle="#id"     kutuyu açar/kapatır; data-hide="#id" açıkken gizlenecek öğe
   data-copy="..."       metni panoya kopyalar
   data-copy-link        formu gönderir, dönen bağlantıyı kopyalar, sayfayı yeniler */
(function () {
    "use strict";
    var KEEP = "ui_scroll";

    function toggle(sel) {
        var box = document.querySelector(sel), open = box.hidden;
        box.hidden = !open;
        document.querySelectorAll('[data-toggle="' + sel + '"]').forEach(function (b) {
            b.setAttribute("aria-expanded", open);
            if (b.dataset.hide) document.querySelectorAll(b.dataset.hide).forEach(function (h) { h.hidden = open; });
            if (b.dataset.openText) { b.dataset.closedText = b.dataset.closedText || b.textContent; b.textContent = open ? b.dataset.openText : b.dataset.closedText; }
        });
        if (open) { var first = box.querySelector("input:not([type=hidden]), textarea, select"); if (first) first.focus(); }
    }
    function copied(button, ok) {
        var old = button.dataset.old || button.textContent;
        button.dataset.old = old;
        button.textContent = ok ? "Kopyalandı" : "Kopyalanamadı";
        setTimeout(function () { button.textContent = old; }, 2000);
    }
    document.addEventListener("click", function (e) {
        var t = e.target.closest("[data-toggle]"), c = e.target.closest("[data-copy]");
        if (t) toggle(t.dataset.toggle);
        if (c) navigator.clipboard.writeText(c.dataset.copy).then(function () { copied(c, true); }, function () { copied(c, false); });
    });
    document.addEventListener("submit", function (e) {
        var by = e.submitter, ask = (by && by.dataset.ask) || e.target.dataset.ask;
        if (e.defaultPrevented) return;
        if (ask && !confirm(ask)) { e.preventDefault(); return; }
        if (e.target.matches("[data-copy-link]")) {
            e.preventDefault();
            if (by) by.disabled = true;
            var link = fetch(e.target.action, { method: "POST", body: new FormData(e.target), headers: { Accept: "application/json" } })
                .then(function (r) { if (!(r.headers.get("content-type") || "").includes("json")) throw new Error(); return r.json(); })
                .then(function (d) { return d.url; });
            // Safari, beklenen kopyalamaya yalnızca söz (promise) verilirse izin verir
            var copy = window.ClipboardItem
                ? navigator.clipboard.write([new ClipboardItem({ "text/plain": link.then(function (u) { return new Blob([u], { type: "text/plain" }); }) })])
                : link.then(function (u) { return navigator.clipboard.writeText(u); });
            copy.then(function () { return true; }, function () { return false; }).then(function (ok) {
                return link.then(function () { sessionStorage.setItem("ui_note", ok ? "Bağlantı oluşturuldu ve kopyalandı." : "Bağlantı oluşturuldu. Listeden kopyalayabilirsiniz."); }, function () {});
            }).then(function () { keep(); location.assign(location.pathname); });
            return;
        }
        if (e.target.method === "post") keep();
    });

    /* Kaydedince aynı sayfaya dönülüyorsa sayfa başa atlamasın */
    function keep() { try { sessionStorage.setItem(KEEP, JSON.stringify([location.pathname, window.scrollY])); } catch (e) { /* özel pencere */ } }
    try {
        var was = JSON.parse(sessionStorage.getItem(KEEP) || "null"), note = sessionStorage.getItem("ui_note"), box = document.getElementById("ui-note");
        sessionStorage.removeItem(KEEP);
        if (was && was[0] === location.pathname && !document.querySelector("[role=alert]:not([hidden])")) window.scrollTo(0, was[1]);
        if (note && box) { box.textContent = note; box.hidden = false; }
        sessionStorage.removeItem("ui_note");
    } catch (e) { /* özel pencere */ }
    if (window.lucide) lucide.createIcons();
})();
