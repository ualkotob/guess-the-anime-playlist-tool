"""The shared drawing pad on the player page, for party games where one player draws (Fan Art, Abridged's Sketch
stage): the canvas, the tools (palette, brush sizes, shapes, bucket, eraser, undo, redo, clear), sending the strokes,
and showing the drawing to everyone else as it's drawn. Any change here reaches every game that draws.

A game puts BOARD and TOOLS in its panel, adds css(its panel's selector) to its style, and calls
SketchPad.create({...}) from its script; SCRIPT goes on the page once, after party_html.

The drawing goes up as strokes, never as an image: the artist's page sends each stroke when it's finished (every
few seconds in a batch on HTTP polling, where each message is a request), and the others get the strokes they're
missing from the server, apart from the player views (sketch_relay). The drawing is on the screen, so for everyone
but the artist it's hidden until they open it (the page remembers, for every game), and only pages that have it
open get the strokes."""

import json

from _app_scripts.queue_round.sketch_ink import BUCKET_SIZE, CANVAS, ERASER, FILL_SIZE, MOST_INK, MOST_OPS, MOST_POINTS, PALETTE, SIZES


_CSS = r"""
  __SCOPE__ .fa-board { position: relative; width: 100%; max-width: 520px; aspect-ratio: 1; margin: 12px auto 0;
    background: #fff; border-radius: 6px; overflow: hidden; user-select: none; -webkit-user-select: none }
  __SCOPE__ .fa-board[data-drawing="true"] { cursor: crosshair; touch-action: none; box-shadow: 0 0 0 2px #3a7abf }
  __SCOPE__ .fa-board canvas { display: block; width: 100%; height: 100% }
  __SCOPE__ .fa-full { position: absolute; left: 8px; right: 8px; bottom: 8px; margin: 0; padding: 6px 8px; border-radius: 6px;
    background: rgba(0, 0, 0, .75); color: #fff; font-size: .85em; text-align: center }
  __SCOPE__ .fa-tools { max-width: 520px; margin: 10px auto 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px }
  __SCOPE__ .fa-palette { display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px }
  __SCOPE__ .fa-swatch { aspect-ratio: 1; min-height: 32px; border: 2px solid #444; border-radius: 6px; cursor: pointer; padding: 0 }
  __SCOPE__ .fa-swatch[aria-pressed="true"] { border-color: #fff; box-shadow: 0 0 0 2px #3a7abf }
  /* One row under the palette, so Undo and Clear show with the canvas: the brush sizes narrow to fit. */
  __SCOPE__ .fa-tool-row { display: flex; gap: 6px; align-items: stretch }
  __SCOPE__ .fa-tool { min-width: 44px; min-height: 44px; padding: 6px 8px; background: #222; border: 1px solid #444;
    border-radius: 6px; color: #ddd; font: inherit; font-size: .9em; cursor: pointer; display: grid; place-items: center }
  __SCOPE__ .fa-tool:hover:not(:disabled) { background: #2a2a2a; color: #fff }
  __SCOPE__ .fa-tool:disabled { opacity: .45; cursor: default }
  __SCOPE__ .fa-tool[aria-pressed="true"] { border-color: #3a7abf; background: #1d2a3a; color: #fff }
  __SCOPE__ .fa-tool .fa-dot { display: block; border-radius: 50%; background: currentColor }
  __SCOPE__ .fa-shapes { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px }
  __SCOPE__ .fa-shapes .fa-tool { min-width: 0; padding: 5px 3px; gap: 3px; min-height: 46px; text-align: center }
  __SCOPE__ .fa-icon { display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 20px;
    font-family: "Segoe UI Symbol", sans-serif; font-size: 23px; line-height: 1; color: #eee }
  __SCOPE__ .fa-icon-label { font-size: .85em; line-height: 1.1 }
  __SCOPE__ .fa-icon-line::before { content: ''; width: 23px; height: 2px; background: currentColor; border-radius: 2px;
    transform: rotate(-45deg) }
  __SCOPE__ .fa-icon-box::before, __SCOPE__ .fa-icon-oval::before { content: ''; width: 19px; height: 14px;
    box-sizing: border-box; border: 2px solid currentColor; border-radius: 1px }
  __SCOPE__ .fa-icon-oval::before { border-radius: 50% }
  __SCOPE__ .fa-icon-filled::before { background: currentColor }
  __SCOPE__ .fa-icon-eraser::before { content: ''; width: 17px; height: 11px; border: 2px solid currentColor;
    box-sizing: border-box; border-radius: 2px; transform: rotate(-40deg);
    background: linear-gradient(90deg, transparent 0 52%, currentColor 52% 100%) }
  __SCOPE__ .fa-edits :is(.fa-undo, .fa-redo) { display: flex; gap: 4px; align-items: center; justify-content: center }
  __SCOPE__ .fa-board[data-bucket="true"] { cursor: copy }
  @container party-content (max-width: 600px) {
    __SCOPE__ .fa-edits :is(.fa-undo, .fa-redo) .fa-icon-label { display: none }
  }
  __SCOPE__ .fa-sizes { display: flex; gap: 4px; flex: 0 1 auto; min-width: 0 }
  __SCOPE__ .fa-sizes .fa-tool { flex: 0 1 auto; width: 44px; min-width: 30px; padding: 6px 0 }
  __SCOPE__ .fa-eraser, __SCOPE__ .fa-edits { flex: none }
  __SCOPE__ .fa-clear { min-width: 56px }       /* room for "Sure?" too */
  __SCOPE__ .fa-edits { display: flex; gap: 6px; margin-left: auto }
  @container party-content (max-width: 340px) { __SCOPE__ .fa-tool-row { flex-wrap: wrap } }
  __SCOPE__ .fa-clear[data-armed="true"] { border-color: #a96c60; background: #3d2725; color: #ffe1db }"""


def css(scope):
    """The pad's style, for the panel the selector names (an id, so it outranks the page's own button styles)."""
    return _CSS.replace("__SCOPE__", scope)


BOARD = ('<div class="fa-board" hidden><canvas aria-label="The drawing"></canvas>'
         '<p class="fa-full" hidden>The canvas is full. Undo or clear to keep drawing.</p></div>')

TOOLS = r"""<div class="fa-tools" hidden>
        <div class="fa-palette" role="group" aria-label="Colours"></div>
        <div class="fa-shapes" role="group" aria-label="Drawing tool">
          <button type="button" class="fa-tool" data-tool="brush" aria-pressed="true" title="Brush"><span class="fa-icon" aria-hidden="true">&#9998;</span><span class="fa-icon-label">Brush</span></button>
          <button type="button" class="fa-tool" data-tool="line" aria-pressed="false" title="Line"><span class="fa-icon fa-icon-line" aria-hidden="true"></span><span class="fa-icon-label">Line</span></button>
          <!-- Lucide paint-bucket (0.562.0), https://lucide.dev/icons/paint-bucket
          ISC License
          Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2023 as part of Feather (MIT). All other copyright (c) for Lucide are held by Lucide Contributors 2025.
          Permission to use, copy, modify, and/or distribute this software for any
          purpose with or without fee is hereby granted, provided that the above
          copyright notice and this permission notice appear in all copies.
          THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
          WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
          MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
          ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
          WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
          ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
          OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE. -->
          <button type="button" class="fa-tool" data-tool="bucket" aria-pressed="false" title="Paint bucket" aria-label="Paint bucket">
            <svg class="fa-icon" aria-hidden="true" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"
              fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M11 7 6 2" />
              <path d="M18.992 12H2.041" />
              <path d="M21.145 18.38A3.34 3.34 0 0 1 20 16.5a3.3 3.3 0 0 1-1.145 1.88c-.575.46-.855 1.02-.855 1.595A2 2 0 0 0 20 22a2 2 0 0 0 2-2.025c0-.58-.285-1.13-.855-1.595" />
              <path d="m8.5 4.5 2.148-2.148a1.205 1.205 0 0 1 1.704 0l7.296 7.296a1.205 1.205 0 0 1 0 1.704l-7.592 7.592a3.615 3.615 0 0 1-5.112 0l-3.888-3.888a3.615 3.615 0 0 1 0-5.112L5.67 7.33" />
            </svg><span class="fa-icon-label">Bucket</span>
          </button>
          <button type="button" class="fa-tool fa-eraser" aria-pressed="false" title="Eraser"><span class="fa-icon fa-icon-eraser" aria-hidden="true"></span><span class="fa-icon-label">Eraser</span></button>
          <button type="button" class="fa-tool" data-tool="rectangle" aria-label="Outline rectangle" aria-pressed="false" title="Outline rectangle"><span class="fa-icon fa-icon-box" aria-hidden="true"></span><span class="fa-icon-label">Box</span></button>
          <button type="button" class="fa-tool" data-tool="rectangle-filled" aria-label="Filled rectangle" aria-pressed="false" title="Filled rectangle"><span class="fa-icon fa-icon-box fa-icon-filled" aria-hidden="true"></span><span class="fa-icon-label">Filled box</span></button>
          <button type="button" class="fa-tool" data-tool="ellipse" aria-label="Outline oval" aria-pressed="false" title="Outline oval"><span class="fa-icon fa-icon-oval" aria-hidden="true"></span><span class="fa-icon-label">Oval</span></button>
          <button type="button" class="fa-tool" data-tool="ellipse-filled" aria-label="Filled oval" aria-pressed="false" title="Filled oval"><span class="fa-icon fa-icon-oval fa-icon-filled" aria-hidden="true"></span><span class="fa-icon-label">Filled oval</span></button>
        </div>
        <div class="fa-tool-row">
          <div class="fa-sizes" role="group" aria-label="Brush size"></div>
          <div class="fa-edits">
            <button type="button" class="fa-tool fa-undo" title="Undo" aria-label="Undo"><span class="fa-icon" aria-hidden="true">&#8630;</span><span class="fa-icon-label">Undo</span></button>
            <button type="button" class="fa-tool fa-redo" title="Redo" aria-label="Redo"><span class="fa-icon" aria-hidden="true">&#8631;</span><span class="fa-icon-label">Redo</span></button>
            <button type="button" class="fa-tool fa-clear">Clear</button>
          </div>
        </div>
      </div>"""


SCRIPT = r"""
<script>
(() => {
  const PALETTE = __PALETTE__, SIZES = __SIZES__, ERASER = __ERASER__, FILL_SIZE = __FILL_SIZE__, BUCKET_SIZE = __BUCKET_SIZE__;
  const CANVAS = __CANVAS__, MOST_INK = __MOST_INK__, MOST_OPS = __MOST_OPS__, MOST_POINTS = __MOST_POINTS__;
  const STEP = 3;                 // canvas units a point has to move before it's kept
  const SIMPLIFY = 1.5;           // how far the finished line may stray from the points dropped (units)
  const POLL_BATCH = 3000;        // ms between batches of strokes on HTTP polling
  const STROKE_MOST = 1.5, CATCH_UP = 4;      // strokes from others draw in like on the screen
  const SHOW_KEY = 'fa_show_drawing';         // the page's choice to show the drawing, for every game that draws
  const COLOUR_NAMES = ['Black', 'Dark grey', 'Light grey', 'White', 'Peach', 'Brown', 'Red',
    'Orange', 'Yellow', 'Green', 'Teal', 'Blue', 'Purple', 'Pink'];

  const pointsOf = stroke => {
    const points = [[stroke[3], stroke[4]]];
    for (let i = 5; i + 1 < stroke.length; i += 2) {
      const [x, y] = points[points.length - 1];
      points.push([x + stroke[i], y + stroke[i + 1]]);
    }
    return points;
  };
  function paint(ctx, stroke, share = 1) {
    const scale = ctx.canvas.width / CANVAS;
    if (stroke[1] === BUCKET_SIZE) {
      ctx.fillStyle = PALETTE[stroke[0]];
      for (let i = 3; i < stroke.length; i += 4) {
        const [x, y, w, h] = stroke.slice(i, i + 4);
        const left = Math.round(x * scale), top = Math.round(y * scale);
        const right = Math.round((x + w) * scale), bottom = Math.round((y + h) * scale);
        ctx.fillRect(left, top, right - left, bottom - top);
      }
      return;
    }
    let points = pointsOf(stroke);
    points = points.slice(0, Math.max(1, Math.ceil(points.length * share)));
    const filled = stroke[1] === FILL_SIZE;
    ctx.strokeStyle = ctx.fillStyle = PALETTE[stroke[0]];
    ctx.lineWidth = Math.max(1, SIZES[filled ? 0 : stroke[1]] * scale);
    ctx.lineCap = ctx.lineJoin = 'round';
    if (points.length === 1) {
      ctx.beginPath();
      ctx.arc(points[0][0] * scale, points[0][1] * scale, ctx.lineWidth / 2, 0, Math.PI * 2);
      ctx.fill();
      return;
    }
    ctx.beginPath();
    ctx.moveTo(points[0][0] * scale, points[0][1] * scale);
    for (const [x, y] of points.slice(1)) ctx.lineTo(x * scale, y * scale);
    if (filled && share >= 1) {
      ctx.closePath();
      ctx.fill();
    } else ctx.stroke();
  }
  function simplify(points) {        // Ramer-Douglas-Peucker: drop points the line runs near anyway
    if (points.length < 3) return points;
    const keep = new Uint8Array(points.length);
    keep[0] = keep[points.length - 1] = 1;
    const stack = [[0, points.length - 1]];
    while (stack.length) {
      const [first, last] = stack.pop();
      const [ax, ay] = points[first], [bx, by] = points[last];
      const dx = bx - ax, dy = by - ay;
      const lengthSquared = dx * dx + dy * dy;
      let far = -1, distance = SIMPLIFY;
      for (let i = first + 1; i < last; i++) {
        const [px, py] = points[i];
        // For a closed freehand loop the endpoints coincide. Measure from that point
        // so the loop's interior is preserved when simplifying it for the bucket.
        const share = lengthSquared ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / lengthSquared)) : 0;
        const d = Math.hypot(px - (ax + share * dx), py - (ay + share * dy));
        if (d > distance) { distance = d; far = i; }
      }
      if (far > 0) { keep[far] = 1; stack.push([first, far], [far, last]); }
    }
    return points.filter((_, i) => keep[i]);
  }
  function encode(line) {
    const points = line.tool === 'brush' ? simplify(line.points) : line.points;
    const filled = line.filled && new Set(points.map(point => point.join(','))).size >= 3 &&
      points[0][0] === points[points.length - 1][0] && points[0][1] === points[points.length - 1][1];
    const stroke = [line.color, filled ? FILL_SIZE : line.size,
      Math.min(600, Math.round((performance.now() - line.started) / 100)), points[0][0], points[0][1]];
    for (let i = 1; i < points.length; i++) stroke.push(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]);
    return stroke;
  }
  function shapePoints(kind, anchor, end) {
    const [x0, y0] = anchor, [x1, y1] = end;
    if (kind === 'line' || x0 === x1 || y0 === y1) return [anchor, end];
    if (kind === 'rectangle') return [anchor, [x1, y0], end, [x0, y1], anchor];
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const rx = Math.abs(x1 - x0) / 2, ry = Math.abs(y1 - y0) / 2;
    const segments = 48;
    return Array.from({ length: segments + 1 }, (_, i) => {
      const angle = i * Math.PI * 2 / segments;
      return [Math.round(cx + rx * Math.cos(angle)), Math.round(cy + ry * Math.sin(angle))];
    });
  }
  function floodMask(pixels, seed, target) {
    // Scanline flood fill: visit complete horizontal runs, queuing adjacent runs above or below.
    // A modest tolerance includes the light fringe of antialiased edges without crossing solid ink.
    const tolerance = 32;
    const mask = new Uint8Array(CANVAS * CANVAS);
    const matches = i => {
      if (mask[i]) return false;
      const p = i * 4;
      return Math.abs(pixels[p] - target[0]) <= tolerance &&
        Math.abs(pixels[p + 1] - target[1]) <= tolerance &&
        Math.abs(pixels[p + 2] - target[2]) <= tolerance;
    };
    const stack = [seed];
    while (stack.length) {
      const i = stack.pop();
      if (!matches(i)) continue;
      const y = Math.floor(i / CANVAS), row = y * CANVAS;
      let left = i - row, right = left + 1;
      while (left > 0 && matches(row + left - 1)) left--;
      while (right < CANVAS && matches(row + right)) right++;
      mask.fill(1, row + left, row + right);
      for (const nearby of [y - 1, y + 1]) {
        if (nearby < 0 || nearby >= CANVAS) continue;
        const neighbour = nearby * CANVAS;
        let x = left;
        while (x < right) {
          if (!matches(neighbour + x)) { x++; continue; }
          stack.push(neighbour + x);
          do { x++; } while (x < right && matches(neighbour + x));
        }
      }
    }
    return mask;
  }
  function packMask(mask, inkSize) {
    // Merge equal spans on adjacent rows into a rectangle. A whole-canvas fill is just seven numbers.
    const rectangles = [];
    let active = new Map();
    for (let y = 0; y < CANVAS; y++) {
      const row = y * CANVAS;
      const next = new Map();
      let x = 0;
      while (x < CANVAS) {
        if (!mask[row + x]) { x++; continue; }
        const left = x;
        do { x++; } while (x < CANVAS && mask[row + x]);
        const key = left * (CANVAS + 1) + x;
        let rectangle = active.get(key);
        if (rectangle) rectangle[3]++;
        else {
          rectangle = [left, y, x - left, 1];
          rectangles.push(rectangle);
          if (inkSize + 3 + rectangles.length * 4 > MOST_INK) return null;
        }
        next.set(key, rectangle);
      }
      active = next;
    }
    return rectangles;
  }
  let bucketSurface = null;       // one canonical canvas for every pad's bucket fills
  const preference = key => { try { return localStorage.getItem(key) === '1'; } catch (error) { return false; } };

  // One pad: options.mode is the game's panel (only its strokes come here); options.panel, .board and .tools are
  // its elements; options.drawer() says this page is the artist now; options.live() says strokes from others draw
  // in (rather than appear at once).
  function create(options) {
    const { mode, panel, board, tools, drawer, live } = options;
    const { setText } = Party;
    const canvas = board.querySelector('canvas');
    const fullNote = board.querySelector('.fa-full');
    const paletteBox = tools.querySelector('.fa-palette');
    const shapeButtons = tools.querySelectorAll('.fa-shapes [data-tool]');
    const sizesBox = tools.querySelector('.fa-sizes');
    const eraserButton = tools.querySelector('.fa-eraser');
    const undoButton = tools.querySelector('.fa-undo');
    const redoButton = tools.querySelector('.fa-redo');
    const clearButton = tools.querySelector('.fa-clear');

    // ── the drawing: strokes are [colour, size, tenths, x, y, dx, dy, ...] on a 0-1000 square ──
    let strokes = [];           // the drawing for inkKey, as far as this page knows it
    let redoStrokes = [];       // undone strokes on the artist's page, most recently undone last
    let inkKey = '';            // game/drawing the strokes belong to
    let drawnHere = false;      // this page drew some of it (the artist): the server's copy can't add anything
    let inkSize = 0;
    let shown = 0;              // strokes painted on the page underneath (the rest are drawing in)
    let animStart = null;
    let animating = false;
    let catchUp = true;         // the next strokes from the server paint at once: the drawing just opened, a new
                                // drawing began, or the page reconnected (then the ones after draw in)
    let showDrawing = preference(SHOW_KEY);     // everyone but the artist sees it on the screen, unless they open it
    let watched = { key: '', on: false };       // what the server has for this page: game/connection, open or not
    const page = document.createElement('canvas');      // the strokes that have drawn in, ready to copy
    const pageContext = page.getContext('2d');
    const context = canvas.getContext('2d');
    let color = 0, size = 1, erasing = false, tool = 'brush';
    let pointer = null, current = null;
    let sendQueue = [], sendTimer = null;
    const canDraw = () => Boolean(drawer() && socket.connected);
    const polling = () => socket.io?.engine?.transport?.name === 'polling';

    function repaintPage() {
      pageContext.fillStyle = '#fff';
      pageContext.fillRect(0, 0, page.width, page.height);
      for (const stroke of strokes.slice(0, shown)) paint(pageContext, stroke);
    }
    function present() {
      context.drawImage(page, 0, 0);
    }
    function fitCanvas() {
      const box = board.getBoundingClientRect();
      if (!box.width) return;
      const size = Math.round(box.width * Math.min(2, window.devicePixelRatio || 1));
      if (canvas.width === size) return;
      canvas.width = canvas.height = page.width = page.height = size;
      repaintPage();
      present();
      if (current) paint(context, encode(current));
    }
    new ResizeObserver(fitCanvas).observe(board);

    function animate(now) {
      const waiting = strokes.length - shown;
      if (waiting <= 0) { animating = false; animStart = null; present(); return; }
      const stroke = strokes[shown];
      const seconds = live() ? Math.min(stroke[2] / 10, STROKE_MOST) / Math.min(waiting, CATCH_UP) : 0;
      if (animStart === null) animStart = now;
      const share = seconds > 0 ? (now - animStart) / 1000 / seconds : 1;
      if (share >= 1) {
        paint(pageContext, stroke);
        shown += 1;
        animStart = shown < strokes.length ? animStart + seconds * 1000 : null;
        if (seconds === 0) { animate(now); return; }
        present();
      } else {
        present();
        paint(context, stroke, share);
      }
      requestAnimationFrame(animate);
    }
    function drawIn() {
      if (!animating) { animating = true; requestAnimationFrame(animate); }
    }
    function resetInk(key) {
      inkKey = key;
      strokes = [];
      redoStrokes = [];
      cancelLine();
      drawnHere = false;
      inkSize = 0;
      shown = 0;
      animStart = null;
      catchUp = true;
      sendQueue = [];
      clearTimeout(sendTimer);
      sendTimer = null;
      repaintPage();
      present();
    }

    // Strokes from the server: keep that many of ours, then add these.
    socket.on('party_ink', data => {
      if (!data || data.mode !== mode || !Array.isArray(data.strokes) || typeof data.keep !== 'number') return;
      const key = data.game + '/' + data.turn;
      if (key !== inkKey) resetInk(key);
      if (drawnHere) { catchUp = false; return; }     // the artist's own page already has every stroke
      strokes = strokes.slice(0, data.keep).concat(data.strokes);
      if (Array.isArray(data.redo)) redoStrokes = data.redo.slice();
      inkSize = strokes.reduce((total, stroke) => total + stroke.length, 0);
      if (catchUp || board.hidden) {      // what was drawn before the page had it: all at once
        catchUp = false;
        shown = strokes.length;
        animStart = null;
        repaintPage();
        present();
        renderTools();
        return;
      }
      if (shown > data.keep) {
        shown = data.keep;
        repaintPage();
        present();
      }
      drawIn();
    });

    // ── the artist's pad ──
    function flush() {
      clearTimeout(sendTimer);
      sendTimer = null;
      if (!sendQueue.length) return;
      const [game, turn] = inkKey.split('/');
      while (sendQueue.length) {
        socket.emit('party_ink', { game, turn: Number(turn), ops: sendQueue.splice(0, MOST_OPS) });
      }
    }
    function queueOp(op) {
      sendQueue.push(op);
      drawnHere = true;
      if (!polling() || sendQueue.length >= MOST_OPS) flush();
      else if (!sendTimer) sendTimer = setTimeout(flush, POLL_BATCH);
    }

    const toUnits = event => {
      const box = canvas.getBoundingClientRect();
      const clamp = value => Math.max(0, Math.min(CANVAS, Math.round(value)));
      return [clamp((event.clientX - box.left) / box.width * CANVAS), clamp((event.clientY - box.top) / box.height * CANVAS)];
    };
    function fillBucket(point) {
      // Resolve the region at one canonical resolution and transmit its geometry. Repeating a flood fill
      // on the screen or on a differently sized browser canvas could leak through a differently rasterized edge.
      if (bucketSurface === null) {
        bucketSurface = document.createElement('canvas');
        bucketSurface.width = bucketSurface.height = CANVAS;
      }
      const ctx = bucketSurface.getContext('2d', { willReadFrequently: true });
      ctx.fillStyle = '#fff';
      ctx.fillRect(0, 0, CANVAS, CANVAS);
      for (const stroke of strokes) paint(ctx, stroke);
      const pixels = ctx.getImageData(0, 0, CANVAS, CANVAS).data;
      const x = Math.min(CANVAS - 1, point[0]), y = Math.min(CANVAS - 1, point[1]);
      const seed = y * CANVAS + x;
      const target = [pixels[seed * 4], pixels[seed * 4 + 1], pixels[seed * 4 + 2]];
      const rgb = parseInt(PALETTE[color].slice(1), 16);
      if (target[0] === (rgb >> 16) && target[1] === ((rgb >> 8) & 255) && target[2] === (rgb & 255)) return;

      const mask = floodMask(pixels, seed, target);
      const rectangles = packMask(mask, inkSize);
      if (rectangles === null) {
        fullNote.hidden = false;
        return;
      }
      const stroke = [color, BUCKET_SIZE, 0];
      for (const rectangle of rectangles) stroke.push(...rectangle);
      commitStroke(stroke);
    }
    function startLine(point) {
      current = { color: erasing ? ERASER : color, size, tool: erasing ? 'brush' : tool.replace('-filled', ''),
        filled: !erasing && tool.endsWith('-filled'),
        started: performance.now(), anchor: point, points: [point] };
      present();
      paint(context, encode(current));
    }
    function cancelLine() {
      const active = pointer;
      pointer = null;
      current = null;
      if (active !== null && canvas.hasPointerCapture(active)) canvas.releasePointerCapture(active);
      present();
    }
    function endLine() {
      if (!current) return;
      const stroke = encode(current);
      current = null;
      commitStroke(stroke);
    }
    function commitStroke(stroke) {
      if (inkSize + stroke.length > MOST_INK) {       // the server stops at the same point
        fullNote.hidden = false;
        present();
        renderTools();
        return;
      }
      redoStrokes = [];
      strokes.push(stroke);
      inkSize += stroke.length;
      paint(pageContext, stroke);
      shown = strokes.length;
      present();
      queueOp(stroke);
      renderTools();
    }
    function addPoint(point) {
      if (current.tool !== 'brush') {
        current.points = shapePoints(current.tool, current.anchor, point);
        present();
        paint(context, encode(current));
        return;
      }
      const last = current.points[current.points.length - 1];
      if (Math.hypot(point[0] - last[0], point[1] - last[1]) < STEP) return;
      current.points.push(point);
      const scale = canvas.width / CANVAS;
      context.strokeStyle = PALETTE[current.color];
      context.lineWidth = Math.max(1, SIZES[current.size] * scale);
      context.lineCap = context.lineJoin = 'round';
      context.beginPath();
      context.moveTo(last[0] * scale, last[1] * scale);
      context.lineTo(point[0] * scale, point[1] * scale);
      context.stroke();
      if (current.points.length >= MOST_POINTS) {     // a very long line goes up in pieces
        endLine();
        startLine(point);
      }
    }
    canvas.addEventListener('pointerdown', event => {
      if (!canDraw() || pointer !== null || (event.pointerType === 'mouse' && event.button !== 0)) return;
      if (shown < strokes.length) { shown = strokes.length; repaintPage(); }
      event.preventDefault();
      canvas.setPointerCapture(event.pointerId);
      pointer = event.pointerId;
      if (!erasing && tool === 'bucket') fillBucket(toUnits(event));
      else startLine(toUnits(event));
    });
    canvas.addEventListener('pointermove', event => {
      if (event.pointerId !== pointer || !current) return;
      event.preventDefault();
      const events = event.getCoalescedEvents ? event.getCoalescedEvents() : [];
      if (current.tool !== 'brush') addPoint(toUnits(events[events.length - 1] || event));
      else for (const each of events.length ? events : [event]) addPoint(toUnits(each));
    });
    for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      canvas.addEventListener(name, event => {
        if (event.pointerId !== pointer) return;
        pointer = null;
        if (current && current.tool !== 'brush') {
          if (name !== 'pointerup') { cancelLine(); renderTools(); return; }
          addPoint(toUnits(event));
        } else if (current && name === 'pointerup') {
          addPoint(toUnits(event));
        }
        endLine();
      });
    }
    board.addEventListener('touchmove', event => { if (pointer !== null) event.preventDefault(); }, { passive: false });

    function repaintDrawing() {
      shown = strokes.length;
      repaintPage();
      present();
      renderTools();
    }
    function undo() {
      if (!canDraw()) return;
      if (current) {
        cancelLine();
        renderTools();
        return;
      }
      if (!strokes.length) return;
      const stroke = strokes.pop();
      redoStrokes.push(stroke);
      inkSize -= stroke.length;
      fullNote.hidden = true;
      queueOp('u');
      repaintDrawing();
    }
    function redo() {
      if (!canDraw() || !redoStrokes.length) return;
      cancelLine();
      const stroke = redoStrokes.pop();
      strokes.push(stroke);
      inkSize += stroke.length;
      queueOp('r');
      repaintDrawing();
    }
    undoButton.onclick = undo;
    redoButton.onclick = redo;
    document.addEventListener('keydown', event => {
      if (!drawer() || panel.hidden || document.querySelector('dialog[open]')) return;
      if (event.key === 'Escape' && current) {
        event.preventDefault();
        cancelLine();
        renderTools();
      } else if ((event.ctrlKey || event.metaKey) && !event.altKey &&
                 !event.target.matches('input, textarea, [contenteditable]')) {
        if (event.key.toLowerCase() === 'z') {
          event.preventDefault();
          if (event.shiftKey) redo(); else undo();
        } else if (event.key.toLowerCase() === 'y') {
          event.preventDefault();
          redo();
        }
      }
    });
    let clearArmed = null;
    clearButton.onclick = () => {
      if (!canDraw() || !strokes.length) return;
      if (!clearArmed) {          // a second tap clears: there's no undoing it
        clearButton.dataset.armed = 'true';
        setText(clearButton, 'Sure?');       // no wider than Clear: the button stays under the finger
        clearArmed = setTimeout(disarmClear, 2500);
        return;
      }
      disarmClear();
      cancelLine();
      strokes = [];
      redoStrokes = [];
      inkSize = shown = 0;
      fullNote.hidden = true;
      repaintPage();
      present();
      queueOp('c');
      renderTools();
    };
    function disarmClear() {
      clearTimeout(clearArmed);
      clearArmed = null;
      clearButton.dataset.armed = 'false';
      setText(clearButton, 'Clear');
    }

    PALETTE.forEach((hex, index) => {
      const swatch = document.createElement('button');
      swatch.type = 'button';
      swatch.className = 'fa-swatch';
      swatch.style.background = hex;
      const name = COLOUR_NAMES[index];
      swatch.setAttribute('aria-label', name);
      swatch.title = name;
      swatch.onclick = () => { cancelLine(); color = index; erasing = false; renderTools(); };
      paletteBox.append(swatch);
    });
    SIZES.forEach((width, index) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'fa-tool';
      button.setAttribute('aria-label', ['Small', 'Medium', 'Large'][index] + ' brush');
      const dot = document.createElement('span');
      dot.className = 'fa-dot';
      dot.style.width = dot.style.height = (6 + index * 7) + 'px';
      button.append(dot);
      button.onclick = () => { cancelLine(); size = index; renderTools(); };
      sizesBox.append(button);
    });
    shapeButtons.forEach(button => {
      button.onclick = () => { cancelLine(); tool = button.dataset.tool; erasing = false; renderTools(); };
    });
    eraserButton.onclick = () => { cancelLine(); erasing = !erasing; renderTools(); };

    function renderTools() {
      const drawing = Boolean(drawer());
      tools.hidden = !drawing;
      board.dataset.drawing = drawing;
      board.dataset.bucket = String(drawing && !erasing && tool === 'bucket');
      if (!drawing) return;
      // Losing the connection disables every button on the panel: these come back with it.
      paletteBox.querySelectorAll('button').forEach((swatch, index) => {
        swatch.setAttribute('aria-pressed', String(!erasing && index === color));
        swatch.disabled = !socket.connected;
      });
      sizesBox.querySelectorAll('button').forEach((button, index) => {
        button.setAttribute('aria-pressed', String(index === size));
        button.style.color = '#ddd';  // keep the brush widths visible even when the selected colour is black
        button.disabled = !socket.connected;
      });
      shapeButtons.forEach(button => {
        button.setAttribute('aria-pressed', String(!erasing && button.dataset.tool === tool));
        button.disabled = !socket.connected;
      });
      eraserButton.setAttribute('aria-pressed', String(erasing));
      eraserButton.disabled = !socket.connected;
      undoButton.disabled = !socket.connected || !strokes.length;
      redoButton.disabled = !socket.connected || !redoStrokes.length;
      clearButton.disabled = !socket.connected || !strokes.length;
    }

    // Strokes still waiting for a batch go up before time runs out.
    setInterval(() => {
      if (sendQueue.length && drawer() && (Party.secondsLeft() ?? 99) <= 4) flush();
    }, 500);
    socket.on('disconnect', () => {
      if (drawer()) cancelLine();
    });
    socket.on('connect', () => {
      catchUp = true;
      if (sendQueue.length && drawer()) flush();
    });

    // ── the drawing on this page: open or closed, and the server told, so a closed page gets no strokes ──
    function syncWatch(game) {
      if (!game || !socket.connected) return;
      const key = game + '/' + socket.id;
      const on = key === watched.key && watched.on;
      if (on !== showDrawing) socket.emit('party_ink_watch', { game, on: showDrawing });
      watched = { key, on: showDrawing };
    }

    return {
      // the drawing this page has
      key: () => inkKey,
      reset: resetInk,
      count: () => strokes.length,
      behind: () => shown < strokes.length,     // strokes still to draw in
      drawIn,
      fit: fitCanvas,
      setFull: full => { fullNote.hidden = !full; },
      // the artist's line and the strokes waiting to go up
      drawing: () => Boolean(current),
      cancelLine,
      waiting: () => sendQueue.length > 0,
      flush,
      renderTools,
      disarmClear,
      // showing it to everyone else (remembered by the page)
      showing: () => showDrawing,
      setShowing(on) {
        showDrawing = on;
        try { localStorage.setItem(SHOW_KEY, on ? '1' : '0'); } catch (error) { /* not kept */ }
        if (on) catchUp = true;
      },
      syncWatch,
    };
  }

  window.SketchPad = { create };
})();
</script>
"""

SCRIPT = (SCRIPT.replace("__PALETTE__", json.dumps(list(PALETTE))).replace("__SIZES__", json.dumps(list(SIZES)))
          .replace("__ERASER__", str(ERASER)).replace("__FILL_SIZE__", str(FILL_SIZE)).replace("__BUCKET_SIZE__", str(BUCKET_SIZE))
          .replace("__CANVAS__", str(CANVAS)).replace("__MOST_INK__", str(MOST_INK)).replace("__MOST_OPS__", str(MOST_OPS))
          .replace("__MOST_POINTS__", str(MOST_POINTS)))
