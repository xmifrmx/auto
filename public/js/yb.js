(function() {
  "use strict";
  var d = document, w = window, me = d.currentScript;
  var AU = new URL("kutlama.mp3", (me && me.src) || "https://cdn.boardblog.net/js/").href;
  if (w.__yb) return;

  // UTC+3 (Türkiye) zaman hesabı
  var H = 108e5, n = new Date(Date.now() + H), ay = n.getUTCMonth();
  var mev = ay === 11 || (ay === 0 && n.getUTCDate() === 1);
  var q = (/[?&]yb=(kutla|tanitim)/.exec(location.search) || [])[1];
  if (!mev && !q) return;
  w.__yb = 1;

  var Y = n.getUTCFullYear() + (ay === 11 ? 1 : 0);
  var RM = w.matchMedia && w.matchMedia("(prefers-reduced-motion:reduce)").matches;
  var MSG = "🎄 Yeni yılın hepimize sağlık, mutluluk, huzur ve güzellikler getirmesini diliyorum. Sevdiklerinizle birlikte güzel anılar biriktireceğiniz, umutlarınızın gerçeğe dönüştüğü, gönlünüzce bir yıl olsun. Herkese mutlu yıllar!";

  function get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function E(t, c, p, h) {
    var e = d.createElement(t);
    if (c) e.className = c;
    if (h) e.innerHTML = h;
    if (p) p.appendChild(e);
    return e;
  }
  function R(a, b) { return a + Math.random() * (b - a); }

  // 160x160 Yüksek Çözünürlüklü PBR Benzeri Yılbaşı Topu Üretici
  function ball(C, metallic) {
    var N = 160, c = d.createElement("canvas");
    c.width = c.height = N;
    var x = c.getContext("2d"), m = x.createImageData(N, N), p = m.data;
    for (var j = 0; j < N; j++) {
      var streak = (Math.sin(j * 0.65) * 0.5 + 0.5) * 0.04;
      for (var i = 0; i < N; i++) {
        var u = (i + 0.5) / N * 2 - 1, v = (j + 0.5) / N * 2 - 1, q_ = u * u + v * v;
        if (q_ > 1) continue;
        var z = Math.sqrt(1 - q_);
        // Ana ışık + ikincil sıcak dolgu ışığı
        var df = Math.max(0, -0.48 * u - 0.58 * v + 0.65 * z);
        var fill = Math.max(0, 0.55 * u + 0.35 * v + 0.45 * z) * 0.28;
        var rx = 2 * z * u, ry = 2 * z * v, rz = 2 * z * z - 1;
        // Keskin ve geniş çift specular (cam vernik + metalik yansıma)
        var dotS = Math.max(0, -0.48 * rx - 0.58 * ry + 0.65 * rz);
        var spSharp = Math.pow(dotS, 95) * 1.15;
        var spSoft = Math.pow(dotS, 18) * 0.28;
        // Pencere yansıması
        var win = (rx > -0.74 && rx < -0.28 && ry > -0.62 && ry < -0.10 && Math.abs(rx + 0.51) > 0.024 && Math.abs(ry + 0.36) > 0.024) ? 0.58 : 0;
        var sky = Math.max(0, -ry) * 0.32;
        var floor = Math.pow(Math.max(0, ry), 2) * 0.58;
        var fr = Math.pow(1 - z, 3.2);
        var micro = (Math.random() < 0.03 ? (metallic ? 42 : 28) * df : 0) + (streak * 255 * df);
        var o = (j * N + i) * 4;
        for (var k = 0; k < 3; k++) {
          var base = C[k] * (0.14 + 0.88 * df + fill + fr * 0.45);
          var env = [195, 220, 255][k] * (sky + fr * 0.28) + [255, 192, 108][k] * floor * 0.65;
          var hi = (spSharp + spSoft + win) * 255 + micro;
          var val = base + env + hi;
          p[o + k] = val > 255 ? 255 : (val < 0 ? 0 : val);
        }
        p[o + 3] = Math.min(1, (1 - Math.sqrt(q_)) * N / 2.2) * 255;
      }
    }
    x.putImageData(m, 0, 0);
    return "url(" + c.toDataURL("image/png") + ")";
  }

  // Çok Katmanlı, Derinlik Gölgeli Gerçekçi Çam Çelengi
  function garland() {
    var c = d.createElement("canvas"), T = 480;
    c.width = T * 2; c.height = 128;
    var x = c.getContext("2d");
    x.scale(2, 2); x.lineCap = "round";

    function L(a, b, e, f, w_, col) {
      x.strokeStyle = col; x.lineWidth = w_;
      x.beginPath(); x.moveTo(a, b); x.lineTo(e, f); x.stroke();
    }
    function wrap(fn) { [-T, 0, T].forEach(fn); }

    // 4 katman çam dalı (en arkadaki koyu ve derinlikli)
    for (var l = 0; l < 4; l++) {
      var count = l === 0 ? 52 : 42;
      for (var b = 0; b < count; b++) {
        var bx = R(0, T), a = R(0.14, 3.0), len = R(18, 46) * (1 - l * 0.11);
        var ex = Math.cos(a) * len, ey = Math.sin(a) * len * 0.78, nd = [];
        for (var t = 0; t < 1; t += 0.065) {
          for (var sd = -1; sd < 2; sd += 2) {
            var na = a + sd * R(0.45, 1.12), nl = R(6, 13) * (1 - t * 0.38);
            var lum = R(6, 11) + l * 7.5;
            var sat = R(38, 64);
            var hue = R(124, 156);
            nd.push([ex * t, ey * t - 6 + l * 2.2, Math.cos(na) * nl, Math.sin(na) * nl, "hsl(" + hue + "," + sat + "%," + lum + "%)"]);
          }
        }
        wrap(function(o) {
          L(bx + o, -6, bx + o + ex, ey - 6 + l * 2.2, 1.8 - l * 0.15, "#2b1d0c");
          nd.forEach(function(nd_) {
            L(bx + o + nd_[0], nd_[1], bx + o + nd_[0] + nd_[2], nd_[1] + nd_[3], 1.05, nd_[4]);
          });
        });
      }
    }

    // Altın boncuk zinciri (parlaklık ve gölge ile)
    for (var k = 0; k < T; k += 7) {
      var by = 14 + Math.sin((k % 120) / 120 * Math.PI) * 18;
      wrap(function(o) {
        x.fillStyle = "rgba(0,0,0,0.35)";
        x.beginPath(); x.arc(k + o + 1, by + 2, 3.3, 0, 6.3); x.fill();
        var g_ = x.createRadialGradient(k + o - 1.1, by - 1.2, 0.2, k + o, by, 3.5);
        g_.addColorStop(0, "#fffdf0");
        g_.addColorStop(0.35, "#f7c948");
        g_.addColorStop(0.85, "#9c6610");
        g_.addColorStop(1, "#4e2f03");
        x.fillStyle = g_;
        x.beginPath(); x.arc(k + o, by, 3.3, 0, 6.3); x.fill();
      });
    }

    // Katmanlı kozalaklar
    [60, 195, 315, 430].forEach(function(cx) {
      for (var r_ = 0; r_ < 6; r_++) {
        var nn = r_ < 3 ? 3 + r_ : 8 - r_;
        for (var i_ = 0; i_ < nn; i_++) {
          var px = cx + (i_ - (nn - 1) / 2) * 4.6, py = 11 + r_ * 3.8;
          wrap(function(o) {
            var g_ = x.createLinearGradient(px + o, py - 3.5, px + o, py + 4);
            g_.addColorStop(0, "#2a1605");
            g_.addColorStop(0.6, "#8c5c22");
            g_.addColorStop(1, "#f2dfb8");
            x.fillStyle = g_;
            x.beginPath(); x.ellipse(px + o, py, 3.2, 3.8, 0, 0, 6.3); x.fill();
          });
        }
      }
    });

    // İnce kırağı / kar tozu
    for (k = 0; k < 300; k++) {
      var sx = R(0, T), sy = R(0, 34);
      x.fillStyle = "rgba(255,255,255," + R(0.28, 0.92) + ")";
      x.beginPath(); x.arc(sx, sy, R(0.4, 1.35), 0, 6.3); x.fill();
    }
    return "url(" + c.toDataURL("image/png") + ")";
  }

  function start() {
    var old = d.getElementById("yb-bar");
    if (old) {
      var wd = old.closest && old.closest(".widget");
      old.remove();
      if (wd) wd.style.display = "none";
    }
    [].forEach.call(d.querySelectorAll('script[src*="/yb"]'), function(s) {
      var h = s.closest && s.closest(".widget");
      if (h) { h.classList.add("yb-host"); h.style.display = "none"; }
    });

    E("style", 0, d.head).textContent =
      "#yb{--a:var(--dk,#002b8a);--b:var(--hd,#004dd6);--c:#d8eaff;position:relative;z-index:2;height:126px;overflow:hidden;contain:layout paint;background:radial-gradient(125% 95% at 50% 0,var(--b),var(--a) 72%,#001a52);font:600 13px/1.2 var(--font,system-ui,-apple-system,sans-serif);color:#fff}" +
      "html[data-skin=orange] #yb{--c:#ffe7ad}" +
      "html[data-skin=boardblog] #yb{--c:#f5c542}" +
      "html.yb-on .topbar:not(:has(.widget:not(.yb-host))){display:none!important}" +
      "#yb.s{height:94px}#yb.s .t{display:none}#yb i{position:absolute;display:block}" +
      "#yb .p{left:-12px;right:-12px;top:0;height:62px!important;filter:drop-shadow(0 6px 8px rgba(0,0,0,.55));animation:ybP 4.4s ease-in-out infinite alternate!important}" +
      "#yb .o{top:0;width:2px;background:linear-gradient(180deg,#fff3c4,#b88928);transform-origin:50% 0;animation:ybS 3.6s ease-in-out infinite alternate!important}" +
      "#yb .o:after{content:'';position:absolute;top:100%;left:-17px;width:36px;height:36px;border-radius:50%;background:var(--img) center/cover;box-shadow:0 14px 20px -3px rgba(0,0,0,.72),0 0 22px -2px var(--k)}" +
      "#yb .o:before{content:'';position:absolute;z-index:1;top:calc(100% - 5px);left:-5px;width:12px;height:9px;border-radius:3px 3px 1px 1px;background:repeating-linear-gradient(90deg,#fff3c2 0 1px,#c99a35 1px 3px,#5e3f08 3px 4px);box-shadow:0 2px 3px rgba(0,0,0,.5)}" +
      "#yb .w{position:absolute;left:-2%;width:104%;top:4px;height:30px;fill:none;stroke:#06200f;stroke-width:1.6}" +
      "#yb .l{width:12px;height:12px;margin-left:-6px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#fff 0 15%,var(--k) 52%,var(--k) 72%,rgba(0,0,0,.45));box-shadow:0 0 10px 3px var(--k),0 0 26px 8px var(--k);animation:ybG 1.7s ease-in-out infinite!important}" +
      "#yb .l:before{content:'';position:absolute;left:3px;top:-4px;width:6px;height:5px;border-radius:1px;background:linear-gradient(90deg,#2b2b2b,#cfcfcf,#222)}" +
      "#yb .l:after{content:'';position:absolute;left:5.5px;bottom:15px;width:1px;height:14px;background:#0a2a14}" +
      "#yb .bl{top:0;width:18px;transform-origin:50% 0;animation:ybS 2.4s ease-in-out infinite alternate!important;filter:drop-shadow(0 4px 5px rgba(0,0,0,.65))}" +
      "#yb .bl svg{display:block;width:18px}" +
      "#yb .m{position:absolute;left:50%;bottom:39px;transform:translateX(-50%);display:flex;white-space:nowrap;background:rgba(0,0,0,.38);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);border:1px solid rgba(255,255,255,.22);border-radius:99px;box-shadow:0 8px 22px rgba(0,0,0,.45),inset 0 1px rgba(255,255,255,.25)}" +
      "#yb.s .m{bottom:7px}#yb button{font:inherit;color:#fff;background:none;border:0;cursor:pointer;padding:10px 14px}" +
      "#yb button:focus-visible,#yb-h button:focus-visible{outline:2px solid #8fd3ff;outline-offset:2px}" +
      "#yb .c{padding:10px 14px;color:var(--c);border-left:1px solid rgba(255,255,255,.2);font-variant-numeric:tabular-nums}" +
      "#yb .t{position:absolute;left:0;right:0;bottom:0;height:32px;overflow:hidden;background:rgba(0,0,0,.28);border-top:1px solid rgba(255,255,255,.18);font:600 13.5px/32px system-ui,sans-serif}" +
      "#yb .t:after{content:'';position:absolute;right:0;top:0;bottom:0;width:46px;background:linear-gradient(90deg,transparent,var(--a) 68%);pointer-events:none}" +
      "#yb .r{display:flex;width:max-content;animation:ybR 30s linear infinite!important}" +
      "#yb .r span{white-space:nowrap;padding-right:80px}#yb .t:hover .r,#yb .t.d .r{animation-play-state:paused!important}" +
      "#yb .x{position:absolute;right:4px;top:4px;width:24px;height:24px;padding:0;border-radius:50%;background:rgba(0,0,0,.65);z-index:2;line-height:24px}" +
      "#yb-cv{position:fixed;left:0;top:0;width:100%;height:100%;pointer-events:none;z-index:899}" +
      "#yb-cv.f{z-index:1500;background:radial-gradient(ellipse at 50% 35%,rgba(12,26,64,.94),rgba(2,6,20,.98))}" +
      "#yb-h{position:fixed;inset:0;z-index:1501;display:flex;flex-direction:column;align-items:center;justify-content:center;pointer-events:none;text-align:center;font:900 clamp(46px,13vw,150px)/1.05 system-ui,sans-serif;color:#fff}" +
      "#yb-h div{animation:ybIn 1.4s cubic-bezier(.2,1.3,.4,1) both!important;text-shadow:0 2px #000a,0 4px #000b,0 14px 30px #000,0 0 26px currentColor}" +
      "#yb-h b{display:block;font-size:1.38em}" +
      "#yb-h .z{position:absolute;bottom:24px;display:flex;gap:10px;animation:none!important;white-space:nowrap}" +
      "#yb-h button{pointer-events:auto;font:700 14px system-ui,sans-serif;color:#fff;background:rgba(0,0,0,.76);backdrop-filter:blur(6px);border:1px solid rgba(255,255,255,.55);border-radius:99px;padding:11px 20px;cursor:pointer}" +
      "#yb-h span{display:inline-block;white-space:pre;animation:ybC 2.2s linear infinite,ybW 1.5s ease-in-out infinite alternate!important}" +
      "@keyframes ybS{from{transform:perspective(360px) rotate(-7deg) rotateY(-30deg)}to{transform:perspective(360px) rotate(7deg) rotateY(30deg)}}" +
      "@keyframes ybG{0%,100%{opacity:1;filter:hue-rotate(0deg) brightness(1.38);transform:scale(1.16)}45%{opacity:.32;filter:hue-rotate(0deg) brightness(.72);transform:scale(.86)}50%{filter:hue-rotate(150deg) brightness(.72)}70%{opacity:1;filter:hue-rotate(150deg) brightness(1.38);transform:scale(1.16)}}" +
      "@keyframes ybP{from{transform:translateX(-6px)}to{transform:translateX(6px)}}" +
      "@keyframes ybR{to{transform:translateX(-50%)}}" +
      "@keyframes ybIn{from{opacity:0;transform:perspective(700px) translateZ(-900px) rotateX(55deg)}}" +
      "@keyframes ybC{0%,100%{color:#ff2d2d}14%{color:#ff8c1a}28%{color:#ffe81a}43%{color:#2ee64f}57%{color:#19e0ff}71%{color:#3d7bff}86%{color:#c44dff}}" +
      "@keyframes ybW{from{transform:perspective(500px) translateY(5px) rotateY(-22deg)}to{transform:perspective(500px) translateY(-9px) rotateY(22deg) scale(1.07)}}" +
      "@media(max-width:400px){#yb .m{font-size:12px}#yb button,#yb .c{padding:10px 9px}}" +
      "html:not(.yb-mv) #yb *,html:not(.yb-mv) #yb *:after,html:not(.yb-mv) #yb-h *{animation:none!important}" +
      "html:not(.yb-mv) #yb .t{overflow-x:auto}" +
      "@media print{#yb,#yb-cv,#yb-h{display:none!important}}";

    var bar = E("div");
    bar.id = "yb";
    bar.setAttribute("data-nosnippet", "");
    bar.setAttribute("data-fs-skip", "");
    bar.setAttribute("aria-label", "Yılbaşı kutlama çubuğu");
    var ref = d.getElementById("topbar") || d.body.firstChild;
    ref.parentNode.insertBefore(bar, ref);
    d.documentElement.classList.add("yb-on");

    var pn = E("i", "p", bar);
    pn.style.background = garland() + " 0 0/480px 62px repeat-x";

    var i;
    [["left:16px", 40, "#e8343f", [190, 18, 32], 0],
     ["left:48px", 54, "#f7b928", [214, 150, 30], 1],
     ["right:46px", 36, "#dfe6f2", [188, 198, 214], 1],
     ["right:16px", 52, "#2f8fff", [24, 92, 205], 0]].forEach(function(o, j) {
      var e = E("i", "o", bar);
      e.style.cssText = "--img:" + ball(o[3], o[4]) + ";" + o[0] + ";height:" + o[1] + "px;--k:" + o[2] + ";animation-delay:-" + (j * 0.9) + "s!important";
    });

    E("i", 0, bar).innerHTML = '<svg class="w" viewBox="0 0 400 30" preserveAspectRatio="none"><path d="M0 6Q25 30 50 8T100 8T150 8T200 8T250 8T300 8T350 8T400 8"/></svg>';
    var N_ = Math.max(16, Math.min(48, (innerWidth / 30) | 0));
    var colors = ["#ff3b3b", "#ff9a1f", "#ffe526", "#35f05a", "#22d8ff", "#4a7dff", "#d65bff"];
    for (i = 0; i < N_; i++) {
      var lp = E("i", "l", bar);
      lp.style.cssText = "left:" + ((i + 0.5) * 100 / N_) + "%;top:" + (i % 2 ? 16 : 25) + "px;--k:" + colors[i % 7];
      lp.style.setProperty("animation-delay", "-" + ((i % 5) * 0.33) + "s", "important");
      lp.style.setProperty("animation-duration", (1.2 + (i % 3) * 0.35) + "s", "important");
    }

    [["left:66px", 26], ["left:92px", 22], ["right:64px", 26], ["right:90px", 22]].forEach(function(o, j) {
      var e = E("i", "bl", bar,
        '<svg viewBox="0 0 20 ' + (22 + o[1]) + '">' +
        '<defs><radialGradient id="ybg' + j + '" cx=".35" cy=".3" r=".8">' +
        '<stop offset="0" stop-color="#fffce6"/><stop offset=".42" stop-color="#f4c542"/><stop offset="1" stop-color="#6b4506"/>' +
        '</radialGradient></defs>' +
        '<path d="M10 0V' + o[1] + '" stroke="#e8c15a"/>' +
        '<g transform="translate(0 ' + o[1] + ')">' +
        '<circle cx="10" cy="18" r="2.6" fill="#7a5108"/>' +
        '<path d="M10 1C5 1 5 7 4.5 11S2 15 1 17H19C18 15 16 15 15.5 11S15 1 10 1Z" fill="url(#ybg' + j + ')"/>' +
        '<path d="M10 3L3 0V6ZM10 3L17 0V6Z" fill="#d9232f"/>' +
        '<circle cx="10" cy="3" r="2" fill="#f0414c"/></g></svg>');
      e.style.cssText = o[0];
      e.style.setProperty("animation-delay", "-" + (j * 0.6) + "s", "important");
    });

    ["left:74px", "right:72px"].forEach(function(p) {
      var e = E("i", 0, bar,
        '<svg width="30" height="26" viewBox="0 0 38 36">' +
        '<path fill="#9e111d" d="M17 9L8 34l6-3 4 4 3-24zM21 9l9 25-6-3-4 4-3-24z"/>' +
        '<path fill="#d9232f" d="M19 9C10-3 0 1 2 8s9 8 17 1C27 16 34 15 36 8S28-3 19 9z"/>' +
        '<circle cx="19" cy="9" r="4" fill="#f2444f"/></svg>');
      e.style.cssText = p + ";top:0";
    });

    var m = E("div", "m", bar), btn = E("button", 0, m), out = E("span", "c", m);
    btn.type = "button";
    var tk = E("div", "t", bar), r = E("div", "r", tk), x1 = E("button", "x", tk, "✕");
    x1.type = "button";
    x1.setAttribute("aria-label", "Yazıyı kapat");
    for (i = 0; i < 2; i++) {
      var sp = E("span", 0, r);
      sp.textContent = MSG + "  ✨ BoardBlog.net";
      if (i) sp.setAttribute("aria-hidden", "true");
    }

    var tm = 0, HZ = 96;
    function msg(v) {
      bar.classList.toggle("s", !v);
      d.documentElement.classList.toggle("yb-s", !v);
      clearTimeout(tm);
      if (v) {
        var sec = Math.max(12, r.scrollWidth / 2 / HZ);
        r.style.setProperty("animation-duration", sec + "s", "important");
        tm = setTimeout(function() { msg(0); }, (sec + 2) * 1000);
      }
    }
    tk.onclick = function() { tk.classList.toggle("d"); };
    x1.onclick = function(e) { e.stopPropagation(); msg(0); };

    // Canvas Animasyon Motoru
    var cv = E("canvas", 0, d.body), g = cv.getContext("2d");
    var W, Hh, S = [], M = [], P = [], Q = [], F = [], end = 0, nx = 0, raf = 0, last = 0;
    var snow = get("yb-kar3") !== "0", anim = !RM, C = "";
    cv.id = "yb-cv";
    cv.setAttribute("aria-hidden", "true");
    cv.setAttribute("data-fs-skip", "");

    function spr(col, star) {
      var e = d.createElement("canvas"), c = e.getContext("2d");
      e.width = e.height = 64; c.translate(32, 32);
      if (star) {
        c.strokeStyle = "rgb(" + col + ")"; c.lineWidth = 3.2; c.lineCap = "round";
        for (var k = 0; k < 6; k++) {
          c.rotate(Math.PI / 3);
          c.beginPath(); c.moveTo(0, 0); c.lineTo(0, -27);
          c.moveTo(0, -14); c.lineTo(-7, -21);
          c.moveTo(0, -14); c.lineTo(7, -21); c.stroke();
        }
      } else {
        var gr = c.createRadialGradient(0, 0, 0, 0, 0, 32);
        gr.addColorStop(0, "rgba(" + col + ",1)");
        gr.addColorStop(0.38, "rgba(" + col + ",.78)");
        gr.addColorStop(1, "rgba(" + col + ",0)");
        c.fillStyle = gr; c.fillRect(-32, -32, 64, 64);
      }
      return e;
    }

    var soft, star;
    function paint() {
      var v = getComputedStyle(d.body).backgroundColor.match(/[\d.]+/g);
      var light = !v || v[3] === "0" || (v[0] * 0.3 + v[1] * 0.6 + v[2] * 0.1 > 140);
      var c = light ? (d.documentElement.getAttribute("data-skin") === "orange" ? "170,135,70" : "72,128,215") : "255,255,255";
      if (c !== C) { C = c; soft = spr(c); star = spr(c, 1); }
    }

    function size() {
      var r_ = Math.min(w.devicePixelRatio || 1, 1.5);
      W = innerWidth; Hh = innerHeight;
      cv.width = W * r_; cv.height = Hh * r_;
      g.setTransform(r_, 0, 0, r_, 0, 0);
      S = [];
      for (var k = 0, N = W < 700 ? 95 : 185; k < N; k++) {
        var z = Math.pow(Math.random(), 1.75);
        S.push({
          x: R(0, W), y: R(0, Hh), z: z,
          s: z > 0.92 ? R(24, 34) : 6 + z * 14,
          v: 18 + z * 68, p: R(0, 6.3), a: R(-1, 1),
          star: z > 0.42 && z < 0.80
        });
      }
    }

    var city;
    function skyline() {
      city = d.createElement("canvas");
      city.width = W; city.height = Math.round(Hh * 0.2);
      var c = city.getContext("2d"), h = city.height, x = 0;
      while (x < W) {
        var bw = R(22, 58) | 0, bh = R(h * 0.25, h * 0.9) | 0;
        c.fillStyle = "#03060f"; c.fillRect(x, h - bh, bw, bh);
        c.fillStyle = "#7b93cc55"; c.fillRect(x, h - bh, bw, 1);
        for (var a = x + 4; a < x + bw - 4; a += 7) {
          for (var b = h - bh + 6; b < h - 4; b += 9) {
            if (Math.random() < 0.22) {
              c.fillStyle = Math.random() < 0.8 ? "#ffc966" : "#9fd4ff";
              c.fillRect(a, b, 3, 4);
            }
          }
        }
        x += bw + 1;
      }
    }

    function boom(o) {
      var big = W < 700 ? 95 : 200, t = (Math.random() * 4) | 0, h = R(0, 360) | 0;
      var sp = R(170, 275) * (W < 700 ? 0.76 : 1);
      for (var k = 0; k < big && P.length < 1500; k++) {
        var u = R(-1, 1), a = R(0, 6.283), q_ = Math.sqrt(1 - u * u);
        var vx = Math.cos(a) * q_ * sp, vy = u * sp, vz = Math.sin(a) * q_ * sp;
        if (t === 1) {
          a = k / big * 6.283;
          vx = Math.cos(a) * sp; vy = Math.sin(a) * sp * 0.4; vz = Math.sin(a) * sp * 0.9;
        }
        if (t === 3) {
          a = k / big * 6.283;
          vx = Math.pow(Math.sin(a), 3) * sp;
          vy = -(13 * Math.cos(a) - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a)) / 16 * sp;
          vz = R(-15, 15);
        }
        P.push({
          x: o.x, y: o.y, z: 0, vx: vx, vy: vy, vz: vz, t: 0,
          l: t === 2 ? R(2.0, 3.2) : R(1.1, 2.1),
          h: t === 2 ? 43 : (k % 3 ? h : (h + 42) % 360),
          g: t === 2 ? 68 : 96
        });
      }
      F.push({ x: o.x, y: o.y, h: t === 2 ? 43 : h, a: 0.42 });
      for (var m_ = 0; m_ < 6; m_++) {
        M.push({ x: o.x + R(-52, 52), y: o.y + R(-42, 42), r: R(30, 64), a: 1 });
      }
    }

    function line(x0, y0, x2, y2, wd, c) {
      g.strokeStyle = c; g.lineWidth = wd;
      g.beginPath(); g.moveTo(x0, y0); g.lineTo(x2, y2); g.stroke();
    }

    function frame(t) {
      raf = 0;
      var dt = Math.min((t - (last || t)) / 1000, 0.05);
      last = t;
      var show = t < end || P.length > 0;
      if (show) {
        g.globalCompositeOperation = "destination-out";
        g.fillStyle = "rgba(0,0,0," + (1 - Math.pow(0.001, dt)) + ")";
        g.fillRect(0, 0, W, Hh);
        g.globalCompositeOperation = "source-over";
      } else {
        g.clearRect(0, 0, W, Hh);
      }

      var k, o, on = t < end || Q.length || P.length;
      if (snow && anim && !show) {
        for (k = 0; k < S.length; k++) {
          o = S[k];
          o.y += o.v * dt;
          o.p += dt * (0.55 + o.z);
          o.x += (Math.sin(o.p) * 18 + 14 + Math.sin(t / 2600) * 40) * (0.25 + o.z) * dt;
          if (o.y > Hh + 12) { o.y = -12; o.x = R(0, W); }
          if (o.x > W + 12) o.x = -12;
          if (o.x < -12) o.x = W + 12;
          g.globalAlpha = o.s > 22 ? 0.34 : 0.62 + o.z * 0.38;
          if (o.star) {
            var fl = Math.cos(o.p * 1.6);
            g.save(); g.translate(o.x, o.y); g.rotate(o.p * o.a * 0.5);
            g.scale(Math.max(0.2, Math.abs(fl)), 1);
            g.drawImage(star, -o.s / 2, -o.s / 2, o.s, o.s); g.restore();
          } else {
            g.drawImage(soft, o.x - o.s / 2, o.y - o.s / 2, o.s, o.s);
          }
        }
        g.globalAlpha = 1;
      }

      if (on) {
        g.globalCompositeOperation = "lighter"; g.lineCap = "round";
        if (t < end && t > nx) {
          Q.push({ x: R(W * 0.14, W * 0.86), y: Hh, ty: R(Hh * 0.12, Hh * 0.44), v: Hh * R(0.7, 0.96) });
          fx(0, Q[Q.length - 1].x);
          nx = t + (end - t < 8000 ? 220 : R(360, 740));
        }
        Q = Q.filter(function(o) {
          o.y -= o.v * dt; o.x += Math.sin(o.y / 18) * 0.5;
          line(o.x, o.y, o.x, o.y + 24, 2.5, "rgba(255,224,165,.95)");
          for (var j = 0; j < 2; j++) {
            line(o.x + R(-4, 4), o.y + R(20, 48), o.x + R(-5, 5), o.y + R(48, 62), 1, "rgba(255,172,62,.72)");
          }
          if (o.y > o.ty) return true;
          boom(o); fx(1, o.x); return false;
        });
        F = F.filter(function(f) {
          // Çift katmanlı hacimsel bloom patlaması
          var gr1 = g.createRadialGradient(f.x, f.y, 0, f.x, f.y, 210);
          gr1.addColorStop(0, "hsla(" + f.h + ",100%,80%," + f.a + ")");
          gr1.addColorStop(0.35, "hsla(" + f.h + ",100%,60%," + (f.a * 0.5) + ")");
          gr1.addColorStop(1, "hsla(" + f.h + ",100%,50%,0)");
          g.fillStyle = gr1; g.fillRect(f.x - 210, f.y - 210, 420, 420);
          f.a -= dt * 1.05; return f.a > 0;
        });
        M = M.filter(function(m) {
          m.r += dt * 16; m.x += dt * 14; m.y -= dt * 5; m.a -= dt * 0.28;
          var gr = g.createRadialGradient(m.x, m.y, 0, m.x, m.y, m.r);
          gr.addColorStop(0, "rgba(155,165,195," + (Math.max(0, m.a) * 0.026) + ")");
          gr.addColorStop(1, "rgba(155,165,195,0)");
          g.fillStyle = gr; g.fillRect(m.x - m.r, m.y - m.r, m.r * 2, m.r * 2);
          return m.a > 0;
        });
        var br = Math.pow(0.25, dt);
        P = P.filter(function(o) {
          o.t += dt; if (o.t > o.l) return false;
          o.vx *= br; o.vz *= br; o.vy = o.vy * br + o.g * dt;
          o.x += o.vx * dt; o.y += o.vy * dt; o.z += o.vz * dt;
          var k_ = 600 / (600 + o.z), cx = W / 2, cy = Hh / 2;
          var px = cx + (o.x - cx) * k_, py = cy + (o.y - cy) * k_;
          var tx = px - o.vx * 0.06 * k_, ty = py - o.vy * 0.06 * k_, al = 1 - o.t / o.l;
          if (al < 0.35 && Math.random() < 0.3) {
            if (Math.random() < 0.12) line(px, py, px + 1, py + 1, 3, "#fff");
            return true;
          }
          line(tx, ty, px, py, 6.2 * k_, "hsla(" + o.h + ",100%,55%," + (al * 0.24) + ")");
          line(tx, ty, px, py, 2.0 * k_, "hsla(" + o.h + ",100%," + (o.t < 0.15 ? 95 : 55 + al * 25) + "%," + al + ")");
          return true;
        });
        g.globalCompositeOperation = "source-over";
      }
      if (show && city) g.drawImage(city, 0, Hh - city.height);
      if ((snow && anim) || on) run();
    }

    function run() { if (!raf) raf = requestAnimationFrame(frame); }
    function label() {
      d.documentElement.classList.toggle("yb-mv", anim);
      btn.textContent = "❄ Karı " + (snow ? "kapat" : "aç");
      btn.setAttribute("aria-pressed", snow);
    }
    btn.onclick = function() {
      snow = !snow; set("yb-kar3", snow ? "1" : "0");
      label(); last = 0; run();
    };

    // Web Audio API Ses Sentezi
    var hg, ht, au, sb, AC, MG, NB, son = false;
    function live() { return son && AC && AC.state === "running"; }
    function sl() { if (sb) sb.textContent = live() ? "🔇 Sesi kapat" : "🔊 Sesi aç"; }
    function init() {
      var C_ = w.AudioContext || w.webkitAudioContext;
      if (AC || !C_) return;
      AC = new C_();
      var cp = AC.createDynamicsCompressor(); cp.connect(AC.destination);
      MG = AC.createGain(); MG.gain.value = 0.9; MG.connect(cp);
      NB = AC.createBuffer(1, AC.sampleRate * 2, AC.sampleRate);
      for (var a = NB.getChannelData(0), k = 0; k < a.length; k++) a[k] = Math.random() * 2 - 1;
      AC.onstatechange = sl;
    }
    function nz(t, dur, type, f0, f1, vol, pan) {
      var s_ = AC.createBufferSource(), f = AC.createBiquadFilter(), g_ = AC.createGain(), o = g_;
      s_.buffer = NB; f.type = type;
      f.frequency.setValueAtTime(f0, t); f.frequency.exponentialRampToValueAtTime(f1, t + dur);
      g_.gain.setValueAtTime(0.001, t);
      g_.gain.exponentialRampToValueAtTime(vol, t + 0.01);
      g_.gain.exponentialRampToValueAtTime(0.001, t + dur);
      s_.connect(f); f.connect(g_);
      if (AC.createStereoPanner) { o = AC.createStereoPanner(); o.pan.value = pan; g_.connect(o); }
      o.connect(MG); s_.start(t, Math.random() * (2 - Math.min(dur, 1.9)), dur);
    }
    function fx(boomed, x) {
      if (!live()) return;
      var t = AC.currentTime, p = x / W * 1.6 - 0.8;
      if (!boomed) { nz(t, 0.7, "bandpass", 600, 3200, 0.22, p); return; }
      nz(t, 1.5, "lowpass", 2600, 90, 1.1, p);
      var o = AC.createOscillator(), g_ = AC.createGain();
      o.frequency.setValueAtTime(130, t); o.frequency.exponentialRampToValueAtTime(38, t + 0.6);
      g_.gain.setValueAtTime(0.8, t); g_.gain.exponentialRampToValueAtTime(0.001, t + 0.7);
      o.connect(g_); g_.connect(MG); o.start(t); o.stop(t + 0.7);
      for (var k = 0; k < 22; k++) nz(t + R(0.2, 1.3), R(0.02, 0.06), "highpass", R(1800, 5000), 1500, R(0.1, 0.35), p);
    }
    function play() {
      son = true; init();
      if (AC) { var r_ = AC.resume(); if (r_) r_.then(sl, sl); }
      if (au) { var q_ = au.play(); if (q_) q_.catch(function() {}); }
      sl();
    }
    function mute() { son = false; if (au) au.pause(); if (AC) AC.suspend(); sl(); }
    function unlock(e) {
      if (e.target.closest && e.target.closest("#yb-h button")) return;
      d.removeEventListener("click", unlock, true);
      if (hg && !live()) play();
    }
    function stop() {
      clearTimeout(ht); d.removeEventListener("click", unlock, true); mute();
      if (au) au.currentTime = 0;
      end = 0; Q = []; P = []; F = []; M = [];
      if (hg) { hg.remove(); hg = null; }
      cv.classList.remove("f");
    }
    function lt(x, o) {
      return x.split("").map(function(c, i) {
        var t = -(i + o) * 0.3;
        return '<span aria-hidden="true" style="animation-delay:' + t + 's,' + t + 's!important">' + c + "</span>";
      }).join("");
    }
    function party() {
      if (q !== "kutla") set("yb-kutlama-" + Y, "1");
      stop(); msg(1);
      hg = E("div", 0, d.body,
        '<div role="status" aria-label="Hoş geldin ' + Y + '">' + lt("Hoş geldin", 0) + '<b>' + lt(String(Y), 3) + '</b></div>' +
        '<div class="z"><button type="button">🔊 Sesi aç</button><button type="button">Kutlamayı kapat</button></div>');
      hg.id = "yb-h"; hg.setAttribute("data-nosnippet", "");
      var bt = hg.lastChild.children;
      sb = bt[0]; bt[1].onclick = stop;
      sb.onclick = function() { if (live()) mute(); else play(); };
      if (!au) { au = new Audio(AU); au.loop = true; au.volume = 0.7; }
      play(); d.addEventListener("click", unlock, true);
      ht = setTimeout(stop, 60000);
      if (anim) { cv.classList.add("f"); end = performance.now() + 55000; run(); }
    }

    var done = false;
    function tick() {
      var k = Math.ceil((Date.UTC(Y, 0, 1) - H - Date.now()) / 1000);
      if (k <= 0 || q === "kutla") {
        out.textContent = "Mutlu yıllar " + Y + "! 🎉";
        if (!done && (q === "kutla" || !get("yb-kutlama-" + Y))) { done = true; party(); }
        return;
      }
      var a = (k / 86400) | 0;
      function z(v) { return (v < 10 ? "0" : "") + v; }
      out.textContent = "Yeni yıla " + (a ? a + " gün " : "") + z((k / 3600 | 0) % 24) + ":" + z((k / 60 | 0) % 60) + ":" + z(k % 60);
      setTimeout(tick, 1000 - Date.now() % 1000);
    }

    var lw = innerWidth, lh = innerHeight, rz = 0;
    addEventListener("resize", function() {
      clearTimeout(rz);
      rz = setTimeout(function() {
        if (innerWidth === lw && Math.abs(innerHeight - lh) < 120) return;
        lw = innerWidth; lh = innerHeight; size(); skyline(); run();
      }, 150);
    });
    new MutationObserver(function() { setTimeout(paint, 50); })
      .observe(d.documentElement, { attributes: true, attributeFilter: ["data-skin", "class"] });
    d.addEventListener("visibilitychange", function() { last = 0; });

    var first = q === "tanitim" || (!q && ay === 11 && !get("yb-ilk-" + Y));
    msg(first);
    if (first) set("yb-ilk-" + Y, "1");
    paint(); size(); skyline(); label(); tick(); run();
  }

  if (d.readyState === "loading") d.addEventListener("DOMContentLoaded", start);
  else start();
})();
