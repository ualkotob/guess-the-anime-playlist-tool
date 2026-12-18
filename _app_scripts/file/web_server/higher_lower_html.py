"""Higher or Lower on the player page: the two anime, the Higher and Lower buttons, and how your round is going
(shared parts in party_html)."""

HTML = r"""
<style>
  #higher-lower .hl-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 12px 0 0 }
  #higher-lower .hl-anime { position: relative; padding: 0; background: #111; border: 2px solid #2a2a2a; border-radius: 8px;
    overflow: hidden; color: #ddd; text-align: center }
  #higher-lower .hl-cover { position: relative; background: #000; cursor: zoom-in }
  #higher-lower .hl-anime img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain; background: #000 }
  #higher-lower .hl-anime-title { padding: 5px 6px 0; font-size: .8em; font-weight: 700; line-height: 1.25; overflow-wrap: break-word;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden }
  #higher-lower .hl-number { padding: 2px 6px 7px; font-size: 1.45em; font-weight: 800; color: #fff; font-variant-numeric: tabular-nums }
  #higher-lower .hl-number small { display: block; font-size: .5em; font-weight: 700; color: #889; letter-spacing: .08em }
  @container party-content (min-width: 720px) {
    #higher-lower .hl-anime { display: grid; grid-template-columns: 108px minmax(0, 1fr); align-items: center; text-align: left }
    #higher-lower .hl-details { min-width: 0; padding: 10px }
    #higher-lower .hl-anime-title { padding: 0; font-size: .95em; -webkit-line-clamp: 3 }
    #higher-lower .hl-number { padding: 6px 0 0 }
  }
  #higher-lower .hl-anime[data-state="right"] { border-color: #3cc85a; box-shadow: 0 0 0 2px #3cc85a }
  #higher-lower .hl-buttons { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 12px 0 0 }
  #higher-lower .hl-call { padding: 16px 10px; background: #1a1a1a; border: 2px solid #333; border-radius: 10px; color: #fff;
    font: inherit; font-size: 1.2em; font-weight: 800; cursor: pointer; transition: background .15s, border-color .15s }
  #higher-lower .hl-call:hover:not(:disabled):not([data-selected="true"]) { background: #222; border-color: #3a7abf }
  #higher-lower .hl-call:disabled { cursor: default; opacity: .55 }
  #higher-lower .hl-call[data-selected="true"] { background: #1a2e45; border-color: #3a7abf; opacity: 1 }
  #higher-lower .hl-call[data-result="right"] { background: #173a22; border-color: #3cc85a; opacity: 1 }
  #higher-lower .hl-call[data-result="wrong"] { background: #3a1717; border-color: #e64040; opacity: 1 }
  #higher-lower .hl-result { margin: 0 0 14px; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; font-size: 1em; line-height: 1.5 }
  #higher-lower .hl-result strong { color: #fff }
</style>
<section id="higher-lower" class="party-panel" hidden aria-label="Higher or Lower">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Higher or Lower</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="hl-pair" hidden></div>
    <div class="hl-buttons" hidden>
      <button type="button" class="hl-call" data-choice="higher">&#9650; Higher</button>
      <button type="button" class="hl-call" data-choice="lower">&#9660; Lower</button>
    </div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol>
      <li>One anime shows its <strong>MAL score</strong> (or <strong>member count</strong>); the next one's is hidden.</li>
      <li>Call it here: is the hidden number <strong>higher</strong> or <strong>lower</strong>? You can change your call until time's up.</li>
      <li>Then the new anime becomes the one to beat. Its theme and info play while you decide.</li>
    </ol>
    <h4>Scoring</h4>
    <ul class="hl-scoring"></ul>
  </div>
  <div class="hl-result" hidden></div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('higher-lower');
  const { chip, setText } = Party;
  const pairBox = panel.querySelector('.hl-pair');
  const buttons = panel.querySelector('.hl-buttons');
  const result = panel.querySelector('.hl-result');
  let view = null;
  const MEASURE = { score: 'MAL score', members: 'MAL members' };
  const LABEL = { score: 'MAL SCORE', members: 'MEMBERS' };

  buttons.querySelectorAll('.hl-call').forEach(button => {
    button.onclick = () => {
      if (view?.can_pick && view.own_pick !== button.dataset.choice) Party.send({ choice: button.dataset.choice });
    };
  });

  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  function renderScoring(scoring) {
    const list = panel.querySelector('.hl-scoring');
    const key = JSON.stringify(scoring);
    if (!scoring || list.dataset.key === key) return;
    list.dataset.key = key;
    const item = (lead, text) => {
      const li = document.createElement('li');
      li.append(Object.assign(document.createElement('strong'), { textContent: lead }), ' ', text);
      return li;
    };
    list.replaceChildren(
      item('Rounds of ' + scoring.group + ' calls:', 'the most right scores +' + pointsText(scoring.first) + ', the next +'
        + pointsText(scoring.second) + ', then +' + pointsText(scoring.third) + '.'),
      item('Ties:', 'tied players share a place.'));
  }

  function animeBox(card, number, state) {
    const box = document.createElement('div');
    box.className = 'hl-anime';
    if (state) box.dataset.state = state;
    const image = document.createElement('img');
    image.src = card.cover;
    image.alt = card.title;
    const cover = Object.assign(document.createElement('div'), { className: 'hl-cover' });
    cover.append(image, Party.zoomButton(card));
    const title = document.createElement('div');
    title.className = 'hl-anime-title';
    title.textContent = card.title;
    const value = document.createElement('div');
    value.className = 'hl-number';
    value.append(number, Object.assign(document.createElement('small'), { textContent: LABEL[view.measure] || '' }));
    const details = Object.assign(document.createElement('div'), { className: 'hl-details' });
    details.append(title, value);
    box.append(cover, details);
    box.onclick = () => Party.preview(card);
    return box;
  }

  function renderPair() {
    const shown = ['guess', 'reveal'].includes(view.phase) && view.anchor && view.challenger;
    pairBox.hidden = !shown;
    buttons.hidden = !shown;
    if (!shown) return;
    const revealed = view.phase === 'reveal';
    const key = JSON.stringify([view.turn, view.phase, view.anchor.id, view.challenger.id, view.answer]);
    if (pairBox.dataset.key !== key) {
      pairBox.dataset.key = key;
      pairBox.replaceChildren(animeBox(view.anchor, view.anchor.text),
        animeBox(view.challenger, revealed ? view.challenger.text : '?', revealed ? 'right' : null));
    }
    buttons.querySelectorAll('.hl-call').forEach(button => {
      const choice = button.dataset.choice;
      button.disabled = !view.can_pick || !socket.connected;
      button.dataset.selected = view.own_pick === choice;
      button.dataset.result = revealed && view.own_pick === choice ? (choice === view.answer ? 'right' : 'wrong')
        : revealed && choice === view.answer ? 'right' : '';
    });
  }

  function renderResult() {
    let parts = null;
    if (view.phase === 'reveal' && view.challenger) {
      const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
      const verdict = !view.own_pick ? 'No call this time.' : view.own_pick === view.answer ? 'Right!' : 'Not this time.';
      parts = [bold(verdict), ' ', view.challenger.title, ' has ', bold(view.challenger.text), ', ',
        view.answer === 'higher' ? 'higher' : 'lower', ' than ', view.anchor.text, '.'];
      if (view.seated) {
        parts.push(document.createElement('br'), 'This round: ' + view.own_correct + ' of ' + view.question + ' right.');
      }
    }
    result.hidden = !parts;
    if (parts) {
      const key = JSON.stringify([view.turn, view.answer, view.own_pick, view.own_correct]);
      if (result.dataset.key !== key) {
        result.dataset.key = key;
        result.replaceChildren(...parts);
      }
    }
  }

  function render(snapshot) {
    view = snapshot;
    renderScoring(view.scoring);
    const measure = MEASURE[view.measure] || '';
    const titles = { lobby: 'Get ready', waiting: 'Next round', guess: 'Higher or lower ' + measure + '?',
      reveal: 'The answer', recap: 'Round scores', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Higher or Lower');
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || view.status || 'The next round starts soon.',
      guess: 'Call ' + view.question + ' of ' + view.group + '. Tap the other one to change your call until time’s up. '
        + view.picked + '/' + view.deciding + ' in.',
      reveal: '', recap: 'Round ' + view.round, finished: '',
    }[view.phase] || '';
    setText(panel.querySelector('.pp-info'), info);
    renderPair();
    renderResult();
  }

  Party.register('higher_lower', {
    panel, render, title: 'Higher or Lower',
    acting: v => v.can_pick && !v.own_pick,
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
