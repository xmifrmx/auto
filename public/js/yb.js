/* 
 * BOARDBLOG — PREMIUM NEW YEAR EXPERIENCE
 * Self-contained Blogger-ready loader.
 * 3D scene: Three.js (loaded on demand); graceful 2D fallback.
 * Optional audio: kutlama.mp3 beside this script or at /js/kutlama.mp3.
 */
(function () {
  "use strict";

  var doc = document, win = window;
  if (win.__BB_NEW_YEAR__) return;
  win.__BB_NEW_YEAR__ = true;

  var script = doc.currentScript;
  var base = script && script.src ? script.src : "https://cdn.boardblog.net/js/yb.js";
  var audioURL = new URL("kutlama.mp3", base).href;
  var THREE_URL = "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";
  var now = new Date(Date.now() + 60 * 60 * 1000);
  var month = now.getUTCMonth();
  var year = now.getUTCFullYear() + (month === 11 ? 1 : 0);
  var activeSeason = month === 11 || (month === 0 && now.getUTCDate() === 1);
  var query = (/[?&]yb=(kutla|tanitim)/.exec(location.search) || [])[1];
  var reduceMotion = !!(win.matchMedia && win.matchMedia("(prefers-reduced-motion: reduce)").matches);
  var message = "Yeni yılın sağlık, mutluluk, huzur ve güzel başlangıçlar getirmesini diliyoruz. Sevdiklerinizle birlikte nice güzel anılara. Mutlu yıllar!";

  if (!activeSeason && !query) return;

  var state = {
    snow: safeGet("bbny-snow") !== "0",
    compact: false,
    celebration: false,
    audioOn: false,
    scene: null,
    raf: 0,
    timer: 0,
    closed: false
  };

  function safeGet(key) {
    try { return localStorage.getItem(key); } catch (_) { return null; }
  }
  function safeSet(key, value) {
    try { localStorage.setItem(key, value); } catch (_) {}
  }
  function el(tag, cls, parent) {
    var node = doc.createElement(tag);
    if (cls) node.className = cls;
    if (parent) parent.appendChild(node);
    return node;
  }
  function css(node, styles) {
    Object.keys(styles).forEach(function (key) { node.style[key] = styles[key]; });
  }
  function loadThree() {
    // Three.js is imported only when the visitor opens the celebration.
    // This keeps the normal page lightweight and avoids a global-library dependency.
    if (win.THREE) return Promise.resolve(win.THREE);
    return import(THREE_URL);
  }

  function installStyles() {
    if (doc.getElementById("bbny-style")) return;
    var style = el("style");
    style.id = "bbny-style";
    style.textContent = `
      #bbny-bar{--navy:#07152d;--blue:#102b50;position:relative;z-index:20;height:126px;overflow:hidden;
        isolation:isolate;color:#fff;background:radial-gradient(ellipse at 50% -55%,#426b9d 0,#19385f 38%,#07152d 78%);
        border-bottom:1px solid rgba(255,218,151,.55);font:600 13px/1.3 system-ui,-apple-system,Segoe UI,sans-serif}
      #bbny-bar:before{content:"";position:absolute;inset:0;z-index:-1;opacity:.55;
        background:radial-gradient(ellipse at 18% 15%,rgba(255,210,128,.17),transparent 30%),
        radial-gradient(ellipse at 82% 10%,rgba(116,177,255,.2),transparent 32%),
        linear-gradient(180deg,rgba(255,255,255,.06),transparent 50%)}
      #bbny-bar.compact{height:86px}
      #bbny-garland{position:absolute;inset:0 0 auto;height:65px;pointer-events:none;filter:drop-shadow(0 5px 5px #0008)}
      #bbny-garland svg{width:100%;height:100%;display:block}
      .bbny-bulb{position:absolute;top:35px;width:9px;height:13px;border-radius:50% 50% 45% 45%;
        background:radial-gradient(circle at 35% 25%,#fff 0 8%,#fff8 12%,var(--bulb) 38%,#301b16 100%);
        box-shadow:0 0 7px 2px var(--bulb),0 0 18px 4px color-mix(in srgb,var(--bulb),transparent 42%);
        animation:bbnyGlow 2.2s ease-in-out infinite alternate}
      #bbny-bulb:before{content:"";position:absolute;top:-4px;left:3px;width:3px;height:5px;background:linear-gradient(90deg,#8b672f,#ffe2a1,#76521d);border-radius:2px}
      @keyframes bbnyGlow{from{opacity:.55;filter:brightness(.8)}to{opacity:1;filter:brightness(1.5)}}
      #bbny-title{position:absolute;top:49px;left:50%;transform:translateX(-50%);white-space:nowrap;
        font:800 clamp(13px,2.2vw,17px)/1.2 Georgia,serif;letter-spacing:.11em;text-transform:uppercase;
        color:#ffe5ac;text-shadow:0 1px 1px #000,0 0 13px #ffcf78a8}
      #bbny-controls{position:absolute;left:50%;bottom:8px;transform:translateX(-50%);display:flex;align-items:center;
        border:1px solid #ffffff30;border-radius:30px;background:rgba(3,12,27,.68);backdrop-filter:blur(12px);
        box-shadow:0 7px 22px #0005;white-space:nowrap}
      #bbny-controls button{border:0;background:transparent;color:#fff;padding:9px 13px;font:600 12px system-ui;cursor:pointer}
      #bbny-count{padding:9px 13px;color:#ffe1a0;border-left:1px solid #ffffff25;font-variant-numeric:tabular-nums}
      #bbny-marquee{position:absolute;left:0;right:0;bottom:0;height:25px;overflow:hidden;background:#02091670;
        border-top:1px solid #ffffff18;font:500 11px/25px system-ui;color:#e9eff8;letter-spacing:.025em}
      #bbny-track{display:flex;width:max-content;animation:bbnyMarquee 36s linear infinite}
      #bbny-track span{padding-right:90px;white-space:nowrap}
      @keyframes bbnyMarquee{to{transform:translateX(-50%)}}
      #bbny-bar.compact #bbny-title,#bbny-bar.compact #bbny-marquee{display:none}
      #bbny-bar.compact #bbny-controls{bottom:8px}
      #bbny-closebar{position:absolute;right:7px;top:7px;width:25px;height:25px;border:1px solid #ffffff30;border-radius:50%;
        color:#fff;background:#0007;cursor:pointer}
      #bbny-stage{position:fixed;inset:0;z-index:2147483000;display:none;overflow:hidden;isolation:isolate;
        background:radial-gradient(ellipse at 50% 35%,#18375d 0,#09182f 48%,#020711 100%);color:#fff;
        font-family:system-ui,-apple-system,Segoe UI,sans-serif}
      #bbny-stage.open{display:block}
      #bbny-canvas{position:absolute;inset:0;width:100%;height:100%;display:block}
      #bbny-vignette{position:absolute;inset:0;pointer-events:none;background:
        radial-gradient(ellipse at center,transparent 35%,rgba(0,0,0,.3) 100%),
        linear-gradient(180deg,rgba(0,0,0,.12),transparent 28%,transparent 72%,rgba(0,0,0,.45))}
      #bbny-copy{position:absolute;z-index:3;left:50%;top:13%;width:min(92%,760px);transform:translateX(-50%);
        text-align:center;pointer-events:none;text-shadow:0 3px 16px #000,0 0 35px #d7a85b55}
      #bbny-kicker{font:600 11px/1.4 system-ui;letter-spacing:.42em;text-transform:uppercase;color:#f6d99f;margin-bottom:15px}
      #bbny-heading{margin:0;font:900 clamp(42px,10vw,100px)/.98 Georgia,serif;letter-spacing:-.045em;
        color:#fff4d9;background:linear-gradient(180deg,#fffef3 0%,#ffe5aa 48%,#c28b45 100%);
        -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;
        filter:drop-shadow(0 4px 1px #70431d) drop-shadow(0 12px 20px #0009)}
      #bbny-year{display:block;font:800 clamp(60px,16vw,150px)/.95 Georgia,serif;letter-spacing:.025em;
        color:#f9d88e;background:linear-gradient(180deg,#fff7d9,#e9bd69 52%,#9c642c);
        -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;
        filter:drop-shadow(0 4px 1px #603a1d) drop-shadow(0 13px 25px #000b)}
      #bbny-subtitle{max-width:570px;margin:18px auto 0;font:400 clamp(12px,2.2vw,16px)/1.7 Georgia,serif;
        color:#f8ead1;text-shadow:0 2px 9px #000}
      #bbny-actions{position:absolute;z-index:5;left:50%;bottom:max(24px,env(safe-area-inset-bottom));transform:translateX(-50%);
        display:flex;gap:10px;align-items:center;justify-content:center;width:max-content;max-width:94%}
      #bbny-actions button{border:1px solid #f5d89c77;border-radius:30px;padding:12px 18px;background:rgba(5,14,28,.72);
        color:#fff4db;font:650 12px system-ui;backdrop-filter:blur(12px);cursor:pointer;box-shadow:0 6px 24px #0005}
      #bbny-actions button.primary{background:linear-gradient(135deg,#b77a34,#f0cf8c);color:#1a1520;border-color:#ffebbd}
      #bbny-actions button:focus-visible,#bbny-controls button:focus-visible{outline:2px solid #fff;outline-offset:3px}
      @media(max-width:480px){#bbny-bar{height:116px}#bbny-title{top:45px;font-size:12px}
        #bbny-controls button,#bbny-count{padding:8px 9px;font-size:11px}
        #bbny-copy{top:15%}#bbny-kicker{letter-spacing:.25em;font-size:9px}
        #bbny-subtitle{max-width:310px;margin-top:13px}
        #bbny-actions{gap:7px}#bbny-actions button{padding:11px 13px;font-size:11px}}
      @media(prefers-reduced-motion:reduce){#bbny-track,.bbny-bulb{animation:none!important}}
      @media print{#bbny-bar,#bbny-stage{display:none!important}}
    `;
    doc.head.appendChild(style);
  }

  function buildBar() {
    var old = doc.getElementById("bbny-bar");
    if (old) old.remove();
    var bar = el("div", "", doc.body);
    bar.id = "bbny-bar";
    bar.setAttribute("data-nosnippet", "");
    bar.setAttribute("data-fs-skip", "");

    var garland = el("div", "", bar);
    garland.id = "bbny-garland";
    garland.innerHTML = '<svg viewBox="0 0 1200 70" preserveAspectRatio="none" aria-hidden="true">' +
      '<defs><linearGradient id="bbnyPine" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#397b4b"/><stop offset="1" stop-color="#092719"/></linearGradient></defs>' +
      '<path d="M-10 4 Q150 88 300 15 T600 15 T900 15 T1210 4" fill="none" stroke="#593b20" stroke-width="5"/>' +
      '<path d="M-10 4 Q150 88 300 15 T600 15 T900 15 T1210 4" fill="none" stroke="#a17a42" stroke-width="1.4"/>' +
      '<path d="M0 4 Q150 90 300 15 T600 15 T900 15 T1200 4" fill="none" stroke="url(#bbnyPine)" stroke-width="13" stroke-linecap="round" stroke-dasharray="2 5"/>' +
      '</svg>';

    var palette = ["#ff514b", "#ffd16e", "#9fd0ff", "#f5f0e2", "#6ce0b2"];
    var count = Math.max(18, Math.min(42, Math.floor(win.innerWidth / 30)));
    for (var i = 0; i < count; i++) {
      var bulb = el("i", "bbny-bulb", bar);
      bulb.style.left = ((i + .5) / count * 100) + "%";
      bulb.style.setProperty("--bulb", palette[i % palette.length]);
      bulb.style.animationDelay = (-i * .17) + "s";
      bulb.style.top = (32 + Math.sin(i * .8) * 7) + "px";
    }

    var title = el("div", "", bar);
    title.id = "bbny-title";
    title.textContent = "✦  SEVDİKLERİNİZLE MUTLU YILLARA  ✦";

    var controls = el("div", "", bar);
    controls.id = "bbny-controls";
    var snowBtn = el("button", "", controls);
    snowBtn.type = "button";
    snowBtn.textContent = state.snow ? "❄ Karı kapat" : "❄ Karı aç";
    snowBtn.setAttribute("aria-pressed", String(state.snow));
    snowBtn.addEventListener("click", function () {
      state.snow = !state.snow;
      safeSet("bbny-snow", state.snow ? "1" : "0");
      snowBtn.textContent = state.snow ? "❄ Karı kapat" : "❄ Karı aç";
      snowBtn.setAttribute("aria-pressed", String(state.snow));
      if (state.scene) state.scene.setSnow(state.snow);
    });

    var celebrateBtn = el("button", "", controls);
    celebrateBtn.type = "button";
    celebrateBtn.textContent = "✦ Kutlamayı başlat";
    celebrateBtn.addEventListener("click", openCelebration);

    var countNode = el("span", "", controls);
    countNode.id = "bbny-count";
    var close = el("button", "", bar);
    close.id = "bbny-closebar";
    close.type = "button";
    close.textContent = "×";
    close.setAttribute("aria-label", "Yılbaşı bandını küçült");
    close.addEventListener("click", function () {
      state.compact = !state.compact;
      bar.classList.toggle("compact", state.compact);
      close.textContent = state.compact ? "+" : "×";
    });

    var marquee = el("div", "", bar);
    marquee.id = "bbny-marquee";
    var track = el("div", "", marquee);
    track.id = "bbny-track";
    for (var j = 0; j < 2; j++) {
      var span = el("span", "", track);
      span.textContent = message + "  ✦  BoardBlog.net";
      if (j) span.setAttribute("aria-hidden", "true");
    }

    function updateCountdown() {
      var target = Date.UTC(year, 0, 1);
      var seconds = Math.max(0, Math.floor((target - Date.now()) / 1000));
      if (seconds <= 0) {
        countNode.textContent = "Mutlu yıllar " + year + "! ✨";
        return;
      }
      var days = Math.floor(seconds / 86400);
      var hours = Math.floor(seconds % 86400 / 3600);
      var minutes = Math.floor(seconds % 3600 / 60);
      var secs = seconds % 60;
      function pad(n) { return n < 10 ? "0" + n : String(n); }
      countNode.textContent = "Yeni yıla " + (days ? days + " gün " : "") +
        pad(hours) + ":" + pad(minutes) + ":" + pad(secs);
      state.timer = win.setTimeout(updateCountdown, 1000 - (Date.now() % 1000));
    }
    updateCountdown();
    return bar;
  }

  function buildStage() {
    var stage = el("div", "", doc.body);
    stage.id = "bbny-stage";
    stage.setAttribute("role", "dialog");
    stage.setAttribute("aria-modal", "true");
    stage.setAttribute("aria-label", "Yeni yıl kutlaması");

    var canvas = el("canvas", "", stage);
    canvas.id = "bbny-canvas";
    canvas.setAttribute("aria-hidden", "true");
    var vignette = el("div", "", stage);
    vignette.id = "bbny-vignette";

    var copy = el("div", "", stage);
    copy.id = "bbny-copy";
    var kicker = el("div", "", copy);
    kicker.id = "bbny-kicker";
    kicker.textContent = "BoardBlog ailesinden";
    var heading = el("h1", "", copy);
    heading.id = "bbny-heading";
    heading.textContent = "Mutlu Yıllar";
    var yearNode = el("strong", "", heading);
    yearNode.id = "bbny-year";
    yearNode.textContent = String(year);
    var subtitle = el("p", "", copy);
    subtitle.id = "bbny-subtitle";
    subtitle.textContent = message;

    var actions = el("div", "", stage);
    actions.id = "bbny-actions";
    var sound = el("button", "primary", actions);
    sound.type = "button";
    sound.textContent = "♫ Sesi aç";
    sound.addEventListener("click", toggleAudio);
    var close = el("button", "", actions);
    close.type = "button";
    close.textContent = "Kutlamayı kapat";
    close.addEventListener("click", closeCelebration);

    stage.addEventListener("click", function (event) {
      if (event.target === stage || event.target === canvas || event.target === vignette) {
        // Keep the cinematic scene open; the explicit close control remains available.
      }
    });
    return { stage: stage, canvas: canvas, sound: sound };
  }

  var stageUI, audio;
  function toggleAudio() {
    if (!audio) {
      audio = new Audio(audioURL);
      audio.loop = true;
      audio.volume = .42;
    }
    if (state.audioOn) {
      audio.pause();
      state.audioOn = false;
      stageUI.sound.textContent = "♫ Sesi aç";
    } else {
      var promise = audio.play();
      if (promise && promise.then) {
        promise.then(function () {
          state.audioOn = true;
          stageUI.sound.textContent = "♫ Sesi kapat";
        }).catch(function () {
          stageUI.sound.textContent = "♫ Tekrar dene";
        });
      } else {
        state.audioOn = true;
        stageUI.sound.textContent = "♫ Sesi kapat";
      }
    }
  }

  function createFallback(canvas) {
    var ctx = canvas.getContext("2d");
    var w = 0, h = 0, flakes = [], sparks = [], last = 0, running = true;
    function resize() {
      var dpr = Math.min(win.devicePixelRatio || 1, 1.6);
      w = win.innerWidth; h = win.innerHeight;
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      flakes = [];
      for (var i = 0; i < Math.min(150, Math.floor(w * h / 6500)); i++) {
        flakes.push({ x: Math.random() * w, y: Math.random() * h, r: .7 + Math.random() * 2.5, v: 15 + Math.random() * 45, drift: Math.random() * 1.8 });
      }
    }
    function burst() {
      var x = w * (.18 + Math.random() * .64), y = h * (.12 + Math.random() * .36);
      var hue = Math.random() * 360;
      for (var i = 0; i < 75; i++) {
        var a = Math.PI * 2 * i / 75, speed = 55 + Math.random() * 160;
        sparks.push({ x: x, y: y, vx: Math.cos(a) * speed, vy: Math.sin(a) * speed, life: 1.1 + Math.random() * .8, age: 0, hue: hue });
      }
    }
    function frame(t) {
      if (!running) return;
      var dt = Math.min(.04, (t - (last || t)) / 1000); last = t;
      ctx.clearRect(0, 0, w, h);
      var gradient = ctx.createRadialGradient(w * .5, h * .35, 0, w * .5, h * .35, Math.max(w, h) * .7);
      gradient.addColorStop(0, "rgba(40,75,112,.2)");
      gradient.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = gradient; ctx.fillRect(0, 0, w, h);
      if (state.snow) {
        ctx.fillStyle = "#fff";
        flakes.forEach(function (f) {
          f.y += f.v * dt; f.x += Math.sin(t / 1200 + f.drift) * 13 * dt;
          if (f.y > h + 5) { f.y = -5; f.x = Math.random() * w; }
          ctx.globalAlpha = .35 + f.r / 4;
          ctx.beginPath(); ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2); ctx.fill();
        });
        ctx.globalAlpha = 1;
      }
      if (Math.random() < .018 && sparks.length < 500) burst();
      sparks = sparks.filter(function (p) {
        p.age += dt;
        if (p.age > p.life) return false;
        p.vy += 45 * dt; p.vx *= .99; p.vy *= .99;
        p.x += p.vx * dt; p.y += p.vy * dt;
        ctx.globalAlpha = 1 - p.age / p.life;
        ctx.fillStyle = "hsl(" + p.hue + " 100% 72%)";
        ctx.shadowBlur = 12; ctx.shadowColor = ctx.fillStyle;
        ctx.beginPath(); ctx.arc(p.x, p.y, 1.6, 0, Math.PI * 2); ctx.fill();
        return true;
      });
      ctx.globalAlpha = 1; ctx.shadowBlur = 0;
      state.raf = win.requestAnimationFrame(frame);
    }
    resize(); frame(0);
    return {
      setSnow: function () {},
      dispose: function () { running = false; win.cancelAnimationFrame(state.raf); },
      resize: resize
    };
  }

  function createThreeScene(canvas, THREE) {
    var renderer, scene, camera, clock, root, snowPoints, snowGeo, snowPositions, snowSpeeds;
    var ornaments = [], fireworks = [], fireworkGroup, treeGroup, resizeObserver;
    var width = win.innerWidth, height = win.innerHeight, disposed = false;
    var reduced = reduceMotion;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: canvas, alpha: true, antialias: true, powerPreference: "low-power" });
    } catch (_) {
      return null;
    }
    renderer.setPixelRatio(Math.min(win.devicePixelRatio || 1, 1.5));
    renderer.setSize(width, height, false);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;

    scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x071326, .027);
    camera = new THREE.PerspectiveCamera(42, width / height, .1, 100);
    camera.position.set(0, 1.2, 14);
    camera.lookAt(0, 1.2, 0);
    clock = new THREE.Clock();
    root = new THREE.Group();
    scene.add(root);

    scene.add(new THREE.HemisphereLight(0xbdd8ff, 0x1b1720, 1.25));
    var key = new THREE.DirectionalLight(0xffe2b0, 3.0);
    key.position.set(-5, 8, 7); scene.add(key);
    var rim = new THREE.PointLight(0x75aaff, 42, 30);
    rim.position.set(5, 3, -4); scene.add(rim);
    var warm = new THREE.PointLight(0xffb85c, 34, 24);
    warm.position.set(-4, 1, 3); scene.add(warm);

    var floor = new THREE.Mesh(
      new THREE.CircleGeometry(18, 64),
      new THREE.MeshStandardMaterial({ color: 0x14243a, roughness: .28, metalness: .22 })
    );
    floor.rotation.x = -Math.PI / 2; floor.position.y = -3.05; root.add(floor);

    // Premium stylized evergreen tree: layered tapered foliage with physically lit ornaments.
    treeGroup = new THREE.Group();
    treeGroup.position.set(-3.45, -1.15, -.8);
    root.add(treeGroup);
    var greens = [0x123d2a, 0x185438, 0x1d6541, 0x10452f];
    for (var tier = 0; tier < 5; tier++) {
      var radius = 1.65 - tier * .22;
      var cone = new THREE.Mesh(
        new THREE.ConeGeometry(radius, 1.65, 10, 2),
        new THREE.MeshStandardMaterial({ color: greens[tier % greens.length], roughness: .88, metalness: .02, flatShading: true })
      );
      cone.position.y = tier * .77;
      cone.rotation.y = tier * .35;
      treeGroup.add(cone);
    }
    var trunk = new THREE.Mesh(new THREE.CylinderGeometry(.18, .25, 1.15, 9),
      new THREE.MeshStandardMaterial({ color: 0x54351e, roughness: 1 }));
    trunk.position.y = -1.05; treeGroup.add(trunk);

    var gold = new THREE.MeshStandardMaterial({ color: 0xe7b85f, metalness: .86, roughness: .19 });
    var red = new THREE.MeshPhysicalMaterial({ color: 0x9f1426, metalness: .55, roughness: .16, clearcoat: 1, clearcoatRoughness: .08 });
    var blue = new THREE.MeshPhysicalMaterial({ color: 0x1c5f9c, metalness: .65, roughness: .14, clearcoat: 1 });
    var pearl = new THREE.MeshPhysicalMaterial({ color: 0xf5e6c8, metalness: .35, roughness: .13, clearcoat: 1 });
    var mats = [gold, red, blue, pearl];
    var sphereGeo = new THREE.SphereGeometry(.105, 24, 18);
    for (var o = 0; o < 35; o++) {
      var level = Math.random() * 4.2, angle = Math.random() * Math.PI * 2;
      var rad = 1.45 - level * .27;
      var ball = new THREE.Mesh(sphereGeo, mats[o % mats.length]);
      ball.position.set(Math.cos(angle) * rad, level - .15, Math.sin(angle) * rad);
      ball.scale.setScalar(.75 + Math.random() * .65);
      treeGroup.add(ball); ornaments.push(ball);
      var cap = new THREE.Mesh(new THREE.CylinderGeometry(.035, .035, .055, 8), gold);
      cap.position.copy(ball.position); cap.position.y += .105;
      treeGroup.add(cap);
    }
    var starShape = new THREE.Shape();
    for (var p = 0; p < 10; p++) {
      var rr = p % 2 === 0 ? .34 : .15, aa = p * Math.PI / 5 - Math.PI / 2;
      if (!p) starShape.moveTo(Math.cos(aa) * rr, Math.sin(aa) * rr);
      else starShape.lineTo(Math.cos(aa) * rr, Math.sin(aa) * rr);
    }
    starShape.closePath();
    var star = new THREE.Mesh(new THREE.ExtrudeGeometry(starShape, { depth: .09, bevelEnabled: true, bevelSegments: 2, bevelSize: .025, bevelThickness: .025 }),
      new THREE.MeshStandardMaterial({ color: 0xffd779, metalness: .85, roughness: .18, emissive: 0x6c3d05, emissiveIntensity: .65 }));
    star.position.set(0, 3.95, 0); treeGroup.add(star);

    // Floating gift boxes with beveled-looking metallic ribbons.
    var giftGroup = new THREE.Group(); giftGroup.position.set(-3.15, -2.45, 1.05); root.add(giftGroup);
    var giftColors = [0x8d1728, 0x173e68, 0xb8873d];
    for (var g = 0; g < 3; g++) {
      var size = .48 + g * .12;
      var gift = new THREE.Mesh(new THREE.BoxGeometry(size, size * .8, size),
        new THREE.MeshStandardMaterial({ color: giftColors[g], roughness: .28, metalness: .28 }));
      gift.position.set((g - 1) * .66, size * .4, g * .08); giftGroup.add(gift);
      var ribbon = new THREE.Mesh(new THREE.BoxGeometry(size * .13, size * .83, size * 1.01), gold);
      ribbon.position.copy(gift.position); giftGroup.add(ribbon);
      var ribbon2 = new THREE.Mesh(new THREE.BoxGeometry(size * 1.01, size * .83, size * .13), gold);
      ribbon2.position.copy(gift.position); giftGroup.add(ribbon2);
    }

    // Snow particle cloud in genuine 3D space.
    var snowCount = width < 600 ? 650 : 1250;
    snowGeo = new THREE.BufferGeometry();
    snowPositions = new Float32Array(snowCount * 3);
    snowSpeeds = new Float32Array(snowCount);
    for (var s = 0; s < snowCount; s++) {
      snowPositions[s * 3] = (Math.random() - .5) * 24;
      snowPositions[s * 3 + 1] = Math.random() * 17 - 6;
      snowPositions[s * 3 + 2] = (Math.random() - .5) * 18;
      snowSpeeds[s] = .35 + Math.random() * 1.15;
    }
    snowGeo.setAttribute("position", new THREE.BufferAttribute(snowPositions, 3));
    var snowMat = new THREE.PointsMaterial({ color: 0xf4f7ff, size: .045, transparent: true, opacity: .8, depthWrite: false });
    snowPoints = new THREE.Points(snowGeo, snowMat); scene.add(snowPoints);

    fireworkGroup = new THREE.Group(); scene.add(fireworkGroup);
    var lastBurst = 0;
    function launchFirework() {
      var colors = [0xffcc76, 0xff526e, 0x78c9ff, 0xb99aff, 0x9df0c5];
      var color = colors[Math.floor(Math.random() * colors.length)];
      var material = new THREE.MeshBasicMaterial({ color: color, transparent: true, blending: THREE.AdditiveBlending });
      var count = width < 600 ? 75 : 130;
      var positions = new Float32Array(count * 3), velocities = [];
      var origin = new THREE.Vector3((Math.random() - .5) * 11, 1.5 + Math.random() * 4.5, -2 + Math.random() * -3);
      for (var n = 0; n < count; n++) {
        positions[n * 3] = origin.x; positions[n * 3 + 1] = origin.y; positions[n * 3 + 2] = origin.z;
        var u = Math.random() * 2 - 1, a = Math.random() * Math.PI * 2, q = Math.sqrt(1 - u * u), speed = 1.1 + Math.random() * 2.8;
        velocities.push(new THREE.Vector3(Math.cos(a) * q * speed, u * speed, Math.sin(a) * q * speed));
      }
      var geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
      var points = new THREE.Points(geo, new THREE.PointsMaterial({
        color: color, size: width < 600 ? .055 : .07, transparent: true, opacity: 1,
        blending: THREE.AdditiveBlending, depthWrite: false
      }));
      fireworkGroup.add(points);
      fireworks.push({ points: points, velocities: velocities, age: 0, life: 2.1 });
      var flash = new THREE.PointLight(color, 22, 9);
      flash.position.copy(origin); scene.add(flash);
      win.setTimeout(function () { scene.remove(flash); flash.dispose && flash.dispose(); }, 380);
    }

    function resize() {
      if (disposed) return;
      width = win.innerWidth; height = win.innerHeight;
      renderer.setPixelRatio(Math.min(win.devicePixelRatio || 1, 1.5));
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      camera.fov = width < 600 ? 49 : 42;
      camera.position.x = width < 600 ? .35 : 0;
      camera.position.z = width < 600 ? 16 : 14;
      camera.updateProjectionMatrix();
    }

    function animate() {
      if (disposed) return;
      state.raf = win.requestAnimationFrame(animate);
      var dt = Math.min(clock.getDelta(), .04), elapsed = clock.elapsedTime;
      if (!reduced) {
        treeGroup.rotation.y = Math.sin(elapsed * .22) * .045;
        giftGroup.position.y = -2.45 + Math.sin(elapsed * .8) * .035;
        ornaments.forEach(function (ball, index) {
          ball.rotation.y += dt * (.25 + index % 4 * .08);
        });
        snowPoints.rotation.y = Math.sin(elapsed * .08) * .06;
        var attr = snowGeo.attributes.position;
        for (var i = 0; i < snowCount; i++) {
          var ix = i * 3;
          snowPositions[ix + 1] -= snowSpeeds[i] * dt;
          snowPositions[ix] += Math.sin(elapsed + i) * .003;
          if (snowPositions[ix + 1] < -7) {
            snowPositions[ix + 1] = 10;
            snowPositions[ix] = (Math.random() - .5) * 24;
          }
        }
        attr.needsUpdate = true;
      }
      if (state.snow) snowPoints.visible = true;
      else snowPoints.visible = false;

      if (!reduced && elapsed - lastBurst > 1.15) {
        launchFirework();
        lastBurst = elapsed;
      }
      fireworks = fireworks.filter(function (f) {
        f.age += dt;
        var attr = f.points.geometry.attributes.position;
        for (var j = 0; j < f.velocities.length; j++) {
          var k = j * 3, v = f.velocities[j];
          attr.array[k] += v.x * dt;
          attr.array[k + 1] += v.y * dt;
          attr.array[k + 2] += v.z * dt;
          v.y -= 1.35 * dt;
          v.multiplyScalar(.992);
        }
        attr.needsUpdate = true;
        f.points.material.opacity = Math.max(0, 1 - f.age / f.life);
        if (f.age >= f.life) {
          fireworkGroup.remove(f.points);
          f.points.geometry.dispose(); f.points.material.dispose();
          return false;
        }
        return true;
      });
      renderer.render(scene, camera);
    }

    resize();
    var resizeHandler = function () { resize(); };
    win.addEventListener("resize", resizeHandler, { passive: true });
    animate();

    return {
      setSnow: function (value) { snowPoints.visible = !!value; },
      dispose: function () {
        disposed = true;
        win.cancelAnimationFrame(state.raf);
        win.removeEventListener("resize", resizeHandler);
        renderer.dispose();
        snowGeo.dispose();
        snowPoints.material.dispose();
        fireworks.forEach(function (f) { f.points.geometry.dispose(); f.points.material.dispose(); });
      }
    };
  }

  function closeCelebration() {
    state.celebration = false;
    if (audio) { audio.pause(); audio.currentTime = 0; }
    state.audioOn = false;
    if (stageUI) {
      stageUI.stage.classList.remove("open");
      stageUI.sound.textContent = "♫ Sesi aç";
    }
    if (state.scene) { state.scene.dispose(); state.scene = null; }
    state.closed = true;
  }

  function openCelebration() {
    if (state.celebration || state.closed && query !== "kutla") return;
    state.celebration = true;
    stageUI.stage.classList.add("open");
    loadThree().then(function (THREE) {
      if (!state.celebration) return;
      state.scene = createThreeScene(stageUI.canvas, THREE) || createFallback(stageUI.canvas);
    }).catch(function () {
      if (state.celebration) state.scene = createFallback(stageUI.canvas);
    });
    if (query === "kutla" || !safeGet("bbny-shown-" + year)) safeSet("bbny-shown-" + year, "1");
  }

  function init() {
    installStyles();
    buildBar();
    stageUI = buildStage();

    // Automatic greeting is shown once per year; users can always launch it manually.
    var shouldAuto = query === "kutla" || (!query && month === 11 && !safeGet("bbny-shown-" + year));
    if (shouldAuto && !reduceMotion) {
      win.setTimeout(openCelebration, 1100);
    }

    doc.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && state.celebration) closeCelebration();
    });
    doc.addEventListener("visibilitychange", function () {
      if (doc.hidden && audio && state.audioOn) {
        audio.pause();
        state.audioOn = false;
        if (stageUI) stageUI.sound.textContent = "♫ Sesi aç";
      }
    });
  }

  if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", init, { once: true });
  else init();
})();