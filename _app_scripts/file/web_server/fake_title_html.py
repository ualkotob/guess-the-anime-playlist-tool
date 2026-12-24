"""Fake Title on the player page: the cover (its title hidden), writing a made-up title, picking the real one, and
who wrote and picked what once it's out (shared parts in party_html)."""

HTML = r"""
<style>
  #fake-title .ft-cover { position: relative; width: min(58%, 260px); margin: 12px auto 0; aspect-ratio: 2 / 3;
    background: #000; border: 2px solid #2a2a2a; border-radius: 8px; overflow: hidden; cursor: zoom-in }
  #fake-title .ft-cover img { display: block; width: 100%; height: 100%; object-fit: cover }
  #fake-title .ft-cover p { position: absolute; inset: 0; display: grid; place-items: center; margin: 0; color: #777;
    font-size: .85em }
  #fake-title .ft-cover[data-real="true"] { border-color: #ffc428; box-shadow: 0 0 0 2px #ffc428 }
  @container party-content (min-width: 720px) {
    #fake-title .ft-body:is([data-layout="ballot"], [data-layout="write"]) { display: grid;
      grid-template-columns: minmax(0, 200px) minmax(0, 1fr);
      gap: 14px; align-items: start; margin-top: 12px }
    #fake-title .ft-body:is([data-layout="ballot"], [data-layout="write"]) > .ft-cover { width: 100%; margin: 0 }
    #fake-title .ft-body[data-layout="write"] > .ft-controls { align-self: center }
    #fake-title .ft-body[data-layout="write"] .ft-write, #fake-title .ft-body[data-layout="ballot"] .ft-options { margin: 0 }
  }
  #fake-title .ft-write { margin-top: 12px }
  #fake-title .ft-label { margin: 0 0 6px; color: #bbb; font-size: .9em }
  #fake-title .ft-form { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px }
  #fake-title .ft-input { display: block; width: 100%; padding: 12px; background: #222; border: 1px solid #444; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1em; line-height: 1.35; resize: none }
  #fake-title .ft-input:focus { outline: none; border-color: #3a7abf }
  #fake-title .ft-submit { padding: 12px 16px; background: #2a6a2a; border: none; border-radius: 8px; color: #fff;
    font: inherit; font-size: 1em; cursor: pointer }
  #fake-title .ft-submit:hover:not(:disabled) { background: #3a8a3a }
  #fake-title .ft-submit:disabled { background: #444; cursor: default }
  @container party-content (min-width: 720px) {
    #fake-title .ft-form { grid-template-columns: minmax(0, 1fr) }
    #fake-title .ft-input { min-height: 86px; font-size: 1.1em }
    #fake-title .ft-submit { min-height: 48px; font-weight: 700 }
  }
  #fake-title .ft-current { margin: 0 0 10px; padding: 10px 12px; background: #16261a; border: 2px solid #3cc85a;
    border-radius: 8px; font-weight: 700; line-height: 1.3; overflow-wrap: break-word }
  #fake-title .ft-current small { display: block; color: #9c9; font-size: .8em; font-weight: 600 }
  #fake-title .ft-problem { margin: 6px 0 0; color: #ff9a9a; font-size: .9em }
  #fake-title .ft-skip { width: 100%; margin-top: 12px; padding: 10px 12px; background: #1a1a1a; border: 1px dashed #555;
    border-radius: 8px; color: #ccc; font: inherit; font-size: .9em; cursor: pointer }
  #fake-title .ft-skip:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #fake-title .ft-skip:disabled { cursor: default; opacity: .55 }
  #fake-title .ft-options { display: grid; gap: 8px; margin-top: 12px }
  #fake-title .ft-option { display: flex; gap: 10px; align-items: flex-start; width: 100%; padding: 10px 12px;
    background: #1a1a1a; border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit; text-align: left }
  #fake-title button.ft-option { cursor: pointer; transition: background .15s, border-color .15s }
  #fake-title button.ft-option:hover:not(:disabled):not([data-selected="true"]) { background: #222; border-color: #3a7abf }
  #fake-title button.ft-option:disabled { cursor: default; opacity: .55 }
  #fake-title .ft-option[data-selected="true"] { background: #1a2e45; border-color: #3a7abf; opacity: 1 }
  #fake-title .ft-option[data-real="true"] { background: #2a2410; border-color: #ffc428; opacity: 1 }
  #fake-title .ft-option[data-fake="true"] { opacity: .8 }
  #fake-title .ft-letter { flex: none; width: 1.7em; height: 1.7em; display: grid; place-items: center; background: #000;
    border-radius: 4px; font-weight: 800 }
  #fake-title .ft-option[data-real="true"] .ft-letter { background: #ffc428; color: #000 }
  #fake-title .ft-option-body { min-width: 0; flex: 1 }
  #fake-title .ft-option-text { font-weight: 700; line-height: 1.3; overflow-wrap: break-word }
  #fake-title .ft-option-text small { margin-left: 6px; color: #999; font-size: .8em; font-weight: 600 }
  #fake-title .ft-option-who { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; margin-top: 5px;
    color: #aaa; font-size: .8em }
  #fake-title .ft-result { margin: 12px 0 0; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; font-size: 1em; line-height: 1.5; overflow-wrap: break-word }
  #fake-title .ft-result strong { color: #fff }
</style>
<section id="fake-title" class="party-panel" hidden aria-label="Fake Title">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Fake Title</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="ft-result" hidden></div>
    <div class="ft-body">
      <div class="ft-cover" hidden><img alt="The anime's cover, its title hidden"><p hidden>Loading the cover…</p></div>
      <div class="ft-controls">
        <div class="ft-write" hidden>
          <div class="ft-current" hidden></div>
          <p class="ft-label">Make up a title for this anime:</p>
          <form class="ft-form">
            <textarea class="ft-input" maxlength="80" rows="2" placeholder="Your made-up title"
              aria-label="Your made-up title" autocomplete="off" autocapitalize="words" enterkeyhint="send"></textarea>
            <button type="submit" class="ft-submit">Send</button>
          </form>
          <p class="ft-problem" hidden></p>
        </div>
        <button type="button" class="ft-skip" hidden>Know this one? Swap it for another cover</button>
        <div class="ft-options" hidden></div>
      </div>
    </div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol>
      <li>Each round shows the cover of an anime you probably haven't seen, with its title hidden.</li>
      <li>Everyone <strong>makes up a title</strong> for it, one that could pass for the real thing.</li>
      <li>Then everyone <strong>picks the real title</strong> out of all the titles written.</li>
      <li>With fewer than three made-up titles, real titles of other anime join in.</li>
    </ol>
    <h4>Scoring</h4>
    <ul class="ft-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<dialog class="pp-choice-dialog ft-swap-dialog" aria-labelledby="ft-swap-title" aria-describedby="ft-swap-message">
  <form method="dialog">
    <h2 id="ft-swap-title">Swap the cover?</h2>
    <p id="ft-swap-message"></p>
    <button type="submit" value="swap">Swap it</button>
    <button type="submit" value="cancel" autofocus>Keep this cover</button>
  </form>
</dialog>
<script>
(() => {
  const panel = document.getElementById('fake-title');
  const { chip, setText } = Party;
  const body = panel.querySelector('.ft-body');
  const coverBox = panel.querySelector('.ft-cover');
  const coverImage = coverBox.querySelector('img');
  const coverWait = coverBox.querySelector('p');
  const writeBox = panel.querySelector('.ft-write');
  const current = panel.querySelector('.ft-current');
  const form = panel.querySelector('.ft-form');
  const input = form.querySelector('.ft-input');
  const submit = form.querySelector('.ft-submit');
  const problem = panel.querySelector('.ft-problem');
  const skip = panel.querySelector('.ft-skip');
  const optionsBox = panel.querySelector('.ft-options');
  const result = panel.querySelector('.ft-result');
  const swapDialog = document.querySelector('.ft-swap-dialog');
  let swapTurn = null;            // the cover the swap dialog is about
  let view = null;
  let roundKey = '';

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const playersText = count => count + (count === 1 ? ' player' : ' players');
  const PROBLEMS = {
    real: 'That’s too close to the real title. Make one up!',
    length: 'Write a title of up to 80 characters.',
  };

  const clean = text => text.replace(/\s+/g, ' ').trim();
  let sentTitle = null;           // the box empties once the game has it, so a turned-down title stays to fix
  form.addEventListener('submit', event => {
    event.preventDefault();
    const text = clean(input.value);
    if (!view?.can_write || text.length < 2) return;
    sentTitle = text;
    Party.send({ clue: text });
  });
  input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      if (!event.repeat && !submit.disabled) form.requestSubmit();
    }
  });
  input.addEventListener('input', () => { submit.disabled = !view?.can_write || input.value.trim().length < 2; });
  // Swapping throws away the titles written so far, so the host is asked first once anyone has written one.
  skip.onclick = () => {
    if (!view?.can_skip) return;
    if (!view.written) {
      Party.send({ choice: 'skip' });
      return;
    }
    swapTurn = view.turn;
    setText(swapDialog.querySelector('p'), (view.written === 1 ? '1 player has' : view.written + ' players have')
      + ' already written a title for this cover. If you swap it, everyone writes a new one.');
    swapDialog.returnValue = '';
    swapDialog.showModal();
  };
  swapDialog.addEventListener('close', () => {
    if (swapDialog.returnValue === 'swap' && view?.can_skip && view.turn === swapTurn && socket.connected) {
      Party.send({ choice: 'skip' });
    }
    swapTurn = null;
  });
  coverBox.onclick = () => { if (view?.card?.cover) Party.preview(view.card); };

  function renderScoring(scoring) {
    const list = panel.querySelector('.ft-scoring');
    const key = JSON.stringify(scoring);
    if (!scoring || list.dataset.key === key) return;
    list.dataset.key = key;
    const item = (lead, text) => {
      const li = document.createElement('li');
      li.append(bold(lead), ' ', text);
      return li;
    };
    list.replaceChildren(item('Real title:', '+' + pointsText(scoring.found) + ' for picking it.'),
      item('Fooling:', '+' + pointsText(scoring.fooled) + ' for each player who picks your title.'));
  }

  function renderCover() {
    const card = view.card;
    const shown = Boolean(card) && ['write', 'vote', 'reveal', 'result'].includes(view.phase);
    coverBox.hidden = !shown;
    if (!shown) return;
    coverBox.dataset.real = Boolean(card.title);
    coverWait.hidden = Boolean(card.cover);
    coverImage.hidden = !card.cover;
    if (card.cover && coverImage.getAttribute('src') !== card.cover) coverImage.src = card.cover;
    coverImage.alt = card.title || 'The anime’s cover, its title hidden';
    const zoomKey = JSON.stringify([card.cover, card.title]);
    if (coverBox.dataset.zoomKey !== zoomKey) {
      coverBox.dataset.zoomKey = zoomKey;
      coverBox.querySelector('.pp-zoom-btn')?.remove();
      if (card.cover) coverBox.append(Party.zoomButton({ cover: card.cover, title: card.title || 'Anime cover' }));
    }
  }

  function renderWrite() {
    writeBox.hidden = !view.can_write;
    skip.hidden = !view.can_skip;
    skip.disabled = !socket.connected;
    if (!view.can_write) return;
    current.hidden = !view.own_fake;
    if (view.own_fake) {
      const key = view.own_fake;
      if (current.dataset.key !== key) {
        current.dataset.key = key;
        current.replaceChildren(view.own_fake, Object.assign(document.createElement('small'), {
          textContent: 'Your title. To change it, send a new one below until time’s up.' }));
      }
    }
    setText(panel.querySelector('.ft-label'), view.own_fake ? 'Change it:' : 'Make up a title for this anime:');
    problem.hidden = !view.fake_problem;
    setText(problem, PROBLEMS[view.fake_problem] || '');
    submit.disabled = !socket.connected || input.value.trim().length < 2;
  }

  function optionButton(option) {
    const voting = view.phase === 'vote';
    const revealed = view.phase === 'result' && 'real' in option;
    const element = document.createElement(voting ? 'button' : 'div');
    element.className = 'ft-option';
    if (voting) element.type = 'button';
    const body = document.createElement('div');
    body.className = 'ft-option-body';
    const text = document.createElement('div');
    text.className = 'ft-option-text';
    text.append(option.text);
    if (option.id === view.own_option) {
      text.append(Object.assign(document.createElement('small'), { textContent: '(yours)' }));
    }
    body.append(text);
    if (revealed) {
      element.dataset.real = Boolean(option.real);
      element.dataset.fake = !option.real;
      const who = document.createElement('div');
      who.className = 'ft-option-who';
      who.append(option.real ? 'The real title.' : option.house ? 'Another anime’s title.' : 'Made up by');
      option.authors.forEach(name => who.append(chip(name)));
      if (option.voters.length) {
        who.append(option.real ? ' Found by' : ' Fooled');
        option.voters.forEach(name => who.append(chip(name)));
      }
      body.append(who);
    }
    element.dataset.selected = option.id === view.own_vote;
    element.append(Object.assign(document.createElement('span'), { className: 'ft-letter', textContent: option.id }), body);
    if (voting) {
      element.disabled = !view.can_vote || option.id === view.own_option || !socket.connected;
      element.onclick = () => { if (view.can_vote && view.own_vote !== option.id) Party.send({ card: option.id }); };
    }
    return element;
  }

  function renderOptions() {
    const shown = ['vote', 'reveal', 'result'].includes(view.phase) && view.options.length > 0;
    optionsBox.hidden = !shown;
    body.dataset.layout = coverBox.hidden ? 'stacked' : shown ? 'ballot'
      : !writeBox.hidden || !skip.hidden ? 'write' : 'stacked';
    if (!shown) return;
    const key = JSON.stringify([view.turn, view.phase, view.options, view.own_vote, view.own_option, view.can_vote,
      socket.connected]);
    if (optionsBox.dataset.key === key) return;
    optionsBox.dataset.key = key;
    optionsBox.replaceChildren(...view.options.map(optionButton));
  }

  function renderResult() {
    let parts = null;
    if (view.phase === 'result' && view.seated && view.card?.title) {
      const real = view.options.find(option => option.real);
      const picked = view.options.find(option => option.id === view.own_vote);
      const mine = view.options.find(option => option.id === view.own_option);
      parts = [];
      const realText = real ? real.text : view.card.title;
      if (!view.dealt) parts.push('The real title was ', bold(realText), '. You’re in from the next round.');
      else if (!picked) parts.push(bold('No pick this time.'), ' The real title was ', bold(realText), '.');
      else if (picked.real) parts.push(bold('You found it!'), ' +' + pointsText(view.scoring.found) + '.');
      else {
        parts.push(bold('Fooled!'), ' The real title was ', bold(realText), '.');
      }
      if (mine) {
        const fooled = mine.voters.length;
        parts.push(document.createElement('br'), fooled
          ? 'Your title fooled ' + playersText(fooled) + ': +' + pointsText(fooled * view.scoring.fooled) + '.'
          : 'Your title fooled nobody this time.');
      }
    }
    result.hidden = !parts;
    if (parts) {
      const key = JSON.stringify([view.turn, view.own_vote, view.own_option]);
      if (result.dataset.key !== key) {
        result.dataset.key = key;
        result.replaceChildren(...parts);
      }
    }
  }

  function infoText() {
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const joiner = view.seated && !view.dealt ? 'You joined mid-round: you’re in from the next round. ' : '';
    switch (view.phase) {
      case 'lobby': return view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
      case 'waiting': return needMore || view.status || 'The next round starts soon.';
      case 'write': {
        const count = view.written + '/' + view.playing_count + ' in.';
        const swapped = view.status ? 'New cover. ' : '';
        return swapped + (view.can_write ? 'What could this anime be called? ' : joiner + 'Everyone’s writing a title. ') + count;
      }
      case 'vote': {
        const count = view.voted + '/' + view.playing_count + ' in.';
        return (view.can_vote ? 'Which is the real title? Tap another to change your pick until time’s up. ' : joiner + 'Everyone’s picking. ') + count;
      }
      case 'reveal': return 'Watch the screen.';
      case 'recap': return 'Round ' + view.round;
      default: return '';
    }
  }

  function render(snapshot) {
    view = snapshot;
    const key = view.game + '/' + view.turn;
    if (key !== roundKey) {         // a new round (or a new cover): a clean box
      roundKey = key;
      input.value = '';
      sentTitle = null;
    }
    if (sentTitle !== null && view.own_fake === sentTitle) {
      if (clean(input.value) === sentTitle) input.value = '';
      sentTitle = null;
    }
    if (swapDialog.open && (!view.can_skip || view.turn !== swapTurn)) swapDialog.close('cancel');
    renderScoring(view.scoring);
    const titles = { lobby: 'Get ready', waiting: 'Next round', write: 'Make up a title', vote: 'Pick the real title',
      reveal: 'The titles', result: 'The real title', recap: 'Round scores', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Fake Title');
    setText(panel.querySelector('.pp-info'), infoText());
    renderCover();
    renderWrite();
    renderOptions();
    renderResult();
  }

  Party.register('fake_title', {
    panel, render, title: 'Fake Title',
    reset: () => { roundKey = ''; },
    acting: v => (v.can_write && !v.own_fake) || (v.can_vote && !v.own_vote),
    typing: v => v.can_write && !v.own_fake ? input : null,
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
