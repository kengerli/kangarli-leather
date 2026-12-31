/* The site's few movements. Loaded in <head> on purpose: `pagereveal` fires before
   the first paint. Without this file, or with "reduce motion" on, pages just appear. */
(function () {
    'use strict';
    var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var PRODUCT = /\/product\/\d+\//;

    /* ── From the catalog to the product page: the photo travels ──
       The product page's photo stage is called "piece" in atelier.css. The photo that
       was clicked takes the same name, and the browser moves one into the other. */
    function name(img, value) { if (img) img.style.viewTransitionName = value; }
    function clearNames() {
        document.querySelectorAll('[data-travels]').forEach(function (img) {
            name(img, '');
            img.removeAttribute('data-travels');
        });
        name(document.getElementById('pgalleryStage'), '');
    }
    function travel(img) {
        clearNames();
        name(document.getElementById('pgalleryStage'), 'none');  // a name may appear only once
        name(img, 'piece');
        img.setAttribute('data-travels', '');
    }
    // White studio photos only look right over their paper background, so a catalog
    // tile travels whole; a dark cut-out or a location shot travels by itself.
    function carrier(link) {
        return link.querySelector('.piece-photo') || link.querySelector('img');
    }
    function onScreen(img) {
        var r = img.getBoundingClientRect();
        return r.width > 0 && r.bottom > 0 && r.top < window.innerHeight;
    }

    if (!still) {
        document.addEventListener('click', function (e) {
            if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
            var link = e.target.closest && e.target.closest('a[href]');
            if (!link) return;
            var img = PRODUCT.test(link.pathname) && carrier(link);
            if (img && onScreen(img)) travel(img); else clearNames();
        });

        window.addEventListener('pagereveal', function (e) {
            var from = null;
            try {
                from = sessionStorage.getItem('lastPiece');
                if (PRODUCT.test(location.pathname)) sessionStorage.setItem('lastPiece', location.pathname);
                else sessionStorage.removeItem('lastPiece');
            } catch (_) { /* private mode */ }
            clearNames();
            if (!e.viewTransition || !from || PRODUCT.test(location.pathname)) return;
            // Coming back: the photo returns to its place in the list.
            var links = document.querySelectorAll('a[href="' + CSS.escape(from).replace(/\\/g, '') + '"]');
            for (var i = 0; i < links.length; i++) {
                var img = carrier(links[i]);
                if (img && onScreen(img)) {
                    travel(img);
                    e.viewTransition.finished.then(clearNames, clearNames);
                    break;
                }
            }
        });
    }

    /* ── Large photos open upwards once, when they come into view ── */
    function openPhotos() {
        if (still) return;
        var waiting = [].filter.call(document.querySelectorAll(
            '.lead-piece img, .pair-item > img, .pair-flat, .maker > img, .recent .piece-photo, .story-photo > img, .person > img, .pd-macro'
        ), function (el) { return el.getBoundingClientRect().top > window.innerHeight * 0.9; });
        if (!waiting.length) return;
        waiting.forEach(function (el) { el.classList.add('is-shut'); });

        function open(el) {
            var img = el.tagName === 'IMG' ? el : el.querySelector('img');
            var done = false;
            function go() { if (!done) { done = true; el.classList.add('is-opening'); el.classList.remove('is-shut'); } }
            if (!img || img.complete) return go();
            img.addEventListener('load', go);
            img.addEventListener('error', go);
            setTimeout(go, 1500);
        }
        var queued = false;
        function look() {
            queued = false;
            waiting = waiting.filter(function (el) {
                if (el.getBoundingClientRect().top > window.innerHeight * 0.86) return true;
                open(el);
                return false;
            });
            if (!waiting.length) {
                window.removeEventListener('scroll', ask);
                window.removeEventListener('resize', ask);
            }
        }
        function ask() { if (!queued) { queued = true; requestAnimationFrame(look); } }
        window.addEventListener('scroll', ask, { passive: true });
        window.addEventListener('resize', ask);
    }

    /* ── Add to bag without leaving the page ── */
    function bag() {
        var form = document.getElementById('buyForm');
        if (!form || !window.fetch) return;
        var button = form.querySelector('.buy-bar button');
        var note = form.querySelector('.buy-note');
        var label = button.textContent;
        var timer;
        function say(text) { button.classList.add('is-turning'); setTimeout(function () { button.textContent = text; button.classList.remove('is-turning'); }, still ? 0 : 220); }

        form.addEventListener('submit', function (e) {
            if (e.submitter && e.submitter !== button) return;  // the wishlist button shares this form
            e.preventDefault();
            if (button.disabled) return;
            button.disabled = true;
            clearTimeout(timer);
            note.textContent = '';
            fetch(form.action, { method: 'POST', body: new FormData(form), headers: { 'X-Requested-With': 'XMLHttpRequest' } })
                .then(function (r) {
                    if (!r.ok) throw new Error(r.status);
                    return r.json();
                })
                .then(function (data) {
                    document.querySelectorAll('[data-bag-count]').forEach(function (el) {
                        el.textContent = data.count ? ' (' + data.count + ')' : '';
                        el.classList.remove('is-new');
                        void el.offsetWidth;  // restart the fade
                        el.classList.add('is-new');
                    });
                    note.textContent = data.note;
                    if (data.added) say(button.dataset.added);
                    timer = setTimeout(function () { if (data.added) say(label); }, 2400);
                })
                .catch(function () { note.textContent = button.dataset.failed; })
                .then(function () { button.disabled = false; });
        });
    }

    document.addEventListener('DOMContentLoaded', function () { openPhotos(); bag(); });
})();
