"""Casting on the player page: the vote on the show (each with its cast), casting every role, the reveal and the
cast, and at the end the roles you landed (shared parts in party_html)."""

HTML = r"""
<style>
  #casting .cs-shows { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px }
  @container party-content (min-width: 320px) { #casting .cs-shows { grid-template-columns: repeat(3, minmax(0, 1fr)); max-width: 440px; margin-inline: auto } }
  @container party-content (min-width: 700px) { #casting .cs-shows { grid-template-columns: repeat(6, minmax(0, 1fr)); max-width: 760px } }
  #casting .cs-show-wrap { position: relative; min-width: 0 }
  #casting .cs-show { position: relative; display: flex; flex-direction: column; gap: 6px; padding: 6px; width: 100%; height: 100%; background: #1a1a1a;
    border: 2px solid #2a2a2a; border-radius: 8px; color: #ddd; font: inherit; text-align: left; cursor: pointer }
  #casting .cs-show:disabled { cursor: default }
  #casting .cs-show[data-picked="true"] { border-color: #3a7abf; box-shadow: 0 0 0 2px #3a7abf; background: #16263a; color: #fff }
  #casting .cs-show[data-chosen="true"] { border-color: #ffc428; box-shadow: 0 0 0 2px #ffc428 }
  #casting .cs-show[data-out="true"] { opacity: .45 }
  #casting .cs-show-wrap .pp-zoom-btn, #casting .cs-film .pp-zoom-btn { width: 24px; height: 24px }
  #casting .cs-show > img { display: block; width: 100%; aspect-ratio: 7 / 10; object-fit: cover; border-radius: 5px; background: #000 }
  #casting .cs-show b { font-size: .82em; line-height: 1.25; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
    overflow: hidden; overflow-wrap: anywhere }
  #casting .cs-faces { display: flex; flex-wrap: wrap; gap: 3px }
  #casting .cs-faces img { width: 22px; height: 22px; border-radius: 50%; object-fit: cover; object-position: top; background: #000 }
  #casting .cs-faces span { color: #999; font-size: .72em; line-height: 22px }
  #casting .cs-votes { position: absolute; top: 10px; left: 10px; padding: 2px 7px; border-radius: 5px; background: #ffc428;
    color: #000; font-size: .75em; font-weight: 800 }
  #casting .cs-workspace { display: grid; gap: 10px }
  #casting .cs-roles { margin: 0; padding: 0; list-style: none; display: grid; gap: 6px; min-width: 0; align-content: start }
  @container party-content (min-width: 320px) { #casting .cs-roles { grid-template-columns: repeat(2, minmax(0, 1fr)) } }
  @container party-content (min-width: 700px) {
    #casting .cs-workspace:has(.cs-palette:not([hidden])) { grid-template-columns: minmax(0, 1fr) minmax(0, 235px); align-items: start }
    #casting .cs-workspace .cs-palette { position: sticky; top: 12px; bottom: auto; margin-top: 0; align-self: start }
  }
  #casting .cs-role-wrap { position: relative; min-width: 0 }
  #casting .cs-role { display: flex; align-items: center; gap: 8px; width: 100%; height: 100%; padding: 5px; background: #1a1a1a;
    border: 2px solid #2a2a2a; border-radius: 8px; color: #ddd; font: inherit; text-align: left; cursor: pointer }
  #casting .cs-role:disabled { cursor: default }
  #casting .cs-role[data-selected="true"] { border-color: #ffc428; background: #2a2410 }
  #casting .cs-role[data-mine="true"] { border-color: #3a7abf }
  #casting .cs-role > img { flex: none; width: 48px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #casting .cs-role-wrap .pp-zoom-btn { left: 31px; right: auto; top: 8px; width: 24px; height: 24px }
  @container party-content (min-width: 460px) {
    #casting .cs-role > img { width: 60px }
    #casting .cs-role-wrap .pp-zoom-btn { left: 43px }
  }
  #casting .cs-role-text { flex: 1; min-width: 0 }
  #casting .cs-role-text strong { display: block; font-size: .9em; line-height: 1.2; overflow-wrap: anywhere }
  #casting .cs-role-text small { color: #999; font-size: .75em; font-weight: 700; letter-spacing: .04em; text-transform: uppercase }
  #casting .cs-slot { display: block; margin-top: 4px; max-width: 100% }
  #casting .cs-slot .pp-chip { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
  #casting .cs-empty { color: #777; font-size: .85em }
  #casting .cs-palette { position: sticky; bottom: 44px; padding: 10px; background: #141414; border: 1px solid #333;
    border-radius: 10px; box-shadow: 0 -2px 12px rgba(0, 0, 0, .6) }
  #casting .cs-palette[hidden] { display: none }
  #casting .cs-active-role { display: flex; position: relative; align-items: center; gap: 8px; margin-bottom: 8px; color: #ddd; font-size: .9em }
  #casting .cs-active-role img { width: 48px; aspect-ratio: 2 / 3; object-fit: cover; flex: none; border-radius: 4px }
  #casting .cs-active-role .pp-zoom-btn { left: 24px; top: 2px; right: auto; width: 24px; height: 24px }
  @container party-content (min-width: 460px) {
    #casting .cs-active-role img { width: 56px }
    #casting .cs-active-role .pp-zoom-btn { left: 32px }
  }
  #casting .cs-active-role strong { display: block; overflow-wrap: anywhere }
  #casting .cs-active-role small { display: block; margin-top: 3px; color: #aaa }
  #casting .cs-players { display: flex; flex-wrap: wrap; gap: 6px; max-height: min(30vh, 210px); overflow-y: auto }
  #casting .cs-player { padding: 0; border: 2px solid transparent; border-radius: 7px; background: none; font: inherit; cursor: pointer }
  #casting .cs-player .pp-chip { display: block; padding: 5px 10px; font-size: .95em }
  #casting .cs-player[data-used="true"] { opacity: .5 }
  #casting .cs-player[data-here="true"] { border-color: #ffc428; opacity: 1 }
  #casting .cs-player:disabled { cursor: default }
  #casting .cs-lock { display: block; width: 100%; margin-top: 10px; padding: 12px; background: #2a6a2a; border: none;
    border-radius: 8px; color: #fff; font: inherit; font-weight: 700; cursor: pointer }
  #casting .cs-lock:disabled { background: #444; cursor: default }
  #casting .cs-lock[data-locked="true"]:disabled { background: #1d3a1d; color: #bfe8bf }
  #casting .cs-result { margin: 12px 0 0; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; line-height: 1.5 }
  #casting .cs-result[hidden] { display: none }
  #casting .cs-now { display: flex; gap: 12px; align-items: center }
  #casting .cs-now img { flex: none; width: 64px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 5px; background: #000 }
  #casting .cs-now strong { display: block; font-size: 1.15em }
  #casting .cs-score strong { display: inline }
  #casting .cs-score[data-earned="true"] strong { color: #9de59b }
  #casting .cs-films { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px }
  #casting .cs-film { position: relative; margin: 0; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 6px; overflow: hidden }
  #casting .cs-film img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: cover; background: #000 }
  #casting .cs-film figcaption { padding: 4px 6px; font-size: .75em; line-height: 1.3 }
  #casting .cs-film figcaption span { display: block; color: #999 }
  #casting .cs-film[data-best="true"] { border-color: #ffc428 }
  #casting .cs-film figcaption .cs-credit-votes { margin-top: 3px; color: #ddd; font-weight: 600 }
  #casting .cs-film[data-best="true"] .cs-credit-votes { color: #ffc428 }
  @container party-content (min-width: 320px) and (max-width: 699px) {
    #casting .cs-shows { max-width: 390px }
    #casting .cs-palette { padding: 8px }
    #casting .cs-active-role { margin-bottom: 6px }
    #casting .cs-active-role img { width: 44px }
    #casting .cs-active-role .pp-zoom-btn { left: 20px }
    #casting .cs-players { gap: 4px }
    #casting .cs-lock { margin-top: 8px; padding: 9px }
  }
  @container party-content (max-width: 400px) {
    #casting .cs-active-role img { width: 38px }
    #casting .cs-active-role .pp-zoom-btn { left: 14px }
    #casting .cs-player .pp-chip { padding: 4px 8px }
  }
</style>
<section id="casting" class="party-panel" hidden aria-label="Casting">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Casting</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="cs-result" hidden></div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="cs-rules"></ol>
    <h4>Scoring</h4>
    <ul class="cs-scoring"></ul>
  </div>
  <section class="pp-shelf cs-vote-shelf" hidden>
    <h3>Pick the show to cast</h3>
    <div class="cs-shows"></div>
  </section>
  <section class="pp-shelf cs-cast-shelf" hidden>
    <h3>The roles</h3>
    <div class="cs-workspace">
      <ol class="cs-roles"></ol>
      <div class="cs-palette" hidden>
        <div class="cs-active-role"></div>
        <div class="cs-players"></div>
        <button type="button" class="cs-lock">Lock in</button>
      </div>
    </div>
  </section>
  <section class="pp-shelf cs-film-shelf" hidden>
    <h3>Your roles</h3>
    <div class="cs-films"></div>
  </section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('casting');
  const { chip, setText } = Party;
  const result = panel.querySelector('.cs-result');
  const voteShelf = panel.querySelector('.cs-vote-shelf');
  const shows = panel.querySelector('.cs-shows');
  const castShelf = panel.querySelector('.cs-cast-shelf');
  const rolesList = panel.querySelector('.cs-roles');
  const palette = panel.querySelector('.cs-palette');
  const activeRole = palette.querySelector('.cs-active-role');
  const players = panel.querySelector('.cs-players');
  const lock = panel.querySelector('.cs-lock');
  const filmShelf = panel.querySelector('.cs-film-shelf');
  const films = panel.querySelector('.cs-films');
  let view = null;
  let selected = 0, localCast = null, castKey = '', tappedAt = 0;

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const item = (...parts) => {
    const li = document.createElement('li');
    li.append(...parts);
    return li;
  };
  const image = (src, alt = '') => Object.assign(document.createElement('img'), { src, alt, loading: 'lazy' });
  const myName = () => (view.standings || []).find(entry => entry.you)?.name;

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.wildcard]);
    const rules = panel.querySelector('.cs-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    rules.replaceChildren(
      item('Everyone votes on ', bold('one of six anime'), ': three popular, two less so, one obscure.'),
      item('Then everyone secretly ', bold('casts the players'), ' as its characters, one role each, ', bold('yourself included'), '.'),
      item('Joining late? Vote for the show. If the cast is already set, you can still cast the existing players and score for agreeing with the group.'),
      item('Each role goes to whoever ', bold('most people'), ' cast in it, clearest first. A tie is a ', bold('coin flip'), '.'),
      ...(view.wildcard ? [item('The last role is a ', bold('wildcard'), ': someone from deeper in the cast.')] : []));
    panel.querySelector('.cs-scoring').replaceChildren(
      item(bold('Each role you cast like the group:'), ' +' + pointsText(view.scoring.agree) + '.'),
      item(bold('Landing the role you cast yourself in:'), ' +' + pointsText(view.scoring.yourself) + '.'));
  }

  // ── the vote ──
  function pickShown() {
    return (Party.secondsLeft() ?? 0) <= (view.pick_hold ?? 0) + .1;
  }

  function renderVote() {
    const offers = view.offers || [];
    voteShelf.hidden = !offers.length;
    if (voteShelf.hidden) return;
    // The result waits for the screen: the votes fly to their shows (and a tie spins) before it shows the pick.
    const picking = view.phase === 'pick' && pickShown();
    setText(voteShelf.querySelector('h3'), picking ? 'The show' : view.phase === 'pick' ? 'Counting the votes' : 'Pick the show to cast · tap one');
    const key = JSON.stringify([offers, view.own_vote, view.can_vote, socket.connected, picking]);
    if (shows.dataset.key === key) return;
    shows.dataset.key = key;
    shows.replaceChildren(...offers.map(offer => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'cs-show';
      button.disabled = !socket.connected || !view.can_vote;
      button.dataset.picked = view.own_vote === offer.place;
      button.dataset.chosen = picking && offer.chosen;
      button.dataset.out = picking && !offer.chosen;
      button.setAttribute('aria-pressed', String(view.own_vote === offer.place));
      button.onclick = () => Party.send({ choice: String(offer.place) });
      const faces = document.createElement('div');
      faces.className = 'cs-faces';
      const cast = offer.cast || [];
      faces.append(...cast.slice(0, 10).map(role => image(role.cover, role.name)));
      if (cast.length > 10) faces.append(Object.assign(document.createElement('span'), { textContent: '+' + (cast.length - 10) }));
      button.append(image(offer.cover, offer.title), bold(offer.title), faces);
      if (picking && offer.votes) {
        button.append(Object.assign(document.createElement('span'), { className: 'cs-votes',
          textContent: offer.votes + (offer.votes === 1 ? ' vote' : ' votes') }));
      }
      const card = document.createElement('article');
      card.className = 'cs-show-wrap';
      card.append(button, Party.zoomButton(offer));
      return card;
    }));
  }

  // ── the casting ──
  function castNow() {
    const server = view.own_cast || [];
    const key = JSON.stringify([view.game, view.turn]);
    if (key !== castKey) { castKey = key; localCast = null; selected = 0; }
    // Your taps show at once; the game's copy takes over once they've had time to arrive.
    if (!localCast || Date.now() - tappedAt > 1500) localCast = server.slice();
    return localCast;
  }

  function assign(player) {
    const cast = castNow();
    if (selected === null || selected >= cast.length) return;
    const other = cast.indexOf(player);
    if (other >= 0) cast[other] = cast[selected];
    cast[selected] = player;
    tappedAt = Date.now();
    Party.send({ card: 'r' + selected, choice: String(player) });
    const next = cast.findIndex((value, index) => value === null && index !== selected);
    selected = next >= 0 ? next : selected;
    renderCast(true);
    scrollSelected();
  }

  function scrollSelected() {
    const role = rolesList.querySelector('.cs-role[data-selected="true"]');
    if (!role) return;
    const rect = role.getBoundingClientRect();
    const controls = palette.getBoundingClientRect();
    const belowPalette = controls.left < rect.right && controls.right > rect.left;
    const bottom = belowPalette ? Math.min(window.innerHeight, controls.top) : window.innerHeight;
    if (rect.bottom > bottom - 8) window.scrollBy(0, rect.bottom - bottom + 8);
    else if (rect.top < 8) window.scrollBy(0, rect.top - 8);
  }

  function renderCast(force = false) {
    const roles = view.roles || [];
    castShelf.hidden = !roles.length || ['credits', 'finished'].includes(view.phase);
    const casting = Boolean(view.can_cast);
    palette.hidden = !casting;
    if (castShelf.hidden) return;
    const cast = casting ? castNow() : (view.own_cast || []);
    const names = (view.cast_players || []).map(entry => entry.name);
    const me = view.own_index;
    const step = view.phase === 'reveal' ? view.step : null;
    setText(castShelf.querySelector('h3'), casting ? 'Cast every role · tap a role, then a player'
      : view.phase === 'reveal' || view.phase === 'photo' || view.phase === 'recap' ? 'The cast' : 'The roles');
    const key = JSON.stringify([roles, cast, selected, casting, view.locked, names, step?.role, socket.connected]);
    if (!force && rolesList.dataset.key === key) return;
    rolesList.dataset.key = key;
    rolesList.replaceChildren(...roles.map(role => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'cs-role';
      button.disabled = !casting || !socket.connected;
      button.dataset.selected = casting && selected === role.place;
      button.setAttribute('aria-pressed', String(casting && selected === role.place));
      const text = document.createElement('span');
      text.className = 'cs-role-text';
      text.append(bold(role.name));
      if (role.wildcard) text.append(Object.assign(document.createElement('small'), { textContent: 'Wildcard',
        title: 'A less prominent character from deeper in the cast' }));
      const slot = document.createElement('span');
      slot.className = 'cs-slot';
      if (role.player) {
        slot.append(chip(role.player));
        button.dataset.mine = role.player === names[me];
      } else if (casting && cast[role.place] !== null && cast[role.place] !== undefined) {
        slot.append(chip(names[cast[role.place]]));
      } else if (!casting && step && step.role === role.place) {
        slot.append(Object.assign(document.createElement('span'), { className: 'cs-empty', textContent: 'On screen now' }));
      } else if (casting) {
        slot.append(Object.assign(document.createElement('span'), { className: 'cs-empty', textContent: 'Tap to cast' }));
      }
      text.append(slot);
      button.append(image(role.cover, role.name), text);
      button.onclick = () => { selected = role.place; renderCast(true); };
      const row = item(button, Party.zoomButton(role));
      row.className = 'cs-role-wrap';
      return row;
    }));
    if (!casting) return;
    const chosen = roles[selected];
    if (chosen) {
      const prompt = document.createElement('div');
      prompt.append('Who plays ', bold(chosen.name + '?'));
      if (chosen.wildcard) prompt.append(Object.assign(document.createElement('small'), { textContent: 'Wildcard · a less prominent character' }));
      activeRole.replaceChildren(image(chosen.cover, chosen.name), prompt, Party.zoomButton(chosen));
    }
    players.replaceChildren(...names.map((name, index) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'cs-player';
      button.disabled = !socket.connected;
      button.dataset.used = cast.includes(index);
      button.dataset.here = cast[selected] === index;
      button.append(chip(name, index === me ? name + ' (you)' : name));
      button.onclick = () => assign(index);
      return button;
    }));
    const filled = cast.filter(value => value !== null && value !== undefined).length;
    setText(lock, view.locked ? 'Locked in · change a role to unlock'
      : filled < roles.length ? (roles.length - filled) + ' to go' : 'Lock in this cast');
    lock.dataset.locked = Boolean(view.locked);
    lock.disabled = !socket.connected || view.locked || filled < roles.length;
  }
  lock.onclick = () => { if (!lock.disabled && view?.can_cast) Party.send({ choice: 'done' }); };

  // ── the reveal ──
  function stepElapsed() {
    const step = view.step;
    if (!step) return 0;
    return step.duration - Math.max(0, Party.secondsLeft() ?? 0);
  }

  function renderResult() {
    const step = view.phase === 'reveal' ? view.step : null;
    const show = ['photo', 'recap'].includes(view.phase) && (view.awards || []).length;
    result.hidden = !step && !show;
    if (result.hidden) return;
    const decided = step ? step.decided : true;
    const counted = step ? stepElapsed() >= step.landed : true;
    const key = JSON.stringify([step, decided, counted, view.awards, view.own_points, view.colors, view.phase]);
    if (result.dataset.key === key) return;
    result.dataset.key = key;
    if (!step) {
      result.replaceChildren('This round: ', ...view.awards.map(award => chip(award.name, award.name + ' +' + award.points)));
      return;
    }
    const role = view.roles[step.role];
    const names = (view.cast_players || []).map(entry => entry.name);
    const mine = (view.own_cast || [])[step.role];
    const box = document.createElement('div');
    box.className = 'cs-now';
    const text = document.createElement('div');
    text.append(Object.assign(document.createElement('small'), { textContent: 'Role ' + step.number + ' of ' + step.of }),
                bold(role.name));
    const line = document.createElement('div');
    if (mine !== null && mine !== undefined) line.append('You cast ', chip(names[mine]), '. ');
    if (decided) {
      const reason = { left: 'Last one left: ', draw: 'Cast by draw: ', flip: 'Cast by tie break: ' };
      line.append(reason[step.method] || 'Cast: ', chip(step.winner),
        step.voters ? ' (' + step.votes + ' of ' + step.voters + ' votes).' : ' (no votes).');
      const points = step.awards.find(award => award.name === myName())?.points || 0;
      const ownBonus = step.winner === myName() ? step.self_bonus : 0;
      const agreed = points - ownBonus;
      const score = document.createElement('div');
      score.className = 'cs-score';
      score.dataset.earned = points > 0;
      score.append(bold(points ? '+' + pointsText(points) : 'No points'));
      if (agreed) score.append(' · +' + agreed + ' for matching the cast');
      if (ownBonus) score.append(' · +' + ownBonus + ' self-cast bonus');
      text.append(line, score);
    } else {
      line.append(counted && step.method === 'flip' ? 'A tie…' : counted && step.method === 'draw' ? 'Nobody left has a vote…' : 'Counting the votes…');
      text.append(line, Object.assign(document.createElement('small'), {
        textContent: '+' + pointsText(view.scoring.agree) + ' if your pick matches the cast.'
      }));
    }
    box.append(image(role.cover, role.name), text);
    result.replaceChildren(box);
  }

  // ── the credits ──
  function renderFilms() {
    const me = myName();
    const entry = (view.credits || []).find(row => row.name === me);
    filmShelf.hidden = !entry || !['credits', 'finished'].includes(view.phase);
    if (filmShelf.hidden) return;
    const key = JSON.stringify(entry);
    if (films.dataset.key === key) return;
    films.dataset.key = key;
    const best = Math.max(0, ...entry.roles.map(role => role.votes));
    films.replaceChildren(...entry.roles.map(role => {
      const figure = document.createElement('figure');
      figure.className = 'cs-film';
      figure.dataset.best = best > 0 && role.votes === best;
      const caption = document.createElement('figcaption');
      caption.append(bold(role.name), Object.assign(document.createElement('span'), { textContent: role.show }),
        Object.assign(document.createElement('span'), { className: 'cs-credit-votes',
          textContent: role.voters ? role.votes + ' of ' + role.voters + ' votes' : 'No votes' }));
      figure.append(image(role.cover, role.name), caption, Party.zoomButton(role));
      return figure;
    }));
  }

  function render(snapshot) {
    view = snapshot;
    renderRules();
    const titles = { lobby: 'Get ready', waiting: 'Next show', vote: 'Pick the show to cast', pick: 'The show',
      cast: view.show ? 'Cast ' + view.show.title : 'Cast the show', reveal: 'The reveal', photo: 'The cast',
      recap: 'Round scores', credits: 'The cast list', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Casting');
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const late = view.joined_late ? 'You’ll join in next show. ' : '';
    const ready = view.ready + '/' + view.casting;
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || view.status || 'The next show starts soon.',
      vote: late + (view.skipped ? view.skipped + ' ' : '') + (view.can_vote
        ? 'Tap the show you want to cast. You can change your vote until time’s up. ' + ready + ' voted.' : ready + ' voted.'),
      pick: (pickShown() ? 'The votes are in.' : 'Counting the votes…'),
      cast: late + (view.can_cast
        ? (view.guest_caster ? 'You joined after the cast was set. Cast the existing players to earn agreement points. '
          : 'Put a different player in every role, yourself included. ') + 'You can change it until time’s up, even after locking in. ' + ready + ' locked in.'
        : ready + ' locked in.'),
      reveal: '', photo: '', recap: 'Round ' + view.round, credits: 'Your roles, most votes first.', finished: '',
    }[view.phase] || '';
    setText(panel.querySelector('.pp-info'), info);
    renderResult();
    renderVote();
    renderCast();
    renderFilms();
  }
  setInterval(() => {
    if (view && view.mode === 'casting' && view.phase === 'reveal') renderResult();
    if (view && view.mode === 'casting' && view.phase === 'pick') render(view);
  }, 250);

  Party.register('casting', {
    panel, render, title: 'Casting',
    acting: v => (v.can_vote && v.own_vote === null) || (v.can_cast && !v.locked),
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
