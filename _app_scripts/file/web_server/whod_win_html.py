"""Who'd Win? on the player page: the challenger's secret prompt and hand, the answering side's keep-or-swap or
counter-pick (seeing the challenger's character, never the prompt), voting, the fighters' buttons for making their
character act up on the TV, and the result (shared parts in party_html). The page only ever gets text: the character
pictures come straight from AniDB, sent with no referrer, as AniDB refuses other sites'."""

HTML = r"""
<style>
  #whod-win .ww-prompt { margin-top: 12px; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; font-size: 1.15em; font-weight: 700; line-height: 1.3; overflow-wrap: break-word }
  #whod-win .ww-kicker { color: #ffd23c; font-family: 'Arial Black', 'Segoe UI Black', sans-serif; font-weight: 900;
    letter-spacing: .02em }
  #whod-win .ww-prompt[data-secret="true"] .ww-rest { color: #888 }
  #whod-win .ww-prompt small { display: block; margin-top: 4px; color: #999; font-size: .72em; font-weight: 600 }
  #whod-win .ww-step { margin: 12px 0 6px; color: #bbb; font-size: .9em }
  #whod-win .ww-hand { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 6px }
  #whod-win .ww-hand .ww-name { font-size: .82em }
  #whod-win .ww-hand .ww-series { font-size: .66em }
  #whod-win .ww-card { position: relative; display: flex; flex-direction: column; box-sizing: border-box;
    min-width: 0; width: 100%; padding: 0; overflow: hidden; background: #111; border: 2px solid #333;
    border-radius: 8px; color: #fff; font: inherit; text-align: center }
  #whod-win .ww-card:has(.ww-card-action) { transition: border-color .15s, background .15s, transform .1s }
  #whod-win .ww-card:has(.ww-card-action:active:not(:disabled)) { transform: scale(.98) }
  #whod-win .ww-card:has(.ww-card-action:disabled) { opacity: .6 }
  #whod-win .ww-card-action { position: absolute; z-index: 1; inset: 0; border: 0; background: transparent; cursor: pointer }
  #whod-win .ww-card-action:disabled { cursor: default }
  #whod-win .ww-card-action:focus-visible { outline-offset: -3px }
  #whod-win .ww-card[data-selected="true"] { border-color: #3a7abf; background: #1a2e45; opacity: 1;
    box-shadow: 0 0 0 2px #3a7abf }
  #whod-win .ww-pic { position: relative; aspect-ratio: 3 / 4; background: #fff }
  #whod-win .ww-pic img { position: absolute; inset: 4%; width: 92%; height: 92%; object-fit: contain }
  #whod-win .ww-pic[data-missing="true"] img { display: none }
  #whod-win .ww-pic .pp-zoom-btn { position: absolute; z-index: 2; right: 4px; top: auto; bottom: 4px }
  #whod-win .ww-badge { display: block; width: fit-content; margin-bottom: 6px; padding: 2px 6px; background: #ffc428;
    border-radius: 4px; color: #000; font-size: .7em; font-weight: 800; letter-spacing: .03em }
  #whod-win .ww-caption { padding: 6px 6px 7px; background: #000; line-height: 1.2 }
  #whod-win .ww-name { display: block; font-weight: 700; overflow-wrap: break-word }
  #whod-win .ww-series { display: block; margin-top: 2px; color: #aaa; font-size: .75em; overflow-wrap: break-word }
  @container party-content (min-width: 720px) { #whod-win .ww-hand .ww-pic { aspect-ratio: 1 / 1 } }
  @container party-content (max-width: 719px) {
    #whod-win .ww-hand { grid-template-columns: repeat(3, minmax(0, 1fr)) }
    #whod-win .ww-hand[data-keep="true"] > :first-child { grid-column: 1 / -1; grid-template-columns: 30% 1fr;
      display: grid; align-items: center }
    #whod-win .ww-hand[data-keep="true"] > :first-child .ww-caption { height: 100%; display: grid; align-content: center;
      padding: 10px 12px; text-align: left }
    #whod-win .ww-hand[data-keep="true"] > :first-child .ww-name { font-size: 1.05em }
    #whod-win .ww-hand[data-keep="true"] > :first-child .ww-series { font-size: .8em }
  }
  #whod-win .ww-lock { position: sticky; bottom: 10px; display: block; width: 100%; margin-top: 10px; padding: 12px;
    background: #2a6a2a; border: none; border-radius: 8px; color: #fff; font: inherit; font-size: 1.05em;
    font-weight: 700; cursor: pointer; box-shadow: 0 4px 18px rgba(0, 0, 0, .7) }
  #whod-win .ww-lock:hover:not(:disabled) { background: #3a8a3a }
  #whod-win .ww-lock:disabled { background: #444; cursor: default }
  #whod-win .ww-facing { display: grid; grid-template-columns: minmax(0, 230px) minmax(0, 1fr); gap: 12px; align-items: center }
  #whod-win .ww-facing-card .ww-card { display: grid; grid-template-columns: min(38%, 84px) minmax(0, 1fr); align-items: center }
  #whod-win .ww-facing-card .ww-caption { text-align: left }
  @container party-content (max-width: 480px) { #whod-win .ww-facing { grid-template-columns: minmax(0, 1fr); gap: 6px } }
  #whod-win .ww-facing-note { margin: 0; color: #ccc; font-size: .9em; line-height: 1.45 }
  #whod-win .ww-note { margin: 12px 0 0; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; line-height: 1.45 }
  #whod-win .ww-sides { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin-top: 12px }
  @container party-content (min-width: 720px) { #whod-win .ww-sides { max-width: 440px; margin-inline: auto } }
  #whod-win .ww-fight[data-acting="true"] .ww-pic { aspect-ratio: 1 / 1 }
  #whod-win .ww-side { display: flex; flex-direction: column; gap: 5px; min-width: 0 }
  #whod-win .ww-side-head { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; min-height: 1.6em;
    font-size: .85em }
  #whod-win .ww-side-head small { color: #999 }
  #whod-win .ww-side[data-own="true"] .ww-card { border-style: dashed; border-color: #777 }
  #whod-win .ww-side[data-winner="true"] .ww-card { border: 2px solid #ffc428; box-shadow: 0 0 16px rgba(255, 196, 40, .4) }
  #whod-win .ww-side[data-lost="true"] .ww-card { opacity: .5; transform: scale(.92); animation: ww-lose .45s ease-out }
  @keyframes ww-lose { from { opacity: 1; transform: none } }
  #whod-win .ww-side[data-swept="true"] .ww-card { opacity: .4; transform: scale(.86) rotate(-4deg);
    animation: ww-swept .6s cubic-bezier(.3, 1.4, .5, 1) }
  #whod-win .ww-side:last-child[data-swept="true"] .ww-card { transform: scale(.86) rotate(4deg) }
  @keyframes ww-swept { from { opacity: 1; transform: none } }
  #whod-win .ww-votes { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; color: #aaa; font-size: .8em }
  #whod-win .ww-points { padding: 1px 6px; background: #ffc428; border-radius: 4px; color: #000; font-weight: 800 }
  #whod-win .ww-side[data-lost="true"] .ww-points { background: #555; color: #fff }
  #whod-win .ww-acts { margin-top: 6px }
  #whod-win .ww-act-grid { position: relative; display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 6px }
  #whod-win .ww-act { display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 8px 2px;
    background: #222; border: 1px solid #444; border-radius: 8px; color: #ddd; font: inherit; font-size: .72em;
    cursor: pointer; touch-action: manipulation }
  #whod-win .ww-act span { font-size: 1.9em; line-height: 1.1 }
  #whod-win .ww-act:active:not(:disabled) { background: #1a2e45; border-color: #3a7abf }
  #whod-win .ww-act-grid[data-cooling="true"] .ww-act { opacity: .45 }
  #whod-win .ww-cooldown { height: 4px; margin-top: 6px; overflow: hidden; background: #222; border-radius: 2px }
  #whod-win .ww-cooldown i { display: block; height: 100%; width: 100%; background: #3a7abf; transform-origin: left;
    transform: scaleX(0) }
  #whod-win .ww-act-grid[data-cooling="true"] + .ww-cooldown i { animation: ww-cool var(--ww-cool, 1.2s) linear forwards }
  @keyframes ww-cool { from { transform: scaleX(1) } to { transform: scaleX(0) } }
  #whod-win .ww-result { margin: 12px 0 0; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; line-height: 1.5 }
  #whod-win .ww-result strong { color: #fff }
</style>
<section id="whod-win" class="party-panel" hidden aria-label="Who'd Win?">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Who’d Win?</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <p class="ww-prompt" hidden><span class="ww-kicker">WHO’D</span> <span class="ww-rest"></span><small></small></p>
    <div class="ww-facing-box" hidden>
      <p class="ww-step ww-facing-step"></p>
      <div class="ww-facing"><div class="ww-facing-card"></div><p class="ww-facing-note"></p></div>
    </div>
    <div class="ww-pick" hidden>
      <p class="ww-step ww-pick-step"></p>
      <div class="ww-hand"></div>
      <button type="button" class="ww-lock" disabled>Lock in</button>
    </div>
    <div class="ww-fight" hidden>
      <div class="ww-sides"></div>
      <div class="ww-acts" hidden>
        <p class="ww-step">Make your character act up on the screen:</p>
        <div class="ww-act-grid"></div>
        <div class="ww-cooldown" aria-hidden="true"><i></i></div>
      </div>
    </div>
    <div class="ww-result" hidden></div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol>
      <li>Each matchup, a challenger gets a <strong>secret prompt</strong>, like “Who’d make the best
        babysitter?”, and picks an anime character for it.</li>
      <li>The <strong>champion</strong> sees that character, but not the prompt, and keeps their own or swaps it.
        With no champion, the next player picks a counter.</li>
      <li>Then the screen reveals it all. The two <strong>argue it out</strong> loud while everyone else
        <strong>votes</strong>, and can make their characters act up on the screen.</li>
      <li>The winner stays on as champion.<span class="ww-rule-reign"></span></li>
      <li>Join any time: you vote straight away and get a turn this round.</li>
    </ol>
    <h4>Scoring</h4>
    <ul class="ww-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('whod-win');
  const { chip, setText } = Party;
  const promptBox = panel.querySelector('.ww-prompt');
  const facingBox = panel.querySelector('.ww-facing-box');
  const pickBox = panel.querySelector('.ww-pick');
  const hand = pickBox.querySelector('.ww-hand');
  const lock = pickBox.querySelector('.ww-lock');
  const fight = panel.querySelector('.ww-fight');
  const sides = fight.querySelector('.ww-sides');
  const actsBox = fight.querySelector('.ww-acts');
  const actGrid = actsBox.querySelector('.ww-act-grid');
  const result = panel.querySelector('.ww-result');
  const RESULT_DELAY = 1300;      // the TV's beat and slam before the votes show
  const ACTS = { flip: ['↔️', 'Flip'], lunge: ['👊', 'Lunge'], shake: ['〰️', 'Shake'], spin: ['🌀', 'Spin'],
    flex: ['💪', 'Flex'], anger: ['💢', 'Anger'], sweat: ['💧', 'Sweat'], sparkle: ['✨', 'Sparkle'],
    shock: ['❗', 'Shock'], menace: ['ゴ', 'Menace'] };
  let view = null;
  let selected = null;            // the card picked but not locked in yet ("keep" to keep)
  let resultAt = 0;               // when this result came in
  let resultTimer = null;
  let coolUntil = 0;              // the fighter's buttons rest until then
  let coolTimer = null;

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const wins = count => count + (count === 1 ? ' win' : ' wins');

  function cardTile(card, { button = false, badge = '' } = {}) {
    const element = document.createElement('div');
    element.className = 'ww-card';
    const pic = Object.assign(document.createElement('div'), { className: 'ww-pic' });
    const image = document.createElement('img');
    image.referrerPolicy = 'no-referrer';         // before the address: AniDB refuses other sites' referrers
    image.alt = card.name;
    image.decoding = 'async';
    image.onerror = () => { pic.dataset.missing = true; };
    image.src = card.image;
    pic.append(image, Party.zoomButton({ cover: card.image, title: card.name + ' (' + card.series + ')' }));
    const caption = Object.assign(document.createElement('div'), { className: 'ww-caption' });
    if (badge) caption.append(Object.assign(document.createElement('span'), { className: 'ww-badge', textContent: badge }));
    caption.append(Object.assign(document.createElement('span'), { className: 'ww-name', textContent: card.name }),
      Object.assign(document.createElement('span'), { className: 'ww-series', textContent: card.series }));
    element.append(pic, caption);
    if (button) {
      const action = Object.assign(document.createElement('button'), { type: 'button', className: 'ww-card-action' });
      element.append(action);
    }
    return element;
  }

  function renderRules() {
    setText(panel.querySelector('.ww-rule-reign'),
      view.reign ? ' A champion steps down undefeated after ' + wins(view.reign) + ' in a row.' : '');
    const list = panel.querySelector('.ww-scoring');
    const scoring = JSON.stringify(view.scoring);
    if (list.dataset.key === scoring) return;
    list.dataset.key = scoring;
    const item = (lead, text) => {
      const li = document.createElement('li');
      li.append(bold(lead), ' ', text);
      return li;
    };
    const { win, sweep, keep, loser, tie } = view.scoring;
    const half = Math.floor(tie / 2);
    const items = [item('Winning:', '+' + pointsText(win)
      + (sweep !== win ? ', or +' + pointsText(sweep) + ' with every vote: a clean sweep.' : '.')
      + (keep ? ' +' + pointsText(keep) + ' more with the character you kept.' : ''))];
    if (loser) items.push(item('Losing:', '+' + pointsText(loser) + ' if anyone voted for you.'));
    items.push(item('A tie:', '+' + pointsText(tie) + ' each'
      + (half !== tie ? ', or ' + (half ? '+' + pointsText(half) : 'nothing') + ' if nobody voted' : '')
      + '. A champion holds the title.'));
    items.push(item('Voting:', 'scores nothing, so vote for who you really think would win.'));
    list.replaceChildren(...items);
  }

  // ── the prompt: the challenger's alone until the reveal ──
  function renderPrompt() {
    const matchup = view.matchup;
    const phase = view.phase;
    promptBox.hidden = !matchup || phase === 'reveal';
    if (promptBox.hidden) return;
    const secret = !matchup.prompt;
    promptBox.dataset.secret = secret;
    setText(promptBox.querySelector('.ww-rest'), secret ? '… ?' : matchup.rest);
    const challenger = matchup.slots[0].name;
    const answering = phase === 'counter' && view.can_pick;
    setText(promptBox.querySelector('small'), !secret ? (phase === 'pick' ? 'Only you can see this prompt.'
      : phase === 'counter' ? 'Only you know the prompt until the reveal.' : '')
      : answering ? 'You don’t get to see the prompt: you find out with everyone at the reveal.'
      : challenger ? 'Only ' + challenger + ' has seen the prompt.' : '');
  }

  // ── the answering side sees the challenger's character (and the challenger sees their own) ──
  function renderFacing() {
    const matchup = view.matchup;
    const card = matchup && view.phase === 'counter' ? matchup.slots[0].card : null;
    facingBox.hidden = !card;
    if (!card) return;
    const own = matchup.slots[0].name === view.you;
    const key = JSON.stringify([card.id, own, view.picker, view.can_pick]);
    if (facingBox.dataset.key === key) return;
    facingBox.dataset.key = key;
    setText(facingBox.querySelector('.ww-facing-step'), own ? 'Your pick:' : matchup.slots[0].name + ' picked:');
    facingBox.querySelector('.ww-facing-card').replaceChildren(cardTile(card));
    setText(facingBox.querySelector('.ww-facing-note'), own
      ? 'Locked in. ' + (view.picker || 'The other side') + ' sees your character, but not the prompt.'
      : view.keep ? 'Keep your character to face it (+' + pointsText(view.scoring.keep) + ' if you win with it), or swap in another.'
      : 'Pick a character to face it. You don’t know the prompt, so pick one you think can take it on anything.');
  }

  // ── picking from a hand ──
  function renderPick() {
    pickBox.hidden = !view.can_pick;
    if (pickBox.hidden) return;
    const choices = [...(view.keep ? [view.keep] : []), ...view.hand];
    if (selected && selected !== 'keep' && !view.hand.some(card => card.id === selected)) selected = null;
    if (selected === 'keep' && !view.keep) selected = null;
    setText(pickBox.querySelector('.ww-pick-step'), view.phase === 'pick' ? 'Pick a character for the prompt:'
      : view.keep ? 'Keep your character, or swap in one of these:' : 'Your counter-pick:');
    hand.dataset.keep = !!view.keep;
    const key = JSON.stringify([view.turn, view.phase, choices.map(card => card.id), selected, socket.connected]);
    if (hand.dataset.key !== key) {
      hand.dataset.key = key;
      hand.replaceChildren(...choices.map((card, index) => {
        const keeping = view.keep && index === 0;
        const id = keeping ? 'keep' : card.id;
        const tile = cardTile(card, { button: true, badge: keeping ? 'YOUR CHAMPION' : '' });
        tile.dataset.selected = selected === id;
        const action = tile.querySelector('.ww-card-action');
        action.setAttribute('aria-pressed', selected === id);
        action.setAttribute('aria-label', (keeping ? 'Keep ' : 'Select ') + card.name + ' (' + card.series + ')');
        action.onclick = () => { selected = id; renderPick(); };
        return tile;
      }));
    }
    hand.querySelectorAll('.ww-card-action').forEach(action => { action.disabled = !socket.connected; });
    const card = selected === 'keep' ? view.keep : view.hand.find(item => item.id === selected);
    lock.disabled = !card || !socket.connected;
    setText(lock, !card ? (view.keep ? 'Tap one to keep or swap' : 'Tap a character') : selected === 'keep'
      ? 'Keep ' + card.name : view.keep ? 'Swap in ' + card.name : 'Lock in ' + card.name);
  }
  lock.onclick = () => {
    if (!view?.can_pick || !selected) return;
    Party.send({ card: selected });
  };

  // ── the fight: votes, actions, then the result ──
  function outcomeShown() {
    return view.phase === 'result' && view.matchup?.outcome && performance.now() - resultAt >= RESULT_DELAY;
  }

  function sideBox(slot, index) {
    const matchup = view.matchup;
    const out = outcomeShown() ? matchup.outcome : null;
    const box = Object.assign(document.createElement('div'), { className: 'ww-side' });
    const head = Object.assign(document.createElement('div'), { className: 'ww-side-head' });
    if (slot.name) head.append(chip(slot.name));
    if (view.side === index) head.append(Object.assign(document.createElement('small'), { textContent: '(you)' }));
    else if (slot.champion && !out) head.append(Object.assign(document.createElement('small'),
      { textContent: slot.streak ? 'champion · ' + wins(slot.streak) : 'champion' }));
    box.dataset.own = view.side === index;
    const voting = view.can_vote;
    const tile = cardTile(slot.card, { button: voting });
    const vote = String(index);
    tile.dataset.selected = view.own_vote === vote;
    if (voting) {
      const action = tile.querySelector('.ww-card-action');
      action.setAttribute('aria-pressed', view.own_vote === vote);
      action.setAttribute('aria-label', 'Vote for ' + slot.card.name);
      action.onclick = () => {
        if (view.can_vote && view.own_vote !== vote) Party.send({ choice: vote });
      };
    }
    box.append(head, tile);
    if (out) {
      const won = out.winner === index, lost = out.winner !== null && !won;
      box.dataset.winner = won;
      box.dataset.lost = lost && !out.sweep;
      box.dataset.swept = lost && out.sweep;
      const votes = Object.assign(document.createElement('div'), { className: 'ww-votes' });
      const names = out.voters[index];
      votes.append(names.length ? (names.length === 1 ? '1 vote' : names.length + ' votes') : 'No votes');
      names.forEach(name => votes.append(chip(name)));
      const points = out.points[index];
      if (points) votes.append(Object.assign(document.createElement('span'), { className: 'ww-points',
        textContent: (won && out.sweep ? 'Clean sweep! +' : '+') + points }));
      box.append(votes);
    } else if (view.own_vote === vote) {
      box.append(Object.assign(document.createElement('div'), { className: 'ww-votes', textContent: 'Your vote' }));
    }
    return box;
  }

  function renderFight() {
    const matchup = view.matchup;
    const showing = matchup && (view.phase === 'vote' || view.phase === 'result') && matchup.slots.every(slot => slot.card);
    fight.hidden = !showing;
    if (!showing) return;
    const key = JSON.stringify([view.turn, view.phase, matchup.slots.map(slot => [slot.name, slot.card.id]),
      view.own_vote, view.can_vote, view.side, outcomeShown(), socket.connected]);
    if (sides.dataset.key !== key) {
      sides.dataset.key = key;
      sides.replaceChildren(...matchup.slots.map(sideBox));
    }
    sides.querySelectorAll('.ww-card-action').forEach(action => { action.disabled = !socket.connected; });
    actsBox.hidden = !view.can_act;
    fight.dataset.acting = !!view.can_act;          // smaller cards: the buttons fit without scrolling
    if (!actGrid.children.length) {
      actGrid.replaceChildren(...view.acts.map(kind => {
        const [icon, label] = ACTS[kind] || ['★', kind];
        const button = Object.assign(document.createElement('button'), { type: 'button', className: 'ww-act' });
        button.append(Object.assign(document.createElement('span'), { textContent: icon }), label);
        button.setAttribute('aria-label', label);
        button.onclick = () => act(kind);
        return button;
      }));
    }
    actGrid.querySelectorAll('button').forEach(button => { button.disabled = !socket.connected; });
  }

  function act(kind) {
    const now = performance.now();
    if (!view?.can_act || now < coolUntil) return;
    const rest = (view.act_cooldown || 1.2) * 1000;
    coolUntil = now + rest;
    Party.send({ choice: kind });
    actGrid.style.setProperty('--ww-cool', rest + 'ms');
    actGrid.dataset.cooling = false;
    void actGrid.offsetWidth;       // restart the bar
    actGrid.dataset.cooling = true;
    clearTimeout(coolTimer);
    coolTimer = setTimeout(() => { actGrid.dataset.cooling = false; }, rest);
  }

  function outcomeText(matchup) {
    const out = matchup.outcome;
    if (out.retired) return out.champion + ' retires undefeated after ' + wins(out.streak) + '!';
    if (out.defended) return out.champion + ' defends the title: ' + wins(out.streak) + ' in a row!';
    if (out.winner !== null) return out.champion + ' is the new champion!';
    if (out.held) return 'A tie! ' + matchup.slots[1].name + ' holds the title.';
    return 'A tie! The title’s still up for grabs.';
  }

  function renderResult() {
    const matchup = view.matchup;
    let parts = null;
    if (outcomeShown() && view.seated) {
      const out = matchup.outcome;
      const side = view.side;
      if (side !== null && side !== undefined) {
        const points = out.points[side];
        const kept = side === out.winner && out.kept_bonus ? ' (with the bonus for keeping your character)' : '';
        parts = out.winner === null ? [bold('A tie!'), points ? ' +' + pointsText(points) + '.' : ' Nobody voted.']
          : out.winner === side && out.sweep ? [bold('Clean sweep!'), ' Every vote went your way: +' + pointsText(points) + kept + '.']
          : out.winner === side ? [bold('You won!'), ' +' + pointsText(points) + kept + '.']
          : points ? [bold('Not this time,'), ' but your votes still earned +' + pointsText(points) + '.']
          : [bold('Not this time.'), ' The room went the other way.'];
        if (out.retired && out.champion === view.you) parts.push(' You retire undefeated: someone else gets a go.');
      } else if (view.own_vote !== null && view.own_vote !== undefined && out.winner !== null) {
        parts = [bold(out.winner === Number(view.own_vote) ? 'You backed the winner.' : 'Your pick lost this one.')];
      }
    }
    result.hidden = !parts;
    if (parts) {
      const key = JSON.stringify([view.turn, parts.map(part => part.textContent ?? part)]);
      if (result.dataset.key !== key) {
        result.dataset.key = key;
        result.replaceChildren(...parts);
      }
    }
  }

  function infoText() {
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const matchup = view.matchup;
    const challenger = matchup?.slots[0]?.name;
    switch (view.phase) {
      case 'lobby': return view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
      case 'waiting': return needMore || view.status || 'The next matchup starts soon.';
      case 'pick':
        if (view.can_pick) return 'You’re the challenger! Pick a character for your secret prompt.';
        return (view.picker || 'The challenger') + ' is picking a character for a secret prompt.';
      case 'counter':
        if (view.can_pick) return view.keep ? 'A challenger! Keep your character or swap it.' : 'Pick a character to face the challenger’s.';
        if (challenger === view.you) return 'Waiting for ' + (view.picker || 'the other side') + ' to answer your pick…';
        return (view.picker || 'The other side') + ' is answering ' + (challenger || 'the challenger') + '’s pick.';
      case 'reveal': return 'Watch the screen!';
      case 'vote': {
        const voted = view.voted + '/' + view.voters + ' in.';
        if (view.can_act) return 'Argue your case out loud! Everyone else is voting. ' + voted;
        if (view.can_vote) return 'Who’d win? Tap one. Tap the other to change your vote until time’s up. ' + voted;
        return 'Everyone’s voting. ' + voted;
      }
      case 'result':
        if (!matchup?.outcome) return 'Watch the screen.';
        return outcomeShown() ? outcomeText(matchup) : 'The votes are in…';
      case 'recap': return 'Round ' + view.round;
      default: return '';
    }
  }

  function render(snapshot, fresh) {
    view = snapshot;
    if (fresh) {
      selected = null;
      clearTimeout(resultTimer);
      if (view.phase === 'result') {
        resultAt = performance.now();
        resultTimer = setTimeout(() => { if (Party.view === view) render(view, false); }, RESULT_DELAY);
      }
    }
    renderRules();
    const matchup = view.matchup;
    const titles = { lobby: 'Get ready', waiting: 'Next matchup', reveal: 'The reveal', result: 'The result',
      recap: 'Round scores', finished: 'Final standings' };
    const heading = view.phase === 'pick' && view.can_pick ? 'Your secret prompt'
      : view.phase === 'counter' && view.can_pick ? (view.keep ? 'Keep or swap?' : 'Pick a counter')
      : titles[view.phase];
    const title = matchup ? 'Matchup ' + matchup.number + (heading ? ' · ' + heading : '') : heading || 'Who’d Win?';
    setText(panel.querySelector('.pp-title'), title);
    setText(panel.querySelector('.pp-info'), infoText());
    renderPrompt();
    renderFacing();
    renderPick();
    renderFight();
    renderResult();
  }

  Party.register('whod_win', {
    panel, render, title: 'Who’d Win?',
    reset: () => { selected = null; clearTimeout(resultTimer); },
    acting: v => v.can_pick || (v.can_vote && !v.own_vote),
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
    sitOutNote: v => v.can_pick ? ' Someone else picks in your place.' : '',
  });
})();
</script>
"""
