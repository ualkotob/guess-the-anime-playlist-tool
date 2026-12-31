"""Getting Warmer on the player page: the Clue Giver's choice of anime, then their clue builder; everyone else's
latest clue, the difficulty and the title hint, guess search and the guesses so far; and the answer (shared parts in
party_html).

The clue builder is all on one screen, as two steps side by side (on a phone too): a sentence on the left (a tag
sentence with a blank, or a comparison phrase), and on the right what fills it (the tag card's choices, or the anime
that have been guessed), with the clue as it builds and its button underneath. Guessers' pages get no covers for the guesses (a view goes out with every guess and
clue). The Clue Giver's list of anime only ever grows at its end and never scrolls by itself, so nothing moves under
their finger."""

from _app_scripts.queue_round.getting_warmer_game import GUESS_GAP

HTML = r"""
<style>
  /* One column in this order; on a wide page while a round's on, two: what you do on the left, what's up on the right. */
  #getting-warmer .gw-page { display: flex; flex-direction: column; gap: 12px; margin-bottom: 14px }
  #getting-warmer .gw-col { display: contents }
  #getting-warmer .gw-page .pp-head { margin: 0 }
  #getting-warmer .gw-box { min-width: 0; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 10px }
  #getting-warmer .gw-phrases { order: 1 }
  #getting-warmer .gw-against { order: 2 }
  #getting-warmer .gw-compose { order: 3 }
  #getting-warmer .gw-latest { order: 4 }
  #getting-warmer .gw-guess { order: 5 }
  #getting-warmer .gw-clues { order: 6 }
  #getting-warmer .gw-log { order: 7 }
  #getting-warmer .gw-box h3 { display: flex; justify-content: space-between; align-items: baseline; gap: 10px }
  #getting-warmer .gw-box h3 small { color: #888; font-size: 1em; font-weight: 600; letter-spacing: 0; text-transform: none }
  #getting-warmer .gw-focus-header { flex: none; display: flex; align-items: center; gap: 8px; padding: 8px 10px;
    background: #1a1a1a; border: 1px solid #333; border-radius: 8px }
  #getting-warmer .gw-focus-name { flex: 1; min-width: 0; overflow-wrap: anywhere; line-height: 1.25 }
  #getting-warmer .gw-focus-name strong, #getting-warmer .gw-focus-name small { display: block }
  #getting-warmer .gw-focus-name small { color: #aaa; font-size: .85em }
  #getting-warmer .gw-focus-timer { flex: none; min-width: 32px; padding: 6px 9px; text-align: center; font-size: 1.3em;
    font-weight: 800; background: #121221; border: 1px solid #424258; border-radius: 8px }

  #getting-warmer .gw-offers { display: grid; gap: 8px; margin-top: 12px }
  #getting-warmer .gw-offer { position: relative; background: #1e1e1e; border: 2px solid #2a2a2a; border-radius: 8px;
    transition: background .15s, border-color .15s }
  #getting-warmer .gw-offer:has(.gw-offer-choice:not(:disabled)):hover { background: #242424; border-color: #3a7abf }
  #getting-warmer .gw-offer-choice { display: flex; gap: 12px; align-items: center; width: 100%; padding: 8px 44px 8px 8px;
    background: transparent; border: 0; color: #fff; font: inherit; text-align: left; cursor: pointer }
  #getting-warmer .gw-offer-choice:disabled { cursor: default; opacity: .55 }
  #getting-warmer .gw-offer img { flex: none; width: 56px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #getting-warmer .gw-offer .pp-zoom-btn { top: 50%; transform: translateY(-50%) }
  #getting-warmer .gw-name { min-width: 0; font-weight: 700; line-height: 1.3; overflow-wrap: anywhere }
  #getting-warmer .gw-name > small { display: block; color: #999; font-size: .8em; font-weight: 600 }
  #getting-warmer .gw-tier { display: table; margin-top: 4px; padding: 1px 8px; border-radius: 4px; background: #333; color: #fff;
    font-size: .78em; font-weight: 700; line-height: 1.5 }
  #getting-warmer .gw-tier[data-tier="Easy"] { background: #1e5a34 }
  #getting-warmer .gw-tier[data-tier="Medium"] { background: #6d5310 }
  #getting-warmer .gw-tier[data-tier="Hard"] { background: #7a2b2b }
  #getting-warmer .gw-secret { position: relative; display: flex; gap: 12px; align-items: center; margin-top: 12px; padding: 8px 44px 8px 8px;
    background: #111; border: 1px solid #ffc428; border-radius: 8px }
  #getting-warmer .gw-secret img { flex: none; width: 56px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #getting-warmer .gw-secret .gw-name { font-size: 1.1em; font-weight: 800 }
  #getting-warmer .gw-secret .gw-name > small:first-child { color: #ffc428; font-size: .66em; letter-spacing: .06em; text-transform: uppercase }

  #getting-warmer .gw-hand { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px }
  #getting-warmer .gw-pick { min-height: 48px; padding: 7px 9px; background: #222; border: 2px solid #383838; border-radius: 8px; color: #eee;
    font: inherit; font-size: .92em; font-weight: 600; line-height: 1.25; text-align: left; cursor: pointer; overflow-wrap: break-word;
    transition: background .15s, border-color .15s }
  #getting-warmer .gw-pick:hover:not(:disabled):not([aria-pressed="true"]) { background: #2a2a2a; border-color: #3a7abf }
  #getting-warmer .gw-pick:disabled { cursor: default; opacity: .55 }
  #getting-warmer .gw-pick[aria-pressed="true"] { background: #16263a; border-color: #5aaaff; color: #fff }
  #getting-warmer .gw-pick-tag { border-style: dashed }
  #getting-warmer .gw-hand-note { grid-column: 1 / -1; margin: 2px 0 0; color: #888; font-size: .8em; font-weight: 700;
    letter-spacing: .04em; text-transform: uppercase }
  #getting-warmer .gw-options { display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px }
  #getting-warmer .gw-against-note { margin: 0; color: #999; font-size: .92em }
  #getting-warmer .gw-about { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; margin-top: 10px }
  #getting-warmer .gw-about .gw-tier { margin: 0 }
  #getting-warmer .gw-hint { font-family: Consolas, monospace; font-size: 1.25em; font-weight: 800; letter-spacing: .18em;
    overflow-wrap: anywhere }
  #getting-warmer .gw-fresh { flex: none; font-size: .85em; min-height: 36px }
  #getting-warmer .gw-against-window { max-height: min(270px, 38dvh); overflow-y: auto; overscroll-behavior: contain }
  #getting-warmer .gw-references { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px }
  #getting-warmer .gw-reference { display: flex; gap: 8px; align-items: center; padding: 5px }
  #getting-warmer .gw-reference img { flex: none; width: 34px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 3px; background: #000 }
  #getting-warmer .gw-reference span { min-width: 0 }
  #getting-warmer .gw-reference strong { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden;
    font-size: .95em; line-height: 1.2 }
  #getting-warmer .gw-reference small { display: block; margin-top: 1px; color: #999; font-size: .82em; font-weight: 600 }
  #getting-warmer .gw-reference small:empty { display: none }
  #getting-warmer .gw-history-toggle { display: none; flex: none; font-size: .85em; min-height: 32px }
  #getting-warmer .gw-newer { width: 100%; margin-top: 6px }
  #getting-warmer .gw-compose { border-color: #3a7abf }
  #getting-warmer .gw-sentence { margin: 0; font-size: 1.12em; font-weight: 700; line-height: 1.45; overflow-wrap: break-word }
  #getting-warmer .gw-title { padding: 0 6px; border-radius: 4px; background: #fff; color: #111; font-weight: 800;
    -webkit-box-decoration-break: clone; box-decoration-break: clone }
  #getting-warmer .gw-blank { color: #8a93a0; font-weight: 600 }
  #getting-warmer .gw-submit { width: 100%; margin-top: 10px; padding: 12px 18px; background: #2a6a2a; border: none; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1em; font-weight: 700; cursor: pointer; transition: background .15s }
  #getting-warmer .gw-submit:hover:not(:disabled) { background: #3a8a3a }
  #getting-warmer .gw-submit:disabled { background: #444; cursor: default }

  #getting-warmer .gw-latest { border-color: #3a7abf }
  #getting-warmer .gw-latest-row { display: flex; gap: 12px; align-items: center }
  #getting-warmer .gw-latest-row img { flex: none; width: 58px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000;
    cursor: zoom-in }
  #getting-warmer .gw-latest .gw-sentence { font-size: 1.25em; line-height: 1.4 }
  #getting-warmer .gw-input { width: 100%; box-sizing: border-box; padding: 12px; background: #222; border: 1px solid #444;
    border-radius: 8px; color: #fff; font: inherit; font-size: 1em }
  #getting-warmer .gw-input:focus { outline: none; border-color: #3a7abf }
  #getting-warmer .gw-feedback { margin: 8px 0 0; color: #9ccdf7; font-size: .95em; font-weight: 700; overflow-wrap: anywhere }
  #getting-warmer .gw-results { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 230px), 1fr)); gap: 6px;
    margin-top: 8px; max-height: min(300px, 42dvh); overflow-y: auto; overscroll-behavior: contain; padding: 3px }
  #getting-warmer .gw-results:empty { display: none }
  #getting-warmer .gw-result { display: flex; gap: 10px; align-items: center; width: 100%; padding: 6px; background: #1e1e1e;
    border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit; text-align: left; cursor: pointer }
  #getting-warmer .gw-result:hover:not(:disabled) { background: #242424; border-color: #3a7abf }
  #getting-warmer .gw-result:disabled { cursor: default; opacity: .55 }
  #getting-warmer .gw-result img { flex: none; width: 32px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #getting-warmer .gw-result div { min-width: 0; line-height: 1.25 }
  #getting-warmer .gw-result strong { display: block; font-size: .92em; overflow-wrap: break-word }
  #getting-warmer .gw-result small { display: block; color: #999; font-size: .78em; overflow-wrap: break-word }
  #getting-warmer .gw-search-hint { margin: 8px 0 0; color: #888; font-size: .85em }

  #getting-warmer .gw-list { list-style: none; margin: 0; padding: 0 }
  #getting-warmer .gw-list li { display: flex; gap: 8px; align-items: baseline; padding: 6px 2px; border-bottom: 1px solid #292929;
    color: #ccc; font-size: .95em; line-height: 1.35 }
  #getting-warmer .gw-list li:last-child { border-bottom: 0 }
  #getting-warmer .gw-list li > span { min-width: 0; overflow-wrap: anywhere }
  #getting-warmer .gw-list li > span.pp-chip { flex: none; max-width: 40% }
  #getting-warmer .gw-list strong { color: #fff }
  #getting-warmer .gw-list li > b { flex: none; min-width: 1.4em; color: #777; font-size: .9em }
  #getting-warmer .gw-list li > small { flex: none; margin-left: auto; color: #888; white-space: nowrap }
  #getting-warmer .gw-empty { margin: 0; color: #888; font-size: .9em }

  #getting-warmer .gw-answer { display: flex; gap: 12px; align-items: flex-start; margin: 12px 0 0; padding: 10px 12px;
    background: #111; border: 2px solid #ffc428; border-radius: 10px; line-height: 1.45 }
  #getting-warmer .gw-answer img { flex: none; width: 84px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 5px;
    background: #000; cursor: zoom-in }
  #getting-warmer .gw-answer .gw-name { font-size: 1.12em; font-weight: 800 }
  #getting-warmer .gw-answer p { margin: 6px 0 0 }
  #getting-warmer .gw-answer .gw-points { color: #bbb }

  @media (min-width: 761px) {
    #question-box.party-active:has(#getting-warmer[data-round="true"]:not([hidden])) { max-width: 1160px }
  }
  @container party-content (min-width: 780px) {
    #getting-warmer[data-round="true"] .gw-page { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 14px;
      align-items: start }
    #getting-warmer[data-round="true"] .gw-col { display: flex; flex-direction: column; gap: 12px; min-width: 0 }
    #getting-warmer .gw-against-window { max-height: max(280px, calc(100dvh - 330px)) }
  }
  /* A narrow page while giving clues: the phrases and the anime side by side, the clue and its button across the
     bottom, and the clues so far underneath, folded away. */
  #getting-warmer[data-compact="true"][data-giving="true"] .gw-page { display: grid; gap: 8px; align-items: start;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    grid-template-areas: "head head" "phrases against" "compose compose" "clues clues" }
  #getting-warmer[data-compact="true"][data-giving="true"] .gw-col { display: contents }
  #getting-warmer[data-compact="true"][data-giving="true"] .pp-head { grid-area: head }
  #getting-warmer[data-compact="true"][data-giving="true"] .gw-phrases { grid-area: phrases }
  #getting-warmer[data-compact="true"][data-giving="true"] .gw-against { grid-area: against }
  #getting-warmer[data-compact="true"][data-giving="true"] .gw-compose { grid-area: compose }
  #getting-warmer[data-compact="true"][data-giving="true"] .gw-clues { grid-area: clues }
  #getting-warmer[data-compact="true"][data-giving="true"] :is(.gw-hand, .gw-references) { grid-template-columns: minmax(0, 1fr) }
  #getting-warmer[data-compact="true"][data-giving="true"] .gw-box h3 { flex-wrap: wrap }
  #getting-warmer[data-compact="true"][data-giving="true"] .gw-history-toggle { display: inline-block }
  #getting-warmer[data-compact="true"][data-giving="true"]:not([data-history="open"]) .gw-clues .gw-list { display: none }
  #getting-warmer[data-compact="true"][data-giving="true"]:not([data-focus="true"]) .gw-box { padding: 8px 10px }
  #getting-warmer[data-compact="true"][data-giving="true"]:not([data-focus="true"]) .gw-secret { margin-top: 8px; gap: 8px }
  #getting-warmer[data-compact="true"][data-giving="true"]:not([data-focus="true"]) .gw-secret img { width: 44px }
  #getting-warmer[data-compact="true"][data-giving="true"]:not([data-focus="true"]) .gw-hand .gw-pick { min-height: 44px; padding: 5px 8px }
  #getting-warmer[data-compact="true"][data-giving="true"]:not([data-focus="true"]) .gw-fresh { min-height: 32px }
  html:has(#getting-warmer[data-focus="true"]:not([hidden])) { overflow: hidden }
  #getting-warmer[data-focus="true"]:not([hidden]) { position: fixed; inset: 0; z-index: 10000; width: auto; height: auto;
    max-width: none; box-sizing: border-box; margin: 0; padding: 10px; background: #131313; overflow: auto;
    display: flex; flex-direction: column; gap: 8px; font-size: 14px }
  #getting-warmer[data-focus="true"] .pp-head { display: none }
  #getting-warmer[data-focus="true"] .gw-page { flex: 1; min-height: 0; width: 100%; max-width: 1150px; margin: 0 auto;
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; align-items: stretch }
  #getting-warmer[data-focus="true"] .gw-col { display: flex; flex-direction: column; gap: 8px; min-height: 0; overflow: auto }
  #getting-warmer[data-focus="true"] .gw-compose { flex: none }
  #getting-warmer[data-focus="true"] .gw-against-window { max-height: min(380px, 45dvh) }
  #getting-warmer[data-focus="true"][data-compact="true"] .gw-page { grid-template-rows: minmax(0, 1fr) auto auto;
    grid-template-areas: "phrases against" "compose compose" "clues clues"; align-items: stretch; overflow: hidden }
  #getting-warmer[data-focus="true"][data-compact="true"] .gw-box { padding: 8px 10px }
  #getting-warmer[data-focus="true"][data-compact="true"] .gw-phrases { min-height: 0; overflow-y: auto }
  #getting-warmer[data-focus="true"][data-compact="true"] .gw-against:not([hidden]) { display: flex; flex-direction: column; min-height: 0 }
  #getting-warmer[data-focus="true"][data-compact="true"] .gw-against-window { flex: 1; min-height: 0; max-height: none }
  #getting-warmer[data-focus="true"][data-compact="true"][data-history="open"] .gw-clues { max-height: 30dvh; overflow-y: auto }
</style>
<section id="getting-warmer" class="party-panel" hidden aria-label="Getting Warmer">
  <div class="gw-focus-header" hidden>
    <div class="gw-focus-name"><strong></strong><small></small></div>
    <span class="gw-focus-timer" aria-label="Time remaining"></span>
    <button type="button" class="pp-seat-btn gw-focus-rules" aria-label="Rules">?</button>
    <button type="button" class="pp-seat-btn gw-focus-exit">Exit focus</button>
  </div>
  <div class="gw-page">
    <div class="gw-col">
      <div class="pp-head">
        <header class="pp-header">
          <div><div class="pp-mode">Getting Warmer</div><h2 class="pp-title"></h2></div>
          <button type="button" class="pp-seat-btn gw-focus-open" hidden>Focus clues</button>
        </header>
        <p class="pp-info" role="status"></p>
        <p class="pp-action-status" role="status" hidden></p>
        <div class="gw-answer" hidden></div>
        <div class="gw-offers" hidden></div>
        <div class="gw-secret" hidden></div>
        <div class="gw-about" hidden><span class="gw-tier"></span><span class="gw-hint" aria-live="polite"></span></div>
      </div>
      <section class="gw-box gw-phrases" hidden>
        <h3>Pick a sentence <button type="button" class="pp-seat-btn gw-fresh">New sentences</button></h3>
        <div class="gw-hand"></div>
      </section>
      <section class="gw-box gw-compose" hidden>
        <p class="gw-sentence" aria-live="polite"></p>
        <button type="button" class="gw-submit"></button>
      </section>
      <section class="gw-box gw-latest" hidden aria-live="polite"><h3></h3><div class="gw-latest-row"></div></section>
      <section class="gw-box gw-guess" hidden>
        <input class="gw-input" type="search" maxlength="80" placeholder="Search for an anime to guess…"
               aria-label="Search for an anime to guess" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="search">
        <p class="gw-feedback" role="status" hidden></p>
        <div class="gw-results"></div>
        <p class="gw-search-hint" hidden></p>
      </section>
    </div>
    <div class="gw-col">
      <section class="gw-box gw-against" hidden>
        <h3></h3>
        <div class="gw-options" hidden></div>
        <p class="gw-against-note" hidden>No guesses yet. Use a sentence with a blank for now.</p>
        <div class="gw-against-window"><div class="gw-references"></div></div>
        <button type="button" class="pp-seat-btn gw-newer" hidden></button>
      </section>
      <section class="gw-box gw-clues" hidden>
        <h3><span></span> <button type="button" class="pp-seat-btn gw-history-toggle" aria-expanded="false">Show</button></h3>
        <ul class="gw-list"></ul>
      </section>
      <section class="gw-box gw-log" hidden><h3></h3><p class="gw-empty">No guesses yet.</p><ul class="gw-list"></ul></section>
    </div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="gw-rules"></ol>
    <h4>Scoring</h4>
    <ul class="gw-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const GUESS_GAP = __GUESS_GAP__;
  const panel = document.getElementById('getting-warmer');
  const { chip, setText } = Party;
  const $ = selector => panel.querySelector(selector);
  const answerBox = $('.gw-answer'), offersBox = $('.gw-offers'), secretBox = $('.gw-secret'), aboutBox = $('.gw-about');
  const phrasesBox = $('.gw-phrases'), hand = $('.gw-hand'), freshButton = $('.gw-fresh');
  const againstBox = $('.gw-against'), againstWindow = $('.gw-against-window'), references = $('.gw-references');
  const optionsBox = $('.gw-options'), againstNote = $('.gw-against-note');
  const newerButton = $('.gw-newer');
  const composeBox = $('.gw-compose'), sentence = composeBox.querySelector('.gw-sentence'), submit = $('.gw-submit');
  const latestBox = $('.gw-latest'), latestRow = $('.gw-latest-row');
  const guessBox = $('.gw-guess'), search = $('.gw-input'), feedback = $('.gw-feedback');
  const resultsBox = $('.gw-results'), searchHint = $('.gw-search-hint');
  const cluesBox = $('.gw-clues'), logBox = $('.gw-log');
  const focusHeader = $('.gw-focus-header'), focusOpen = $('.gw-focus-open'), historyToggle = $('.gw-history-toggle');
  const focusExit = $('.gw-focus-exit'), focusTimer = $('.gw-focus-timer');
  let view = null;
  let viewAt = 0;             // when the view came in, for the wait for new phrases
  let turnKey = '';
  let phrase = null;          // the Clue Giver's choices: a comparison phrase they hold and a guess that's up...
  let against = null;
  let tagCard = null;         // ...or a tag card and one of its tags
  let option = null;
  let seen = 0;               // how many guesses the Clue Giver's list has shown them the end of
  let historyOpen = false;     // the Clue Giver's clues so far, on a narrow page
  let focusPreference = null;
  try {
    const saved = localStorage.getItem('gw_clue_focus');
    focusPreference = saved === null ? null : saved === '1';
  } catch (error) { /* private browsing */ }

  const make = (tag, properties = {}, ...children) => {
    const element = Object.assign(document.createElement(tag), properties);
    element.append(...children);
    return element;
  };
  const bold = text => make('strong', { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const ending = title => /[.!?…]$/.test(title) ? '' : '.';
  const cover = card => make('img', { src: card.cover, alt: '', loading: 'lazy' });
  const highlight = title => make('span', { className: 'gw-title', textContent: title });
  // Rebuild a part only when something in it changed; losing the connection disables every button, so that counts.
  function changed(element, ...parts) {
    const key = JSON.stringify([...parts, socket.connected]);
    if (element.dataset.key === key) return false;
    element.dataset.key = key;
    return true;
  }
  function tier(card) {
    const badge = make('span', { className: 'gw-tier', textContent: card.difficulty + (card.bonus ? ' · +' + card.bonus + ' bonus' : '') });
    badge.dataset.tier = card.difficulty;
    return badge;
  }
  // A clue as words: what comes before, the highlighted part (a title, or a tag's words), what comes after, its stop.
  const clueParts = (clue, mark) => [clue.text + ' ', mark(clue.title), clue.after ? ' ' + clue.after : '', clue.end];

  // ── the Clue Giver: an anime to choose ──
  function renderOffers() {
    offersBox.hidden = !view.can_pick;
    Party.reroll(offersBox, 'Three new anime. These three won’t come back.');
    if (offersBox.hidden || !changed(offersBox, view.turn, view.role_revision, view.offers)) return;
    offersBox.replaceChildren(...view.offers.map((card, index) => {
      const name = make('span', { className: 'gw-name' }, card.title);
      if (card.alt) name.append(make('small', { textContent: card.alt }));
      name.append(tier(card));
      const button = make('button', { type: 'button', className: 'gw-offer-choice', disabled: !socket.connected }, cover(card), name);
      button.onclick = () => { if (view.can_pick) Party.send({ choice: String(index) }); };
      return make('div', { className: 'gw-offer' }, button, Party.zoomButton(card));
    }));
  }
  // Everyone but the Clue Giver: how hard the secret is, and the title hint once it's up.
  function renderAbout() {
    const showing = ['prepare', 'guess'].includes(view.phase) && !view.can_clue && Boolean(view.difficulty);
    aboutBox.hidden = !showing;
    if (!showing || !changed(aboutBox, view.difficulty, view.hint)) return;
    const badge = aboutBox.querySelector('.gw-tier');
    badge.dataset.tier = view.difficulty;
    setText(badge, view.difficulty + ' anime');
    setText(aboutBox.querySelector('.gw-hint'), view.hint ? view.hint.split(' ').join('   ') : '');
  }
  function renderSecret() {
    const card = view.target;
    secretBox.hidden = !card;
    if (!card || !changed(secretBox, card)) return;
    const name = make('span', { className: 'gw-name' }, make('small', { textContent: 'Your secret anime' }), card.title);
    if (card.alt) name.append(make('small', { textContent: card.alt }));
    name.append(tier(card));
    secretBox.replaceChildren(cover(card), name, Party.zoomButton(card));
  }

  // ── the Clue Giver: a clue, from a phrase and an anime in either order ──
  function renderHistoryToggle() {
    panel.dataset.history = historyOpen ? 'open' : 'closed';
    historyToggle.setAttribute('aria-expanded', String(historyOpen));
    setText(historyToggle, historyOpen ? 'Hide' : 'Show');
  }
  historyToggle.onclick = () => { historyOpen = !historyOpen; renderHistoryToggle(); };
  function updateFocusClock() {
    if (panel.dataset.focus !== 'true' || panel.hidden || !view?.can_clue) return;
    const time = Party.secondsLeft();
    setText(focusTimer, !socket.connected ? 'Offline' : view.paused ? 'Paused' : time === null ? '—' : String(time));
  }
  function layout() {
    panel.dataset.compact = String(panel.clientWidth < 780);
    renderHistoryToggle();
    updateNewer();
  }
  function renderFocus() {
    const giving = Boolean(view?.can_clue);
    const autoFocus = window.matchMedia('(max-width: 760px), (max-height: 500px)').matches;
    const active = giving && (focusPreference ?? autoFocus);
    panel.dataset.focus = String(active);
    panel.dataset.giving = String(giving);
    focusOpen.hidden = !giving || active;
    focusHeader.hidden = !active;
    if (active && view.target) {
      setText($('.gw-focus-name strong'), view.target.title);
      setText($('.gw-focus-name small'), view.target.difficulty + (view.target.bonus ? ' · +' + view.target.bonus + ' bonus' : '') +
             (view.phase === 'prepare' ? ' · First clue' : ''));
      updateFocusClock();
    }
    layout();
  }
  function chooseFocus(value) {
    focusPreference = value;
    try { localStorage.setItem('gw_clue_focus', value ? '1' : '0'); } catch (error) { /* private browsing */ }
    renderFocus();
  }
  focusOpen.onclick = () => chooseFocus(true);
  focusExit.onclick = () => chooseFocus(false);
  $('.gw-focus-rules').onclick = () => $('.pp-rules-btn')?.click();
  new ResizeObserver(layout).observe(panel);
  window.addEventListener('resize', () => { if (view && !panel.hidden) renderFocus(); });

  // Tag sentences first (the first clue has to be one), then the comparisons, which need a guess to compare with.
  function renderHand() {
    phrasesBox.hidden = !view.can_clue;
    if (phrasesBox.hidden) return;
    if (!view.hand.some(entry => entry.id === phrase)) phrase = null;
    const card = view.tags.find(entry => entry.id === tagCard);
    if (!card) tagCard = null;
    if (!card?.options.some(entry => entry.id === option)) option = null;
    const comparing = view.references.length > 0;     // a comparison needs a guess to compare with
    if (!comparing && phrase) phrase = null;
    if (changed(hand, view.hand, view.tags, phrase, tagCard, comparing)) {
      const pick = (text, pressed, onclick, extra = '', off = false) => {
        const button = make('button', { type: 'button', className: 'gw-pick' + extra, textContent: text,
                                         disabled: !socket.connected || off });
        button.setAttribute('aria-pressed', String(pressed));
        button.onclick = onclick;
        return button;
      };
      hand.replaceChildren(
        ...view.tags.map(entry => pick(entry.label, entry.id === tagCard,
          () => { tagCard = entry.id; phrase = option = null; renderClue(); }, ' gw-pick-tag')),
        make('p', { className: 'gw-hand-note', textContent: comparing ? 'Compare it with a guess' : 'Compare it with a guess, once there’s one' }),
        ...view.hand.map(entry => pick(entry.text + '…', entry.id === phrase,
          () => { phrase = entry.id; tagCard = option = null; renderClue(); }, '', !comparing)));
    }
    updateFresh();
  }
  function freshLeft() {
    const gone = view.paused ? 0 : (performance.now() - viewAt) / 1000;
    return Math.max(0, Math.ceil(view.fresh_in - gone));
  }
  function updateFresh() {
    if (!view?.can_clue || panel.hidden) return;
    const left = freshLeft();
    setText(freshButton, left ? 'New sentences in ' + left + ' sec' : 'New sentences');
    freshButton.disabled = !socket.connected || left > 0;
  }
  freshButton.onclick = () => { if (view?.can_clue && !freshLeft()) Party.send({ choice: 'phrases' }); };
  setInterval(() => { updateFresh(); updateFocusClock(); }, 200);

  // The list keeps its buttons and only adds to its end: a guess coming in never moves the one being tapped.
  function renderAgainst() {
    againstBox.hidden = !view.can_clue;
    if (againstBox.hidden) return;
    const card = view.tags.find(entry => entry.id === tagCard);
    setText(againstBox.querySelector('h3'), card ? 'Fill the blank' : 'Compare it with');
    optionsBox.hidden = !card;
    againstWindow.hidden = Boolean(card);
    againstNote.hidden = Boolean(card) || view.references.length > 0;
    if (card && changed(optionsBox, card, option)) {
      optionsBox.replaceChildren(...card.options.map(entry => {
        const button = make('button', { type: 'button', className: 'gw-pick', textContent: entry.words, disabled: !socket.connected });
        button.setAttribute('aria-pressed', String(entry.id === option));
        button.onclick = () => { option = entry.id; renderClue(); };
        return button;
      }));
    }
    if (references.dataset.round !== turnKey) {
      references.dataset.round = turnKey;
      references.replaceChildren();
      againstWindow.scrollTop = 0;
      seen = 0;
    }
    const up = view.references;
    if (!up.some(entry => entry.id === against)) against = up.length === 1 ? up[0].id : null;
    up.forEach((entry, index) => {
      let button = references.children[index];
      if (!button) {
        button = make('button', { type: 'button', className: 'gw-pick gw-reference' }, cover(entry),
          make('span', {}, bold(entry.title), make('small')));
        button.title = entry.title;
        button.onclick = () => { against = entry.id; renderClue(); };
        references.append(button);
      }
      // Who guessed it doesn't matter here: only whether a clue has used it.
      setText(button.querySelector('small'), entry.used ? 'Used' : '');
      button.setAttribute('aria-pressed', String(entry.id === against));
      button.disabled = !socket.connected;
    });
    updateNewer();
  }
  function updateNewer() {
    if (againstBox.hidden || !view || againstWindow.hidden || !againstWindow.getClientRects().length) {
      newerButton.hidden = true;
      return;
    }
    if (againstWindow.scrollHeight - againstWindow.scrollTop - againstWindow.clientHeight < 12) seen = view.references.length;
    const more = view.references.length - seen;
    newerButton.hidden = more <= 0;
    newerButton.disabled = false;
    setText(newerButton, '↓ ' + more + (more === 1 ? ' new guess' : ' new guesses'));
  }
  againstWindow.addEventListener('scroll', updateNewer, { passive: true });
  newerButton.onclick = () => againstWindow.scrollTo({ top: againstWindow.scrollHeight, behavior: 'smooth' });

  function renderCompose() {
    composeBox.hidden = !view.can_clue;
    if (composeBox.hidden) return;
    const card = view.tags.find(entry => entry.id === tagCard);
    if (card) {
      const chosen = card.options.find(entry => entry.id === option);
      const parts = chosen || card.options[0] || { stem: 'It', after: '' };
      if (changed(sentence, card.id, option)) {
        sentence.replaceChildren(...clueParts({ text: chosen ? chosen.stem : parts.stem, title: chosen?.words,
          after: chosen ? chosen.after : '', end: chosen ? '.' : '' },
          words => words ? highlight(words) : make('span', { className: 'gw-blank', textContent: 'pick one…' })));
      }
      setText(submit, chosen ? 'Submit clue' : 'Pick what fills the blank');
      submit.disabled = !socket.connected || !chosen;
      return;
    }
    const selected = view.hand.find(entry => entry.id === phrase);
    const text = selected?.text;
    const title = view.references.find(entry => entry.id === against)?.title;
    if (changed(sentence, text, title)) {
      sentence.replaceChildren(
        text ? text + ' ' : make('span', { className: 'gw-blank', textContent: 'Phrase… ' }),
        title ? highlight(title) : make('span', { className: 'gw-blank', textContent: 'anime…' }),
        text && title ? ending(title) : '');
    }
    const used = selected?.used_with?.includes(against);
    setText(submit, !text ? 'Pick a sentence' : !view.references.length ? 'Wait for a guess to compare with'
      : !title ? 'Pick an anime to compare it with' : used ? 'Already used together' : 'Submit clue');
    submit.disabled = !socket.connected || !text || !title || used;
  }
  submit.onclick = () => {
    if (submit.disabled || !view?.can_clue) return;
    if (tagCard) Party.send({ question: tagCard, tag: option });
    else Party.send({ question: phrase, card: against });
    phrase = tagCard = option = null;   // a new hand follows; the anime stays chosen, to say more about it
    renderClue();
  };
  function renderClue() { renderHand(); renderAgainst(); renderCompose(); }

  // ── everyone else: the latest clue, and guesses ──
  function renderLatest() {
    const clue = view.clues[view.clues.length - 1];
    latestBox.hidden = view.phase !== 'guess' || view.can_clue || !clue;
    if (latestBox.hidden || !changed(latestBox, view.turn, view.clues.length, clue)) return;
    setText(latestBox.querySelector('h3'), 'Clue ' + view.clues.length + (clue.cover ? ' · Reference anime' : ''));
    const text = make('p', { className: 'gw-sentence' }, ...clueParts(clue, highlight));
    if (!clue.cover) return latestRow.replaceChildren(text);
    const image = cover(clue);
    image.alt = clue.title;
    image.onclick = () => Party.preview(clue);
    latestRow.replaceChildren(image, text);
  }

  let lastGuess = -Infinity;
  const animeSearch = Party.animeSearch(search, resultsBox, { mode: 'getting_warmer',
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
    const guessing = Boolean(view?.can_guess);
    const up = new Set((view?.references || []).map(entry => entry.title));
    const waiting = performance.now() - lastGuess < GUESS_GAP;
    resultsBox.replaceChildren(...animeSearch.results.map(result => {
      const there = up.has(result.title);
      const details = there ? 'Already guessed' : [result.alt, result.year, result.kind].filter(Boolean).join(' · ');
      const button = make('button', { type: 'button', className: 'gw-result', disabled: !socket.connected || !guessing || waiting || there },
        cover(result), make('div', {}, bold(result.title), make('small', { textContent: details })));
      button.dataset.resultId = result.id;
      button.onclick = () => choose(result);
      return button;
    }));
    const query = search.value.trim();
    searchHint.hidden = !(animeSearch.pending || (query.length >= 2 && animeSearch.resultsFor === query && !animeSearch.results.length));
    setText(searchHint, animeSearch.pending ? 'Searching…' : 'Nothing found. Try another spelling, or its English or Japanese title.');
    animeSearch.mark();
  }
  function renderGuess() {
    guessBox.hidden = !view.can_guess;
    if (guessBox.hidden) return;
    search.disabled = !socket.connected;
    const wrong = view.own_wrong;
    feedback.hidden = !wrong;
    if (wrong) setText(feedback, (wrong.repeat ? 'Already guessed: ' : 'Guess submitted: ') + wrong.title);
    renderResults();
  }

  // ── what's been said and guessed ──
  function renderClues() {
    const guessing = view.phase === 'guess';
    const asked = !view.can_clue && guessing;      // their latest clue has a box of its own
    const list = view.clues.map((clue, index) => [clue, index + 1]).slice(0, asked ? -1 : undefined).reverse();
    cluesBox.hidden = !['guess', 'result'].includes(view.phase) || !list.length;
    if (cluesBox.hidden || !changed(cluesBox, view.turn, view.phase, list.length)) return;
    setText(cluesBox.querySelector('h3 span'), asked ? 'Earlier clues' : guessing ? 'Your clues (' + list.length + ')' : 'The clues');
    cluesBox.querySelector('ul').replaceChildren(...list.map(([clue, number]) =>
      make('li', {}, make('b', { textContent: number }), make('span', {}, ...clueParts(clue, bold)))));
  }
  function renderLog() {
    logBox.hidden = view.can_clue || !['guess', 'result'].includes(view.phase);
    if (logBox.hidden || !changed(logBox, view.turn, view.references, view.colors)) return;
    const guesses = view.references.filter(entry => entry.by).length;
    setText(logBox.querySelector('h3'), 'Guesses' + (guesses ? ' (' + guesses + ')' : ''));
    logBox.querySelector('.gw-empty').hidden = view.references.length > 0;
    logBox.querySelector('ul').replaceChildren(...view.references.map(entry => {
      const li = make('li', {}, make('span', {}, bold(entry.title)));
      if (entry.used) li.append(make('small', { textContent: 'Used' }));
      li.prepend(entry.by ? chip(entry.by) : chip('Clue Giver', 'Clue Giver', false));
      return li;
    }).reverse());
  }

  function renderAnswer() {
    const card = ['result', 'recap', 'finished'].includes(view.phase) ? view.card : null;
    const revealing = view.phase === 'result' && !view.answer_revealed;
    answerBox.hidden = !card && !revealing;
    if (revealing) {
      if (changed(answerBox, view.turn, view.winner, view.colors)) {
        answerBox.replaceChildren(make('p', {}, view.winner ? chip(view.winner) : bold('Time’s up'),
          view.winner ? ' got it!' : '', make('br'), 'Revealing the answer…'));
      }
      return;
    }
    if (!card || !changed(answerBox, view.turn, card, view.winner, view.awards, view.helpers, view.role, view.colors)) return;
    const you = view.standings.find(player => player.you)?.name;
    const image = make('img', { src: card.cover, alt: card.title });
    image.onclick = () => Party.preview(card);
    const name = make('div', { className: 'gw-name' }, card.title);
    if (card.alt) name.append(make('small', { textContent: card.alt }));
    const outcome = make('p');
    if (!view.winner) outcome.append(bold('Nobody got it.'));
    else if (view.winner === you) outcome.append(bold('You got it!'));
    else outcome.append(chip(view.winner), ' got it' + (view.role === 'giver' ? ', thanks to your clues!' : '.'));
    if (view.winner && view.seconds != null) outcome.append(' (' + Math.round(view.seconds) + ' sec)');
    const text = make('div', {}, name, outcome);
    const helpers = view.helpers || [];
    if (helpers.length) {
      text.append(make('p', {}, 'Most distinct guesses used: ', ...helpers.map(entry => chip(entry.name)), ' (' + helpers[0].used + ')'));
    }
    text.append(make('p', { className: 'gw-points' }, view.awards.length ? 'Points: ' : 'No points this round.',
                     ...view.awards.map(award => chip(award.name, award.name + ' +' + award.points))));
    answerBox.replaceChildren(image, text);
  }

  function renderRules() {
    const rules = $('.gw-rules');
    if (!changed(rules, view.scoring, view.reroll, view.fresh_seconds, view.hints, view.team_play)) return;
    const item = (...parts) => make('li', {}, ...parts);
    const scoring = view.scoring, band = scoring.band;
    rules.replaceChildren(
      item('Each round, one player is the ', bold('Clue Giver'), '. They secretly choose one of three anime: easy, medium or hard. Everyone sees which.'),
      ...(view.reroll ? [item('Once a round, the Clue Giver can ', bold('re-roll'), ' for three new anime. The old ones don’t come back.')] : []),
      view.team_play ? item(bold('Their team guesses'), ' as often as they like: search for an anime and tap it. The other teams watch. Any season or spin-off of the right show counts.')
        : item('Everyone else ', bold('guesses as often as they like'), ': search for an anime and tap it. Any season or spin-off of the right show counts.'),
      item('Clues are short sentences: what the anime ', bold('is or has'), ' (“It’s set in the past.”), or how it ',
           bold('compares with a guess'), ' (“It reminds me of K-On!”). The first one comes before guessing opens.'),
      item('The Clue Giver picks from a few sentences, new ones after each clue. From ', bold('half time'),
           ', rarer and more telling ones can come up. After ' + view.fresh_seconds + ' seconds without a clue (or at half time), they can ask for new ones.'),
      ...(view.hints ? [item('With ', bold('30 seconds left'), ' the title shows as blanks, and its first letter with 10 left.')] : []),
      item('The music and info during guessing belong to the ', bold('reference anime'), ' in the latest comparison.'),
      ...(view.team_play ? [item('The ', bold('first right guess'), ' ends the round. Clue Givers go ', bold('team by team'),
           ', and every team gets the same number of turns.'),
        item('A team of one has nobody to guess for them, so ', bold('every team'), ' can guess their clues.')]
        : [item('The ', bold('first right guess'), ' ends the round, and the next player gives the clues.')]));
    $('.gw-scoring').replaceChildren(
      item(bold('Right guess:'), ' +' + pointsText(scoring.solver) + ' in the first ' + band + ' seconds, then 1 less every ' + band
           + ' seconds.' + (scoring.hint_floor ? ' Once the title hints show, it’s +1.' : '') + ' The guesser and the Clue Giver both score it.'),
      item(bold('Medium or hard anime:'), ' the guesser +' + scoring.solver_bonus[1] + ' / +' + scoring.solver_bonus[2]
           + ', the Clue Giver +' + scoring.giver_bonus[1] + ' / +' + scoring.giver_bonus[2] + ' on top.'),
      item(bold('Most guesses used in clues:'), ' +' + pointsText(scoring.helper)
           + ', if someone gets it. Each guess counts once, however many clues use it, and ties all score.'));
  }

  function infoText() {
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const giver = view.giver || 'The Clue Giver';
    switch (view.phase) {
      case 'lobby': return view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
      case 'waiting': return needMore || view.status || 'The next round starts soon.';
      case 'pick': return view.can_pick ? 'A harder one is worth more, most of all to you, but only if someone gets it. Only you can see these.'
        : giver + ' is choosing a secret anime. Get ready to guess!';
      case 'prepare': return view.can_clue ? 'Prepare your first clue: a sentence about your anime. Guessing starts when you submit it.'
        : giver + ' is preparing the first clue.';
      case 'guess':
        if (view.can_clue) return 'Give as many clues as you can: say what it is or has, or compare it with a guess.';
        if (view.role === 'watcher') return 'Watch the screen.';
        return 'Use the clues to guess the secret anime. The quicker, the more it’s worth.';
      case 'result': return view.status || '';
      case 'recap': return 'Round ' + view.round;
      default: return '';
    }
  }

  // Teams: whose turn it is, under the header.
  function renderTeamTurn() {
    const giver = chip(view.giver || 'The Clue Giver');
    Party.teamTurn(answerBox, ['pick', 'prepare', 'guess'].includes(view.phase), view.role === 'giver' ? {
      you: [bold('You’re giving clues to '), Party.teamTag(view.turn_team), view.open_turn
        ? ': you’re a team of one, so every team can guess.' : '.']
    } : {
      open: [giver, ' is a team of one, so ', bold('every team'), ' can guess.'],
      mine: [Party.teamTag(view.turn_team), ' ', bold('Your team’s turn. '), giver, ' is giving the clues.'],
      theirs: [Party.teamTag(view.turn_team), ' ', giver, ' gives clues to their team. ', bold('Watch the screen'),
        ': you guess when your team gives clues.']
    });
  }

  function render(snapshot) {
    view = snapshot;
    viewAt = performance.now();
    const key = [view.game, view.turn, view.phase, view.role_revision].join('/');
    if (key !== turnKey) {          // a new phase: a clean start
      turnKey = key;
      phrase = against = tagCard = option = null;
      animeSearch.clear();
    }
    panel.dataset.round = String(['prepare', 'guess', 'result'].includes(view.phase));
    renderRules();
    const titles = { lobby: 'Get ready', waiting: 'Next round', pick: view.can_pick ? 'Choose a secret anime' : 'Choosing an anime',
      prepare: view.can_clue ? 'Prepare the first clue' : 'First clue coming up',
      guess: view.can_clue ? 'Give the clues' : view.role === 'watcher' ? view.turn_team + ' is guessing' : 'Guess the anime', result: 'The answer', recap: 'Round scores',
      finished: 'Final standings' };
    setText($('.pp-title'), titles[view.phase] || 'Getting Warmer');
    setText($('.pp-info'), infoText());
    renderTeamTurn();
    renderAnswer();
    renderOffers();
    renderSecret();
    renderAbout();
    renderClue();
    renderLatest();
    renderGuess();
    renderClues();
    renderLog();
    renderFocus();
  }

  Party.register('getting_warmer', {
    panel, render, title: 'Getting Warmer',
    reset: () => { turnKey = ''; phrase = against = tagCard = option = null; historyOpen = false; panel.dataset.focus = 'false'; animeSearch.clear(); },
    acting: v => v.can_pick || v.can_clue || v.can_guess,
    typing: v => v.can_guess ? search : null,
    sitOutNote: (v, _name, you) => ['prepare', 'guess'].includes(v.phase) && v.role === 'giver' && you ? ' This round ends now.' : '',
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
HTML = HTML.replace("__GUESS_GAP__", str(round(GUESS_GAP * 1000)))
