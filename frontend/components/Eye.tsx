"use client";

import { useEffect, useRef } from "react";

export type Mood = "asleep" | "calm" | "busy" | "asking" | "alarm";

const MOODS = {
  asleep: { tint: [0.5, 0.75, 0.95], lids: 0.02, pupil: 0.35, speed: 0 },
  calm: { tint: [0.72, 0.9, 1], lids: 0.82, pupil: 0.3, speed: 0.1 },
  busy: { tint: [0.16, 0.66, 1], lids: 0.88, pupil: 0.22, speed: 1.6 }, // blue: the agent
  asking: { tint: [0.42, 1, 0.06], lids: 1, pupil: 0.34, speed: 0 }, // green: your turn
  alarm: { tint: [1, 0.16, 0.3], lids: 1.05, pupil: 0.17, speed: 0 }, // red: the guard
};

/**
 * The Sentinel. Its look follows what the agent is doing, and `used` (0 to 1) fills the ring around the iris with the
 * share of its steps it has used. It's only decoration: whatever it shows must also be written next to it.
 */
export default function Eye({ mood, used = 0, className }: { mood: Mood; used?: number; className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const eye = useRef<ReturnType<typeof open>>(null);

  useEffect(() => {
    eye.current = open(canvas.current!);
    return eye.current?.stop;
  }, []);
  useEffect(() => eye.current?.show(mood, used), [mood, used]);

  return <canvas ref={canvas} aria-hidden="true" className={className} />;
}

const SHADER = `
precision highp float;
uniform vec2 size, gaze; uniform vec3 tint; uniform float unit, cell, time, lids, pupil, turn, used, glitch;

float random(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(random(i), random(i + vec2(1, 0)), f.x), mix(random(i + vec2(0, 1)), random(i + 1.), f.x), f.y);
}
float line(float distance, float width) { return 1. - smoothstep(width * .4, width, abs(distance)); }

vec3 eye(vec2 p) {
  const float W = 1.75; // half its width
  float x = abs(p.x), arch = pow(max(0., 1. - x * x / (W * W)), .72);
  float upper = lids * arch, lower = -.84 * lids * arch;
  vec3 c = vec3(0);
  if (x < W && p.y < upper && p.y > lower) {
    vec2 q = p - gaze * vec2(.62, .26);
    float r = length(q) / .72, angle = atan(q.y, q.x) / 6.28318;
    vec2 ray = q / max(length(q), .001);
    c = vec3(.8, .95, 1.15) * (.13 + .12 * noise(p * vec2(5., 11.))) * smoothstep(W, .2, length(p * vec2(1., 1.35)));
    c += tint * .9 * step(1.1, r) * step(r, 1.2) * step(.5, fract(angle * 60. + turn));
    c += .95 * step(1.27, r) * step(r, 1.33) * step(fract(.25 - angle), used);
    if (r < 1.) {
      float fibre = smoothstep(.22, .8, .55 * noise(ray * 9. + 7.) + .45 * noise(ray * 24. + r * 1.6 + 3.));
      float iris = smoothstep(pupil, pupil + .1, r) * (1. - smoothstep(.8, 1., r));
      c = tint * iris * (.18 + 1.35 * fibre) + tint * 1.1 * line(r - .94, .08);
      c += mix(tint, vec3(1), .65) * iris * (1. - smoothstep(pupil + .02, pupil + .34, r)) * (.35 + fibre);
      vec2 pane = abs(q - vec2(-.2, .24)); // a window mirrored in it
      c = max(c, vec3(step(pane.x, .11) * step(pane.y, .11) * step(.02, pane.x) * step(.02, pane.y)));
    }
    c *= .25 + .75 * smoothstep(0., .5, upper - p.y); // shadow of the lid
  }
  // The lids run out into points, like blades
  float beyond = max(0., x - W), blade = smoothstep(1.15, 0., beyond) * step(beyond, 1.14);
  float metal = .6 + .4 * sin(p.x * 3.1 + 1.2) * sin(p.x * 1.3);
  float top = p.y - upper - .30 * pow(beyond, 1.25), bottom = p.y - lower + .16 * pow(beyond, 1.1);
  c += vec3(.95, .98, 1.) * 1.25 * line(top - .035, .06 * blade + .001) * metal * blade;
  c += vec3(.8, .9, 1.) * .85 * line(bottom + .02, .04 * blade + .001) * metal * blade;
  float crease = p.y - (lids * .8 + .42) * pow(max(0., 1. - x * x / 4.6), .8);
  return c + vec3(.7, .8, .95) * .55 * line(crease, .035) * smoothstep(1.9, .7, x);
}

float threshold(vec2 p) { // ordered dithering: few levels of brightness look like many
  vec2 low = mod(p, 2.), high = floor(mod(p, 4.) / 2.);
  return (mod(low.x * 2. + low.y * 3., 4.) * 4. + mod(high.x * 2. + high.y * 3., 4.) + .5) / 16.;
}

void main() {
  vec2 lamp = floor(gl_FragCoord.xy / cell), inside = fract(gl_FragCoord.xy / cell);
  vec2 p = ((lamp + .5) * cell - size * .5) / unit;
  float torn = step(.55, random(vec2(floor(lamp.y / 5.), floor(time * 11.))));
  p.x += glitch * torn * .9 * (random(vec2(floor(lamp.y / 3.), floor(time * 18.))) - .5);
  vec2 split = vec2(.012 + glitch * .07, 0);
  vec3 c = clamp(vec3(eye(p + split).r, eye(p).g, eye(p - split).b), 0., 1.);
  c = floor(c * 5. + threshold(lamp)) / 5.;
  float third = inside.x * 3.; // every lamp is a red, a green and a blue stripe, like on a real screen
  float lit = step(.14, fract(third)) * step(.18, inside.y); // dark gaps between the lamps
  vec3 stripe = lit * vec3(step(third, 1.), step(1., third) * step(third, 2.), step(2., third));
  gl_FragColor = vec4(c * (.46 + 1.2 * stripe) * mix(lit, 1., .24), 1);
}`;

/** Whole pixels, and as many for the red stripe as for the green and the blue one. Otherwise white looks pink. */
const lampSize = (wanted: number) => (wanted < 3.5 ? 3 : wanted < 5 ? 4 : 3 * Math.round(wanted / 3));

function open(canvas: HTMLCanvasElement) {
  const gl = canvas.getContext("webgl", { alpha: false, antialias: false, powerPreference: "low-power" });
  if (!gl) return null;

  let program: WebGLProgram;
  function prepare(gl: WebGLRenderingContext) {
    program = gl.createProgram();
    for (const [type, source] of [
      [gl.VERTEX_SHADER, "attribute vec2 corner; void main() { gl_Position = vec4(corner, 0, 1); }"],
      [gl.FRAGMENT_SHADER, SHADER],
    ] as const) {
      const shader = gl.createShader(type)!;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); // one triangle covers it all
    const corner = gl.getAttribLocation(program, "corner");
    gl.enableVertexAttribArray(corner);
    gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0);
  }
  prepare(gl);
  const set = (name: string, ...values: number[]) => {
    const place = gl.getUniformLocation(program, name);
    if (values.length === 3) gl.uniform3fv(place, values);
    else if (values.length === 2) gl.uniform2fv(place, values);
    else gl.uniform1f(place, values[0]);
  };

  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const now = { tint: [...MOODS.asleep.tint], lids: 0, pupil: 0.35, gaze: [0, 0], turn: 0, used: 0, glitch: 0 };
  let mood: Mood = "asleep";
  let used = 0;
  let density = 1; // pixels of the canvas per CSS pixel
  let look = [0, 0];
  let frame = 0;
  let last = 0;
  let nextLook = 0;
  let nextBlink = 3000;

  function paint(time: number, ease: number) {
    const goal = MOODS[mood];
    const towards = (from: number, to: number) => from + (to - from) * ease;
    if (mood === "busy" && time > nextLook) {
      look = [Math.random() * 1.7 - 0.85, Math.random() - 0.5]; // it reads
      nextLook = time + 250 + Math.random() * 700;
    }
    if (time > nextBlink + 130) nextBlink = time + 2500 + Math.random() * 5000;
    const blinks = ease < 1 && time > nextBlink && mood !== "alarm";
    now.tint = now.tint.map((value, i) => towards(value, goal.tint[i]));
    now.lids = towards(now.lids, blinks ? 0.02 : goal.lids);
    now.pupil = towards(now.pupil, goal.pupil);
    now.gaze = now.gaze.map((value, i) => towards(value, mood === "asleep" || ease === 1 ? 0 : look[i]));
    now.used = towards(now.used, used);
    now.glitch = towards(now.glitch, 0);
    now.turn += (goal.speed * (time - last)) / 1000;
    set("size", canvas.width, canvas.height);
    const unit = Math.min(canvas.height * 0.37, canvas.width / 5.6); // so it always fits
    set("unit", unit);
    set("cell", lampSize(Math.min(4.5 * density, unit / 34))); // a small eye needs finer lamps
    set("time", time / 1000);
    set("tint", ...now.tint);
    set("gaze", ...now.gaze);
    for (const name of ["lids", "pupil", "turn", "used", "glitch"] as const) set(name, now[name]);
    gl!.viewport(0, 0, canvas.width, canvas.height);
    gl!.drawArrays(gl!.TRIANGLES, 0, 3);
    last = time;
  }

  function loop(time: number) {
    frame = requestAnimationFrame(loop);
    if (time - last > 30) paint(time, 1 - Math.exp(-Math.min(time - last, 100) / 130));
  }
  function wake(visible: boolean) {
    cancelAnimationFrame(frame);
    if (!visible) return;
    if (calm.matches) paint(performance.now(), 1); // one still picture
    else frame = requestAnimationFrame(loop);
  }

  const follow = (e: PointerEvent) => {
    if (mood === "busy") return;
    const box = canvas.getBoundingClientRect();
    look = [
      (e.clientX - box.x - box.width / 2) / (innerWidth / 2),
      (box.y + box.height / 2 - e.clientY) / (innerHeight / 2),
    ].map((value) => Math.max(-1, Math.min(1, value)));
  };
  const seen = new IntersectionObserver(([entry]) => wake(entry.isIntersecting));
  // As many pixels as the screen really has. Anything else would blur the lamps.
  const sized = new ResizeObserver(([entry]) => {
    const exact = entry.devicePixelContentBoxSize?.[0];
    canvas.width = exact?.inlineSize ?? Math.round(entry.contentRect.width * devicePixelRatio);
    canvas.height = exact?.blockSize ?? Math.round(entry.contentRect.height * devicePixelRatio);
    density = canvas.width / Math.max(1, entry.contentRect.width);
    paint(performance.now(), calm.matches ? 1 : 0);
  });
  seen.observe(canvas);
  try {
    sized.observe(canvas, { box: "device-pixel-content-box" });
  } catch {
    sized.observe(canvas); // Safari
  }
  addEventListener("pointermove", follow, { passive: true });
  // The graphics card can forget everything, for example when the computer wakes up
  const lost = (e: Event) => e.preventDefault(); // or the browser never gives it back
  const back = () => {
    prepare(gl);
    paint(performance.now(), 1);
  };
  canvas.addEventListener("webglcontextlost", lost);
  canvas.addEventListener("webglcontextrestored", back);

  return {
    show(next: Mood, share: number) {
      if (next === "alarm" && mood !== next && !calm.matches) now.glitch = 1;
      mood = next;
      used = share;
      if (calm.matches) paint(performance.now(), 1);
    },
    stop() {
      cancelAnimationFrame(frame);
      seen.disconnect();
      sized.disconnect();
      removeEventListener("pointermove", follow);
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("webglcontextrestored", back);
      // A browser only keeps about 16 of these pictures, so give this one back. If React only pretended to remove it
      // (it does that while developing), it's still on the page.
      setTimeout(() => canvas.isConnected || gl.getExtension("WEBGL_lose_context")?.loseContext());
    },
  };
}
