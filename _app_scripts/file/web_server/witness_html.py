"""Witness on the player page: the witness's target and the questions they answer, everyone else's cuts and final
guess on the lineup, the answers so far, and the reveal (shared parts in party_html)."""

HTML = r"""
<style>
  #witness .wn-secret { position: relative; display: flex; gap: 12px; align-items: center; margin: 12px 0 0; padding: 10px 42px 10px 10px;
    background: #2a1414; border: 2px solid #e64040; border-radius: 8px }
  #witness .wn-secret[hidden] { display: none }
  #witness .wn-secret img { flex: none; width: 72px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 5px; background: #000 }
  #witness .wn-secret small, #witness .wn-label { display: block; margin-bottom: 3px; color: #999; font-size: .68em;
    font-weight: 700; letter-spacing: .06em; text-transform: uppercase }
  #witness .wn-secret strong { display: block; font-size: 1.2em; line-height: 1.25; overflow-wrap: anywhere }
  #witness .wn-secret span { color: #bbb; font-size: .9em }
  #witness .wn-offers { display: grid; gap: 8px; margin-top: 12px }
  #witness .wn-offers[hidden] { display: none }
  #witness .wn-offer { display: block; width: 100%; padding: 12px; background: #1a1a1a; border: 2px solid #2a2a2a;
    border-radius: 8px; color: #fff; font: inherit; font-weight: 700; text-align: left; cursor: pointer; line-height: 1.35 }
  #witness .wn-offer:hover:not(:disabled) { border-color: #3a7abf }
  #witness .wn-offer:disabled { opacity: .5; cursor: default }
  #witness .wn-offer[data-chosen="true"] { border-color: #ffc428; background: #2a2410 }
  #witness .wn-pending { margin: 0; color: #bbb; font-size: .9em }
  #witness .wn-answers { display: grid; grid-template-columns: 1fr 1fr; gap: 8px }
  #witness .wn-answers button { padding: 10px; border: 2px solid transparent; border-radius: 8px; color: #fff; font: inherit;
    font-weight: 800; cursor: pointer }
  #witness .wn-answers button[data-answer="yes"] { background: #1f5a2c }
  #witness .wn-answers button[data-answer="no"] { background: #6a2020 }
  #witness .wn-answers button[aria-pressed="true"] { border-color: #ffc428 }
  #witness .wn-answers button:disabled { cursor: default; opacity: .5 }
  #witness .wn-file { margin: 0; padding: 0; list-style: none; display: grid; gap: 6px }
  #witness .wn-file li { display: flex; gap: 8px; align-items: baseline; line-height: 1.35 }
  #witness .wn-file li:last-child { color: #fff; font-weight: 600 }
  #witness .wn-file b { flex: none; min-width: 1.2em; color: #999 }
  #witness .wn-answer { flex: none; padding: 1px 8px; border-radius: 5px; font-size: .85em; font-weight: 800 }
  #witness .wn-answer[data-answer="yes"] { background: #3cc85a; color: #000 }
  #witness .wn-answer[data-answer="no"] { background: #e64040; color: #fff }
  #witness .wn-answer[data-answer="none"] { background: #555; color: #fff }
  #witness .wn-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; max-width: 760px; margin-inline: auto }
  @container party-content (max-width: 380px) { #witness .wn-grid { grid-template-columns: repeat(3, minmax(0, 1fr)) } }
  #witness .wn-card { position: relative; padding: 0; background: #1e1e1e; border: 2px solid #333; border-radius: 6px;
    overflow: hidden; color: #ccc; transition: border-color .15s, opacity .15s }
  #witness .wn-art { display: block; width: 100%; padding: 0; border: 0; background: transparent; color: inherit;
    font: inherit; text-align: center; cursor: pointer }
  #witness .wn-art:disabled { cursor: default }
  #witness .wn-card img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: cover; background: #000 }
  #witness .wn-card span { display: block; padding: 4px 5px; font-size: .75em; font-weight: 700; line-height: 1.25;
    overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden }
  #witness .wn-card[data-picked="true"] { border-color: #3a7abf; box-shadow: 0 0 0 2px #3a7abf; background: #16263a; color: #fff }
  #witness .wn-card:is([data-cut="true"], [data-cleared="true"]) img { opacity: .3; filter: grayscale(1) }
  #witness .wn-card[data-full="true"] .wn-art { opacity: .55 }
  #witness .wn-card[data-spotlight="true"] { border-color: #ffc428; box-shadow: 0 0 0 2px #ffc428 }
  #witness .wn-card[data-target="true"] { border-color: #e64040; box-shadow: 0 0 0 2px #e64040 }
  #witness .wn-card[data-guess="true"] { border-color: #ffc428; box-shadow: 0 0 0 2px #ffc428 }
  #witness .wn-mark { position: absolute; top: 68%; left: 4px; transform: translateY(-50%);
    max-width: calc(100% - 8px); box-sizing: border-box;
    padding: 2px 4px; border-radius: 5px; background: #3a7abf; color: #fff; font-size: .72em;
    font-weight: 800; line-height: 1.3; pointer-events: none }
  #witness .wn-mark[data-kind="cut"] { background: #444 }
  #witness .wn-mark[data-kind="innocent"] { background: #3cc85a; color: #000 }
  #witness .wn-mark[data-kind="target"] { background: #e64040 }
  #witness .wn-mark[data-kind="guess"] { background: #ffc428; color: #000 }
  #witness .wn-lock { position: sticky; bottom: 8px; display: block; width: 100%; max-width: 760px; margin: 10px auto 0;
    padding: 12px; background: #2a6a2a; border: none; border-radius: 8px; color: #fff; font: inherit; font-weight: 700;
    cursor: pointer; box-shadow: 0 2px 10px rgba(0, 0, 0, .6) }
  #witness .wn-lock:hover:not(:disabled) { background: #3a8a3a }
  #witness .wn-lock:disabled { background: #444; cursor: default }
  #witness .wn-lock[data-locked="true"]:disabled { background: #1d3a1d; color: #bfe8bf }
  #witness .wn-result { margin: 12px 0 0; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; line-height: 1.5 }
  #witness .wn-result[hidden] { display: none }
  @media (min-width: 761px) {
    @container party-content (min-width: 500px) {
      #witness .wn-grid { grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 6px; max-width: 560px }
      #witness .wn-lock { max-width: 560px }
      #witness .wn-card .pp-zoom-btn { width: 24px; height: 24px; right: 3px; top: 3px }
    }
    @container party-content (min-width: 720px) {
      #witness .wn-workspace:has(.wn-file-shelf:not([hidden])) { display: grid;
        grid-template-columns: minmax(0, 1fr) minmax(0, min(32%, 260px)); grid-template-areas: "lineup file";
        gap: 14px; align-items: start }
      #witness .wn-lineup-shelf { grid-area: lineup; min-width: 0 }
      #witness .wn-file-shelf { grid-area: file; min-width: 0; padding: 10px; border: 1px solid #2a2a2a;
        background: #1a1a1a; border-radius: 8px }
    }
  }
</style>
<section id="witness" class="party-panel" hidden aria-label="Witness">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Witness</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="wn-secret" hidden></div>
    <div class="wn-offers" hidden></div>
    <div class="wn-result" hidden></div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="wn-rules"></ol>
    <h4>Scoring</h4>
    <ul class="wn-scoring"></ul>
  </div>
  <div class="wn-workspace">
    <section class="pp-shelf wn-file-shelf" hidden>
      <h3>The witness says</h3>
      <ol class="wn-file"></ol>
    </section>
    <section class="pp-shelf wn-lineup-shelf" hidden>
      <h3>The lineup</h3>
      <div class="wn-grid"></div>
      <button type="button" class="wn-lock" hidden>Lock in</button>
    </section>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('witness');
  const { chip, setText } = Party;
  const secret = panel.querySelector('.wn-secret');
  const offersBox = panel.querySelector('.wn-offers');
  const result = panel.querySelector('.wn-result');
  const fileShelf = panel.querySelector('.wn-file-shelf');
  const file = panel.querySelector('.wn-file');
  const lineupShelf = panel.querySelector('.wn-lineup-shelf');
  const grid = panel.querySelector('.wn-grid');
  const lock = panel.querySelector('.wn-lock');
  let view = null;
  let offerCycle = '', selectedQuestion = null;

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const item = (...parts) => {
    const li = document.createElement('li');
    li.append(...parts);
    return li;
  };
  const list = numbers => numbers.slice(0, -1).join(', ') + ' and then ' + numbers[numbers.length - 1];

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.cuts, view.questions]);
    const rules = panel.querySelector('.wn-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    const scoring = view.scoring;
    rules.replaceChildren(
      item('Everyone sees a ', bold('lineup of 12'), ' anime characters. One player, the ', bold('witness'),
           ', secretly knows which is the ', bold('target'), '.'),
      item('The witness picks ', bold(view.questions + ' questions'), ' about personality, one at a time, and answers ',
           bold('yes or no'), '.'),
      item('After each of the first ' + view.cuts.length + ' answers, secretly ', bold('select the suspects to keep'), ': ',
           list(view.cuts.map((_, index) => 12 - view.cuts.slice(0, index + 1).reduce((sum, count) => sum + count, 0))),
           '. Unselected suspects are ruled out. An unfinished selection keeps your previous shortlist.'),
      item('For example, if the witness says YES to keeping a secret, select characters who seem trustworthy.'),
      item('A portrait ', bold('everyone'), ' rules out is checked. If it’s the target, the case ends early.'),
      item('After the last answer, ', bold('name the target'), ' from the unconfirmed suspects. You can reconsider your own earlier exclusions.'));
    panel.querySelector('.wn-scoring').replaceChildren(
      item(bold('Keep the target:'), ' +' + pointsText(scoring.safe) + ' for each completed selection while the target stays in your shortlist (up to '
        + pointsText(view.cuts.length * scoring.safe) + ').'),
      item(bold('Naming the target:'), ' +' + pointsText(scoring.named) + '.'),
      item(bold('The witness:'), ' Points depend on the share of guessers who name the target. Late arrivals count only if they make a final guess.'),
      item(scoring.share_tiers + ' points.'));
  }

  // ── the witness's secret and questions ──
  function renderSecret() {
    const target = view.secret;
    secret.hidden = !target;
    if (!target) return;
    const key = JSON.stringify(target);
    if (secret.dataset.key === key) return;
    secret.dataset.key = key;
    const image = Object.assign(document.createElement('img'), { src: target.cover, alt: '' });
    const text = document.createElement('div');
    text.append(Object.assign(document.createElement('small'), { textContent: 'Your target · Suspect ' + target.letter }),
                bold(target.name), Object.assign(document.createElement('span'), { textContent: target.anime }));
    secret.replaceChildren(image, text, Party.zoomButton(target));
  }

  function renderOffers() {
    const asking = Boolean(view.can_ask) && (view.offers || []).length > 0;
    offersBox.hidden = !asking;
    if (!asking) { offerCycle = ''; selectedQuestion = null; return; }
    const pending = view.pending;
    const cycle = JSON.stringify([view.game, view.turn, view.role_revision, view.asked.length, view.offers]);
    if (cycle !== offerCycle) {
      offerCycle = cycle;
      selectedQuestion = pending?.id ?? null;
    }
    const key = JSON.stringify([cycle, selectedQuestion, pending, view.phase === 'ask', socket.connected]);
    if (offersBox.dataset.key === key) return;
    offersBox.dataset.key = key;
    const next = view.asked.length + 1;
    const heading = Object.assign(document.createElement('span'), { className: 'wn-label',
      textContent: 'Choose one question · ' + next + ' of ' + view.questions });
    offersBox.replaceChildren(heading, ...view.offers.map(offer => {
      const button = Object.assign(document.createElement('button'), { type: 'button', className: 'wn-offer', textContent: offer.text });
      button.dataset.chosen = selectedQuestion === offer.id;
      button.disabled = !socket.connected;
      button.setAttribute('aria-pressed', String(selectedQuestion === offer.id));
      button.onclick = () => {
        selectedQuestion = offer.id;
        renderOffers();
        offersBox.querySelector('.wn-offer[aria-pressed="true"]').focus({ preventScroll: true });
      };
      return button;
    }));
    if (selectedQuestion !== null) {
      const label = Object.assign(document.createElement('span'), { className: 'wn-label',
        textContent: 'Answer the selected question' + (view.phase === 'ask' ? '' : ' · shown after the cut') });
      const answers = document.createElement('div');
      answers.className = 'wn-answers';
      for (const [answer, text] of [['yes', 'Yes'], ['no', 'No']]) {
        const button = Object.assign(document.createElement('button'), { type: 'button', textContent: text });
        button.dataset.answer = answer;
        button.disabled = !socket.connected;
        button.setAttribute('aria-pressed', pending?.id === selectedQuestion && pending.answer === answer);
        button.onclick = () => Party.send({ question: selectedQuestion, choice: answer });
        answers.append(button);
      }
      offersBox.append(label, answers);
    }
    if (pending && selectedQuestion !== pending.id) {
      offersBox.append(Object.assign(document.createElement('p'), { className: 'wn-pending',
        textContent: 'Current answer ready: ' + pending.text + ' · ' + pending.answer.toUpperCase() }));
    }
  }

  // ── what the witness has said ──
  function renderFile() {
    const asked = view.asked || [];
    fileShelf.hidden = !(view.lineup || []).length || !asked.length;
    if (fileShelf.hidden) return;
    const key = JSON.stringify([asked, view.questions]);
    if (file.dataset.key === key) return;
    file.dataset.key = key;
    const rows = [];
    for (let number = 1; number <= asked.length; number++) {
      const entry = asked[number - 1];
      const li = document.createElement('li');
      li.append(Object.assign(document.createElement('b'), { textContent: number }));
      const tag = Object.assign(document.createElement('span'), { className: 'wn-answer',
        textContent: entry.answer === 'yes' ? 'YES' : entry.answer === 'no' ? 'NO' : 'NO ANSWER' });
      tag.dataset.answer = entry.answer || 'none';
      li.append(Object.assign(document.createElement('span'), { textContent: entry.text || 'The witness ran out of time.' }), tag);
      rows.push(li);
    }
    file.replaceChildren(...rows);
  }

  // ── the lineup ──
  function renderLineup() {
    const portraits = view.lineup || [];
    lineupShelf.hidden = !portraits.length;
    const tapping = Boolean(view.can_cut || view.can_guess);
    lock.hidden = !tapping;
    if (lineupShelf.hidden) return;
    const picks = view.own_picks || [];
    const need = view.need || 0;
    const cutRound = new Map();
    (view.own_cuts || []).forEach((places, index) => places.forEach(place => cutRound.set(place, index + 1)));
    const full = view.can_cut && picks.length >= need;
    const reveal = view.reveal;
    const spotlight = view.spotlight;
    const heading = view.can_cut ? 'Keep ' + need + ' likely suspects · ' + picks.length + '/' + need + ' selected'
      : view.can_guess ? 'Tap the one you think did it' : view.role === 'witness' ? 'The lineup · your target is marked' : 'The lineup';
    setText(lineupShelf.querySelector('h3'), heading);
    setText(lock, view.locked ? 'Locked in · change a pick to unlock'
      : view.can_cut ? (picks.length < need ? 'Select ' + (need - picks.length) + ' more to keep' : 'Keep these ' + need + ' suspects')
      : picks.length ? 'Lock in your guess' : 'Pick the target');
    lock.dataset.locked = Boolean(view.locked);
    lock.disabled = !socket.connected || view.locked || picks.length !== (view.can_cut ? need : 1);
    const secretPlace = view.secret ? view.secret.place : null;
    const key = JSON.stringify([portraits, picks, view.own_cuts, view.keep_options, view.can_cut, view.can_guess, full, secretPlace, reveal, view.own_guess,
      spotlight, view.revealing_guesses, socket.connected]);
    if (grid.dataset.key === key) return;
    grid.dataset.key = key;
    grid.replaceChildren(...portraits.map(portrait => {
      const place = portrait.place;
      const box = document.createElement('article');
      box.className = 'wn-card';
      const picked = picks.includes(place);
      const cutIn = cutRound.get(place);
      const spotlit = spotlight?.place === place;
      const innocent = portrait.cleared || (spotlit && spotlight.verdict === 'innocent');
      const target = portrait.target || place === secretPlace || (spotlit && spotlight.verdict === 'culprit');
      const art = document.createElement('button');
      art.type = 'button';
      art.className = 'wn-art';
      const eligible = !view.can_cut || view.keep_options.includes(place);
      const blocked = (view.can_cut && (!eligible || (full && !picked))) || (view.can_guess && portrait.cleared);
      art.disabled = !socket.connected || (tapping && blocked);
      if (tapping) {
        art.setAttribute('aria-pressed', picked);
        art.setAttribute('aria-label', (picked ? 'Deselect ' : view.can_cut ? 'Keep ' : 'Name ') + portrait.title);
        art.onclick = () => Party.send({ choice: String(place) });
      } else {
        art.setAttribute('aria-label', 'View ' + portrait.title);
        art.onclick = () => Party.preview(portrait);
      }
      box.dataset.picked = picked;
      box.dataset.cut = cutIn !== undefined && !target && !view.can_guess && !view.revealing_guesses;
      box.dataset.cleared = innocent;
      box.dataset.spotlight = spotlit && view.phase !== 'return';
      box.dataset.full = Boolean(full && eligible && !picked);
      box.dataset.target = target;
      box.dataset.guess = reveal != null && view.own_guess === place;
      const image = Object.assign(document.createElement('img'), { src: portrait.cover, alt: portrait.title, loading: 'lazy' });
      const name = Object.assign(document.createElement('span'), { textContent: portrait.name ? portrait.letter + ' · ' + portrait.name : portrait.title });
      art.append(image, name);
      box.append(art, Party.zoomButton(portrait));
      let mark = null;
      if (target) mark = ['target', 'Target'];
      else if (innocent) mark = ['innocent', 'Confirmed innocent'];
      else if (picked) mark = [view.can_guess ? 'guess' : 'pick', view.can_guess ? 'Guess' : 'Keep'];
      else if (cutIn !== undefined) mark = ['cut', view.can_guess ? 'You ruled out' : 'Ruled out · ' + cutIn];
      if (mark) {
        const label = Object.assign(document.createElement('div'), { className: 'wn-mark', textContent: mark[1] });
        label.dataset.kind = mark[0];
        box.append(label);
      }
      return box;
    }));
  }
  lock.onclick = () => {
    if (!lock.disabled && (view?.can_cut || view?.can_guess)) Party.send({ choice: 'done' });
  };

  function renderResult() {
    const reveal = view.reveal;
    result.hidden = !(reveal && ['reveal', 'lineup_reveal'].includes(view.phase));
    if (result.hidden) return;
    const key = JSON.stringify([reveal, view.own_points, view.role, view.own_cuts, view.own_safe_cuts, view.own_guess, view.awards, view.colors]);
    if (result.dataset.key === key) return;
    result.dataset.key = key;
    const parts = ['The target was ', bold(reveal.name), ' (' + reveal.anime + '). '];
    if (reveal.caught) parts.push('Everyone ruled them out, so the case ended early. ');
    if (view.role === 'guesser') {
      const cutIn = (view.own_cuts || []).findIndex(places => places.includes(reveal.place));
      if (cutIn >= 0) parts.push('You ruled them out after question ' + (cutIn + 1) + '. ');
      parts.push('Kept the target for ' + view.own_safe_cuts + ' completed selections (+' + pointsText(view.own_safe_cuts * view.scoring.safe) + '). ');
      parts.push(view.own_guess === reveal.place ? 'Correct final guess (+' + pointsText(view.scoring.named) + ')!' : reveal.caught ? '' : 'Your final guess was incorrect or missing.');
    } else if (view.role === 'witness' && !reveal.caught) {
      const names = reveal.named_by;
      parts.push(names.length + ' of ' + reveal.guessers + ' guessers named the target (+' + pointsText(view.own_points || 0) + ' for you).');
    }
    if ((view.awards || []).length) {
      parts.push(document.createElement('br'), ...view.awards.map(award => chip(award.name, award.name + ' +' + award.points)));
    }
    result.replaceChildren(...parts);
  }

  function render(snapshot) {
    view = snapshot;
    renderRules();
    const witness = view.role === 'witness';
    const titles = { lobby: 'Get ready', waiting: 'Next case', ask: witness ? 'Pick a question' : 'The witness is choosing',
      question: 'Question ' + view.asked.length + ' of ' + view.questions,
      cut: witness ? 'They’re narrowing their lists' : 'Select suspects to keep', spotlight: view.revealing_guesses ? 'Revealing a guess' : 'Everyone ruled out…',
      verdict: view.spotlight?.verdict === 'innocent' ? 'Innocent' : 'The target!', return: 'Innocent',
      guess: witness ? 'They’re naming the target' : 'Who did it?', reveal: 'The target', lineup_reveal: 'Case closed', recap: 'Round scores',
      finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Witness');
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const ready = view.ready + '/' + view.guessing + ' locked in.';
    const late = view.joined_late ? 'You can join at the next open decision. ' : '';
    const spot = view.spotlight;
    const suspect = spot ? 'Suspect ' + spot.letter + ' · ' + spot.name + '. ' : '';
    const named = spot?.named_by || [];
    const guessDetails = named.length ? named.join(', ') + ' named this suspect.' : 'Nobody named this suspect.';
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || view.status || 'The next case starts soon.',
      ask: late + (view.skipped ? view.skipped + ' ' : '') + (witness
        ? 'Only you know the target. Choose one question and answer it. Keep a straight face!'
        : (view.witness || 'The witness') + ' is choosing a question…'),
      question: (view.asked.at(-1)?.answer ? 'The witness has answered.' : 'The witness ran out of time.') + ' The next selection begins shortly.',
      cut: late + (witness
        ? (view.pending ? 'Your next answer is ready; you can change it. ' : 'Choose your next question while they select. ') + ready
        : view.can_cut ? 'Tap the characters that best fit the answer. Select your full shortlist before time runs out. You can revise it after locking in. ' + ready : ready),
      spotlight: (view.joined_late && !view.revealing_guesses ? late : '') + suspect + (view.revealing_guesses ? (named.length ? guessDetails + ' Is it the target?' : 'One last suspect steps forward.')
        : 'Everyone ruled this one out. Is it the target?'),
      verdict: suspect + (view.revealing_guesses ? guessDetails : 'Everyone ruled this one out.'),
      return: suspect + (view.revealing_guesses ? guessDetails : 'Everyone ruled this one out.'),
      guess: late + (witness ? ready : 'Name any unconfirmed suspect. You can reconsider your own earlier exclusions. ' + ready),
      reveal: '', recap: 'Round ' + view.round, finished: '',
    }[view.phase] || '';
    setText(panel.querySelector('.pp-info'), info);
    renderSecret();
    renderOffers();
    renderResult();
    renderFile();
    renderLineup();
  }

  Party.register('witness', {
    panel, render, title: 'Witness',
    acting: v => (v.can_ask && v.phase === 'ask') || ((v.can_cut || v.can_guess) && !v.locked),
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
