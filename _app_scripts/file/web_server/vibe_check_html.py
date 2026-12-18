"""Vibe Check on the player page: the word, the board of anime to pick from, locking in, and each of your picks
marked +/− as it's revealed (shared parts in party_html)."""

HTML = r"""
<style>
  #vibe-check .vc-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px;
    max-width: 680px; margin-inline: auto }
  @container party-content (max-width: 600px) { #vibe-check .vc-grid { grid-template-columns: repeat(4, minmax(0, 1fr)) } }
  @container party-content (max-width: 480px) { #vibe-check .vc-grid { grid-template-columns: repeat(3, minmax(0, 1fr)) } }
  @media (min-width: 761px) {
    @container party-content (min-width: 500px) {
      #vibe-check .vc-board-shelf { --vc-compact-columns: var(--vc-columns) }
      #vibe-check .vc-grid { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px }
      #vibe-check .vc-board-shelf :is(.vc-grid, .vc-lock) { max-width: calc(var(--vc-compact-columns) * 86px + (var(--vc-compact-columns) - 1) * 6px) }
      #vibe-check .vc-card { flex: 0 0 calc((100% - (var(--vc-compact-columns) - 1) * 6px) / var(--vc-compact-columns)); min-width: 0 }
      #vibe-check .vc-card .pp-zoom-btn { width: 24px; height: 24px; right: 3px; top: 3px }
    }
    @container party-content (min-width: 500px) and (width < 720px) {
      #vibe-check .vc-board-shelf { --vc-compact-columns: min(7, var(--vc-columns)) }
    }
  }
  #vibe-check .vc-card { position: relative; padding: 0; background: #1e1e1e; border: 2px solid #333; border-radius: 6px;
    overflow: hidden; color: #ccc; font: inherit; text-align: center; transition: border-color .15s, opacity .15s }
  #vibe-check .vc-art { display: block; width: 100%; padding: 0; border: 0; background: transparent; color: inherit;
    font: inherit; text-align: center; cursor: pointer }
  #vibe-check .vc-art:disabled { cursor: default }
  #vibe-check .vc-art:focus-visible { outline-offset: -2px }
  #vibe-check .vc-card img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain; background: #000 }
  #vibe-check .vc-card span { display: block; padding: 4px 5px; font-size: .75em; font-weight: 700; line-height: 1.25;
    overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden }
  #vibe-check .vc-card[data-mine="true"] { border-color: #3a7abf; box-shadow: 0 0 0 2px #3a7abf; background: #16263a; color: #fff }
  #vibe-check .vc-card[data-full="true"] .vc-art { opacity: .5 }
  #vibe-check .vc-card[data-out="true"] { opacity: .35 }
  #vibe-check .vc-card[data-result="match"] { border-color: #3cc85a; box-shadow: 0 0 0 2px #3cc85a }
  #vibe-check .vc-card[data-result="alone"] { border-color: #e64040; box-shadow: 0 0 0 2px #e64040 }
  #vibe-check .vc-mark { position: absolute; top: 4px; left: 4px; min-width: 22px; padding: 2px 6px; border-radius: 5px;
    background: #3a7abf; color: #fff; font-size: .8em; font-weight: 800; line-height: 1.3; pointer-events: none }
  #vibe-check .vc-card[data-result="match"] .vc-mark { background: #3cc85a; color: #000 }
  #vibe-check .vc-card[data-result="alone"] .vc-mark { background: #e64040 }
  #vibe-check .vc-word { display: block; margin-top: 4px; font-size: 1.6em; font-weight: 800; line-height: 1.15;
    overflow-wrap: anywhere }
  #vibe-check .vc-lock { position: sticky; bottom: 8px; display: block; width: 100%; max-width: 680px; margin: 10px auto 0;
    padding: 12px; background: #2a6a2a; border: none; border-radius: 8px; color: #fff; font: inherit; font-weight: 700;
    cursor: pointer; box-shadow: 0 2px 10px rgba(0, 0, 0, .6) }
  #vibe-check .vc-lock:hover:not(:disabled) { background: #3a8a3a }
  #vibe-check .vc-lock:disabled { background: #444; cursor: default }
  #vibe-check .vc-lock[data-locked="true"]:disabled { background: #1d3a1d; color: #bfe8bf }
</style>
<section id="vibe-check" class="party-panel" hidden aria-label="Vibe Check">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Vibe Check</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="vc-rules"></ol>
    <h4>Scoring</h4>
    <ul class="vc-scoring"></ul>
  </div>
  <section class="pp-shelf vc-board-shelf" hidden>
    <h3>The board</h3>
    <div class="vc-grid"></div>
    <button type="button" class="vc-lock" hidden>Lock in</button>
  </section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('vibe-check');
  const { chip, setText } = Party;
  const boardShelf = panel.querySelector('.vc-board-shelf');
  const grid = panel.querySelector('.vc-grid');
  const lock = panel.querySelector('.vc-lock');
  let view = null;

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const signed = points => points > 0 ? '+' + points : points < 0 ? '−' + -points : '0';
  const item = (...parts) => {
    const li = document.createElement('li');
    li.append(...parts);
    return li;
  };

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.size, view.most]);
    const rules = panel.querySelector('.vc-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    rules.replaceChildren(
      item('Everyone sees a ', bold('word'), ' and a board of ', bold(view.size + ' anime'), '.'),
      item('Pick the anime that fit the word, ', bold('up to ' + view.most), '. Everyone picks at once, in secret.'),
      item('Then the picked anime are revealed ', bold('one at a time'), ', each with its theme.'),
      item('Each round has a ', bold('new word'), ', and the oldest row of anime makes way for ', bold('a new row'), '.'));
    panel.querySelector('.vc-scoring').replaceChildren(
      item(bold('A pick someone else also made:'), ' +' + pointsText(view.scoring.shared) + '.'),
      item(bold('A pick nobody else made:'), ' −' + pointsText(view.scoring.lone) + '.'));
  }

  // ── the board ──
  function renderBoard() {
    const cards = view.board || [];
    boardShelf.hidden = !cards.length;
    lock.hidden = !view.can_pick;
    if (boardShelf.hidden) return;
    boardShelf.style.setProperty('--vc-columns', Math.ceil(cards.length / 2));
    const picks = view.own_picks || [];
    const full = picks.length >= view.most;
    const results = new Map((view.own_results || []).map(entry => [entry.place, entry]));
    const revealing = view.phase === 'reveal';
    const heading = view.can_pick
      ? (full ? picks.length + '/' + view.most + ' picked · tap one to drop it' : 'Tap the anime that fit · ' + picks.length + '/' + view.most + ' picked')
      : revealing ? 'Your picks' : 'The board';
    setText(boardShelf.querySelector('h3'), heading);
    setText(lock, view.locked ? 'Locked in · change a pick to unlock'
      : !picks.length ? 'Pick at least one anime' : 'Lock in ' + picks.length + (picks.length === 1 ? ' pick' : ' picks'));
    lock.dataset.locked = Boolean(view.locked);
    lock.disabled = !socket.connected || view.locked || !picks.length;
    const disabled = view.can_pick && !socket.connected;
    const key = JSON.stringify([cards, picks, view.can_pick, full, view.own_results, revealing]);
    if (grid.dataset.key === key) {
      grid.querySelectorAll('.vc-art').forEach(art => { art.disabled = disabled || art.parentElement.dataset.full === 'true'; });
      return;
    }
    grid.dataset.key = key;
    grid.replaceChildren(...cards.map((card, place) => {
      const box = document.createElement('article');
      box.className = 'vc-card';
      const mine = picks.includes(place);
      const art = document.createElement('button');
      art.type = 'button';
      art.className = 'vc-art';
      art.disabled = disabled || (view.can_pick && full && !mine);
      if (view.can_pick) {
        art.setAttribute('aria-pressed', mine);
        art.setAttribute('aria-label', (mine ? 'Drop ' : 'Pick ') + card.title);
        art.onclick = () => Party.send({ choice: String(place) });
      } else {
        art.setAttribute('aria-label', 'View ' + card.title);
        art.onclick = () => Party.preview(card);
      }
      const outcome = results.get(place);
      box.dataset.mine = mine;
      box.dataset.full = view.can_pick && full && !mine;
      box.dataset.out = revealing && !mine;
      if (outcome) box.dataset.result = outcome.others ? 'match' : 'alone';
      const image = document.createElement('img');
      image.src = card.cover;
      image.alt = card.title;
      image.loading = 'lazy';
      const name = document.createElement('span');
      name.textContent = card.title;
      art.append(image, name);
      box.append(art, Party.zoomButton(card));
      if (mine) {
        const mark = document.createElement('div');
        mark.className = 'vc-mark';
        mark.textContent = outcome ? signed(outcome.points) : view.can_pick ? String(picks.indexOf(place) + 1) : '✓';
        box.append(mark);
      }
      return box;
    }));
  }
  lock.onclick = () => {
    if (!lock.disabled && view?.can_pick) Party.send({ choice: 'done' });
  };

  function render(snapshot, fresh) {
    view = snapshot;
    renderRules();
    const titles = { lobby: 'Get ready', waiting: 'Next round', recap: 'Round scores', finished: 'Final standings' };
    const title = panel.querySelector('.pp-title');
    if (view.word && ['pick', 'reveal'].includes(view.phase)) {
      const key = view.word;
      if (title.dataset.key !== key) {
        title.dataset.key = key;
        title.replaceChildren('The word is', Object.assign(document.createElement('span'), { className: 'vc-word', textContent: view.word }));
      }
    } else {
      title.dataset.key = '';
      setText(title, titles[view.phase] || 'Vibe Check');
    }
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const ready = view.ready + '/' + view.picking + ' locked in.';
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || view.status || 'The next round starts soon.',
      pick: (view.skipped ? view.skipped + ' ' : '') + (view.can_pick
        ? 'Pick the anime you think the others will link to the word. Tap one again to drop it. You can change your picks until time’s up, even after locking in. '
        : view.joined_late ? 'You’ll be dealt in next round. ' : '') + ready,
      reveal: view.joined_late ? 'You’ll be dealt in next round.' : 'Here come the picks, one at a time…',
      recap: 'Round ' + view.round, finished: '',
    }[view.phase] || '';
    setText(panel.querySelector('.pp-info'), info);
    renderBoard();
  }

  Party.register('vibe_check', {
    panel, render, title: 'Vibe Check',
    acting: v => v.can_pick && !v.locked,
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
