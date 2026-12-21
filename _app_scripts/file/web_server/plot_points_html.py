"""Plot Points on the player page: the Clue Giver's three anime and two words, everyone else's two picks on the
board, and the answer (shared parts in party_html)."""

HTML = r"""
<style>
  #plot-points .pt-offers { display: grid; gap: 8px; margin-top: 12px }
  #plot-points .pt-offer { position: relative; width: 100%; background: #1a1a1a; border: 2px solid #2a2a2a;
    border-radius: 8px; color: #fff; transition: background .15s, border-color .15s }
  #plot-points .pt-offer-choice { display: flex; gap: 10px; align-items: center; width: 100%; padding: 8px 42px 8px 8px;
    background: transparent; border: 0; color: inherit; font: inherit; text-align: left; cursor: pointer }
  #plot-points .pt-offer:has(.pt-offer-choice:not(:disabled)):hover:not([data-selected="true"]) { background: #222; border-color: #3a7abf }
  #plot-points .pt-offer[data-selected="true"] { background: #2a2410; border-color: #ffc428 }
  #plot-points .pt-offer-choice:disabled { cursor: default; opacity: .55 }
  #plot-points .pt-offer img { flex: none; width: 48px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #plot-points .pt-offer span { min-width: 0; font-weight: 700; line-height: 1.3; overflow-wrap: anywhere }
  #plot-points .pt-offer .pp-zoom-btn { top: 50%; transform: translateY(-50%) }
  #plot-points .pt-anime { position: relative; display: flex; gap: 12px; align-items: center; margin: 12px 0 0; padding: 10px;
    background: #111; border: 1px solid #2a2a2a; border-radius: 8px }
  #plot-points .pt-anime[hidden] { display: none }
  #plot-points .pt-anime img { flex: none; width: 72px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 5px; background: #000 }
  #plot-points .pt-anime-title { padding-right: 34px; font-size: 1.2em; font-weight: 800; line-height: 1.25; overflow-wrap: break-word }
  #plot-points .pt-anime small { display: block; margin-bottom: 3px; color: #999; font-size: .62em; font-weight: 700;
    letter-spacing: .06em; text-transform: uppercase }
  #plot-points .pt-board { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px }
  #plot-points .pt-word { position: relative; display: flex; flex-direction: column; justify-content: center; min-height: 56px;
    padding: 6px 3px; background: #1e1e1e; border: 2px solid #333; border-radius: 6px; color: #eee; font: inherit;
    font-size: .86em; font-weight: 800; line-height: 1.15; text-align: center; hyphens: auto; overflow-wrap: anywhere }
  #plot-points button.pt-word { cursor: pointer }
  #plot-points button.pt-word:disabled { cursor: default }
  #plot-points .pt-word[data-picked="true"] { border-color: #3a7abf; box-shadow: 0 0 0 2px #3a7abf; background: #16263a }
  #plot-points .pt-word[data-mine="true"] { border-color: #ffc428; box-shadow: 0 0 0 2px #ffc428; background: #2a2410 }
  #plot-points .pt-word[data-pair="true"] { border-color: #3cc85a; box-shadow: 0 0 0 2px #3cc85a; background: #12301a }
  #plot-points .pt-word[data-wrong="true"] { border-color: #e64040; box-shadow: 0 0 0 2px #e64040 }
  #plot-points .pt-word[data-dim="true"] { opacity: .45 }
  #plot-points .pt-pickers { display: flex; flex-wrap: wrap; justify-content: center; gap: 2px; margin-top: 4px; font-size: .78em }
  #plot-points .pt-submit { width: 100%; margin-top: 10px; padding: 12px 18px; background: #2a6a2a; border: none; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1em; font-weight: 700; cursor: pointer; transition: background .15s }
  #plot-points .pt-submit:hover:not(:disabled) { background: #3a8a3a }
  #plot-points .pt-submit:disabled { background: #444; cursor: default }
  #plot-points .pt-result { margin: 12px 0 0; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; font-size: 1em; line-height: 1.5 }
  #plot-points .pt-result strong { color: #fff }
  @media (min-width: 761px) {
    #question-box.party-active:has(#plot-points[data-cluing="true"]:not([hidden])) { max-width: 1160px }
  }
  @container party-content (min-width: 780px) {
    #plot-points[data-cluing="true"] { display: grid; grid-template-columns: minmax(0, min(38%, 390px)) minmax(0, 1fr);
      gap: 14px; align-items: start }
    #plot-points[data-cluing="true"] .pp-head { margin: 0 }
    #plot-points[data-cluing="true"] .pt-board-shelf { padding: 14px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 10px }
    #plot-points[data-cluing="true"] .pt-word { min-height: 64px }
  }
</style>
<section id="plot-points" class="party-panel" hidden aria-label="Plot Points">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Plot Points</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="pt-offers" hidden></div>
    <div class="pt-anime" hidden></div>
    <div class="pt-result" hidden></div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="pt-rules"></ol>
    <h4>Scoring</h4>
    <ul class="pt-scoring"></ul>
  </div>
  <section class="pp-shelf pt-board-shelf" hidden lang="en">
    <h3>The board</h3>
    <div class="pt-board"></div>
    <button type="button" class="pt-submit" hidden>Give clue</button>
  </section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('plot-points');
  const { chip, setText } = Party;
  const offersBox = panel.querySelector('.pt-offers');
  const animeBox = panel.querySelector('.pt-anime');
  const result = panel.querySelector('.pt-result');
  const boardShelf = panel.querySelector('.pt-board-shelf');
  const board = panel.querySelector('.pt-board');
  const submit = panel.querySelector('.pt-submit');
  let view = null;
  let chosenAnime = null;     // the Clue Giver's choice of anime and two words: theirs to change until the clue is out
  let chosenWords = [];

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const wordAt = place => view.board[place]?.word || '';
  const item = (...parts) => {
    const li = document.createElement('li');
    li.append(...parts);
    return li;
  };

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.reroll]);
    const rules = panel.querySelector('.pt-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    const scoring = view.scoring;
    rules.replaceChildren(
      item('Everyone sees a board of ', bold('16 words'), '.'),
      item('Each round, the ', bold('Clue Giver'), ' secretly chooses one of ', bold('three anime'), ', and the ',
           bold('two words'), ' on the board it fits best.'),
      ...(view.reroll ? [item('Once a round, the Clue Giver can ', bold('re-roll'), ' for three new anime. The old ones don’t come back.')] : []),
      item('Everyone else sees the anime and guesses which ', bold('two words'), ' it fits. The anime counts as its whole franchise: every season, film and spin-off.'),
      item('The two words then make way for ', bold('two new ones'), ', and the next player gives the clue.'));
    panel.querySelector('.pt-scoring').replaceChildren(
      item(bold('Each word you find:'), ' +' + pointsText(scoring.word) + '.'),
      item(bold('Find both words:'), ' +' + pointsText(2 * scoring.word + scoring.both) + ' total.'),
      item(bold('Clue Giver:'), ' Points depend on the share of possible word matches (two per guesser). Late arrivals count only if they pick.'),
      item(scoring.share_tiers + ' points.'));
  }

  // ── the Clue Giver's choice ──
  function renderOffers() {
    const choosing = Boolean(view.can_clue);
    offersBox.hidden = !choosing;
    Party.reroll(offersBox, 'Three new anime. These three won’t come back.');
    if (!choosing) return;
    const key = JSON.stringify([view.turn, view.offers, chosenAnime, socket.connected]);
    if (offersBox.dataset.key === key) return;
    offersBox.dataset.key = key;
    offersBox.replaceChildren(...view.offers.map(card => {
      const box = document.createElement('div');
      box.className = 'pt-offer';
      box.dataset.selected = card.id === chosenAnime;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'pt-offer-choice';
      button.disabled = !socket.connected;
      button.setAttribute('aria-pressed', card.id === chosenAnime);
      const image = document.createElement('img');
      image.src = card.cover;
      image.alt = '';
      button.append(image, Object.assign(document.createElement('span'), { textContent: card.title }));
      button.onclick = () => { chosenAnime = card.id; render(view, false); };
      box.append(button, Party.zoomButton(card));
      return box;
    }));
  }

  function updateSubmit() {
    submit.hidden = !view.can_clue;
    if (submit.hidden) return;
    const ready = chosenAnime && chosenWords.length === 2;
    setText(submit, !chosenAnime ? 'Choose an anime' : chosenWords.length < 2 ? 'Pick two words' : 'Give clue');
    submit.disabled = !socket.connected || !ready;
  }
  submit.onclick = () => {
    if (!submit.disabled && view?.can_clue) Party.send({ card: chosenAnime, choice: chosenWords.join(',') });
  };

  // ── the anime, once it's out ──
  function renderAnime() {
    const anime = view.anime;
    animeBox.hidden = !anime || !['guess', 'reveal', 'answer'].includes(view.phase);
    if (animeBox.hidden) return;
    const key = JSON.stringify([anime, view.giver, view.role]);
    if (animeBox.dataset.key === key) return;
    animeBox.dataset.key = key;
    const image = document.createElement('img');
    image.src = anime.cover;
    image.alt = '';
    const title = document.createElement('div');
    title.className = 'pt-anime-title';
    title.append(Object.assign(document.createElement('small'),
                               { textContent: view.role === 'giver' ? 'Your anime' : 'The anime, from ' + (view.giver || 'the Clue Giver') }),
                 anime.title);
    animeBox.replaceChildren(image, title, Party.zoomButton(anime));
  }

  // ── the board ──
  function renderBoard() {
    boardShelf.hidden = !(view.board || []).length;
    if (boardShelf.hidden) return;
    const giver = view.role === 'giver';
    const picks = view.own_picks || [];
    const answer = view.phase === 'answer';
    const pair = answer ? (view.pair || []) : [];
    const mine = giver ? (view.can_clue ? chosenWords : (view.pair || [])) : [];
    const heading = view.can_clue ? 'Tap the 2 words your anime fits · ' + chosenWords.length + '/2'
      : view.can_guess ? 'Tap the 2 words it fits · ' + picks.length + '/2 picked' : 'The board';
    setText(boardShelf.querySelector('h3'), heading);
    const pickers = new Map();
    for (const entry of view.picks || []) {
      for (const place of entry.places) pickers.set(place, [...(pickers.get(place) || []), entry.name]);
    }
    const tappable = view.can_clue || view.can_guess;
    const key = JSON.stringify([view.board, view.phase, picks, pair, mine, view.picks, tappable, view.colors,
      socket.connected]);
    if (board.dataset.key === key) return;
    board.dataset.key = key;
    board.replaceChildren(...view.board.map((entry, place) => {
      const box = document.createElement(tappable ? 'button' : 'div');
      box.className = 'pt-word';
      if (tappable) {
        box.type = 'button';
        box.disabled = !socket.connected;
        box.setAttribute('aria-pressed', (view.can_clue ? chosenWords : picks).includes(place));
        box.onclick = () => view.can_clue ? chooseWord(place) : Party.send({ choice: String(place) });
      }
      box.dataset.picked = !giver && picks.includes(place) && !pair.length;
      box.dataset.mine = mine.includes(place) && !pair.length;
      box.dataset.pair = pair.includes(place);
      box.dataset.wrong = pair.length > 0 && picks.includes(place) && !pair.includes(place);
      box.dataset.dim = pair.length > 0 && !pair.includes(place) && !picks.includes(place);
      box.append(Object.assign(document.createElement('span'), { textContent: entry.word }));
      const names = pickers.get(place);
      if (names) {
        const row = document.createElement('div');
        row.className = 'pt-pickers';
        row.append(...names.map(name => chip(name, name.slice(0, 1))));
        box.append(row);
      }
      return box;
    }));
  }
  function chooseWord(place) {
    if (chosenWords.includes(place)) chosenWords = chosenWords.filter(other => other !== place);
    else chosenWords = [...chosenWords, place].slice(-2);       // a third replaces the oldest
    render(view, false);
  }

  function renderResult() {
    result.hidden = !(view.phase === 'answer' && view.pair);
    if (result.hidden) return;
    const key = JSON.stringify([view.turn, view.pair, view.own_found, view.found_both, view.awards, view.colors,
      view.role, view.words_found, view.possible_words]);
    if (result.dataset.key === key) return;
    result.dataset.key = key;
    const [first, second] = view.pair.map(wordAt);
    const parts = ['The words were ', bold(first), ' and ', bold(second), '. '];
    const both = view.found_both || [];
    if (view.role === 'guesser') {
      const found = view.own_found || 0;
      parts.push(!(view.own_picks || []).length ? 'You didn’t pick.'
        : found === 2 ? 'You found both!' : found === 1 ? 'You found one.' : 'Not this time.');
    } else if (view.role === 'giver') {
      parts.push(view.words_found + ' of ' + view.possible_words + ' possible word matches found.');
    }
    if (both.length) parts.push(document.createElement('br'), 'Both found by ', ...both.map(name => chip(name)));
    if ((view.awards || []).length) {
      parts.push(document.createElement('br'), ...view.awards.map(award => chip(award.name, award.name + ' +' + award.points)));
    }
    result.replaceChildren(...parts);
  }

  function render(snapshot, fresh) {
    view = snapshot;
    panel.dataset.cluing = Boolean(view.can_clue);
    if (fresh && view.phase === 'clue') { chosenAnime = null; chosenWords = []; }
    if (chosenAnime !== null && !(view.offers || []).some(card => card.id === chosenAnime)) chosenAnime = null;
    renderRules();
    const giver = view.role === 'giver';
    const titles = { lobby: 'Get ready', waiting: 'Next round', clue: giver ? 'Choose an anime' : 'Waiting for the clue',
      guess: giver ? 'Your clue is out' : 'Which two words?', reveal: 'The picks', answer: 'The answer',
      recap: 'Round scores', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Plot Points');
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const ready = view.ready + '/' + view.guessing + ' ready.';
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || view.status || 'The next round starts soon.',
      clue: (view.status ? view.status + ' ' : '') + (giver
        ? 'Choose an anime, then the two words on the board it fits best. Only you can see these.'
        : view.role ? (view.giver || 'The Clue Giver') + ' is choosing an anime and two words…'
          : 'You’ll be dealt in next round.'),
      guess: (giver ? 'Everyone’s guessing. ' : view.role
        ? 'Each word you find scores. Tap a pick again to drop it, or tap another word to swap it in, until time’s up. '
        : '') + ready,
      reveal: 'Here come the picks…',
      answer: '', recap: 'Round ' + view.round, finished: '',
    }[view.phase] || '';
    setText(panel.querySelector('.pp-info'), info);
    renderOffers();
    renderAnime();
    renderResult();
    renderBoard();
    updateSubmit();
  }

  Party.register('plot_points', {
    panel, render, title: 'Plot Points',
    reset: () => { chosenAnime = null; chosenWords = []; },
    acting: v => v.can_clue || (v.can_guess && (v.own_picks || []).length < 2),
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
