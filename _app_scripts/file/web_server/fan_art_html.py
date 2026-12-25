"""Fan Art on the player page: the artist's choice and drawing pad, everyone else's live view of the drawing and
their guesses (searching any anime), the feed of guesses, and the answer (shared parts in party_html).

The drawing pad (canvas, tools, sending and showing the strokes) is shared with the other drawing games: see
sketch_html."""

from _app_scripts.file.web_server import sketch_html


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
__SKETCH_CSS__
  #fan-art .fa-guess { display: flex; flex-direction: column; gap: 6px; min-width: 0 }
  #fan-art .fa-label { margin: 0 0 6px; color: #bbb; font-size: .9em }
  #fan-art .fa-got { margin: 0; padding: 10px 12px; background: #16261a; border: 2px solid #3cc85a; border-radius: 8px;
    font-weight: 800 }
  #fan-art .fa-input { width: 100%; box-sizing: border-box; padding: 12px; background: #222; border: 1px solid #444;
    border-radius: 8px; color: #fff; font: inherit; font-size: 1em }
  #fan-art .fa-input:focus { outline: none; border-color: #3a7abf }
  #fan-art .fa-results { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr));
    gap: 6px; max-height: min(160px, 23vh); overflow-y: auto; overscroll-behavior: contain; padding: 3px }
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
  #fan-art .fa-feed-heading { display: flex; justify-content: space-between; align-items: center; gap: 8px }
  #fan-art .fa-feed-heading h3 { margin: 0 0 4px }
  #fan-art .fa-log-toggle { display: none; border: 0; background: transparent; color: #9ccdf7; font: inherit;
    font-size: .8em; cursor: pointer; min-height: 30px; padding: 3px 6px }
  #fan-art .fa-latest { display: none }
  @media (max-width: 699px), (max-height: 500px) {
    #fan-art .fa-chat[data-artist="true"] .fa-log-toggle { display: block }
    #fan-art .fa-chat[data-artist="true"][data-expanded="false"] .fa-feed-window { display: none }
    #fan-art .fa-chat[data-artist="true"][data-expanded="false"] .fa-latest { display: grid }
    #fan-art .fa-chat[data-artist="true"] { padding: 6px 9px }
    #fan-art .fa-latest li { padding-block: 3px; font-size: .9em; min-width: 0 }
    #fan-art .fa-latest li span:last-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
  }
  @media (max-height: 730px) {
    #fan-art .fa-latest li:not(:last-child) { display: none }
  }
  #fan-art .fa-feed-window { flex: 1; min-height: 90px; overflow-y: auto; overscroll-behavior: contain; padding: 4px }
  #fan-art .fa-chat[data-entry="false"] .fa-feed-window { min-height: 24px; max-height: min(220px, 32vh) }
  #fan-art .fa-chat[data-entry="true"] .fa-guess { flex: none; padding-bottom: 8px; border-bottom: 1px solid #333 }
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
      grid-template-columns: minmax(0, 1fr) minmax(0, 180px); grid-template-areas: "target target" "drawing tools" "chat chat" }
    #fan-art .fa-workspace[data-layout="artist"] .fa-target { grid-area: target; margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-drawing-area { grid-area: drawing; min-width: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-tools { grid-area: tools; min-width: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-chat { grid-area: chat; margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-board { margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-tools { margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-palette { grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 4px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-shapes { gap: 4px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-tool-row { flex-wrap: wrap; gap: 4px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-sizes .fa-tool { width: 36px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-edits { margin: 0 }
  }
  /* An optional artist workspace. The normal page and its side panels are available on exit. */
  html:has(#fan-art[data-focus="true"]:not([hidden])) { overflow: hidden }
  #fan-art .fa-focus-header { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 8px;
    border: 1px solid #2a2a2a; background: #1a1a1a; border-radius: 8px; padding: 7px 10px; flex: none }
  #fan-art .fa-focus-prompt { flex: 1; min-width: 0; overflow-wrap: anywhere; line-height: 1.25 }
  #fan-art .fa-focus-prompt strong { display: block }
  #fan-art .fa-focus-prompt small { display: block; color: #aaa; font-size: .85em }
  #fan-art .fa-focus-timer { flex: none; min-width: 42px; text-align: center; font-size: 1.5em; font-weight: 800;
    padding: 6px 10px; background: #121221; border: 1px solid #424258; border-radius: 10px }
  #fan-art .fa-focus-timer[data-warning="true"] { color: #ff9c90 }
  #fan-art .fa-focus-actions { display: flex; justify-content: end; align-items: center; gap: 5px }
  #fan-art .fa-focus-rules { min-width: 36px; min-height: 38px }
  #fan-art .fa-focus-exit { min-height: 38px; flex: none }
  #fan-art[data-focus="true"]:not([hidden]) { position: fixed; inset: 0; z-index: 10000; width: auto; height: auto;
    max-width: none; box-sizing: border-box; padding: 12px; margin: 0; background: #131313; border: 0;
    overflow: auto; font-size: 14px }
  #fan-art[data-focus="true"] .pp-head { display: flex; flex-direction: column; box-sizing: border-box;
    height: 100%; margin: 0; padding: 0; gap: 10px; background: transparent; border: 0 }
  #fan-art[data-focus="true"] :is(.pp-header, .pp-info, .fa-target, .pp-action-status) { display: none !important }
  #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] { display: grid; flex: 1; min-height: 0;
    width: 100%; max-width: 1100px; margin: 0 auto; grid-template-columns: minmax(0, 1fr) minmax(300px, 380px);
    grid-template-rows: auto minmax(0, 1fr); grid-template-areas: "drawing tools" "drawing chat"; align-items: stretch;
    gap: 10px 14px }
  #fan-art[data-focus="true"] .fa-drawing-area { grid-area: drawing; min-width: 0; min-height: 0; container-type: size;
    display: grid; place-items: center }
  #fan-art[data-focus="true"] .fa-board { width: min(100cqw, 100cqh); max-width: none !important; margin: 0 !important }
  #fan-art[data-focus="true"] .fa-tools { grid-area: tools; min-width: 0; width: 100%; max-width: none; margin: 0;
    align-self: start; gap: 5px }
  #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] .fa-palette { grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 5px }
  #fan-art[data-focus="true"] .fa-swatch { aspect-ratio: auto; min-height: 0; height: 42px }
  #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] .fa-shapes { gap: 5px }
  #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] .fa-tool-row { flex-wrap: nowrap; gap: 5px }
  #fan-art[data-focus="true"] .fa-sizes .fa-tool { width: 36px }
  #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] .fa-edits { margin-left: auto; gap: 4px }
  #fan-art[data-focus="true"] .fa-chat { grid-area: chat; min-height: 0; margin: 0; align-self: start }
  #fan-art[data-focus="true"] .fa-chat[data-expanded="true"] { align-self: stretch }
  #fan-art[data-focus="true"] .fa-feed-window { max-height: none }
  @media (max-width: 699px) {
    #fan-art[data-focus="true"] { padding: 8px }
    #fan-art[data-focus="true"] .pp-head { gap: 8px }
    #fan-art[data-focus="true"] .fa-focus-header { gap: 5px; padding: 5px 7px }
    #fan-art[data-focus="true"] .fa-focus-timer { font-size: 1.3em; min-width: 32px; padding: 5px 7px }
    #fan-art[data-focus="true"] .fa-focus-exit { font-size: .8em; padding-inline: 6px }
    #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] { grid-template-columns: minmax(0, 1fr);
      grid-template-rows: minmax(160px, 1fr) auto auto; grid-template-areas: "drawing" "tools" "chat"; gap: 6px }
    #fan-art[data-focus="true"] .fa-tools { gap: 4px }
    #fan-art[data-focus="true"] .fa-palette { gap: 4px }
    #fan-art[data-focus="true"] .fa-swatch { height: 36px }
    #fan-art[data-focus="true"] .fa-tool { min-height: 42px }
    #fan-art[data-focus="true"] .fa-shapes .fa-tool { min-height: 46px }
    #fan-art[data-focus="true"] .fa-edits :is(.fa-undo, .fa-redo) .fa-icon-label { display: none }
    #fan-art[data-focus="true"] .fa-chat[data-expanded="true"] .fa-feed-window { max-height: 140px }
  }
  @media (min-width: 700px) and (max-height: 500px) {
    #fan-art[data-focus="true"] { padding: 8px }
    #fan-art[data-focus="true"] .pp-head { gap: 6px }
    #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] { grid-template-columns: minmax(0, 1fr) minmax(280px, 370px);
      grid-template-rows: auto minmax(0, 1fr); gap: 6px 10px }
    #fan-art[data-focus="true"] .fa-swatch { height: 30px }
    #fan-art[data-focus="true"] .fa-chat[data-expanded="true"] .fa-feed-window { max-height: 85px }
  }
</style>
<section id="fan-art" class="party-panel" hidden aria-label="Fan Art">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Fan Art</div><h2 class="pp-title"></h2></div>
      <button type="button" class="fa-tool fa-focus-open" hidden>Focus drawing</button>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="fa-focus-header" hidden>
      <div class="fa-focus-prompt"><strong></strong><small></small></div>
      <span class="fa-focus-timer" aria-label="Time remaining"></span>
      <div class="fa-focus-actions">
        <button type="button" class="fa-tool fa-focus-rules" title="Rules" aria-label="Rules">?</button>
        <button type="button" class="fa-tool fa-focus-exit">Exit focus</button>
      </div>
    </div>
    <div class="fa-answer" hidden></div>
    <div class="fa-offers" hidden></div>
    <div class="fa-workspace">
      <div class="fa-target" hidden></div>
      <p class="fa-hint" hidden aria-live="polite"></p>
      <div class="fa-drawing-area" hidden>
        <button type="button" class="fa-show" aria-expanded="false" hidden><span>Show the drawing</span><small>It’s on the screen</small></button>
        __SKETCH_BOARD__
      </div>
      __SKETCH_TOOLS__
      <section class="fa-chat" hidden aria-label="Guess log and entry">
        <div class="fa-guess" hidden>
          <p class="fa-label"></p>
          <p class="fa-got" hidden></p>
          <input class="fa-input fa-search" type="search" maxlength="80" placeholder="Search for an anime…"
                 aria-label="Search for an anime" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="search">
          <div class="fa-results"></div>
          <p class="fa-search-hint" hidden></p>
        </div>
        <div class="fa-feed-box">
          <div class="fa-feed-heading"><h3>Guess log</h3><button type="button" class="fa-log-toggle" aria-expanded="false" aria-controls="fa-full-log">Expand</button></div>
          <div class="fa-feed-window" id="fa-full-log"><p class="fa-feed-empty">No guesses yet.</p>
            <ul class="fa-feed" role="log" aria-label="Guesses"></ul></div>
          <ul class="fa-feed fa-latest" aria-label="Latest guesses"></ul>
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
  const focusHeader = panel.querySelector('.fa-focus-header');
  const focusOpen = panel.querySelector('.fa-focus-open');
  const focusExit = panel.querySelector('.fa-focus-exit');
  const focusTimer = panel.querySelector('.fa-focus-timer');
  const focusPrompt = panel.querySelector('.fa-focus-prompt');
  const guessBox = panel.querySelector('.fa-guess');
  const gotBox = panel.querySelector('.fa-got');
  const search = panel.querySelector('.fa-search');
  const resultsBox = panel.querySelector('.fa-results');
  const searchHint = panel.querySelector('.fa-search-hint');
  const feedBox = panel.querySelector('.fa-feed');
  const chat = panel.querySelector('.fa-chat');
  const feedWindow = panel.querySelector('.fa-feed-window');
  const feedEmpty = panel.querySelector('.fa-feed-empty');
  const latestFeed = panel.querySelector('.fa-latest');
  const logToggle = panel.querySelector('.fa-log-toggle');
  const answerBox = panel.querySelector('.fa-answer');
  let view = null;
  let turnKey = '';

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const ordinal = n => n + (n === 1 ? 'st' : n === 2 ? 'nd' : n === 3 ? 'rd' : 'th');

  // ── the drawing: the shared pad (sketch_html) ──
  const pad = SketchPad.create({ mode: 'fan_art', panel, board, tools: panel.querySelector('.fa-tools'),
    drawer: () => Boolean(view?.can_draw), live: () => view?.phase === 'draw' });
  function preference(key, fallback) {
    try {
      const value = localStorage.getItem(key);
      return value === null ? fallback : value === '1';
    } catch (error) { return fallback; }
  }
  function remember(key, value) {
    try { localStorage.setItem(key, value ? '1' : '0'); } catch (error) { /* private browsing */ }
  }
  let focusPreference = preference('fa_drawing_focus', null);

  socket.on('disconnect', () => {
    if (!view?.can_draw) return;
    // Exiting the full-screen workspace and reading the local rules don't need a connection.
    focusOpen.disabled = focusExit.disabled = panel.querySelector('.fa-focus-rules').disabled = false;
    logToggle.disabled = false;
    updateFocusClock();
  });

  showButton.onclick = () => {
    pad.setShowing(!pad.showing());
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

  function updateFocusClock() {
    if (panel.dataset.focus !== 'true' || panel.hidden || !view?.can_draw) return;
    if (!socket.connected) { setText(focusTimer, 'Offline'); focusTimer.dataset.warning = 'false'; return; }
    const time = Party.secondsLeft();
    setText(focusTimer, view.paused ? 'Paused' : time === null ? '—' : String(time));
    focusTimer.dataset.warning = String(!view.paused && time !== null && time <= 5);
  }

  function renderFocus() {
    const drawing = Boolean(view?.can_draw);
    // Small and short screens start in the drawing workspace, unless the artist chose otherwise.
    const autoFocus = window.matchMedia('(max-width: 760px), (max-height: 500px)').matches;
    const active = drawing && (focusPreference ?? autoFocus);
    panel.dataset.focus = String(active);
    focusOpen.hidden = !drawing || active;
    focusHeader.hidden = !active;
    focusOpen.disabled = focusExit.disabled = panel.querySelector('.fa-focus-rules').disabled = false;
    if (active && view.target) {
      setText(focusPrompt.querySelector('strong'), 'Draw: ' + view.target.title);
      const alt = view.target.alt && view.target.alt.toLowerCase() !== view.target.title.toLowerCase() ? view.target.alt + ' · ' : '';
      setText(focusPrompt.querySelector('small'), alt + view.right + '/' + view.guessing + ' got it');
      updateFocusClock();
    }
  }
  function chooseFocus(value) {
    pad.cancelLine();
    focusPreference = value;
    remember('fa_drawing_focus', value);
    renderFocus();
    pad.fit();
  }
  focusOpen.onclick = () => chooseFocus(true);
  focusExit.onclick = () => chooseFocus(false);
  panel.querySelector('.fa-focus-rules').onclick = () => panel.querySelector('.pp-rules-btn')?.click();
  setInterval(updateFocusClock, 200);
  window.addEventListener('resize', () => {
    if (view?.can_draw && !panel.hidden) renderFocus();
  });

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

  logToggle.onclick = () => {
    const expanded = chat.dataset.expanded !== 'true';
    chat.dataset.expanded = String(expanded);
    logToggle.setAttribute('aria-expanded', String(expanded));
    setText(logToggle, expanded ? 'Collapse' : 'Expand');
    if (expanded) feedWindow.scrollTop = feedWindow.scrollHeight;
  };

  function renderFeed() {
    const shownFeed = ['draw', 'result'].includes(view.phase);
    const round = view.game + '/' + view.turn;
    const follow = chat.hidden || feedBox.dataset.round !== round || feedAtLatest();
    chat.hidden = !shownFeed;
    chat.dataset.artist = String(Boolean(view.can_draw));
    logToggle.disabled = false;
    if (chat.dataset.round !== round) {
      chat.dataset.round = round;
      chat.dataset.expanded = 'false';
      logToggle.setAttribute('aria-expanded', 'false');
      setText(logToggle, 'Expand');
    }
    if (!shownFeed) return;
    feedEmpty.hidden = Boolean(view.feed.length);
    feedBox.hidden = !view.feed.length;
    const key = JSON.stringify([round, view.feed, view.colors]);
    if (feedBox.dataset.key === key) return;
    feedBox.dataset.key = key;
    feedBox.dataset.round = round;
    const entries = view.feed.map(entry => {
      const li = document.createElement('li');
      const text = document.createElement('span');
      if (entry.place) {
        text.className = 'fa-right';
        text.textContent = view.team_play ? '✓ Got it' : '✓ Got it · ' + ordinal(entry.place);
      } else {
        const mark = Object.assign(document.createElement('span'), { className: 'fa-wrong', textContent: '✗ ' });
        text.append(mark, entry.title);
      }
      li.append(chip(entry.name), text);
      return li;
    });
    feedBox.replaceChildren(...entries);
    latestFeed.replaceChildren(...entries.slice(-2).map(li => li.cloneNode(true)));
    if (!entries.length) latestFeed.append(Object.assign(document.createElement('li'), { textContent: 'No guesses yet.' }));
    if (follow) feedWindow.scrollTop = feedWindow.scrollHeight;
  }

  function renderBoard(fresh) {
    const drawing = Boolean(view.can_draw);
    const offered = !drawing && (['draw', 'result'].includes(view.phase) || (view.phase === 'finished' && pad.count() > 0));
    const showDrawing = pad.showing();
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
    if (key !== pad.key() && ['pick', 'draw'].includes(view.phase)) pad.reset(key);
    if (showing) {
      pad.fit();
      if (view.phase !== 'draw' && pad.behind()) pad.drawIn();     // the answer: the whole drawing at once
    }
    pad.setFull(view.can_draw && view.ink_full);
    if (fresh && pad.drawing() && !view.can_draw) pad.cancelLine();
    if (!view.can_draw && pad.waiting()) pad.flush();
    pad.renderTools();
    pad.syncWatch(view.game);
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
    const key = JSON.stringify([view.turn, card, award, view.role, view.own_place, view.right, view.guessing, view.team_play, view.solved_in, view.turn_team]);
    if (answerBox.dataset.key === key) return;
    answerBox.dataset.key = key;
    const img = Object.assign(document.createElement('img'), { src: card.cover, alt: card.title });
    img.onclick = () => Party.preview(card);
    const text = document.createElement('div');
    text.append(bold(card.title));
    if (card.alt) text.append(Object.assign(document.createElement('small'), { textContent: card.alt }));
    const outcome = document.createElement('p');
    if (view.team_play) {
      text.append(teamOutcome(award, outcome));
      answerBox.replaceChildren(img, text);
      return;
    }
    const got = view.right + ' of ' + view.guessing + ' guessers got it';
    if (view.role === 'artist') outcome.append(got + '.' + (award ? ' +' + pointsText(award.points) + ' for you.' : ''));
    else if (view.own_place) outcome.append(bold('You got it! '), ordinal(view.own_place) + ', +' + pointsText(award?.points || 0) + '.');
    else if (view.role === 'guesser') outcome.append('Not this time. ' + got + '.');
    else outcome.append(got + '.');
    text.append(outcome);
    answerBox.replaceChildren(img, text);
  }

  // Teams: who got it, for which team, and the points.
  function teamOutcome(award, outcome) {
    const guesser = (view.players || []).find(player => player.right === 1);
    const artist = (view.players || []).find(player => player.artist);
    if (!guesser) {
      outcome.append(view.role === 'artist' ? 'Nobody got it this time.' : 'Nobody got it.');
      return outcome;
    }
    const mine = view.your_team && view.your_team.name === view.turn_team && !view.open_turn;
    const time = view.solved_in === null || view.solved_in === undefined ? ''
      : ' in ' + Math.floor(view.solved_in / 60) + ':' + String(view.solved_in % 60).padStart(2, '0');
    if (view.own_place) outcome.append(bold('You got it' + time + '! '), '+' + pointsText(award?.points || 0) + '.');
    else {
      if (mine) outcome.append(bold('Your team got it! '));
      outcome.append(chip(guesser.name), ' got it' + (view.turn_team && !view.open_turn ? ' for ' : ''),
        ...(view.turn_team && !view.open_turn ? [Party.teamTag(view.turn_team)] : []), time + '. ');
      if (view.role === 'artist') outcome.append('+' + pointsText(award?.points || 0) + ' for you.');
      else if (guesser.points) outcome.append('+' + pointsText(guesser.points) + ' for ', chip(guesser.name),
        ...(artist?.points ? [', +' + pointsText(artist.points) + ' for ', chip(artist.name)] : []), '.');
    }
    return outcome;
  }

  // Teams: whose turn it is, above the drawing.
  function renderTeamTurn() {
    const artist = chip(view.artist || 'The artist');
    Party.teamTurn(workspace, ['pick', 'draw'].includes(view.phase), view.role === 'artist' ? {
      you: [bold('You’re drawing for '), Party.teamTag(view.turn_team), view.open_turn
        ? ': you’re a team of one, so every team can guess. The first right guess ends it.' : ': the first right guess ends it.']
    } : {
      open: [artist, ' is a team of one, so ', bold('every team'), ' can guess. The first right guess ends it.'],
      mine: [Party.teamTag(view.turn_team), ' ', bold('Your team’s turn. '), artist, ' is drawing: the first right guess ends it.'],
      theirs: [Party.teamTag(view.turn_team), ' ', artist, ' draws for their team. ', bold('Watch the screen'),
        ': you guess when your team draws.']
    });
  }

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.hints, view.reroll, view.team_play]);
    const rules = panel.querySelector('.fa-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    const item = (...parts) => {
      const li = document.createElement('li');
      li.append(...parts);
      return li;
    };
    if (view.team_play) {
      rules.replaceChildren(
        item('Each round, one player is the ', bold('artist'), ': they choose one of three anime, from well known to obscure, and draw it.'),
        ...(view.reroll ? [item('Once a round, the artist can ', bold('re-roll'), ' for three new anime. The old ones don’t come back.')] : []),
        item(bold('Their team guesses'), ': search for it by name and tap it; the other teams watch. Any season or spin-off of the right show counts.'),
        item('The ', bold('first right guess'), ' ends the drawing. ', bold('No writing'), ' the title in the drawing!'),
        item(bold('Drawing tools:'), ' Drag to draw lines, boxes and ovals. Use the filled box or oval tools to draw solid shapes. Tap an area with the paint bucket to colour it.'),
        ...(view.hints ? [item('At half time the title shows as ', bold('blanks'), ', and a couple of its letters fill in near the end.')] : []),
        item('Artists go ', bold('team by team'), ', and every team gets the same number of turns.'),
        item('A team of one has nobody to guess for them, so ', bold('every team'), ' can guess their drawings.'));
      panel.querySelector('.fa-scoring').replaceChildren(
        item(bold('Right guess:'), ' +' + pointsText(view.scoring.first) + ' for the guesser and +' + pointsText(view.scoring.first) + ' for the artist.'));
      return;
    }
    rules.replaceChildren(
      item('Each round, one player is the ', bold('artist'), ': they choose one of three anime, from well known to obscure, and draw it.'),
      ...(view.reroll ? [item('Once a round, the artist can ', bold('re-roll'), ' for three new anime. The old ones don’t come back.')] : []),
      item('Everyone else ', bold('guesses the anime'), ': search for it by name and tap it. Any season or spin-off of the right show counts.'),
      item('Wrong guesses show for everyone; a right one only shows a check mark. ', bold('No writing'), ' the title in the drawing!'),
      item(bold('Drawing tools:'), ' Drag to draw lines, boxes and ovals. Use the filled box or oval tools to draw solid shapes. Tap an area with the paint bucket to colour it.'),
      ...(view.hints ? [item('At half time the title shows as ', bold('blanks'), ', and a couple of its letters fill in near the end.')] : []),
      item('The artist changes every round, round the table. Join any time while the artist is choosing or drawing.'));
    panel.querySelector('.fa-scoring').replaceChildren(
      item(bold('First right guess:'), ' +' + pointsText(view.scoring.first) + '. ', bold('Second:'),
        ' +' + pointsText(view.scoring.second) + '. ', bold('Later:'), ' +' + pointsText(view.scoring.later) + '.'),
      item(bold('Artist:'), ' Points depend on the share of this round’s guessers who get it. Late arrivals count only if they guess.'),
      item(view.scoring.share_tiers + ' points.'));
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
        if (view.team_play) return view.role === 'artist' ? (view.status || 'Draw it!')
          : view.plays_turn ? artist + ' is drawing' + (view.open_turn ? '.' : ' for your team.') : 'Watch the screen.';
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
      pad.disarmClear();
    }
    renderRules();
    const titles = { lobby: 'Get ready', waiting: 'Next round', pick: view.can_pick ? 'Choose what to draw' : 'Choosing an anime',
      draw: view.role === 'artist' ? 'Draw it!' : view.own_place ? 'You got it!'
        : view.team_play && !view.plays_turn ? view.turn_team + ' is guessing' : 'Guess the anime',
      result: 'The answer', recap: 'Round scores', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Fan Art');
    setText(panel.querySelector('.pp-info'), infoText());
    renderTeamTurn();
    renderPick();
    renderTarget();
    renderHint();
    renderFocus();
    renderBoard(fresh);
    renderGuess();
    renderFeed();
    renderAnswer();
  }

  Party.register('fan_art', {
    panel, render, title: 'Fan Art',
    reset: () => { turnKey = ''; animeSearch.clear(); pad.cancelLine(); panel.dataset.focus = 'false'; },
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

HTML = (HTML.replace("__SKETCH_CSS__", sketch_html.css("#fan-art").strip("\n")).replace("__SKETCH_BOARD__", sketch_html.BOARD)
        .replace("__SKETCH_TOOLS__", sketch_html.TOOLS))
