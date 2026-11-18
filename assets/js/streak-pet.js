// Nyro, the 3D streak keeper on the dashboard and the sign-in page. Plain WebGL 2, no library: one
// grid mesh is shaped in the vertex shader into the body, its feet and arms,
// and the flame shells of the blaze. The face is painted in the fragment
// shader. Optional: without WebGL 2 the page shows a flame emoji instead.
//
// Markup: <div class="pet" data-pet data-heat="0..1" data-room="" data-locked="1|0" data-level="0..4">
//           <canvas></canvas>...</div>
// data-heat is today's progress: 0 nothing sent, about 0.35-0.75 partly, 1 all sent.
// data-level is how far the best streak has come: one ember circles Nyro per level.
// data-room draws Nyro's home around it (same canvas, same context). Without it
// Nyro stands alone. data-room="login" draws a calm living room instead of the
// bedroom, for the sign-in page: a desk with a laptop, a sideboard, a lamp and
// plants, with nothing to wake or put to bed.
// data-locked comes from the server on every render: "1" while a streak is still
// to be sent today. Locked, Nyro walks to bed and sleeps, and nothing in the
// browser can wake it. Only a render that says "0" after one that said "1" plays
// the wake-up.
// Buttons with data-pet-act="wave|spin|cheer" inside the stage play that move.
//
// One state runs at a time, highest first: sleep, wake, celebrate, interact,
// auto, idle. A state is a generator that says each frame what pose it wants;
// the pose follows smoothly, so a change of state blends instead of snapping.
(() => {
  const COMMON = `
    uniform float u_time, u_aspect, u_yaw, u_pitch, u_roll, u_lift, u_shake, u_grow, u_scale;
    uniform vec3 u_pos, u_view;
    uniform vec2 u_lens;
    const float TAU = 6.28318530718;
    // A lean to the side, about the feet.
    vec3 lean(vec3 p) {
      float c = cos(u_roll), s = sin(u_roll);
      return vec3(c * p.x - s * p.y, s * p.x + c * p.y, p.z);
    }
    vec3 swing(vec3 p) {
      float c = cos(u_yaw), s = sin(u_yaw);
      p = vec3(c * p.x + s * p.z, p.y, -s * p.x + c * p.z);
      c = cos(u_pitch); s = sin(u_pitch);
      return vec3(p.x, c * p.y - s * p.z, s * p.y + c * p.z);
    }
    vec3 place(vec3 p) {
      p *= u_grow;
      p.y += 0.6;
      p = lean(p);
      p.y -= 0.6;
      p.x += u_shake;
      p.y += u_lift;
      return swing(p);
    }
    // From Nyro's own space into the room.
    vec3 world(vec3 p) { return p * u_scale + u_pos; }
    float lens() { return u_lens.x / max(u_aspect, u_lens.y); }
    // u_view: the camera's distance, how far it tilts down, and the height it looks at.
    vec4 project(vec3 p) {
      p.y -= u_view.z;
      float c = cos(u_view.y), s = sin(u_view.y);
      p = vec3(p.x, c * p.y - s * p.z, s * p.y + c * p.z);
      float n = 1.0, fa = u_view.x + 6.0, zv = p.z - u_view.x;
      float sx = lens();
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
      v_nrm = swing(lean(normalize(cross(dt, du))));
      v_pos = place(p);
      v_face = rest(a_uv);
      v_uv = a_uv;
      gl_Position = project(world(v_pos));
    }`;

  const FS = `#version 300 es
    precision highp float;
    in vec3 v_pos; in vec3 v_nrm; in vec3 v_face; in vec2 v_uv;
    uniform float u_time, u_heat, u_layer, u_part, u_open, u_smile, u_joy, u_blaze, u_squint, u_blush, u_level;
    // u_lid lowers a sleepy eyelid, u_doze closes the eyes into two sleeping curves,
    // u_lod drops the finest flame noise on a slow device.
    uniform float u_lid, u_doze, u_lod;
    uniform vec2 u_look;
    out vec4 o;
    float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float noise(vec2 p) {
      vec2 i = floor(p), f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
    }
    float fbm(vec2 p) {
      float v = 0.55 * noise(p) + 0.3 * noise(p * 2.03 + 7.1);
      return u_lod > 0.5 ? v / 0.85 : v + 0.15 * noise(p * 4.01 + 3.3);
    }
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
        // Sleepy: a lid comes down over the top of the eye.
        eye *= 1.0 - step(0.001, u_lid) * smoothstep(0.0, 0.014, e.y - 0.078 * u_open * (1.0 - 1.5 * u_lid));
        // Delighted: the eyes close into two arches. Asleep: into two curves the other way up.
        float ring = 1.0 - smoothstep(0.012, 0.022, abs(length(e / vec2(1.0, 0.85)) - 0.05));
        float shut = smoothstep(0.25, 0.55, u_squint), doze = smoothstep(0.25, 0.55, u_doze) * (1.0 - shut);
        eye = mix(eye, ring * step(-0.004, e.y), shut);
        eye = mix(eye, ring * step(e.y, -0.012), doze);
        float glint = (1.0 - smoothstep(0.7, 1.1, length((e - vec2(-0.018, 0.03)) / 0.02))) * step(0.6, u_open) * (1.0 - shut) * (1.0 - doze);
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

  // u_mode, around Nyro: 0 sparks rising, 1 a burst thrown out by a jump, 2 hearts,
  // 3 the embers that circle Nyro (one per level), 4 a ring racing over the floor,
  // 5 a golden rain, 6 one soft glowing disc at u_c, 7 the motes of the aura,
  // 8 the z's of sleep. In the room itself: 9 fireflies.
  const SPARK_VS = `#version 300 es
    precision highp float;
    in vec3 a_seed;
    uniform float u_px, u_heat, u_mode, u_age, u_count, u_rad, u_gain;
    uniform vec3 u_c;
    out float v_a; out float v_hot; out vec2 v_q;
    ${COMMON}
    void main() {
      vec3 p, off = vec3(0.0); float size, a;
      float i = float(gl_VertexID);
      v_hot = a_seed.y;
      v_q = vec2(0.0);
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
      } else if (u_mode < 3.5) {
        float ang = u_time * 1.15 + i * TAU / max(u_count, 1.0);
        p = vec3(cos(ang) * 0.82, 0.02 + 0.2 * sin(u_time * 1.7 + i * 2.1), sin(ang) * 0.82);
        size = 15.0 + 4.0 * sin(u_time * 5.0 + i);
        a = 0.95 * smoothstep(0.05, 0.4, u_heat);
      } else if (u_mode < 4.5) {
        float ang = i * TAU / max(u_count, 1.0), far = 0.5 + 2.8 * u_age;
        p = vec3(cos(ang) * far, -0.55, sin(ang) * far);
        size = 9.0 * (1.0 - 0.5 * u_age);
        a = (1.0 - u_age) * step(0.001, u_age);
      } else if (u_mode < 5.5) {
        p = vec3((a_seed.x - 0.5) * 3.4, 2.4 - 3.0 * fract(a_seed.y + u_age * 1.4), (a_seed.z - 0.5) * 1.8);
        size = 4.0 + 5.0 * a_seed.z;
        a = sin(u_age * 3.14159) * (0.6 + 0.4 * sin(u_time * 11.0 + i));
      } else if (u_mode < 6.5) {
        // Four corners of a disc that always faces the camera.
        v_q = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)) * 2.0 - 1.0;
        gl_Position = project(world(place(u_c)));
        gl_Position.xy += v_q * u_rad * lens() * vec2(1.0, u_aspect);
        gl_PointSize = 1.0;
        v_a = u_gain;
        return;
      } else if (u_mode < 7.5) {
        float life = fract(a_seed.x + u_time * (0.11 + 0.08 * a_seed.y));
        float ang = a_seed.z * TAU + u_time * 0.5 + life * 2.0;
        float far = 0.62 + 0.25 * sin(life * 3.14159) + 0.35 * u_age;
        p = vec3(cos(ang) * far, -0.5 + life * 1.5, sin(ang) * far);
        size = 6.0 + 6.0 * a_seed.y;
        a = sin(life * 3.14159) * u_gain;
      } else if (u_mode < 8.5) {
        float life = fract(u_time * 0.28 + i / 3.0);
        p = u_c;
        off = vec3(0.1 + 0.34 * life + 0.04 * sin(life * 9.0), 0.12 + 0.6 * life, 0.0);
        size = 18.0 + 20.0 * life;
        a = sin(life * 3.14159) * u_gain;
      } else {
        vec3 home = vec3((a_seed.x - 0.5) * 4.2, 0.45 + 1.3 * a_seed.y, (a_seed.z - 0.5) * 2.0);
        p = home + 0.35 * vec3(sin(u_time * 0.31 + i * 1.7), 0.5 * sin(u_time * 0.43 + i * 2.9), cos(u_time * 0.27 + i));
        size = 8.0;
        a = u_gain * (0.5 + 0.5 * sin(u_time * 1.9 + i * 4.1));
      }
      gl_Position = project(world(place(p)) + off);
      gl_PointSize = u_px * size;
      v_a = a;
    }`;

  const SPARK_FS = `#version 300 es
    precision highp float;
    in float v_a; in float v_hot; in vec2 v_q; out vec4 o;
    uniform float u_mode;
    uniform vec3 u_tint;
    void main() {
      if (u_mode > 5.5 && u_mode < 6.5) {
        float g = max(1.0 - length(v_q), 0.0);
        float a = v_a * g * g;
        o = vec4(u_tint * a, a * 0.3);
        return;
      }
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
      if (u_mode > 7.5 && u_mode < 8.5) {
        // A letter z: two bars and the stroke between them.
        vec2 z = vec2(q.x, -q.y) * 1.35;
        float bars = step(abs(abs(z.y) - 0.62), 0.17) * step(abs(z.x), 0.72);
        float stroke = step(abs(z.x - z.y * 0.9), 0.24) * step(abs(z.y), 0.62);
        float a = v_a * max(bars, stroke);
        o = vec4(vec3(0.86, 0.9, 1.0) * a, a);
        return;
      }
      float d = length(q);
      float a = v_a * (smoothstep(1.0, 0.2, d) * 0.6 + smoothstep(0.45, 0.0, d));
      vec3 col = mix(vec3(1.0, 0.45, 0.08), vec3(1.0, 0.85, 0.4), v_hot);
      col = mix(col, vec3(1.0, 0.98, 0.85), smoothstep(0.4, 0.0, d) * 0.7);
      if (u_mode > 8.5) col = u_tint;
      o = vec4(col * a, a);
    }`;

  // The room: every piece is one instance of a box or of an ellipsoid. An
  // instance carries its centre, its radii, its colour with a material number
  // (i_col.a), and i_fx: how much it glows, its turn about the upright, and
  // what drives the glow (0 always, 1 the lamps, 2 the fire, 3 today's progress).
  // Cloth and wood do not glow, so they use those two for something else: the
  // first tells one piece from the next, the last says which way the piece runs.
  const NOISE = `
    float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float noise(vec2 p) {
      vec2 i = floor(p), f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
    }`;
  const ROOM_VS = `#version 300 es
    precision highp float;
    in vec3 a_p;
    in vec3 i_c; in vec3 i_r; in vec4 i_col; in vec4 i_fx;
    uniform float u_kind;
    out vec3 v_w; out vec3 v_n; out vec3 v_l; out vec3 v_q; out vec3 v_u; out vec4 v_col; out vec4 v_fx;
    flat out vec3 v_r;
    flat out float v_flick;
    ${COMMON}
    ${NOISE}
    void main() {
      vec3 unit;
      if (u_kind < 0.5) {
        float th = a_p.x * TAU, ph = (a_p.y - 0.5) * 3.14159;
        unit = vec3(cos(ph) * cos(th), sin(ph), cos(ph) * sin(th));
      } else {
        unit = a_p * 2.0 - 1.0;
      }
      float c = cos(i_fx.y), s = sin(i_fx.y);
      vec3 q = i_r * unit, n = unit / i_r;
      // v_l: where on the piece, from -1 to 1 each way. v_q: the same in metres.
      v_l = unit;
      if (u_kind < 0.5 && i_fx.w > 0.0) {
        // A ball pressed towards a box: 1 is the ball, lower is squarer.
        vec3 side = sign(unit), far = abs(unit);
        vec3 e = pow(far, vec3(i_fx.w));
        n = side * pow(far, vec3(2.0 - i_fx.w)) / i_r;
        if (abs(i_col.a - 9.0) < 0.5 && i_fx.x > 0.0) {
          // A pillow: fat in the middle, thin at the seam round its edge, and
          // its four corners pulled out to a pinch.
          e.y = far.y * far.y;
          n.y = side.y * 0.5 * i_fx.w / i_r.y;
          float pinch = 2.0 * far.x * far.z;
          e.xz *= 1.0 + 0.14 * pinch * pinch;
        }
        v_l = side * e;
        q = i_r * v_l;
      }
      v_q = q;
      // The plain ball position and the radii, so a cloth can shape itself per pixel.
      v_u = unit; v_r = i_r;
      v_w = i_c + vec3(c * q.x + s * q.z, q.y, -s * q.x + c * q.z);
      v_n = vec3(c * n.x + s * n.z, n.y, -s * n.x + c * n.z);
      // The fire's flicker is one value for the whole frame.
      v_flick = 0.82 + 0.18 * noise(vec2(u_time * 6.0, 2.0));
      v_col = i_col;
      v_fx = i_fx;
      gl_Position = project(v_w);
    }`;

  // Materials: 0 plain, 1 the floor (planks and the rug), 2 the walls (window,
  // lights, picture), 3 the fireplace, 4 a striped blanket, 5 a lamp shade, 6 the
  // fireball toy, 7 a soft shadow on the floor, 8 the quilted duvet, 9 cotton
  // (sheet, pillows), 10 the knitted throw, 11 the mattress, 12 wood with a grain,
  // 13 a laptop's lid with the chat list painted on its screen.
  // u_mood: how bright the room is, the lamps, the fire, and how golden.
  // u_tuck: how far Nyro is tucked into bed.
  // The hour of the day comes in as light, worked out once per frame in sunlight().
  // Reading a uniform is what costs most where there is no graphics card, so
  // the colours come packed, three to a float (see three() and pack3()):
  // u_mood.x is the light all round and u_mood.w the light from one side, both
  // with Nyro's mood already in them. u_beam is the patch of light the sun or
  // the moon throws through the window: its colour, and the slope of the way
  // back along the light to the wall with the window (see two() and pack2()).
  // For the window itself: u_sky is the sky low and high, and where the sun and
  // the moon stand; u_tod is (the sun's disc, the stars, the string of lights)
  // packed, how much cloud, how far it has drifted, and 1 for the cheaper clouds.
  // One shader for each of the three draws (0 balls, 1 boxes, 2 the shadows), so
  // that a pixel only pays for the materials its own shape can have.
  const ROOM_FS = (shape) => `#version 300 es
    #define SHAPE ${shape}
    precision highp float;
    in vec3 v_w; in vec3 v_n; in vec3 v_l; in vec3 v_q; in vec3 v_u; in vec4 v_col; in vec4 v_fx;
    flat in vec3 v_r;
    flat in float v_flick;
    uniform float u_time, u_level, u_glow, u_tuck;
    uniform vec4 u_mood, u_nyro, u_sky, u_tod;
    uniform vec3 u_eye;
    uniform vec2 u_lamps, u_beam;
    out vec4 o;
    const float TAU = 6.28318530718;
    ${NOISE}
    // Three numbers from 0 to 2 that came as one float, eight bits each.
    vec3 three(float v) {
      vec3 q = floor(v * vec3(1.0, 1.0 / 256.0, 1.0 / 65536.0));
      return (q - 256.0 * vec3(q.yz, 0.0)) / 127.0;
    }
    // Two numbers from -2 to 2 that came as one float, twelve bits each.
    vec2 two(float v) {
      float q = floor(v / 4096.0);
      return vec2(v - 4096.0 * q, q) / 1024.0 - 2.0;
    }
    #if SHAPE == 1
    // A cheaper noise for the clouds: no sine in it.
    float puff(vec2 p) {
      vec2 i = floor(p), f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      vec4 h = fract(52.9829189 * fract(dot(i, vec2(0.06711056, 0.00583715)) + vec4(0.0, 0.06711056, 0.00583715, 0.07294771)));
      return mix(mix(h.x, h.y, f.x), mix(h.z, h.w, f.x), f.y);
    }
    // A soft-edged rectangle: 1 inside, about one pixel of fade at the edge.
    float bar(vec2 p, vec2 c, vec2 h) {
      vec2 d = abs(p - c) - h;
      return 1.0 - smoothstep(0.0, 0.004, max(d.x, d.y));
    }
    #endif
    // Nyro's own flame colours, cold end to hot end.
    vec3 fire(float h) {
      vec3 col = mix(vec3(0.86, 0.1, 0.03), vec3(1.0, 0.42, 0.05), smoothstep(0.0, 0.4, h));
      col = mix(col, vec3(1.0, 0.8, 0.25), smoothstep(0.35, 0.75, h));
      return mix(col, vec3(1.0, 0.97, 0.8), smoothstep(0.78, 1.0, h) * 0.6);
    }
    float reach(vec3 at, vec3 n, float fall) {
      vec3 d = at - v_w;
      float dd = dot(d, d), f = dot(n, d) * inversesqrt(dd) * 0.5 + 0.5;
      return f * f / (1.0 + dd * fall);
    }
    void main() {
    #if SHAPE == 2
      o = vec4(0.0, 0.0, 0.0, v_fx.x * (1.0 - smoothstep(0.2, 1.0, length(v_l.xz))));
    #else
    #if SHAPE == 1
      vec3 n = normalize(cross(dFdx(v_w), dFdy(v_w)));
    #else
      vec3 n = normalize(v_n);
    #endif
      if (dot(n, u_eye - v_w) < 0.0) n = -n;
      int m = int(v_col.a + 0.5);
      vec3 c = v_col.rgb, glow = vec3(0.0);
      float drive = v_fx.z < 0.5 ? 1.0 : v_fx.z < 1.5 ? u_mood.y : v_fx.z < 2.5 ? u_mood.z : u_glow;
      float self = v_fx.x * drive;

      if (m == 12) {
        // Wood: the grain runs the long way of the piece, and its edges are worn light.
        vec3 p = v_fx.z < 0.5 ? v_q : v_fx.z < 1.5 ? v_q.yxz : v_q.zyx;
        float across = p.y + 1.3 * p.z;
        float g = noise(vec2(p.x * 5.0 + v_fx.x * 9.0, across * 60.0));
        c *= 0.84 + 0.22 * g + 0.05 * sin(across * 260.0 + 9.0 * g);
        vec3 gap = (1.0 - abs(v_l)) * abs(v_q) / max(abs(v_l), 0.05);
        float edge = gap.x + gap.y + gap.z - max(gap.x, max(gap.y, gap.z)) - min(gap.x, min(gap.y, gap.z));
        c *= 1.0 + 0.22 * (1.0 - smoothstep(0.0, 0.014, edge));
        self = 0.0;
      }
    #if SHAPE == 1
      else if (m == 1 && n.y > 0.5) {
        // Planks along the room, each row cut at its own places.
        vec2 q = v_w.xz;
        float row = q.y / 0.26, id = floor(row);
        float along = q.x / 1.3 + hash(vec2(id, 7.0)) * 3.0;
        c = mix(vec3(0.33, 0.2, 0.12), vec3(0.5, 0.32, 0.19), hash(vec2(id, floor(along))));
        c *= 0.9 + 0.1 * noise(vec2(q.x * 5.0, q.y * 60.0));
        float seam = min(min(fract(row), 1.0 - fract(row)) * 0.26, min(fract(along), 1.0 - fract(along)) * 1.3);
        c *= mix(0.68, 1.0, smoothstep(0.0, 0.012, seam));
        // The rug: rings around a flame-coloured middle.
        vec2 r = (q - vec2(0.1, 0.25)) / vec2(0.98, 0.62);
        float d = length(r);
        vec3 rug = mix(vec3(0.6, 0.2, 0.19), vec3(0.88, 0.74, 0.55), step(0.5, fract(d * 3.0 - 0.25)));
        rug = mix(rug, vec3(0.95, 0.6, 0.2), step(d, 0.17));
        if (d < 1.0) {
          rug *= 0.9 + 0.1 * noise(q * 70.0);
          c = mix(c, rug, 1.0 - smoothstep(0.97, 1.0, d));
        }
        if (u_level > 3.5) {
          float trim = 1.0 - smoothstep(0.0, 0.03, abs(d - 0.93));
          glow += vec3(1.0, 0.78, 0.3) * trim * 0.35 * (0.6 + 0.4 * sin(u_time * 2.0 + atan(r.y, r.x) * 6.0));
        }
      } else if (m == 2) {
        float back = step(0.5, abs(n.z));
        vec2 q = mix(vec2(v_w.z, v_w.y), v_w.xy, back);
        c = v_col.rgb * (0.94 + 0.06 * step(0.5, fract(q.x / 0.24)));
        // Wood panelling below a rail.
        vec3 panel = vec3(0.3, 0.19, 0.13) * (0.88 + 0.12 * step(0.03, abs(fract(q.x / 0.5) - 0.5)));
        c = mix(c, panel, 1.0 - smoothstep(0.5, 0.51, q.y));
        c = mix(c, vec3(0.2, 0.13, 0.09), 1.0 - smoothstep(0.012, 0.02, abs(q.y - 0.52)));
        if (back > 0.5) {
          // The window: the sky of this hour, with the sun and clouds by day,
          // and stars and a crescent moon by night.
          vec2 w = q - vec2(-0.2, 1.3);
          vec2 bx = abs(w) - vec2(0.46, 0.44);
          float sd = length(max(bx, 0.0)) + min(max(bx.x, bx.y), 0.0);
          if (sd < 0.06) {
            c = vec3(0.42, 0.26, 0.16);
            if (sd < 0.0 && abs(w.x) > 0.014 && abs(w.y) > 0.014) {
              vec3 low = three(u_sky.x), hour = three(u_tod.x);
              vec3 sky = mix(low, three(u_sky.y), smoothstep(-0.44, 0.44, w.y));
              // The sun: a disc, and its glow in the colour of the sky low down.
              vec2 to = w - two(u_sky.z);
              float far = dot(to, to);
              sky += mix(low, vec3(1.0, 0.93, 0.74), 0.6) * ((clamp((0.0036 - far) * 900.0, 0.0, 1.0) + 0.75 / (1.0 + 80.0 * far)) * hour.x);
              if (u_tod.y > 0.0) {
                // A few clouds, drifting, lit from the sky.
                vec2 cp = vec2(w.x * 2.3 + u_tod.z, w.y * 5.6);
                float cl = puff(cp);
                if (u_tod.w < 0.5) cl = 0.68 * cl + 0.32 * puff(cp * 2.7 + 4.0);
                sky = mix(sky, mix(low, vec3(1.0), 0.62) * (0.62 + 0.5 * cl), 0.9 * u_tod.y * smoothstep(0.5, 0.74, cl));
              }
              if (hour.y > 0.0) {
                vec2 cell = floor(w * 24.0);
                float star = step(0.9, hash(cell)) * (1.0 - smoothstep(0.08, 0.2, length(fract(w * 24.0) - 0.5)));
                sky += vec3(0.9, 0.92, 1.0) * star * (0.55 + 0.45 * sin(u_time * 2.0 + hash(cell + 3.0) * 40.0)) * hour.y;
                if (u_level > 3.5) {
                  float band = noise(vec2(w.x * 4.0 + u_time * 0.2, u_time * 0.1));
                  sky += vec3(0.15, 0.7, 0.5) * 0.5 * smoothstep(0.25, 0.0, abs(w.y + 0.1 - 0.3 * (band - 0.5))) * hour.y * hour.y;
                }
              }
              vec2 mo = w - two(u_sky.w);
              float moon = (1.0 - smoothstep(0.1, 0.11, length(mo))) * smoothstep(0.085, 0.1, length(mo - vec2(0.05, 0.035)));
              sky += (vec3(1.0, 0.96, 0.8) * moon + vec3(0.5, 0.55, 0.8) * 0.3 * exp(-length(mo) * 8.0)) * (0.35 + 0.65 * hour.y);
              c = vec3(0.0);
              glow += sky;
            }
          }
          if (u_level > 0.5) {
            // A string of lights, from the first level up.
            float sag = 1.96 + 0.045 * cos(q.x * TAU / 1.1);
            c = mix(c, vec3(0.1), 0.7 * (1.0 - smoothstep(0.004, 0.009, abs(q.y - sag - 0.025))));
            float id = floor(q.x / 0.22);
            vec2 b = vec2((fract(q.x / 0.22) - 0.5) * 0.22, q.y - sag);
            float bulb = 1.0 - smoothstep(0.018, 0.03, length(b));
            float on = (0.55 + 0.45 * sin(u_time * 1.6 + id * 2.4)) * (0.3 + 0.7 * u_mood.y) * three(u_tod.x).z;
            vec3 tint = fire(0.3 + 0.55 * hash(vec2(id, 1.0)));
            c = mix(c, tint * 0.4, bulb);
            glow += tint * on * (bulb + 0.25 * exp(-length(b) * 28.0));
          }
          if (u_level > 2.5) {
            // A portrait of a flame, from the fourth level up.
            vec2 pc = q - vec2(0.56, 1.36);
            vec2 pb = abs(pc) - vec2(0.14, 0.18);
            float ps = max(pb.x, pb.y);
            if (ps < 0.028) {
              c = vec3(0.72, 0.52, 0.2);
              if (ps < 0.0) {
                c = vec3(0.15, 0.12, 0.22);
                float body = length(vec2(pc.x * (1.0 + 9.0 * smoothstep(-0.06, 0.16, pc.y)), pc.y + 0.04));
                c = mix(c, vec3(1.0, 0.56, 0.08), 1.0 - smoothstep(0.075, 0.085, body));
                c = mix(c, vec3(1.0, 0.9, 0.5), 1.0 - smoothstep(0.03, 0.04, length(pc + vec2(0.0, 0.06))));
              }
            }
          }
        }
      } else if (m == 3) {
        // Bricks, and on the front the arch with the fire in it.
        float front = step(0.5, n.z);
        vec2 q = mix(vec2(v_w.z, v_w.y), vec2(v_w.x - 1.35, v_w.y), max(front, step(0.5, -n.z)));
        float row = floor(q.y / 0.09);
        vec2 bq = vec2(q.x / 0.2 + 0.5 * mod(row, 2.0), q.y / 0.09);
        vec2 bf = fract(bq);
        float mortar = min(min(bf.x, 1.0 - bf.x) * 2.2, min(bf.y, 1.0 - bf.y));
        c = mix(vec3(0.3, 0.27, 0.27), v_col.rgb * (0.82 + 0.36 * hash(floor(bq))), smoothstep(0.03, 0.1, mortar));
        vec2 a = vec2(abs(q.x), q.y);
        float arch = a.y < 0.36 ? a.x - 0.3 : length(vec2(a.x, a.y - 0.36)) - 0.3;
        if (front > 0.5 && arch < 0.035 && q.y < 0.75) {
          c = vec3(0.22, 0.2, 0.22);
          if (arch < 0.0) {
            float lit = u_mood.z;
            c = vec3(0.05, 0.035, 0.04);
            glow += vec3(1.0, 0.36, 0.08) * 0.22 * lit * (1.0 - q.y / 0.66);
            float f = 0.6 * noise(vec2(q.x * 9.0, q.y * 7.0 - u_time * 2.6)) + 0.4 * noise(vec2(q.x * 17.0 + 3.0, q.y * 13.0 - u_time * 4.0));
            float top = (0.14 + 0.36 * min(lit, 1.3)) * (1.0 - a.x * a.x / 0.075);
            float y = q.y - 0.05;
            float flame = smoothstep(0.0, 0.1, top * (0.5 + f) - y) * step(0.0, y);
            float h = clamp(1.0 - y / max(top, 0.01) + (f - 0.5) * 0.7, 0.0, 1.0);
            glow += fire(h) * flame * (0.3 + 0.8 * lit);
            float logs = 1.0 - smoothstep(0.85, 1.0, length(vec2(q.x / 0.21, (q.y - 0.04) / 0.045)));
            c = mix(c, vec3(0.16, 0.09, 0.05), logs);
            glow += vec3(1.0, 0.3, 0.05) * logs * 0.3 * lit * (0.5 + 0.5 * noise(vec2(q.x * 30.0, u_time * 3.0)));
          }
        }
      } else if (m == 13) {
        // A laptop's lid. On the front, inside a bezel, the chat list: the flame
        // logo, a list of chats on the left and a conversation on the right.
        if (v_l.z > 0.99) {
          vec2 uv = v_l.xy * vec2(0.21, 0.147);
          vec2 rim = vec2(0.21, 0.147) - abs(uv);
          if (min(rim.x, rim.y) > 0.012) {
            vec3 scr = mix(vec3(0.06, 0.07, 0.11), vec3(0.1, 0.11, 0.17), step(0.1, uv.y));
            vec2 pc = (uv - vec2(-0.17, 0.118)) * 6.0;
            float body = length(vec2(pc.x * (1.0 + 9.0 * smoothstep(-0.06, 0.16, pc.y)), pc.y + 0.04));
            scr = mix(scr, vec3(1.0, 0.56, 0.08), 1.0 - smoothstep(0.075, 0.085, body));
            scr = mix(scr, vec3(1.0, 0.9, 0.5), 1.0 - smoothstep(0.03, 0.04, length(pc + vec2(0.0, 0.06))));
            if (uv.x < -0.06 && uv.y < 0.1) {
              for (int i = 0; i < 3; i++) {
                float y = 0.06 - 0.05 * float(i);
                if (i == 0) scr = mix(scr, vec3(0.13, 0.15, 0.24), bar(uv, vec2(-0.125, y), vec2(0.065, 0.022)));
                scr = mix(scr, vec3(0.45, 0.48, 0.58), 1.0 - smoothstep(0.011, 0.014, length(uv - vec2(-0.165, y))));
                scr = mix(scr, vec3(0.45, 0.48, 0.58), bar(uv, vec2(-0.115, y), vec2(0.03, 0.004)));
                scr = mix(scr, vec3(1.0, 0.55, 0.12), 1.0 - smoothstep(0.005, 0.007, length(uv - vec2(-0.07, y))));
              }
            } else if (uv.x >= -0.06 && uv.y < 0.1) {
              scr = mix(scr, vec3(0.2, 0.22, 0.3), bar(uv, vec2(0.03, 0.05), vec2(0.05, 0.014)));
              scr = mix(scr, vec3(0.95, 0.5, 0.15) * 0.8, bar(uv, vec2(0.11, 0.0), vec2(0.06, 0.014)));
              scr = mix(scr, vec3(0.12, 0.13, 0.2), bar(uv, vec2(0.065, -0.1), vec2(0.11, 0.01)));
            }
            c = scr;
            self = 1.0;
            glow += scr * 0.35;
          }
        }
      }
    #else
      else if (m == 4) {
        c *= 0.82 + 0.3 * step(0.5, fract(v_l.x * 2.2 + v_l.z * 2.2 + 0.25));
      } else if (m == 5) {
        float on = v_w.x < 0.0 ? u_lamps.x : u_lamps.y;
        c *= (0.22 + 1.0 * on) * (0.8 + 0.2 * (1.0 - v_l.y));
        self = 1.0;
      } else if (m == 6) {
        c = fire(0.4 + 0.55 * noise(v_l.xy * 3.0 + u_time * 1.5)) * (0.45 + 0.55 * u_glow);
        self = 1.0;
      } else if (m >= 8) {
        // Bedding. Every pattern is laid out on the piece's own shape, so it
        // stays put while the duvet rises: along the piece, and across it (or
        // down it, for a piece that hangs).
        // The position on the piece is worked out again for every pixel from the
        // plain ball, so the paint is not tied to the coarse mesh (no steps).
        vec3 L = v_l, Q = v_q;
        if (m == 9 && v_fx.x > 0.0) {
          vec3 u = normalize(v_u), side = sign(u), far = abs(u);
          vec3 sh = vec3(pow(far.xz, vec2(v_fx.w)), far.y * far.y).xzy;
          float pinch = 2.0 * far.x * far.z;
          sh.xz *= 1.0 + 0.14 * pinch * pinch;
          L = side * sh;
          Q = v_r * L;
          // The normal too, so the seam is a soft crease and not a row of steps.
          vec3 nn = vec3(side.xz * pow(far.xz, vec2(2.0 - v_fx.w)) / v_r.xz, clamp(u.y * 8.0, -1.0, 1.0) * 0.5 * v_fx.w / v_r.y).xzy;
          float cy = cos(v_fx.y), sy = sin(v_fx.y);
          n = normalize(vec3(cy * nn.x + sy * nn.z, nn.y, -sy * nn.x + cy * nn.z));
          if (dot(n, u_eye - v_w) < 0.0) n = -n;
        }
        float hang = step(0.5, v_fx.z);
        vec2 q = mix(Q.xz, vec2(Q.x, v_fx.x - Q.y), hang);
        vec2 e = mix(L.xz, vec2(L.x, -L.y), hang);
        // A lobe of the duvet widens as it rises, and its pattern widens with it.
        if (m == 8) q.x = e.x * 0.1;
        float fine = fwidth(q.x) + fwidth(q.y);
        float close = 1.0 - smoothstep(0.012, 0.03, fine);
        // Two taps for every cloth: slow wrinkles, and the grain of the weave.
        // (On a sheet or mattress the noise runs through all three directions, so
        // a vertical side does not smear it into streaks.)
        vec2 nq = (m == 9 || m == 11) ? vec2(Q.x + Q.z, Q.y * 1.5 + 0.7 * (Q.z - Q.x)) : q;
        float wr = noise(nq * vec2(8.0, 5.0) + v_fx.x * 17.0);
        float grain = noise(nq * vec2(170.0, 120.0));
        // fold: the broad folds, from -1 in a hollow to 1 on a ridge. puff: how
        // far the cloth stands off its piece, in metres. ao: how shut in it is.
        float fold = wr - 0.5, puff = 0.0, ao = 1.0;
        // Where Nyro's weight rests the cloth is pulled into ridges that run out from it.
        vec2 from = v_w.xz - u_nyro.xz + vec2(0.08, 0.0);
        float away = length(from);
        float pull = sin(atan(from.y, from.x) * 9.0 + 5.0 * wr) * smoothstep(0.12, 0.3, away) * (1.0 - smoothstep(0.45, 0.8, away)) * u_tuck;
        // Hanging, cloth falls in pleats that open towards its hem.
        fold += hang * (m == 8 ? 1.6 : 1.0) * smoothstep(-0.7, 0.8, e.y) * sin(q.x * 56.0 + 4.0 * wr + v_fx.x * 90.0);
        if (m == 8) {
          // Quilted in long lobes. Stitched across, each lobe is a row of puffs.
          float t = abs(fract(q.y / 0.21) - 0.5) * 2.0, edge = abs(e.x);
          float seam = (1.0 - t) * 0.105;
          puff = 0.02 * (1.0 - t * t * t);
          fold += 0.8 * pull;
          ao *= mix(0.55, 1.0, smoothstep(0.0, 0.05, seam)) * (1.0 - 0.45 * smoothstep(0.45, 1.0, edge));
          // The cloth gathers into small puckers along every seam.
          c *= 1.0 + 0.07 * close * (sin(q.x * 140.0 + 6.0 * wr) * t * t * t + sin(q.y * 140.0 + 6.0 * wr) * edge * edge * edge);
          // The thread, in short stitches.
          float line = 1.0 - smoothstep(0.003, max(0.007, fine * 0.7), seam);
          c = mix(c, v_col.rgb * 0.45, 0.5 * line * mix(1.0, step(0.35, fract(q.x * 40.0)), 0.6 * close));
          // The hem of a hanging lobe is rolled over a line of piping.
          float hem = hang * smoothstep(0.7, 0.76, e.y);
          puff += 0.008 * hem;
          c = mix(c, v_col.rgb * 1.1 + 0.03, 0.7 * hang * (1.0 - smoothstep(0.02, 0.06, abs(e.y - 0.78))));
          c *= (1.0 - 0.1 * hem) * (0.96 + 0.08 * grain);
        } else if (m == 9) {
          c *= 0.95 + 0.07 * grain;
          if (v_fx.x > 0.0) {
            // A pillow: creases run in from its pinched corners, the edge is
            // gathered into a piped seam, and Nyro's head leaves a dent.
            float rim = abs(L.y), pipe = abs(Q.y), pw = max(fwidth(Q.y), 0.0015);
            fold += 0.6 * sin((sqrt(e.x * e.x + 0.02) - sqrt(e.y * e.y + 0.02)) * 16.0 + 5.0 * wr) * smoothstep(0.1, 0.6, abs(e.x * e.y));
                        vec2 d = (e - vec2(0.2, -0.3)) / vec2(0.6, 0.55);
            float dent = exp(-2.5 * dot(d, d)) * u_tuck * step(0.9, v_fx.x) * step(0.0, L.y);
            puff -= 0.024 * dent;
            ao *= (1.0 - 0.25 * dent) * mix(0.74, 1.0, smoothstep(0.0, 0.45, rim));
            c *= 1.0 + 0.1 * (1.0 - smoothstep(0.004, 0.009 + pw, pipe)) - 0.1 * smoothstep(0.006, 0.012 + pw, pipe) * (1.0 - smoothstep(0.012, 0.04, pipe));
          } else {
            // The sheet: pulled tight over the mattress with a gathered hem down
            // its sides, in the shade of the pillows, the duvet's edge and Nyro.
            float side = 1.0 - smoothstep(0.2, 0.7, n.y);
            fold += (1.0 - side) * (0.6 * pull + 0.3 * (wr - 0.5)) + side * 0.5 * (wr - 0.5);
            c *= 1.0 - 0.16 * side * smoothstep(-0.2, -0.6, L.y);
            vec2 w = v_w.xz;
            float under = max(1.0 - length((w - vec2(-1.72, -0.6)) / vec2(0.34, 0.4)), 1.0 - length((w - vec2(-1.7, -0.58)) / vec2(0.24, 0.3)));
            under = max(under, u_tuck * (1.0 - length(from / vec2(0.42, 0.36))));
            ao *= (1.0 - 0.4 * smoothstep(0.0, 0.4, under)) * (1.0 - 0.35 * smoothstep(-1.5, -1.4, w.x));
          }
        } else if (m == 10) {
          // Knitted: broad bands of colour, and ribs that zigzag along them.
          c = mix(c, vec3(0.93, 0.87, 0.74), step(0.72, fract(q.y * 3.1 + 0.2)));
          float rib = abs(fract(q.x * 26.0 + abs(fract(q.y * 26.0) - 0.5)) - 0.5) * 2.0;
          c *= mix(1.0, 0.74 + 0.26 * smoothstep(0.1, 0.7, rib), 1.0 - smoothstep(0.02, 0.05, fine));
          ao *= 1.0 - 0.3 * smoothstep(0.6, 1.0, abs(e.x));
        } else {
          // The mattress: a line of piping near the top and the bottom of its
          // side, tufted between them, in the shade of the sheet's edge.
          float y = L.y;
          c *= 0.95 + 0.07 * grain;
          vec2 tuft = vec2((fract((Q.x + Q.z) * 9.0) - 0.5) / 9.0, (y + 0.15) * v_r.y);
          c *= 1.0 - 0.14 * (1.0 - smoothstep(0.004, 0.009, length(tuft))) * step(abs(y + 0.15), 0.3);
          c = mix(c, v_col.rgb * 0.7, 1.0 - smoothstep(0.03, 0.08, abs(abs(y + 0.15) - 0.35)));
          ao *= (1.0 - 0.3 * smoothstep(-1.5, -1.4, v_w.x)) * mix(0.7, 1.0, smoothstep(0.45, 0.1, y));
        }
        // The shape of the cloth turns the light, and its hollows are in shade.
        // (Seen edge on, the shape is left alone: there it would only break up.)
        float h = (puff + 0.012 * fold) * (m == 9 ? smoothstep(0.35, 0.8, dot(n, normalize(u_eye - v_w))) : smoothstep(0.1, 0.45, dot(n, normalize(u_eye - v_w))));
        vec3 px = dFdx(v_w), py = dFdy(v_w);
        vec3 r1 = cross(py, n), r2 = cross(n, px);
        float det = dot(px, r1);
        n = normalize((abs(det) + 1e-9) * n - sign(det) * (dFdx(h) * r1 + dFdy(h) * r2));
        c *= ao * (1.0 + 0.2 * clamp(fold, -1.0, 1.0)) * mix(0.58, 1.0, smoothstep(-0.35, 0.75, n.y)) * (m == 9 ? 0.8 + 0.1 * max(dot(n, vec3(0.42, 0.8, 0.42)), 0.0) : 0.84 + 0.3 * max(dot(n, vec3(0.42, 0.8, 0.42)), 0.0));
        self = 0.0;
      }
    #endif

      // Light: the hour's light all round and from one side (by night that is the
      // golden light once Nyro is up), the sun or the moon through the window,
      // the fire, the two lamps, and Nyro's own glow.
      vec3 light = three(u_mood.x) * (0.7 + 0.3 * n.y);
      light += three(u_mood.w) * (dot(n, normalize(vec3(0.2, 0.8, 0.55))) * 0.5 + 0.5);
      // Back along the sun's light to the wall with the window in it: the shape
      // of the window, with its two bars, lies on whatever faces up.
      vec2 pane = abs(v_w.xy + two(u_beam.y) * (v_w.z + 1.25) + vec2(0.2, -1.3));
      pane = clamp(min((vec2(0.47, 0.45) - pane) * 14.0, pane * 30.0 - 0.3), 0.0, 1.0);
      light += three(u_beam.x) * (pane.x * pane.y * max(n.y, 0.0));
      light += vec3(1.0, 0.5, 0.2) * 1.5 * u_mood.z * v_flick * reach(vec3(1.35, 0.4, -0.5), n, 0.6);
      light += vec3(1.0, 0.76, 0.45) * (u_lamps.x * reach(vec3(-1.95, 0.98, 0.5), n, 1.0) + u_lamps.y * reach(vec3(2.0, 0.98, -0.15), n, 1.0));
      light += vec3(1.0, 0.55, 0.18) * u_nyro.w * reach(u_nyro.xyz, n, 2.4);
      o = vec4(mix(c * light, c, clamp(self, 0.0, 1.0)) + glow, 1.0);
    #endif
    }`;

  const clamp01 = (v) => Math.min(1, Math.max(0, v));
  const within = (v, limit) => Math.max(-limit, Math.min(limit, v));
  const mix = (a, b, k) => a + (b - a) * k;
  const ease = (u) => u * u * (3 - 2 * u);
  const TAU = Math.PI * 2;
  // The shortest way round from one heading to another.
  const around = (a) => a - TAU * Math.round(a / TAU);
  const FOOT = [0.13, 0.07, 0.16], ARM = [0.1, 0.075, 0.08];
  const HOP_SECONDS = 0.8, SPARKS = 72, BURST = 40, HEARTS = 9;

  // Alone, the camera is where it always was. In the room it stands further
  // back with a longer lens and looks down a little, so the floor reads.
  const SOLO = { view: [4, 0, 0], lens: [3.2, 0.72], scale: 1 };
  const HOME = { view: [8, 0.3, 0.7], lens: [5.7, 1.68], scale: 0.6 };
  const SIZE = HOME.scale, GIRTH = 0.24;
  const BOUNDS = { x: 2.0, back: -0.85, front: 1.1 };
  // In bed: where the feet go, how far Nyro leans over (nearly flat, head left), and how far it is lifted so its head rests on the pillows.
  const BED = { x: -1.36, y: 0.46, z: -0.58, side: [-0.42, -0.5], lie: 1.58, raise: 0.4 };
  // The duvet's lobes, lying flat and then as the mound over Nyro: [where along the bed, half the width],
  // twice, then how much thicker. After them the height of the middle, half the thickness, and how square.
  const QUILT = {
    lobes: [[-1.345, 0.052, -1.4, 0.06, 0.17], [-1.25, 0.095, -1.315, 0.15, 0.25], [-1.135, 0.095, -1.21, 0.14, 0.2], [-1.02, 0.095, -1.07, 0.095, 0.015]],
    y: 0.435, r: 0.05, round: [0.75, 0.9],
  };
  // The upper pillow, under Nyro's head: the top of the pillow below it, half its thickness plump, and pressed down under the head.
  const PILLOW = [0.5, 0.075, 0.05];
  const START = [0.1, 0.35], TOY_HOME = [0.55, 0.66, -0.4], LAMP = [1.0, 0.8, 0.5];
  // What can be clicked: where it is, how wide the click may land, where Nyro stands for it.
  const SPOTS = {
    bowl: { at: [-0.6, 0.07, 0.9], r: 0.2, stand: [-0.6, 0.58] },
    cushion: { at: [0.9, 0.08, 0.72], r: 0.27, stand: [0.42, 0.72] },
    lampL: { at: [-1.95, 0.92, 0.5], r: 0.22, stand: [-1.5, 0.62] },
    lampR: { at: [2.0, 0.92, -0.15], r: 0.22, stand: [1.55, 0.05] },
    plant: { at: [1.9, 0.36, 0.8], r: 0.3, stand: [1.42, 0.8] },
    shelf: { at: [-1.45, 1.38, -1.1], r: 0.42, stand: [-0.42, -0.3] },
    bed: { at: [-1.4, 0.42, -0.6], r: 0.6, stand: BED.side },
    fire: { at: [1.35, 0.42, -0.9], r: 0.55, stand: [1.3, -0.3] },
    window: { at: [-0.2, 1.3, -1.25], r: 0.5, stand: [-0.2, -0.7] },
  };
  // The sign-in room has a lamp, a window and the laptop to visit.
  const LOGIN_SPOTS = { lampR: SPOTS.lampR, window: SPOTS.window, laptop: { at: [-1.35, 0.93, -1.06], r: 0.3, stand: [-1.35, -0.3] } };
  const RANK = { idle: 0, auto: 1, interact: 2, celebrate: 3, wake: 4, sleep: 5 };
  // What a pose is made of, and where each part rests. A state asks for other
  // values frame by frame; the pose moves towards them at the rates below.
  const REST = {
    open: 1, lid: 0, doze: 0, smile: 0, joy: 0, squint: 0, blush: 0, squash: 1, roll: 0, pitch: 0, peek: 0,
    armL: 0, armR: 0, armOut: 0, wave: 0, cheer: 0, sit: 0, lift: 0, energy: 1, sway: 1, gaze: 1, tuck: 0, dim: 0, perch: 0,
  };
  const RATE = { dim: 1.1, energy: 2, tuck: 3, lift: 9 };
  // A slow device steps down: pixel ratio cap, flame shells, particle counts.
  const TIERS = [
    { dpr: 2, shells: [3, 2, 1], part: 1, flies: 12, motes: 16 },
    { dpr: 1.5, shells: [3, 2, 1], part: 0.5, flies: 6, motes: 8 },
    { dpr: 1, shells: [3, 1], part: 0.5, flies: 0, motes: 0 },
  ];
  const STALE_MS = 10 * 60 * 1000;

  // The room through the day. One row per hour that has a look of its own; the
  // hours between are blended. After the hour, a row holds what TOD names: the
  // sky high and low in the window, the light from one side (its colour, how
  // strong, and how much of it is left while Nyro sleeps), the light all round
  // asleep and awake, how far the lamps and the fire are up, the stars, the
  // string of lights, the clouds, how far it is day (an unlit lamp shade then shows its cloth), the patch
  // of light through the window and its colour, Nyro's glow on the room, and
  // the fireflies.
  // The row for midnight is the room as it was before it knew the hour.
  const TOD = { high: 0, low: 3, key: 6, gain: 9, asleep: 10, dusk: 11, lit: 14, lamps: 17, fire: 18, stars: 19, string: 20, clouds: 21, day: 22, patch: 23, beam: 24, glow: 27, flies: 28, size: 29 };
  const NIGHT = [0.04, 0.05, 0.16, 0.13, 0.15, 0.36, 1, 0.92, 0.78, 0.5, 0, 0.27, 0.31, 0.52, 0.6, 0.5, 0.42, 1, 1, 1, 1, 0, 0, 0.3, 0.5, 0.62, 1, 1, 1];
  const HOURS = [
    [0, ...NIGHT],
    [4.3, ...NIGHT],
    [5.5, 0.3, 0.3, 0.55, 1, 0.55, 0.35, 1, 0.74, 0.66, 0.55, 0.45, 0.5, 0.43, 0.56, 0.74, 0.6, 0.56, 0.6, 0.8, 0.15, 0.7, 0.5, 0.4, 1, 1, 0.62, 0.42, 0.9, 0.4],
    [9, 0.45, 0.65, 0.95, 0.8, 0.88, 1, 1, 0.95, 0.85, 0.6, 0.6, 1.2, 1.24, 1.36, 0.72, 0.69, 0.66, 0.12, 0.5, 0, 0.3, 0.9, 1, 2, 1, 0.93, 0.78, 0.6, 0],
    [13, 0.35, 0.6, 0.95, 0.75, 0.88, 1, 1, 0.97, 0.9, 0.62, 0.6, 1.24, 1.28, 1.36, 0.74, 0.72, 0.7, 0.08, 0.4, 0, 0.25, 1, 1, 2.2, 1, 0.96, 0.85, 0.55, 0],
    [17, 0.4, 0.58, 0.88, 0.95, 0.85, 0.7, 1, 0.84, 0.6, 0.58, 0.6, 1.2, 1.1, 1.04, 0.74, 0.66, 0.57, 0.2, 0.55, 0, 0.35, 0.8, 1, 2, 1, 0.8, 0.55, 0.7, 0],
    [19, 0.25, 0.2, 0.45, 1, 0.4, 0.2, 1, 0.6, 0.35, 0.5, 0.4, 0.5, 0.39, 0.5, 0.76, 0.56, 0.5, 0.7, 0.85, 0.1, 0.8, 0.6, 0.4, 1.2, 1, 0.5, 0.25, 0.95, 0.7],
    [21, 0.1, 0.12, 0.3, 0.35, 0.25, 0.4, 1, 0.9, 0.76, 0.5, 0.05, 0.3, 0.31, 0.5, 0.6, 0.5, 0.44, 1, 1, 0.7, 1, 0.15, 0, 0.3, 0.5, 0.62, 1, 1, 1],
    [22.5, ...NIGHT],
  ];
  const PHASES = [[4.5, "sunrise"], [7.25, "morning"], [11, "day"], [15, "afternoon"], [18, "sunset"], [20, "evening"], [22.5, "night"]];
  // An hour from "HH:MM" (or "HH"), or -1.
  function hourOf(text) {
    const m = /^(\d{1,2})(?::(\d{2}))?$/.exec(String(text || "").trim());
    const hour = m ? Number(m[1]) + Number(m[2] || 0) / 60 : -1;
    return m && Number(m[1]) <= 24 && Number(m[2] || 0) < 60 ? hour % 24 : -1;
  }
  function clockHour() {
    const d = new Date();
    return d.getHours() + d.getMinutes() / 60 + d.getSeconds() / 3600;
  }
  // Three numbers from 0 to 2 as one float, eight bits each, and two from -2 to
  // 2, twelve bits each: three() and two() in the room's shader take them apart.
  const bits = (v, top) => Math.round(Math.min(top, Math.max(0, v)));
  const pack3 = (a, b, c) => bits(a * 127, 255) + 256 * bits(b * 127, 255) + 65536 * bits(c * 127, 255);
  const pack2 = (a, b) => bits((a + 2) * 1024, 4095) + 4096 * bits((b + 2) * 1024, 4095);
  const phaseOf = (hour) => {
    let name = "night";
    for (const [from, phase] of PHASES) if (hour >= from) name = phase;
    return name;
  };
  // Fills sky.v for sky.hour from the rows on either side of it, then places
  // the sun and the moon: each on an arc across the window, and as the way the
  // light comes into the room.
  function daylight(sky) {
    const hour = sky.hour, v = sky.v;
    let i = HOURS.length - 1;
    while (i > 0 && HOURS[i][0] > hour) i--;
    const a = HOURS[i], b = HOURS[(i + 1) % HOURS.length];
    const u = ease(clamp01((hour - a[0]) / ((b[0] - a[0] + 24) % 24 || 24)));
    for (let j = 0; j < TOD.size; j++) v[j] = mix(a[j + 1], b[j + 1], u);
    // The sun is up from half past five to about twenty past seven in the evening,
    // the moon from seven in the evening to five, highest at midnight.
    // (Down, the moon goes back under the window to where it rises.)
    const day = (hour - 5.5) / 13.8 * Math.PI, gone = Math.max((hour + 5) % 24 / 10 - 1, 0), night = gone ? Math.PI : (hour + 5) % 24 / 10 * Math.PI;
    const sun = Math.sin(day), moon = Math.sin(night);
    sky.shine = clamp01(1 + 5 * sun);
    // Where they stand in the window, the sky low and high, and what else the window shows.
    sky.window[0] = pack3(v[TOD.low], v[TOD.low + 1], v[TOD.low + 2]);
    sky.window[1] = pack3(v[TOD.high], v[TOD.high + 1], v[TOD.high + 2]);
    sky.window[2] = pack2(-0.36 * Math.cos(day), -0.5 + 0.8 * sun);
    sky.window[3] = pack2(0.2 - 0.45 * Math.cos(night) - 0.9 * gone / 1.4, -0.55 + 0.75 * moon - 2 * gone * (1.4 - gone));
    sky.tod[0] = pack3(sky.shine, v[TOD.stars], v[TOD.string]);
    sky.tod[1] = v[TOD.clouds];
    const up = sun > 0;
    const x = up ? -0.6 * Math.cos(day) : -0.25 - 0.5 * Math.cos(night), y = up ? 0.12 + 0.95 * sun : 0.1 + 0.8 * Math.max(moon, 0), z = -0.75;
    // The slope of the way from a point in the room back along the light to the wall with the window.
    sky.beam[1] = pack2(-x / z, -y / z);
    // How strong the patch is on a level surface. It fades out as the sun goes down, before the moon's fades in.
    sky.patch = v[TOD.patch] * ease(clamp01(up ? sun / 0.15 : Math.min(moon / 0.3, -sun / 0.15))) * y / Math.hypot(x, y, z);
    const phase = phaseOf(hour);
    if (phase !== sky.phase) { sky.phase = phase; sky.host.dataset.todPhase = phase; }
  }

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

  // The pieces of the room for this level, as instances, and what blocks the way.
  function furnish(level, variant = "") {
    const boxes = [], balls = [], shades = [], blocks = [], lamps = [];
    const piece = (list) => (c, r, col, o = {}) => {
      const it = [...c, ...r, ...col, o.mat || 0, o.glow || 0, o.yaw || 0, o.drive || 0, o.round || 0];
      list.push(it);
      return it;
    };
    const box = piece(boxes), ball = piece(balls);
    const shade = (x, z, rx, rz, dark) => piece(shades)([x, 0.004, z], [rx, 0.004, rz], [0, 0, 0], { mat: 7, glow: dark });
    const wood = [0.46, 0.28, 0.16], dark = [0.3, 0.19, 0.12], wall = [0.33, 0.25, 0.38];

    box([0, -0.1, 2.3], [9, 0.1, 3.7], wood, { mat: 1 });
    box([0, 3, -1.4], [9, 3, 0.15], wall, { mat: 2 });
    box([-5.55, 3, 2.3], [3, 3, 3.7], wall, { mat: 2 });
    box([5.55, 3, 2.3], [3, 3, 3.7], wall, { mat: 2 });
    if (variant === "login") return lounge({ box, ball, shade, boxes, balls, shades, blocks, lamps });

    // The bed, in the back on the left: the head to the left, the foot to the right.
    // The frame stands on four rounded posts, with a rail down each side.
    const timber = (list, c, r, col, seed, runs, round) => list(c, r, col, { mat: 12, glow: seed, drive: runs, round });
    for (const z of [-1.03, -0.17]) {
      timber(ball, [-2.06, 0.43, z], [0.047, 0.43, 0.047], wood, 0.1 - z, 1, 0.3);
      timber(ball, [-2.06, 0.885, z], [0.052, 0.045, 0.052], wood, 0.5, 1, 0.8);
      timber(ball, [-0.76, 0.25, z], [0.047, 0.25, 0.047], wood, 0.7 - z, 1, 0.3);
      timber(box, [-1.41, 0.16, z], [0.61, 0.065, 0.03], wood, 0.3 - z, 0, 0);
    }
    box([-1.41, 0.17, -0.6], [0.61, 0.025, 0.4], dark);
    timber(ball, [-2.07, 0.47, -0.6], [0.028, 0.29, 0.4], dark, 0.2, 2, 0.25);
    timber(ball, [-2.07, 0.79, -0.6], [0.042, 0.038, 0.45], wood, 0.6, 2, 0.4);
    timber(ball, [-0.76, 0.26, -0.6], [0.028, 0.16, 0.4], dark, 0.9, 2, 0.25);
    timber(ball, [-0.76, 0.45, -0.6], [0.042, 0.033, 0.45], wood, 0.4, 2, 0.4);
    // The bedding, from the top layer down. On a piece of cloth "glow" tells it
    // from the next piece (and on one that hangs, where its pattern starts), and
    // "drive" 1 marks a piece that hangs.
    const sheet = [0.9, 0.87, 0.8], teal = [0.3, 0.6, 0.64], cream = [0.93, 0.9, 0.82], ochre = [0.86, 0.56, 0.24];
    // A throw across the foot, hanging lower than the duvet.
    ball([-0.905, 0.484, -0.6], [0.08, 0.024, 0.455], ochre, { mat: 10, round: 0.5 });
    ball([-0.905, 0.28, -0.134], [0.08, 0.18, 0.03], ochre, { mat: 10, round: 0.5, glow: 0.635, drive: 1 });
    // The duvet: long lobes across the bed, the first one its turned-back edge.
    // They rise into a mound when Nyro is tucked in. Each one hangs on down the
    // open side as a pleat, and none reaches the footboard.
    const duvet = QUILT.lobes.map(([x, rx], i) => {
      const col = i ? teal : cream, hangs = [0.3 + 0.006 * (i % 2), 0.16 - 0.005 * (i % 3)];
      ball([x, hangs[0], -0.152 + 0.008 * (i % 2)], [rx * 1.05, hangs[1], 0.036], col, { mat: 8, round: 0.7, yaw: 0.08 * (i % 2) - 0.04, glow: 0.03 + 0.01 * i, drive: 1 });
      return ball([x, QUILT.y, -0.59], [rx, QUILT.r, 0.42], col, { mat: 8, round: QUILT.round[0], glow: 0.1 * i });
    });
    ball([-0.9, 0.3, -0.156], [0.09, 0.15, 0.03], teal, { mat: 8, round: 0.5, glow: 0.08, drive: 1 });
    ball([-1.1, 0.42, -0.59], [0.29, 0.035, 0.425], teal, { mat: 8, round: 0.5, glow: 0.5 });
    // Two pillows, stacked under where Nyro's head rests: a wide flat one, and a smaller one on it.
    const pillow = ball([-1.7, PILLOW[0] + 0.35 * PILLOW[1], -0.58], [0.24, PILLOW[1], 0.3], [0.8, 0.86, 0.92], { mat: 9, round: 0.6, yaw: -0.1, glow: 1 });
    ball([-1.72, 0.452, -0.6], [0.3, 0.055, 0.34], [0.95, 0.92, 0.86], { mat: 9, round: 0.6, yaw: 0.04, glow: 0.4 });
    // The sheet over the top of the mattress, and the mattress.
    ball([-1.41, 0.363, -0.6], [0.614, 0.044, 0.417], sheet, { mat: 9, round: 0.35 });
    ball([-1.41, 0.285, -0.6], [0.6, 0.09, 0.4], [0.74, 0.69, 0.63], { mat: 11, round: 0.3 });
    shade(-1.41, -0.52, 0.9, 0.64, 0.5);
    shade(-1.41, -0.6, 0.74, 0.5, 0.5);
    blocks.push({ box: [-2.3, -0.68, -1.4, -0.06] });

    // The fireplace, in the back on the right.
    box([1.35, 0.5, -1.08], [0.56, 0.5, 0.17], [0.56, 0.3, 0.24], { mat: 3 });
    box([1.35, 3.5, -1.16], [0.46, 2.5, 0.1], [0.56, 0.3, 0.24], { mat: 3 });
    box([1.35, 1.035, -1.05], [0.64, 0.035, 0.22], dark);
    box([1.35, 0.02, -0.78], [0.62, 0.02, 0.16], [0.36, 0.34, 0.38]);
    ball([1.02, 1.12, -1.03], [0.06, 0.055, 0.06], [0.25, 0.55, 0.32]);
    box([1.02, 1.085, -1.03], [0.04, 0.02, 0.04], [0.7, 0.38, 0.25]);
    ball([1.62, 1.15, -1.03], [0.085, 0.085, 0.03], [0.9, 0.86, 0.76]);
    blocks.push({ box: [0.7, 2.0, -1.4, -0.6] });

    // The shelf over the bed, with books and a vase.
    box([-1.45, 1.26, -1.14], [0.46, 0.022, 0.11], dark);
    box([-1.76, 1.385, -1.14], [0.03, 0.1, 0.08], [0.62, 0.2, 0.18]);
    box([-1.69, 1.37, -1.14], [0.03, 0.085, 0.08], [0.2, 0.32, 0.58]);
    box([-1.62, 1.38, -1.14], [0.03, 0.095, 0.08], [0.24, 0.5, 0.3]);
    ball([-1.36, 1.37, -1.14], [0.055, 0.09, 0.055], [0.82, 0.72, 0.52]);

    // Two lamps.
    for (const [x, z] of [[-1.95, 0.5], [2.0, -0.15]]) {
      box([x, 0.44, z], [0.016, 0.44, 0.016], [0.2, 0.18, 0.2]);
      ball([x, 0.02, z], [0.1, 0.025, 0.1], [0.2, 0.18, 0.2]);
      lamps.push(ball([x, 0.98, z], [0.16, 0.13, 0.16], LAMP, { mat: 5 }));
      shade(x, z, 0.17, 0.17, 0.4);
      blocks.push({ at: [x, z], r: 0.1 });
    }

    // The plant, in a pot.
    box([1.9, 0.1, 0.8], [0.11, 0.1, 0.11], [0.7, 0.38, 0.25]);
    const leaves = [
      ball([1.82, 0.38, 0.8], [0.09, 0.18, 0.06], [0.2, 0.5, 0.28], { yaw: 0.5 }),
      ball([1.98, 0.4, 0.82], [0.09, 0.2, 0.06], [0.24, 0.56, 0.3], { yaw: -0.6 }),
      ball([1.9, 0.5, 0.76], [0.07, 0.24, 0.07], [0.18, 0.46, 0.26]),
      ball([1.88, 0.32, 0.88], [0.1, 0.12, 0.07], [0.28, 0.6, 0.34], { yaw: 1.2 }),
    ];
    shade(1.9, 0.8, 0.26, 0.24, 0.45);
    blocks.push({ at: [1.9, 0.8], r: 0.2 });

    // The cushion, the treat bowl, and the fireball that floats about.
    ball([0.9, 0.07, 0.72], [0.27, 0.07, 0.23], [0.76, 0.3, 0.36]);
    shade(0.9, 0.72, 0.33, 0.28, 0.4);
    ball([-0.6, 0.05, 0.9], [0.15, 0.06, 0.15], [0.26, 0.44, 0.7]);
    ball([-0.6, 0.085, 0.9], [0.11, 0.04, 0.11], [1.0, 0.62, 0.2], { glow: 0.9, drive: 3 });
    shade(-0.6, 0.9, 0.2, 0.19, 0.4);
    blocks.push({ at: [-0.6, 0.9], r: 0.15 });
    const toy = ball(TOY_HOME, [0.085, 0.085, 0.085], [1, 0.6, 0.2], { mat: 6 });
    const toyShade = shade(TOY_HOME[0], TOY_HOME[2], 0.12, 0.12, 0.25);
    const nyroShade = shade(0, 0, 0.3, 0.26, 0.45);

    // What the levels add: a cup on the shelf, then candles on the mantel.
    // (The string of lights, the portrait and the aurora are painted on the wall.)
    if (level >= 2) {
      box([-1.14, 1.3, -1.14], [0.04, 0.018, 0.04], dark);
      ball([-1.14, 1.39, -1.14], [0.05, 0.07, 0.05], [1.0, 0.78, 0.28], { glow: 0.7, drive: 3 });
    }
    if (level >= 3) {
      for (const x of [1.25, 1.42]) {
        box([x, 1.12, -0.98], [0.016, 0.05, 0.016], [0.92, 0.88, 0.8]);
        ball([x, 1.195, -0.98], [0.016, 0.03, 0.016], [1.0, 0.75, 0.3], { glow: 1, drive: 2 });
      }
    }
    return { boxes, balls, shades, blocks, lamps, duvet, pillow, leaves, toy, toyShade, nyroShade };
  }

  // The living room of the sign-in page: a desk with a laptop and a chair, a
  // sideboard with books and a plant, a floor lamp, a big plant and a pouf. It
  // has none of the bedroom's cloth, fire, toy or moving leaves, so those
  // fields come back empty (and drawRoom and draw() skip them).
  function lounge(kit) {
    const { box, ball, shade, boxes, balls, shades, blocks, lamps } = kit;
    const wood = [0.46, 0.28, 0.16], dark = [0.3, 0.19, 0.12], clay = [0.7, 0.38, 0.25];
    const timber = (list, c, r, col, seed, runs) => list(c, r, col, { mat: 12, glow: seed, drive: runs });
    // A point on a piece that is turned about the upright: x and z along its own sides.
    const placed = (o, yaw) => {
      const cy = Math.cos(yaw), sy = Math.sin(yaw);
      return (x, y, z) => [o[0] + cy * x + sy * z, o[1] + y, o[2] - sy * x + cy * z];
    };

    // The desk, wider and deeper than it is tall, on four legs.
    const D = [-1.25, -0.9];
    timber(box, [D[0], 0.727, D[1]], [0.65, 0.033, 0.33], [0.55, 0.36, 0.22], 0.3, 0);
    box([D[0], 0.665, D[1]], [0.6, 0.04, 0.285], dark);
    for (const dx of [-0.6, 0.6]) for (const dz of [-0.28, 0.28]) timber(box, [D[0] + dx, 0.347, D[1] + dz], [0.03, 0.347, 0.03], dark, 0.5, 1);
    blocks.push({ box: [-1.9, -0.6, -1.4, -0.57] });
    shade(D[0], D[1] + 0.03, 0.78, 0.42, 0.4);

    // The laptop, open and upright, turned a little towards the room.
    const yaw = 0.35, lap = placed([-1.3, 0.772, -0.93], yaw);
    box(lap(0, 0, 0), [0.21, 0.012, 0.14], [0.62, 0.64, 0.68], { yaw });
    box(lap(0, 0.013, 0.02), [0.19, 0.002, 0.085], [0.22, 0.22, 0.26], { yaw });
    box(lap(0, 0.16, -0.14), [0.21, 0.147, 0.008], [0.18, 0.19, 0.22], { mat: 13, yaw });
    const screen = lap(0, 0.16, -0.12);

    // A mug of coffee.
    ball([-1.72, 0.825, -0.78], [0.058, 0.065, 0.058], [0.92, 0.87, 0.78], { round: 0.4 });
    ball([-1.72, 0.878, -0.78], [0.048, 0.005, 0.048], [0.28, 0.16, 0.09]);
    ball([-1.654, 0.825, -0.78], [0.015, 0.04, 0.028], [0.92, 0.87, 0.78]);

    // The chair, pulled out and turned towards the room.
    const cyaw = 0.5, seat = placed([-0.68, 0, -0.42], cyaw);
    box(seat(0, 0.5, 0), [0.21, 0.03, 0.21], [0.45, 0.58, 0.56], { yaw: cyaw });
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) timber(box, seat(0.175 * sx, 0.235, 0.175 * sz), [0.02, 0.235, 0.02], wood, 0.2 + sx * sz * 0.1, 1);
    for (const sx of [-1, 1]) timber(box, seat(0.175 * sx, 0.76, -0.19), [0.02, 0.23, 0.02], wood, 0.6, 1);
    timber(box, seat(0, 0.84, -0.19), [0.19, 0.11, 0.017], wood, 0.8, 0);
    blocks.push({ at: [-0.68, -0.42], r: 0.3 });
    shade(-0.68, -0.42, 0.3, 0.3, 0.35);

    // The sideboard under the window's right side, with books and a small plant.
    const S = [1.05, -1.0];
    timber(box, [S[0], 0.31, S[1]], [0.63, 0.25, 0.24], wood, 0.1, 0);
    box([S[0], 0.575, S[1]], [0.65, 0.02, 0.26], dark);
    for (const sx of [-1, 1]) timber(box, [S[0] + 0.31 * sx, 0.31, S[1] + 0.2], [0.29, 0.2, 0.007], [0.55, 0.36, 0.22], 0.4 + sx * 0.1, 0);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) box([S[0] + 0.58 * sx, 0.03, S[1] + 0.19 * sz], [0.023, 0.03, 0.023], dark);
    for (const [x, h, col] of [[1.42, 0.115, [0.62, 0.2, 0.18]], [1.48, 0.098, [0.2, 0.32, 0.58]], [1.54, 0.11, [0.24, 0.5, 0.3]], [1.6, 0.092, [0.85, 0.7, 0.35]]]) {
      box([x, 0.595 + h, S[1] - 0.01], [0.025, h, 0.085], col);
    }
    box([0.72, 0.665, S[1] - 0.01], [0.07, 0.07, 0.07], clay);
    ball([0.68, 0.82, S[1] - 0.01], [0.06, 0.12, 0.04], [0.2, 0.5, 0.28], { yaw: 0.5 });
    ball([0.77, 0.83, S[1]], [0.06, 0.13, 0.04], [0.26, 0.56, 0.3], { yaw: -0.6 });
    ball([0.72, 0.89, S[1] - 0.04], [0.045, 0.15, 0.045], [0.18, 0.44, 0.24]);
    blocks.push({ box: [0.4, 1.7, -1.4, -0.74] });
    shade(S[0], -0.96, 0.74, 0.34, 0.45);

    // The floor lamp: the light's place is fixed in the shader, so it stands on it.
    box([2.0, 0.43, -0.15], [0.018, 0.43, 0.018], [0.2, 0.18, 0.2]);
    ball([2.0, 0.025, -0.15], [0.14, 0.025, 0.14], [0.2, 0.18, 0.2]);
    lamps.push(ball([2.0, 0.98, -0.15], [0.22, 0.17, 0.22], LAMP, { mat: 5 }));
    blocks.push({ at: [2.0, -0.15], r: 0.14 });
    shade(2.0, -0.15, 0.2, 0.2, 0.4);

    // The big plant in the corner, in a pot.
    const P = [-2.12, -0.98];
    ball([P[0], 0.26, P[1]], [0.26, 0.26, 0.26], clay, { round: 0.45 });
    ball([P[0], 0.52, P[1]], [0.22, 0.02, 0.22], [0.22, 0.15, 0.1]);
    const greens = [[0.2, 0.5, 0.28], [0.26, 0.56, 0.3], [0.18, 0.44, 0.24]];
    [[-0.1, 0.03, 0.46, 0.3], [0, -0.05, 0.58, -0.5], [0.09, 0.04, 0.52, 1.1], [-0.04, 0.09, 0.4, -1.2], [0.13, -0.06, 0.42, 0.7],
     [-0.13, -0.08, 0.36, 2.0], [0.04, 0, 0.64, 0], [-0.14, 0.05, 0.3, 1.5], [0.16, 0.06, 0.33, -0.9]].forEach(([dx, dz, h, ly], i) => {
      ball([P[0] + dx, 0.52 + 0.9 * h, P[1] + dz], [0.065, h, 0.023], greens[i % 3], { yaw: ly });
    });
    blocks.push({ at: [P[0], P[1]], r: 0.3 });
    shade(P[0], P[1], 0.33, 0.3, 0.45);

    // A pouf on the floor.
    ball([1.2, 0.195, 0.72], [0.345, 0.195, 0.345], [0.42, 0.56, 0.6], { round: 0.6 });
    blocks.push({ at: [1.2, 0.72], r: 0.35 });
    shade(1.2, 0.72, 0.42, 0.4, 0.4);

    const nyroShade = shade(0, 0, 0.3, 0.26, 0.45);
    return { boxes, balls, shades, blocks, lamps, duvet: [], pillow: null, leaves: [], toy: null, toyShade: null, nyroShade, screen };
  }

  function program(gl, vs, fs, attributes) {
    const p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
      gl.deleteShader(s);
    }
    attributes.forEach((name, i) => gl.bindAttribLocation(p, i, name));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const cache = {};
    const at = (name) => (name in cache ? cache[name] : (cache[name] = gl.getUniformLocation(p, name)));
    return {
      use: () => gl.useProgram(p),
      f: (name, v) => gl.uniform1f(at(name), v),
      v: (name, v) => gl[`uniform${v.length}fv`](at(name), v),
      drop: () => gl.deleteProgram(p),
    };
  }

  const live = new Set();
  // Where Nyro stood when the dashboard was last swapped out, so it does not jump back.
  let lastSpot = null;

  function streakPet(host) {
    const canvas = host.querySelector("canvas");
    const gl = canvas.getContext("webgl2", { antialias: true, alpha: true });
    if (!gl) throw new Error("no webgl2");
    const room = host.hasAttribute("data-room");
    const login = room && host.dataset.room === "login";
    const locked = host.dataset.locked === "1";
    const cam = room ? HOME : SOLO;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const heat = clamp01(Number(host.dataset.heat) || 0);
    const level = Math.max(0, Math.min(4, Math.round(Number(host.dataset.level) || 0)));
    const stage = host.closest(".pet-stage") || host;
    const home = room ? furnish(level, login ? "login" : "") : null;
    const spots = login ? LOGIN_SPOTS : SPOTS;
    const listeners = new AbortController();
    const on = (target, type, fn) => target.addEventListener(type, fn, { signal: listeners.signal });

    // ---- What the browser remembers between renders ----
    let aura = true, wasLocked = false, leveledUp = false, warmer = false, before = heat;
    try { aura = localStorage.getItem("nyroAura") !== "off"; } catch (err) { /* on without storage */ }
    try {
      if (host.dataset.locked !== undefined) {
        wasLocked = sessionStorage.getItem("nyroLocked") === "1";
        sessionStorage.setItem("nyroLocked", locked ? "1" : "0");
      }
      if (host.closest("[data-pet-remember]")) {
        const saved = sessionStorage.getItem("nyroHeat");
        if (saved !== null) { before = Number(saved) || 0; warmer = heat > before + 0.01; }
        sessionStorage.setItem("nyroHeat", String(heat));
      }
    } catch (err) { /* works without storage */ }
    try {
      if (host.dataset.level !== undefined && host.dataset.locked !== undefined) {
        const seen = localStorage.getItem("nyroLevel");
        leveledUp = seen !== null && level > Number(seen);
        localStorage.setItem("nyroLevel", String(level));
      }
    } catch (err) { /* works without storage */ }
    const waking = room && !locked && wasLocked && !still;

    // ---- GL resources, built again after a lost context ----
    let mesh, sparks, rooms, meshVao, sparkVao, boxVao, ballVao, shadeVao, instances, packed, count = 0;
    let owned = [];
    const grid = (U, V) => {
      const uv = [], idx = [];
      for (let j = 0; j <= V; j++) for (let i = 0; i <= U; i++) uv.push(i / U, j / V);
      for (let j = 0; j < V; j++) for (let i = 0; i < U; i++) {
        const a = j * (U + 1) + i, b = a + 1, c = a + U + 1, d = c + 1;
        idx.push(a, c, b, b, c, d);
      }
      return { points: new Float32Array(uv), size: 2, idx: new Uint16Array(idx) };
    };
    const BODY = grid(56, 48), BALL = grid(24, 14);
    const CUBE = {
      points: new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 0, 0, 0, 1, 1, 0, 1, 0, 1, 1, 1, 1, 1]), size: 3,
      idx: new Uint16Array([0, 2, 1, 1, 2, 3, 4, 5, 6, 5, 7, 6, 0, 1, 4, 1, 5, 4, 2, 6, 3, 3, 6, 7, 0, 4, 2, 2, 4, 6, 1, 3, 5, 3, 7, 5]),
    };
    const buffer = (target, data, usage) => {
      const b = gl.createBuffer();
      owned.push(() => gl.deleteBuffer(b));
      gl.bindBuffer(target, b);
      gl.bufferData(target, data, usage);
      return b;
    };
    // A vertex array over one shape; `first` points it at its run of instances.
    const shapeVao = (shape, first) => {
      const vao = gl.createVertexArray();
      owned.push(() => gl.deleteVertexArray(vao));
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, shape.vbo || (shape.vbo = buffer(gl.ARRAY_BUFFER, shape.points, gl.STATIC_DRAW)));
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, shape.size, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, shape.ibo || (shape.ibo = buffer(gl.ELEMENT_ARRAY_BUFFER, shape.idx, gl.STATIC_DRAW)));
      if (first !== undefined) {
        gl.bindBuffer(gl.ARRAY_BUFFER, instances);
        [[3, 0], [3, 12], [4, 24], [4, 40]].forEach(([n, at], i) => {
          gl.enableVertexAttribArray(i + 1);
          gl.vertexAttribPointer(i + 1, n, gl.FLOAT, false, 56, first * 56 + at);
          gl.vertexAttribDivisor(i + 1, 1);
        });
      }
      return vao;
    };
    function build() {
      owned = [];
      for (const shape of [BODY, BALL, CUBE]) { shape.vbo = null; shape.ibo = null; }
      mesh = program(gl, VS, FS, ["a_uv"]);
      sparks = program(gl, SPARK_VS, SPARK_FS, ["a_seed"]);
      owned.push(mesh.drop, sparks.drop);
      meshVao = shapeVao(BODY);
      const seeds = new Float32Array(SPARKS * 3);
      for (let i = 0; i < seeds.length; i++) seeds[i] = ((Math.sin(i * 127.1 + 11.7) * 43758.5453) % 1) * 0.5 + 0.5;
      sparkVao = gl.createVertexArray();
      owned.push(() => gl.deleteVertexArray(sparkVao));
      gl.bindVertexArray(sparkVao);
      buffer(gl.ARRAY_BUFFER, seeds, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
      if (!room) return;
      // The boxes, the balls, then the shadows: each with its own shader.
      rooms = [1, 0, 2].map((shape) => program(gl, ROOM_VS, ROOM_FS(shape), ["a_p", "i_c", "i_r", "i_col", "i_fx"]));
      rooms.forEach((p) => owned.push(p.drop));
      count = home.boxes.length + home.balls.length + home.shades.length;
      packed = new Float32Array(count * 14);
      instances = buffer(gl.ARRAY_BUFFER, packed, gl.DYNAMIC_DRAW);
      boxVao = shapeVao(CUBE, 0);
      ballVao = shapeVao(BALL, home.boxes.length);
      shadeVao = shapeVao(BALL, home.boxes.length + home.balls.length);
      gl.bindVertexArray(null);
    }
    build();

    // ---- State ----
    const s = {
      time: 0, age: still ? 1 : 0, heat, visible: true, wake: 0, hover: false,
      x: START[0], y: 0, z: START[1], face: 0, speed: 0, stride: 0, walking: false,
      turn: 0, tilt: 0, spinV: 0, lean: 0, look: [0, 0], lookTo: [0, 0],
      press: null, drag: null, moved: 0, carrying: false, carryTo: START, petting: 0,
      burst: -1, love: -1, ring: -1, rain: -1, pulse: 0, flare: 0, rustle: 0, shh: 0,
      toy: TOY_HOME.slice(), toyTo: TOY_HOME, lamps: login ? [0, 1] : [1, 1], lampNow: login ? [0, 1] : [1, 1],
    };
    const want = { ...REST }, pose = { ...REST };
    // What a state sets straight, with no smoothing: a hop's arc.
    const jolt = { lift: 0, squash: 1, spin: 0, air: 0 };
    const mood = { amb: 1, lamp: 1, fire: 1, gold: 1, glow: 1 };
    let now = { name: "idle", run: null };
    let tier = 0, lost = false, sayTimer = 0;

    // ---- The hour of the day, in the room only ----
    // From the browser's clock, read again about once a minute while the room is
    // drawn; `hour` follows `to` smoothly. For a look at another hour: ?tod=HH:MM
    // in the address, a data-tod attribute, or "nyroTime" in localStorage, in
    // that order. Then the hour stands still.
    let sky = null;
    if (room) {
      let fixed = hourOf(new URLSearchParams(location.search).get("tod"));
      if (fixed < 0) fixed = hourOf(host.dataset.tod);
      try { if (fixed < 0) fixed = hourOf(localStorage.getItem("nyroTime")); } catch (err) { /* the clock without storage */ }
      const v = new Float32Array(TOD.size);
      sky = {
        host, fixed: fixed >= 0, hour: fixed >= 0 ? fixed : clockHour(), to: 0, readAt: 0, phase: "", shine: 0, patch: 0, v,
        window: new Float32Array(4), tod: new Float32Array(4), beam: new Float32Array(2), mood: new Float32Array(4),
      };
      sky.to = sky.hour;
      daylight(sky);
    }

    // ---- The camera, the same sums as project() in the shaders ----
    const view = () => {
      const [dist, tilt, look] = cam.view;
      const aspect = canvas.clientWidth / Math.max(canvas.clientHeight, 1);
      return { dist, look, c: Math.cos(tilt), s: Math.sin(tilt), aspect, sx: cam.lens[0] / Math.max(aspect, cam.lens[1]) };
    };
    // A point in the room, as canvas pixels and the pixels one unit covers there.
    function toScreen(x, y, z) {
      const v = view(), yy = y - v.look;
      const w = v.dist - (v.s * yy + v.c * z);
      return {
        x: (x * v.sx / w * 0.5 + 0.5) * canvas.clientWidth,
        y: (0.5 - (v.c * yy - v.s * z) * v.sx * v.aspect / w * 0.5) * canvas.clientHeight,
        unit: v.sx / w * 0.5 * canvas.clientWidth,
      };
    }
    // The point on the floor under a canvas pixel.
    function toFloor(px, py) {
      const v = view();
      const nx = (px / canvas.clientWidth) * 2 - 1, ny = 1 - (py / canvas.clientHeight) * 2;
      const dy = ny / (v.sx * v.aspect);
      const down = v.c * dy - v.s, deep = -v.s * dy - v.c;
      if (down > -0.01) return null;
      const t = -(v.s * v.dist + v.look) / down;
      return [nx / v.sx * t, v.c * v.dist + deep * t];
    }
    const nyroOnScreen = () => toScreen(s.x, s.y + 0.27 + (jolt.lift + pose.lift) * SIZE, s.z);

    // ---- Walking: stay inside the room, and out of the furniture ----
    function free(x, z) {
      let hit = null;
      x = within(x, BOUNDS.x);
      z = Math.max(BOUNDS.back, Math.min(BOUNDS.front, z));
      for (const b of home.blocks) {
        let nx, nz, gap;
        if (b.box) {
          const cx = Math.max(b.box[0], Math.min(b.box[1], x)), cz = Math.max(b.box[2], Math.min(b.box[3], z));
          nx = x - cx; nz = z - cz;
          if (!nx && !nz) {
            // Inside: leave by the nearest side that leads back into the room.
            const right = b.box[1] - x, front = b.box[3] - z;
            if (right < front && b.box[1] < BOUNDS.x) { x = b.box[1] + GIRTH; hit = [1, 0]; } else { z = b.box[3] + GIRTH; hit = [0, 1]; }
            continue;
          }
          gap = GIRTH;
        } else {
          nx = x - b.at[0]; nz = z - b.at[1];
          gap = GIRTH + b.r;
        }
        const d = Math.hypot(nx, nz);
        if (d < gap) { x += nx / d * (gap - d); z += nz / d * (gap - d); hit = [nx / d, nz / d]; }
      }
      return [x, z, hit];
    }
    function freeSpot() {
      for (let i = 0; i < 8; i++) {
        const x = (Math.random() * 2 - 1) * (BOUNDS.x - 0.2), z = mix(BOUNDS.back + 0.1, BOUNDS.front - 0.1, Math.random());
        const [fx, fz, hit] = free(x, z);
        if (!hit) return [fx, fz];
      }
      return START;
    }

    // ---- The parts states are written from ----
    // Each is a generator: `yield` waits for the next frame and gives its seconds.
    function* pause(seconds, each) {
      for (let t = 0; t < seconds; t += yield) if (each) each(t / seconds, t);
    }
    // Turn, speed up, slow down on arrival, and slide round what is in the way.
    function* walkTo(x, z, speed, each) {
      let stuck = 0, t = 0;
      for (;;) {
        const dx = x - s.x, dz = z - s.z, far = Math.hypot(dx, dz);
        if (far < 0.05 || stuck > 1 || t > 12) break;
        want.sway = 0; want.gaze = 0.3;
        if (each) each();
        const dt = yield;
        t += dt;
        const off = around(Math.atan2(dx, dz) - s.face);
        s.face += within(off, dt * 6);
        const lined = Math.max(0, Math.cos(off));
        const top = Math.min(speed, Math.sqrt(4 * far) + 0.1) * lined * lined;
        s.speed += within(top - s.speed, dt * (top < s.speed ? 5 : 2.2));
        s.walking = true;
        const pace = s.speed * dt, px = s.x, pz = s.z;
        let [nx, nz, hit] = free(s.x + Math.sin(s.face) * pace, s.z + Math.cos(s.face) * pace);
        if (hit) {
          // Blocked: step along the edge, on the side the goal is on.
          const side = (-hit[1] * dx + hit[0] * dz) < 0 ? -1 : 1;
          [nx, nz] = free(nx - hit[1] * side * pace, nz + hit[0] * side * pace);
        }
        s.x = nx; s.z = nz;
        s.stride += pace * 14;
        stuck = Math.hypot(s.x - px, s.z - pz) < pace * 0.25 ? stuck + dt : 0;
      }
    }
    function* turnTo(heading, each) {
      for (let t = 0; t < 2; ) {
        const off = around(heading - s.face);
        if (Math.abs(off) < 0.04) break;
        want.sway = 0;
        if (each) each();
        const dt = yield;
        t += dt;
        s.face += within(off, dt * 5);
      }
    }
    const facing = (x, z) => Math.atan2(x - s.x, z - s.z);
    // One leap from here to there, over anything.
    function* hopTo(x, y, z, seconds, height, each) {
      const x0 = s.x, y0 = s.y, z0 = s.z;
      yield* pause(seconds, (u) => {
        const e = ease(u);
        s.x = mix(x0, x, e); s.y = mix(y0, y, e); s.z = mix(z0, z, e);
        jolt.lift = height * 4 * u * (1 - u);
        jolt.squash = 1 + 0.12 * Math.sin(Math.PI * u);
        jolt.air = Math.sin(Math.PI * u);
        want.perch = 1; want.sway = 0;
        if (each) each(u);
      });
      s.x = x; s.y = y; s.z = z;
    }
    function* jump(high, spin, each) {
      if (s.heat > 0.3 || s.wake > 0) s.burst = 0;
      const height = (0.1 + 0.14 * Math.max(s.heat, 0.4 * clamp01(s.wake / 0.6))) * (high || 1);
      yield* pause(HOP_SECONDS, (u) => {
        const j = hopPose(u, height);
        jolt.lift = j.lift; jolt.squash = j.squash;
        jolt.air = Math.sin(Math.PI * u);
        if (spin) jolt.spin = ease(u) * TAU;
        if (each) each(u);
      });
    }
    function* after(seconds, next) { yield* pause(seconds); yield* next; }

    // ---- Nyro's own small moves ----
    const moves = {
      *wave() {
        yield* pause(1.6, (u) => {
          const k = Math.sin(Math.PI * u);
          want.smile = 0.8 * k; want.armR = 0.3 * k; want.armOut = 0.05 * k; want.wave = k;
        });
      },
      *peek() { yield* pause(2.2, (u) => { want.peek = 0.7 * Math.sin(Math.PI * u) * Math.sin(u * TAU); want.open = 1.15; }); },
      *bounce() {
        yield* pause(1.1, (u) => {
          const b = Math.abs(Math.sin(u * TAU)) * (1 - u);
          jolt.lift = 0.07 * b; jolt.squash = 1 - 0.07 * b;
        });
      },
      *stretch() {
        yield* pause(1.5, (u) => {
          const k = Math.sin(Math.PI * u);
          want.pitch = -0.12 * k; want.squash = 1 + 0.16 * k; want.armL = want.armR = 0.2 * k; want.lid = 0.4 * k;
        });
      },
      *cheer() {
        s.love = 0;
        yield* jump(1.5, false, (u) => {
          const k = Math.sin(Math.PI * u);
          want.smile = k; want.cheer = k; want.armL = want.armR = 0.24 * k; want.armOut = 0.04 * k; want.joy = k;
        });
      },
      *spin() { s.spinV = 13; s.burst = 0; yield* pause(1.4, () => { want.smile = 1; }); },
      *tap() { yield* jump(1, true); },
      // Stroked: it melts, and leans into the hand.
      *pet() {
        s.love = 0;
        yield* pause(2.4, (u, t) => {
          const k = Math.sin(Math.PI * u);
          want.smile = k; want.squint = k; want.blush = 0.7 * k; want.squash = 1 + 0.04 * k;
          want.roll = 0.1 * k * Math.sin(t * 3); want.peek = 0.12 * k * Math.sin(t * 14);
        });
      },
      *tilt() { const side = Math.random() < 0.5 ? -1 : 1; yield* pause(1.8, (u) => { want.roll = 0.14 * side * Math.sin(Math.PI * u); want.open = 1.12; }); },
    };

    // ---- Asleep ----
    function sleepPose() {
      want.doze = 1; want.open = 0.08; want.energy = 0.1; want.sway = 0; want.gaze = 0; want.smile = 0.3;
      want.roll = BED.lie; want.lift = BED.raise; want.tuck = 1; want.dim = 1; want.perch = 1;
    }
    function inBed() { s.x = BED.x; s.y = BED.y; s.z = BED.z; s.face = 0; }
    function* sleep(already) {
      if (!already) {
        const drowsy = () => { want.lid = 0.5; want.open = 0.85; want.energy = 0.45; want.dim = 0.5; want.gaze = 0; };
        // A yawn, then off to bed.
        yield* pause(1.4, (u) => {
          const k = Math.sin(Math.PI * u);
          drowsy();
          want.squash = 1 + 0.1 * k; want.armL = want.armR = 0.2 * k; want.joy = k > 0.5 ? 1 : 0;
        });
        yield* walkTo(BED.side[0], BED.side[1], 0.42, drowsy);
        yield* turnTo(0, drowsy);
        yield* hopTo(BED.x, BED.y, BED.z, 0.9, 0.3, (u) => { drowsy(); want.roll = BED.lie * u; want.lift = BED.raise * u; want.tuck = u; });
        // Settling: a wriggle while the eyes close.
        yield* pause(1.6, (u) => {
          sleepPose();
          want.doze = u > 0.6 ? 1 : 0; want.lid = 0.6; want.open = mix(0.8, 0.1, u);
          want.roll = BED.lie + 0.07 * Math.sin(u * TAU * 2) * (1 - u);
        });
      }
      inBed();
      for (;;) {
        sleepPose();
        // Touched: a sleepy shuffle, and it sleeps on.
        if (s.shh > 0) want.roll = BED.lie + 0.05 * Math.sin(s.time * 9) * s.shh;
        yield;
      }
    }

    // ---- Waking, once, when today's streaks have just been finished ----
    function* celebrate() {
      const glee = () => { want.smile = 1; want.cheer = 1; want.joy = 1; want.armL = want.armR = 0.24; want.armOut = 0.04; };
      s.pulse = 1; s.love = 0;
      if (level >= 1) s.flare = 1;
      yield* jump(1.7, true, glee);
      if (level >= 3) s.ring = 0;
      s.pulse = 1;
      yield* jump(1.2, false, glee);
      if (level >= 2) {
        if (level >= 4) s.rain = 0;
        s.flare = 1.4; s.pulse = 1;
        yield* jump(1.5, level >= 4, glee);
      }
      yield* pause(0.9, (u) => { want.smile = 1; want.blush = 0.5 * (1 - u); want.squint = 1 - u; });
    }
    function* wakeUp() {
      inBed();
      s.heat = Math.min(before, heat);
      const warmTo = (k) => { s.heat = mix(Math.min(before, heat), heat, k); };
      // The eyes open, slowly, and close again once.
      yield* pause(1.8, (u) => {
        sleepPose();
        want.doze = u < 0.35 ? 1 : 0; want.lid = 0.6; want.open = 0.1 + 0.6 * ease(u) * (u > 0.7 && u < 0.8 ? 0.2 : 1);
        want.dim = 1 - 0.25 * u; want.energy = 0.1 + 0.15 * u;
      });
      // Sitting up into a long stretch and a yawn.
      yield* pause(1.6, (u) => {
        const k = Math.sin(Math.PI * u);
        want.perch = 1; want.sway = 0; want.gaze = 0;
        want.roll = BED.lie * (1 - ease(u)); want.lift = BED.raise * (1 - ease(u)); want.tuck = 1 - u;
        s.x = mix(BED.x, -1.15, ease(u));
        want.squash = 1 + 0.18 * k; want.armL = want.armR = 0.26 * k; want.joy = k > 0.6 ? 1 : 0;
        want.open = 0.75; want.lid = 0.35 * (1 - u); want.energy = 0.25 + 0.35 * u; want.dim = 0.75 - 0.35 * u;
        warmTo(0.4 * u);
      });
      // It sees you.
      yield* pause(1.0, (u) => {
        want.perch = 1; want.roll = 0.16 * Math.sin(Math.PI * u); want.open = 1.25; want.smile = 1; want.blush = 0.6;
        want.energy = 0.6 + 0.3 * u; want.dim = 0.4 - 0.25 * u;
        warmTo(0.4 + 0.4 * u);
      });
      s.burst = 0;
      yield* hopTo(BED.side[0], 0, BED.side[1], 0.7, 0.4, (u) => { want.smile = 1; want.dim = 0.15 * (1 - u); warmTo(0.8 + 0.2 * u); });
      s.heat = heat;
      s.flare = 1;
      yield* walkTo(START[0], START[1], 1.4, () => { want.smile = 1; });
      yield* turnTo(0);
      yield* celebrate();
    }

    // ---- Answers to a click on something in the room ----
    const visits = {
      *bed() {
        yield* hopTo(-1.12, BED.y, BED.z, 0.6, 0.4);
        for (let i = 0; i < 3; i++) yield* jump(1.3, i === 2, () => { want.perch = 1; want.smile = 1; want.joy = 1; });
        yield* hopTo(BED.side[0], 0, BED.side[1], 0.6, 0.35);
      },
      *fire() {
        yield* turnTo(Math.PI);
        s.flare = 1;
        yield* pause(1.5, () => { want.armL = want.armR = 0.12; want.armOut = 0.07; want.sway = 0; want.cheer = 0.6; });
        yield* turnTo(0);
        yield* pause(1.1, (u) => { want.squint = 1; want.smile = 1; want.blush = 0.5; want.squash = 1 + 0.05 * Math.sin(Math.PI * u); });
      },
      *lamp(which) {
        const spot = spots[which ? "lampR" : "lampL"];
        yield* turnTo(facing(spot.at[0], spot.at[2]));
        yield* pause(0.5, () => { want.open = 1.2; want.roll = 0.1; want.sway = 0; });
        s.lamps[which] = s.lamps[which] ? 0 : 1;
        yield* jump(0.6, false, () => { want.open = 1.3; });
        yield* turnTo(0);
      },
      *shelf() {
        yield* turnTo(facing(-1.45, -1.1));
        for (let i = 0; i < 2; i++) yield* jump(1.5, false, () => { want.pitch = -0.2; want.armL = want.armR = 0.26; });
        yield* turnTo(0);
        yield* moves.tilt();
      },
      *bowl() {
        yield* turnTo(0);
        yield* pause(1.7, (u, t) => {
          const k = Math.sin(Math.PI * u);
          want.pitch = 0.3 * k; want.sway = 0; want.gaze = 0; want.joy = Math.sin(t * 14) > 0 ? 1 : 0; want.smile = 1;
        });
        s.burst = 0; s.pulse = 0.6;
        yield* pause(1.0, () => { want.cheer = 1; want.smile = 1; want.squint = 1; });
      },
      *plant() {
        yield* turnTo(Math.PI / 2);
        s.rustle = 1;
        yield* pause(1.3, (u) => { want.sway = 0; want.squash = 1 - 0.05 * Math.abs(Math.sin(u * TAU * 2)); want.lid = 0.3; });
        yield* turnTo(0);
        yield* pause(0.7, () => { want.smile = 1; want.blush = 0.4; });
      },
      *cushion() {
        yield* hopTo(0.9, 0.11, 0.72, 0.5, 0.3);
        yield* turnTo(0, () => { want.perch = 1; });
        yield* pause(3.2, () => { want.perch = 1; want.sit = 1; want.lid = 0.3; want.smile = 0.7; });
        yield* hopTo(0.42, 0, 0.72, 0.5, 0.3);
      },
      // Nyro looks at the chat list on the laptop and cheers.
      *laptop() {
        yield* turnTo(facing(-1.35, -1.06));
        yield* pause(1.6, () => { want.pitch = 0.12; want.sway = 0; want.lid = 0.2; want.smile = 0.6; });
        s.pulse = 0.6;
        yield* turnTo(0);
        yield* moves.cheer();
      },
      *window() {
        yield* turnTo(Math.PI);
        yield* pause(2.2, () => { want.pitch = -0.14; want.sway = 0; });
        yield* turnTo(0);
        yield* pause(0.8, () => { want.lid = 0.35; want.smile = 0.8; });
      },
    };
    function* visit(name) {
      const spot = spots[name];
      yield* walkTo(spot.stand[0], spot.stand[1], 0.95, () => { want.open = 1.1; });
      if (name === "lampL" || name === "lampR") yield* visits.lamp(name === "lampR" ? 1 : 0);
      else yield* visits[name]();
    }
    // The fireball darts off; Nyro runs after it and jumps to tag it.
    function* chase() {
      for (let i = 0; i < 3; i++) {
        const [x, z] = freeSpot();
        s.toyTo = [x, 0.78, z];
        yield* pause(0.45, () => { want.open = 1.25; want.roll = 0.1; });
        yield* walkTo(x, z, 1.6, () => { want.smile = 1; want.open = 1.12; });
        yield* jump(1.9, i === 2, () => { want.joy = 1; want.armL = want.armR = 0.26; });
      }
      s.toyTo = TOY_HOME;
      yield* turnTo(0);
      yield* pause(0.8, () => { want.smile = 1; want.squint = 1; });
    }
    function* comeTo(x, z) {
      yield* walkTo(x, z, 1.1, () => { want.smile = 0.6; });
      yield* turnTo(0);
      yield* moves.tilt();
    }
    // Picked up: it dangles under the pointer, and lands with a hop.
    function* carry() {
      while (s.carrying) {
        want.open = 1.3; want.joy = 1; want.armL = want.armR = 0.2; want.lift = 0.5; want.sway = 0; want.gaze = 0;
        const dt = yield;
        const [x, z] = free(s.carryTo[0], s.carryTo[1]);
        const k = Math.min(1, dt * 10), dx = (x - s.x) * k;
        want.roll = within(-dx * 9, 0.3);
        s.x += dx; s.z += (z - s.z) * k;
        s.face += around(0 - s.face) * Math.min(1, dt * 6);
      }
      yield* pause(0.25, () => { want.open = 1.2; });
      yield* jump(0.6, false, () => { want.smile = 1; });
    }

    // ---- What Nyro does when left alone ----
    function* idle() {
      const lean = (Math.random() - 0.5) * 0.14, long = room ? 1.5 + 2.5 * Math.random() : 3 + 2.5 * Math.random();
      yield* pause(long, (u) => { want.roll = lean * Math.sin(Math.PI * u); });
    }
    function* auto() {
      const r = Math.random();
      if (!room) {
        // Alone on the page: a hop of its own when it is happy, or one small move.
        if (s.heat <= 0.12) return;
        if (s.heat > 0.9 && r < 0.4) yield* jump();
        else yield* moves[["wave", "peek", "bounce", "stretch"][Math.floor(Math.random() * 4)]]();
        return;
      }
      if (login) {
        // Nyro stays on its rug: a visit and back, or one of its small moves.
        if (r < 0.2) { yield* visit(Object.keys(spots)[Math.floor(Math.random() * 3)]); yield* walkTo(START[0], START[1], 0.8); yield* turnTo(0); }
        else yield* moves[["wave", "peek", "bounce", "stretch", "tilt"][Math.floor(Math.random() * 5)]]();
        return;
      }
      if (r < 0.2) { const [x, z] = freeSpot(); yield* walkTo(x, z, 0.8); yield* turnTo(0); }
      else if (r < 0.28) {
        for (let i = 0; i < 2; i++) { const [x, z] = freeSpot(); yield* walkTo(x, z, 1.7, () => { want.smile = 1; }); }
        yield* turnTo(0);
      }
      else if (r < 0.38) yield* moves.peek();
      else if (r < 0.46) yield* pause(3.5, () => { want.sit = 1; want.lid = 0.25; want.smile = 0.6; });
      else if (r < 0.66) { const names = Object.keys(spots); yield* visit(names[Math.floor(Math.random() * names.length)]); }
      else if (r < 0.76) yield* chase();
      else if (r < 0.83) yield* moves.stretch();
      else if (r < 0.92) { yield* turnTo(0); yield* moves.wave(); }
      else yield* moves[Math.random() < 0.5 ? "bounce" : "tilt"]();
    }

    // The one way into a state. A lower state never interrupts a higher one,
    // and nothing interrupts sleep.
    function go(name, run) {
      if (still || RANK[name] < RANK[now.name]) return false;
      now = { name, run };
      return true;
    }
    const awake = () => now.name !== "sleep" && !(locked && room);
    const play = (name, run) => { if (awake() && go(name, run)) wake(); };

    function settle(dt) {
      for (const k in REST) pose[k] = dt < 0 ? want[k] : pose[k] + (want[k] - pose[k]) * (1 - Math.exp(-dt * (RATE[k] || 7)));
      // The room's light follows how deep the night is, and today's progress.
      const dim = pose.dim, lampMood = mix(1, 0.3 + 0.5 * heat, dim);
      mood.amb = mix(1, 0.52 + 0.16 * heat, dim);
      mood.lamp = lampMood;
      // The hour says how far the lamps and the fire are up; how deep Nyro sleeps
      // is laid over that, so waking lights the room at any hour.
      const lampHour = sky ? sky.v[TOD.lamps] : 1;
      mood.fire = login ? 0 : mix(1, 0.3 + 0.45 * heat, dim) * (sky ? sky.v[TOD.fire] : 1) + 0.6 * s.flare;
      mood.gold = 1 - dim;
      mood.glow = mix(1, heat > 0 ? 0.25 + 0.75 * heat : 0.06, dim);
      for (const i of [0, 1]) {
        const to = s.lamps[i] * lampMood * lampHour * (1 + 0.5 * s.flare);
        s.lampNow[i] = dt < 0 ? to : s.lampNow[i] + (to - s.lampNow[i]) * Math.min(1, dt * 8);
      }
    }

    function step(dt) {
      s.time += dt;
      s.age += dt;
      Object.assign(want, REST);
      jolt.lift = 0; jolt.squash = 1; jolt.spin = 0; jolt.air = 0;
      s.walking = false;
      if (!now.run) now = { name: "idle", run: idle() };
      if (now.run.next(dt).done) now = now.name === "idle" ? { name: "auto", run: auto() } : { name: "idle", run: idle() };
      if (!s.walking) s.speed *= Math.exp(-dt * 8);
      if (room && !want.perch) {
        // Back on the floor, and out of the furniture, without a jump.
        s.y = Math.max(0, s.y - dt * 1.6);
        if (!s.walking && !s.carrying) {
          const [x, z] = free(s.x, s.z);
          s.x += within(x - s.x, dt * 2); s.z += within(z - s.z, dt * 2);
        }
      }
      for (const [key, seconds] of [["burst", 0.9], ["love", 2.4], ["ring", 1.1], ["rain", 3.2]]) {
        if (s[key] >= 0) { s[key] += dt / seconds; if (s[key] >= 1) s[key] = -1; }
      }
      for (const key of ["pulse", "flare", "rustle", "shh"]) s[key] = Math.max(0, s[key] - dt * 0.7);
      if (s.wake > 0) s.wake = Math.max(0, s.wake - dt);
      s.petting = Math.max(0, s.petting - dt * 0.6);
      if (!s.drag) {
        // A fling keeps Nyro turning, then it settles facing front again.
        s.turn += s.spinV * dt;
        s.spinV *= Math.exp(-dt * 2.2);
        const front = Math.round(s.turn / TAU) * TAU;
        const back = Math.exp(-dt * (Math.abs(s.spinV) > 1.5 ? 0.4 : 2.5));
        s.turn = front + (s.turn - front) * back;
        s.tilt *= Math.exp(-dt * 2.5);
      }
      const leanTo = within(s.spinV * 0.12, 1);
      s.lean += (leanTo - s.lean) * Math.min(1, dt * 8);
      const follow = Math.min(1, dt * 6);
      s.look[0] += (s.lookTo[0] - s.look[0]) * follow;
      s.look[1] += (s.lookTo[1] - s.look[1]) * follow;
      for (const i of [0, 1, 2]) s.toy[i] += (s.toyTo[i] - s.toy[i]) * Math.min(1, dt * 3.5);
      if (sky) {
        // The shorter way round the clock to the hour it is now.
        const off = (sky.to - sky.hour + 36) % 24 - 12;
        if (Math.abs(off) > 1e-4) {
          sky.hour = (sky.hour + off * (1 - Math.exp(-dt * 0.6)) + 24) % 24;
          daylight(sky);
        }
      }
      settle(first ? -1 : dt);
      first = false;
    }
    let first = true;

    // Everything the shaders need to know about this frame's pose.
    function figure() {
      const p = pose;
      const roused = clamp01(s.wake / 0.6);
      const up = room ? 1 : Math.max(clamp01((s.heat - 0.05) / 0.35), roused);
      const lively = room ? p.energy : up;
      const happy = s.heat > 0.9 && lively > 0.8;
      const gait = clamp01(s.speed / 0.5);
      // Breathing: slow and deep asleep, quick when awake. The bedding rises on the same wave.
      const wave = Math.sin(s.time * (1.3 + 1.9 * lively));
      const breath = 1 + (0.05 - 0.02 * lively) * wave;
      // Chilly, alone on the page: a short shiver every few seconds.
      const chilly = !room && s.heat > 0.12 && s.heat < 0.78 && s.time % 2.8 < 0.5;
      // The entrance: grow in with a small overshoot.
      const g = clamp01(s.age / 0.6) - 1;
      // A blink every few seconds, and now and then two in a row.
      const beat = s.time % 3.6, twice = Math.floor(s.time / 3.6) % 3 === 2 ? beat - 0.3 : -1;
      const blink = beat < 0.14 ? Math.abs(beat - 0.07) / 0.07 : twice >= 0 && twice < 0.14 ? Math.abs(twice - 0.07) / 0.07 : 1;
      const stride = Math.sin(s.stride);
      const curious = !locked && s.hover ? 0.15 * p.gaze : 0;
      return {
        yaw: s.face + 0.25 * Math.sin(s.time * 0.7) * up * p.sway + s.look[0] * (room ? 0.22 : 0.45) * p.gaze + s.turn + jolt.spin + p.peek,
        pitch: 0.08 + s.look[1] * 0.2 * p.gaze + s.tilt + p.pitch + 0.06 * (1 - up) * Math.sin(s.time * 0.6),
        roll: p.roll + 0.05 * gait * stride,
        lift: jolt.lift + p.lift + 0.03 * gait * Math.abs(stride),
        squash: jolt.squash * breath * p.squash * (1 - 0.1 * p.sit),
        shake: chilly ? 0.012 * Math.sin(s.time * 42) : 0,
        grow: 1 + 2.7 * g * g * g + 1.7 * g * g,
        open: blink * p.open * (0.1 + 0.9 * up) * (1 + curious + 0.25 * clamp01(s.wake - 3.4)),
        lid: p.lid, doze: p.doze,
        smile: Math.max(clamp01((s.heat - 0.4) / 0.5) * (room ? lively : 1), p.smile),
        joy: Math.max(p.joy * (p.cheer > 0.05 ? jolt.air : 1), s.heat > 0.5 ? jolt.air : 0),
        squint: Math.max(p.squint, happy ? jolt.air * 0.9 : 0),
        blush: p.blush,
        // The blaze: a pilot light from chilly upwards, full when every streak is sent.
        blaze: Math.pow(clamp01((s.heat - 0.3) / 0.7), 1.5) * (1 + 0.3 * jolt.air + 0.2 * p.cheer) * lively,
        lean: s.lean,
        armL: 0.03 * Math.sin(s.time * 6) * s.heat * lively + 0.13 * jolt.air + p.armL,
        armR: -0.03 * Math.sin(s.time * 6) * s.heat * lively + 0.13 * jolt.air + p.armR + 0.07 * p.wave * Math.sin(s.time * 16),
        armOut: p.armOut,
        footL: [0.05 * gait * Math.max(0, -stride), -0.1 * gait * stride + 0.07 * p.sit],
        footR: [0.05 * gait * Math.max(0, stride), 0.1 * gait * stride + 0.07 * p.sit],
        lively, happy, wave,
      };
    }

    function frameUniforms(prog, a) {
      prog.use();
      prog.f("u_time", s.time);
      prog.f("u_aspect", canvas.width / canvas.height);
      prog.v("u_view", cam.view);
      prog.v("u_lens", cam.lens);
      prog.f("u_yaw", a.yaw);
      prog.f("u_pitch", a.pitch);
      prog.f("u_roll", a.roll);
      prog.f("u_lift", a.lift);
      prog.f("u_shake", a.shake);
      prog.f("u_grow", a.grow);
      prog.f("u_scale", a.scale);
      prog.v("u_pos", a.pos);
    }
    const FLAT = { yaw: 0, pitch: 0, roll: 0, lift: 0, shake: 0, grow: 1, scale: 1, pos: [0, 0, 0] };

    // The hour's light with Nyro's mood laid over it, into the arrays the room's
    // three shaders share. Asleep, the room keeps the hour's colours and is dimmer.
    function sunlight() {
      const v = sky.v, gold = mood.gold, all = mood.amb, side = v[TOD.gain] * mix(v[TOD.asleep], 1, gold), sun = sky.patch * mix(0.75, 1, gold);
      sky.mood[0] = pack3(mix(v[TOD.dusk], v[TOD.lit], gold) * all, mix(v[TOD.dusk + 1], v[TOD.lit + 1], gold) * all, mix(v[TOD.dusk + 2], v[TOD.lit + 2], gold) * all);
      sky.mood[1] = mood.lamp; sky.mood[2] = mood.fire;
      sky.mood[3] = pack3(v[TOD.key] * side, v[TOD.key + 1] * side, v[TOD.key + 2] * side);
      sky.beam[0] = pack3(v[TOD.beam] * sun, v[TOD.beam + 1] * sun, v[TOD.beam + 2] * sun);
      // The clouds stand still on a slow device, and are simpler on a slower one.
      sky.tod[2] = (tier > 1 ? 0 : s.time * 0.012) + sky.hour * 0.8; sky.tod[3] = tier ? 1 : 0;
      // An unlit lamp shade shows its cloth by daylight.
      for (const shade of home.lamps) for (let i = 0; i < 3; i++) shade[6 + i] = LAMP[i] * (1 + 1.2 * v[TOD.day]);
    }

    function drawRoom(a) {
      const h = home, lit = mood.glow;
      sunlight();
      // The pieces that move: the fireball, the duvet and the pillow, the leaves, the shadows.
      const bob = 0.04 * Math.sin(s.time * 2.1);
      if (h.toy) {
        h.toy[0] = s.toy[0]; h.toy[1] = s.toy[1] + bob - 0.2 * pose.dim; h.toy[2] = s.toy[2];
        h.toyShade[0] = s.toy[0]; h.toyShade[2] = s.toy[2];
      }
      const tuck = pose.tuck, swell = 1 + 0.06 * tuck * a.wave;
      // Tucked in, the duvet's lobes rise into a mound over Nyro's feet and belly,
      // and breathe with it; the pillow gives under its head.
      for (let i = 0; i < h.duvet.length; i++) {
        const lobe = QUILT.lobes[i];
        h.duvet[i][0] = mix(lobe[0], lobe[2], tuck); h.duvet[i][3] = mix(lobe[1], lobe[3], tuck);
        h.duvet[i][4] = (QUILT.r + lobe[4] * tuck) * swell;
        h.duvet[i][13] = mix(QUILT.round[0], QUILT.round[1], tuck);
      }
      if (h.pillow) {
        h.pillow[4] = mix(PILLOW[1], PILLOW[2], tuck) - 0.003 * tuck * a.wave;
        h.pillow[1] = PILLOW[0] + 0.35 * h.pillow[4];
      }
      h.leaves.forEach((leaf, i) => { leaf[11] = (i - 1.5) * 0.5 + 0.25 * s.rustle * Math.sin(s.time * 17 + i * 2); });
      const high = clamp01((s.y + a.lift * SIZE) / 0.6);
      h.nyroShade[0] = s.x; h.nyroShade[2] = s.z;
      h.nyroShade[3] = 0.3 * (1 - 0.3 * high); h.nyroShade[5] = 0.26 * (1 - 0.3 * high);
      h.nyroShade[10] = 0.45 * (1 - 0.5 * high) * (1 - clamp01(s.y / 0.25));
      let at = 0;
      for (const list of [h.boxes, h.balls, h.shades]) for (const it of list) { packed.set(it, at); at += 14; }
      gl.bindBuffer(gl.ARRAY_BUFFER, instances);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, packed);

      const [dist, tilt, look] = cam.view;
      const eye = [0, look + Math.sin(tilt) * dist, Math.cos(tilt) * dist];
      const nyro = [s.x, s.y + 0.35, s.z, ((0.25 * s.heat + 0.5 * Math.min(a.blaze, 1.2)) * a.lively + 0.4 * s.pulse) * sky.v[TOD.glow]];
      // Three draws: the boxes, the balls, then the shadows blended over the floor.
      for (let i = 0; i < 3; i++) {
        const p = rooms[i];
        p.use();
        p.f("u_time", s.time);
        p.f("u_aspect", canvas.width / canvas.height);
        p.v("u_view", cam.view);
        p.v("u_lens", cam.lens);
        p.f("u_kind", i === 0 ? 1 : 0);
        if (i < 2) {
          p.f("u_level", level);
          p.f("u_glow", lit);
          p.f("u_tuck", tuck);
          p.v("u_mood", sky.mood);
          p.v("u_lamps", s.lampNow);
          p.v("u_eye", eye);
          p.v("u_nyro", nyro);
          p.v("u_beam", sky.beam);
          if (i === 0) {
            // The window is on a wall, and the walls are boxes.
            p.v("u_sky", sky.window);
            p.v("u_tod", sky.tod);
          }
        } else {
          gl.enable(gl.BLEND);
          gl.depthMask(false);
        }
        gl.bindVertexArray(i === 0 ? boxVao : i === 1 ? ballVao : shadeVao);
        gl.drawElementsInstanced(gl.TRIANGLES, (i ? BALL : CUBE).idx.length, gl.UNSIGNED_SHORT, 0, (i === 0 ? h.boxes : i === 1 ? h.balls : h.shades).length);
      }
    }

    // One soft disc of light at a point, facing the camera.
    function disc(at, radius, gain, tint) {
      sparks.f("u_mode", 6);
      sparks.v("u_c", at);
      sparks.f("u_rad", radius);
      sparks.f("u_gain", gain);
      sparks.v("u_tint", tint);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }

    function draw() {
      if (lost) return;
      const q = TIERS[tier];
      const dpr = Math.min(devicePixelRatio || 1, q.dpr);
      const w = Math.round(canvas.clientWidth * dpr), h = Math.round(canvas.clientHeight * dpr);
      if (!w || !h) return;
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      const a = figure();
      a.scale = cam.scale;
      a.pos = room ? [s.x, s.y + 0.6 * SIZE, s.z] : FLAT.pos;
      const aspect = w / h;
      // Point sizes follow the model's size on screen.
      const px = room ? ((dpr * h) / 520) * SIZE * (cam.lens[0] / Math.max(aspect, cam.lens[1])) * aspect / (2 * cam.view[0] * 0.4) : (dpr * h) / 520;
      const triangles = () => gl.drawElements(gl.TRIANGLES, BODY.idx.length, gl.UNSIGNED_SHORT, 0);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

      if (room) {
        drawRoom(a);
        // Still blending, depth read only: the glow of the lamps and the toy, then fireflies.
        frameUniforms(sparks, FLAT);
        sparks.f("u_px", px / SIZE);
        gl.bindVertexArray(sparkVao);
        disc([-1.95, 0.98, 0.5], 0.6, 0.4 * s.lampNow[0], [1, 0.74, 0.42]);
        disc([2.0, 0.98, -0.15], 0.6, 0.4 * s.lampNow[1], [1, 0.74, 0.42]);
        // By day the glows are fainter, and the fireflies are gone until dusk.
        const faint = sky.v[TOD.glow], dusk = sky.v[TOD.flies];
        if (home.toy) disc([home.toy[0], home.toy[1], home.toy[2]], 0.3, 0.5 * (0.3 + 0.7 * mood.glow) * faint, [1, 0.58, 0.14]);
        if (home.screen) disc(home.screen, 0.34, 0.1 + 0.14 * (1 - sky.v[TOD.day]), [0.62, 0.74, 1.0]);
        const flies = Math.round(q.flies * mix(1, 0.25 + 0.4 * heat, pose.dim) * Math.min(1, dusk * 2));
        if (flies) {
          sparks.f("u_mode", 9);
          sparks.f("u_gain", 0.9 * dusk);
          sparks.v("u_tint", [0.95, 0.9, 0.45]);
          gl.drawArrays(gl.POINTS, 0, flies);
        }
        if (aura) {
          // The aura: its own pass, in the flame's colours. Off, none of this runs.
          const glow = (0.3 + 0.7 * a.lively) * (0.75 + 0.25 * Math.sin(s.time * 1.7)) + 0.9 * s.pulse;
          frameUniforms(sparks, a);
          sparks.f("u_px", px);
          disc([0, -0.12, 0], (1.25 + 0.5 * s.pulse) * SIZE, 0.34 * glow * faint, [1, 0.52, 0.12]);
          if (q.motes) {
            sparks.f("u_mode", 7);
            sparks.f("u_age", s.pulse);
            sparks.f("u_gain", 0.8 * glow * faint);
            gl.drawArrays(gl.POINTS, 0, q.motes);
          }
        }
        gl.depthMask(true);
        gl.disable(gl.BLEND);
      }

      frameUniforms(mesh, a);
      mesh.f("u_heat", s.heat);
      mesh.f("u_squash", a.squash);
      mesh.f("u_open", a.open);
      mesh.f("u_lid", a.lid);
      mesh.f("u_doze", a.doze);
      mesh.f("u_lod", tier ? 1 : 0);
      mesh.f("u_smile", a.smile);
      mesh.f("u_joy", a.joy);
      mesh.f("u_blaze", a.blaze);
      mesh.f("u_squint", a.squint);
      mesh.f("u_blush", a.blush);
      mesh.f("u_lean", a.lean);
      mesh.f("u_level", level);
      mesh.v("u_look", [s.look[0] * pose.gaze, s.look[1] * pose.gaze]);
      mesh.f("u_part", 0);
      gl.bindVertexArray(meshVao);

      // The blaze burns behind the body: see-through shells, outer first.
      if (a.blaze > 0.01) {
        gl.depthMask(false);
        gl.enable(gl.BLEND);
        for (const layer of q.shells) { mesh.f("u_layer", layer); triangles(); }
        gl.depthMask(true);
        gl.disable(gl.BLEND);
      }

      mesh.f("u_layer", 0);
      triangles();
      mesh.f("u_part", 1);
      const limbs = [
        [[0.2, 0.04 + a.footR[0], 0.1 + a.footR[1]], FOOT], [[-0.2, 0.04 + a.footL[0], 0.1 + a.footL[1]], FOOT],
        [[0.5 + a.armOut, 0.36 + a.armR, 0.05], ARM], [[-0.5, 0.36 + a.armL, 0.05], ARM],
      ];
      for (const [c, r] of limbs) { mesh.v("u_c", c); mesh.v("u_r", r); triangles(); }

      gl.enable(gl.BLEND);
      gl.depthMask(false);
      frameUniforms(sparks, a);
      sparks.f("u_heat", s.heat * a.lively);
      sparks.f("u_px", px);
      gl.bindVertexArray(sparkVao);
      // The embers that circle pass behind the body, so they keep the depth test.
      if (level > 0 && a.lively > 0.2) {
        sparks.f("u_mode", 3);
        sparks.f("u_count", level);
        gl.drawArrays(gl.POINTS, 0, level);
      }
      if (!room) gl.disable(gl.DEPTH_TEST);
      if (a.lively > 0.2) {
        sparks.f("u_mode", 0);
        // In the room the sparks thin out by daylight.
        gl.drawArrays(gl.POINTS, 0, Math.round((a.happy ? SPARKS : 24) * q.part * (sky ? 0.4 + 0.6 * sky.v[TOD.flies] : 1)));
      }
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
      if (s.ring >= 0) {
        sparks.f("u_mode", 4);
        sparks.f("u_age", s.ring);
        sparks.f("u_count", SPARKS);
        gl.drawArrays(gl.POINTS, 0, SPARKS);
      }
      if (s.rain >= 0) {
        sparks.f("u_mode", 5);
        sparks.f("u_age", s.rain);
        gl.drawArrays(gl.POINTS, 0, SPARKS);
      }
      if (room && pose.doze > 0.5) {
        sparks.f("u_mode", 8);
        sparks.v("u_c", [0.05, -0.15, 0.45]);
        sparks.f("u_gain", clamp01(pose.doze * 2 - 1));
        gl.drawArrays(gl.POINTS, 0, 3);
      }
      gl.depthMask(true);
      gl.disable(gl.BLEND);
      if (room) track();
    }

    // The speech bubble follows Nyro about the room.
    let said = [-99, -99];
    function track() {
      const at = nyroOnScreen();
      if (Math.abs(at.x - said[0]) < 2 && Math.abs(at.y - said[1]) < 2) return;
      said = [at.x, at.y];
      host.style.setProperty("--nyro-x", `${Math.round(at.x)}px`);
      host.style.setProperty("--nyro-y", `${Math.round(at.y)}px`);
      host.style.setProperty("--nyro-r", `${Math.round(at.unit * 0.45)}px`);
    }

    // ---- The loop ----
    let last = 0, raf = 0, slow = 0, frames = 0, resumed = true;
    const watchers = [];
    function stop() {
      if (!live.delete(pet)) return;
      cancelAnimationFrame(raf);
      raf = 0;
      clearTimeout(sayTimer);
      listeners.abort();
      watchers.forEach((w) => w.disconnect());
      if (room && !login && !locked && now.name !== "wake" && s.y === 0) lastSpot = { x: s.x, z: s.z, face: s.face };
      owned.forEach((drop) => drop());
      owned = [];
      const lose = gl.getExtension("WEBGL_lose_context");
      if (lose) lose.loseContext();
    }
    // Slow frames, measured over sixty of them, step the quality down. It never steps back up.
    function tune(seconds) {
      // The first frame after a pause measures the pause, not the device.
      if (resumed) { resumed = false; return; }
      slow += Math.min(seconds, 0.25);
      if (++frames < 60) return;
      if (slow / frames > 0.024 && tier < TIERS.length - 1) tier++;
      slow = 0; frames = 0;
    }
    function frame(time) {
      raf = 0;
      // The dashboard was swapped out: free the GL context.
      if (!canvas.isConnected) { stop(); return; }
      const seconds = (time - last) / 1000 || 0;
      last = time;
      // The hour, from the clock itself: on coming back, and about once a minute.
      if (sky && !sky.fixed && (resumed || time - sky.readAt > 60000)) { sky.readAt = time; sky.to = clockHour(); }
      tune(seconds);
      step(Math.max(0, Math.min(seconds, 0.05)));
      draw();
      if (s.visible && !document.hidden && !lost) raf = requestAnimationFrame(frame);
    }
    function wake() {
      if (lost) return;
      if (still) { draw(); return; }
      if (!raf && s.visible && !document.hidden) { last = performance.now(); resumed = true; raf = requestAnimationFrame(frame); }
    }
    const pet = { stop, wake, gone: () => !canvas.isConnected, setAura: (value) => { aura = value; wake(); } };
    live.add(pet);

    on(canvas, "webglcontextlost", (e) => { e.preventDefault(); lost = true; cancelAnimationFrame(raf); raf = 0; });
    on(canvas, "webglcontextrestored", () => {
      try { build(); lost = false; wake(); } catch (err) { host.classList.add("no-gl"); }
    });

    // ---- Pointer ----
    const local = (e) => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    const overNyro = (x, y) => { const at = nyroOnScreen(); return Math.hypot(x - at.x, y - at.y) < at.unit * 0.42; };
    function spotAt(x, y) {
      if (home.toy) {
        const toy = toScreen(home.toy[0], home.toy[1], home.toy[2]);
        if (Math.hypot(x - toy.x, y - toy.y) < toy.unit * 0.17) return "toy";
      }
      for (const name in spots) {
        const at = toScreen(...spots[name].at);
        if (Math.hypot(x - at.x, y - at.y) < at.unit * spots[name].r) return name;
      }
      return "";
    }
    // Asleep: a touch gets a sleepy shuffle and the line Nyro says, never a wake-up.
    function shh() {
      s.shh = 1;
      host.classList.add("shh");
      clearTimeout(sayTimer);
      sayTimer = setTimeout(() => host.classList.remove("shh"), 2400);
    }
    // Alone on the page and cold: a touch wakes Nyro for a few seconds.
    function rouse() { if (!room && s.heat < 0.12) s.wake = 4; }

    on(canvas, "pointerdown", (e) => {
      if (room) {
        if (!awake()) { shh(); return; }
        if (still) return;
        const [x, y] = local(e);
        s.press = { x, y, on: overNyro(x, y) ? "nyro" : spotAt(x, y) };
        s.moved = 0;
        if (s.press.on === "nyro") canvas.setPointerCapture(e.pointerId);
        return;
      }
      s.drag = { x: e.clientX, y: e.clientY, t: performance.now() };
      s.moved = 0;
      s.spinV = 0;
      canvas.setPointerCapture(e.pointerId);
      rouse();
    });
    on(canvas, "pointermove", (e) => {
      if (room) {
        if (!awake() || still) return;
        const [x, y] = local(e);
        const onNyro = overNyro(x, y);
        if (!s.press) {
          // Stroking Nyro (the pointer rubbing over its body) makes it melt.
          host.classList.toggle("over-nyro", onNyro);
          host.classList.toggle("over-spot", !onNyro && spotAt(x, y) !== "");
          if (onNyro) {
            s.petting += (Math.abs(e.movementX) + Math.abs(e.movementY)) / 500;
            if (s.petting > 1 && s.love < 0) { s.petting = 0; play("interact", moves.pet()); }
          }
          return;
        }
        s.moved += Math.abs(x - s.press.x) + Math.abs(y - s.press.y);
        s.press.x = x; s.press.y = y;
        if (s.press.on === "nyro" && s.moved > 6 && !s.carrying && go("interact", carry())) s.carrying = true;
        if (s.carrying) s.carryTo = toFloor(x, y + nyroOnScreen().unit * 0.3) || s.carryTo;
        return;
      }
      if (!s.drag) {
        const r = canvas.getBoundingClientRect();
        const dx = (e.clientX - r.left - r.width / 2) / r.height, dy = (e.clientY - r.top) / r.height - 0.6;
        if (Math.abs(dx) < 0.2 && Math.abs(dy) < 0.24 && s.heat > 0.12) {
          s.petting += (Math.abs(e.movementX) + Math.abs(e.movementY)) / 500;
          if (s.petting > 1 && s.love < 0) { s.petting = 0; play("interact", moves.pet()); }
        }
        return;
      }
      const t = performance.now();
      const dx = e.clientX - s.drag.x, dy = e.clientY - s.drag.y;
      s.moved += Math.abs(dx) + Math.abs(dy);
      s.turn += dx * 0.012;
      s.spinV = (dx * 0.012) / Math.max((t - s.drag.t) / 1000, 0.008);
      s.tilt = Math.max(-0.35, Math.min(0.4, s.tilt + dy * 0.006));
      s.drag = { x: e.clientX, y: e.clientY, t };
      if (still) draw();
    });
    on(canvas, "pointerup", () => {
      if (room) {
        const press = s.press;
        s.press = null;
        if (s.carrying) { s.carrying = false; return; }
        if (!press || s.moved >= 6 || !awake()) return;
        // A tap: on Nyro a hop with a full turn, on a thing a visit, on the floor "come here".
        if (press.on === "nyro") play("interact", moves.tap());
        else if (press.on === "toy") play("interact", chase());
        else if (press.on) play("interact", visit(press.on));
        else {
          const at = toFloor(press.x, press.y);
          if (at && Math.abs(at[0]) < BOUNDS.x + 0.3 && at[1] > BOUNDS.back - 0.2 && at[1] < BOUNDS.front + 0.6) {
            const [x, z] = free(at[0], at[1]);
            play("interact", comeTo(x, z));
          }
        }
        return;
      }
      // A tap, not a drag: a hop with a full turn.
      if (s.drag && s.moved < 6) { s.spinV = 0; play("interact", moves.tap()); }
      else if (s.drag && performance.now() - s.drag.t > 80) s.spinV = 0;
      s.spinV = Math.max(-14, Math.min(14, s.spinV));
      s.drag = null;
    });
    on(canvas, "pointercancel", () => { s.drag = null; s.press = null; s.carrying = false; s.spinV = 0; });
    on(canvas, "dblclick", (e) => {
      if (room && !overNyro(...local(e))) return;
      play("interact", moves.cheer());
    });
    // Nyro looks at the pointer while it is over the stage: the eyes and a small turn of the head.
    on(stage, "pointermove", (e) => {
      if (!awake()) return;
      const r = (room ? canvas : stage).getBoundingClientRect();
      const at = room ? nyroOnScreen() : { x: r.width / 2, y: r.height / 2 };
      s.lookTo = [within((e.clientX - r.left - at.x) / (r.width / 2), 1), within((at.y - (e.clientY - r.top)) / (r.height / 2), 1)];
    });
    on(stage, "pointerenter", () => { s.hover = true; });
    on(stage, "pointerleave", () => {
      s.lookTo = [0, 0];
      s.hover = false;
      host.classList.remove("over-nyro", "over-spot");
    });
    // The buttons beside the model.
    on(stage, "click", (e) => {
      const button = e.target.closest("[data-pet-act]");
      if (!button || !moves[button.dataset.petAct]) return;
      if (!awake()) { shh(); return; }
      rouse();
      play("interact", moves[button.dataset.petAct]());
    });

    // ---- Where this render starts ----
    if (still) {
      // Reduced motion: one quiet pose, and no walking about.
      Object.assign(want, REST);
      if (room && locked) { inBed(); sleepPose(); }
      settle(-1);
    } else if (room && locked) {
      // Still locked since the last render: already in bed. Otherwise the walk there.
      if (wasLocked) { s.age = 1; inBed(); }
      go("sleep", sleep(wasLocked));
    } else if (waking) {
      s.age = 1;
      go("wake", wakeUp());
    } else {
      if (room && lastSpot) { s.x = lastSpot.x; s.z = lastSpot.z; s.face = lastSpot.face; s.age = 1; }
      // A new level, or warmer than the last time this tab drew it (a send went through).
      if (leveledUp && room) go("celebrate", after(0.9, celebrate()));
      else if (warmer) go("celebrate", after(0.9, moves.cheer()));
    }
    if (room) lastSpot = null;

    const seen = new IntersectionObserver((entries) => { s.visible = entries[0].isIntersecting; wake(); });
    seen.observe(canvas);
    const sized = new ResizeObserver(wake);
    sized.observe(canvas);
    watchers.push(seen, sized);
    wake();
  }

  function init() {
    // The dashboard arrives by an htmx swap: let go of the pets that left with the old one.
    live.forEach((pet) => { if (pet.gone()) pet.stop(); });
    document.querySelectorAll("[data-pet]:not([data-pet-on])").forEach((host) => {
      host.dataset.petOn = "1";
      try { streakPet(host); } catch (err) { host.classList.add("no-gl"); }
    });
  }
  window.addEventListener("DOMContentLoaded", init);
  // The dashboard arrives by an htmx swap when a tab is clicked or a send ends.
  document.addEventListener("htmx:afterSettle", init);

  // Settings switches the aura on and off.
  window.addEventListener("nyro:aura", (e) => {
    const value = !e.detail || e.detail.on !== false;
    live.forEach((pet) => pet.setAura(value));
  });

  // One listener for every pet. Back after a long time away, the day may have
  // turned: ask the server again, which alone decides whether Nyro is locked.
  let hiddenAt = 0;
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { hiddenAt = Date.now(); return; }
    const away = hiddenAt ? Date.now() - hiddenAt : 0;
    hiddenAt = 0;
    live.forEach((pet) => pet.wake());
    if (away >= STALE_MS && location.pathname === "/" && window.htmx && document.querySelector("[data-pet][data-locked]")) {
      window.htmx.ajax("GET", "/", { target: "#main", select: "#main", swap: "outerHTML" });
    }
  });
})();
