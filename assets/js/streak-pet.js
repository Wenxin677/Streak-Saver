// Nyro, the 3D streak keeper on the dashboard and the sign-in page. Plain WebGL 2, no library: one
// grid mesh is shaped in the vertex shader into the body, its feet and arms,
// and the two flame shells of the blaze. The face is painted in the fragment
// shader. Optional: without WebGL 2 the page shows a flame emoji instead.
//
// Markup: <div class="pet" data-pet data-heat="0..1" data-level="0..4"><canvas></canvas>...</div>
// data-heat is today's progress: 0 asleep, about 0.35-0.75 chilly, 1 all sent.
// data-level is how far the best streak has come: one ember circles Nyro per level.
// Buttons with data-pet-act="wave|spin|cheer" inside the stage play that move.
(() => {
  const COMMON = `
    uniform float u_time, u_aspect, u_yaw, u_pitch, u_lift, u_shake, u_grow;
    const float TAU = 6.28318530718;
    const float CAM = 4.0;
    vec3 place(vec3 p) {
      p *= u_grow;
      p.x += u_shake;
      p.y += u_lift;
      float c = cos(u_yaw), s = sin(u_yaw);
      p = vec3(c * p.x + s * p.z, p.y, -s * p.x + c * p.z);
      c = cos(u_pitch); s = sin(u_pitch);
      return vec3(p.x, c * p.y - s * p.z, s * p.y + c * p.z);
    }
    vec4 project(vec3 p) {
      float f = 3.2, n = 1.0, fa = 10.0, zv = p.z - CAM;
      float sx = f / max(u_aspect, 0.72);
      return vec4(p.x * sx, p.y * sx * u_aspect, -(fa + n) / (fa - n) * zv - 2.0 * fa * n / (fa - n), -zv);
    }`;

  const VS = `#version 300 es
    precision highp float;
    in vec2 a_uv;
    out vec3 v_pos; out vec3 v_nrm; out vec3 v_face; out vec2 v_uv;
    // u_layer: 0 body and limbs, then the flame shells: 1 inner, 2 middle, 3 outer.
    // u_part: 1 draws an ellipsoid limb at u_c with radii u_r.
    uniform float u_heat, u_layer, u_part, u_squash, u_blaze, u_lean;
    uniform vec3 u_c, u_r;
    ${COMMON}
    vec3 rest(vec2 uv) {
      float t = clamp(uv.y, 0.002, 0.998), th = uv.x * TAU;
      float r = 1.25 * pow(t, 0.45) * pow(1.0 - t, 1.1);
      return vec3(r * cos(th), t * 1.3, r * sin(th));
    }
    vec3 blaze(vec2 uv) {
      float t = clamp(uv.y, 0.002, 0.998), th = uv.x * TAU, ph = u_layer * 1.7;
      float up = smoothstep(0.08, 0.9, t);
      float r = 1.02 * sqrt(t) * pow(1.0 - t, 0.9);
      r *= 1.0 + 0.26 * up * sin(3.0 * th + t * 5.0 - u_time * 2.6 + ph);
      r *= 1.0 + 0.14 * up * sin(5.0 * th - t * 9.0 + u_time * 3.4 + ph * 2.0);
      r *= 1.0 + 0.07 * up * sin(9.0 * th + t * 14.0 - u_time * 5.2);
      vec3 p = vec3(r * cos(th), t * 1.5 * (1.0 + 0.05 * sin(u_time * 4.1 + ph)), r * sin(th));
      p.x += 0.20 * t * t * sin(t * 3.4 - u_time * 2.6 + ph);
      p.z += 0.12 * t * t * cos(t * 2.8 - u_time * 2.0 + ph);
      float k = (u_layer - 1.0) * 0.5;
      p.xz *= mix(1.12, 1.56, k);
      p.y *= mix(0.9, 1.1, k) * mix(0.62, 1.0, clamp(u_blaze, 0.0, 1.0));
      // The flame trails behind a turn or a jump.
      p.x -= u_lean * t * t * 0.5;
      p.y -= 0.70;
      return p;
    }
    vec3 shape(vec2 uv) {
      if (u_layer > 0.5) return blaze(uv);
      float t = clamp(uv.y, 0.002, 0.998), th = uv.x * TAU;
      vec3 p;
      if (u_part > 0.5) {
        float ph = (t - 0.5) * 3.14159;
        p = u_c + u_r * vec3(cos(ph) * cos(th), sin(ph), cos(ph) * sin(th));
      } else {
        p = rest(uv);
        float top = smoothstep(0.5, 1.0, t);
        p.xz *= 1.0 + (0.10 + 0.08 * smoothstep(0.75, 1.0, u_heat)) * top * sin(3.0 * th + t * 5.0 - u_time * 2.0);
        p.x += 0.20 * top * top * sin(t * 3.4 - u_time * 2.3) - u_lean * top * top * 0.35;
        p.z += 0.08 * top * top * cos(t * 2.8 - u_time * 1.7);
      }
      p.y *= u_squash; p.xz /= sqrt(u_squash);
      p *= 0.85 + 0.15 * u_heat;
      p.y -= 0.6;
      return p;
    }
    void main() {
      vec3 p = shape(a_uv);
      vec3 du = shape(a_uv + vec2(0.004, 0.0)) - p;
      vec3 dt = shape(a_uv + vec2(0.0, 0.004)) - shape(a_uv - vec2(0.0, 0.004));
      float c = cos(u_yaw), s = sin(u_yaw);
      vec3 n = normalize(cross(dt, du));
      n = vec3(c * n.x + s * n.z, n.y, -s * n.x + c * n.z);
      c = cos(u_pitch); s = sin(u_pitch);
      v_nrm = vec3(n.x, c * n.y - s * n.z, s * n.y + c * n.z);
      v_pos = place(p);
      v_face = rest(a_uv);
      v_uv = a_uv;
      gl_Position = project(v_pos);
    }`;

  const FS = `#version 300 es
    precision highp float;
    in vec3 v_pos; in vec3 v_nrm; in vec3 v_face; in vec2 v_uv;
    uniform float u_time, u_heat, u_layer, u_part, u_open, u_smile, u_joy, u_blaze, u_squint, u_blush, u_level;
    uniform vec2 u_look;
    out vec4 o;
    float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float noise(vec2 p) {
      vec2 i = floor(p), f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
    }
    float fbm(vec2 p) { return 0.55 * noise(p) + 0.3 * noise(p * 2.03 + 7.1) + 0.15 * noise(p * 4.01 + 3.3); }
    void main() {
      vec3 n = normalize(v_nrm);
      vec3 v = normalize(vec3(0.0, 0.0, 4.0) - v_pos);
      if (dot(n, v) < 0.0) n = -n;
      float fr = pow(1.0 - max(dot(n, v), 0.0), 1.5);
      float t = v_uv.y;

      if (u_layer > 0.5) {
        // A flame shell: soft at the silhouette, and eaten by rising noise into
        // tongues that break off towards the tip.
        float th = v_uv.x * 6.28318530718, ph = u_layer * 1.7, k = (u_layer - 1.0) * 0.5;
        vec2 around = vec2(cos(th), sin(th)) * (1.6 + 0.5 * k);
        float rise = u_time * (2.4 - 0.5 * k);
        float n = fbm(vec2(around.x + ph, t * 3.6 - rise)) * 0.5 + fbm(vec2(around.y - ph, t * 4.4 - rise * 1.2)) * 0.5;
        float edge = smoothstep(0.02, 0.5, 1.0 - fr);
        float tip = 1.0 - smoothstep(0.22, 0.9, t + 0.7 * (n - 0.45));
        float holes = smoothstep(0.2, 0.5, n + (1.0 - t) * 0.55);
        float a = clamp(u_blaze, 0.0, 1.3) * edge * tip * holes * mix(1.0, 0.7, k);
        float heat = clamp(1.0 - t * 1.25 + (n - 0.5) * 0.7 - k * 0.3, 0.0, 1.0);
        vec3 col = mix(vec3(0.86, 0.1, 0.03), vec3(1.0, 0.42, 0.05), smoothstep(0.0, 0.4, heat));
        col = mix(col, vec3(1.0, 0.8, 0.25), smoothstep(0.35, 0.75, heat));
        col = mix(col, vec3(1.0, 0.97, 0.8), smoothstep(0.78, 1.0, heat) * (0.5 + 0.12 * u_level));
        o = vec4(col * a, a * mix(0.55, 0.9, k));
        return;
      }

      float k = u_part > 0.5 ? 0.42 + fr * 0.5 : clamp(fr * 0.9 + t * 0.35, 0.0, 1.0);
      vec3 core = vec3(1.0, 0.93, 0.45), mid = vec3(1.0, 0.56, 0.06), rim = vec3(0.93, 0.2, 0.05);
      vec3 c = mix(core, mid, smoothstep(0.12, 0.55, k));
      c = mix(c, rim, smoothstep(0.55, 1.0, k));
      c *= 0.9 + 0.2 * max(dot(n, normalize(vec3(-0.4, 0.6, 0.7))), 0.0);
      // The fire inside: a slow pulse from the belly, and a hot rim when the blaze is up.
      c += vec3(1.0, 0.75, 0.3) * 0.1 * u_heat * (0.5 + 0.5 * sin(u_time * 2.2)) * (1.0 - k);
      c += vec3(1.0, 0.5, 0.1) * pow(fr, 2.5) * 0.35 * clamp(u_blaze, 0.0, 1.0);
      // Cold: the colour drains to a blue-grey ash.
      vec3 ash = vec3(dot(c, vec3(0.3, 0.59, 0.11))) * vec3(0.7, 0.76, 0.9);
      c = mix(ash, c, smoothstep(0.0, 0.6, u_heat));

      if (u_part < 0.5) {
        // The face, painted on the skin in the body's rest coordinates.
        vec2 q = v_face.xy;
        float front = smoothstep(0.0, 0.12, v_face.z);
        float side = q.x < 0.0 ? -1.0 : 1.0;
        vec2 e = vec2(q.x - side * 0.17, q.y - 0.44) - u_look * vec2(0.02, 0.012);
        float eye = 1.0 - smoothstep(0.85, 1.1, length(e / vec2(0.055, max(0.078 * u_open, 0.012))));
        // Delighted: the eyes close into two arches.
        float arch = (1.0 - smoothstep(0.012, 0.022, abs(length(e / vec2(1.0, 0.85)) - 0.05))) * step(-0.004, e.y);
        float shut = smoothstep(0.25, 0.55, u_squint);
        eye = mix(eye, arch, shut);
        float glint = (1.0 - smoothstep(0.7, 1.1, length((e - vec2(-0.018, 0.03)) / 0.02))) * step(0.6, u_open) * (1.0 - shut);
        float cheek = (1.0 - smoothstep(0.3, 1.0, length(vec2(abs(q.x) - 0.31, q.y - 0.335) / vec2(0.08, 0.05)))) * clamp(0.6 * u_heat + u_blush, 0.0, 1.0);
        vec2 m = vec2(q.x, (q.y - 0.345) / mix(0.3, 1.0, u_smile));
        float lower = step(m.y, 0.0);
        float mouth = (1.0 - smoothstep(0.011, 0.02, abs(length(m) - 0.05))) * lower;
        mouth = max(mouth, (1.0 - smoothstep(0.045, 0.056, length(m))) * lower * u_joy);
        c = mix(c, vec3(1.0, 0.45, 0.4), cheek * front);
        c = mix(c, vec3(0.2, 0.09, 0.05), max(eye, mouth) * front);
        c = mix(c, vec3(1.0), glint * eye * front);
      }
      o = vec4(c, 1.0);
    }`;

  // u_mode: 0 sparks rising, 1 a burst thrown out by a jump, 2 hearts, 3 the
  // embers that circle Nyro (one per level).
  const SPARK_VS = `#version 300 es
    precision highp float;
    in vec3 a_seed;
    uniform float u_px, u_heat, u_mode, u_age, u_count;
    out float v_a; out float v_hot;
    ${COMMON}
    void main() {
      vec3 p; float size, a;
      v_hot = a_seed.y;
      if (u_mode < 0.5) {
        float life = fract(a_seed.x + u_time * (0.10 + 0.14 * a_seed.y));
        float sway = sin(u_time * 1.3 + a_seed.x * 40.0) + 0.5 * sin(u_time * 3.1 + a_seed.z * 23.0);
        p = vec3((a_seed.z - 0.5) * 1.2 * (1.0 - 0.35 * life) + 0.12 * sway * life, -0.5 + life * 1.9, (a_seed.y - 0.5) * 0.7);
        size = (2.0 + 5.0 * a_seed.y) * (1.0 - 0.6 * life);
        a = sin(life * 3.14159) * smoothstep(0.15, 0.7, u_heat) * (0.7 + 0.3 * sin(u_time * 9.0 + a_seed.x * 70.0));
      } else if (u_mode < 1.5) {
        float ang = a_seed.x * TAU, up = a_seed.y, far = 0.5 + 1.1 * a_seed.z;
        vec3 dir = vec3(cos(ang) * (1.0 - 0.4 * up), 0.35 + up, sin(ang) * (1.0 - 0.4 * up));
        p = vec3(0.0, -0.25, 0.0) + dir * far * u_age * (1.6 - 0.6 * u_age);
        p.y -= 1.5 * u_age * u_age;
        size = (3.0 + 6.0 * a_seed.z) * (1.0 - 0.5 * u_age);
        a = (1.0 - u_age) * (1.0 - u_age) * step(0.001, u_age);
      } else if (u_mode < 2.5) {
        float life = clamp(u_age * 1.5 - a_seed.x * 0.5, 0.0, 1.0);
        p = vec3((a_seed.z - 0.5) * 1.2 + 0.1 * sin(u_time * 2.0 + a_seed.x * 30.0), 0.25 + life * (0.6 + 0.5 * a_seed.y), 0.35);
        size = (14.0 + 12.0 * a_seed.y) * (0.5 + 0.5 * sin(life * 3.14159));
        a = sin(life * 3.14159);
      } else {
        float i = float(gl_VertexID), ang = u_time * 1.15 + i * TAU / max(u_count, 1.0);
        p = vec3(cos(ang) * 0.82, 0.02 + 0.2 * sin(u_time * 1.7 + i * 2.1), sin(ang) * 0.82);
        size = 15.0 + 4.0 * sin(u_time * 5.0 + i);
        a = 0.95 * smoothstep(0.05, 0.4, u_heat);
      }
      gl_Position = project(place(p));
      gl_PointSize = u_px * size;
      v_a = a;
    }`;

  const SPARK_FS = `#version 300 es
    precision highp float;
    in float v_a; in float v_hot; out vec4 o;
    uniform float u_mode;
    void main() {
      vec2 q = (gl_PointCoord - 0.5) * 2.0;
      if (u_mode > 1.5 && u_mode < 2.5) {
        // A heart.
        vec2 h = vec2(q.x * 1.25, -q.y * 1.25 + 0.25);
        float g = h.x * h.x + h.y * h.y - 0.7;
        float f = g * g * g - h.x * h.x * h.y * h.y * h.y;
        float a = v_a * (1.0 - smoothstep(-0.02, 0.02, f));
        o = vec4(vec3(1.0, 0.36, 0.45) * a, a);
        return;
      }
      float d = length(q);
      float a = v_a * (smoothstep(1.0, 0.2, d) * 0.6 + smoothstep(0.45, 0.0, d));
      vec3 col = mix(vec3(1.0, 0.45, 0.08), vec3(1.0, 0.85, 0.4), v_hot);
      col = mix(col, vec3(1.0, 0.98, 0.85), smoothstep(0.4, 0.0, d) * 0.7);
      o = vec4(col * a, a);
    }`;

  function program(gl, vs, fs, attribute) {
    const p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.bindAttribLocation(p, 0, attribute);
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const cache = {};
    const at = (name) => cache[name] || (cache[name] = gl.getUniformLocation(p, name));
    return {
      use: () => gl.useProgram(p),
      f: (name, v) => gl.uniform1f(at(name), v),
      v: (name, v) => (v.length === 2 ? gl.uniform2fv(at(name), v) : gl.uniform3fv(at(name), v)),
    };
  }

  const clamp01 = (v) => Math.min(1, Math.max(0, v));
  const FOOT = [0.13, 0.07, 0.16], ARM = [0.1, 0.075, 0.08];
  const HOP_SECONDS = 0.8, SPARKS = 72, BURST = 40, HEARTS = 9;
  const TAU = Math.PI * 2;
  // The moves Nyro makes on its own, and how long each lasts.
  const ACTS = { wave: 1.6, peek: 2.2, bounce: 1.1, stretch: 1.5, cheer: 1.4 };

  // One hop, progress 0..1: crouch, leap with a stretch, land with a squash.
  function hopPose(p, height) {
    if (p < 0.18) return { lift: 0, squash: 1 - 0.14 * (p / 0.18) };
    if (p < 0.78) {
      const b = (p - 0.18) / 0.6;
      return { lift: height * 4 * b * (1 - b), squash: 0.86 + 0.26 * Math.min(1, b * 4) };
    }
    const c = (p - 0.78) / 0.22;
    return { lift: 0, squash: 1 - 0.12 * (1 - c) * Math.cos(c * Math.PI * 1.5) };
  }

  function streakPet(host) {
    const canvas = host.querySelector("canvas");
    const gl = canvas.getContext("webgl2", { antialias: true, alpha: true });
    if (!gl) throw new Error("no webgl2");
    const mesh = program(gl, VS, FS, "a_uv");
    const sparks = program(gl, SPARK_VS, SPARK_FS, "a_seed");

    const U = 56, V = 48, uv = [], idx = [];
    for (let j = 0; j <= V; j++) for (let i = 0; i <= U; i++) uv.push(i / U, j / V);
    for (let j = 0; j < V; j++) for (let i = 0; i < U; i++) {
      const a = j * (U + 1) + i, b = a + 1, c = a + U + 1, d = c + 1;
      idx.push(a, c, b, b, c, d);
    }
    const meshVao = gl.createVertexArray();
    gl.bindVertexArray(meshVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(uv), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(idx), gl.STATIC_DRAW);

    const seeds = new Float32Array(SPARKS * 3);
    for (let i = 0; i < seeds.length; i++) seeds[i] = ((Math.sin(i * 127.1 + 11.7) * 43758.5453) % 1) * 0.5 + 0.5;
    const sparkVao = gl.createVertexArray();
    gl.bindVertexArray(sparkVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, seeds, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);

    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const heat = clamp01(Number(host.dataset.heat) || 0);
    const level = Math.max(0, Math.min(4, Math.round(Number(host.dataset.level) || 0)));
    const s = {
      time: 0, age: still ? 1 : 0, heat, visible: true,
      turn: 0, tilt: 0, spinV: 0, lean: 0, look: [0, 0], lookTo: [0, 0],
      hop: -1, spin: false, high: 1, nextHop: 1.2, drag: null, moved: 0,
      act: "", actT: 0, nextAct: 3, cheerSoon: false, burst: -1, love: -1, petting: 0, wake: 0, hover: false,
    };

    function hop(spin, high) {
      if (s.hop >= 0 || still) return;
      s.hop = 0;
      s.spin = spin;
      s.high = high || 1;
      if (s.heat > 0.3 || s.wake > 0) s.burst = 0;
    }
    function act(name) {
      if (still || !ACTS[name]) return;
      s.act = name;
      s.actT = 0;
      if (name === "cheer") { hop(false, 1.5); s.love = 0; }
    }
    // Asleep: a touch wakes Nyro for a few seconds.
    function rouse() { if (s.heat < 0.12) s.wake = 4; }

    function pose() {
      const roused = clamp01(s.wake / 0.6);
      const awake = Math.max(clamp01((s.heat - 0.05) / 0.35), roused);
      const happy = s.heat > 0.9;
      const p = s.hop >= 0 ? s.hop : -1;
      const jump = p >= 0 ? hopPose(p, (0.1 + 0.14 * Math.max(s.heat, 0.4 * roused)) * s.high) : { lift: 0, squash: 1 };
      const air = p >= 0 ? Math.sin(Math.PI * p) : 0;
      // Breathing: slow and deep asleep, quick when awake.
      const breath = 1 + (0.05 - 0.02 * awake) * Math.sin(s.time * (1.3 + 1.9 * awake));
      // Chilly: a short shiver every few seconds.
      const chilly = s.heat > 0.12 && s.heat < 0.78 && s.time % 2.8 < 0.5;
      // The entrance: grow in with a small overshoot.
      const g = clamp01(s.age / 0.6) - 1;
      const blink = s.time % 3.6 < 0.14 ? Math.abs((s.time % 3.6) - 0.07) / 0.07 : 1;
      const ease = p >= 0 ? p * p * (3 - 2 * p) : 0;
      const love = s.love >= 0 ? Math.sin(Math.PI * clamp01(s.love)) : 0;
      // One of Nyro's own moves, as a 0..1..0 swell over its length.
      const u = s.act ? s.actT / ACTS[s.act] : 0;
      const swell = s.act ? Math.sin(Math.PI * u) : 0;
      const is = (name) => (s.act === name ? swell : 0);
      const waving = is("wave"), peek = is("peek"), stretch = is("stretch"), cheer = is("cheer");
      const bounce = s.act === "bounce" ? Math.abs(Math.sin(u * TAU)) * (1 - u) : 0;
      return {
        yaw: 0.25 * Math.sin(s.time * 0.7) * awake + s.look[0] * 0.45 + s.turn + (s.spin ? ease * TAU : 0)
          + 0.7 * peek * Math.sin(u * TAU) + 0.12 * love * Math.sin(s.time * 14),
        pitch: 0.08 + s.look[1] * 0.2 + s.tilt - 0.12 * stretch + 0.06 * (1 - awake) * Math.sin(s.time * 0.6),
        lift: jump.lift + 0.07 * bounce,
        squash: jump.squash * breath * (1 + 0.16 * stretch - 0.07 * bounce + 0.04 * love),
        shake: chilly ? 0.012 * Math.sin(s.time * 42) : 0,
        grow: 1 + 2.7 * g * g * g + 1.7 * g * g,
        open: blink * (0.1 + 0.9 * awake) * (1 + 0.15 * (s.hover ? 1 : 0) + 0.25 * clamp01(s.wake - 3.4)),
        smile: Math.max(clamp01((s.heat - 0.4) / 0.5), love, cheer, waving * 0.8),
        joy: Math.max(s.heat > 0.5 ? air : 0, cheer * air),
        squint: Math.max(love, happy ? air * 0.9 : 0),
        blush: 0.7 * love,
        // The blaze: a pilot light from chilly upwards, full when every streak is sent.
        blaze: Math.pow(clamp01((s.heat - 0.3) / 0.7), 1.5) * (1 + 0.3 * air + 0.2 * cheer),
        lean: s.lean,
        armL: 0.03 * Math.sin(s.time * 6) * s.heat + 0.13 * air + 0.2 * stretch + 0.24 * cheer,
        armR: -0.03 * Math.sin(s.time * 6) * s.heat + 0.13 * air + 0.2 * stretch + 0.24 * cheer
          + waving * (0.3 + 0.07 * Math.sin(s.time * 16)),
        armOut: 0.05 * waving + 0.04 * cheer,
        happy,
      };
    }

    function frameUniforms(prog, a) {
      prog.use();
      prog.f("u_time", s.time);
      prog.f("u_aspect", canvas.width / canvas.height);
      prog.f("u_yaw", a.yaw);
      prog.f("u_pitch", a.pitch);
      prog.f("u_lift", a.lift);
      prog.f("u_shake", a.shake);
      prog.f("u_grow", a.grow);
      prog.f("u_heat", s.heat);
    }

    function draw() {
      const dpr = Math.min(devicePixelRatio || 1, 2);
      const w = Math.round(canvas.clientWidth * dpr), h = Math.round(canvas.clientHeight * dpr);
      if (!w || !h) return;
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      const a = pose();
      const triangles = () => gl.drawElements(gl.TRIANGLES, idx.length, gl.UNSIGNED_SHORT, 0);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

      frameUniforms(mesh, a);
      mesh.f("u_squash", a.squash);
      mesh.f("u_open", a.open);
      mesh.f("u_smile", a.smile);
      mesh.f("u_joy", a.joy);
      mesh.f("u_blaze", a.blaze);
      mesh.f("u_squint", a.squint);
      mesh.f("u_blush", a.blush);
      mesh.f("u_lean", a.lean);
      mesh.f("u_level", level);
      mesh.v("u_look", s.look);
      mesh.f("u_part", 0);
      gl.bindVertexArray(meshVao);

      // The blaze burns behind the body: three see-through shells, outer first.
      if (a.blaze > 0.01) {
        gl.depthMask(false);
        gl.enable(gl.BLEND);
        for (const layer of [3, 2, 1]) { mesh.f("u_layer", layer); triangles(); }
        gl.depthMask(true);
        gl.disable(gl.BLEND);
      }

      mesh.f("u_layer", 0);
      triangles();
      mesh.f("u_part", 1);
      const limbs = [
        [[0.2, 0.04, 0.1], FOOT], [[-0.2, 0.04, 0.1], FOOT],
        [[0.5 + a.armOut, 0.36 + a.armR, 0.05], ARM], [[-0.5, 0.36 + a.armL, 0.05], ARM],
      ];
      for (const [c, r] of limbs) { mesh.v("u_c", c); mesh.v("u_r", r); triangles(); }

      gl.enable(gl.BLEND);
      gl.depthMask(false);
      frameUniforms(sparks, a);
      sparks.f("u_px", (dpr * h) / 520);
      gl.bindVertexArray(sparkVao);
      // The embers that circle pass behind the body, so they keep the depth test.
      if (level > 0) {
        sparks.f("u_mode", 3);
        sparks.f("u_count", level);
        gl.drawArrays(gl.POINTS, 0, level);
      }
      gl.disable(gl.DEPTH_TEST);
      sparks.f("u_mode", 0);
      gl.drawArrays(gl.POINTS, 0, a.happy ? SPARKS : 24);
      if (s.burst >= 0) {
        sparks.f("u_mode", 1);
        sparks.f("u_age", s.burst);
        gl.drawArrays(gl.POINTS, 0, BURST);
      }
      if (s.love >= 0) {
        sparks.f("u_mode", 2);
        sparks.f("u_age", s.love);
        gl.drawArrays(gl.POINTS, 0, HEARTS);
      }
      gl.depthMask(true);
      gl.disable(gl.BLEND);
    }

    let last = 0, raf = 0;
    const watchers = [];
    function stop() {
      watchers.forEach((w) => w.disconnect());
      document.removeEventListener("visibilitychange", wake);
      const lose = gl.getExtension("WEBGL_lose_context");
      if (lose) lose.loseContext();
    }
    function frame(now) {
      raf = 0;
      // The dashboard was swapped out: free the GL context.
      if (!canvas.isConnected) { stop(); return; }
      const dt = Math.min((now - last) / 1000 || 0, 0.05);
      last = now;
      s.time += dt;
      s.age += dt;
      if (s.hop >= 0) {
        s.hop += dt / HOP_SECONDS;
        if (s.hop >= 1) { s.hop = -1; s.spin = false; }
      } else if (s.heat > 0.9) {
        // Happy: a hop of its own every few seconds.
        s.nextHop -= dt;
        if (s.nextHop <= 0) { hop(false); s.nextHop = 3.5 + 2.5 * Math.abs(Math.sin(s.time * 7.3)); }
      }
      if (s.burst >= 0) { s.burst += dt / 0.9; if (s.burst >= 1) s.burst = -1; }
      if (s.love >= 0) { s.love += dt / 2.4; if (s.love >= 1) s.love = -1; }
      if (s.wake > 0) s.wake = Math.max(0, s.wake - dt);
      s.petting = Math.max(0, s.petting - dt * 0.6);
      // A move of its own now and then, while awake and not busy.
      if (s.act) {
        s.actT += dt;
        if (s.actT >= ACTS[s.act]) s.act = "";
      } else if (s.heat > 0.12 && s.hop < 0 && !s.drag) {
        s.nextAct -= dt;
        if (s.nextAct <= 0) {
          const pick = Math.abs(Math.sin(s.time * 12.9898) * 43758.5453) % 1;
          act(s.cheerSoon ? "cheer" : ["wave", "peek", "bounce", "stretch"][Math.floor(pick * 4)]);
          s.cheerSoon = false;
          s.nextAct = 4.5 + 4 * pick;
        }
      }
      if (!s.drag) {
        // A fling keeps Nyro turning, then it settles facing front again.
        s.turn += s.spinV * dt;
        s.spinV *= Math.exp(-dt * 2.2);
        const front = Math.round(s.turn / TAU) * TAU;
        const back = Math.exp(-dt * (Math.abs(s.spinV) > 1.5 ? 0.4 : 2.5));
        s.turn = front + (s.turn - front) * back;
        s.tilt *= Math.exp(-dt * 2.5);
      }
      const leanTo = Math.max(-1, Math.min(1, s.spinV * 0.12));
      s.lean += (leanTo - s.lean) * Math.min(1, dt * 8);
      const follow = Math.min(1, dt * 6);
      s.look[0] += (s.lookTo[0] - s.look[0]) * follow;
      s.look[1] += (s.lookTo[1] - s.look[1]) * follow;
      draw();
      if (s.visible && !document.hidden) raf = requestAnimationFrame(frame);
    }
    function wake() {
      if (still) { draw(); return; }
      if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); }
    }

    canvas.addEventListener("pointerdown", (e) => {
      s.drag = { x: e.clientX, y: e.clientY, t: performance.now() };
      s.moved = 0;
      s.spinV = 0;
      canvas.setPointerCapture(e.pointerId);
      rouse();
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!s.drag) {
        // Stroking Nyro (the pointer rubbing over its body) makes it melt.
        const r = canvas.getBoundingClientRect();
        const dx = (e.clientX - r.left - r.width / 2) / r.height, dy = (e.clientY - r.top) / r.height - 0.6;
        if (Math.abs(dx) < 0.2 && Math.abs(dy) < 0.24 && s.heat > 0.12) {
          s.petting += (Math.abs(e.movementX) + Math.abs(e.movementY)) / 500;
          if (s.petting > 1 && s.love < 0 && !still) { s.love = 0; s.petting = 0; }
        }
        return;
      }
      const now = performance.now();
      const dx = e.clientX - s.drag.x, dy = e.clientY - s.drag.y;
      s.moved += Math.abs(dx) + Math.abs(dy);
      s.turn += dx * 0.012;
      s.spinV = (dx * 0.012) / Math.max((now - s.drag.t) / 1000, 0.008);
      s.tilt = Math.max(-0.35, Math.min(0.4, s.tilt + dy * 0.006));
      s.drag = { x: e.clientX, y: e.clientY, t: now };
      if (still) draw();
    });
    canvas.addEventListener("pointerup", () => {
      // A tap, not a drag: a hop with a full turn.
      if (s.drag && s.moved < 6) { s.spinV = 0; hop(true); }
      else if (s.drag && performance.now() - s.drag.t > 80) s.spinV = 0;
      s.spinV = Math.max(-14, Math.min(14, s.spinV));
      s.drag = null;
    });
    canvas.addEventListener("pointercancel", () => { s.drag = null; s.spinV = 0; });
    canvas.addEventListener("dblclick", () => act("cheer"));
    // The pet looks at the pointer while it is over the stage.
    const stage = host.closest(".pet-stage") || host;
    stage.addEventListener("pointermove", (e) => {
      const r = stage.getBoundingClientRect();
      s.lookTo = [((e.clientX - r.left) / r.width - 0.5) * 2, (0.5 - (e.clientY - r.top) / r.height) * 2];
    });
    stage.addEventListener("pointerenter", () => { s.hover = true; });
    stage.addEventListener("pointerleave", () => { s.lookTo = [0, 0]; s.hover = false; });
    // The buttons beside the model.
    stage.addEventListener("click", (e) => {
      const button = e.target.closest("[data-pet-act]");
      if (!button) return;
      rouse();
      if (button.dataset.petAct === "spin") { s.spinV = 13; s.burst = 0; }
      else act(button.dataset.petAct);
      wake();
    });
    // Warmer than the last time this tab drew it (a send went through): celebrate.
    try {
      const before = Number(sessionStorage.getItem("nyroHeat"));
      if (host.closest("[data-pet-remember]")) {
        if (sessionStorage.getItem("nyroHeat") !== null && heat > before + 0.01) { s.nextAct = 0.9; s.cheerSoon = true; }
        sessionStorage.setItem("nyroHeat", String(heat));
      }
    } catch (err) { /* works without storage */ }

    const seen = new IntersectionObserver((entries) => { s.visible = entries[0].isIntersecting; wake(); });
    seen.observe(canvas);
    const sized = new ResizeObserver(wake);
    sized.observe(canvas);
    watchers.push(seen, sized);
    document.addEventListener("visibilitychange", wake);
    wake();
  }

  function init() {
    document.querySelectorAll("[data-pet]:not([data-pet-on])").forEach((host) => {
      host.dataset.petOn = "1";
      try { streakPet(host); } catch (err) { host.classList.add("no-gl"); }
    });
  }
  window.addEventListener("DOMContentLoaded", init);
  // The dashboard arrives by an htmx swap when a tab is clicked or a send ends.
  document.addEventListener("htmx:afterSettle", init);
})();
