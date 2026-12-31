/* The conversation with Fiko. Text is only ever inserted as text, never as HTML. */
(function () {
    'use strict';
    var root = document.getElementById('fiko');
    var form = root.querySelector('form');
    var KEY = 'fiko_chat_v2', IDEA = 'fiko_idea';
    var ideas = root.querySelectorAll('.fiko-ideas button');

    function store(key, value) {
        try {
            if (value === undefined) return sessionStorage.getItem(key);
            if (value === null) sessionStorage.removeItem(key); else sessionStorage.setItem(key, value);
        } catch (_) { return null; }
    }

    if (!form) {
        // Guests: keep the chosen idea and ask it right after they log in
        ideas.forEach(function (b) {
            b.addEventListener('click', function () {
                store(IDEA, b.textContent.trim());
                location.href = root.querySelector('a.solid').href;
            });
        });
        return;
    }

    var talk = root.querySelector('.fiko-talk'), wait = root.querySelector('.fiko-wait');
    var field = form.querySelector('textarea'), send = form.querySelector('button');
    var reset = document.getElementById('fikoReset');
    var log = [], busy = false;

    function make(tag, cls, text) {
        var el = document.createElement(tag);
        if (cls) el.className = cls;
        if (text) el.textContent = text;
        return el;
    }
    function picture(src, alt) {
        var img = make('img');
        img.src = src;
        img.alt = alt || '';
        return img;
    }

    function show(turn) {
        var el = make('div', 'fiko-turn is-new ' + (turn.role === 'user' ? 'from-you' : 'from-fiko'));
        el.appendChild(make('p', '', turn.text));
        if (turn.look) {
            var look = make('a', 'fiko-look');
            look.href = turn.look.url;
            var stage = make('span', 'fit-stage');
            stage.appendChild(picture(turn.look.jacket, root.dataset.look));
            if (turn.look.hat) {
                var hat = picture(turn.look.hat);
                hat.className = 'fit-hat';
                stage.appendChild(hat);
            }
            look.appendChild(stage);
            look.appendChild(make('span', 'line-link', root.dataset.fitting));
            el.appendChild(look);
        }
        if (turn.products && turn.products.length) {
            var row = make('div', 'fiko-pieces');
            turn.products.forEach(function (p) {
                var a = make('a'), shot = make('span', 'piece-photo');
                a.href = p.url;
                if (p.image) shot.appendChild(picture(p.image));
                a.appendChild(shot);
                a.appendChild(make('span', '', p.name));
                a.appendChild(make('span', 'quiet', Number(p.price).toLocaleString('ru-RU') + ' AZN'));
                row.appendChild(a);
            });
            el.appendChild(row);
        }
        talk.appendChild(el);
        root.classList.add('is-talking');
        return el;
    }
    function keep(turn) {
        log.push(turn);
        store(KEY, JSON.stringify(log.slice(-30)));
        reset.hidden = false;
    }
    function toView(el) {
        var calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        el.scrollIntoView({ block: 'start', behavior: calm ? 'auto' : 'smooth' });
    }
    function grow() {
        field.style.height = 'auto';
        field.style.height = Math.min(field.scrollHeight, 140) + 'px';
    }

    function ask(text) {
        text = text.trim();
        if (!text || busy) return;
        busy = send.disabled = true;
        var history = log.map(function (t) { return { role: t.role, content: t.text }; }).slice(-10);
        var mine = { role: 'user', text: text };
        var el = show(mine);
        field.value = '';
        grow();
        wait.hidden = false;
        toView(el);

        fetch(root.dataset.url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': form.querySelector('[name=csrfmiddlewaretoken]').value
            },
            body: JSON.stringify({ message: text, history: history })
        }).then(function (r) {
            return r.json().catch(function () { return {}; });
        }).then(function (data) {
            if (!data.success) throw new Error(data.message || root.dataset.error);
            var turn = { role: 'assistant', text: data.reply, products: data.products, look: data.look };
            keep(mine);
            keep(turn);
            show(turn);
        }).catch(function (e) {
            // Nothing is lost: the question goes back into the field
            var note = show({ role: 'assistant', text: e instanceof TypeError ? root.dataset.offline : e.message });
            note.classList.add('quiet');
            if (!field.value) { field.value = text; grow(); }
        }).then(function () {
            busy = send.disabled = false;
            wait.hidden = true;
        });
    }

    form.addEventListener('submit', function (e) { e.preventDefault(); ask(field.value); });
    field.addEventListener('input', grow);
    field.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(field.value); }
    });
    ideas.forEach(function (b) { b.addEventListener('click', function () { ask(b.textContent); }); });
    reset.addEventListener('click', function () {
        if (busy) return;
        store(KEY, null);
        log = [];
        talk.textContent = '';
        reset.hidden = true;
        root.classList.remove('is-talking');
        field.focus();
    });

    try { (JSON.parse(store(KEY)) || []).forEach(function (t) { log.push(t); show(t).classList.remove('is-new'); }); } catch (_) { store(KEY, null); }
    reset.hidden = !log.length;
    var idea = store(IDEA);
    if (idea) { store(IDEA, null); ask(idea); }
})();
