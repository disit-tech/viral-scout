/* Motion engine for the animated cards: springs and content reveals, every style a pure function of time t,
   so any frame can be rendered on its own (no CSS transitions, no timers).
   The spring maths (closed-form step response, one spring per target change) is adapted from
   Barty-Bart/motion-graphics, skills/motion-broll/engine/motion.js (MIT, Copyright (c) 2026 Bart): see LICENSE.txt here. */
(function () {
  const M = (window.M = {});
  const clamp = (M.clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)));
  M.lerp = (a, b, u) => a + (b - a) * u;
  M.eo = (x) => 1 - Math.pow(1 - clamp(x), 3);
  M.eio = (x) => { x = clamp(x); return x * x * x * (x * (6 * x - 15) + 10); };

  // closed-form spring step response 0 -> 1 (zero initial velocity); w = stiffness, z = damping ratio
  const S = (M.S = (tau, w, z) => {
    if (tau <= 0) return 0;
    if (!isFinite(w)) return 1;
    if (z < 1) {
      const wd = w * Math.sqrt(1 - z * z);
      return 1 - Math.exp(-z * w * tau) * (Math.cos(wd * tau) + ((z * w) / wd) * Math.sin(wd * tau));
    }
    if (z > 1 + 1e-6) {
      const q = w * Math.sqrt(z * z - 1), r1 = -z * w + q, r2 = -z * w - q;
      return 1 - (r2 * Math.exp(r1 * tau) - r1 * Math.exp(r2 * tau)) / (r2 - r1);
    }
    return 1 - Math.exp(-w * tau) * (1 + w * tau);
  });
  M.POP = [16, 0.72]; M.FAST = [27, 0.86]; M.SLOW = [12.5, 0.9]; M.SOFT = [10, 0.95];

  // a value that changes target many times = the sum of one spring per change: keys [[t, value, spring?], ...]
  M.track = (v0, keys, def = M.FAST) => {
    let prev = v0; const ks = [];
    for (const k of keys) { const d = k[1] - prev; prev = k[1]; const sp = k[2] || def; if (d !== 0) ks.push([k[0], d, sp[0], sp[1]]); }
    return (t) => { let v = v0; for (const k of ks) v += k[1] * S(t - k[0], k[2], k[3]); return v; };
  };
  const hex = (M.hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)));
  M.mix = (h1, h2, u) => { const a = hex(h1), b = hex(h2); return `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * clamp(u))).join(",")})`; };

  // reveal of one element at time `at`: spring scale, rise, blur-in. Returns {o, a, blur} (a = spring 0 -> ~1)
  M.rev = (t, at, sp = M.POP) => {
    const a = S(t - at, sp[0], sp[1]);
    const o = clamp((t - at) / 0.12);
    const blur = (1 - clamp((t - at) / 0.2)) * 10;
    return { o, a, blur };
  };
  M.put = (el, r, tf) => {
    if (r.o < 0.002) { el.style.visibility = "hidden"; return false; }
    el.style.visibility = "visible";
    el.style.opacity = r.o.toFixed(4);
    el.style.filter = r.blur > 0.05 ? `blur(${r.blur.toFixed(2)}px)` : "none";
    el.style.transform = tf;
    return true;
  };
  // a short decaying wobble after `at` (a "pop" on a key word): 0 before, ~amp at the peak, back to 0
  M.pop = (t, at, amp = 0.12) => { const k = t - at; return k > 0 ? Math.exp(-k * 7) * Math.sin(k * 15) * amp : 0; };
})();
