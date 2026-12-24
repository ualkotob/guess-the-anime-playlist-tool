"""Ranking on the player page: your ranking (tap the anime in order, move or drop them, submit), then each question
(tap an anime, or a place), whether you got it, and the room's ranking beside yours (shared parts in party_html).

A ranking being built goes to the server a moment after each change, so a complete one still counts if time runs out
before Submit; it only reaches the other players' pages as a count once it's submitted."""

HTML = r"""
<style>
  #ranking .rk-page { display: flex; flex-direction: column; gap: 12px; margin-bottom: 14px }
  #ranking .rk-col { display: contents }
  #ranking .rk-page .pp-head { margin: 0 }
  #ranking .rk-box { min-width: 0; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 10px }
  #ranking .rk-box h3 { display: flex; justify-content: space-between; align-items: baseline; gap: 10px }
  #ranking .rk-box h3 small { color: #888; font-size: 1em; font-weight: 600; letter-spacing: 0; text-transform: none }
  #ranking .rk-prompt { display: block; margin-top: 4px; font-size: 1.45em; font-weight: 800; line-height: 1.2;
    overflow-wrap: anywhere }
  #ranking .rk-prompt::before { content: '“' } #ranking .rk-prompt::after { content: '”' }
  #ranking .rk-ballot { border-color: #3a7abf }

  /* your ranking: numbered rows, each with up, down and drop */
  #ranking .rk-rows { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px }
  #ranking .rk-row { display: flex; gap: 6px; align-items: center; min-height: 44px; padding: 3px 6px; background: #222;
    border: 1px solid #333; border-radius: 8px }
  #ranking .rk-row[data-empty="true"] { background: transparent; border-style: dashed; color: #777 }
  #ranking .rk-row[data-next="true"] { border-color: #5aaaff; color: #9ccdf7 }
  #ranking .rk-num { flex: none; min-width: 2.2em; text-align: center; font-weight: 800; font-size: 1.05em }
  #ranking .rk-row img { flex: none; width: 26px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 3px; background: #000 }
  #ranking .rk-row .rk-name { flex: 1; min-width: 0; font-weight: 700; line-height: 1.25; overflow-wrap: anywhere }
  #ranking .rk-row .rk-hint { flex: 1; min-width: 0; font-size: .9em }
  #ranking .rk-move { flex: none; width: 34px; height: 34px; padding: 0; background: #2c2c2c; border: 1px solid #444;
    border-radius: 6px; color: #fff; font: inherit; font-size: 1.05em; font-weight: 800; cursor: pointer }
  #ranking .rk-move:hover:not(:disabled) { border-color: #5aaaff }
  #ranking .rk-move:disabled { opacity: .3; cursor: default }
  #ranking .rk-submit { display: block; width: 100%; padding: 12px;
    background: #2a6a2a; border: none; border-radius: 8px; color: #fff; font: inherit; font-weight: 700; cursor: pointer;
    box-shadow: 0 2px 10px rgba(0, 0, 0, .6) }
  #ranking .rk-submit:hover:not(:disabled) { background: #3a8a3a }
  #ranking .rk-submit:disabled { background: #444; cursor: default }
  #ranking .rk-submit[data-done="true"]:disabled { background: #1d3a1d; color: #bfe8bf }

  /* the anime to tap: covers */
  #ranking .rk-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px }
  #ranking .rk-card { position: relative; padding: 0; background: #1e1e1e; border: 2px solid #333; border-radius: 6px;
    overflow: hidden; color: #ccc; text-align: center; transition: border-color .15s, opacity .15s }
  #ranking .rk-art { display: block; width: 100%; padding: 0; border: 0; background: transparent; color: inherit;
    font: inherit; text-align: center; cursor: pointer }
  #ranking .rk-art:disabled { cursor: default }
  #ranking .rk-card img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain; background: #000 }
  #ranking .rk-card span { display: -webkit-box; padding: 4px 5px; font-size: .75em; font-weight: 700; line-height: 1.25;
    overflow-wrap: anywhere; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden }
  #ranking .rk-card[data-on="true"] { border-color: #3a7abf; box-shadow: 0 0 0 2px #3a7abf; background: #16263a; color: #fff }
  #ranking .rk-card[data-full="true"] .rk-art { opacity: .45 }
  #ranking .rk-card[data-right="true"] { border-color: #3cc85a; box-shadow: 0 0 0 2px #3cc85a }
  #ranking .rk-mark { position: absolute; top: 4px; left: 4px; min-width: 22px; padding: 2px 6px; border-radius: 5px;
    background: #3a7abf; color: #fff; font-size: .85em; font-weight: 800; line-height: 1.3; pointer-events: none }
  #ranking .rk-options { grid-template-columns: repeat(2, minmax(0, 1fr)) }
  #ranking .rk-options .rk-art { display: flex; gap: 6px; align-items: center; padding: 4px 32px 4px 4px; text-align: left }
  #ranking .rk-options .rk-art img { flex: none; width: 42px; aspect-ratio: 2 / 3; object-fit: contain; border-radius: 3px }
  #ranking .rk-options .rk-art span { flex: 1; min-width: 0; padding: 0; font-size: .85em; -webkit-line-clamp: 3 }

  /* a question */
  #ranking .rk-ask { border-color: #3a7abf }
  #ranking .rk-question { margin: 0 0 10px; font-size: 1.25em; font-weight: 800; line-height: 1.3; overflow-wrap: anywhere }
  #ranking .rk-named { display: flex; gap: 12px; align-items: center; margin-bottom: 10px }
  #ranking .rk-named img { flex: none; width: 64px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 5px; background: #000;
    cursor: zoom-in }
  #ranking .rk-named strong { font-size: 1.1em; overflow-wrap: anywhere }
  #ranking .rk-places { display: grid; grid-template-columns: repeat(auto-fill, minmax(64px, 1fr)); gap: 6px }
  #ranking .rk-place { min-height: 48px; padding: 6px; background: #222; border: 2px solid #383838; border-radius: 8px; color: #eee;
    font: inherit; font-size: 1.05em; font-weight: 800; cursor: pointer }
  #ranking .rk-place:hover:not(:disabled):not([aria-pressed="true"]) { border-color: #3a7abf }
  #ranking .rk-place[aria-pressed="true"] { background: #16263a; border-color: #5aaaff; color: #fff }
  #ranking .rk-place:disabled { opacity: .55; cursor: default }
  #ranking .rk-result { display: flex; gap: 12px; align-items: center; margin: 0; padding: 10px 12px; border-radius: 10px;
    background: #111; border: 2px solid #555; font-weight: 700; line-height: 1.4 }
  #ranking .rk-result[data-got="true"] { border-color: #3cc85a }
  #ranking .rk-result img { flex: none; width: 56px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000;
    cursor: zoom-in }
  #ranking .rk-result small { display: block; color: #aaa; font-weight: 600 }

  /* the room's ranking, beside yours */
  #ranking .rk-list { list-style: none; margin: 0; padding: 0 }
  #ranking .rk-list li { display: flex; gap: 8px; align-items: center; padding: 5px 2px; border-bottom: 1px solid #292929;
    color: #ccc; line-height: 1.3 }
  #ranking .rk-list li:last-child { border-bottom: 0 }
  #ranking .rk-list li > b { flex: none; min-width: 2.4em; color: #888; font-size: .9em }
  #ranking .rk-list li[data-first="true"] > b { color: #ffc428 }
  #ranking .rk-list li img { flex: none; width: 26px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 3px; background: #000 }
  #ranking .rk-list li > span { flex: 1; min-width: 0; overflow-wrap: anywhere }
  #ranking .rk-list li > span strong { color: #fff }
  #ranking .rk-list li > small { flex: none; margin-left: auto; color: #888; white-space: nowrap }
  #ranking .rk-list li[data-hidden="true"] > span { color: #666 }
  #ranking details.rk-box > summary { cursor: pointer; font-weight: 700 }
  #ranking details.rk-box[open] > summary { margin-bottom: 8px }

  @media (min-width: 761px) {
    #question-box.party-active:has(#ranking[data-round="true"]:not([hidden])) { max-width: 1160px }
  }
  @container party-content (min-width: 780px) {
    #ranking[data-round="true"] .rk-page { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 14px;
      align-items: start }
    #ranking[data-round="true"] .rk-col { display: flex; flex-direction: column; gap: 12px; min-width: 0 }
  }
  @container party-content (max-width: 779px) {
    #ranking .rk-page { gap: 8px }
    #ranking .rk-page .pp-head, #ranking .rk-box { padding: 8px 10px }
    #ranking .rk-page .pp-info { margin-top: 5px; line-height: 1.35 }
    #ranking .rk-prompt { font-size: 1.15em }
    #ranking .rk-anime { order: 1 }
    #ranking .rk-submit { order: 2 }
    #ranking .rk-ballot { order: 3 }
    #ranking .rk-row[data-empty="true"]:not([data-next="true"]) { display: none }
    #ranking .rk-pool { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px }
    #ranking .rk-pool .rk-art { display: flex; gap: 6px; align-items: center; padding: 4px 32px 4px 4px; text-align: left }
    #ranking .rk-pool .rk-art img { flex: none; width: 42px; aspect-ratio: 2 / 3; object-fit: contain; border-radius: 3px }
    #ranking .rk-pool .rk-art span { flex: 1; min-width: 0; padding: 0; font-size: .85em; -webkit-line-clamp: 3 }
    #ranking .rk-mark { top: 4px; left: 4px; padding: 1px 4px; min-width: 0; font-size: .75em }
  }
</style>
<section id="ranking" class="party-panel" hidden aria-label="Ranking">
  <div class="rk-page">
    <div class="rk-col">
      <div class="pp-head">
        <header class="pp-header">
          <div><div class="pp-mode">Ranking</div><h2 class="pp-title"></h2></div>
        </header>
        <p class="pp-info" role="status"></p>
        <p class="pp-action-status" role="status" hidden></p>
      </div>
      <p class="rk-result" hidden></p>
      <section class="rk-box rk-ballot" hidden>
        <h3>Your ranking <small></small></h3>
        <ol class="rk-rows"></ol>
      </section>
      <button type="button" class="rk-submit" hidden></button>
      <section class="rk-box rk-ask" hidden>
        <p class="rk-question"></p>
        <div class="rk-named" hidden></div>
        <div class="rk-places" role="group" aria-label="Places" hidden></div>
        <div class="rk-grid rk-options" hidden></div>
      </section>
    </div>
    <div class="rk-col">
      <section class="rk-box rk-anime" hidden>
        <h3>The anime <small></small></h3>
        <div class="rk-grid rk-pool"></div>
      </section>
      <section class="rk-box rk-room" hidden>
        <h3>The room's ranking <small></small></h3>
        <ol class="rk-list"></ol>
      </section>
      <details class="rk-box rk-mine" hidden>
        <summary>Your ranking</summary>
        <ol class="rk-list"></ol>
      </details>
    </div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="rk-rules"></ol>
    <h4>Scoring</h4>
    <ul class="rk-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('ranking');
  const { setText } = Party;
  const $ = selector => panel.querySelector(selector);
  const ballotBox = $('.rk-ballot'), rows = $('.rk-rows'), submit = $('.rk-submit');
  const animeBox = $('.rk-anime'), pool = $('.rk-pool');
  const askBox = $('.rk-ask'), named = $('.rk-named'), places = $('.rk-places'), options = $('.rk-options');
  const result = $('.rk-result'), roomBox = $('.rk-room'), mineBox = $('.rk-mine');
  const DRAFT_DELAY = 700;      // a ranking being built goes to the server this long after the last change
  let view = null;
  let turnKey = '';
  let draft = [];               // board indices, best first
  let sent = '';                // the ranking as the server last heard it
  let timer = null;

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const item = (...parts) => {
    const li = document.createElement('li');
    li.append(...parts);
    return li;
  };
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const ordinal = n => n + ((n % 100 >= 11 && n % 100 <= 13) ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th'));
  const image = (card, onclick) => {
    const img = document.createElement('img');
    img.src = card.cover;
    img.alt = card.title;
    img.loading = 'lazy';
    if (onclick) img.onclick = onclick;
    return img;
  };

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.size, view.k]);
    const rules = $('.rk-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    rules.replaceChildren(
      item('Everyone sees a ', bold('prompt'), ' and the same ', bold(view.size + ' anime'), '.'),
      item('Rank your ', bold('top ' + view.k), ' for the prompt, in secret: tap them in order, best first.'),
      item('All the rankings add up to ', bold('the room’s ranking'), ': first in a ranking is worth the most.'),
      item('Then guess the room’s ranking: ', bold('which anime came 4th'), ', or ', bold('where an anime placed'), ', one question at a time.'),
      item(bold('Any unfilled place can come up.'), ' Then the rest of the ranking fills in.'));
    $('.rk-scoring').replaceChildren(
      item(bold('Each right answer:'), ' +' + pointsText(view.scoring.right) + '.'),
      item('Your own ranking scores nothing by itself: rank honestly.'));
  }

  // ── your ranking ──
  function sendDraft(now = false) {
    clearTimeout(timer);
    const text = draft.join(',');
    if (now) return;
    timer = setTimeout(() => {
      if (!view?.can_rank || text === sent) return;
      sent = text;
      Party.send({ choice: 'draft', clue: text });
    }, DRAFT_DELAY);
  }
  function change(next) {
    draft = next;
    sendDraft();
    renderBallot();
    renderPool();
  }
  function toggle(anime) {
    if (!view?.can_rank) return;
    if (draft.includes(anime)) change(draft.filter(one => one !== anime));
    else if (draft.length < view.k) change([...draft, anime]);
  }
  function move(index, by) {
    const next = [...draft];
    [next[index], next[index + by]] = [next[index + by], next[index]];
    change(next);
  }
  submit.onclick = () => {
    if (submit.disabled || !view?.can_rank || draft.length !== view.k) return;
    sendDraft(true);
    sent = draft.join(',');
    Party.send({ choice: 'submit', clue: sent });
  };

  function renderBallot() {
    ballotBox.hidden = !view.can_rank;
    submit.hidden = !view.can_rank;
    if (ballotBox.hidden) return;
    const board = view.board;
    const full = draft.length === view.k;
    const unchanged = view.own_submitted && draft.join(',') === (view.own_ballot || []).join(',');
    setText(ballotBox.querySelector('h3 small'), draft.length + '/' + view.k);
    const disabled = !socket.connected;
    rows.replaceChildren(...Array.from({ length: view.k }, (_, index) => {
      const li = document.createElement('li');
      li.className = 'rk-row';
      const number = Object.assign(document.createElement('span'), { className: 'rk-num', textContent: ordinal(index + 1) });
      const anime = draft[index];
      if (anime === undefined) {
        li.dataset.empty = 'true';
        li.dataset.next = String(index === draft.length);
        li.append(number, Object.assign(document.createElement('span'), {
          className: 'rk-hint', textContent: index === draft.length ? 'Tap an anime to put it here' : '' }));
        return li;
      }
      const card = board[anime];
      const button = (label, text, onclick, off) => {
        const one = Object.assign(document.createElement('button'), { type: 'button', className: 'rk-move', textContent: text });
        one.setAttribute('aria-label', label + ' ' + card.title);
        one.disabled = disabled || off;
        one.onclick = onclick;
        return one;
      };
      li.append(number, image(card, () => Party.preview(card)),
        Object.assign(document.createElement('span'), { className: 'rk-name', textContent: card.title }),
        button('Move up', '↑', () => move(index, -1), index === 0),
        button('Move down', '↓', () => move(index, 1), index === draft.length - 1),
        button('Take out', '✕', () => toggle(anime), false));
      return li;
    }));
    submit.dataset.done = String(unchanged);
    submit.disabled = disabled || !full || unchanged;
    setText(submit, unchanged ? 'Submitted · change it and submit again until time’s up'
      : full ? (view.own_submitted ? 'Submit my new ranking' : 'Submit my ranking')
      : 'Rank ' + (view.k - draft.length) + ' more to submit');
  }

  function renderPool() {
    animeBox.hidden = !view.can_rank;
    if (animeBox.hidden) return;
    const full = draft.length >= view.k;
    setText(animeBox.querySelector('h3 small'), full ? 'Tap one to take it out' : 'Tap them in order, best first');
    const disabled = !socket.connected;
    pool.replaceChildren(...view.board.map((card, anime) => {
      const box = document.createElement('article');
      box.className = 'rk-card';
      const place = draft.indexOf(anime);
      box.dataset.on = String(place >= 0);
      box.dataset.full = String(full && place < 0);
      const art = document.createElement('button');
      art.type = 'button';
      art.className = 'rk-art';
      art.disabled = disabled || (full && place < 0);
      art.setAttribute('aria-pressed', String(place >= 0));
      art.setAttribute('aria-label', (place >= 0 ? 'Take out ' : 'Rank ') + card.title);
      art.onclick = () => toggle(anime);
      art.append(image(card), Object.assign(document.createElement('span'), { textContent: card.title }));
      box.append(art, Party.zoomButton(card));
      if (place >= 0) box.append(Object.assign(document.createElement('div'), { className: 'rk-mark', textContent: ordinal(place + 1) }));
      return box;
    }));
  }

  // ── a question ──
  function renderQuestion() {
    const question = view.question;
    askBox.hidden = !(view.phase === 'question' && question);
    if (askBox.hidden) return;
    setText($('.rk-question'), question.text);
    const board = view.board;
    const disabled = !socket.connected || !view.can_answer;
    const answer = choice => { if (view.can_answer) Party.send({ question: String(question.number), choice: String(choice) }); };
    named.hidden = question.kind !== 'where';
    places.hidden = question.kind !== 'where';
    options.hidden = question.kind === 'where';
    if (question.kind === 'where') {
      const card = board[question.anime];
      named.replaceChildren(image(card, () => Party.preview(card)), bold(card.title));
      places.replaceChildren(...question.options.map(place => {
        const button = Object.assign(document.createElement('button'), { type: 'button', className: 'rk-place', textContent: ordinal(place) });
        button.setAttribute('aria-pressed', String(question.yours === place));
        button.disabled = disabled;
        button.onclick = () => answer(place);
        return button;
      }));
      return;
    }
    options.replaceChildren(...question.options.map(anime => {
      const card = board[anime];
      const box = document.createElement('article');
      box.className = 'rk-card';
      box.dataset.on = String(question.yours === anime);
      const art = document.createElement('button');
      art.type = 'button';
      art.className = 'rk-art';
      art.disabled = disabled;
      art.setAttribute('aria-pressed', String(question.yours === anime));
      art.setAttribute('aria-label', 'Answer ' + card.title);
      art.onclick = () => answer(anime);
      art.append(image(card), Object.assign(document.createElement('span'), { textContent: card.title }));
      box.append(art, Party.zoomButton(card));
      return box;
    }));
  }

  function renderResult() {
    const question = view.question;
    result.hidden = !(view.phase === 'reveal' && question);
    if (result.hidden) return;
    const card = view.board[question.anime];
    result.dataset.got = String(Boolean(question.got_it));
    const where = question.kind === 'where';
    const answerText = where ? card.title + ' came ' + ordinal(question.place) + '.' : ordinal(question.place) + ': ' + card.title + '.';
    let note;
    if (question.got_it) note = 'You got it! +' + pointsText(view.scoring.right) + '.';
    else if (question.yours === null || question.yours === undefined) note = 'You didn’t answer this one.';
    else note = 'Not this time: you said ' + (where ? ordinal(question.yours) : view.board[question.yours].title) + '.';
    const right = question.right || [];
    const others = right.length ? (right.length === 1 ? '1 player got it.' : right.length + ' players got it.') : 'Nobody got it.';
    const text = document.createElement('span');
    text.append(answerText, Object.assign(document.createElement('small'), { textContent: note + ' ' + others }));
    result.replaceChildren(image(card, () => Party.preview(card)), text);
  }

  // ── the room's ranking, and yours ──
  function renderRoom() {
    const ranking = view.ranking || [];
    roomBox.hidden = !ranking.length;
    if (!roomBox.hidden) {
      const mine = new Map((view.own_ballot || []).map((anime, index) => [anime, index + 1]));
      const complete = ranking.every(entry => entry.anime !== null);
      const counted = view.own_counted;
      setText(roomBox.querySelector('h3 small'), complete && counted ? 'You' : complete ? '' : 'So far');
      roomBox.querySelector('.rk-list').replaceChildren(...ranking.map(entry => {
        const li = document.createElement('li');
        li.dataset.first = String(entry.place === 1);
        const place = Object.assign(document.createElement('b'), { textContent: ordinal(entry.place) });
        if (entry.anime === null) {
          li.dataset.hidden = 'true';
          li.append(place, Object.assign(document.createElement('span'), {
            textContent: '?' }));
          return li;
        }
        const card = view.board[entry.anime];
        li.append(place, image(card, () => Party.preview(card)), Object.assign(document.createElement('span'), { textContent: card.title }));
        if (complete && counted) li.append(Object.assign(document.createElement('small'), {
          textContent: mine.has(entry.anime) ? ordinal(mine.get(entry.anime)) : '—' }));
        return li;
      }));
    }
    const ballot = view.own_ballot || [];
    mineBox.hidden = view.can_rank || !ballot.length || !['locked', 'question', 'reveal'].includes(view.phase);
    if (!mineBox.hidden) {
      setText(mineBox.querySelector('summary'), view.own_counted ? 'Your ranking' : 'Your ranking (unfinished, so it didn’t count)');
      mineBox.querySelector('.rk-list').replaceChildren(...ballot.map((anime, index) => {
        const card = view.board[anime];
        return item(Object.assign(document.createElement('b'), { textContent: ordinal(index + 1) }), image(card),
          Object.assign(document.createElement('span'), { textContent: card.title }));
      }));
    }
  }

  function render(snapshot, fresh) {
    view = snapshot;
    renderRules();
    const key = [view.game, view.turn].join('/');
    if (key !== turnKey) {
      turnKey = key;
      clearTimeout(timer);
      draft = (view.own_ballot || []).filter(anime => anime < (view.board || []).length);
      sent = draft.join(',');
    }
    panel.dataset.round = String(['rank', 'locked', 'question', 'reveal', 'final'].includes(view.phase));
    const titles = { lobby: 'Get ready', waiting: 'Next round', recap: 'Round scores', finished: 'Final standings' };
    const title = $('.pp-title');
    if (view.prompt && ['rank', 'locked', 'question', 'reveal', 'final'].includes(view.phase)) {
      if (title.dataset.key !== view.prompt) {
        title.dataset.key = view.prompt;
        title.replaceChildren('Rank them for', Object.assign(document.createElement('span'), { className: 'rk-prompt', textContent: view.prompt }));
      }
    } else {
      title.dataset.key = '';
      setText(title, titles[view.phase] || 'Ranking');
    }
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const question = view.question;
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || view.status || 'The next round starts soon.',
      rank: (view.can_rank ? 'Tap anime best first. Reorder with ↑ ↓, and submit when ready. You can edit until time’s up. ' : '')
        + view.submitted + ' submitted.',
      locked: view.own_counted ? 'The rankings are in. Now guess the room’s ranking.'
        : 'The rankings are in. Yours wasn’t finished in time, so it didn’t count, but you can still answer.',
      question: question ? (question.kind === 'where' ? 'Tap the place you think it came. ' : 'Tap the anime you think came '
        + ordinal(question.place) + '. ') + 'Tap another to change your answer until time’s up. '
        + question.answered + ' answered.' : '',
      reveal: '',
      final: 'Here’s the rest of the room’s ranking' + (view.own_counted ? ', with where you ranked each one.' : '.'),
      recap: 'Round ' + view.round + (view.prompt ? ' · “' + view.prompt + '”' : ''), finished: '',
    }[view.phase] || '';
    setText($('.pp-info'), info);
    renderBallot();
    renderPool();
    renderQuestion();
    renderResult();
    renderRoom();
  }
  socket.on('disconnect', () => clearTimeout(timer));

  Party.register('ranking', {
    panel, render, title: 'Ranking',
    reset: () => { turnKey = ''; draft = []; sent = ''; clearTimeout(timer); },
    acting: v => (v.can_rank && !v.own_submitted) || (v.can_answer && (v.question?.yours === null || v.question?.yours === undefined)),
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
