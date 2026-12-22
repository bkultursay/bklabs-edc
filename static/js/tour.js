/* Rehberli tur: gerçek sayfanın üzerinde sırayla beliren kutucuklar. Adımlar demo_tour.py dosyasından gelir. */
(function () {
    "use strict";
    var cfg = JSON.parse(document.getElementById("tour-config").textContent);
    var KEY = "bk_tur_" + cfg.area + "_" + cfg.role;     // her demo alanı ve rol için ayrı
    var wide = window.matchMedia("(min-width: 900px)");
    var calm = window.matchMedia("(prefers-reduced-motion: reduce)");
    var store = {
        get: function () { try { return JSON.parse(sessionStorage.getItem(KEY)) || {}; } catch (e) { return {}; } },
        set: function (v) { try { sessionStorage.setItem(KEY, JSON.stringify(v)); } catch (e) { memory = v; } }
    };
    var memory = {};
    var ring, box, target, frame;

    function el(tag, cls, text) {
        var n = document.createElement(tag);
        if (cls) n.className = cls;
        if (text) n.textContent = text;
        return n;
    }
    function button(text, cls, fn) {
        var b = el("button", "bt-btn " + (cls || ""), text);
        b.type = "button";
        b.addEventListener("click", fn);
        return b;
    }
    function clear() {
        [ring, box].forEach(function (n) { if (n) n.remove(); });
        ring = box = target = null;
        window.removeEventListener("scroll", schedule, true);
        window.removeEventListener("resize", schedule);
    }
    function schedule() {
        if (!frame) frame = requestAnimationFrame(function () { frame = null; place(); });
    }

    /* Bulunduğumuz sayfa bu adımın sayfası mı? (adresteki fazladan parametreler önemsiz) */
    function here(step) {
        var want = new URL(step.url, location.origin), now = new URL(location.href);
        if (want.pathname !== now.pathname) return false;
        var first = want.pathname === "/dashboard" ? "#projects" : "";    // # ile sekme açan sayfalar: panel ve analiz
        if ((first || want.hash) && (want.hash || first) !== (now.hash || first)) return false;
        var ok = true;
        want.searchParams.forEach(function (v, k) { if (now.searchParams.get(k) !== v) ok = false; });
        return ok;
    }
    function go(i) {
        store.set({ i: i });
        var step = cfg.steps[i];
        if (!step || here(step)) return render();
        clear();
        var want = new URL(step.url, location.origin);
        var samePage = want.pathname === location.pathname && want.search === location.search;
        if (samePage) {                                  // yalnızca # değişince sayfa kendiliğinden yenilenmez
            history.replaceState(null, "", step.url);
            location.reload();
        } else {
            location.assign(step.url);
        }
    }
    function close() { store.set({ done: true }); clear(); }

    function shell(label) {
        clear();
        box = el("div", "bt-box");
        box.setAttribute("role", "dialog");
        box.setAttribute("aria-label", label);
        return box;
    }
    function show(focusOn) {
        document.body.appendChild(box);
        if (focusOn) focusOn.focus({ preventScroll: true });
    }

    function welcome() {
        shell("Demo alanına hoş geldiniz").classList.add("bt-center");
        box.appendChild(el("h2", "bt-title", "Demo alanına hoş geldiniz"));
        if (!wide.matches) {
            box.appendChild(el("p", "bt-text", "En iyi deneyim için bilgisayar kullanın. Rehberli tur telefonda açılmaz; örnek çalışmayı yine de gezebilirsiniz."));
            var ok = button("Tamam", "bt-main", close), r = el("div", "bt-row bt-end");
            r.appendChild(ok); box.appendChild(r);
            return show(ok);
        }
        box.appendChild(el("p", "bt-text", "Yayımlanmış bir çalışmadan türetilen sentetik veriler üzerinden kısa bir tura katılmanızı öneririz. Dilediğiniz veriyi değiştirebilirsiniz."));
        box.appendChild(el("p", "bt-note", cfg.roleLabel + " turu, " + cfg.steps.length + " adım"));
        var row = el("div", "bt-row bt-end"), start = button("Turu başlat", "bt-main", function () { go(0); });
        row.appendChild(button("Kendim gezeceğim", "", close));
        row.appendChild(start);
        box.appendChild(row);
        show(start);
    }
    function finish() {
        shell("Tur bitti").classList.add("bt-center");
        box.appendChild(el("h2", "bt-title", "Tur bitti"));
        box.appendChild(el("p", "bt-text", "Şimdi aynı çalışmaya başka bir rolle bakabilirsiniz."));
        if (cfg.feedback) {
            var p = el("p", "bt-text"), a = el("a", "bt-link", "Görüşünüzü bildirin");
            a.href = cfg.feedback; a.target = "_blank"; a.rel = "noopener";
            p.appendChild(a); p.appendChild(document.createTextNode(", birkaç dakikanızı alır."));
            box.appendChild(p);
        }
        var row = el("div", "bt-row bt-end");
        row.appendChild(button("Gezmeye devam et", "", close));
        var change = button("Rol değiştir", "bt-main", function () { close(); location.assign("/tur"); });
        row.appendChild(change); box.appendChild(row);
        show(change);
    }
    /* Kişi tur sırasında başka sayfaya geçtiyse köşede küçük bir hatırlatma kalır */
    function pill(i) {
        shell("Tura dön").classList.add("bt-pill");
        box.appendChild(el("span", "", "Tur: " + (i + 1) + " / " + cfg.steps.length));
        box.appendChild(button("Tura dön", "bt-main", function () { go(i); }));
        box.appendChild(button("Kapat", "", close));
        show();
    }

    function render() {
        var state = store.get();
        if (state.i === undefined && memory.i !== undefined) state = memory;
        if (state.done || state.i === undefined || !wide.matches) return clear();
        var i = state.i, step = cfg.steps[i];
        if (!step) return finish();
        if (!here(step)) return pill(i);

        shell(step.title);
        var head = el("div", "bt-row");
        head.appendChild(el("span", "bt-note", (i + 1) + " / " + cfg.steps.length));
        head.appendChild(button("Kapat", "bt-quiet", close));
        box.appendChild(head);
        box.appendChild(el("h2", "bt-title", step.title));
        var text = el("p", "bt-text", step.text);
        text.setAttribute("aria-live", "polite");
        box.appendChild(text);
        var row = el("div", "bt-row bt-end");
        if (i > 0) row.appendChild(button("Geri", "", function () { go(i - 1); }));
        var next = button(i + 1 < cfg.steps.length ? "İleri" : "Bitir", "bt-main", function () { go(i + 1); });
        row.appendChild(next);
        box.appendChild(row);

        target = document.querySelector(step.target);
        if (target && !target.getClientRects().length) target = null;
        if (target) {
            ring = el("div", "bt-ring");
            document.body.appendChild(ring);
            var r = target.getBoundingClientRect(), room = window.innerHeight - 90;
            var top = r.height > room * 0.6 ? r.top - 110 : r.top - (window.innerHeight - r.height) / 2;
            window.scrollBy({ top: top, behavior: "auto" });
            window.addEventListener("scroll", schedule, true);
            window.addEventListener("resize", schedule);
        } else {
            box.classList.add("bt-center");
            // Hedef sonradan gelebilir (analiz sonucu); sayfa yeni içeriği "resize" olayıyla bildirir
            window.addEventListener("resize", function () { if (document.querySelector(step.target)) render(); }, { once: true });
        }
        show(next);
        place();
        setTimeout(place, 350);                          // yazı tipi ve simgeler yerleşince konumu düzelt
    }

    /* Kutucuğu öğenin en uygun yanına koyar; ekranın dışına taşırmaz */
    function place() {
        if (!target || !box || !ring) return;
        var r = target.getBoundingClientRect(), pad = 6, gap = 14, top0 = 52;
        var W = window.innerWidth, H = window.innerHeight, w = box.offsetWidth, h = box.offsetHeight;
        var a = { l: Math.max(4, r.left - pad), t: Math.max(top0 - 4, r.top - pad),
                  r: Math.min(W - 4, r.right + pad), b: Math.min(H - 4, r.bottom + pad) };
        ring.style.left = a.l + "px"; ring.style.top = a.t + "px";
        ring.style.width = Math.max(0, a.r - a.l) + "px"; ring.style.height = Math.max(0, a.b - a.t) + "px";
        var x, y, cx = Math.min(Math.max(12, a.l), W - w - 12), cy = Math.min(Math.max(top0, a.t), H - h - 12);
        if (a.b + gap + h < H) { x = cx; y = a.b + gap; }
        else if (a.t - gap - h > top0) { x = cx; y = a.t - gap - h; }
        else if (a.r + gap + w < W) { x = a.r + gap; y = cy; }
        else if (a.l - gap - w > 0) { x = a.l - gap - w; y = cy; }
        else { x = W - w - 24; y = H - h - 24; }         // öğe ekranı kaplıyorsa sağ alt köşe
        box.style.left = x + "px"; box.style.top = y + "px";
    }

    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && box && !box.classList.contains("bt-pill")) close();
    });
    window.addEventListener("hashchange", render);
    wide.addEventListener("change", render);
    if (calm.matches) document.documentElement.classList.add("bt-calm");

    var url = new URL(location.href);
    if (url.searchParams.has("tur")) {                   // bir rol kartına yeni basıldı
        url.searchParams.delete("tur");
        history.replaceState(null, "", url.pathname + url.search + url.hash);
        store.set({});
        welcome();
    } else {
        render();
    }
})();
