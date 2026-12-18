"""Timeline on the player page: the card to place, and the timeline to place it on (shared parts in party_html)."""

HTML = r"""
<style>
  #timeline .tl-current { display: flex; gap: 12px; align-items: center; margin: 12px 0 0 }
  #timeline .tl-cover { position: relative; flex: none; width: 84px; border: 2px solid #444; border-radius: 8px; overflow: hidden; background: #000 }
  #timeline .tl-cover img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain }
  #timeline .tl-cover .pp-zoom-btn { width: 26px; height: 26px; right: 3px; top: 3px }
  #timeline .tl-current-title { font-size: 1.15em; font-weight: 700; line-height: 1.3; overflow-wrap: anywhere }
  #timeline .tl-current-sub { margin-top: 4px; color: #aaa; font-size: .9em; line-height: 1.45 }
  #timeline .tl-current-sub strong { color: #fff }
  #timeline .tl-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px }
  #timeline .tl-gap-btn { display: flex; align-items: center; gap: 10px; width: 100%; padding: 9px 12px; text-align: left;
    background: transparent; border: 2px dashed #3a3a3a; border-radius: 8px; color: #999; font: inherit; font-size: .9em;
    cursor: pointer; transition: background .15s, border-color .15s, color .15s }
  #timeline .tl-gap-btn:hover:not(:disabled) { background: #1d2733; border-color: #3a7abf; color: #fff }
  #timeline .tl-gap-btn:disabled { cursor: default }
  #timeline .tl-gap[data-selected="true"] .tl-gap-btn { background: #1a2e45; border: 2px solid #3a7abf; color: #fff }
  #timeline .tl-gap[data-result="correct"] .tl-gap-btn { background: #16301c; border: 2px solid #3cc85a; color: #fff }
  #timeline .tl-gap[data-result="close"] .tl-gap-btn { background: #33280f; border: 2px solid #ffb028; color: #fff }
  #timeline .tl-letter { flex: none; display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%;
    background: #000; border: 2px solid #ddd; color: #fff; font-weight: 700; font-size: .85em }
  #timeline .tl-gap[data-result="correct"] .tl-letter { background: #3cc85a; border-color: #3cc85a; color: #000 }
  #timeline .tl-gap[data-result="close"] .tl-letter { background: #ffb028; border-color: #ffb028; color: #000 }
  #timeline .tl-range { font-weight: 700 }
  #timeline .tl-mark { margin-left: auto; font-size: .85em; font-weight: 700; color: #5af; text-align: right }
  #timeline .tl-gap[data-selected="true"] .tl-mark { color: #fff }
  #timeline .tl-picks, #timeline .tl-card-picks { display: flex; flex-wrap: wrap; gap: 4px; padding: 4px 4px 0 }
  #timeline .tl-picks:empty, #timeline .tl-card-picks:empty { display: none }
  #timeline .tl-card { display: flex; align-items: center; gap: 10px; padding: 6px 10px; background: #1e1e1e;
    border: 2px solid #333; border-radius: 8px }
  #timeline .tl-entries { display: grid; gap: 6px; min-width: 0; flex: 1 }
  #timeline .tl-entry { display: flex; align-items: center; gap: 10px; min-width: 0 }
  #timeline .tl-entry[data-new="true"] .tl-name { color: #fff }
  #timeline .tl-entry[data-new="true"] .tl-thumb { outline: 2px solid #3cc85a }
  #timeline .tl-card[data-new="true"] { border-color: #3cc85a; background: #16301c }
  #timeline .tl-thumb { position: relative; flex: none; width: 40px; border-radius: 4px; overflow: hidden; background: #000; cursor: zoom-in }
  #timeline .tl-thumb img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: cover }
  #timeline .tl-thumb .pp-zoom-btn { width: 20px; height: 20px; top: auto; bottom: 2px; right: 2px }
  #timeline .tl-thumb .pp-zoom-btn svg { width: 12px; height: 12px }
  #timeline .tl-year { flex: none; min-width: 3.2em; font-family: monospace; font-size: 1.25em; font-weight: 700; color: #fff }
  #timeline .tl-card-text { min-width: 0 }
  #timeline .tl-name { display: block; color: #ccc; font-size: .88em; font-weight: 700; line-height: 1.3; overflow-wrap: anywhere }
  #timeline .tl-season { display: block; color: #888; font-size: .78em }
  #timeline .tl-points { display: inline-block; margin-left: 4px; padding: 0 5px; border-radius: 4px; font-size: .85em; font-weight: 700; color: #000 }
  @media (min-width: 761px) {
    #question-box.party-active:has(#timeline:not([hidden]) .tl-line:not([hidden])) { max-width: 1160px }
  }
  @container party-content (min-width: 680px) {
    #timeline .pp-head { max-width: 840px; margin-inline: auto }
    #timeline .tl-list { grid-template-columns: repeat(var(--tl-tracks, 4), minmax(0, 70px));
      gap: 8px 0; justify-content: center }
    #timeline .tl-list > li { grid-column: var(--tl-column) / span 2; grid-row: var(--tl-row);
      min-width: 0; margin-inline: 3px }
    #timeline .tl-card { flex-direction: column; align-items: stretch; gap: 6px; padding: 6px }
    #timeline .tl-year { order: 1; min-width: 0; text-align: center; font-size: 1.1em }
    #timeline .tl-entry { flex-direction: column; gap: 4px; text-align: center }
    #timeline .tl-thumb { width: min(100%, 58px) }
    #timeline .tl-gap-btn { flex-direction: column; justify-content: center; gap: 4px; padding: 6px 4px;
      min-height: 64px; text-align: center }
    #timeline .tl-gap { position: relative }
    #timeline .tl-gap::before { content: ''; position: absolute; left: calc(50% - 1px); top: -8px;
      width: 2px; height: 8px; background: #4a4a4a }
    #timeline .tl-range { font-size: .85em; overflow-wrap: anywhere }
    #timeline .tl-mark { display: none }
    #timeline .tl-picks, #timeline .tl-card-picks { justify-content: center; overflow-wrap: anywhere }
  }
</style>
<section id="timeline" class="party-panel" hidden aria-label="Timeline">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Timeline</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="tl-current" hidden>
      <div class="tl-cover"><img alt=""></div>
      <div><div class="tl-current-title"></div><div class="tl-current-sub"></div></div>
    </div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol>
      <li>Each turn, one <strong>anime</strong> is dealt to everyone.</li>
      <li>Place it on the <strong>timeline</strong>: tap the gap where it fits by the <strong>year it aired</strong>.</li>
      <li>Its theme plays while you choose. You can change your pick until time runs out.</li>
    </ol>
    <h4>Scoring</h4>
    <ul class="tl-scoring"></ul>
  </div>
  <section class="pp-shelf tl-line" hidden><h3>The timeline</h3><ol class="tl-list"></ol></section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('timeline');
  const { chip, setText } = Party;
  const current = panel.querySelector('.tl-current');
  const line = panel.querySelector('.tl-line');
  const list = panel.querySelector('.tl-list');
  let layoutWidth = 0;
  const GREEN = '#3cc85a', AMBER = '#ffb028';
  const letter = index => index < 26 ? String.fromCharCode(65 + index)
    : String.fromCharCode(64 + Math.floor(index / 26)) + String.fromCharCode(65 + index % 26);
  const aired = card => (card.season && String(card.season).includes(String(card.year))) ? card.season : String(card.year);

  // The timeline comes as year columns, [{year, cards}]; anime from the same year share one.
  function gapRange(columns, gap) {
    if (!columns.length) return 'Anywhere';
    if (gap === 0) return 'Before ' + columns[0].year;
    if (gap === columns.length) return 'After ' + columns[columns.length - 1].year;
    return columns[gap - 1].year + ' – ' + columns[gap].year;
  }

  function pointsChip(name, points, outcome) {
    const item = chip(name);
    if (points) {
      const badge = document.createElement('span');
      badge.className = 'tl-points';
      badge.style.background = outcome === 'correct' ? GREEN : AMBER;
      badge.textContent = '+' + points;
      item.append(badge);
    }
    return item;
  }

  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  function renderScoring(scoring) {
    const list = panel.querySelector('.tl-scoring');
    const key = JSON.stringify(scoring);
    if (list.dataset.key === key) return;
    list.dataset.key = key;
    const item = (lead, text) => {
      const li = document.createElement('li');
      if (lead) li.append(Object.assign(document.createElement('strong'), { textContent: lead }), ' ');
      li.append(text);
      return li;
    };
    list.replaceChildren(item('Correct:', pointsText(scoring.correct) + '. A year already there counts either side of it.'),
      ...(scoring.close ? [item('One off:', pointsText(scoring.close) + '.')] : []),
      item('', 'Anime from the same year stack up; a new year makes the gaps narrower.'));
  }

  // A year: its anime listed together (newest last), the year once on the left.
  function yearRow(column, fresh, freshCard) {
    const li = document.createElement('li');
    li.className = 'tl-card';
    li.dataset.new = Boolean(fresh);
    const year = document.createElement('span');
    year.className = 'tl-year';
    year.textContent = column.year;
    const entries = document.createElement('div');
    entries.className = 'tl-entries';
    for (const card of column.cards) {
      const entry = document.createElement('div');
      entry.className = 'tl-entry';
      entry.dataset.new = card.id === freshCard;
      const thumb = document.createElement('div');
      thumb.className = 'tl-thumb';
      const image = document.createElement('img');
      image.src = card.cover;
      image.alt = card.title;
      image.loading = 'lazy';
      thumb.append(image, Party.zoomButton(card));
      thumb.onclick = () => Party.preview(card);
      const text = document.createElement('div');
      text.className = 'tl-card-text';
      const name = document.createElement('span');
      name.className = 'tl-name';
      name.textContent = card.title;
      text.append(name);
      if (card.season && card.season !== String(card.year)) {
        const season = document.createElement('span');
        season.className = 'tl-season';
        season.textContent = card.season;
        text.append(season);
      }
      entry.append(thumb, text);
      entries.append(entry);
    }
    li.append(year, entries);
    return li;
  }

  function gapRow(view, columns, gap, names, result) {
    const li = document.createElement('li');
    li.className = 'tl-gap';
    const mine = view.own_pick === gap && view.phase === 'place';
    li.dataset.selected = mine;
    if (result) li.dataset.result = result;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'tl-gap-btn';
    button.disabled = !view.can_pick || !socket.connected;
    const badge = document.createElement('span');
    badge.className = 'tl-letter';
    badge.textContent = letter(gap);
    const range = document.createElement('span');
    range.className = 'tl-range';
    range.textContent = gapRange(columns, gap);
    const mark = document.createElement('span');
    mark.className = 'tl-mark';
    mark.textContent = mine ? 'Your pick: ' + view.card.title : view.can_pick ? 'Place here' : '';
    button.append(badge, range, mark);
    button.setAttribute('aria-label', 'Gap ' + letter(gap) + ', ' + range.textContent);
    button.setAttribute('aria-pressed', mine);
    button.onclick = () => { if (!button.disabled && !mine) Party.send({ gap }); };
    const picks = document.createElement('div');
    picks.className = 'tl-picks';
    picks.append(...names);
    li.append(button, picks);
    return li;
  }

  // Each year occupies two half-columns; its preceding gap sits half a column to its left,
  // on the row below. Break long timelines into further rows as the TV does.
  function layoutLine() {
    layoutWidth = line.clientWidth;
    const count = list.querySelectorAll('.tl-card').length;
    if (!layoutWidth || !count) return;
    const across = Math.min(count, Math.max(1, Math.floor(layoutWidth / 112) - 1));
    list.style.setProperty('--tl-tracks', (across + 1) * 2);
    let placed = 0;
    for (const item of list.children) {
      const card = item.classList.contains('tl-card');
      const lastGap = !card && placed === count;
      const index = lastGap ? placed - 1 : placed;
      const row = Math.floor(index / across);
      const along = index % across + (lastGap ? 1 : 0);
      item.style.setProperty('--tl-column', along * 2 + (card ? 2 : 1));
      item.style.setProperty('--tl-row', row * 2 + (card ? 1 : 2));
      if (card) placed++;
    }
  }

  new ResizeObserver(() => {
    if (line.clientWidth !== layoutWidth) layoutLine();
  }).observe(line);

  function renderLine(view) {
    const key = JSON.stringify([view.phase, view.timeline, view.picks, view.own_pick, view.can_pick, view.inserted,
      view.stacked, view.correct, view.close, view.colors, view.card?.id, socket.connected]);
    if (list.dataset.key === key) return;
    list.dataset.key = key;
    const answered = view.inserted !== null && view.inserted !== undefined;
    const columns = view.timeline;
    const byGap = new Map();
    for (const pick of view.picks || []) {
      const names = byGap.get(pick.gap) || [];
      names.push(pointsChip(pick.name, answered ? pick.points : 0, pick.outcome));
      byGap.set(pick.gap, names);
    }
    const correct = new Set(view.correct || []), close = new Set(view.close || []);
    const result = gap => correct.has(gap) ? 'correct' : close.has(gap) ? 'close' : null;
    const rows = [];
    if (!answered || view.stacked) {
      // Placing, or a card that joined a year already there: the gaps are as they were, either side of it correct.
      const fresh = answered ? columns[view.inserted].cards.at(-1).id : null;
      for (let gap = 0; gap <= columns.length; gap++) {
        rows.push(gapRow(view, columns, gap, byGap.get(gap) || [], answered ? result(gap) : null));
        if (gap < columns.length) rows.push(yearRow(columns[gap], answered && gap === view.inserted, fresh));
      }
    } else {
      // A new year: it takes the gap it fits, with the correct picks on it.
      const before = columns.filter((_, index) => index !== view.inserted);
      for (let gap = 0; gap <= before.length; gap++) {
        if (gap === view.inserted) {
          const row = yearRow(columns[view.inserted], true, columns[view.inserted].cards[0].id);
          const picks = document.createElement('div');
          picks.className = 'tl-card-picks';
          for (const g of correct) picks.append(...(byGap.get(g) || []));
          row.querySelector('.tl-entries').append(picks);
          rows.push(row);
        } else {
          rows.push(gapRow(view, before, gap, byGap.get(gap) || [], close.has(gap) ? 'close' : null));
        }
        if (gap < before.length) rows.push(yearRow(before[gap], false));
      }
    }
    list.replaceChildren(...rows);
    layoutLine();
  }

  function render(view) {
    renderScoring(view.scoring);
    const titles = { lobby: 'Get ready', waiting: 'Waiting for players', place: 'Place the card',
      reveal: view.reveal_stage === 'answer' ? 'The answer' : 'The picks are in', recap: 'Scores',
      finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Timeline');
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const waiting = (view.waiting_for || []).slice(0, 5);
    const more = (view.waiting_for || []).length - waiting.length;
    const cardCount = 'Card ' + view.round + (view.cards_total ? ' of ' + view.cards_total : '');
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      recap: cardCount,
      waiting: needMore || 'The next card comes soon.',
      place: cardCount + ' · ' + view.picked + ' placed'
        + (waiting.length ? ' · Waiting for ' + waiting.join(', ') + (more ? ' and ' + more + ' more' : '') : ''),
      reveal: cardCount,
      finished: '',
    }[view.phase] || '';
    setText(panel.querySelector('.pp-info'), info);

    const card = view.card;
    current.hidden = !card;
    if (card) {
      const image = current.querySelector('img');
      if (image.getAttribute('src') !== card.cover) image.src = card.cover;
      image.alt = card.title;
      const cover = current.querySelector('.tl-cover');
      if (cover.dataset.id !== card.id) {
        cover.dataset.id = card.id;
        cover.querySelector('.pp-zoom-btn')?.remove();
        cover.append(Party.zoomButton(card));
      }
      setText(current.querySelector('.tl-current-title'), card.title);
      const sub = current.querySelector('.tl-current-sub');
      const me = view.standings.find(player => player.you);
      if (view.phase === 'place') {
        sub.textContent = view.own_pick === null || view.own_pick === undefined
          ? (view.can_pick ? 'When did it air? Tap the gap where it fits.' : 'When did it air?')
          : 'Your pick: gap ' + letter(view.own_pick) + ' · ' + gapRange(view.timeline, view.own_pick) + '. Tap another gap to change it until time’s up.';
      } else if (view.reveal_stage === 'answer') {
        const points = view.own_points;
        const gained = points ? ' +' + points + (me ? ' (' + me.score + ' total)' : '') : '';
        const verdict = view.own_points === null || view.own_points === undefined ? ''
          : view.own_outcome === 'correct' ? ' · Correct!' + gained
          : view.own_outcome === 'close' ? ' · One off' + gained : ' · Not this time';
        sub.replaceChildren('Aired ', Object.assign(document.createElement('strong'), { textContent: aired(card) }), verdict);
      } else {
        sub.textContent = 'Every pick is in. Here comes the answer…';
      }
    }
    line.hidden = !['place', 'reveal', 'waiting'].includes(view.phase) || !view.timeline.length;
    if (!line.hidden) renderLine(view);
  }

  Party.register('timeline', {
    panel, render, title: 'Timeline',
    acting: v => v.can_pick && (v.own_pick === null || v.own_pick === undefined),
    standings: v => v.phase === 'recap' ? { heading: 'Points earned / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
