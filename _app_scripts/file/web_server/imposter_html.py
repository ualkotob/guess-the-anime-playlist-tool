"""Imposter on the player page: your role, the grid, your clue, and the vote (shared parts in party_html)."""

HTML = r"""
<style>
  #imposter .im-role { display: flex; gap: 12px; align-items: center; margin: 12px 0 0; padding: 10px 12px;
    background: #111; border: 1px solid #2a2a2a; border-radius: 8px }
  #imposter .im-role[data-role="imposter"] { border-color: #a33; background: #2a1414 }
  #imposter .im-role-cover { position: relative; flex: none; width: 70px }
  #imposter .im-role-cover > button:first-child { display: block; width: 100%; padding: 0; border: 0; background: none;
    cursor: zoom-in }
  #imposter .im-role img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 6px;
    background: #000 }
  #imposter .im-role .pp-zoom-btn { right: 3px; top: 3px; width: 22px; height: 22px }
  #imposter .im-role .pp-zoom-btn svg { width: 12px; height: 12px }
  #imposter .im-role-title { font-size: 1.05em; font-weight: 700; line-height: 1.3; overflow-wrap: anywhere }
  #imposter .im-role-note { margin-top: 4px; color: #e66; font-size: .85em; font-weight: 700 }
  #imposter .im-role-sub { margin-top: 4px; color: #aaa; font-size: .85em; line-height: 1.4 }
  #imposter .im-role-note:empty, #imposter .im-role-sub:empty { display: none }
  #imposter .im-form { margin-top: 12px; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px }
  #imposter .im-input { width: 100%; padding: 12px; background: #222; border: 1px solid #444; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1em }
  #imposter .im-input:focus { outline: none; border-color: #3a7abf }
  #imposter .im-submit { padding: 12px 18px; background: #2a6a2a; border: none; border-radius: 8px; color: #fff;
    font: inherit; font-size: 1em; cursor: pointer }
  #imposter .im-submit:hover:not(:disabled) { background: #3a8a3a }
  #imposter .im-submit:disabled { background: #444; cursor: default }
  #imposter .im-problem { margin: 6px 0 0; color: #ff8080; font-size: .9em }
  #imposter .im-mine { margin: 6px 0 0; color: #5af; font-size: .9em }
  #imposter .im-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px }
  #imposter .im-player { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; box-sizing: border-box; width: 100%;
    padding: 10px 12px; text-align: left;
    background: #1a1a1a; border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit }
  #imposter button.im-player { cursor: pointer; transition: background .15s, border-color .15s }
  #imposter button.im-player:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #imposter button.im-player:disabled { cursor: default }
  #imposter .im-player[data-selected="true"] { background: #1a2e45; border-color: #3a7abf }
  #imposter .im-player[data-cleared="true"] { border-color: #3cc85a }
  #imposter .im-player[data-imposter="true"] { border-color: #e64040 }
  #imposter .im-word { font-size: 1.2em; font-weight: 700; overflow-wrap: anywhere }
  #imposter .im-word-muted { color: #777; font-weight: 400; font-size: .95em }
  #imposter .im-tail { margin-left: auto; display: flex; gap: 3px; flex-wrap: wrap; justify-content: flex-end; font-size: .8em }
  #imposter .im-mark { color: #5af; font-size: .85em; font-weight: 700 }
  #imposter .im-mark.im-cleared { color: #3cc85a }
  #imposter .im-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px;
    max-width: 680px; margin-inline: auto }
  @container party-content (max-width: 600px) { #imposter .im-grid { grid-template-columns: repeat(4, minmax(0, 1fr)) } }
  @container party-content (max-width: 480px) { #imposter .im-grid { grid-template-columns: repeat(3, minmax(0, 1fr)) } }
  #imposter .im-card { position: relative; padding: 0; background: #1e1e1e; border: 2px solid #333; border-radius: 6px;
    overflow: hidden; color: #ccc; font: inherit; text-align: center }
  #imposter .im-art { display: block; width: 100%; padding: 0; border: 0; background: transparent; color: inherit;
    font: inherit; text-align: center; cursor: pointer }
  #imposter .im-art:disabled { cursor: default }
  #imposter .im-art:focus-visible { outline-offset: -2px }
  #imposter .im-card img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain; background: #000 }
  #imposter .im-card span { display: block; padding: 4px 5px; font-size: .75em; font-weight: 700; line-height: 1.25;
    overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden }
  #imposter .im-card[data-secret="true"] { border-color: #3cc85a; box-shadow: 0 0 0 2px #3cc85a }
  #imposter .im-card[data-picked="true"] { border-color: #3a7abf; box-shadow: 0 0 0 2px #3a7abf }
  #imposter .im-card[data-wrong="true"] { border-color: #e64040; box-shadow: 0 0 0 2px #e64040 }
  #imposter .im-result { margin: 0 0 14px; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; font-size: 1em; line-height: 1.5 }
  #imposter .im-result strong { color: #fff }
  /* The guess button sits above the grid and stays in view below the page's clock while the grid scrolls. */
  #imposter .im-guess { position: sticky; top: 84px; z-index: 1; width: 100%; margin-bottom: 10px; padding: 12px;
    background: #2a6a2a;
    border: none; border-radius: 8px; color: #fff; font: inherit; font-weight: 700; cursor: pointer;
    box-shadow: 0 2px 10px rgba(0, 0, 0, .6); overflow-wrap: anywhere }
  #imposter .im-guess:disabled { background: #444; cursor: default }
  #imposter .im-guess[data-ready="true"] { background: #2f8a2f; animation: im-ready 1.4s ease-in-out infinite }
  @keyframes im-ready { 50% { box-shadow: 0 0 0 4px rgba(90, 220, 90, .45), 0 2px 10px rgba(0, 0, 0, .6) } }
  @media (prefers-reduced-motion: reduce) { #imposter .im-guess[data-ready="true"] { animation: none } }
  /* The anime picked for the last guess carries its own lock-in button, so it's clear the pick isn't sent yet. */
  #imposter .im-card-lock { position: absolute; left: 6px; right: 6px; bottom: 44px; padding: 8px 4px; background: #2f8a2f;
    border: 2px solid #fff; border-radius: 6px; color: #fff; font: inherit; font-size: .85em; font-weight: 700;
    line-height: 1.2; cursor: pointer; box-shadow: 0 2px 8px rgba(0, 0, 0, .7) }
  #imposter .im-card-lock small { display: block; font-size: .8em; font-weight: 400; opacity: .85 }
  #imposter .im-card-lock:disabled { background: #444; cursor: default }
  @media (min-width: 761px) {
    #question-box.party-active:has(#imposter[data-split="true"]:not([hidden])) { max-width: 1160px }
  }
  @container party-content (min-width: 800px) {
    #imposter[data-split="true"] { display: grid; grid-template-columns: minmax(0, 42%) minmax(0, 1fr);
      grid-template-rows: auto auto 1fr; grid-template-areas: "info grid" "result grid" "clues grid";
      gap: 6px 18px; align-items: start }
    #imposter[data-split="true"] .pp-head { grid-area: info; margin: 0; padding: 12px 16px }
    #imposter[data-split="true"] .im-role { margin-top: 8px; padding: 8px 10px }
    #imposter[data-split="true"] .im-role-cover { width: 56px }
    #imposter[data-split="true"] .im-result { grid-area: result; margin: 0 }
    #imposter[data-split="true"] .im-players { grid-area: clues; margin: 0 }
    #imposter[data-split="true"] .im-grid-shelf { grid-area: grid; margin: 0 }
    #imposter[data-split="true"] .im-list { gap: 4px }
    #imposter[data-split="true"] .im-player { padding: 6px 8px; gap: 4px 7px }
    #imposter[data-split="true"] .im-word { font-size: 1.05em }
    #imposter[data-split="true"] .im-grid { max-width: 480px; gap: 6px }
    #imposter[data-split="true"] .im-guess { display: block; max-width: 480px; margin-inline: auto }
  }
</style>
<section id="imposter" class="party-panel" hidden aria-label="Imposter">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Imposter</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="im-role" hidden><div class="im-role-cover" hidden><button type="button"><img alt=""></button></div>
      <div><div class="im-role-title"></div>
      <div class="im-role-note"></div><div class="im-role-sub"></div></div></div>
    <form class="im-form" hidden>
      <input class="im-input" maxlength="24" placeholder="One word" aria-label="Your clue" autocomplete="off"
             autocapitalize="none" spellcheck="false">
      <button type="submit" class="im-submit">Submit</button>
    </form>
    <p class="im-problem" hidden></p>
    <p class="im-mine" hidden></p>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol>
      <li>Everyone sees a grid of <strong>15 anime</strong> that share a theme.</li>
      <li>You're shown the <strong>secret anime</strong>, unless you're the <strong>Imposter</strong>. Keep it to yourself!</li>
      <li>Everyone writes a <strong>one-word clue</strong> for it. The Imposter has to bluff.</li>
      <li>Then <strong>vote</strong> for who you think the Imposter is. A caught Imposter gets one guess at the anime.</li>
      <li class="im-tie-rule"></li>
    </ol>
    <h4>Scoring</h4>
    <ul class="im-scoring"></ul>
  </div>
  <div class="im-result" hidden></div>
  <section class="pp-shelf im-players" hidden><h3>Clues</h3><ul class="im-list"></ul></section>
  <section class="pp-shelf im-grid-shelf" hidden><h3>The grid</h3>
    <button type="button" class="im-guess" hidden>Lock in</button><div class="im-grid"></div></section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('imposter');
  const { chip, setText } = Party;
  const form = panel.querySelector('.im-form');
  const input = panel.querySelector('.im-input');
  const submit = panel.querySelector('.im-submit');
  const problem = panel.querySelector('.im-problem');
  const mine = panel.querySelector('.im-mine');
  const role = panel.querySelector('.im-role');
  const result = panel.querySelector('.im-result');
  const playersShelf = panel.querySelector('.im-players');
  const gridShelf = panel.querySelector('.im-grid-shelf');
  const guessButton = panel.querySelector('.im-guess');
  let view = null;
  let picked = null;      // the card a caught imposter is about to guess

  const words = text => String(text).toLowerCase().split(/[^0-9a-z]+/).filter(Boolean);
  const secretCard = () => (view.grid || []).find(card => card.id === view.secret);
  // The same rules the game checks: one word, and (for those who know it) nothing from the title.
  function clueProblem(text) {
    const clue = text.trim();
    if (!clue) return '';
    if (/\s/.test(clue)) return 'One word only.';
    if (clue.length > 24) return 'Keep it under 24 letters.';
    const secret = view.role === 'innocent' ? secretCard() : null;
    if (secret) {
      const title = new Set(words(secret.title).filter(word => word.length > 2));
      if (words(clue).some(word => title.has(word))) return 'No words from the title.';
    }
    return '';
  }
  function updateSubmit() {
    const issue = clueProblem(input.value);
    problem.hidden = !issue;
    setText(problem, issue);
    submit.disabled = !socket.connected || !view?.can_clue || !input.value.trim() || Boolean(issue);
  }
  input.addEventListener('input', updateSubmit);
  let sentClue = null;            // the box empties once the game has it, so a turned-down clue stays to fix
  form.onsubmit = event => {
    event.preventDefault();
    if (submit.disabled) return;
    sentClue = input.value.trim();
    Party.send({ clue: sentClue });
  };
  const lockIn = () => { if (picked && view.can_guess) Party.send({ card: picked }); };
  guessButton.onclick = lockIn;

  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  function renderScoring(scoring) {
    const list = panel.querySelector('.im-scoring');
    const key = JSON.stringify(scoring);
    if (!scoring || list.dataset.key === key) return;
    list.dataset.key = key;
    const item = (lead, text) => {
      const li = document.createElement('li');
      li.append(Object.assign(document.createElement('strong'), { textContent: lead }), ' ', text);
      return li;
    };
    list.replaceChildren(
      item('Vote for the Imposter:', '+' + pointsText(scoring.found) + '.'),
      item('Catch them:', '+' + pointsText(scoring.caught) + ' for every innocent, unless they guess the anime.'),
      item('Imposter:', '+' + pointsText(scoring.escaped) + ' for getting away, +' + pointsText(scoring.unseen)
        + ' with no votes, +' + pointsText(scoring.guessed) + ' for a right last guess.'));
  }

  function renderRole() {
    const card = secretCard();
    role.hidden = !view.role || ['recap', 'finished'].includes(view.phase);
    if (role.hidden) return;
    role.dataset.role = view.role;
    const cover = role.querySelector('.im-role-cover');
    const image = cover.querySelector('img');
    if (view.role === 'innocent' && card) {
      cover.hidden = false;
      if (cover.dataset.card !== String(card.id)) {
        // The secret anime's cover enlarges on a tap, as the grid's covers do.
        cover.dataset.card = card.id;
        image.src = card.cover;
        image.alt = card.title;
        const open = cover.querySelector('button');
        open.setAttribute('aria-label', 'Enlarge ' + card.title);
        open.onclick = () => Party.preview(card);
        cover.querySelector('.pp-zoom-btn')?.remove();
        cover.append(Party.zoomButton(card));
      }
      setText(role.querySelector('.im-role-title'), card.title);
      setText(role.querySelector('.im-role-note'), ['clue', 'reveal', 'vote'].includes(view.phase)
        ? 'The secret anime: don’t tell anyone what you got!' : '');
      setText(role.querySelector('.im-role-sub'), view.phase === 'clue'
        ? 'Give a one-word clue that shows you know it, without giving it away.' : '');
    } else {
      cover.hidden = true;
      setText(role.querySelector('.im-role-title'), 'You’re the Imposter!');
      setText(role.querySelector('.im-role-note'), ['clue', 'reveal', 'vote'].includes(view.phase) ? 'Don’t tell anyone.' : '');
      setText(role.querySelector('.im-role-sub'), view.phase === 'clue'
        ? 'You don’t know the anime. Blend in with a clue that fits the theme: ' + (view.theme || '') + '.' : '');
    }
  }

  function renderPlayers() {
    const list = panel.querySelector('.im-list');
    const shown = ['reveal', 'vote', 'verdict', 'guess', 'guess_build', 'guess_reveal', 'answer'].includes(view.phase);
    playersShelf.hidden = !shown || !view.players.length;
    if (playersShelf.hidden) return;
    setText(playersShelf.querySelector('h3'), view.phase === 'vote' ? 'Tap who you think the Imposter is' : 'Clues');
    const key = JSON.stringify([view.phase, view.players, view.own_vote, view.votes, view.imposter, view.cleared, view.colors,
      view.can_vote, socket.connected]);
    if (list.dataset.key === key) return;
    list.dataset.key = key;
    const byVoter = new Map();
    for (const vote of view.votes || []) {
      const names = byVoter.get(vote.suspect) || [];
      names.push(vote.voter);
      byVoter.set(vote.suspect, names);
    }
    list.replaceChildren(...view.players.map(player => {
      const li = document.createElement('li');
      const you = player.name === playerName;
      const row = document.createElement(view.can_vote && !you ? 'button' : 'div');
      row.className = 'im-player';
      if (row.tagName === 'BUTTON') {
        row.type = 'button';
        row.disabled = !socket.connected;
        row.onclick = () => { if (view.own_vote !== player.name) Party.send({ seat: player.seat }); };
      }
      row.dataset.selected = view.own_vote === player.name;
      row.dataset.imposter = Boolean(view.imposter) && view.imposter === player.name;
      const cleared = (view.cleared || []).includes(player.name);
      row.dataset.cleared = cleared;
      const word = document.createElement('span');
      word.className = player.clue ? 'im-word' : 'im-word im-word-muted';
      word.textContent = player.clue || (player.clued ? '…' : 'no clue');
      const tail = document.createElement('span');
      tail.className = 'im-tail';
      const voters = byVoter.get(player.name) || [];
      if (voters.length) tail.append(...voters.map(name => chip(name)));
      else if (view.own_vote === player.name) tail.append(Object.assign(document.createElement('span'),
        { className: 'im-mark', textContent: 'Your vote' }));
      else if (view.phase === 'vote' && player.voted) tail.append(Object.assign(document.createElement('span'),
        { className: 'im-mark', textContent: 'voted' }));
      if (cleared) tail.append(Object.assign(document.createElement('span'),
        { className: 'im-mark im-cleared', textContent: 'Innocent' }));
      row.append(chip(player.name), word, tail);
      li.append(row);
      return li;
    }));
  }

  function renderGrid() {
    const grid = panel.querySelector('.im-grid');
    gridShelf.hidden = !(view.grid || []).length || ['recap', 'finished'].includes(view.phase);
    panel.dataset.split = !gridShelf.hidden;
    guessButton.hidden = !view.can_guess;
    // The last guess puts the grid first; otherwise the clues come first.
    if (view.can_guess && playersShelf.previousElementSibling !== gridShelf) playersShelf.before(gridShelf);
    else if (!view.can_guess && gridShelf.previousElementSibling !== playersShelf) playersShelf.after(gridShelf);
    if (gridShelf.hidden) return;
    setText(gridShelf.querySelector('h3'), view.can_guess ? 'Tap an anime, then lock it in' : 'The grid · ' + (view.theme || ''));
    if (!view.can_guess) picked = null;
    guessButton.disabled = !picked || !socket.connected;
    const pickedCard = picked && view.grid.find(card => card.id === picked);
    setText(guessButton, pickedCard ? 'Lock in: ' + pickedCard.title : 'Tap an anime below to pick it');
    guessButton.dataset.ready = !guessButton.disabled;
    const disabled = view.can_guess && !socket.connected;
    const key = JSON.stringify([view.grid, view.secret, view.guess, view.can_guess, picked, view.phase === 'answer']);
    if (grid.dataset.key === key) {
      grid.querySelectorAll('.im-art, .im-card-lock').forEach(button => { button.disabled = disabled; });
      return;
    }
    grid.dataset.key = key;
    grid.replaceChildren(...view.grid.map(card => {
      const box = document.createElement('article');
      box.className = 'im-card';
      const art = document.createElement('button');
      art.type = 'button';
      art.className = 'im-art';
      art.disabled = disabled;
      art.setAttribute('aria-label', (view.can_guess ? 'Select ' : 'View ') + card.title);
      if (view.can_guess) {
        art.setAttribute('aria-pressed', card.id === picked);
        art.onclick = () => { picked = card.id; renderGrid(); };
      } else {
        art.onclick = () => Party.preview(card);
      }
      box.dataset.secret = card.id === view.secret;
      box.dataset.picked = card.id === picked || (view.phase === 'guess_reveal' && card.id === view.guess);
      box.dataset.wrong = view.phase === 'answer' && Boolean(view.guess) && card.id === view.guess && card.id !== view.secret;
      const image = document.createElement('img');
      image.src = card.cover;
      image.alt = card.title;
      image.loading = 'lazy';
      const name = document.createElement('span');
      name.textContent = card.title;
      art.append(image, name);
      box.append(art, Party.zoomButton(card));
      if (view.can_guess && card.id === picked) {
        const lock = document.createElement('button');
        lock.type = 'button';
        lock.className = 'im-card-lock';
        lock.disabled = disabled;
        lock.append('Lock in', Object.assign(document.createElement('small'), { textContent: 'Not sent yet' }));
        lock.setAttribute('aria-label', 'Lock in ' + card.title);
        lock.onclick = lockIn;
        box.append(lock);
      }
      return box;
    }));
  }

  function renderResult() {
    const accused = view.accused, imposter = view.imposter;
    let parts = null;
    if (view.phase === 'verdict' && view.verdict_stage === 'accuse') {
      parts = accused ? [chip(accused), ' is…'] : ['The vote is tied. Nobody is accused.'];
      if (view.accused_tied) parts.push(' Tied for the most votes.');
    } else if (view.phase === 'verdict' && view.verdict_stage === 'escape') {
      parts = ['Every tied suspect was innocent. ', chip(imposter), ' was the Imposter and got away.'];
    } else if (view.phase === 'verdict' && view.verdict_stage === 'verdict' || view.phase === 'guess') {
      if (accused) {
        parts = [chip(accused), view.caught ? ' is the Imposter!' : ' is innocent.'];
        if (!view.caught && imposter) parts.push(' The Imposter was ', chip(imposter), '.');
        if (view.accused_tied) parts.push(' They were tied for the most votes.');
      } else {
        parts = ['Nobody was accused. The Imposter was ', chip(imposter), '.'];
      }
      if (view.phase === 'guess' && !view.can_guess) parts.push(' They get one last guess at the anime…');
    } else if (view.phase === 'guess_build') {
      parts = [chip(imposter), ' has locked in a guess…'];
    } else if (view.phase === 'guess_reveal') {
      const card = view.grid.find(card => card.id === view.guess);
      parts = [chip(imposter), ' picked ', Object.assign(document.createElement('strong'), { textContent: card?.title || '' }), '.'];
    } else if (view.phase === 'answer') {
      const card = secretCard();
      const outcome = { guessed: [' guessed it, and wins the round anyway!'], caught: [view.guess ? ' was caught and guessed wrong.' : ' was caught and did not submit a guess.'],
        escaped: [' got away with it.'], unseen: [' got away without a single vote!'] }[view.outcome] || [''];
      parts = [chip(imposter), ...outcome, ' The anime was ', Object.assign(document.createElement('strong'),
        { textContent: card ? card.title : '' }), '.'];
      if ((view.awards || []).length) {
        parts.push(document.createElement('br'), ...view.awards.map(award => chip(award.name, award.name + ' +' + award.points)));
      }
    }
    result.hidden = !parts;
    if (parts) {
      const key = JSON.stringify([view.phase, view.verdict_stage, accused, imposter, view.accused_tied, view.guess, view.outcome, view.awards, view.colors, view.can_guess]);
      if (result.dataset.key !== key) {
        result.dataset.key = key;
        result.replaceChildren(...parts);
      }
    }
  }

  function render(snapshot, fresh) {
    view = snapshot;
    if (fresh) sentClue = null;
    if (fresh && view.phase === 'clue') input.value = '';
    if (sentClue !== null && view.own_clue === sentClue) {
      if (input.value.trim() === sentClue) input.value = '';
      sentClue = null;
    }
    renderScoring(view.scoring);
    setText(panel.querySelector('.im-tie-rule'), view.tie_accuses_imposter !== false
      ? 'Tied players are revealed in random order until the Imposter is found or all are cleared.' : 'A tie for the most votes accuses nobody.');
    const titles = { lobby: 'Get ready', waiting: 'Next round', clue: view.role === 'imposter' ? 'Bluff a clue' : 'Give a clue',
      reveal: 'The clues', vote: 'Who is the Imposter?', verdict: 'The vote', guess: 'Last chance',
      guess_build: 'The Imposter’s guess', guess_reveal: 'The Imposter’s guess', answer: 'The answer', recap: 'Round scores', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Imposter');
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const total = (view.players || []).length;
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || view.status || 'The next round starts soon.',
      clue: (view.role ? 'One word. ' : 'You’ll be dealt in next round. ')
        + view.clued + '/' + total + ' clues in.',
      reveal: 'Here come the clues…',
      vote: 'Talk it over, then vote. Tap someone else to change your vote until time’s up. ' + view.voted + '/' + total + ' voted.',
      verdict: '', answer: '', recap: 'Round ' + view.round, finished: '',
      guess: view.can_guess ? 'You were caught, but you get one last guess! Tap the anime you think it was, then lock it in. '
        + 'Right, and you score +' + pointsText(view.scoring.guessed) + '.' : '',
    }[view.phase] || '';
    setText(panel.querySelector('.pp-info'), info);
    renderRole();
    form.hidden = !view.can_clue;
    mine.hidden = !view.own_clue || view.phase !== 'clue';
    setText(mine, view.own_clue ? 'Your clue: ' + view.own_clue + ' · send a new word to change it until time’s up.' : '');
    if (view.can_clue) updateSubmit();
    else problem.hidden = true;
    renderResult();
    renderPlayers();
    renderGrid();
  }

  Party.register('imposter', {
    panel, render, title: 'Imposter',
    reset: () => { picked = null; },
    acting: v => (v.can_clue && !v.own_clue) || (v.can_vote && !v.own_vote) || v.can_guess,
    typing: v => v.can_clue && !v.own_clue ? input : null,
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
