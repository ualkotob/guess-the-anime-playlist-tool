"""Doodle Chain on the player page: picking the anime a chain starts from, drawing what you're passed, guessing the
drawing you're passed (searching any anime), waiting on the player before you, and moving your chain on while the
screen shows it (shared parts in party_html).

The drawing pad (canvas, tools, sending and showing the strokes) is shared with the other drawing games: see
sketch_html. A step's "turn" is its own number, so the strokes and the steps can't land on the wrong drawing."""

from _app_scripts.file.web_server import sketch_html


HTML = r"""
<style>
  #doodle-chain .dc-steps { display: flex; align-items: center; gap: 8px; margin: 10px 0 0; color: #aaa; font-size: .9em }
  #doodle-chain .dc-steps-bar { flex: 1; height: 8px; background: #2a2a2a; border-radius: 4px; overflow: hidden }
  #doodle-chain .dc-steps-bar span { display: block; height: 100%; width: 0; background: #ffc428; transition: width .3s }
  #doodle-chain .dc-from { margin: 10px 0 0; color: #bbb; font-size: .95em }
  #doodle-chain .dc-offers { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr));
    gap: 8px; margin-top: 12px }
  #doodle-chain .dc-offer { width: 100%; padding: 12px; background: #1a1a1a; border: 2px solid #2a2a2a; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1.05em; font-weight: 700; text-align: left; cursor: pointer;
    transition: background .15s, border-color .15s; overflow-wrap: break-word }
  #doodle-chain .dc-offer small { display: block; color: #999; font-size: .8em; font-weight: 600 }
  #doodle-chain .dc-offer .dc-tier { display: inline-block; margin-top: 6px; padding: 1px 7px; border-radius: 4px;
    background: #2a2a2a; color: #ddd; font-size: .72em; font-weight: 700 }
  #doodle-chain .dc-offer[data-tier="Middling"] .dc-tier { background: #3a3320; color: #f2d27a }
  #doodle-chain .dc-offer[data-tier="Obscure"] .dc-tier { background: #3a2230; color: #f29ac4 }
  #doodle-chain .dc-offer:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #doodle-chain .dc-offer:disabled { cursor: default; opacity: .5 }
  #doodle-chain .dc-own { margin-top: 12px }
  #doodle-chain .dc-target { margin: 12px 0 0; padding: 12px 14px; background: #111; border: 1px solid #2a2a2a;
    border-radius: 8px; font-size: 1.2em; font-weight: 800; line-height: 1.3; overflow-wrap: break-word }
  #doodle-chain .dc-target small { display: block; margin-top: 2px; color: #aaa; font-size: .68em; font-weight: 600 }
  #doodle-chain .dc-target em { display: block; margin-top: 6px; color: #f6b26b; font-size: .62em; font-style: normal; font-weight: 600 }
__SKETCH_CSS__
  #doodle-chain .dc-workspace { --dc-board-width: min(520px, max(220px, calc(100dvh - 300px)));
    display: grid; grid-template-columns: minmax(0, 1fr); align-items: start; gap: 12px; margin-top: 12px }
  #doodle-chain .dc-workspace[data-layout="draw"] { grid-template-areas: "tools" "drawing" "done" }
  #doodle-chain .dc-workspace[data-layout="guess"] { grid-template-areas: "guess" "drawing";
    --dc-board-width: min(520px, max(220px, calc(100dvh - 350px))) }
  #doodle-chain .dc-drawing-area { grid-area: drawing; min-width: 0 }
  #doodle-chain .dc-workspace :is(.fa-board, .dc-done) { max-width: var(--dc-board-width); margin-inline: auto }
  #doodle-chain .dc-workspace .fa-board { margin-top: 0 }
  #doodle-chain .dc-workspace .fa-tools { grid-area: tools; width: 100%; min-width: 0; margin: 0 }
  #doodle-chain .dc-workspace .fa-tool-row { flex-wrap: wrap }
  #doodle-chain .dc-pass { display: block; width: 100%; max-width: 520px; margin: 12px 0 0; padding: 13px;
    background: #2f6f3e; border: 0; border-radius: 8px; color: #fff; font: inherit; font-size: 1.05em; font-weight: 800;
    cursor: pointer }
  #doodle-chain .dc-pass:hover:not(:disabled) { background: #378448 }
  #doodle-chain .dc-pass:disabled { cursor: default; opacity: .5 }
  #doodle-chain .dc-workspace .dc-done { grid-area: done; margin-top: 0 }
  #doodle-chain .dc-guess { grid-area: guess; display: flex; flex-direction: column; gap: 6px; min-width: 0 }
  #doodle-chain .dc-label { margin: 0; color: #bbb; font-size: .9em }
  #doodle-chain .dc-input { width: 100%; box-sizing: border-box; padding: 12px; background: #222; border: 1px solid #444;
    border-radius: 8px; color: #fff; font: inherit; font-size: 1em }
  #doodle-chain .dc-input:focus { outline: none; border-color: #3a7abf }
  #doodle-chain .dc-results { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr));
    gap: 6px; max-height: min(200px, 28vh); overflow-y: auto; overscroll-behavior: contain; padding: 3px }
  #doodle-chain .dc-results:empty { display: none }
  #doodle-chain .dc-result { display: flex; gap: 10px; align-items: center; width: 100%; padding: 6px; background: #1a1a1a;
    border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit; text-align: left; cursor: pointer }
  #doodle-chain .dc-result:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #doodle-chain .dc-result:disabled { cursor: default; opacity: .55 }
  #doodle-chain .dc-result img { flex: none; width: 32px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #doodle-chain .dc-result div { min-width: 0; line-height: 1.25 }
  #doodle-chain .dc-result strong { display: block; font-size: .92em; overflow-wrap: break-word }
  #doodle-chain .dc-result small { display: block; color: #999; font-size: .78em; overflow-wrap: break-word }
  #doodle-chain .dc-search-hint { margin: 0; color: #888; font-size: .85em }
  #doodle-chain .dc-chosen { display: flex; gap: 12px; align-items: center; padding: 10px 12px; background: #111;
    border: 2px solid #ffc428; border-radius: 10px }
  #doodle-chain .dc-chosen img { flex: none; width: 48px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 5px; background: #000 }
  #doodle-chain .dc-chosen div { min-width: 0 }
  #doodle-chain .dc-chosen strong { display: block; overflow-wrap: break-word }
  #doodle-chain .dc-chosen small { display: block; color: #aaa; font-size: .82em }
  #doodle-chain .dc-note { margin: 12px 0 0; padding: 12px 14px; background: #111; border: 1px solid #2a2a2a;
    border-radius: 8px; line-height: 1.45 }
  #doodle-chain .dc-moves { display: flex; gap: 8px; margin: 12px 0 0 }
  #doodle-chain .dc-moves[hidden] { display: none }
  #doodle-chain .dc-next { flex: 1; min-width: 0; padding: 14px; background: #3a5fa0; border: 0;
    border-radius: 8px; color: #fff; font: inherit; font-size: 1.1em; font-weight: 800; cursor: pointer }
  #doodle-chain .dc-next:hover:not(:disabled) { background: #4570b8 }
  #doodle-chain .dc-back { flex: none; padding: 14px 18px; background: #1a1a1a; border: 2px solid #3a3a3a;
    border-radius: 8px; color: #ddd; font: inherit; font-size: 1em; font-weight: 700; cursor: pointer }
  #doodle-chain .dc-back:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #doodle-chain :is(.dc-next, .dc-back):disabled { cursor: default; opacity: .5 }
  @container party-content (width < 440px) {
    #doodle-chain .dc-workspace .fa-tools { position: sticky; top: 8px; z-index: 2; padding: 6px;
      box-sizing: border-box; border-radius: 8px; background: #121212 }
    #doodle-chain .dc-workspace .fa-shapes { grid-template-columns: repeat(8, minmax(0, 1fr)) }
    #doodle-chain .dc-workspace .fa-shapes .fa-icon-label { display: none }
    #doodle-chain .dc-workspace .fa-sizes .fa-tool, #doodle-chain .dc-workspace .fa-edits .fa-tool:not(.fa-clear) {
      width: 36px; min-width: 0 }
  }
  @container party-content (min-width: 440px) {
    #doodle-chain .dc-workspace[data-layout="draw"] { grid-template-columns: minmax(0, 1.3fr) minmax(190px, 1fr);
      grid-template-rows: auto 1fr; grid-template-areas: "drawing tools" "drawing done" }
  }
  @container party-content (width < 720px) {
    #doodle-chain .dc-workspace :is(.fa-tools, .fa-palette, .fa-shapes, .fa-tool-row) { gap: 5px }
    #doodle-chain .dc-workspace .fa-swatch { width: 100%; min-width: 0; min-height: 28px }
    #doodle-chain .dc-workspace .fa-shapes .fa-tool { min-height: 40px; padding: 3px 2px; gap: 1px }
    #doodle-chain .dc-workspace .fa-shapes .fa-icon-label { font-size: .78em }
  }
  @container party-content (min-width: 720px) {
    #doodle-chain .dc-workspace[data-layout="guess"] { grid-template-columns: minmax(0, 55%) minmax(0, 1fr);
      grid-template-areas: "drawing guess"; --dc-board-width: min(520px, max(220px, calc(100dvh - 300px))) }
    #doodle-chain .dc-workspace .fa-palette { grid-template-columns: repeat(7, minmax(0, 40px)) }
  }
  @media (min-width: 761px) {
    #question-box.party-active:has(#doodle-chain:not([hidden]) .dc-workspace:is([data-layout="draw"], [data-layout="guess"])) { max-width: 1100px }
  }
</style>
<section id="doodle-chain" class="party-panel" hidden aria-label="Doodle Chain">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Doodle Chain</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="dc-steps" hidden><span class="dc-steps-text"></span><div class="dc-steps-bar"><span></span></div></div>
    <p class="dc-from" hidden></p>
    <div class="dc-offers" hidden></div>
    <div class="dc-own" hidden>
      <p class="dc-label">Or search for any anime:</p>
      <input class="dc-input dc-own-search" type="search" maxlength="80" placeholder="Search for an anime…"
             aria-label="Search for an anime to start your chain" autocomplete="off" autocapitalize="none" spellcheck="false">
      <div class="dc-results dc-own-results"></div>
      <p class="dc-search-hint dc-own-hint" hidden></p>
    </div>
    <div class="dc-target" hidden></div>
    <div class="dc-workspace">
      __SKETCH_TOOLS__
      <div class="dc-guess" hidden>
        <p class="dc-label">Search for it. Any season of it counts.</p>
        <input class="dc-input dc-search" type="search" maxlength="80" placeholder="Search for an anime…"
               aria-label="Search for an anime" autocomplete="off" autocapitalize="none" spellcheck="false">
        <div class="dc-results dc-guess-results"></div>
        <p class="dc-search-hint dc-guess-hint" hidden></p>
        <div class="dc-chosen" hidden></div>
        <button type="button" class="dc-pass dc-send" hidden>Pass it on</button>
      </div>
      <div class="dc-drawing-area" hidden>
        __SKETCH_BOARD__
      </div>
      <button type="button" class="dc-pass dc-done" hidden>Done: pass it on</button>
    </div>
    <div class="dc-note" hidden></div>
    <div class="dc-moves" hidden>
      <button type="button" class="dc-back" title="Show the step before again">&#8592; Back</button>
      <button type="button" class="dc-next"></button>
    </div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="dc-rules"></ol>
    <h4>Scoring</h4>
    <ul class="dc-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('doodle-chain');
  const { chip, setText } = Party;
  const workspace = panel.querySelector('.dc-workspace');
  const stepsBox = panel.querySelector('.dc-steps');
  const fromBox = panel.querySelector('.dc-from');
  const offersBox = panel.querySelector('.dc-offers');
  const ownBox = panel.querySelector('.dc-own');
  const ownSearch = panel.querySelector('.dc-own-search');
  const ownResults = panel.querySelector('.dc-own-results');
  const ownHint = panel.querySelector('.dc-own-hint');
  const target = panel.querySelector('.dc-target');
  const drawingArea = panel.querySelector('.dc-drawing-area');
  const board = panel.querySelector('.fa-board');
  const doneButton = panel.querySelector('.dc-done');
  const guessBox = panel.querySelector('.dc-guess');
  const search = panel.querySelector('.dc-search');
  const resultsBox = panel.querySelector('.dc-guess-results');
  const searchHint = panel.querySelector('.dc-guess-hint');
  const chosenBox = panel.querySelector('.dc-chosen');
  const sendButton = panel.querySelector('.dc-send');
  const noteBox = panel.querySelector('.dc-note');
  const moves = panel.querySelector('.dc-moves');
  const nextButton = panel.querySelector('.dc-next');
  const backButton = panel.querySelector('.dc-back');
  let view = null;
  let stepKey = '';
  let chosen = null;          // the guess picked, not sent yet: another tap changes it

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const kindText = kind => kind === 'draw' ? 'draw' : kind === 'guess' ? 'guess' : 'pick';

  // ── the drawing: the shared pad (sketch_html); a guesser's page gets the drawing whole ──
  const pad = SketchPad.create({ mode: 'doodle_chain', panel, board, tools: panel.querySelector('.fa-tools'),
    drawer: () => view?.task === 'draw', live: () => false });

  // ── searching ──
  function resultButton(result, onclick, disabled) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'dc-result';
    button.dataset.resultId = result.id;
    const text = document.createElement('div');
    const details = [result.year || '', result.kind || ''].filter(Boolean).join(' · ');
    text.append(bold(result.title), Object.assign(document.createElement('small'), {
      textContent: [result.alt, details].filter(Boolean).join(' · ') }));
    button.append(Object.assign(document.createElement('img'), { src: result.cover, alt: '', loading: 'lazy' }), text);
    button.disabled = disabled;
    button.onclick = onclick;
    return button;
  }
  function renderSearchHint(hint, input, finder) {
    const query = input.value.trim();
    hint.hidden = !(finder.pending || (query.length >= 2 && finder.resultsFor === query && !finder.results.length));
    setText(hint, finder.pending ? 'Searching…' : 'Nothing found. Try another spelling, or its English or Japanese title.');
  }

  const guessSearch = Party.animeSearch(search, resultsBox, { mode: 'doodle_chain',
    allowed: () => view?.task === 'guess', render: renderGuessResults });
  function renderGuessResults() {
    resultsBox.replaceChildren(...guessSearch.results.map(result => {
      const button = resultButton(result, () => choose(result), !socket.connected || view?.task !== 'guess');
      if (chosen && chosen.id === result.id) button.style.borderColor = '#ffc428';
      return button;
    }));
    renderSearchHint(searchHint, search, guessSearch);
    guessSearch.mark();
  }
  function choose(result) {
    if (view?.task !== 'guess') return;
    chosen = result;
    renderChosen();
    renderGuessResults();
    sendButton.focus({ preventScroll: true });
  }
  function renderChosen() {
    chosenBox.hidden = sendButton.hidden = !chosen;
    if (!chosen) return;
    const text = document.createElement('div');
    text.append(bold(chosen.title), Object.assign(document.createElement('small'), {
      textContent: 'Your guess. Tap another result to change it.' }));
    chosenBox.replaceChildren(Object.assign(document.createElement('img'), { src: chosen.cover, alt: '' }), text);
    sendButton.disabled = !socket.connected;
  }
  sendButton.onclick = () => {
    if (view?.task !== 'guess' || !chosen) return;
    Party.send({ choice: 'guess', card: chosen.id, turn: view.step });
  };

  const ownFinder = Party.animeSearch(ownSearch, ownResults, { mode: 'doodle_chain',
    allowed: () => view?.task === 'pick' && Boolean(view.custom), render: renderOwnResults });
  function renderOwnResults() {
    ownResults.replaceChildren(...ownFinder.results.map(result => resultButton(result, () => {
      if (view?.task === 'pick') Party.send({ choice: 'custom', card: result.id });
    }, !socket.connected || view?.task !== 'pick')));
    renderSearchHint(ownHint, ownSearch, ownFinder);
    ownFinder.mark();
  }

  doneButton.onclick = () => {
    if (view?.task !== 'draw' || !pad.count()) return;
    pad.cancelLine();
    pad.flush();                    // every stroke goes up before the step's done
    Party.send({ choice: 'done', turn: view.step });
  };

  // Strokes don't bring a new view from the server: Done opens up as soon as there's something drawn.
  setInterval(() => {
    if (view?.task === 'draw' && !panel.hidden) doneButton.disabled = !socket.connected || !pad.count();
  }, 300);

  nextButton.onclick = () => {
    if (view?.can_next) Party.send({ choice: 'next', turn: view.reveal_at });
  };
  backButton.onclick = () => {
    if (view?.can_back) Party.send({ choice: 'back', turn: view.reveal_at });
  };

  // ── rendering ──
  function renderSteps() {
    const shown = view.phase === 'play' && Number.isInteger(view.tasks_total);
    stepsBox.hidden = !shown;
    if (!shown) return;
    setText(stepsBox.querySelector('.dc-steps-text'), 'Your steps: ' + view.tasks_done + '/' + view.tasks_total);
    stepsBox.querySelector('.dc-steps-bar span').style.width = (100 * view.tasks_done / Math.max(1, view.tasks_total)) + '%';
  }

  function renderPick() {
    const picking = view.task === 'pick';
    offersBox.hidden = !picking;
    ownBox.hidden = !(picking && view.custom);
    if (!picking) return;
    const key = JSON.stringify(view.offers);
    if (offersBox.dataset.key !== key) {
      offersBox.dataset.key = key;
      offersBox.replaceChildren(...view.offers.map((offer, index) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'dc-offer';
        button.dataset.tier = offer.tier;
        button.append(offer.title);
        if (offer.alt) button.append(Object.assign(document.createElement('small'), { textContent: offer.alt }));
        button.append(Object.assign(document.createElement('span'), { className: 'dc-tier',
          textContent: offer.taken ? 'Another chain has it' : offer.tier }));
        button.dataset.taken = String(offer.taken);
        button.onclick = () => { if (view.task === 'pick') Party.send({ choice: String(index) }); };
        return button;
      }));
    }
    offersBox.querySelectorAll('button').forEach(button => {
      button.disabled = !socket.connected || button.dataset.taken === 'true';
    });
    if (view.custom) renderOwnResults();
  }

  function renderTarget() {
    const shown = view.task === 'draw' ? view.target : null;
    target.hidden = !shown;
    if (!shown) return;
    const key = JSON.stringify(shown);
    if (target.dataset.key === key) return;
    target.dataset.key = key;
    target.replaceChildren('Draw: ' + shown.title);
    if (shown.alt && shown.alt.toLowerCase() !== shown.title.toLowerCase()) {
      target.append(Object.assign(document.createElement('small'), { textContent: shown.alt }));
    }
    target.append(Object.assign(document.createElement('em'), { textContent: 'No writing the title! Draw the story, a character, or the words in the title.' }));
  }

  function renderFrom() {
    let parts = null;
    if (view.task === 'draw') parts = view.first ? ['Your own pick: draw it for ', bold('the next player'), ' to guess.']
      : [chip(view.from), ' guessed this. Draw it for the next player.'];
    else if (view.task === 'guess') parts = [chip(view.from), ' drew this. What anime is it?'];
    fromBox.hidden = !parts;
    if (parts) fromBox.replaceChildren(...parts);
  }

  function renderBoard(fresh) {
    const drawing = view.task === 'draw';
    const guessing = view.task === 'guess';
    drawingArea.hidden = board.hidden = !(drawing || guessing);
    workspace.dataset.layout = drawing ? 'draw' : guessing ? 'guess' : 'none';
    if (drawing || guessing) {
      const key = view.game + '/' + view.step;
      if (key !== pad.key()) pad.reset(key);
      pad.fit();
    }
    pad.setFull(drawing && view.ink_full);
    if (fresh && pad.drawing() && !drawing) pad.cancelLine();
    if (!drawing && pad.waiting()) pad.flush();
    pad.renderTools();
    doneButton.hidden = !drawing;
    doneButton.disabled = !socket.connected || !pad.count();
  }

  function renderGuess() {
    const guessing = view.task === 'guess';
    guessBox.hidden = !guessing;
    if (!guessing) return;
    search.disabled = !socket.connected;
    renderChosen();
    renderGuessResults();
  }

  function revealNote() {
    const reveal = view.reveal;
    if (reveal.intro) return ['Up next: ', bold(reveal.starter + '’s chain'), ' (chain ' + reveal.chain_number + ' of '
      + reveal.chains + '), ' + reveal.length + ' steps.'];
    const parts = [bold(reveal.starter + '’s chain'), ' (chain ' + reveal.chain_number + ' of ' + reveal.chains + ') is on the screen. '];
    if (reveal.end) {
      if (reveal.last) parts.push('It started as ', bold(reveal.start.title), ' and ended as ', bold(reveal.last.title), '.');
      else parts.push('Nobody got to guess its first drawing.');
    } else if (reveal.position === 0) parts.push('It starts from ', bold(reveal.start.title), '.');
    else {
      const step = reveal.steps[reveal.steps.length - 1];
      parts.push('Step ' + reveal.position + ' of ' + reveal.length + ': ');
      if (step.kind === 'draw') parts.push(chip(step.name), '’s drawing.');
      else parts.push(chip(step.name), '’s guess. ', bold('Watch the screen!'));     // the screen turns it over
    }
    return parts;
  }
  function nextLabel() {
    const reveal = view.reveal;
    if (reveal.intro) return reveal.starter === playerName ? 'Start my chain' : 'Start ' + reveal.starter + '’s chain';
    if (reveal.end) return reveal.chain_number < reveal.chains ? 'Show the next chain' : 'Show the standings';
    if (reveal.position === 0) return 'Show the first drawing';
    if (reveal.position < reveal.length) return reveal.steps[reveal.steps.length - 1].kind === 'draw' ? 'Show the guess' : 'Show the next drawing';
    return 'Show where it ended';
  }

  function renderNote() {
    let parts = null;
    if (view.phase === 'play') {
      if (view.task === 'watch') parts = ['This game started without you. ', bold('Watch the screen'), ': you join the next game.'];
      else if (view.task === 'wait') parts = view.waiting_on
        ? ['Your next step is to ', bold(kindText(view.next_kind)), '. Waiting for ', chip(view.waiting_on), ' to pass it on.']
        : ['Your next step is to ', bold(kindText(view.next_kind)), '. It comes up soon.'];
      else if (view.task === 'done') parts = [bold('All done! '), 'The chains show on the screen once everyone’s finished. ',
        view.done_count + ' of ' + view.players_in + ' players are done.'];
    } else if (view.phase === 'reveal' && view.reveal) {
      parts = revealNote();
      const mine = view.reveal.starter === playerName;
      if (view.can_next && view.reveal.intro) parts.push(' ', mine ? 'It’s your chain: start it when everyone’s ready.'
        : 'You’re the host: you can start it too.');
      else if (view.can_next) parts.push(' ', mine ? 'It’s your chain: move it on when everyone’s had a look.'
        : 'You’re the host: you can move it on too.');
    }
    noteBox.hidden = !parts;
    if (parts) noteBox.replaceChildren(...parts);
    moves.hidden = !(view.phase === 'reveal' && view.can_next && view.reveal);
    if (!moves.hidden) {
      setText(nextButton, nextLabel());
      nextButton.disabled = !socket.connected;
      backButton.hidden = view.reveal.position <= 0;       // its intro and opening card: nothing of it to go back to
      backButton.disabled = !socket.connected || !view.can_back;
    }
  }

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.custom]);
    const rules = panel.querySelector('.dc-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    const item = (...parts) => {
      const li = document.createElement('li');
      li.append(...parts);
      return li;
    };
    rules.replaceChildren(
      item('Everyone ', bold('starts a chain'), ' by picking an anime.', view.custom ? ' Or search for any anime.' : ''),
      item('Each chain goes ', bold('round the table'), ': draw the anime you’re passed, or guess the drawing you’re passed. ',
        'With an even number of players you draw your own pick first; with an odd number, the next player does.'),
      item(bold('No writing'), ' the title in a drawing! Draw the story, a character, or the words in the title.'),
      item('Guess by searching for any anime and tapping it, then ', bold('Pass it on'), '. Tap another result first to change it.'),
      item(bold('No clock:'), ' take your time. The screen shows who’s still going.'),
      item(bold('Drawing tools:'), ' Drag to draw lines, boxes and ovals. Use the filled box or oval tools to draw solid shapes. Tap an area with the paint bucket to colour it.'),
      item('Once every chain’s done, each player takes turns ', bold('revealing their chain'), ' on the screen, step by step. They can go back a step to see one again.'));
    panel.querySelector('.dc-scoring').replaceChildren(
      item(bold('Each guess that gets what was drawn:'), ' +' + pointsText(view.scoring.points) + ' for the guesser and +'
        + pointsText(view.scoring.points) + ' for the artist. Any season of the right anime counts.'));
  }

  function infoText() {
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    switch (view.phase) {
      case 'lobby': return view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
      case 'play':
        if (view.task === 'pick') return 'Pick the anime your chain starts from. Only you can see these.';
        if (view.task === 'draw') return 'Take your time: there’s no clock.';
        if (view.task === 'guess') return 'Pick your guess, then pass it on.';
        return '';
      default: return '';
    }
  }

  function render(snapshot, fresh) {
    view = snapshot;
    const key = [view.game, view.phase, view.task, view.step].join('/');
    if (key !== stepKey) {          // a new step: a clean search box and no guess picked
      stepKey = key;
      chosen = null;
      guessSearch.clear();
      ownFinder.clear();
      pad.disarmClear();
    }
    renderRules();
    const titles = { lobby: 'Get ready', reveal: 'The chains', finished: 'Final standings',
      play: { pick: 'Start your chain', draw: 'Draw it!', guess: 'Guess the anime', wait: 'Up next',
        done: 'All done', watch: 'Watching' }[view.task] || 'Doodle Chain' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Doodle Chain');
    setText(panel.querySelector('.pp-info'), infoText());
    renderSteps();
    renderFrom();
    renderPick();
    renderTarget();
    renderBoard(fresh);
    renderGuess();
    renderNote();
  }

  Party.register('doodle_chain', {
    panel, render, title: 'Doodle Chain',
    reset: () => { stepKey = ''; chosen = null; guessSearch.clear(); ownFinder.clear(); pad.cancelLine(); },
    acting: v => ['pick', 'draw', 'guess'].includes(v.task),
    typing: v => v.task === 'guess' ? search : v.task === 'pick' && v.custom ? ownSearch : null,
    sitOutNote: (v, _name, you) => v.phase === 'play' && you
      ? ' Your steps are skipped: a chain waiting on you ends there.' : '',
    standings: v => v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""

HTML = (HTML.replace("__SKETCH_CSS__", sketch_html.css("#doodle-chain").strip("\n"))
        .replace("__SKETCH_BOARD__", sketch_html.BOARD).replace("__SKETCH_TOOLS__", sketch_html.TOOLS))
