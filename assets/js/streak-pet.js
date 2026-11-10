// Nyro, the 3D streak keeper on the dashboard and the sign-in page. Plain WebGL 2, no library: one
// grid mesh is shaped in the vertex shader into the body, its feet and arms,
// and the two flame shells of the blaze. The face is painted in the fragment
// shader. Optional: without WebGL 2 the page shows a flame emoji instead.
//
// Markup: <div class="pet" data-pet data-heat="0..1"><canvas></canvas>...</div>
// data-heat is today's progress: 0 asleep, about 0.35-0.75 chilly, 1 all sent.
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
    // u_layer: 0 body and limbs, 1 inner flame shell, 2 outer flame shell.
    // u_part: 1 draws an ellipsoid limb at u_c with radii u_r.
    uniform float u_heat, u_layer, u_part, u_squash;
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
      float outer = step(1.5, u_layer);
      p.xz *= mix(1.22, 1.5, outer);
      p.y *= mix(0.94, 1.05, outer);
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
        p.x += 0.20 * top * top * sin(t * 3.4 - u_time * 2.3);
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
    uniform float u_time, u_heat, u_layer, u_part, u_open, u_smile, u_joy, u_blaze;
    uniform vec2 u_look;
    out vec4 o;
    void main() {
      vec3 n = normalize(v_nrm);
      vec3 v = normalize(vec3(0.0, 0.0, 4.0) - v_pos);
      if (dot(n, v) < 0.0) n = -n;
      float fr = pow(1.0 - max(dot(n, v), 0.0), 1.5);
      float t = v_uv.y;

      if (u_layer > 0.5) {
        // A flame shell: soft at the silhouette, torn into wisps towards the tip.
        float th = v_uv.x * 6.28318530718, ph = u_layer * 1.7, outer = step(1.5, u_layer);
        float lick = sin(th * 4.0 + t * 7.0 - u_time * 4.0 + ph) * sin(th * 7.0 - t * 11.0 + u_time * 5.5);
        float edge = smoothstep(0.02, 0.45, 1.0 - fr);
        float tip = 1.0 - smoothstep(0.30, 0.95, t + 0.18 * lick);
        float a = u_blaze * edge * tip * (0.75 + 0.25 * lick) * mix(1.0, 0.85, outer);
        vec3 hot = mix(vec3(1.0, 0.86, 0.32), vec3(1.0, 0.5, 0.08), clamp(t * 1.5, 0.0, 1.0));
        vec3 cool = mix(vec3(1.0, 0.45, 0.08), vec3(0.93, 0.16, 0.05), clamp(t * 1.3, 0.0, 1.0));
        o = vec4(mix(hot, cool, outer) * a, a);
        return;
      }

      float k = u_part > 0.5 ? 0.42 + fr * 0.5 : clamp(fr * 0.9 + t * 0.35, 0.0, 1.0);
      vec3 core = vec3(1.0, 0.93, 0.45), mid = vec3(1.0, 0.56, 0.06), rim = vec3(0.93, 0.2, 0.05);
      vec3 c = mix(core, mid, smoothstep(0.12, 0.55, k));
      c = mix(c, rim, smoothstep(0.55, 1.0, k));
      c *= 0.9 + 0.2 * max(dot(n, normalize(vec3(-0.4, 0.6, 0.7))), 0.0);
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
        float glint = (1.0 - smoothstep(0.7, 1.1, length((e - vec2(-0.018, 0.03)) / 0.02))) * step(0.6, u_open);
        float cheek = (1.0 - smoothstep(0.3, 1.0, length(vec2(abs(q.x) - 0.31, q.y - 0.335) / vec2(0.08, 0.05)))) * 0.6 * u_heat;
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

  const SPARK_VS = `#version 300 es
    precision highp float;
    in vec3 a_seed;
    uniform float u_px, u_heat;
    out float v_a;
    ${COMMON}
    void main() {
      float life = fract(a_seed.x + u_time * (0.10 + 0.10 * a_seed.y));
      vec3 p = vec3((a_seed.z - 0.5) * 1.1 + 0.12 * sin(u_time * 1.3 + a_seed.x * 40.0) * life,
                    -0.5 + life * 1.75, (a_seed.y - 0.5) * 0.7);
      gl_Position = project(place(p));
      gl_PointSize = u_px * (2.0 + 5.0 * a_seed.y) * (1.0 - 0.6 * life);
      v_a = sin(life * 3.14159) * smoothstep(0.15, 0.7, u_heat);
    }`;

  const SPARK_FS = `#version 300 es
    precision highp float;
    in float v_a; out vec4 o;
    void main() {
      float a = v_a * smoothstep(1.0, 0.2, length(gl_PointCoord - 0.5) * 2.0);
      o = vec4(vec3(1.0, 0.62, 0.15) * a, a);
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
  const HOP_SECONDS = 0.8, SPARKS = 44;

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
    const s = {
      time: 0, age: still ? 1 : 0, heat, visible: true,
      turn: 0, tilt: 0, look: [0, 0], lookTo: [0, 0],
      hop: -1, spin: false, nextHop: 1.2, drag: null, moved: 0,
    };

    function hop(spin) {
      if (s.hop >= 0 || still) return;
      s.hop = 0;
      s.spin = spin;
    }

    function pose() {
      const awake = clamp01((s.heat - 0.05) / 0.35);
      const happy = s.heat > 0.9;
      const p = s.hop >= 0 ? s.hop : -1;
      const jump = p >= 0 ? hopPose(p, 0.1 + 0.14 * s.heat) : { lift: 0, squash: 1 };
      const air = p >= 0 ? Math.sin(Math.PI * p) : 0;
      // Breathing: slow and deep asleep, quick when awake.
      const breath = 1 + 0.035 * Math.sin(s.time * (1.3 + 1.9 * awake));
      // Chilly: a short shiver every few seconds.
      const chilly = s.heat > 0.12 && s.heat < 0.78 && s.time % 2.8 < 0.5;
      // The entrance: grow in with a small overshoot.
      const g = clamp01(s.age / 0.6) - 1;
      const blink = s.time % 3.6 < 0.14 ? Math.abs((s.time % 3.6) - 0.07) / 0.07 : 1;
      const ease = p >= 0 ? p * p * (3 - 2 * p) : 0;
      return {
        yaw: 0.25 * Math.sin(s.time * 0.7) * awake + s.look[0] * 0.45 + s.turn + (s.spin ? ease * Math.PI * 2 : 0),
        pitch: 0.08 + s.look[1] * 0.2 + s.tilt,
        lift: jump.lift,
        squash: jump.squash * breath,
        shake: chilly ? 0.012 * Math.sin(s.time * 42) : 0,
        grow: 1 + 2.7 * g * g * g + 1.7 * g * g,
        open: blink * (0.1 + 0.9 * awake),
        smile: clamp01((s.heat - 0.4) / 0.5),
        joy: s.heat > 0.5 ? air : 0,
        blaze: clamp01((s.heat - 0.75) / 0.25) * (1 + 0.25 * air),
        wave: 0.03 * Math.sin(s.time * 6) * s.heat,
        cheer: 0.13 * air,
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
      mesh.v("u_look", s.look);
      mesh.f("u_part", 0);
      gl.bindVertexArray(meshVao);

      // The blaze burns behind the body: two see-through shells, outer first.
      if (a.blaze > 0.01) {
        gl.depthMask(false);
        gl.enable(gl.BLEND);
        for (const layer of [2, 1]) { mesh.f("u_layer", layer); triangles(); }
        gl.depthMask(true);
        gl.disable(gl.BLEND);
      }

      mesh.f("u_layer", 0);
      triangles();
      mesh.f("u_part", 1);
      const limbs = [
        [[0.2, 0.04, 0.1], FOOT], [[-0.2, 0.04, 0.1], FOOT],
        [[0.5, 0.36 + a.wave + a.cheer, 0.05], ARM], [[-0.5, 0.36 - a.wave + a.cheer, 0.05], ARM],
      ];
      for (const [c, r] of limbs) { mesh.v("u_c", c); mesh.v("u_r", r); triangles(); }

      gl.disable(gl.DEPTH_TEST);
      gl.enable(gl.BLEND);
      frameUniforms(sparks, a);
      sparks.f("u_px", (dpr * h) / 520);
      gl.bindVertexArray(sparkVao);
      gl.drawArrays(gl.POINTS, 0, a.happy ? SPARKS : 20);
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
      if (!s.drag) {
        const back = Math.exp(-dt * 2.5);
        s.turn *= back;
        s.tilt *= back;
      }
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
      s.drag = { x: e.clientX, y: e.clientY };
      s.moved = 0;
      canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!s.drag) return;
      const dx = e.clientX - s.drag.x, dy = e.clientY - s.drag.y;
      s.moved += Math.abs(dx) + Math.abs(dy);
      s.turn = Math.max(-1.4, Math.min(1.4, s.turn + dx * 0.012));
      s.tilt = Math.max(-0.35, Math.min(0.4, s.tilt + dy * 0.006));
      s.drag = { x: e.clientX, y: e.clientY };
      if (still) draw();
    });
    canvas.addEventListener("pointerup", () => {
      // A tap, not a drag: a hop with a full turn.
      if (s.drag && s.moved < 6) hop(true);
      s.drag = null;
    });
    canvas.addEventListener("pointercancel", () => { s.drag = null; });
    // The pet looks at the pointer while it is over the stage.
    const stage = host.closest(".pet-stage") || host;
    stage.addEventListener("pointermove", (e) => {
      const r = stage.getBoundingClientRect();
      s.lookTo = [((e.clientX - r.left) / r.width - 0.5) * 2, (0.5 - (e.clientY - r.top) / r.height) * 2];
    });
    stage.addEventListener("pointerleave", () => { s.lookTo = [0, 0]; });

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
