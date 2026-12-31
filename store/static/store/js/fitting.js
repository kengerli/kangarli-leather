/* Fitting room: swaps the jacket or the hat without a reload. Every choice is also a
   plain link, so the page works, and can be shared, without this file. */
(function () {
    'use strict';
    var room = document.getElementById('fitting');
    var layers = { jacket: document.getElementById('fitJacket'), hat: document.getElementById('fitHat') };
    var latest = {};

    function current(kind) { return room.querySelector('[data-kind="' + kind + '"][aria-current]'); }

    function wear(link) {
        var kind = link.dataset.kind, layer = layers[kind], line = room.querySelector('[data-line="' + kind + '"]');
        var old = current(kind);
        if (old) old.removeAttribute('aria-current');
        link.setAttribute('aria-current', 'true');
        line.hidden = !link.dataset.fit;
        if (link.dataset.fit) {
            line.href = link.dataset.url;
            line.children[0].textContent = link.dataset.name;
            line.children[1].textContent = link.dataset.price;
        }
        layers.jacket.alt = room.dataset.stage + ': ' + ['jacket', 'hat'].map(function (k) {
            return current(k) && current(k).dataset.name;
        }).filter(Boolean).join(', ');

        // Show the new piece only once it has loaded, and only if it is still the choice
        latest[kind] = link;
        if (!link.dataset.fit) { layer.hidden = true; return; }
        var next = new Image();
        next.onload = function () {
            if (latest[kind] !== link) return;
            var fresh = layer.cloneNode();
            fresh.src = next.src;
            fresh.hidden = false;
            fresh.classList.add('is-new');
            if (kind === 'jacket') {
                // the old jacket stays underneath while the new one appears over it
                layer.after(fresh);
                layer.removeAttribute('id');
                setTimeout(function () { layer.remove(); }, 900);
            } else {
                layer.replaceWith(fresh);
            }
            layers[kind] = fresh;
        };
        next.src = link.dataset.fit;
    }

    room.addEventListener('click', function (e) {
        var link = e.target.closest('[data-kind]');
        if (!link || e.metaKey || e.ctrlKey || e.shiftKey) return;
        e.preventDefault();
        if (link.hasAttribute('aria-current')) return;
        wear(link);
        var query = '?jacket=' + current('jacket').dataset.id, hat = current('hat').dataset.id;
        history.replaceState(null, '', query + (hat ? '&hat=' + hat : ''));
        room.querySelectorAll('[data-kind]').forEach(function (a) {
            var j = a.dataset.kind === 'jacket' ? a.dataset.id : current('jacket').dataset.id;
            var h = a.dataset.kind === 'hat' ? a.dataset.id : hat;
            a.href = '?jacket=' + j + (h ? '&hat=' + h : '');
        });
    });
})();
