"""What the party-game panels share on the player page: styles, the seat key, the clock, actions,
sitting out, the host's player list and standings. Each game's panel registers with window.Party."""

HTML = r"""
<style>
  /* Matches the player page: Segoe UI, #1a1a1a cards, blue selection, green submit. */
  .party-panel[hidden], .party-panel [hidden] { display: none !important }
  #question-box.party-active { max-width: 840px }
  #question-box.party-active > :is(#waiting, #question-area, #prev-question, #vote-skip-pane) { display: none !important }
  .party-panel { width: 100%; margin: 0 auto; color: #fff; text-align: left; font-family: 'Segoe UI', sans-serif }
  .party-panel .pp-head { background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 10px; padding: 14px 18px; margin-bottom: 14px }
  .party-panel .pp-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px }
  .party-panel .pp-mode { font-size: .78em; color: #5566aa; letter-spacing: .22em; text-transform: uppercase; font-weight: 700 }
  .party-panel .pp-title { font-size: 1.15em; font-weight: bold; line-height: 1.3; color: #fff; margin: 4px 0 0 }
  .party-panel .pp-clock { font-family: monospace; font-size: 1.9em; font-weight: bold; color: #fff; letter-spacing: .06em; line-height: 1; flex: none }
  .party-panel .pp-clock.pp-warning { color: #ff4444 }
  .party-panel .pp-info { font-size: .88em; color: #888; line-height: 1.5; margin: 8px 0 0 }
  .party-panel .pp-action-status { color: #5af; font-size: .9em; margin: 6px 0 0 }
  .party-panel .pp-rules { margin: 0 0 14px; background: #1a1a1a; border: 1px solid #333; border-radius: 10px;
    padding: 14px 18px; color: #aaa; font-size: .88em; line-height: 1.6 }
  .party-panel .pp-rules h4 { font-size: 1.15em; font-weight: bold; text-decoration: underline; color: #ccc; margin: 0 0 4px }
  .party-panel .pp-rules h4 + * { margin-top: 0 }
  .party-panel .pp-rules ol, .party-panel .pp-rules ul { margin: 0 0 10px; padding-left: 1.4em }
  .party-panel .pp-rules li { margin: 2px 0 }
  .party-panel .pp-rules li:last-child { margin-bottom: 0 }
  .party-panel .pp-rules strong { color: #fff }
  .party-panel .pp-shelf { margin: 0 0 14px }
  .party-panel h3 { font-size: .82em; color: #889; text-transform: uppercase; letter-spacing: .07em; font-weight: 700; margin: 0 0 8px }
  .party-panel .pp-chip { display: inline-block; margin: 1px 2px; padding: 0 6px; border-radius: 4px; background: #333; color: #fff; font-weight: 700 }
  .party-panel .pp-chip-waiting { background: transparent; color: #777; font-weight: 400; box-shadow: inset 0 0 0 1px #444 }
  .party-panel .pp-ranks { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px }
  .party-panel .pp-ranks li { display: flex; align-items: center; gap: 8px; padding: 6px 10px;
    background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px; color: #888 }
  .party-panel .pp-ranks strong { margin-left: auto; color: #fff; font-family: monospace; font-size: 1.1em }
  .party-panel .pp-seat { display: flex; justify-content: flex-end; margin: 10px 0 0 }
  .party-panel .pp-seat-btn { padding: 6px 12px; background: #222; border: 1px solid #444; border-radius: 6px; color: #aaa;
    font: inherit; font-size: .85em; cursor: pointer; transition: background .15s, color .15s }
  .party-panel .pp-seat-btn:hover:not(:disabled) { background: #2a2a2a; color: #fff }
  .party-panel .pp-seat-btn:disabled { opacity: .5; cursor: default }
  .party-panel .pp-seat-btn.pp-back { padding: 10px 16px; background: #2a6a2a; border-color: #2a6a2a; color: #fff; font-size: 1em }
  .party-panel .pp-seat-btn.pp-back:hover:not(:disabled) { background: #3a8a3a }
  .party-panel .pp-manage summary { cursor: pointer; list-style: none; margin: 0 0 8px }
  .party-panel .pp-manage summary::-webkit-details-marker { display: none }
  .party-panel .pp-manage summary h3 { display: inline; margin: 0 }
  .party-panel .pp-manage summary::before { content: '▸ '; color: #889; font-size: .82em }
  .party-panel .pp-manage[open] summary::before { content: '▾ ' }
  .party-panel .pp-manage li > span:not(.pp-chip) { font-size: .85em }
  .party-panel .pp-manage .pp-seat-btn { margin-left: auto }
  .party-panel .pp-zoom-btn { position: absolute; right: 5px; top: 5px; display: grid; place-items: center; width: 30px; height: 30px;
    border: 1px solid #444; border-radius: 6px; background: rgba(0, 0, 0, .7); color: #ccc; cursor: zoom-in }
  .party-panel .pp-zoom-btn:hover { color: #fff; border-color: #666 }
  .party-panel .pp-zoom-btn svg { width: 15px; height: 15px }
  .party-panel .pp-lobby-host { margin: 12px 0 0; padding: 12px 0 0; border-top: 1px solid #2a2a2a }
  .party-panel .pp-lobby-host h4 { margin: 0 0 8px; font-size: .82em; color: #889; text-transform: uppercase; letter-spacing: .07em }
  .party-panel .pp-settings { display: grid; gap: 8px; margin: 0 0 12px }
  .party-panel .pp-setting { display: flex; align-items: center; justify-content: space-between; gap: 10px; color: #ccc; font-size: .9em }
  .party-panel .pp-setting input { width: 5.5em; padding: 6px 8px; background: #222; border: 1px solid #444; border-radius: 6px;
    color: #fff; font: inherit; text-align: right }
  .party-panel .pp-setting input:focus { outline: none; border-color: #3a7abf }
  .party-panel .pp-setting input[type="checkbox"] { width: 20px; height: 20px; flex: none; accent-color: #3a7abf }
  .party-panel .pp-start { width: 100%; padding: 12px 18px; background: #2a6a2a; border: none; border-radius: 8px; color: #fff;
    font: inherit; font-size: 1em; font-weight: 700; cursor: pointer; transition: background .15s }
  .party-panel .pp-start:hover:not(:disabled) { background: #3a8a3a }
  .party-panel .pp-start:disabled { background: #444; cursor: default }
  #pp-zoom { margin: auto; max-width: calc(100vw - 24px); max-height: 94dvh; padding: 12px; text-align: center;
    border: 1px solid #333; border-radius: 10px; color: #fff; background: #1a1a1a; font-family: 'Segoe UI', sans-serif }
  #pp-zoom::backdrop { background: rgba(0, 0, 0, .75) }
  #pp-zoom img { display: block; margin: auto; max-width: 100%; width: auto; max-height: 72dvh; background: #000; border-radius: 5px }
  #pp-zoom p { margin: 8px 0; font-weight: bold; overflow-wrap: anywhere }
  #pp-zoom button { width: 100%; padding: 12px; background: #222; border: 1px solid #444; border-radius: 8px;
    color: #fff; font: inherit; cursor: pointer; transition: background .15s }
  #pp-zoom button:hover { background: #2a2a2a }
</style>
<dialog id="pp-zoom" aria-label="Anime card preview"><img alt=""><p></p><button type="button">Close</button></dialog>
<script>
(() => {
  const question = document.getElementById('question-box');
  const home = document.getElementById('storyteller-question');     // where the panels live on the page
  const zoom = document.getElementById('pp-zoom');
  const panels = new Map();    // mode -> {panel, render, acting, ...}
  let view = null;
  let receivedAt = 0;
  let phaseKey = '';
  let actionNumber = 0;
  let pendingAction = null;

  // ── the seat key: one per name on this device, so a reconnect keeps your seat ──
  const keys = new Map();
  let seatKey;
  function hello({ name = playerName } = {}) {
    if (!name) return;
    const storageKey = 'gta_storyteller_seat:' + name;
    let key = keys.get(name);
    try { key ||= localStorage.getItem(storageKey); } catch {}
    if (!/^[a-f0-9]{48}$/.test(key || '')) {
      key = [...crypto.getRandomValues(new Uint8Array(24))].map(n => n.toString(16).padStart(2, '0')).join('');
      try { localStorage.setItem(storageKey, key); } catch {}
    }
    keys.set(name, key);
    seatKey = key;
    socket.emit('party_hello', { key, name });
  }
  socket.on('party_hello', hello);
  if (socket.connected && playerName) socket.emit('set_name', { name: playerName });
  socket.on('name_forced', ({ name }) => {
    if (!name || !seatKey) return;
    keys.set(name, seatKey);
    try { localStorage.setItem('gta_storyteller_seat:' + name, seatKey); } catch {}
  });

  // ── small helpers ──
  const setText = (element, text) => { if (element.textContent !== String(text)) element.textContent = text; };
  // Player colours come resolved with each view (saved, or derived like the scoreboard's); the page's own
  // map covers a colour someone just picked here.
  const colorOf = name => view?.colors?.[name] || (typeof _playerColors === 'object' && _playerColors[name]) || {};
  function chip(name, label = name, colored = true) {
    const item = document.createElement('span');
    item.className = colored ? 'pp-chip' : 'pp-chip pp-chip-waiting';
    const colors = colored ? colorOf(name) : {};
    if (colors.bg) item.style.background = colors.bg;
    if (colors.text) item.style.color = colors.text;
    item.textContent = label;
    return item;
  }
  const ZOOM_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
    + '<circle cx="10" cy="10" r="6"/><path d="m15 15 5 5m-10-13v6m-3-3h6"/></svg>';
  function zoomButton(card) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'pp-zoom-btn';
    button.innerHTML = ZOOM_ICON;
    button.setAttribute('aria-label', 'Enlarge ' + card.title);
    button.onclick = event => { event.stopPropagation(); preview(card); };
    return button;
  }
  function preview(card) {
    zoom.querySelector('img').src = card.cover;
    zoom.querySelector('img').alt = card.title;
    setText(zoom.querySelector('p'), card.title);
    if (!zoom.open) zoom.showModal();
  }
  zoom.querySelector('button').onclick = () => zoom.close();
  zoom.addEventListener('click', event => { if (event.target === zoom) zoom.close(); });

  const current = () => (view && panels.get(view.mode)) || null;
  function showStatus(text) {
    const entry = current();
    if (!entry) return;
    const status = entry.panel.querySelector('.pp-action-status');
    status.hidden = !text;
    setText(status, text);
  }

  // ── actions: each names the game, turn and phase, so a stale tap is refused ──
  function send(fields) {
    const actionId = String(++actionNumber);
    pendingAction = actionId;
    showStatus('Submitting…');
    socket.timeout(5000).emit('party_action', {
      game: view.game, turn: view.turn, phase: view.phase, ...fields, action_id: actionId
    }, (error, queued) => {
      if (pendingAction !== actionId || (!error && queued)) return;
      pendingAction = null;
      showStatus(error ? 'Connection interrupted. Try again.' : 'This action expired. Check the current phase.');
    });
  }
  socket.on('party_action_result', ({ id, accepted }) => {
    if (pendingAction !== id) return;
    pendingAction = null;
    showStatus(accepted ? '' : 'This action expired. Check the current phase.');
  });

  // ── sitting out keeps your seat and score; the host can do it for anyone, from the Players list ──
  function sitOut(out, seat = null) {
    socket.emit('party_sit_out', seat === null ? { game: view.game, out } : { game: view.game, out, seat });
  }
  function askSitOut(name, seat = null) {
    const you = seat === null;
    const entry = current();
    const title = entry?.title || 'the game';
    const message = (you ? 'Sit out of ' + title + '?' : 'Sit ' + name + ' out of ' + title + '?')
      + (entry?.sitOutNote ? entry.sitOutNote(view, name, you) : '')
      + (you ? ' You can come back any time.' : ' They can come back any time.');
    if (typeof _confirm === 'function') _confirm(message, 'Sit out', () => sitOut(true, seat));
    else if (confirm(message)) sitOut(true, seat);
  }

  function renderSeat(entry) {
    const row = entry.panel.querySelector('.pp-seat');
    const button = row.querySelector('.pp-seat-btn');
    row.hidden = !view.seated || view.phase === 'finished';
    button.disabled = !socket.connected;
    button.classList.toggle('pp-back', view.sitting_out);
    setText(button, view.sitting_out ? 'Deal me back in' : 'Sit out');
    button.onclick = () => view.sitting_out ? sitOut(false) : askSitOut(playerName);
  }

  function renderManage(entry) {
    const manage = entry.panel.querySelector('.pp-manage');
    const seats = view.seat_list || [];
    manage.hidden = !seats.length;
    if (manage.hidden) return;
    const playing = seats.filter(seat => !seat.out && seat.online).length;
    const out = seats.filter(seat => seat.out).length;
    setText(manage.querySelector('h3'), 'Players · ' + playing + ' playing' + (out ? ', ' + out + ' sitting out' : ''));
    const list = manage.querySelector('ul');
    const key = JSON.stringify([seats, view.colors, view.phase, socket.connected]);
    if (list.dataset.key === key) return;
    list.dataset.key = key;
    list.replaceChildren(...seats.map(seat => {
      const li = document.createElement('li');
      const state = document.createElement('span');
      state.textContent = [seat.online ? '' : 'Offline', seat.out ? 'Sitting out' : seat.online ? 'Playing' : '']
        .filter(Boolean).join(' · ');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'pp-seat-btn';
      button.textContent = seat.out ? 'Deal in' : 'Sit out';
      button.disabled = !socket.connected || view.phase === 'finished';
      button.onclick = () => seat.out ? sitOut(false, seat.seat) : askSitOut(seat.name, seat.seat);
      li.append(chip(seat.name), state, button);
      return li;
    }));
  }

  // Standings: a game total, or this round's points with it ("+3 / 12").
  function renderStandings(entry) {
    const scores = entry.panel.querySelector('.pp-scores');
    if (!scores) return;
    const shown = entry.standings ? entry.standings(view) : null;
    scores.hidden = !shown;
    if (!shown) return;
    setText(scores.querySelector('h3'), shown.heading);
    const ranks = scores.querySelector('ul');
    const key = JSON.stringify([shown, view.standings, view.colors]);
    if (ranks.dataset.key === key) return;
    ranks.dataset.key = key;
    ranks.replaceChildren(...view.standings.map(player => {
      const li = document.createElement('li');
      li.append(chip(player.name), player.you ? ' (you)' : '');
      const score = document.createElement('strong');
      score.textContent = shown.round ? '+' + player.round_points + ' / ' + player.score : player.score;
      li.append(score);
      return li;
    }));
  }

  // The host's lobby box: how the game ends, and the button that starts it (a short countdown first).
  function renderHost(entry) {
    let box = entry.panel.querySelector('.pp-lobby-host');
    if (!box) {
      box = document.createElement('div');
      box.className = 'pp-lobby-host';
      box.innerHTML = '<h4>Game settings</h4><div class="pp-settings"></div><button type="button" class="pp-start"></button>';
      entry.panel.querySelector('.pp-seat').before(box);
    }
    const fields = view.settings_form;
    box.hidden = view.phase !== 'lobby' || !Array.isArray(fields);
    if (box.hidden) return;
    const form = box.querySelector('.pp-settings');
    const key = JSON.stringify(fields.map(field => [field.key, field.label, field.min, field.max]));
    if (form.dataset.key !== key) {
      form.dataset.key = key;
      form.replaceChildren(...fields.map(field => {
        const row = document.createElement('label');
        row.className = 'pp-setting';
        const input = document.createElement('input');
        input.dataset.key = field.key;
        if (field.type === 'bool') {        // a yes/no setting: a tick box
          input.type = 'checkbox';
          input.onchange = () => socket.emit('party_settings', { game: view.game, values: { [field.key]: input.checked } });
        } else {
          Object.assign(input, { type: 'number', min: field.min, max: field.max, step: 1, inputMode: 'numeric' });
          input.onchange = () => {
            const value = Math.round(Number(input.value));
            if (Number.isFinite(value) && value >= field.min && value <= field.max) {
              socket.emit('party_settings', { game: view.game, values: { [field.key]: value } });
            }
          };
        }
        row.append(field.label, input);
        return row;
      }));
    }
    for (const field of fields) {
      const input = form.querySelector('input[data-key="' + field.key + '"]');
      if (!input || document.activeElement === input) continue;
      if (field.type === 'bool') input.checked = Boolean(field.value);
      else input.value = field.value;
    }
    const start = box.querySelector('.pp-start');
    const missing = view.min_players - view.active_players;
    start.disabled = !socket.connected || missing > 0;
    setText(start, missing > 0 ? 'Need ' + missing + ' more player' + (missing > 1 ? 's' : '')
      : view.starting ? 'Start now' : 'Start game');
    start.onclick = () => socket.emit('party_start', { game: view.game });
  }

  // "Game end" under each game's rules, from the game's own settings (**text** is bold).
  function renderEnds(entry) {
    const rules = entry.panel.querySelector('.pp-rules');
    let ends = rules.querySelector('.pp-ends');
    if (!ends) {
      rules.append(Object.assign(document.createElement('h4'), { textContent: 'Game end' }));
      ends = rules.appendChild(Object.assign(document.createElement('p'), { className: 'pp-ends' }));
      ends.style.margin = '0';
    }
    const text = view.ends?.text || '';
    if (ends.dataset.text === text) return;
    ends.dataset.text = text;
    ends.replaceChildren(...text.split('**').map((part, index) =>
      index % 2 ? Object.assign(document.createElement('strong'), { textContent: part }) : part));
  }

  function secondsLeft() {
    return view.remaining === null ? null
      : Math.max(0, Math.ceil(view.remaining - (view.paused ? 0 : (performance.now() - receivedAt) / 1000)));
  }
  function updateClock() {
    const entry = current();
    if (!entry) return;
    const seconds = secondsLeft();
    const clock = entry.panel.querySelector('.pp-clock');
    setText(clock, view.paused ? 'Paused' : seconds === null ? '' : seconds + 's');
    const acting = entry.acting ? entry.acting(view) : false;
    clock.classList.toggle('pp-warning', acting && !view.paused && seconds !== null && seconds <= 5);   // red only when you have something to do
  }

  socket.on('party_state', snapshot => {
    view = snapshot;
    receivedAt = performance.now();
    const entry = current();
    panels.forEach(other => { other.panel.hidden = other !== entry; });
    question.classList.toggle('party-active', Boolean(entry));
    if (!entry) {
      if (zoom.open) zoom.close();
      phaseKey = '';
      pendingAction = null;
      panels.forEach(other => other.reset && other.reset());
      return;
    }
    const newPhase = [view.mode, view.game, view.turn, view.phase].join('/');
    const fresh = phaseKey !== newPhase;
    if (fresh) {
      phaseKey = newPhase;
      pendingAction = null;
      showStatus('');
    }
    entry.render(view, fresh);
    const info = entry.panel.querySelector('.pp-info');
    if (view.sitting_out) setText(info, entry.sittingOut || 'You’re sitting out. Your score is kept for when you come back.');
    else if (view.tiebreak && !info.textContent.startsWith('Tiebreak')) {
      info.textContent = 'Tiebreak: the lead is tied, so it plays on until someone’s ahead. ' + info.textContent;
    }
    entry.panel.querySelector('.pp-rules').hidden = view.phase !== 'lobby';
    renderEnds(entry);
    renderHost(entry);
    renderSeat(entry);
    renderManage(entry);
    renderStandings(entry);
    updateClock();
  });
  socket.on('disconnect', () => {
    pendingAction = null;
    showStatus('');
    const entry = current();
    if (!entry) return;
    entry.panel.querySelector('.pp-info').textContent = 'Reconnecting…';
    entry.panel.querySelectorAll('button:not(.pp-zoom-btn)').forEach(button => { button.disabled = true; });
  });
  setInterval(updateClock, 160);

  window.Party = {
    register(mode, entry) {
      panels.set(mode, entry);
      home.append(entry.panel);
    },
    get view() { return view; },
    send, chip, setText, preview, zoomButton, secondsLeft,
  };
})();
</script>
"""
