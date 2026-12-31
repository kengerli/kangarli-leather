/* The site moves in one way: light falls on leather.
   Without this file, or with "reduce motion" on, pages just appear. */
(function () {
    'use strict';
    var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    /* ── The lamp ──
       The homepage close-up is lit in WebGL. The relief of the leather is read from the
       photo itself, so a slow light catches the edge of every scale. It drifts on its
       own and leans towards the pointer, the finger or the scroll. Without WebGL the
       plain photo stays. */
    var VERTEX = 'attribute vec2 p;varying vec2 v;void main(){v=p*.5+.5;gl_Position=vec4(p,0.,1.);}';
    var FRAGMENT = [
        'precision highp float;varying vec2 v;uniform sampler2D t;',
        'uniform vec2 fit,shift,px,lamp;uniform float ratio,power;',
        'float h(vec2 u){return dot(texture2D(t,u).rgb,vec3(.3,.59,.11));}',
        'vec2 slope(vec2 u,float r){vec2 e=px*r;',
        ' return vec2(h(u+vec2(e.x,0.))-h(u-vec2(e.x,0.)),h(u+vec2(0.,e.y))-h(u-vec2(0.,e.y)));}',
        'void main(){',
        ' vec2 u=vec2(v.x,1.-v.y)*fit+shift;vec3 c=texture2D(t,u).rgb;',
        ' vec2 g=slope(u,1.5)*1.1+slope(u,4.)*1.5+slope(u,9.)*1.2;',
        ' vec3 n=normalize(vec3(-g.x,g.y,.55));',
        ' vec2 d=(lamp-v)*vec2(ratio,1.);float far=dot(d,d);',
        ' vec3 l=normalize(vec3(d,.42));',
        ' float pool=exp(-far*1.9);',
        ' float lit=max(dot(n,l),0.);',
        ' float shine=pow(max(dot(n,normalize(l+vec3(0.,0.,1.))),0.),26.);',
        ' vec3 base=c*(.20+1.25*pool*lit);',
        ' vec3 glint=vec3(1.,.86,.66)*shine*pool*(.05+.55*h(u));',
        ' gl_FragColor=vec4((base+glint)*power,1.);}'
    ].join('\n');

    function lamp() {
        var hero = document.querySelector('[data-lamp]');
        if (!hero || still) return;
        var img = hero.querySelector('img');
        var canvas = document.createElement('canvas');
        var gl = canvas.getContext('webgl', { alpha: false, antialias: false, powerPreference: 'low-power' });
        if (!gl) return;

        function shader(type, source) {
            var s = gl.createShader(type);
            gl.shaderSource(s, source);
            gl.compileShader(s);
            return s;
        }
        var program = gl.createProgram();
        gl.attachShader(program, shader(gl.VERTEX_SHADER, VERTEX));
        gl.attachShader(program, shader(gl.FRAGMENT_SHADER, FRAGMENT));
        gl.linkProgram(program);
        if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
        gl.useProgram(program);
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
        gl.enableVertexAttribArray(0);
        gl.bindAttribLocation(program, 0, 'p');
        gl.vertexAttribPointer(gl.getAttribLocation(program, 'p'), 2, gl.FLOAT, false, 0, 0);
        var at = {};
        ['fit', 'shift', 'px', 'lamp', 'ratio', 'power'].forEach(function (n) { at[n] = gl.getUniformLocation(program, n); });

        var x = 0.12, y = 0.85, aim = null, aimed = 0, started = 0, last = 0, frame = 0, visible = true;

        function size() {
            var w = hero.clientWidth, h = hero.clientHeight, k = Math.min(window.devicePixelRatio || 1, 1.75);
            canvas.width = Math.round(w * k);
            canvas.height = Math.round(h * k);
            gl.viewport(0, 0, canvas.width, canvas.height);
            // same crop as object-fit: cover
            var screen = w / h, photo = img.naturalWidth / img.naturalHeight;
            var fx = Math.min(1, screen / photo), fy = Math.min(1, photo / screen);
            gl.uniform2f(at.fit, fx, fy);
            gl.uniform2f(at.shift, (1 - fx) / 2, (1 - fy) / 2);
            gl.uniform1f(at.ratio, screen);
        }
        function draw(now) {
            frame = 0;
            if (!started) started = last = now;
            var t = (now - started) / 1000, dt = Math.min(0.05, (now - last) / 1000);
            last = now;
            // a slow sweep, never the same twice in a row
            var tx = 0.5 + 0.36 * Math.sin(t * 0.31 - 1.2), ty = 0.56 + 0.2 * Math.sin(t * 0.23 + 1.4);
            ty -= window.scrollY / hero.clientHeight * 0.5;
            var pull = aim ? Math.max(0, 1 - Math.max(0, (now - aimed) / 1000 - 1.5) / 2.5) : 0;
            if (pull) { tx += (aim[0] - tx) * pull; ty += (aim[1] - ty) * pull; }
            var ease = 1 - Math.exp(-dt * 1.7);  // the lamp is heavy
            x += (tx - x) * ease;
            y += (ty - y) * ease;
            var on = Math.min(1, t / 2.6);
            gl.uniform2f(at.lamp, x, y);
            gl.uniform1f(at.power, on * on * (3 - 2 * on));
            gl.drawArrays(gl.TRIANGLES, 0, 3);
            ask();
        }
        function ask() { if (!frame && visible && !document.hidden) frame = requestAnimationFrame(draw); }

        function begin() {
            try {
                gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
                gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
                gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
                gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
                gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
            } catch (_) { return; }
            gl.uniform2f(at.px, 1 / img.naturalWidth, 1 / img.naturalHeight);
            canvas.setAttribute('aria-hidden', 'true');
            img.after(canvas);
            size();
            window.addEventListener('resize', size);
            hero.addEventListener('pointermove', function (e) {
                var r = hero.getBoundingClientRect();
                aim = [(e.clientX - r.left) / r.width, 1 - (e.clientY - r.top) / r.height];
                aimed = performance.now();
            }, { passive: true });
            new IntersectionObserver(function (entries) {
                visible = entries[0].isIntersecting;
                last = performance.now();
                ask();
            }).observe(hero);
            document.addEventListener('visibilitychange', function () { last = performance.now(); ask(); });
            canvas.addEventListener('webglcontextlost', function () { visible = false; canvas.remove(); });
            ask();
        }
        if (img.complete && img.naturalWidth) begin(); else img.addEventListener('load', begin);
    }

    /* ── Photos come out of the dark as they rise, and drift inside their frame ── */
    function rise() {
        if (still) return;
        var items = [].map.call(document.querySelectorAll('.frame, .lead-piece a, .pair-flat'), function (el) {
            return { el: el, img: el.querySelector('img'), drift: el.classList.contains('frame'), now: null };
        }).filter(function (i) { return i.img; });
        if (!items.length) return;
        var frame = 0;
        function step() {
            frame = 0;
            var H = window.innerHeight, moving = false;
            items.forEach(function (i) {
                var r = i.el.getBoundingClientRect();
                if (r.bottom < -H * 0.3 || r.top > H * 1.3) { i.now = null; return; }
                var goal = (r.top + r.height / 2 - H / 2) / (H / 2 + r.height / 2);  // 1 below, 0 centre, -1 above
                var light = Math.max(0, Math.min(1, (H - r.top) / Math.min(r.height * 0.75, H * 0.62)));
                if (i.now === null) i.now = [goal, light];
                i.now[0] += (goal - i.now[0]) * 0.12;
                i.now[1] += (light - i.now[1]) * 0.09;
                if (Math.abs(goal - i.now[0]) + Math.abs(light - i.now[1]) > 0.002) moving = true;
                i.img.style.opacity = (0.08 + 0.92 * i.now[1]).toFixed(3);
                if (i.drift) i.img.style.transform = 'translate3d(0,' + (i.now[0] * -5).toFixed(2) + '%,0) scale(1.12)';
            });
            if (moving) ask();
        }
        function ask() { if (!frame) frame = requestAnimationFrame(step); }
        window.addEventListener('scroll', ask, { passive: true });
        window.addEventListener('resize', ask);
        step();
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

    document.addEventListener('DOMContentLoaded', function () { lamp(); rise(); bag(); });
})();
