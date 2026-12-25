"""Abridged on the player page: the draft (a hand of covers to keep, each with its synopsis on request), the clue
giver's card (title, facts, the synopsis with the title's words blanked) with Skip (counting down to when it opens),
the anime search with its cooldown for everyone else, the guess log, the countdown before each turn, the stage
announcements and the turn's summary (shared parts in party_html). When the clue giver's card changes while its title
is out of view (drawing, on a phone, it's scrolled away above the pad), a toast at the top names the new one.

Synopses aren't in the views, which go to every page on every change: a page asks for the one it shows
('party_card_info'), and the server only answers for a card in that player's hand or the clue giver's card in play.

The Sketch stage draws with the pad shared with the other drawing games: see sketch_html."""

from _app_scripts.file.web_server import sketch_html


HTML = r"""
<style>
  #abridged .ab-stage { display: inline-block; padding: 2px 8px; border-radius: 4px; background: #f0bc34; color: #000;
    font-size: .72em; font-weight: 800; letter-spacing: .14em }
  #abridged .ab-turnline { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; margin: 12px 0 0; color: #aaa;
    font-size: .9em }
  #abridged .ab-card { display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 12px; margin: 12px 0 0; padding: 12px;
    background: #111; border: 1px solid #2a2a2a; border-radius: 10px }
  #abridged .ab-card[data-cover="false"] { grid-template-columns: minmax(0, 1fr) }
  #abridged .ab-card > img { width: 92px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 6px; background: #000;
    cursor: zoom-in }
  #abridged .ab-card-text { min-width: 0 }
  #abridged .ab-title { margin: 6px 0 2px; font-size: 1.4em; font-weight: 800; line-height: 1.2; overflow-wrap: break-word }
  #abridged .ab-alt { color: #ccc; font-size: .9em; overflow-wrap: break-word }
  #abridged .ab-facts { color: #aaa; font-size: .85em }
  #abridged .ab-rule { margin-top: 8px; color: #f6b26b; font-size: .9em; font-weight: 600 }
  #abridged .ab-syn-wrap { grid-column: 1 / -1; position: relative }
  #abridged .ab-syn { max-height: min(260px, 34dvh); overflow-y: auto; overscroll-behavior: contain; padding: 2px 12px;
    background: #0c0c0c; border: 1px solid #262626; border-radius: 8px; color: #ccc; font-size: .92em; line-height: 1.55 }
  #abridged .ab-syn p { margin: 8px 0 }
  #abridged .ab-syn-wrap[data-more="true"] .ab-syn { -webkit-mask-image: linear-gradient(#000 calc(100% - 48px), transparent);
    mask-image: linear-gradient(#000 calc(100% - 48px), transparent) }
  #abridged .ab-more { position: absolute; right: 10px; bottom: 6px; padding: 2px 9px; border-radius: 10px; background: #2a2a2a;
    color: #ddd; font-size: .78em; font-weight: 700; pointer-events: none }
  #abridged .ab-syn-wrap:not([data-more="true"]) .ab-more { display: none }
  #abridged .ab-syn-fold { grid-column: 1 / -1 }
  #abridged .ab-syn-fold summary { cursor: pointer; color: #aaa; font-size: .9em; min-height: 30px }
  #abridged .ab-syn-fold .ab-syn { margin-top: 6px; max-height: 150px }
  #abridged .ab-blank { display: inline-block; height: .95em; vertical-align: -.1em; border-radius: 3px;
    background: repeating-linear-gradient(135deg, #4a3a14 0 6px, #3a2e10 6px 12px); box-shadow: inset 0 0 0 1px #8a6a1e }
  #abridged .ab-quiet { color: #888 }
  #abridged .ab-actions { display: flex; align-items: center; gap: 12px; margin: 12px 0 0 }
  #abridged .ab-skip { flex: none; min-width: 140px; min-height: 52px; padding: 0 22px; border-radius: 8px; border: 1px solid #666;
    background: #2c2c2c; color: #fff; font: inherit; font-size: 1.1em; font-weight: 800; cursor: pointer }
  #abridged .ab-skip:hover:not(:disabled) { background: #383838 }
  #abridged .ab-skip:disabled { cursor: default; opacity: .55 }
  #abridged .ab-count { color: #aaa; font-size: .9em; line-height: 1.4 }
  #abridged .ab-count strong { color: #fff }
  #abridged .ab-got { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 6px }
  #abridged .ab-got li { display: flex; align-items: center; gap: 10px; padding: 6px 8px; background: #1a1a1a;
    border: 1px solid #2a2a2a; border-radius: 8px; min-width: 0 }
  #abridged .ab-got img { flex: none; width: 30px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 3px; background: #000;
    cursor: zoom-in }
  #abridged .ab-got-title { flex: 1; min-width: 0; font-weight: 700; overflow-wrap: anywhere }
  #abridged .ab-got-title small { display: block; color: #f0bc34; font-weight: 600 }
  #abridged .ab-got .pp-chip { flex: none; max-width: 100%; overflow-wrap: anywhere }
  #abridged .ab-got-who { flex: none; max-width: 45%; display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 4px }
  #abridged .ab-keep { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; margin: 12px 0 8px;
    color: #aaa; font-size: .9em }
  #abridged .ab-keep strong { color: #6fdc86; font-size: 1.15em }
  #abridged .ab-hand { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px }
  #abridged .ab-pick-wrap { position: relative }
  #abridged .ab-pick { display: block; width: 100%; padding: 0; overflow: hidden; background: #1a1a1a; border: 2px solid #2a2a2a;
    border-radius: 8px; color: #fff; font: inherit; text-align: left; cursor: pointer }
  #abridged .ab-pick:disabled { cursor: default; opacity: .6 }
  #abridged .ab-pick img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: cover; background: #000 }
  #abridged .ab-pick span { display: block; padding: 6px 7px; font-size: .82em; font-weight: 700; line-height: 1.2;
    min-height: 2.4em; overflow-wrap: anywhere }
  #abridged .ab-pick[aria-pressed="true"] { border-color: #3cc85a; box-shadow: 0 0 0 2px #3cc85a }
  #abridged .ab-pick[aria-pressed="true"]::after { content: '\2713  Kept'; position: absolute; left: 6px; top: 6px;
    padding: 2px 7px; border-radius: 4px; background: #3cc85a; color: #000; font-size: .78em; font-weight: 800 }
  #abridged .ab-pick[aria-pressed="false"] img { filter: saturate(.85) brightness(.9) }
  #abridged .ab-info { position: absolute; right: 6px; top: 6px; width: 30px; height: 30px; padding: 0; border-radius: 50%;
    border: 1px solid #777; background: rgba(0, 0, 0, .75); color: #fff; font: italic 700 15px Georgia, serif; cursor: pointer }
  #abridged .ab-chat { display: flex; flex-direction: column; gap: 10px; min-width: 0; margin-top: 12px; padding: 10px;
    background: #111; border: 1px solid #333; border-radius: 10px }
  #abridged .ab-guess { display: flex; flex-direction: column; gap: 6px; min-width: 0 }
  #abridged .ab-chat[data-entry="true"] .ab-guess { padding-bottom: 8px; border-bottom: 1px solid #333 }
  #abridged .ab-label { margin: 0; color: #bbb; font-size: .9em }
  #abridged .ab-cool { display: grid; gap: 6px; padding: 9px 12px; background: #2c1f1e; border: 1px solid #77453f;
    border-radius: 8px; color: #ffc2b8; font-weight: 600 }
  #abridged .ab-cool-bar { height: 5px; background: #3d2725; border-radius: 3px; overflow: hidden }
  #abridged .ab-cool-bar span { display: block; height: 100%; background: #ff9c90 }
  #abridged .ab-cool[data-reason="right"] { background: #16261a; border-color: #35764a; color: #a0ebb3 }
  #abridged .ab-cool[data-reason="right"] .ab-cool-bar span { background: #6fdc86 }
  #abridged .ab-input { width: 100%; box-sizing: border-box; padding: 12px; background: #222; border: 1px solid #444;
    border-radius: 8px; color: #fff; font: inherit; font-size: 1em }
  #abridged .ab-input:focus { outline: none; border-color: #3a7abf }
  #abridged .ab-results { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); gap: 6px;
    max-height: min(176px, 26vh); overflow-y: auto; overscroll-behavior: contain; padding: 3px }
  #abridged .ab-results:empty { display: none }
  #abridged .ab-result { display: flex; gap: 10px; align-items: center; width: 100%; padding: 6px; background: #1a1a1a;
    border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit; text-align: left; cursor: pointer }
  #abridged .ab-result:hover:not(:disabled), #abridged .ab-result[data-search-active="true"] { background: #222; border-color: #3a7abf }
  #abridged .ab-result:disabled { cursor: default; opacity: .55 }
  #abridged .ab-result[data-wrong="true"] { border-color: #6a2a2a }
  #abridged .ab-result img { flex: none; width: 32px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #abridged .ab-result div { min-width: 0; line-height: 1.25 }
  #abridged .ab-result strong { display: block; font-size: .92em; overflow-wrap: break-word }
  #abridged .ab-result small { display: block; color: #999; font-size: .78em; overflow-wrap: break-word }
  #abridged .ab-search-hint { margin: 0; color: #888; font-size: .85em }
  #abridged .ab-feed-box h3 { margin: 0 0 4px }
  #abridged .ab-feed-window { min-height: 24px; max-height: min(220px, 32vh); overflow-y: auto; overscroll-behavior: contain;
    padding: 4px }
  #abridged .ab-feed-window[data-earlier="true"] { -webkit-mask-image: linear-gradient(transparent, #000 28px);
    mask-image: linear-gradient(transparent, #000 28px) }
  #abridged .ab-feed { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px }
  #abridged .ab-feed li { display: flex; align-items: flex-start; gap: 8px; padding: 5px 2px; border-bottom: 1px solid #292929;
    color: #ccc; font-size: .9em; min-width: 0 }
  #abridged .ab-feed li:last-child { border-bottom: 0 }
  #abridged .ab-feed li .pp-chip { flex: none; max-width: 45%; overflow-wrap: anywhere }
  #abridged .ab-feed li span:last-child { min-width: 0; overflow-wrap: anywhere }
  #abridged .ab-right { color: #6fdc86; font-weight: 700 }
  #abridged .ab-wrong { color: #e66 }
  #abridged .ab-feed-empty { margin: 0; color: #888; font-size: .9em }
  #abridged .ab-show { display: flex; align-items: center; gap: 8px; width: 100%; margin: 12px 0 0; padding: 10px 12px;
    background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px; color: #ddd; font: inherit; font-size: .95em;
    text-align: left; cursor: pointer }
  #abridged .ab-show::before { content: '\25B8'; color: #888 }
  #abridged .ab-show[aria-expanded="true"]::before { content: '\25BE' }
  #abridged .ab-show:hover:not(:disabled) { background: #222; color: #fff }
  #abridged .ab-show small { margin-left: auto; color: #888; font-size: .85em }
  #abridged .ab-drawing-area .fa-board { margin-top: 12px }
__SKETCH_CSS__
  #abridged .ab-you { margin: 12px 0 0; padding: 10px 12px; background: #16261a; border: 2px solid #3cc85a; border-radius: 8px;
    font-weight: 800 }
  #abridged .ab-stagecard { margin: 12px 0 0; padding: 22px 16px; border-radius: 12px; background: #f0bc34; color: #000;
    text-align: center }
  #abridged .ab-stagecard small { font-weight: 800; letter-spacing: .18em }
  #abridged .ab-stagecard h3 { color: #000; margin: 4px 0 6px; font-size: 2.6em; line-height: 1.05 }
  #abridged .ab-stagecard p { margin: 0; font-weight: 600 }
  #abridged .ab-ready { margin: 12px 0 0; text-align: center }
  #abridged .ab-ready p { display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 6px; margin: 0;
    color: #ccc; font-size: 1.05em }
  #abridged .ab-ready-n { display: block; color: #fff; font-size: 4em; font-weight: 900; line-height: 1.1 }
  /* On the page's body, not in the panel: the panel is a size container, which would pin it to the panel. */
  #ab-toast { position: fixed; left: 50%; top: 86px; z-index: 950; transform: translateX(-50%); box-sizing: border-box;
    width: min(92vw, 440px); padding: 10px 16px 12px; background: rgba(17, 17, 17, .97); border: 2px solid #f0bc34;
    border-radius: 10px; box-shadow: 0 8px 22px rgba(0, 0, 0, .55); color: #fff; font-family: 'Segoe UI', sans-serif;
    text-align: center; pointer-events: none; animation: ab-toast-in .18s ease-out }
  #ab-toast[hidden] { display: none }
  #ab-toast small { display: block; color: #bbb; font-size: .85em; font-weight: 700 }
  #ab-toast .ab-toast-got { color: #6fdc86 }
  #ab-toast strong { display: block; margin-top: 2px; font-size: 1.3em; font-weight: 800; line-height: 1.2;
    overflow-wrap: break-word }
  @keyframes ab-toast-in { from { opacity: 0; transform: translate(-50%, -8px) } }
  #abridged .ab-carry { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 12px 0 0; font-size: 1.05em }
  @container party-content (min-width: 640px) {
    #abridged .ab-workspace[data-layout="giver"] { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      gap: 12px; align-items: start; grid-template-areas: "clue clue" "got chat" }
    #abridged .ab-workspace[data-layout="giver"] .ab-clue { grid-area: clue }
    #abridged .ab-workspace[data-layout="giver"] .ab-got { grid-area: got; margin: 12px 0 0 }
    #abridged .ab-workspace[data-layout="giver"] .ab-chat { grid-area: chat }
  }
  @container party-content (width < 720px) {
    #abridged .ab-workspace[data-layout="watcher"] { display: grid; grid-template-areas: "guess" "drawing" "feed" }
    #abridged .ab-workspace[data-layout="watcher"] .ab-chat { display: contents }
    #abridged .ab-workspace[data-layout="watcher"] .ab-guess { grid-area: guess }
    #abridged .ab-workspace[data-layout="watcher"] .ab-drawing-area { grid-area: drawing; min-width: 0 }
    #abridged .ab-workspace[data-layout="watcher"] .fa-board { max-width: min(430px, max(200px, calc(100dvh - 465px))) }
    #abridged .ab-workspace[data-layout="watcher"] .ab-feed-box { grid-area: feed }
    #abridged .ab-workspace[data-layout="watcher"] :is(.ab-guess, .ab-feed-box) { min-width: 0; margin-top: 12px;
      padding: 10px; background: #111; border: 1px solid #333; border-radius: 10px }
  }
  @container party-content (min-width: 720px) {
    #abridged .ab-workspace[data-layout="sketcher"] { display: grid; gap: 12px; align-items: start; margin-top: 12px;
      grid-template-columns: minmax(0, 52%) minmax(0, 1fr); grid-template-areas: "drawing clue" "drawing tools" "drawing chat" }
    #abridged .ab-workspace[data-layout="sketcher"] .ab-clue { grid-area: clue }
    #abridged .ab-workspace[data-layout="sketcher"] .ab-drawing-area { grid-area: drawing; min-width: 0 }
    #abridged .ab-workspace[data-layout="sketcher"] .fa-tools { grid-area: tools; min-width: 0 }
    #abridged .ab-workspace[data-layout="sketcher"] .ab-chat { grid-area: chat }
    #abridged .ab-workspace[data-layout="sketcher"] :is(.ab-card, .ab-chat, .ab-actions, .fa-tools, .fa-board) { margin-top: 0 }
    #abridged .ab-workspace[data-layout="sketcher"] .ab-clue .ab-actions { margin-top: 10px }
    #abridged .ab-workspace[data-layout="sketcher"] .fa-board { max-width: min(100%, 560px, max(240px, calc(100dvh - 200px))) }
    #abridged .ab-workspace[data-layout="watcher"] { display: grid; gap: 12px; align-items: start;
      grid-template-columns: minmax(0, 45%) minmax(0, 1fr); grid-template-areas: "drawing chat" }
    #abridged .ab-workspace[data-layout="watcher"] .ab-drawing-area { grid-area: drawing; min-width: 0 }
    #abridged .ab-workspace[data-layout="watcher"] .ab-chat { grid-area: chat }
  }
  #abridged .ab-dialog { width: min(520px, calc(100vw - 32px)); max-height: calc(100dvh - 48px); margin: auto; padding: 0;
    background: #1a1a1a; border: 1px solid #3a3a3a; border-radius: 12px; color: #ddd }
  #abridged .ab-dialog[open] { display: flex; flex-direction: column }
  #abridged .ab-dialog::backdrop { background: rgba(0, 0, 0, .6) }
  #abridged .ab-dialog-head { display: flex; gap: 12px; align-items: center; padding: 14px 16px; border-bottom: 1px solid #2a2a2a }
  #abridged .ab-dialog-head img { width: 54px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #abridged .ab-dialog-head div { min-width: 0 }
  #abridged .ab-dialog-head strong { display: block; color: #fff; font-size: 1.1em; overflow-wrap: break-word }
  #abridged .ab-dialog-head small { display: block; color: #aaa }
  #abridged .ab-dialog-body { overflow-y: auto; padding: 4px 16px; line-height: 1.55; font-size: .92em }
  #abridged .ab-dialog-body p { margin: 10px 0 }
  #abridged .ab-dialog-actions { display: flex; gap: 10px; justify-content: flex-end; padding: 12px 16px;
    border-top: 1px solid #2a2a2a }
  #abridged .ab-dialog-actions button { min-height: 44px; padding: 8px 18px; border-radius: 8px; border: 1px solid #444;
    background: #222; color: #ddd; font: inherit; font-weight: 700; cursor: pointer }
  #abridged .ab-dialog-actions .ab-keep-btn { background: #2a6a2a; border-color: #2a6a2a; color: #fff }
  #abridged .ab-dialog-actions button:disabled { cursor: default; opacity: .55 }
</style>
<section id="abridged" class="party-panel" hidden aria-label="Abridged">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Abridged</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <p class="ab-turnline" hidden><span class="ab-stage"></span><span class="ab-turncount"></span></p>
    <div class="ab-draft" hidden>
      <div class="ab-keep"><span class="ab-kept"></span><span>Tap to keep · ⓘ for the synopsis</span></div>
      <div class="ab-hand"></div>
    </div>
    <div class="ab-stagecard" hidden><small></small><h3></h3><p></p></div>
    <div class="ab-ready" hidden aria-live="polite"><p></p><strong class="ab-ready-n"></strong></div>
    <p class="ab-carry" hidden></p>
    <div class="ab-you" hidden></div>
    <div class="ab-workspace">
      <div class="ab-clue" hidden>
        <div class="ab-card"></div>
        <div class="ab-actions"><button type="button" class="ab-skip">Skip</button><span class="ab-count"></span></div>
      </div>
      <div class="ab-drawing-area" hidden>
        <button type="button" class="ab-show" aria-expanded="false" hidden><span>Show the drawing</span><small>It’s on the screen</small></button>
        __SKETCH_BOARD__
      </div>
      __SKETCH_TOOLS__
      <section class="ab-chat" hidden aria-label="Guesses">
        <div class="ab-guess" hidden>
          <p class="ab-label"></p>
          <div class="ab-cool" role="status" hidden><span></span><span class="ab-cool-bar"><span></span></span></div>
          <input class="ab-input" type="search" maxlength="80" placeholder="Search for an anime…"
                 aria-label="Search for an anime" autocomplete="off" autocapitalize="none" spellcheck="false">
          <div class="ab-results"></div>
          <p class="ab-search-hint" hidden></p>
        </div>
        <div class="ab-feed-box">
          <h3>Guess log</h3>
          <div class="ab-feed-window"><p class="ab-feed-empty">No guesses yet.</p>
            <ul class="ab-feed" role="log" aria-label="Guesses"></ul></div>
        </div>
      </section>
      <ul class="ab-got" hidden aria-label="Cards got this turn"></ul>
    </div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="ab-rules"></ol>
    <h4>Scoring</h4>
    <ul class="ab-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
  <dialog class="ab-dialog" aria-label="Synopsis">
    <div class="ab-dialog-head"><img alt=""><div><strong></strong><small></small></div></div>
    <div class="ab-dialog-body"></div>
    <div class="ab-dialog-actions"><button type="button" class="ab-close">Close</button><button type="button" class="ab-keep-btn"></button></div>
  </dialog>
</section>
<script>
(() => {
  const GUESS_GAP = 550;          // ms between guesses (the server allows two a second)

  const panel = document.getElementById('abridged');
  const { chip, setText } = Party;
  const $ = selector => panel.querySelector(selector);
  const workspace = $('.ab-workspace');
  const turnline = $('.ab-turnline');
  const draftBox = $('.ab-draft');
  const handBox = $('.ab-hand');
  const stageCard = $('.ab-stagecard');
  const carryLine = $('.ab-carry');
  const readyBox = $('.ab-ready');
  const youBox = $('.ab-you');
  const clueBox = $('.ab-clue');
  const cardBox = $('.ab-card');
  const skipButton = $('.ab-skip');
  const countLine = $('.ab-count');
  const drawingArea = $('.ab-drawing-area');
  const showButton = $('.ab-show');
  const board = $('.fa-board');
  const gotList = $('.ab-got');
  const chat = $('.ab-chat');
  const guessBox = $('.ab-guess');
  const coolBox = $('.ab-cool');
  const search = $('.ab-input');
  const resultsBox = $('.ab-results');
  const searchHint = $('.ab-search-hint');
  const feedWindow = $('.ab-feed-window');
  const feedList = $('.ab-feed');
  const feedEmpty = $('.ab-feed-empty');
  const toast = Object.assign(document.createElement('div'), { id: 'ab-toast', hidden: true });
  toast.setAttribute('role', 'status');
  document.body.append(toast);
  const dialog = $('.ab-dialog');
  let view = null;
  let phaseKey = '';
  let lockEnd = 0, lockSpan = 1, lockSnapshotTime = 0;
  let skipOpens = 0;                  // performance.now() when Skip opens: the view's skip_in, counted down here
  const info = new Map();             // card details asked for: game/id -> the server's answer

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const bold = text => el('strong', '', text);
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const plural = (count, noun) => count + ' ' + noun + (count === 1 ? '' : 's');

  // ── card details, asked for one at a time ──
  function cardInfo(id) {
    const key = view.game + '/' + id;
    if (!info.has(key)) {
      info.set(key, null);
      socket.emit('party_card_info', { game: view.game, id });
    }
    return info.get(key);
  }
  socket.on('party_card_info', data => {
    if (!data || typeof data.id !== 'string') return;
    info.set(data.game + '/' + data.id, data.card || { missing: true });
    if (view && !panel.hidden) render(view, false);
  });
  socket.on('connect', () => {      // answers lost while offline are asked for again
    for (const [key, value] of info) if (value === null) info.delete(key);
  });

  // The synopsis as paragraphs, with the title's words (when blanked) as striped bars of about their length.
  function synopsisNodes(card) {
    const paragraphs = [el('p')];
    const pieces = card.synopsis || [];
    if (!pieces.length) {
      paragraphs[0].className = 'ab-quiet';
      paragraphs[0].textContent = card.genres ? 'No synopsis. Genres: ' + card.genres + '.' : 'No synopsis for this one.';
      return paragraphs;
    }
    for (const [text, blank] of pieces) {
      if (blank) {
        const bar = el('span', 'ab-blank');
        bar.style.width = Math.max(2.2, text.length * .62).toFixed(1) + 'em';
        bar.setAttribute('role', 'img');
        bar.setAttribute('aria-label', 'a word of the title');
        paragraphs.at(-1).append(bar);
        continue;
      }
      text.split(/\n\s*\n/).forEach((part, index) => {
        if (index) paragraphs.push(el('p'));
        paragraphs.at(-1).append(part);
      });
    }
    return paragraphs.filter(p => p.childNodes.length);
  }
  function markMore(wrap) {
    const box = wrap.querySelector('.ab-syn');
    wrap.dataset.more = String(box.scrollHeight - box.scrollTop - box.clientHeight > 4);
  }

  // ── the draft ──
  let openCard = null;
  function renderDraft() {
    const drafting = view.phase === 'draft' && view.hand.length > 0;
    draftBox.hidden = !drafting;
    if (!drafting) { if (dialog.open) dialog.close(); return; }
    const kept = new Set(view.kept);
    const counter = $('.ab-kept');
    counter.replaceChildren('Kept ', bold(String(kept.size)), ' of ' + view.keep);
    const key = JSON.stringify([view.game, view.hand.map(card => card.id)]);
    if (handBox.dataset.key !== key) {
      handBox.dataset.key = key;
      handBox.replaceChildren(...view.hand.map(card => {
        const wrap = el('div', 'ab-pick-wrap');
        const pick = el('button', 'ab-pick');
        pick.type = 'button';
        pick.dataset.id = card.id;
        pick.append(Object.assign(el('img'), { src: card.cover, alt: '', loading: 'lazy', referrerPolicy: 'no-referrer' }),
          el('span', '', card.title));
        pick.onclick = () => keep(card.id);
        const more = el('button', 'ab-info', 'i');
        more.type = 'button';
        more.setAttribute('aria-label', 'Synopsis of ' + card.title);
        more.onclick = () => openInfo(card);
        wrap.append(pick, more);
        return wrap;
      }));
    }
    handBox.querySelectorAll('.ab-pick').forEach(button => {
      button.setAttribute('aria-pressed', String(kept.has(button.dataset.id)));
      button.disabled = !socket.connected;
    });
    if (dialog.open && openCard) renderInfo();
  }
  function keep(id) {
    if (view?.phase !== 'draft') return;
    if (!view.kept.includes(id) && view.kept.length >= view.keep) {
      Party.setText($('.pp-action-status'), 'You’ve kept ' + view.keep + '. Tap a kept card to let it go first.');
      $('.pp-action-status').hidden = false;
      return;
    }
    Party.send({ card: id });
  }
  function openInfo(card) {
    openCard = card;
    renderInfo();
    if (!dialog.open) dialog.showModal();
  }
  function renderInfo() {
    const details = cardInfo(openCard.id);
    const img = dialog.querySelector('img');
    img.src = openCard.cover;
    setText(dialog.querySelector('strong'), openCard.title);
    setText(dialog.querySelector('small'), details ? [details.alt, details.facts].filter(Boolean).join(' · ') : '');
    const body = dialog.querySelector('.ab-dialog-body');
    const bodyKey = JSON.stringify([openCard.id, Boolean(details)]);
    if (body.dataset.key !== bodyKey) {
      body.dataset.key = bodyKey;
      body.scrollTop = 0;
      body.replaceChildren(...(details && !details.missing ? synopsisNodes(details)
        : [el('p', 'ab-quiet', details ? 'No details for this one.' : 'Loading…')]));
    }
    const kept = view.kept.includes(openCard.id);
    const button = dialog.querySelector('.ab-keep-btn');
    setText(button, kept ? 'Let it go' : 'Keep it');
    button.disabled = !socket.connected || view.phase !== 'draft' || (!kept && view.kept.length >= view.keep);
  }
  dialog.querySelector('.ab-close').onclick = () => dialog.close();
  dialog.querySelector('.ab-keep-btn').onclick = () => { if (openCard) keep(openCard.id); dialog.close(); };
  dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });

  // ── the clue giver's card ──
  // A new card while its title is out of view (scrolled away while drawing, say): a toast names it for a moment, with
  // what happened to the last one. It doesn't take a tap, so the pad under it still draws.
  const TOAST_MS = 3500;
  let toastCard = null, toastStage = null, toastTimer = null;
  function hideToast() {
    clearTimeout(toastTimer);
    toast.hidden = true;
  }
  function cardToast(target) {
    const key = view.game + '/' + target.page;
    const changed = toastCard !== null && toastCard !== key;
    const newStage = toastStage !== view.stage;
    toastCard = key;
    toastStage = view.stage;
    if (!changed) return;
    const title = cardBox.querySelector('.ab-title');
    const box = title?.getBoundingClientRect();
    if (box && box.top >= 80 && box.bottom <= window.innerHeight) { hideToast(); return; }   // it's in view
    const last = view.feed.at(-1);
    const label = el('small');
    if (newStage) label.append(view.stages[view.stage] + ' · Your card');      // after the stage announcement
    else if (last?.kind === 'right') label.append(el('span', 'ab-toast-got', '✓ ' + last.name + ' got it'), ' · Next card');
    else label.append(last?.kind === 'skip' ? 'Skipped · Next card' : 'Next card');
    toast.replaceChildren(label, el('strong', '', target.title));
    toast.hidden = false;
    toast.style.animation = 'none';
    void toast.offsetWidth;         // a fresh slide-in for each card, even with the last toast still up
    toast.style.animation = '';
    clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, TOAST_MS);
  }
  function renderClue() {
    const target = view.target;
    clueBox.hidden = !target;
    if (!target) {
      if (view.phase !== 'turn' && view.phase !== 'stage') { toastCard = null; hideToast(); }
      return;
    }
    const details = cardInfo(target.id);
    const key = JSON.stringify([view.game, view.stage, target]);
    if (cardBox.dataset.key !== key) {
      cardBox.dataset.key = key;
      cardBox.dataset.cover = String(Boolean(target.cover));
      const parts = [];
      if (target.cover) {
        const img = Object.assign(el('img'), { src: target.cover, alt: target.title, referrerPolicy: 'no-referrer' });
        img.onclick = () => Party.preview(target);
        parts.push(img);
      }
      const text = el('div', 'ab-card-text');
      text.append(el('span', 'ab-stage', 'STAGE ' + (view.stage + 1) + ' · ' + view.stages[view.stage].toUpperCase()),
        el('div', 'ab-title', target.title));
      if (target.alt) text.append(el('div', 'ab-alt', target.alt));
      if (target.facts) text.append(el('div', 'ab-facts', target.facts));
      text.append(el('div', 'ab-rule', view.rules[view.stage]));
      parts.push(text);
      const synopsis = el('div', 'ab-syn');
      synopsis.tabIndex = 0;
      synopsis.setAttribute('aria-label', 'Synopsis');
      if (view.stage !== 0) {
        const fold = el('details', 'ab-syn-fold');
        fold.append(el('summary', '', 'Synopsis'), synopsis);
        parts.push(fold);
      } else {
        const wrap = el('div', 'ab-syn-wrap');
        wrap.append(synopsis, el('span', 'ab-more', 'More ↓'));
        synopsis.onscroll = () => markMore(wrap);
        parts.push(wrap);
      }
      cardBox.replaceChildren(...parts);
    }
    const synopsis = cardBox.querySelector('.ab-syn');
    const loaded = String(Boolean(details));
    if (synopsis.dataset.loaded !== loaded) {
      synopsis.dataset.loaded = loaded;
      synopsis.replaceChildren(...(details && !details.missing ? synopsisNodes(details)
        : [el('p', 'ab-quiet', details ? 'No synopsis.' : 'Loading the synopsis…')]));
      const wrap = synopsis.closest('.ab-syn-wrap');
      if (wrap) requestAnimationFrame(() => markMore(wrap));
    }
    renderSkip();
    cardToast(target);
    countLine.replaceChildren(bold(String(view.left)), ' left in this stage · ', bold(String(view.got.length)), ' got this turn');
  }
  // Skip opens a few seconds into the turn (and each new stage), and later after each skip: the button counts down.
  const skipWait = () => !view?.skip_in ? 0 : view.paused ? view.skip_in * 1000 : skipOpens - performance.now();
  function renderSkip() {
    if (!view || clueBox.hidden) return;
    const left = skipWait();
    skipButton.disabled = !socket.connected || !view.can_skip || left > 0;
    setText(skipButton, left > 0 ? 'Skip in ' + Math.ceil(left / 1000) : 'Skip');
  }
  setInterval(renderSkip, 200);
  skipButton.onclick = () => { if (view?.can_skip && skipWait() <= 0) Party.send({ choice: 'skip' }); };

  // ── the drawing: the shared pad (sketch_html) ──
  const pad = SketchPad.create({ mode: 'abridged', panel, board, tools: $('.fa-tools'),
    drawer: () => Boolean(view?.can_draw), live: () => view?.phase === 'turn' && view?.stage === 2 });
  showButton.onclick = () => {
    pad.setShowing(!pad.showing());
    if (view) render(view, false);
  };
  function renderBoard(fresh) {
    const drawing = Boolean(view.can_draw);
    const sketching = view.phase === 'turn' && view.stage === 2;
    const offered = sketching && !drawing;
    const showing = drawing || (offered && pad.showing());
    showButton.hidden = !offered;
    showButton.disabled = !socket.connected;
    showButton.setAttribute('aria-expanded', String(showing));
    setText(showButton.querySelector('span'), showing ? 'Hide the drawing' : 'Show the drawing');
    showButton.querySelector('small').hidden = showing;
    drawingArea.hidden = !(drawing || offered);
    board.hidden = !showing;
    const key = view.game + '/' + view.page;
    if (sketching && key !== pad.key()) pad.reset(key);
    if (showing) pad.fit();
    pad.setFull(view.can_draw && view.ink_full);
    if (fresh && pad.drawing() && !view.can_draw) pad.cancelLine();
    if (!view.can_draw && pad.waiting()) pad.flush();
    pad.renderTools();
    pad.syncWatch(view.game);
  }

  // ── guessing ──
  let lastGuess = -Infinity;
  const animeSearch = Party.animeSearch(search, resultsBox, { mode: 'abridged',
    allowed: () => Boolean(view?.can_guess), render: renderResults });
  const cooldownLeft = () => lockEnd - (view?.paused ? lockSnapshotTime : performance.now());
  // The waits after a guess, as a sentence ('' if there are none).
  function waitText(wrong, right, unit = 's') {
    if (wrong && right) return 'Wait ' + wrong + unit + ' after a wrong guess, ' + right + unit + ' after a right one.';
    if (wrong) return 'Wait ' + wrong + unit + ' after a wrong guess.';
    return right ? 'Wait ' + right + unit + ' after a right guess.' : '';
  }
  function choose(result) {
    const now = performance.now();
    if (!view?.can_guess || cooldownLeft() > 0 || now - lastGuess < GUESS_GAP) return;
    lastGuess = now;
    setTimeout(renderResults, GUESS_GAP);
    Party.send({ card: result.id });
    animeSearch.clear();            // a clean box, ready for the next guess
    Party.focusTyping();
  }
  function renderResults() {
    const guessing = Boolean(view?.can_guess);
    const wrong = new Set((view?.feed || []).filter(entry => entry.kind === 'wrong' && entry.name === playerName)
      .map(entry => entry.title));
    const waiting = performance.now() - lastGuess < GUESS_GAP || cooldownLeft() > 0;
    resultsBox.replaceChildren(...animeSearch.results.map(result => {
      const button = el('button', 'ab-result');
      button.type = 'button';
      button.dataset.resultId = result.id;
      const text = el('div');
      const details = [result.year || '', result.kind || ''].filter(Boolean).join(' · ');
      text.append(bold(result.title), el('small', '', [result.alt, details].filter(Boolean).join(' · ')));
      button.append(Object.assign(el('img'), { src: result.cover, alt: '', loading: 'lazy' }), text);
      button.dataset.wrong = String(wrong.has(result.title));
      button.disabled = !socket.connected || !guessing || waiting;
      button.onclick = () => choose(result);
      return button;
    }));
    const query = search.value.trim();
    searchHint.hidden = !(animeSearch.pending || (query.length >= 2 && animeSearch.resultsFor === query && !animeSearch.results.length));
    setText(searchHint, animeSearch.pending ? 'Searching…' : 'Nothing found. Try another spelling, or its English or Japanese title.');
    animeSearch.mark();
  }
  function renderCooldown() {
    const left = cooldownLeft();
    const cooling = Boolean(view?.can_guess) && left > 0;
    if (coolBox.hidden === cooling) {
      coolBox.hidden = !cooling;
      renderResults();              // the results open again once it's over
    }
    if (!cooling) return;
    coolBox.dataset.reason = view.lock_reason || 'wrong';
    const result = view.lock_reason === 'right' ? 'Correct!' : 'Wrong guess.';
    setText(coolBox.firstElementChild, result + ' You can submit again in ' + Math.ceil(left / 1000) + 's.');
    coolBox.querySelector('.ab-cool-bar span').style.width = Math.max(0, Math.min(100, left / lockSpan * 100)) + '%';
  }
  setInterval(renderCooldown, 100);
  function renderGuess(fresh) {
    guessBox.hidden = !view.can_guess;
    chat.dataset.entry = String(!guessBox.hidden);
    if (fresh) {
      const span = view.locked * 1000;
      lockSnapshotTime = performance.now();
      lockEnd = lockSnapshotTime + span;
      lockSpan = Math.max(1, (view.lock_reason === 'right' ? view.cooldown_right : view.cooldown) * 1000);
    }
    if (guessBox.hidden) return;
    const waits = waitText(view.cooldown, view.cooldown_right);
    setText($('.ab-label'), view.stage === 0 ? ('Any anime from the right franchise counts. ' + waits).trim()
      : waits || 'What is it?');
    search.disabled = !socket.connected;
    renderResults();
    renderCooldown();
  }

  // ── the guess log ──
  function feedAtLatest() {
    return feedWindow.scrollHeight - feedWindow.scrollTop - feedWindow.clientHeight <= 24;
  }
  feedWindow.addEventListener('scroll', () => { feedWindow.dataset.earlier = String(feedWindow.scrollTop > 0); });
  function renderFeed() {
    const shown = ['turn', 'stage'].includes(view.phase);
    chat.hidden = !shown;
    if (!shown) return;
    setText($('.ab-feed-box h3'), view.role === 'giver' ? 'Their guesses' : 'Guess log');
    feedEmpty.hidden = view.feed.length > 0;
    const key = JSON.stringify([view.game, view.turn, view.feed, view.colors]);
    if (feedList.dataset.key === key) return;
    const follow = feedList.dataset.turn !== view.game + '/' + view.turn || feedAtLatest();
    feedList.dataset.key = key;
    feedList.dataset.turn = view.game + '/' + view.turn;
    feedList.replaceChildren(...view.feed.map(entry => {
      const li = el('li');
      const text = el('span');
      if (entry.kind === 'right') text.append(el('span', 'ab-right', '✓ ' + (entry.hidden ? 'Got it' : entry.title)));
      else if (entry.kind === 'wrong') text.append(el('span', 'ab-wrong', '✗ '), entry.title);
      else if (entry.kind === 'missed') text.append('Just missed: ' + entry.title);
      else text.append(el('span', 'ab-quiet', 'Skipped'));
      li.append(chip(entry.name), text);
      return li;
    }));
    if (follow) feedWindow.scrollTop = feedWindow.scrollHeight;
    feedWindow.dataset.earlier = String(feedWindow.scrollTop > 0);
  }

  // ── the cards got this turn: the latest few on the clue giver's page, all of them at the summary ──
  const GOT_LATEST = 3;
  function renderGot() {
    const summary = view.phase === 'result';
    const shown = (view.role === 'giver' && ['turn', 'stage'].includes(view.phase) && !view.can_draw) || summary;
    gotList.hidden = !shown || !view.got.length;
    if (gotList.hidden) return;
    const cards = summary ? view.got : view.got.slice(-GOT_LATEST).reverse();
    const showStage = summary && new Set(cards.map(card => card.stage)).size > 1;
    gotList.setAttribute('aria-label', summary ? 'Cards got this turn' : 'Latest cards got');
    const key = JSON.stringify([cards, showStage, view.colors]);
    if (gotList.dataset.key === key) return;
    gotList.dataset.key = key;
    gotList.replaceChildren(...cards.map(card => {
      const li = el('li');
      const img = Object.assign(el('img'), { src: card.cover, alt: card.title, loading: 'lazy', referrerPolicy: 'no-referrer' });
      img.onclick = () => Party.preview(card);
      const title = el('div', 'ab-got-title', card.title);
      if (showStage) title.append(el('small', '', view.stages[card.stage]));
      const who = el('div', 'ab-got-who');
      who.append(chip(card.name), ...(card.also || []).map(name => chip(name)));      // close calls got it too
      li.append(img, title, who);
      return li;
    }));
  }

  // ── the countdown before a turn, a new stage, and the turn's summary ──
  function renderStage() {
    const changing = view.phase === 'stage', ready = view.phase === 'ready';
    stageCard.hidden = !(changing || ready);
    carryLine.hidden = !changing;
    readyBox.hidden = !ready;
    if (ready) {
      const who = readyBox.querySelector('p');
      if (view.role === 'giver') who.replaceChildren(bold('Your turn'), ' starts in');
      else who.replaceChildren(chip(view.giver || 'The clue giver'), ' gives the clues. Starts in');
      renderReady();
    }
    if (!changing && !ready) return;
    setText(stageCard.querySelector('small'), 'STAGE ' + (view.stage + 1) + ' OF 3');
    setText(stageCard.querySelector('h3'), view.stages[view.stage]);
    setText(stageCard.querySelector('p'), view.rules[view.stage]);
    const time = plural(view.carry || 0, 'second');
    if (view.role === 'giver') carryLine.replaceChildren(bold('You carry on'), ' with ' + time + '. Get ready.');
    else carryLine.replaceChildren(chip(view.giver), ' carries on with ' + time + '.');
  }
  function renderReady() {
    if (view?.phase !== 'ready' || readyBox.hidden) return;
    setText(readyBox.querySelector('.ab-ready-n'), String(Math.max(1, Party.secondsLeft() ?? 1)));
  }
  setInterval(renderReady, 200);
  function renderYou() {
    let text = '';
    if (view.phase === 'result') {
      const mine = view.points.find(entry => view.standings.some(player => player.you && player.name === entry.name));
      if (view.role === 'giver') text = view.got.length ? 'Your clues got ' + plural(view.got.length, 'card') + ': +' + pointsText(mine?.points || 0) + '.' : '';
      else if (mine) text = 'You got ' + plural(mine.points, 'card') + ' this turn: +' + pointsText(mine.points) + '.';
    } else if (view.phase === 'turn' && view.role === 'guesser' && view.own_got) {
      text = 'You’ve got ' + plural(view.own_got, 'card') + ' this turn.';
    }
    youBox.hidden = !text;
    setText(youBox, text);
  }
  function renderTurnline() {
    const shown = ['turn', 'stage'].includes(view.phase) && view.role !== 'giver';
    turnline.hidden = !shown;
    if (!shown) return;
    setText($('.ab-turnline .ab-stage'), 'STAGE ' + (view.stage + 1) + ' · ' + view.stages[view.stage].toUpperCase());
    setText($('.ab-turncount'), view.left + ' left · ' + view.got.length + ' got this turn');
  }

  // ── the rules ──
  function renderRules() {
    const settings = view.settings;
    const key = JSON.stringify([settings, view.team_play]);
    const rules = $('.ab-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    const item = (...parts) => { const li = el('li'); li.append(...parts); return li; };
    rules.replaceChildren(
      item('Everyone ', bold('drafts'), ' a few anime from a hand of their own. Together they make one deck of about '
        + settings.deck + ' cards.'),
      item('One player at a time ', bold('gives clues'), ' for the deck’s cards, for ' + settings.turn
        + ' seconds (' + settings.turn_sketch + ' in Sketch), after a ' + settings.ready + '-second countdown. ', ...(view.team_play ? [bold('Their team guesses'), ' by searching for the anime; the other teams watch.']
        : ['Everyone else guesses by searching for the anime.']), ' Any anime from the right franchise counts.'),
      item('The deck is played ', bold('three times'), ': ', bold('Describe'), ' it without a word of its title, then ',
        bold('one word'), ', then a ', bold('sketch'), ' on the player page with nothing said.'),
      item((waitText(settings.cooldown, settings.cooldown_right, ' seconds') + ' ').trimStart(), bold('Skip'),
        ' puts a card back for later. It opens ' + settings.skip_wait + ' seconds into a turn and into each new stage, and '
        + 'each skip makes the next wait ' + settings.skip_step + ' seconds longer. A guess naming the card just skipped '
        + 'still gets it.'),
      item('When the deck runs out mid-turn, the next stage starts and the same player carries on with what’s left of '
        + 'their turn (at least ' + settings.carry + ' seconds).'),
      ...(view.team_play ? [item('Clue givers go ', bold('team by team'), '. A team of one has nobody to guess for them, so ',
        bold('every team'), ' can guess their clues.')] : []));
    $('.ab-scoring').replaceChildren(
      item(bold('Each card got:'), ' +1 point to the first right guess'
        + (settings.close_calls ? ' and to any other within ' + settings.close_call + ' seconds of it (the answer stays '
          + 'hidden till then)' : '') + ', and +1 point to the clue giver.'));
  }

  function infoText() {
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const giver = view.giver || 'The clue giver';
    switch (view.phase) {
      case 'lobby': return view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
      case 'waiting': return needMore || view.status || 'The next turn starts soon.';
      case 'draft':
        if (!view.hand.length) return 'The others are drafting the deck. You’ll guess from the first turn.';
        return 'Keep ' + view.keep + ' for the deck everyone plays three times: describe it, one word, then a sketch. '
          + 'You can change your picks until time’s up.';
      case 'turn':
        if (view.role === 'giver') return view.stage === 2 ? 'Draw it. Say nothing. Skip if you’re stuck.'
          : view.stage === 1 ? 'Exactly one word. Never a word of the title.' : 'Say anything but a word of the title. Skip if you’re stuck.';
        if (view.role === 'watcher') return 'Watch the screen.';
        return view.stage === 2 ? 'Watch the screen and type your guess.' : 'Listen to ' + giver + ' and type your guess.';
      case 'ready':
        if (view.role === 'giver') return 'Your first card comes up when the countdown ends. ' + view.rules[view.stage];
        return view.role === 'watcher' ? 'Watch the screen.' : 'Guessing opens when the countdown ends.';
      case 'stage': return 'The same deck, shuffled.';
      case 'result': return view.done ? 'That was the last card of the deck.'
        : view.next_giver ? 'Next: ' + view.next_giver + ' gives clues.' : '';
      default: return '';
    }
  }
  function titleText() {
    const giver = view.giver || 'The clue giver';
    const verbs = ['is describing', 'gives one word', 'is sketching'];
    switch (view.phase) {
      case 'lobby': return 'Get ready';
      case 'waiting': return 'Next turn';
      case 'draft': return view.hand.length ? 'Keep ' + view.keep + ' for the deck' : 'Drafting the deck';
      case 'ready': return view.role === 'giver' ? 'Get ready: it’s your turn'
        : view.role === 'watcher' ? view.turn_team + ' is guessing' : 'Get ready to guess';
      case 'turn': return view.role === 'giver' ? ['Your turn: describe it', 'Your turn: one word', 'Your turn: sketch it'][view.stage]
        : view.role === 'watcher' ? view.turn_team + ' is guessing' : giver + ' ' + verbs[view.stage];
      case 'stage': return 'Next stage';
      case 'result': return giver + ' helped solve ' + plural(view.got.length, 'card');
      case 'finished': return 'Final standings';
      default: return 'Abridged';
    }
  }

  // Teams: whose turn it is, above the workspace.
  function renderTeamTurn() {
    const giver = Party.chip(view.giver || 'The clue giver');
    Party.teamTurn(workspace, ['ready', 'turn', 'stage'].includes(view.phase), view.role === 'giver' ? {
      you: [bold('You’re giving clues to '), Party.teamTag(view.turn_team), view.open_turn
        ? ': you’re a team of one, so every team can guess.' : '.']
    } : {
      open: [giver, ' is a team of one, so ', bold('every team'), ' can guess.'],
      mine: [Party.teamTag(view.turn_team), ' ', bold('Your team’s turn. '), giver, ' is giving the clues.'],
      theirs: [Party.teamTag(view.turn_team), ' ', giver, ' gives clues to their team. ', bold('Watch the screen'),
        ': you guess when your team gives clues.']
    });
  }

  function render(snapshot, fresh) {
    const changed = snapshot !== view;
    view = snapshot;
    if (changed) skipOpens = performance.now() + (view.skip_in || 0) * 1000;
    const key = [view.game, view.turn, view.phase, view.stage].join('/');
    if (key !== phaseKey) {         // a new phase: a clean search box
      phaseKey = key;
      animeSearch.clear();
      pad.disarmClear();
    }
    const sketching = view.phase === 'turn' && view.stage === 2;
    workspace.dataset.layout = view.can_draw ? 'sketcher' : sketching && pad.showing() ? 'watcher'
      : view.role === 'giver' && view.phase === 'turn' ? 'giver' : 'stacked';
    renderRules();
    setText($('.pp-title'), titleText());
    setText($('.pp-info'), infoText());
    renderTeamTurn();
    renderTurnline();
    renderDraft();
    renderStage();
    renderYou();
    renderClue();
    renderBoard(fresh);
    renderGot();
    renderGuess(fresh || changed);
    renderFeed();
  }

  Party.register('abridged', {
    panel, render, title: 'Abridged',
    reset: () => { phaseKey = ''; toastCard = null; hideToast(); animeSearch.clear(); pad.cancelLine();
      if (dialog.open) dialog.close(); },
    acting: v => (v.phase === 'draft' && v.hand.length > 0 && v.kept.length < v.keep) || v.can_skip || v.can_guess,
    typing: v => v.can_guess ? search : null,
    sitOutNote: (v, _name, you) => you && v.role === 'giver' && ['ready', 'turn', 'stage'].includes(v.phase)
      ? ' Your turn ends now.' : '',
    standings: v => v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""

HTML = (HTML.replace("__SKETCH_CSS__", sketch_html.css("#abridged").strip("\n")).replace("__SKETCH_BOARD__", sketch_html.BOARD)
        .replace("__SKETCH_TOOLS__", sketch_html.TOOLS))
