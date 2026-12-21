"""Storyteller on the player page: the private hand and the shared ballot (shared parts in party_html)."""

HTML = r"""
<style>
  #storyteller .st-clue { margin: 10px 0 0; padding: 10px 14px; background: #111; border: 1px solid #2a2a2a; border-radius: 8px;
    font-size: 1.25em; font-weight: 700; line-height: 1.35; color: #fff; overflow-wrap: anywhere }
  #storyteller .st-clue-form { margin-top: 12px; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px }
  #storyteller .st-input { width: 100%; padding: 12px; background: #222; border: 1px solid #444; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1em }
  #storyteller .st-input:focus { outline: none; border-color: #3a7abf }
  #storyteller .st-submit { padding: 12px 18px; background: #2a6a2a; border: none; border-radius: 8px; color: #fff;
    font: inherit; font-size: 1em; cursor: pointer; transition: background .15s }
  #storyteller .st-submit:hover:not(:disabled) { background: #3a8a3a }
  #storyteller .st-submit:disabled { background: #444; cursor: default }
  #storyteller .st-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 104px), 1fr)); gap: 8px }
  #storyteller .st-board[data-featured="true"] .st-grid { grid-template-columns: minmax(0, 220px) }
  #storyteller .st-card { position: relative; min-width: 0; background: #1e1e1e; border: 2px solid #444; border-radius: 8px;
    overflow: hidden; transition: border-color .15s, background .15s }
  #storyteller .st-card:has(.st-art:not(:disabled)):hover { background: #2a2a2a; border-color: #666 }
  #storyteller .st-card[data-selected="true"], #storyteller .st-card[data-selected="true"]:hover { background: #1a2e45; border-color: #3a7abf }
  #storyteller .st-card[data-spotlight="true"] { border-color: #3a7abf }
  #storyteller .st-card img { width: 100%; aspect-ratio: 2 / 3; object-fit: contain; display: block; background: #000 }
  #storyteller .st-art { position: relative; display: block; width: 100%; padding: 0; border: 0; background: transparent; cursor: pointer; color: inherit }
  #storyteller .st-art:disabled { cursor: default }
  #storyteller .st-art:not(:disabled):hover img, #storyteller .st-art:focus-visible img { filter: brightness(1.12) }
  #storyteller .st-pick { position: absolute; left: 5px; right: 5px; bottom: 5px; padding: 4px 2px; border-radius: 5px;
    text-align: center; font-size: .78em; font-weight: 700; background: rgba(0, 0, 0, .78); color: #fff }
  #storyteller .st-card[data-selected="true"] .st-pick { background: #3a7abf }
  #storyteller .st-index { position: absolute; top: 5px; left: 5px; padding: 1px 7px; border-radius: 5px;
    background: rgba(0, 0, 0, .78); color: #fff; font-weight: 700; font-size: .85em }
  #storyteller .st-card-name { display: block; padding: 6px 7px; font-size: .82em; font-weight: bold; color: #ccc;
    line-height: 1.25; min-height: 2.8em; overflow-wrap: anywhere }
  #storyteller .st-card-detail { display: block; padding: 0 7px 7px; color: #888; font-size: .75em; line-height: 1.7; overflow-wrap: anywhere }
  #storyteller .st-line { display: block }
  #storyteller .st-choice { display: block; padding: 5px 7px; color: #5af; font-size: .75em; font-weight: 700; border-top: 1px solid #333 }
  #storyteller .st-awards { display: flex; gap: 6px; flex-wrap: wrap; margin: 0 0 14px }
  #storyteller .st-awards:empty { display: none }
  #storyteller .st-awards .pp-chip { margin: 0; padding: 4px 10px; border-radius: 6px }
  #storyteller .st-ballots { margin: 10px 0 0; color: #888; font-size: .88em }
  @container party-content (max-width: 480px) { #storyteller .st-grid { grid-template-columns: repeat(3, minmax(0, 1fr)) } }
</style>
<section id="storyteller" class="party-panel" hidden aria-label="Storyteller">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Storyteller</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <p class="st-clue" hidden></p>
    <form class="st-clue-form" hidden>
      <input class="st-input" maxlength="160" placeholder="Write your clue" aria-label="Your clue">
      <button type="submit" class="st-submit">Submit clue</button>
    </form>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol>
      <li>Everyone gets a <strong>secret hand</strong> of anime cards. Don’t tell anyone what you have!</li>
      <li>The <strong>storyteller</strong> picks one of their anime and gives a <strong>clue</strong>.
        No need to know the anime: a clue about the cover works too.</li>
      <li>Everyone else <strong>plays an anime</strong> from their hand that fits the clue.</li>
      <li>Then everyone <strong>votes</strong> for the storyteller’s anime.</li>
      <li>New arrivals can join the vote even if they missed the decoys.</li>
      <li>You can swap the anime you played, or change your vote, until time’s up.</li>
    </ol>
    <h4>Scoring</h4>
    <ul>
      <li><strong>Find the storyteller’s anime:</strong> 3 points, and the storyteller gets 3.</li>
      <li><strong>Everyone finds it:</strong> 2 points each, the storyteller gets 0.</li>
      <li><strong>No one finds it:</strong> 2 points each, the storyteller gets 0.</li>
      <li><strong>Fool someone:</strong> +1 point for every vote your anime gets.</li>
    </ul>
  </div>
  <section class="pp-shelf st-board" hidden><h3>Cards on the board</h3><div class="st-grid"></div>
    <p class="st-ballots" hidden></p></section>
  <div class="st-awards" aria-live="polite"></div>
  <section class="pp-shelf st-hand" hidden><h3>Your hand</h3><div class="st-grid"></div></section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('storyteller');
  const { chip, setText } = Party;
  const clueForm = panel.querySelector('.st-clue-form');
  const clue = panel.querySelector('.st-input');
  const clueSubmit = panel.querySelector('.st-submit');
  const board = panel.querySelector('.st-board');
  const hand = panel.querySelector('.st-hand');
  let view = null;
  let clueCard = null;

  const sendCard = (id, text = '') => Party.send({ card: id, clue: text });

  function updateSubmit() {
    clueSubmit.disabled = !socket.connected || !view?.can_clue || !clueCard || !clue.value.trim();
  }
  clue.addEventListener('input', updateSubmit);
  clueForm.onsubmit = event => {
    event.preventDefault();
    if (!clueSubmit.disabled) sendCard(clueCard, clue.value.trim());
  };

  function addCard(card) {
    const box = document.createElement('article');
    box.className = 'st-card';
    box.dataset.id = card.id;
    box.innerHTML = '<button type="button" class="st-art"><img alt=""><span class="st-index"></span><span class="st-pick" hidden></span></button>'
      + '<span class="st-card-name"></span><span class="st-card-detail" hidden></span>'
      + '<span class="st-choice" hidden></span>';
    box.querySelector('.st-art').after(Party.zoomButton(card));
    return box;
  }

  function renderCards(shelf, cards, kind) {
    shelf.hidden = !cards.length;
    const grid = shelf.querySelector('.st-grid');
    const old = new Map([...grid.children].map(element => [element.dataset.id, element]));
    cards.forEach((card, index) => {
      const box = old.get(card.id) || addCard(card);
      old.delete(card.id);
      if (grid.children[index] !== box) grid.insertBefore(box, grid.children[index] || null);
      const art = box.querySelector('.st-art');
      const image = art.querySelector('img');
      if (image.getAttribute('src') !== card.cover) image.src = card.cover;
      image.alt = card.title;
      const label = box.querySelector('.st-index');
      label.hidden = kind === 'hand';
      setText(label, card.number || index + 1);
      setText(box.querySelector('.st-card-name'), card.title);
      const detail = box.querySelector('.st-card-detail');
      // Votes show on every card first, like Dixit tokens; the owner follows once revealed.
      const voters = card.voters || [];
      const detailKey = JSON.stringify([card.owner, card.answer, voters, view.colors]);
      if (detail.dataset.key !== detailKey) {
        detail.dataset.key = detailKey;
        const line = (...parts) => { const row = document.createElement('span'); row.className = 'st-line'; row.append(...parts); return row; };
        const lines = [];
        if (card.owner) lines.push(line(card.answer ? 'Storyteller’s card ' : 'Played by ', chip(card.owner)));
        if (voters.length) lines.push(line('Votes: ', ...voters.map(name => chip(name))));
        else if (card.owner) lines.push(line('No votes'));
        detail.replaceChildren(...lines);
        detail.hidden = !lines.length;
      }

      const own = card.id === view.own_card;
      // A hand card only offers an action when there is one: picking the clue card or playing a decoy.
      const privatePick = kind === 'hand' && view.can_clue;
      const selected = kind === 'hand' ? (privatePick && card.id === clueCard) || own : card.id === view.own_vote;
      box.dataset.selected = selected;
      box.dataset.spotlight = kind === 'board' && view.spotlight?.id === card.id;
      const allowed = kind === 'hand' ? view.can_clue || view.can_decoy : view.can_vote;
      art.disabled = !allowed || !socket.connected || (kind === 'board' && own);   // a pause only stops the clock
      const verb = kind === 'board' ? 'Vote for ' : privatePick ? 'Select ' : 'Play ';
      art.setAttribute('aria-label', (allowed ? verb : '') + card.title);
      art.setAttribute('aria-pressed', selected);
      const choice = box.querySelector('.st-choice');
      choice.hidden = !(kind === 'board' && (own || selected)) && !(kind === 'hand' && own);
      setText(choice, choice.hidden ? '' : kind === 'board' ? (selected ? 'Voted' : 'Your card') : 'Submitted');
      const pick = art.querySelector('.st-pick');
      pick.hidden = !allowed || art.disabled;
      setText(pick, kind === 'board' ? (selected ? 'Voted' : view.own_vote ? 'Change vote' : 'Vote')
        : privatePick ? (card.id === clueCard ? 'Selected' : 'Select') : own ? 'Played' : view.own_card ? 'Swap in' : 'Play');
      art.onclick = () => {
        if (art.disabled || (selected && !privatePick)) return;
        if (privatePick) {
          clueCard = clueCard === card.id ? null : card.id;
          renderCards(hand, view.hand, 'hand');
          updateSubmit();
          Party.focusTyping();        // back to the clue box
        } else {
          sendCard(card.id);
        }
      };
    });
    old.forEach(element => element.remove());
  }

  function render(snapshot, fresh) {
    view = snapshot;
    if (fresh) {
      clue.value = '';
      clueCard = null;
    }
    if (!view.hand.some(card => card.id === clueCard)) clueCard = null;
    const title = { lobby: 'Get ready', waiting: 'Waiting for players',
      clue: view.can_clue ? 'Give the clue' : view.storyteller + ' is choosing a clue',
      decoy: 'Find a fitting card', vote: 'Find the storyteller’s card', reveal: 'The reveal',
      recap: 'Turn results', finished: 'Final standings' }[view.phase];
    setText(panel.querySelector('.pp-title'), title);
    const waiting = (view.waiting_for || []).slice(0, 5);
    const more = (view.waiting_for || []).length - waiting.length;
    const waitingText = (waiting.length ? ' · Waiting for ' + waiting.join(', ') + (more ? ' and ' + more + ' more' : '') : '');
    const storyteller = view.storyteller ? view.storyteller + ' is the storyteller. ' : '';
    const missing = (view.min_players || 3) - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const info = view.phase === 'lobby'
      ? view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'))
        + ' Your secret hand appears when the game starts.'
      : view.status || (view.phase === 'waiting' ? needMore || 'The next turn starts soon.'
      : view.phase === 'decoy' ? view.cards_ready + ' cards ready' + (view.remaining === null ? ' · the timer starts at 3' : '')
      : view.phase === 'vote' ? view.votes_ready + ' votes' + (view.remaining === null ? ' · the timer starts at 2' : '') : '');
    // Played a card or voted: say it can still change, and how.
    const change = view.status ? ''
      : view.can_decoy && view.own_card ? 'Your card is in: tap another in your hand to swap it until time’s up. '
      : view.can_vote && view.own_vote ? 'Your vote is in: tap another card to change it until time’s up. ' : '';
    setText(panel.querySelector('.pp-info'), view.seated ? (storyteller + change + info + waitingText).trim()
      : 'Watching · the game is full, so there’s no hand left for you.');
    setText(hand.querySelector('h3'), view.phase === 'clue' && view.can_clue
      ? 'Select a card from your hand · keep it secret' : 'Your hand · keep it secret');
    const publicClue = panel.querySelector('.st-clue');
    publicClue.hidden = !view.clue;
    setText(publicClue, view.clue);
    clueForm.hidden = !view.can_clue;
    const numbered = view.board.map((card, index) => ({ ...card, number: index + 1 }));
    board.dataset.featured = Boolean(view.spotlight);
    setText(board.querySelector('h3'), 'Cards on the board');
    renderCards(board, view.spotlight ? numbered.filter(card => card.id === view.spotlight.id) : numbered, 'board');
    // The hand stays hidden in the lobby so nobody shows theirs off before the game starts.
    renderCards(hand, ['finished', 'lobby'].includes(view.phase) ? [] : view.hand, 'hand');
    updateSubmit();

    const awards = panel.querySelector('.st-awards');
    const awardKey = JSON.stringify([view.game, view.turn, view.phase, view.spotlight, view.colors]);
    if (awards.dataset.key !== awardKey) {
      awards.dataset.key = awardKey;
      awards.replaceChildren(...(view.spotlight?.awards || []).map(award => chip(award.name, award.name + ' +' + award.points)));
    }
    // Like Dixit's coloured tokens: who has voted shows, not what for.
    const ballots = board.querySelector('.st-ballots');
    const ballotList = view.phase === 'vote' ? view.ballots || [] : [];
    const ballotKey = JSON.stringify([ballotList, view.colors]);
    if (ballots.dataset.key !== ballotKey) {
      ballots.dataset.key = ballotKey;
      ballots.hidden = !ballotList.length;
      ballots.replaceChildren(...(ballotList.length ? ['Voted: '] : []),
        ...ballotList.map(ballot => chip(ballot.name, ballot.name, ballot.voted)));
    }
  }

  Party.register('storyteller', {
    panel, render, title: 'Storyteller',
    reset: () => { clueCard = null; },
    acting: v => v.can_clue || (v.can_decoy && !v.own_card) || (v.can_vote && !v.own_vote),
    typing: v => v.can_clue ? clue : null,
    sitOutNote: (v, name, you) => (you ? v.can_clue : v.phase === 'clue' && v.storyteller === name)
      ? (you ? ' Your' : ' Their') + ' turn as storyteller is skipped.' : '',
    sittingOut: 'You’re sitting out. Your hand and score are kept for when you come back.',
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
