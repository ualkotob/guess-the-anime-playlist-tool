"""Fan Art on the player page: the artist's choice and drawing pad, everyone else's live view of the drawing and
their guesses (searching any anime), the feed of guesses, and the answer (shared parts in party_html).

The drawing goes up as strokes, never as an image: the artist's phone sends each stroke when it's finished (every
few seconds in a batch on HTTP polling, where each message is a request), and the others get the strokes they're
missing from the server, apart from the player views. The drawing is on the TV, so for everyone but the artist it's
hidden until they open it (the page remembers), and only pages that have it open get the strokes."""

import json

from _app_scripts.queue_round.fan_art_game import CANVAS, ERASER, MOST_INK, MOST_OPS, MOST_POINTS, PALETTE, SIZES


HTML = r"""
<style>
  #fan-art .fa-target { margin: 12px 0 0; padding: 12px 14px; background: #111; border: 1px solid #2a2a2a;
    border-radius: 8px; font-size: 1.2em; font-weight: 800; line-height: 1.3; overflow-wrap: break-word }
  #fan-art .fa-target small { display: block; margin-top: 2px; color: #aaa; font-size: .68em; font-weight: 600 }
  #fan-art .fa-target em { display: block; margin-top: 6px; color: #f6b26b; font-size: .62em; font-style: normal; font-weight: 600 }
  #fan-art .fa-offers { display: grid; gap: 8px; margin-top: 12px }
  #fan-art .fa-offer { width: 100%; padding: 12px; background: #1a1a1a; border: 2px solid #2a2a2a; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1.05em; font-weight: 700; text-align: left; cursor: pointer;
    transition: background .15s, border-color .15s }
  #fan-art .fa-offer small { display: block; color: #999; font-size: .8em; font-weight: 600 }
  #fan-art .fa-offer:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #fan-art .fa-offer:disabled { cursor: default; opacity: .55 }
  #fan-art .fa-hint { margin: 12px 0 0; text-align: center; font-family: Consolas, monospace; font-size: 1.35em;
    font-weight: 700; letter-spacing: .28em; white-space: pre-wrap; overflow-wrap: anywhere; color: #fff }
  #fan-art .fa-show { display: flex; align-items: center; gap: 8px; width: 100%; max-width: 520px; margin: 12px auto 0;
    padding: 10px 12px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px; color: #ddd; font: inherit;
    font-size: .95em; text-align: left; cursor: pointer }
  #fan-art .fa-show::before { content: '\25B8'; color: #888 }
  #fan-art .fa-show[aria-expanded="true"]::before { content: '\25BE' }
  #fan-art .fa-show:hover:not(:disabled) { background: #222; color: #fff }
  #fan-art .fa-show:disabled { cursor: default; opacity: .55 }
  #fan-art .fa-show small { margin-left: auto; color: #888; font-size: .85em }
  #fan-art .fa-board { position: relative; width: 100%; max-width: 520px; aspect-ratio: 1; margin: 12px auto 0;
    background: #fff; border-radius: 6px; overflow: hidden; user-select: none; -webkit-user-select: none }
  #fan-art .fa-board[data-drawing="true"] { cursor: crosshair; touch-action: none; box-shadow: 0 0 0 2px #3a7abf }
  #fan-art .fa-board canvas { display: block; width: 100%; height: 100% }
  #fan-art .fa-full { position: absolute; left: 8px; right: 8px; bottom: 8px; margin: 0; padding: 6px 8px; border-radius: 6px;
    background: rgba(0, 0, 0, .75); color: #fff; font-size: .85em; text-align: center }
  #fan-art .fa-tools { max-width: 520px; margin: 10px auto 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px }
  #fan-art .fa-palette { display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px }
  #fan-art .fa-swatch { aspect-ratio: 1; min-height: 32px; border: 2px solid #444; border-radius: 6px; cursor: pointer; padding: 0 }
  #fan-art .fa-swatch[aria-pressed="true"] { border-color: #fff; box-shadow: 0 0 0 2px #3a7abf }
  /* One row under the palette, so Undo and Clear show with the canvas: the brush sizes narrow to fit. */
  #fan-art .fa-tool-row { display: flex; gap: 6px; align-items: stretch }
  #fan-art .fa-tool { min-width: 44px; min-height: 44px; padding: 6px 8px; background: #222; border: 1px solid #444;
    border-radius: 6px; color: #ddd; font: inherit; font-size: .9em; cursor: pointer; display: grid; place-items: center }
  #fan-art .fa-tool:hover:not(:disabled) { background: #2a2a2a; color: #fff }
  #fan-art .fa-tool:disabled { opacity: .45; cursor: default }
  #fan-art .fa-tool[aria-pressed="true"] { border-color: #3a7abf; background: #1d2a3a; color: #fff }
  #fan-art .fa-tool .fa-dot { display: block; border-radius: 50%; background: currentColor }
  #fan-art .fa-sizes { display: flex; gap: 4px; flex: 0 1 auto; min-width: 0 }
  #fan-art .fa-sizes .fa-tool { flex: 0 1 auto; width: 44px; min-width: 30px; padding: 6px 0 }
  #fan-art .fa-eraser, #fan-art .fa-edits { flex: none }
  #fan-art .fa-clear { min-width: 56px }       /* room for "Sure?" too */
  #fan-art .fa-edits { display: flex; gap: 6px; margin-left: auto }
  @container party-content (max-width: 340px) { #fan-art .fa-tool-row { flex-wrap: wrap } }
  #fan-art .fa-clear[data-armed="true"] { border-color: #a96c60; background: #3d2725; color: #ffe1db }
  #fan-art .fa-guess { display: flex; flex-direction: column; gap: 6px; min-width: 0 }
  #fan-art .fa-label { margin: 0 0 6px; color: #bbb; font-size: .9em }
  #fan-art .fa-got { margin: 0; padding: 10px 12px; background: #16261a; border: 2px solid #3cc85a; border-radius: 8px;
    font-weight: 800 }
  #fan-art .fa-input { width: 100%; box-sizing: border-box; padding: 12px; background: #222; border: 1px solid #444;
    border-radius: 8px; color: #fff; font: inherit; font-size: 1em }
  #fan-art .fa-input:focus { outline: none; border-color: #3a7abf }
  #fan-art .fa-results { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr));
    gap: 6px; max-height: min(160px, 23vh); overflow-y: auto; overscroll-behavior: contain; padding: 3px; order: -2 }
  #fan-art .fa-results:empty { display: none }
  #fan-art .fa-result { display: flex; gap: 10px; align-items: center; width: 100%; padding: 6px; background: #1a1a1a;
    border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit; text-align: left; cursor: pointer }
  #fan-art .fa-result:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #fan-art .fa-result:disabled { cursor: default; opacity: .55 }
  #fan-art .fa-result[data-wrong="true"] { border-color: #6a2a2a }
  #fan-art .fa-result img { flex: none; width: 32px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #fan-art .fa-result div { min-width: 0; line-height: 1.25 }
  #fan-art .fa-result strong { display: block; font-size: .92em; overflow-wrap: break-word }
  #fan-art .fa-result small { display: block; color: #999; font-size: .78em; overflow-wrap: break-word }
  #fan-art .fa-search-hint { margin: 0; color: #888; font-size: .85em; order: -1 }
  #fan-art .fa-feed { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px }
  #fan-art .fa-feed li { display: flex; align-items: flex-start; gap: 8px; padding: 5px 2px;
    border-bottom: 1px solid #292929; color: #ccc; font-size: .9em; min-width: 0 }
  #fan-art .fa-feed li:last-child { border-bottom: 0 }
  #fan-art .fa-feed li .pp-chip { flex: none; max-width: 45%; overflow-wrap: anywhere }
  #fan-art .fa-feed li span:last-child { min-width: 0; overflow-wrap: anywhere }
  #fan-art .fa-feed .fa-right { color: #6fdc86; font-weight: 700 }
  #fan-art .fa-feed .fa-wrong { color: #e66 }
  #fan-art .fa-chat { display: flex; flex-direction: column; gap: 10px; min-width: 0; margin-top: 12px;
    padding: 10px; background: #111; border: 1px solid #333; border-radius: 10px }
  #fan-art .fa-chat[data-entry="true"] { height: min(440px, max(380px, calc(100dvh - 270px))) }
  #fan-art .fa-feed-box { display: flex; flex-direction: column; flex: 1; min-height: 0 }
  #fan-art .fa-feed-window { flex: 1; min-height: 90px; overflow-y: auto; overscroll-behavior: contain; padding: 4px }
  #fan-art .fa-chat[data-entry="false"] .fa-feed-window { min-height: 24px; max-height: min(220px, 32vh) }
  #fan-art .fa-chat[data-entry="true"] .fa-guess { flex: none; padding-top: 8px; border-top: 1px solid #333 }
  #fan-art .fa-feed-empty { color: #888; font-size: .9em }
  #fan-art .fa-answer { display: flex; gap: 12px; align-items: flex-start; margin: 12px 0 0; padding: 10px 12px;
    background: #111; border: 2px solid #ffc428; border-radius: 10px; line-height: 1.45 }
  #fan-art .fa-answer img { flex: none; width: 72px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 5px;
    background: #000; cursor: zoom-in }
  #fan-art .fa-answer div { min-width: 0 }
  #fan-art .fa-answer strong { display: block; color: #fff; font-size: 1.1em; overflow-wrap: break-word }
  #fan-art .fa-answer small { display: block; color: #aaa; overflow-wrap: break-word }
  #fan-art .fa-answer p { margin: 6px 0 0 }
  @media (min-width: 761px) {
    #question-box.party-active:has(#fan-art:not([hidden]) .fa-workspace:is([data-layout="artist"], [data-layout="viewer-open"], [data-layout="review-open"])) { max-width: 1160px }
  }
  #fan-art .fa-workspace[data-layout="viewer-closed"] .fa-show { max-width: none }
  @container party-content (min-width: 720px) {
    #fan-art .fa-workspace:is([data-layout="artist"], [data-layout="viewer-open"], [data-layout="review-open"]) {
      display: grid; gap: 12px; align-items: start; margin-top: 12px;
      grid-template-columns: minmax(0, 45%) minmax(0, 1fr); grid-template-rows: auto 1fr;
      grid-template-areas: "drawing target" "drawing chat" }
    #fan-art .fa-workspace[data-layout="artist"] { grid-template-rows: auto auto 1fr;
      grid-template-areas: "drawing target" "drawing tools" "drawing chat" }
    #fan-art .fa-workspace .fa-target, #fan-art .fa-workspace .fa-hint { grid-area: target }
    #fan-art .fa-workspace .fa-drawing-area { grid-area: drawing; min-width: 0 }
    #fan-art .fa-workspace .fa-tools { grid-area: tools; min-width: 0 }
    #fan-art .fa-workspace .fa-chat { grid-area: chat; min-width: 0 }
    #fan-art .fa-workspace:is([data-layout="artist"], [data-layout="viewer-open"], [data-layout="review-open"]) :is(.fa-target, .fa-hint, .fa-show, .fa-tools, .fa-chat) { margin: 0 }
    #fan-art .fa-workspace .fa-board { max-width: min(100%, 520px, max(220px, calc(100dvh - 265px))); margin-inline: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-board { max-width: min(100%, 520px, max(220px, calc(100dvh - 260px)));
      margin-top: 0 }
    #fan-art .fa-tools { max-width: 420px }
    #fan-art .fa-palette { grid-template-columns: repeat(7, minmax(0, 40px)) }
    #fan-art .fa-tool-row { flex-wrap: wrap }
  }
  @container party-content (min-width: 500px) and (width < 720px) {
    #fan-art .fa-workspace:is([data-layout="viewer-open"], [data-layout="review-open"]) { display: grid;
      grid-template-columns: minmax(0, 36%) minmax(0, 1fr); grid-template-areas: "drawing target" "drawing chat";
      grid-template-rows: auto 1fr; gap: 10px; align-items: start; margin-top: 12px }
    #fan-art .fa-workspace:is([data-layout="viewer-open"], [data-layout="review-open"]) .fa-drawing-area { grid-area: drawing; min-width: 0 }
    #fan-art .fa-workspace:is([data-layout="viewer-open"], [data-layout="review-open"]) .fa-hint { grid-area: target; margin: 0 }
    #fan-art .fa-workspace:is([data-layout="viewer-open"], [data-layout="review-open"]) .fa-chat { grid-area: chat; margin: 0 }
    #fan-art .fa-workspace:is([data-layout="viewer-open"], [data-layout="review-open"]) .fa-show { margin: 0 }
    #fan-art .fa-chat[data-entry="true"] { height: 380px }
    #fan-art .fa-results { max-height: min(112px, 23vh) }
    #fan-art .fa-workspace[data-layout="artist"] { display: grid; gap: 10px; align-items: start; margin-top: 12px;
      grid-template-columns: minmax(0, 1fr) minmax(0, 145px); grid-template-areas: "target target" "drawing tools" "chat chat" }
    #fan-art .fa-workspace[data-layout="artist"] .fa-target { grid-area: target; margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-drawing-area { grid-area: drawing; min-width: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-tools { grid-area: tools; min-width: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-chat { grid-area: chat; margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-board { margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-tools { margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-palette { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 4px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-tool-row { flex-wrap: wrap; gap: 4px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-sizes .fa-tool { width: 36px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-edits { margin: 0 }
  }
</style>
<section id="fan-art" class="party-panel" hidden aria-label="Fan Art">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Fan Art</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="fa-answer" hidden></div>
    <div class="fa-offers" hidden></div>
    <div class="fa-workspace">
      <div class="fa-target" hidden></div>
      <p class="fa-hint" hidden aria-live="polite"></p>
      <div class="fa-drawing-area" hidden>
        <button type="button" class="fa-show" aria-expanded="false" hidden><span>Show the drawing</span><small>It’s on the screen</small></button>
        <div class="fa-board" hidden><canvas aria-label="The drawing"></canvas><p class="fa-full" hidden>The canvas is full. Undo or clear to keep drawing.</p></div>
      </div>
      <div class="fa-tools" hidden>
        <div class="fa-palette" role="group" aria-label="Colours"></div>
        <div class="fa-tool-row">
          <div class="fa-sizes" role="group" aria-label="Brush size"></div>
          <button type="button" class="fa-tool fa-eraser" aria-pressed="false">Eraser</button>
          <div class="fa-edits">
            <button type="button" class="fa-tool fa-undo">Undo</button>
            <button type="button" class="fa-tool fa-clear">Clear</button>
          </div>
        </div>
      </div>
      <section class="fa-chat" hidden aria-label="Guess log and entry">
        <div class="fa-feed-box"><h3>Guess log</h3>
          <div class="fa-feed-window"><p class="fa-feed-empty">No guesses yet.</p>
            <ul class="fa-feed" role="log" aria-label="Guesses"></ul></div>
        </div>
        <div class="fa-guess" hidden>
          <p class="fa-label"></p>
          <p class="fa-got" hidden></p>
          <input class="fa-input fa-search" type="search" maxlength="80" placeholder="Search for an anime…"
                 aria-label="Search for an anime" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="search">
          <div class="fa-results"></div>
          <p class="fa-search-hint" hidden></p>
        </div>
      </section>
    </div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="fa-rules"></ol>
    <h4>Scoring</h4>
    <ul class="fa-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const PALETTE = __PALETTE__, SIZES = __SIZES__, ERASER = __ERASER__;
  const CANVAS = __CANVAS__, MOST_INK = __MOST_INK__, MOST_OPS = __MOST_OPS__, MOST_POINTS = __MOST_POINTS__;
  const STEP = 3;                 // canvas units a point has to move before it's kept
  const SIMPLIFY = 1.5;           // how far the finished line may stray from the points dropped (units)
  const POLL_BATCH = 3000;        // ms between batches of strokes on HTTP polling
  const STROKE_MOST = 1.5, CATCH_UP = 4;      // strokes from others draw in like on the TV
  const GUESS_GAP = 1100;         // ms between guesses (the server allows one a second)

  const panel = document.getElementById('fan-art');
  const { chip, setText } = Party;
  const workspace = panel.querySelector('.fa-workspace');
  const drawingArea = panel.querySelector('.fa-drawing-area');
  const target = panel.querySelector('.fa-target');
  const offersBox = panel.querySelector('.fa-offers');
  const hintBox = panel.querySelector('.fa-hint');
  const showButton = panel.querySelector('.fa-show');
  const board = panel.querySelector('.fa-board');
  const canvas = board.querySelector('canvas');
  const fullNote = board.querySelector('.fa-full');
  const tools = panel.querySelector('.fa-tools');
  const paletteBox = panel.querySelector('.fa-palette');
  const sizesBox = panel.querySelector('.fa-sizes');
  const eraserButton = panel.querySelector('.fa-eraser');
  const undoButton = panel.querySelector('.fa-undo');
  const clearButton = panel.querySelector('.fa-clear');
  const guessBox = panel.querySelector('.fa-guess');
  const gotBox = panel.querySelector('.fa-got');
  const search = panel.querySelector('.fa-search');
  const resultsBox = panel.querySelector('.fa-results');
  const searchHint = panel.querySelector('.fa-search-hint');
  const feedBox = panel.querySelector('.fa-feed');
  const chat = panel.querySelector('.fa-chat');
  const feedWindow = panel.querySelector('.fa-feed-window');
  const feedEmpty = panel.querySelector('.fa-feed-empty');
  const answerBox = panel.querySelector('.fa-answer');
  let view = null;
  let turnKey = '';

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const ordinal = n => n + (n === 1 ? 'st' : n === 2 ? 'nd' : n === 3 ? 'rd' : 'th');

  // ── the drawing: strokes are [colour, size, tenths, x, y, dx, dy, ...] on a 0-1000 square ──
  let strokes = [];           // the drawing for inkKey, as far as this phone knows it
  let inkKey = '';            // game/turn the strokes belong to
  let drawnHere = false;      // this page drew some of it (the artist): the server's copy can't add anything
  let inkSize = 0;
  let shown = 0;              // strokes painted on the page underneath (the rest are drawing in)
  let animStart = null;
  let animating = false;
  let catchUp = true;         // the next strokes from the server paint at once: the drawing just opened, a new
                              // turn began, or the page reconnected (then the ones after draw in)
  let showDrawing = false;    // everyone but the artist sees the drawing on the TV, unless they open it here
  try { showDrawing = localStorage.getItem('fa_show_drawing') === '1'; } catch (error) { /* private browsing */ }
  let watched = { key: '', on: false };     // what the server has for this page: game/connection, open or not
  const page = document.createElement('canvas');      // the strokes that have drawn in, ready to copy
  const pageContext = page.getContext('2d');
  const context = canvas.getContext('2d');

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
    let points = pointsOf(stroke);
    points = points.slice(0, Math.max(1, Math.ceil(points.length * share)));
    ctx.strokeStyle = ctx.fillStyle = PALETTE[stroke[0]];
    ctx.lineWidth = Math.max(1, SIZES[stroke[1]] * scale);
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
    ctx.stroke();
  }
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
  }
  new ResizeObserver(fitCanvas).observe(board);

  function animate(now) {
    const waiting = strokes.length - shown;
    if (waiting <= 0) { animating = false; animStart = null; present(); return; }
    const stroke = strokes[shown];
    const seconds = view?.phase === 'draw' ? Math.min(stroke[2] / 10, STROKE_MOST) / Math.min(waiting, CATCH_UP) : 0;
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
    if (!data || !Array.isArray(data.strokes) || typeof data.keep !== 'number') return;
    const key = data.game + '/' + data.turn;
    if (key !== inkKey) resetInk(key);
    if (drawnHere) { catchUp = false; return; }     // the artist's own phone already has every stroke
    strokes = strokes.slice(0, data.keep).concat(data.strokes);
    inkSize = strokes.reduce((total, stroke) => total + stroke.length, 0);
    if (catchUp || board.hidden) {      // what was drawn before the page had it: all at once
      catchUp = false;
      shown = strokes.length;
      animStart = null;
      repaintPage();
      present();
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
  let color = 0, size = 1, erasing = false;
  let pointer = null, current = null;
  let sendQueue = [], sendTimer = null;
  const canDraw = () => Boolean(view?.can_draw && socket.connected);
  const polling = () => socket.io?.engine?.transport?.name === 'polling';

  function flush() {
    clearTimeout(sendTimer);
    sendTimer = null;
    if (!view || !sendQueue.length) return;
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
  function simplify(points) {        // Ramer-Douglas-Peucker: drop points the line runs near anyway
    if (points.length < 3) return points;
    const keep = new Uint8Array(points.length);
    keep[0] = keep[points.length - 1] = 1;
    const stack = [[0, points.length - 1]];
    while (stack.length) {
      const [first, last] = stack.pop();
      const [ax, ay] = points[first], [bx, by] = points[last];
      const length = Math.hypot(bx - ax, by - ay) || 1;
      let far = -1, distance = SIMPLIFY;
      for (let i = first + 1; i < last; i++) {
        const [px, py] = points[i];
        const d = Math.abs((bx - ax) * (ay - py) - (ax - px) * (by - ay)) / length;
        if (d > distance) { distance = d; far = i; }
      }
      if (far > 0) { keep[far] = 1; stack.push([first, far], [far, last]); }
    }
    return points.filter((_, i) => keep[i]);
  }
  function encode(line) {
    const points = simplify(line.points);
    const stroke = [line.color, line.size, Math.min(600, Math.round((performance.now() - line.started) / 100)),
      points[0][0], points[0][1]];
    for (let i = 1; i < points.length; i++) stroke.push(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]);
    return stroke;
  }
  function startLine(point) {
    current = { color: erasing ? ERASER : color, size, started: performance.now(), points: [point] };
    present();
    paint(context, encode(current));
  }
  function endLine() {
    if (!current) return;
    const stroke = encode(current);
    current = null;
    if (inkSize + stroke.length > MOST_INK) {       // the server stops at the same point
      fullNote.hidden = false;
      present();
      return;
    }
    strokes.push(stroke);
    inkSize += stroke.length;
    paint(pageContext, stroke);
    shown = strokes.length;
    present();
    queueOp(stroke);
    renderTools();
  }
  function addPoint(point) {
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
    startLine(toUnits(event));
  });
  canvas.addEventListener('pointermove', event => {
    if (event.pointerId !== pointer || !current) return;
    event.preventDefault();
    for (const each of event.getCoalescedEvents ? event.getCoalescedEvents() : [event]) addPoint(toUnits(each));
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    canvas.addEventListener(name, event => {
      if (event.pointerId !== pointer) return;
      pointer = null;
      endLine();
    });
  }
  board.addEventListener('touchmove', event => { if (pointer !== null) event.preventDefault(); }, { passive: false });

  undoButton.onclick = () => {
    if (!canDraw() || !strokes.length) return;
    inkSize -= strokes.pop().length;
    shown = strokes.length;
    fullNote.hidden = true;
    repaintPage();
    present();
    queueOp('u');
    renderTools();
  };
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
    strokes = [];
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
    swatch.setAttribute('aria-label', 'Colour ' + (index + 1));
    swatch.onclick = () => { color = index; erasing = false; renderTools(); };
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
    button.onclick = () => { size = index; renderTools(); };
    sizesBox.append(button);
  });
  eraserButton.onclick = () => { erasing = !erasing; renderTools(); };

  function renderTools() {
    const drawing = Boolean(view?.can_draw);
    tools.hidden = !drawing;
    board.dataset.drawing = drawing;
    if (!drawing) return;
    // Losing the connection disables every button on the panel: these come back with it.
    paletteBox.querySelectorAll('button').forEach((swatch, index) => {
      swatch.setAttribute('aria-pressed', String(!erasing && index === color));
      swatch.disabled = !socket.connected;
    });
    sizesBox.querySelectorAll('button').forEach((button, index) => {
      button.setAttribute('aria-pressed', String(index === size));
      button.style.color = erasing ? '#bbb' : PALETTE[color] === '#ffffff' ? '#ddd' : PALETTE[color];
      button.disabled = !socket.connected;
    });
    eraserButton.setAttribute('aria-pressed', String(erasing));
    eraserButton.disabled = !socket.connected;
    undoButton.disabled = clearButton.disabled = !socket.connected || !strokes.length;
  }

  // Strokes still waiting for a batch go up before time runs out.
  setInterval(() => {
    if (sendQueue.length && view?.can_draw && (Party.secondsLeft() ?? 99) <= 4) flush();
  }, 500);
  socket.on('connect', () => {
    catchUp = true;
    if (sendQueue.length && view?.can_draw) flush();
  });

  // ── the drawing on this page: open or closed, and the server told, so a closed page gets no strokes ──
  function syncWatch() {
    if (!view?.game || !socket.connected) return;
    const key = view.game + '/' + socket.id;
    const on = key === watched.key && watched.on;
    if (on !== showDrawing) socket.emit('party_ink_watch', { game: view.game, on: showDrawing });
    watched = { key, on: showDrawing };
  }
  showButton.onclick = () => {
    showDrawing = !showDrawing;
    try { localStorage.setItem('fa_show_drawing', showDrawing ? '1' : '0'); } catch (error) { /* not kept */ }
    if (showDrawing) catchUp = true;
    if (view) renderBoard(false);
  };

  // ── searching: a guess ──
  let lastGuess = -Infinity;
  const animeSearch = Party.animeSearch(search, resultsBox, { mode: 'fan_art',
    allowed: () => Boolean(view?.can_guess), render: renderResults });

  function choose(result) {
    const now = performance.now();
    if (!view?.can_guess || now - lastGuess < GUESS_GAP) return;
    lastGuess = now;
    setTimeout(renderResults, GUESS_GAP);
    Party.send({ card: result.id });
    animeSearch.clear();            // a clean box, ready for the next guess
    Party.focusTyping();
  }
  function renderResults() {
    const follow = feedAtLatest();
    const guessing = Boolean(view?.can_guess);
    const wrong = new Set((view?.feed || []).filter(entry => entry.title && entry.name === playerName)
      .map(entry => entry.title));
    const waiting = performance.now() - lastGuess < GUESS_GAP;
    resultsBox.replaceChildren(...animeSearch.results.map(result => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'fa-result';
      button.dataset.resultId = result.id;
      const text = document.createElement('div');
      const details = [result.year || '', result.kind || ''].filter(Boolean).join(' · ');
      text.append(bold(result.title), Object.assign(document.createElement('small'), {
        textContent: [result.alt, details].filter(Boolean).join(' · ') }));
      // Only guessers search, and covers help them tell anime apart.
      button.append(Object.assign(document.createElement('img'), { src: result.cover, alt: '', loading: 'lazy' }), text);
      button.dataset.wrong = wrong.has(result.title);
      button.disabled = !socket.connected || !guessing || waiting;
      button.onclick = () => choose(result);
      return button;
    }));
    const query = search.value.trim();
    searchHint.hidden = !(animeSearch.pending || (query.length >= 2 && animeSearch.resultsFor === query && !animeSearch.results.length));
    setText(searchHint, animeSearch.pending ? 'Searching…' : 'Nothing found. Try another spelling, or its English or Japanese title.');
    animeSearch.mark();
    if (follow) feedWindow.scrollTop = feedWindow.scrollHeight;
  }

  // ── rendering ──
  function renderPick() {
    const picking = Boolean(view.can_pick);
    offersBox.hidden = !picking;
    Party.reroll(offersBox, 'Three new anime. These three won’t come back.');
    if (!picking) return;
    const key = JSON.stringify([view.turn, view.role_revision, view.offers]);
    if (offersBox.dataset.key !== key) {
      offersBox.dataset.key = key;
      offersBox.replaceChildren(...view.offers.map((offer, index) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'fa-offer';
        button.append(offer.title);
        if (offer.alt) button.append(Object.assign(document.createElement('small'), { textContent: offer.alt }));
        button.onclick = () => { if (view.can_pick) Party.send({ choice: String(index) }); };
        return button;
      }));
    }
    offersBox.querySelectorAll('button').forEach(button => { button.disabled = !socket.connected; });
  }

  function renderTarget() {
    const shown = view.target;
    target.hidden = !shown;
    if (!shown) return;
    const key = JSON.stringify(shown);
    if (target.dataset.key === key) return;
    target.dataset.key = key;
    target.replaceChildren('Draw: ' + shown.title);
    if (shown.alt) target.append(Object.assign(document.createElement('small'), { textContent: shown.alt }));
    target.append(Object.assign(document.createElement('em'), { textContent: 'No writing the title! Draw the story, a character, or the words in the title.' }));
  }

  function renderGuess() {
    const got = view.own_place !== null && view.phase === 'draw';
    guessBox.hidden = !(view.can_guess || got);
    chat.dataset.entry = String(!guessBox.hidden);
    if (guessBox.hidden) return;
    gotBox.hidden = !got;
    if (got) setText(gotBox, 'You got it! ' + ordinal(view.own_place) + '. Your points show at the answer.');
    const label = panel.querySelector('.fa-label');
    label.hidden = !view.can_guess;
    setText(label, 'Any season of the right anime counts.');
    search.hidden = resultsBox.hidden = got;
    search.disabled = !socket.connected || !view.can_guess;
    renderResults();
  }

  function feedAtLatest() {
    return feedWindow.scrollHeight - feedWindow.scrollTop - feedWindow.clientHeight <= 24;
  }

  function renderFeed() {
    const shownFeed = ['draw', 'result'].includes(view.phase);
    const round = view.game + '/' + view.turn;
    const follow = chat.hidden || feedBox.dataset.round !== round || feedAtLatest();
    chat.hidden = !shownFeed;
    if (!shownFeed) return;
    feedEmpty.hidden = Boolean(view.feed.length);
    feedBox.hidden = !view.feed.length;
    const key = JSON.stringify([round, view.feed, view.colors]);
    if (feedBox.dataset.key === key) return;
    feedBox.dataset.key = key;
    feedBox.dataset.round = round;
    feedBox.replaceChildren(...view.feed.map(entry => {
      const li = document.createElement('li');
      const text = document.createElement('span');
      if (entry.place) {
        text.className = 'fa-right';
        text.textContent = '✓ Got it · ' + ordinal(entry.place);
      } else {
        const mark = Object.assign(document.createElement('span'), { className: 'fa-wrong', textContent: '✗ ' });
        text.append(mark, entry.title);
      }
      li.append(chip(entry.name), text);
      return li;
    }));
    if (follow) feedWindow.scrollTop = feedWindow.scrollHeight;
  }

  function renderBoard(fresh) {
    const drawing = Boolean(view.can_draw);
    const offered = !drawing && (['draw', 'result'].includes(view.phase) || (view.phase === 'finished' && strokes.length > 0));
    showButton.hidden = !offered;
    showButton.disabled = !socket.connected;
    showButton.setAttribute('aria-expanded', String(showDrawing));
    setText(showButton.querySelector('span'), showDrawing ? 'Hide the drawing' : 'Show the drawing');
    showButton.querySelector('small').hidden = showDrawing;
    const showing = drawing || (offered && showDrawing);
    drawingArea.hidden = !(drawing || offered);
    board.hidden = !showing;
    workspace.dataset.layout = drawing ? 'artist' : view.phase === 'draw' ? (showing ? 'viewer-open' : 'viewer-closed')
      : showing ? 'review-open' : 'stacked';
    const key = view.game + '/' + view.turn;
    if (key !== inkKey && ['pick', 'draw'].includes(view.phase)) resetInk(key);
    if (showing) {
      fitCanvas();
      if (view.phase !== 'draw' && shown < strokes.length) drawIn();     // the answer: the whole drawing at once
    }
    fullNote.hidden = !(view.can_draw && view.ink_full);
    if (fresh && pointer !== null && !view.can_draw) { pointer = null; current = null; }
    if (!view.can_draw && sendQueue.length) flush();
    renderTools();
    syncWatch();
  }

  function renderHint() {
    const text = view.phase === 'draw' && view.role !== 'artist' && view.own_place === null ? view.hint : null;
    hintBox.hidden = !text;
    if (text) setText(hintBox, text.replace(/ /g, '  '));     // the letters are spaced out already
  }

  function renderAnswer() {
    const card = ['result', 'recap'].includes(view.phase) || (view.phase === 'finished' && view.card) ? view.card : null;
    answerBox.hidden = !card;
    if (!card) return;
    const award = (view.awards || []).find(entry => view.standings.some(player => player.you && player.name === entry.name));
    const key = JSON.stringify([view.turn, card, award, view.role, view.own_place, view.right]);
    if (answerBox.dataset.key === key) return;
    answerBox.dataset.key = key;
    const img = Object.assign(document.createElement('img'), { src: card.cover, alt: card.title });
    img.onclick = () => Party.preview(card);
    const text = document.createElement('div');
    text.append(bold(card.title));
    if (card.alt) text.append(Object.assign(document.createElement('small'), { textContent: card.alt }));
    const outcome = document.createElement('p');
    const got = view.right === 1 ? 'One player got it' : view.right ? view.right + ' players got it' : 'Nobody got it';
    if (view.role === 'artist') outcome.append(got + '.' + (award ? ' +' + pointsText(award.points) + ' for you.' : ''));
    else if (view.own_place) outcome.append(bold('You got it! '), ordinal(view.own_place) + ', +' + pointsText(award?.points || 0) + '.');
    else if (view.role === 'guesser') outcome.append('Not this time. ' + got + '.');
    else outcome.append(got + '.');
    text.append(outcome);
    answerBox.replaceChildren(img, text);
  }

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.hints, view.reroll]);
    const rules = panel.querySelector('.fa-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    const item = (...parts) => {
      const li = document.createElement('li');
      li.append(...parts);
      return li;
    };
    rules.replaceChildren(
      item('Each round, one player is the ', bold('artist'), ': they choose one of three anime, from well known to obscure, and draw it.'),
      ...(view.reroll ? [item('Once a round, the artist can ', bold('re-roll'), ' for three new anime. The old ones don’t come back.')] : []),
      item('Everyone else ', bold('guesses the anime'), ': search for it by name and tap it. Any season or spin-off of the right show counts.'),
      item('Wrong guesses show for everyone; a right one only shows a check mark. ', bold('No writing'), ' the title in the drawing!'),
      ...(view.hints ? [item('At half time the title shows as ', bold('blanks'), ', and a couple of its letters fill in near the end.')] : []),
      item('The artist changes every round, round the table. If you join mid-game, you’re in from the next round.'));
    panel.querySelector('.fa-scoring').replaceChildren(
      item(bold('First right guess:'), ' +' + pointsText(view.scoring.first) + '. ', bold('Each one after:'), ' +' + pointsText(view.scoring.later) + '.'),
      item(bold('Artist:'), ' +' + pointsText(view.scoring.artist) + ' for every two players who get it (rounded up).'));
  }

  function infoText() {
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const artist = view.artist || 'The artist';
    const count = view.right + '/' + view.guessing + ' got it.';
    switch (view.phase) {
      case 'lobby': return view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
      case 'waiting': return needMore || view.status || 'The next round starts soon.';
      case 'pick': return view.can_pick ? 'Pick one to draw. Only you can see these.' : artist + ' is choosing what to draw.';
      case 'draw':
        if (view.role === 'artist') return count + (view.status ? ' ' + view.status : '');
        return artist + ' is drawing. ' + count;
      case 'result': return view.status || '';
      case 'recap': return 'Round ' + view.round;
      default: return '';
    }
  }

  function render(snapshot, fresh) {
    view = snapshot;
    const key = [view.game, view.turn, view.phase, view.role_revision].join('/');
    if (key !== turnKey) {          // a new phase: a clean search box
      turnKey = key;
      animeSearch.clear();
      disarmClear();
    }
    renderRules();
    const titles = { lobby: 'Get ready', waiting: 'Next round', pick: view.can_pick ? 'Choose what to draw' : 'Choosing an anime',
      draw: view.role === 'artist' ? 'Draw it!' : view.own_place ? 'You got it!' : 'Guess the anime',
      result: 'The answer', recap: 'Round scores', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Fan Art');
    setText(panel.querySelector('.pp-info'), infoText());
    renderPick();
    renderTarget();
    renderHint();
    renderBoard(fresh);
    renderGuess();
    renderFeed();
    renderAnswer();
  }

  Party.register('fan_art', {
    panel, render, title: 'Fan Art',
    reset: () => { turnKey = ''; animeSearch.clear(); },
    acting: v => v.can_pick || v.can_draw || v.can_guess,
    typing: v => v.can_guess ? search : null,
    sitOutNote: (v, _name, you) => v.phase === 'draw' && v.artist && v.role === 'artist' && you
      ? ' Your drawing ends now.' : '',
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""

HTML = (HTML.replace("__PALETTE__", json.dumps(list(PALETTE))).replace("__SIZES__", json.dumps(list(SIZES)))
        .replace("__ERASER__", str(ERASER)).replace("__CANVAS__", str(CANVAS)).replace("__MOST_INK__", str(MOST_INK))
        .replace("__MOST_OPS__", str(MOST_OPS)).replace("__MOST_POINTS__", str(MOST_POINTS)))
