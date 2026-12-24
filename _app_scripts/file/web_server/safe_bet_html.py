"""Safe Bet on the player page: the namer's choice of category and their search, everyone else's secret bet,
the anime named so far, and the reveal (shared parts in party_html).

Only the namer searches, from the countdown to the end of the naming (answers count from GO): their searches go
to the game's own search (category words can't find anything alone), and each one also shows on the TV, so the
box sends what's typed even when it's short or empty."""

from _app_scripts.queue_round.safe_bet_game import MOST_BET


HTML = r"""
<style>
  #safe-bet .sb-category { margin: 12px 0 0; padding: 12px 14px; background: #111; border: 1px solid #2a2a2a;
    border-radius: 8px; font-size: 1.2em; font-weight: 800; line-height: 1.3; overflow-wrap: break-word }
  #safe-bet .sb-category small { display: block; margin-bottom: 2px; color: #999; font-size: .62em; font-weight: 700;
    letter-spacing: .06em; text-transform: uppercase }
  #safe-bet .sb-offers { display: grid; gap: 8px; margin-top: 12px }
  #safe-bet .sb-offer { width: 100%; padding: 12px; background: #1a1a1a; border: 2px solid #2a2a2a; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1.05em; font-weight: 700; text-align: left; cursor: pointer;
    transition: background .15s, border-color .15s }
  #safe-bet .sb-offer small { display: block; color: #999; font-size: .72em; font-weight: 700; letter-spacing: .06em;
    text-transform: uppercase }
  #safe-bet .sb-offer:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #safe-bet .sb-offer:disabled { cursor: default; opacity: .55 }
  #safe-bet .sb-bet { margin-top: 12px; display: grid; gap: 10px; justify-items: center }
  #safe-bet .sb-stepper { display: flex; align-items: center; gap: 10px }
  #safe-bet .sb-step { width: 52px; height: 52px; background: #222; border: 1px solid #444; border-radius: 8px; color: #fff;
    font: inherit; font-size: 1.6em; font-weight: 700; cursor: pointer }
  #safe-bet .sb-step:disabled { opacity: .45; cursor: default }
  #safe-bet .sb-number { width: 3.2em; padding: 8px 4px; background: #111; border: 2px solid #444; border-radius: 8px;
    color: #fff; font: inherit; font-size: 2em; font-weight: 800; text-align: center }
  #safe-bet .sb-number:focus { outline: none; border-color: #3a7abf }
  #safe-bet .sb-lock { min-width: 12em; padding: 12px 16px; background: #3a7abf; border: 0; border-radius: 8px; color: #fff;
    font: inherit; font-weight: 800; cursor: pointer }
  #safe-bet .sb-lock:disabled { opacity: .5; cursor: default }
  #safe-bet .sb-note { margin: 10px 0 0; padding: 10px 12px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px;
    line-height: 1.45 }
  #safe-bet .sb-countdown { margin: 12px 0 0; text-align: center }
  #safe-bet .sb-countdown small { display: block; color: #999; font-size: .78em; font-weight: 700; letter-spacing: .06em;
    text-transform: uppercase }
  #safe-bet .sb-countdown strong { display: block; font-size: 4em; font-weight: 900; line-height: 1.1 }
  #safe-bet .sb-countdown.sb-go strong { color: #ffc428 }
  #safe-bet .sb-count { margin: 12px 0 0; display: flex; align-items: baseline; gap: 8px }
  #safe-bet .sb-count strong { font-size: 2.2em; line-height: 1 }
  #safe-bet .sb-count span { color: #aaa }
  #safe-bet .sb-count[data-success="true"] strong, #safe-bet .sb-count[data-success="true"] span { color: #ffc428 }
  #safe-bet .sb-name { margin-top: 12px }
  #safe-bet .sb-label { margin: 0 0 6px; color: #bbb; font-size: .9em }
  #safe-bet .sb-input { width: 100%; box-sizing: border-box; padding: 12px; background: #222; border: 1px solid #444;
    border-radius: 8px; color: #fff; font: inherit; font-size: 1em }
  #safe-bet .sb-input:focus { outline: none; border-color: #3a7abf }
  #safe-bet .sb-results { display: grid; gap: 6px; margin-top: 8px }
  #safe-bet .sb-result { display: flex; gap: 10px; align-items: center; width: 100%; padding: 6px; background: #1a1a1a;
    border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit; text-align: left; cursor: pointer }
  #safe-bet .sb-result:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #safe-bet .sb-result:disabled { cursor: default; opacity: .5 }
  #safe-bet .sb-result img { flex: none; width: 40px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #safe-bet .sb-result div { min-width: 0; line-height: 1.25 }
  #safe-bet .sb-result strong { display: block; font-size: .92em; overflow-wrap: break-word }
  #safe-bet .sb-result small { display: block; color: #999; font-size: .78em; overflow-wrap: break-word }
  #safe-bet .sb-result em { display: block; color: #f6b26b; font-size: .78em; font-style: normal; font-weight: 700 }
  #safe-bet .sb-search-hint { margin: 6px 0 0; color: #888; font-size: .85em }
  #safe-bet .sb-answers { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 4px }
  #safe-bet .sb-answers li { padding: 5px 10px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px;
    font-size: .92em; overflow-wrap: anywhere }
  #safe-bet .sb-answers li strong { color: #6fdc86; margin-right: 8px }
  #safe-bet .sb-answers li.sb-miss strong { color: #e66 }
  #safe-bet .sb-reveal { margin: 12px 0 0; padding: 10px 12px; background: #111; border: 2px solid #ffc428;
    border-radius: 10px; line-height: 1.45 }
  #safe-bet .sb-reveal p { margin: 0 0 8px }
  #safe-bet .sb-bets { list-style: none; margin: 0 0 8px; padding: 0; display: grid; gap: 4px }
  #safe-bet .sb-bets li { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 8px; min-width: 0 }
  #safe-bet .sb-bets .pp-chip { margin: 0; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
  #safe-bet .sb-bets .sb-bet-detail { flex: 1 0 auto; display: flex; justify-content: space-between; gap: 8px;
    white-space: nowrap }
  #safe-bet .sb-bets .sb-won { color: #ffc428; font-weight: 800 }
  #safe-bet .sb-examples { color: #aaa; font-size: .9em }
</style>
<section id="safe-bet" class="party-panel" hidden aria-label="Safe Bet">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Safe Bet</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="sb-reveal" hidden></div>
    <div class="sb-category" hidden></div>
    <div class="sb-offers" hidden></div>
    <div class="sb-bet" hidden>
      <div class="sb-stepper">
        <button type="button" class="sb-step sb-down" aria-label="One fewer">−</button>
        <input class="sb-number" type="text" inputmode="numeric" pattern="[0-9]*" maxlength="2" value="0"
               aria-label="Your bet: how many they'll name" autocomplete="off">
        <button type="button" class="sb-step sb-up" aria-label="One more">+</button>
      </div>
      <button type="button" class="sb-lock">Lock in my bet</button>
    </div>
    <p class="sb-note" hidden></p>
    <div class="sb-countdown" hidden aria-live="polite"><small></small><strong></strong></div>
    <div class="sb-count" hidden><strong></strong><span></span></div>
    <div class="sb-name" hidden>
      <p class="sb-label">Search for an anime that fits, then tap it. One that doesn't fit ends your turn.</p>
      <input class="sb-input sb-search" type="search" maxlength="80" placeholder="Search for an anime…"
             aria-label="Search for an anime" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="search">
      <div class="sb-results"></div>
      <p class="sb-search-hint" hidden></p>
    </div>
    <ul class="sb-answers" hidden aria-label="Anime named"></ul>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="sb-rules"></ol>
    <h4>Scoring</h4>
    <ul class="sb-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const MOST_BET = __MOST_BET__;
  const KINDS = { theme: 'Tags and genres', data: 'Facts and figures', year: 'Release dates', letter: 'Title letters', studio: 'Studio', artist: 'Theme songs' };
  const panel = document.getElementById('safe-bet');
  const { chip, setText } = Party;
  const categoryBox = panel.querySelector('.sb-category');
  const offersBox = panel.querySelector('.sb-offers');
  const betBox = panel.querySelector('.sb-bet');
  const numberInput = panel.querySelector('.sb-number');
  const downButton = panel.querySelector('.sb-down');
  const upButton = panel.querySelector('.sb-up');
  const lockButton = panel.querySelector('.sb-lock');
  const note = panel.querySelector('.sb-note');
  const countBox = panel.querySelector('.sb-count');
  const countdownBox = panel.querySelector('.sb-countdown');
  const nameLabel = panel.querySelector('.sb-label');
  const nameBox = panel.querySelector('.sb-name');
  const search = panel.querySelector('.sb-search');
  const resultsBox = panel.querySelector('.sb-results');
  const searchHint = panel.querySelector('.sb-search-hint');
  const answersBox = panel.querySelector('.sb-answers');
  const revealBox = panel.querySelector('.sb-reveal');
  let view = null;
  let turnKey = '';
  let goUntil = 0;                // GO shows for a moment as the naming starts
  let previousPhase = '';

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const small = text => Object.assign(document.createElement('small'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');

  // ── the bet ──
  const betNumber = () => {
    const value = parseInt(numberInput.value, 10);
    return Number.isFinite(value) ? Math.max(0, Math.min(MOST_BET, value)) : null;
  };
  function setBet(value) {
    numberInput.value = String(Math.max(0, Math.min(MOST_BET, value)));
    renderBetButtons();
  }
  downButton.onclick = () => setBet((betNumber() ?? 1) - 1);
  upButton.onclick = () => setBet((betNumber() ?? -1) + 1);
  numberInput.addEventListener('input', () => {
    numberInput.value = numberInput.value.replace(/\D/g, '').slice(0, 2);
    renderBetButtons();
  });
  numberInput.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); if (!event.repeat) lock(); }
  });
  numberInput.addEventListener('focus', () => numberInput.select());     // typing a bet replaces the number
  function lock() {
    const value = betNumber();
    if (!view?.can_bet || value === null || !socket.connected) return;
    numberInput.blur();
    Party.send({ choice: String(value) });
  }
  lockButton.onclick = lock;
  function renderBetButtons() {
    const value = betNumber();
    const live = Boolean(view?.can_bet && socket.connected);
    downButton.disabled = !live || value === null || value <= 0;
    upButton.disabled = !live || (value !== null && value >= MOST_BET);
    numberInput.disabled = !live;
    const own = view?.own_bet ?? null;
    lockButton.disabled = !live || value === null || value === own;
    setText(lockButton, own === null ? (value === null ? 'Lock in my bet' : 'Lock in ' + value)
      : value === null ? 'Change my bet' : value === own ? 'Locked in: ' + own : 'Change to ' + value);
  }

  // ── the namer's search: every search shows on the TV, so even short or empty ones go ──
  let lastAnswer = -Infinity;
  const animeSearch = Party.animeSearch(search, resultsBox, { mode: 'safe_bet',
    allowed: () => Boolean(view?.can_search), render: renderResults, delay: 160, minimum: 0 });

  function name(result) {
    const now = performance.now();
    if (!view?.can_name || result.named || result.unknown || now - lastAnswer < 600) return;
    lastAnswer = now;
    setTimeout(renderResults, 600);
    Party.send({ card: result.id });
    animeSearch.clear();            // a clean box, ready for the next answer
    Party.focusTyping();
  }
  function renderResults() {
    const naming = Boolean(view?.can_name);
    const waiting = performance.now() - lastAnswer < 600;
    resultsBox.replaceChildren(...animeSearch.results.map(result => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'sb-result';
      button.dataset.resultId = result.id;
      const text = document.createElement('div');
      const details = [result.year || '', result.kind || ''].filter(Boolean).join(' · ');
      text.append(bold(result.title));
      const extra = [result.alt, details].filter(Boolean).join(' · ');
      if (extra) text.append(small(extra));
      if (result.named) text.append(Object.assign(document.createElement('em'), { textContent: 'Already named' }));
      else if (result.unknown) text.append(Object.assign(document.createElement('em'), { textContent: 'Can’t be checked: try another' }));
      button.append(Object.assign(document.createElement('img'), { src: result.cover, alt: '', loading: 'lazy' }), text);
      button.disabled = !socket.connected || !naming || waiting || result.named || result.unknown;
      button.onclick = () => name(result);
      return button;
    }));
    const query = search.value.trim();
    searchHint.hidden = !(animeSearch.pending || (query && animeSearch.resultsFor === query && !animeSearch.results.length));
    setText(searchHint, animeSearch.pending ? 'Searching…' : view?.category?.specific_search
      ? 'Enter a more specific title or known alias.' : query.replace(/[^0-9a-z]/gi, '').length < 3
      ? 'Keep typing.' : 'Nothing found. The category’s own words don’t find anime on their own: add a word from the title.');
    animeSearch.mark();
  }

  // ── rendering ──
  function renderOffers() {
    const picking = Boolean(view.can_pick);
    offersBox.hidden = !picking;
    Party.reroll(offersBox, 'Three new categories. These three won’t come back.');
    if (!picking) return;
    const key = JSON.stringify([view.turn, view.role_revision, view.offers]);
    if (offersBox.dataset.key !== key) {
      offersBox.dataset.key = key;
      offersBox.replaceChildren(...view.offers.map((offer, index) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'sb-offer';
        button.append(small(KINDS[offer.kind] || ''), offer.text);
        button.onclick = () => { if (view.can_pick) Party.send({ choice: String(index) }); };
        return button;
      }));
    }
    offersBox.querySelectorAll('button').forEach(button => { button.disabled = !socket.connected; });
  }

  function renderCategory() {
    const category = ['bet', 'ready', 'run', 'success', 'result', 'recap'].includes(view.phase) ? view.category : null;
    categoryBox.hidden = !category;
    if (!category) return;
    const key = JSON.stringify(category);
    if (categoryBox.dataset.key === key) return;
    categoryBox.dataset.key = key;
    categoryBox.replaceChildren(small('The category'), category.text);
  }

  function renderBet(fresh) {
    betBox.hidden = !view.can_bet;
    if (fresh && view.can_bet) setBet(view.own_bet ?? 0);
    renderBetButtons();
  }

  function renderNote() {
    let text = '';
    if (view.phase === 'bet' && view.role === 'namer') {
      text = 'Think of anime that fit while they bet. When the bets are in, a 3, 2, 1 countdown starts the naming.';
    } else if (view.phase === 'bet' && view.can_bet && view.own_bet !== null) {
      text = 'Your bet: ' + view.own_bet + '. To change it, pick another number and tap Change, until betting ends. '
        + 'It stays secret until the end of the turn.';
    } else if (['bet', 'ready', 'run'].includes(view.phase) && view.role === 'bettor' && view.own_bet !== null) {
      text = 'Your bet: ' + view.own_bet + '. It stays secret until the end of the turn.';
    } else if (view.phase === 'bet' && view.role === 'bettor' && !view.can_bet) {
      text = 'Bets are closing.';
    } else if (['bet', 'ready', 'run'].includes(view.phase) && view.role === null && view.namer) {
      text = 'You’re in from the next turn.';
    }
    note.hidden = !text;
    setText(note, text);
  }

  // The countdown to the naming (3, 2, 1, from the game's clock), then GO for a moment.
  function renderCountdown() {
    const counting = view?.phase === 'ready';
    if (goUntil && performance.now() >= goUntil) goUntil = 0;
    const go = !counting && view?.phase === 'run' && !view.count && goUntil > 0;
    countdownBox.hidden = !(counting || go);
    if (countdownBox.hidden) return;
    countdownBox.classList.toggle('sb-go', go);
    setText(countdownBox.querySelector('small'), go ? 'The clock is running' : 'The clock starts in');
    setText(countdownBox.querySelector('strong'), go ? 'GO!' : String(Math.max(1, Party.secondsLeft() ?? 1)));
  }
  setInterval(() => { if (view && (view.phase === 'ready' || goUntil)) renderCountdown(); }, 100);

  function renderCount() {
    const shown = ['run', 'success', 'result'].includes(view.phase);
    countBox.hidden = !shown;
    if (!shown) return;
    countBox.dataset.success = view.phase === 'success';
    setText(countBox.querySelector('strong'), String(view.count));
    setText(countBox.querySelector('span'), view.phase === 'success' ? 'anime named · every bet beaten!' : 'anime named');
  }

  function renderName(fresh) {
    nameBox.hidden = !view.can_search;
    if (!view.can_search) return;
    search.disabled = !socket.connected;
    const specific = view.category?.specific_search;
    setText(nameLabel, view.can_name ? (specific
      ? 'Type a specific English or Japanese title or known alias. One wrong anime ends your turn.'
      : 'Search for an anime that fits, then tap it. One that doesn’t fit ends your turn.')
      : 'Type your first search now. You can submit an anime from GO.');
    renderResults();
  }

  function renderAnswers() {
    const shown = ['run', 'success', 'result'].includes(view.phase) && (view.answers.length || view.mistake);
    answersBox.hidden = !shown;
    if (!shown) return;
    const key = JSON.stringify([view.answers, view.mistake]);
    if (answersBox.dataset.key === key) return;
    answersBox.dataset.key = key;
    const items = view.answers.map((answer, index) => {
      const li = document.createElement('li');
      li.append(bold(String(index + 1)), answer.title);
      return li;
    }).reverse();
    if (view.mistake) {
      const li = document.createElement('li');
      li.className = 'sb-miss';
      li.append(bold('✗'), view.mistake.title + ' (doesn’t fit)');
      items.unshift(li);
    }
    answersBox.replaceChildren(...items);
  }

  function renderReveal() {
    const shown = ['result', 'recap'].includes(view.phase) || (view.phase === 'finished' && view.ending);
    revealBox.hidden = !shown;
    if (!shown) return;
    const key = JSON.stringify([view.turn, view.bettors, view.namer_points, view.count, view.ending, view.examples, view.colors]);
    if (revealBox.dataset.key === key) return;
    revealBox.dataset.key = key;
    const endings = { mistake: 'An answer didn’t fit.', time: 'Time ran out.',
      beat: 'That beat every bet, so the turn ended there.', left: 'The namer left.' };
    const top = document.createElement('p');
    top.append(chip(view.namer || 'The namer'), ' named ', bold(view.count + ' anime'), '. ' + (endings[view.ending] || ''));
    const list = document.createElement('ul');
    list.className = 'sb-bets';
    const row = (name, label, points) => {        // a long name puts the bet on a line of its own
      const li = document.createElement('li');
      const detail = Object.assign(document.createElement('span'), { className: 'sb-bet-detail' });
      detail.append(Object.assign(document.createElement('span'), { textContent: label }),
        Object.assign(document.createElement('span'), { className: points ? 'sb-won' : '', textContent: points ? '+' + points : '' }));
      const nameChip = chip(name);
      nameChip.title = name;
      li.append(nameChip, detail);
      return li;
    };
    const bets = view.bettors.filter(bettor => bettor.bet !== null);
    const beaten = bets.filter(bettor => bettor.bet < view.count).length;
    list.append(row(view.namer || 'The namer', 'beat ' + beaten + ' of ' + bets.length + ' bets', view.namer_points));
    [...view.bettors].sort((a, b) => (a.bet ?? 1000) - (b.bet ?? 1000)).forEach(bettor => {
      const off = bettor.bet === null ? 0 : Math.abs(bettor.bet - view.count);
      const note = view.scoring.not_over ? (bettor.bet > view.count ? ' (over)' : '') : off ? ' (' + off + ' off)' : '';
      const label = bettor.bet === null ? 'no bet' : 'bet ' + bettor.bet + note;
      list.append(row(bettor.name, label, bettor.points));
    });
    const parts = [top, list];
    if (view.known !== null && view.known !== undefined) {
      const examples = document.createElement('p');
      examples.className = 'sb-examples';
      const names = (view.examples || []).slice(0, 4).map(example => example.title);
      examples.textContent = view.known + ' well-known anime fit' + (names.length ? '. Some not named: ' + names.join(', ') + '.' : '.');
      parts.push(examples);
    }
    revealBox.replaceChildren(...parts);
  }

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.answer_seconds, view.reroll]);
    const rules = panel.querySelector('.sb-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    const item = (...parts) => {
      const li = document.createElement('li');
      li.append(...parts);
      return li;
    };
    const scoring = view.scoring;
    rules.replaceChildren(
      item('Each round, one player is the ', bold('namer'), ': they secretly pick a category from three, then name as many anime as they can that fit it.'),
      ...(view.reroll ? [item('Once a round, the namer can ', bold('re-roll'), ' for three new categories. The old ones don’t come back.')] : []),
      item('Everyone else ', bold('bets'), ' how many they’ll name. Bets stay secret until the end of the turn, and you can change yours until betting ends.'),
      item('The namer searches for each anime. A franchise counts once. Dates, title letters, types and low scores check the selected anime; other categories can match any season or spin-off. Category words alone cannot find answers.'),
      item('Dates use the ', bold('first airing or release'), '. For title letters, either the English or Japanese title counts. The search requires a specific title or known alias.'),
      item('After a ', bold('3, 2, 1'), ' countdown, the namer has ', bold(view.answer_seconds + ' seconds'), ' for each answer: every right one starts the clock again. The ', bold('first wrong answer'), ' ends the turn, and so does the clock running out, or ', bold('naming more than every bet'), '.'),
      item('The namer changes every round, round the table. Join any time before betting closes.'));
    panel.querySelector('.sb-scoring').replaceChildren(
      scoring.not_over
        ? item(bold('Closest bet without going over:'), ' +' + pointsText(scoring.closest) + ' (ties all score), +' + pointsText(scoring.exact) + ' more if it’s exact. A bet over the count scores nothing.')
        : item(bold('Closest bet, over or under:'), ' +' + pointsText(scoring.closest) + ' (ties all score), +' + pointsText(scoring.exact) + ' more if it’s exact.'),
      item(bold('Namer:'), ' Points depend on the share of submitted bets they exceed.'),
      item(scoring.share_tiers + ' points.'),
      item(bold('Beat every bet:'), ' +' + pointsText(scoring.perfect) + ' extra ('
        + pointsText(4 * scoring.beat + scoring.perfect) + ' total).'));
  }

  function infoText() {
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const namer = view.namer || 'The namer';
    const bets = view.bets_in + '/' + view.betting + ' bets in.';
    switch (view.phase) {
      case 'lobby': return view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
      case 'waiting': return needMore || view.status || 'The next round starts soon.';
      case 'pick': return view.can_pick ? 'Pick the category you can name the most anime from. Only you can see these.'
        : namer + ' is picking a category.';
      case 'bet':
        if (view.role === 'namer') return 'Everyone is betting on how many you’ll name. ' + bets;
        if (view.can_bet && view.own_bet === null) return 'How many anime will ' + namer + ' name?';
        return (view.own_bet !== null ? 'Your bet is in. ' : 'Waiting for the other bets. ') + bets;
      case 'ready':
        if (view.role === 'namer') return 'Get ready: the clock starts on GO.';
        return 'Bets are in. ' + namer + ' starts naming on GO.';
      case 'run':
        if (view.role === 'namer') return (view.count ? '' : 'Go! ') + 'Each right answer starts the clock again.';
        return namer + ' is naming.';
      case 'success': return view.role === 'namer' ? 'Your last answer was correct. You beat every bet!'
        : namer + ' beat every bet with a correct answer!';
      case 'result': return view.status || '';
      case 'recap': return 'Round ' + view.round;
      default: return '';
    }
  }

  function render(snapshot, fresh) {
    view = snapshot;
    // A new phase: a clean search box (but what the namer typed in the countdown stays for the naming).
    const key = [view.game, view.turn, view.phase === 'ready' ? 'run' : view.phase, view.role_revision].join('/');
    if (key !== turnKey) {
      turnKey = key;
      animeSearch.clear();
    }
    const starting = view.phase === 'run' && previousPhase === 'ready';
    if (starting) goUntil = performance.now() + 1000;
    else if (view.phase !== 'run') goUntil = 0;
    previousPhase = view.phase;
    renderRules();
    const titles = { lobby: 'Get ready', waiting: 'Next round',
      pick: view.can_pick ? 'Pick your category' : 'Picking a category',
      bet: view.role === 'namer' ? 'Get ready to name' : view.own_bet !== null ? 'Bet placed'
        : view.can_bet ? 'Place your bet' : 'Bets are in',
      ready: view.role === 'namer' ? 'Get ready…' : 'Get ready',
      run: view.role === 'namer' ? 'Name them!' : 'Naming', success: 'Beat every bet!', result: 'The reveal', recap: 'Round scores',
      finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Safe Bet');
    setText(panel.querySelector('.pp-info'), infoText());
    renderOffers();
    renderCategory();
    renderBet(fresh);
    renderNote();
    renderCountdown();
    renderCount();
    renderName(fresh);
    renderAnswers();
    renderReveal();
  }

  Party.register('safe_bet', {
    panel, render, title: 'Safe Bet',
    reset: () => { turnKey = ''; previousPhase = ''; goUntil = 0; animeSearch.clear(); },
    acting: v => v.can_pick || (v.can_bet && v.own_bet === null) || v.can_name,
    typing: v => v.can_search ? search : v.can_bet && v.own_bet === null ? numberInput : null,
    sitOutNote: (v, _name, you) => you && v.role === 'namer' && ['pick', 'bet', 'ready', 'run'].includes(v.phase)
      ? ' Your turn ends now.' : '',
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""

HTML = HTML.replace("__MOST_BET__", str(MOST_BET))
