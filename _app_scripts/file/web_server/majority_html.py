"""Majority on the player page: picking or writing the prompt, searching for an anime to answer (or to ban), and
the groups once they're out (shared parts in party_html)."""

HTML = r"""
<style>
  #majority .mj-prompt { margin: 12px 0 0; padding: 12px 14px; background: #111; border: 1px solid #2a2a2a;
    border-radius: 8px; font-size: 1.25em; font-weight: 800; line-height: 1.3; overflow-wrap: break-word }
  #majority .mj-prompt small { display: block; margin-top: 4px; color: #999; font-size: .62em; font-weight: 600 }
  #majority .mj-offers { display: grid; gap: 8px; margin-top: 12px }
  #majority .mj-offer { width: 100%; padding: 14px 12px; background: #1a1a1a; border: 2px solid #2a2a2a; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1.05em; font-weight: 700; text-align: left; cursor: pointer;
    transition: background .15s, border-color .15s }
  #majority .mj-offer:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #majority .mj-offer:disabled { cursor: default; opacity: .55 }
  #majority .mj-or { margin: 12px 0 6px; color: #999; font-size: .85em }
  #majority .mj-form { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px }
  #majority .mj-input { width: 100%; padding: 12px; background: #222; border: 1px solid #444; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1em }
  #majority .mj-input:focus { outline: none; border-color: #3a7abf }
  #majority .mj-submit { padding: 12px 16px; background: #2a6a2a; border: none; border-radius: 8px; color: #fff;
    font: inherit; font-size: 1em; cursor: pointer }
  #majority .mj-submit:hover:not(:disabled) { background: #3a8a3a }
  #majority .mj-submit:disabled { background: #444; cursor: default }
  #majority .mj-answer { margin-top: 12px }
  #majority .mj-answer[data-ban="true"] .mj-input:focus { border-color: #e64040 }
  #majority .mj-label { margin: 0 0 6px; color: #bbb; font-size: .9em }
  #majority .mj-answer[data-ban="true"] .mj-label { color: #ff9a9a }
  #majority .mj-current { display: flex; gap: 10px; align-items: center; margin: 0 0 10px; padding: 8px; background: #16261a;
    border: 2px solid #3cc85a; border-radius: 8px }
  #majority .mj-answer[data-ban="true"] .mj-current { background: #2a1416; border-color: #e64040 }
  #majority .mj-current img { flex: none; width: 44px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #majority .mj-current div { min-width: 0; font-weight: 700; line-height: 1.3; overflow-wrap: break-word }
  #majority .mj-current small { display: block; color: #9c9; font-size: .8em; font-weight: 600 }
  #majority .mj-answer[data-ban="true"] .mj-current small { color: #d99 }
  #majority .mj-results { display: grid; gap: 6px; margin-top: 8px }
  #majority .mj-result { display: flex; gap: 10px; align-items: center; width: 100%; padding: 6px; background: #1a1a1a;
    border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit; text-align: left; cursor: pointer }
  #majority .mj-result:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #majority .mj-result[data-chosen="true"] { border-color: #3cc85a }
  #majority .mj-answer[data-ban="true"] .mj-result[data-chosen="true"] { border-color: #e64040 }
  #majority .mj-result img { flex: none; width: 40px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #majority .mj-result div { min-width: 0; line-height: 1.25 }
  #majority .mj-result strong { display: block; font-size: .92em; overflow-wrap: break-word }
  #majority .mj-result small { display: block; color: #999; font-size: .78em; overflow-wrap: break-word }
  #majority .mj-hint { margin: 6px 0 0; color: #888; font-size: .85em }
  #majority .mj-groups { display: grid; gap: 8px; margin: 0 0 14px }
  #majority .mj-group { display: flex; gap: 10px; align-items: flex-start; padding: 8px; background: #1a1a1a;
    border: 2px solid #2a2a2a; border-radius: 8px }
  #majority .mj-group[data-winner="true"] { background: #2a2410; border-color: #ffc428 }
  #majority .mj-group[data-banned="true"] { background: #2a1416; border-color: #e64040 }
  #majority .mj-group[data-mine="true"] { box-shadow: 0 0 0 2px #3a7abf }
  #majority .mj-group img { flex: none; width: 44px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #majority .mj-group-body { min-width: 0; flex: 1 }
  #majority .mj-group-title { font-weight: 800; line-height: 1.25; overflow-wrap: break-word }
  #majority .mj-group-title small { margin-left: 6px; color: #aaa; font-weight: 700 }
  #majority .mj-group[data-banned="true"] .mj-group-title { text-decoration: line-through; text-decoration-color: #e64040 }
  #majority .mj-group-players { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; font-size: .8em }
  #majority .mj-result-box { margin: 0 0 14px; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; font-size: 1em; line-height: 1.5 }
  #majority .mj-result-box strong { color: #fff }
</style>
<section id="majority" class="party-panel" hidden aria-label="Majority">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Majority</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="mj-prompt" hidden></div>
    <div class="mj-pick" hidden>
      <div class="mj-offers"></div>
      <p class="mj-or">Or write your own:</p>
      <form class="mj-form mj-write">
        <input class="mj-input" maxlength="90" placeholder="An anime with…" aria-label="Your own prompt" autocomplete="off">
        <button type="submit" class="mj-submit">Use it</button>
      </form>
    </div>
    <div class="mj-answer" hidden>
      <p class="mj-label"></p>
      <div class="mj-current" hidden></div>
      <input class="mj-input mj-search" type="search" maxlength="80" placeholder="Search for an anime…"
             aria-label="Search for an anime" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="search">
      <div class="mj-results"></div>
      <p class="mj-hint" hidden></p>
    </div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="mj-rules"></ol>
    <h4>Scoring</h4>
    <ul class="mj-scoring"></ul>
  </div>
  <div class="mj-result-box" hidden></div>
  <div class="mj-groups" hidden></div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('majority');
  const { chip, setText } = Party;
  const promptBox = panel.querySelector('.mj-prompt');
  const pickBox = panel.querySelector('.mj-pick');
  const offersBox = panel.querySelector('.mj-offers');
  const writeForm = panel.querySelector('.mj-write');
  const writeInput = writeForm.querySelector('input');
  const answerBox = panel.querySelector('.mj-answer');
  const current = panel.querySelector('.mj-current');
  const search = panel.querySelector('.mj-search');
  const resultsBox = panel.querySelector('.mj-results');
  const hint = panel.querySelector('.mj-hint');
  const resultBox = panel.querySelector('.mj-result-box');
  const groupsBox = panel.querySelector('.mj-groups');
  let view = null;
  let searchId = 0;
  let searchTimer = null;
  let results = [];
  let resultsFor = '';
  let roundKey = '';

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const cover = (src, alt) => Object.assign(document.createElement('img'), { src, alt: alt || '', loading: 'lazy' });

  // ── picking the prompt ──
  writeForm.addEventListener('submit', event => {
    event.preventDefault();
    const text = writeInput.value.replace(/\s+/g, ' ').trim();
    if (view?.can_pick && text.length >= 3) Party.send({ clue: text });
  });
  writeInput.addEventListener('input', () => {
    writeForm.querySelector('.mj-submit').disabled = !view?.can_pick || writeInput.value.trim().length < 3;
  });

  function renderPick() {
    pickBox.hidden = !view.can_pick;
    Party.reroll(offersBox, 'Three new prompts. These three won’t come back.');
    if (!view.can_pick) return;
    const key = JSON.stringify([view.turn, view.offers]);
    if (offersBox.dataset.key !== key) {
      offersBox.dataset.key = key;
      offersBox.replaceChildren(...view.offers.map((text, index) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'mj-offer';
        button.textContent = text;
        button.onclick = () => { if (view.can_pick) Party.send({ choice: String(index) }); };
        return button;
      }));
    }
    offersBox.querySelectorAll('button').forEach(button => { button.disabled = !socket.connected; });
    writeForm.querySelector('.mj-submit').disabled = !socket.connected || writeInput.value.trim().length < 3;
  }

  // ── answering (or banning): search any anime ──
  function runSearch() {
    const query = search.value.trim();
    if (query.length < 2) {
      results = [];
      resultsFor = query;
      renderResults();
      return;
    }
    const id = ++searchId;
    socket.emit('party_search', { game: view.game, q: query, id });
  }
  search.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(runSearch, 220);
  });
  search.addEventListener('keydown', event => {
    if (event.key === 'Enter') { event.preventDefault(); clearTimeout(searchTimer); runSearch(); search.blur(); }
  });
  socket.on('party_search_results', data => {
    if (!data || data.id !== searchId) return;
    results = Array.isArray(data.results) ? data.results : [];
    resultsFor = data.q || '';
    renderResults();
  });

  function choose(result) {
    if (!(view.can_answer || view.can_ban)) return;
    Party.send({ card: result.id });
    clearTimeout(searchTimer);      // the pick shows above the box, which is clean for a change of mind
    search.value = '';
    results = [];
    resultsFor = '';
    renderResults();
  }

  function renderResults() {
    const chosenId = (view?.own_ban || view?.own_answer)?.id;
    resultsBox.replaceChildren(...results.map(result => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'mj-result';
      button.dataset.chosen = result.id === chosenId;
      const text = document.createElement('div');
      const details = [result.year || '', result.kind || ''].filter(Boolean).join(' · ');
      text.append(bold(result.title), Object.assign(document.createElement('small'), {
        textContent: [result.alt, details].filter(Boolean).join(' · ') }));
      button.append(cover(result.cover, result.title), text);
      button.disabled = !socket.connected || !(view?.can_answer || view?.can_ban);
      button.onclick = () => choose(result);
      return button;
    }));
    const query = search.value.trim();
    hint.hidden = !(query.length >= 2 && resultsFor === query && !results.length);
    setText(hint, 'Nothing found. Try another spelling, or its English or Japanese title.');
  }

  function renderAnswer() {
    const answering = view.can_answer || view.can_ban;
    answerBox.hidden = !answering && !(view.phase === 'answer' && (view.own_answer || view.own_ban));
    if (answerBox.hidden) return;
    const banning = view.role === 'banner';
    answerBox.dataset.ban = banning;
    setText(answerBox.querySelector('.mj-label'), banning
      ? 'Ban one anime. Anyone who names it scores nothing, and you get +' + pointsText(view.scoring.banner)
        + ' for each of them (up to ' + view.scoring.banner_most + ').'
      : 'Name the anime you think most people will.');
    const chosen = banning ? view.own_ban : view.own_answer;
    current.hidden = !chosen;
    const key = JSON.stringify([chosen, banning]);
    if (chosen && current.dataset.key !== key) {
      current.dataset.key = key;
      const text = document.createElement('div');
      text.append(chosen.title, Object.assign(document.createElement('small'), {
        textContent: (banning ? 'Your ban' : 'Your answer') + '. Search for another to change it until time’s up.' }));
      current.replaceChildren(cover(chosen.cover, chosen.title), text);
    }
    search.disabled = !socket.connected || !answering;
    renderResults();
  }

  // ── the groups, once the TV has shown them ──
  function renderGroups() {
    const shown = ['result', 'recap', 'finished'].includes(view.phase) && view.groups.length;
    groupsBox.hidden = !shown;
    if (!shown) return;
    const key = JSON.stringify([view.turn, view.groups, view.own_group, view.colors]);
    if (groupsBox.dataset.key === key) return;
    groupsBox.dataset.key = key;
    groupsBox.replaceChildren(...[...view.groups].reverse().map(group => {
      const row = document.createElement('div');
      row.className = 'mj-group';
      row.dataset.winner = group.winner;
      row.dataset.banned = group.banned;
      row.dataset.mine = view.own_group !== null && view.groups[view.own_group] === group;
      const body = document.createElement('div');
      body.className = 'mj-group-body';
      const title = document.createElement('div');
      title.className = 'mj-group-title';
      title.append(group.anime.title, Object.assign(document.createElement('small'), {
        textContent: '×' + group.players.length + (group.banned ? ' · banned' : group.winner ? ' · biggest' : '') }));
      const players = document.createElement('div');
      players.className = 'mj-group-players';
      players.append(...group.players.map(name => chip(name)));
      body.append(title, players);
      row.append(cover(group.anime.cover, group.anime.title), body);
      row.onclick = () => Party.preview(group.anime);
      return row;
    }));
  }

  function resultParts() {
    if (!['result', 'recap'].includes(view.phase) || !view.groups.length) return null;
    const mine = view.own_group !== null ? view.groups[view.own_group] : null;
    const award = (view.awards || []).find(entry => view.standings.some(player => player.you && player.name === entry.name));
    if (view.role === 'banner') {
      const caught = view.caught.length;
      const points = award ? ' +' + pointsText(award.points) + '.' : '';
      return caught ? [bold('Caught ' + caught + '!'), ' ', caught === 1 ? 'One player' : caught + ' players',
        ' named ' + (view.ban?.title || 'it') + '.' + points]
        : [bold('Nobody fell for it.'), ' Nobody named ' + (view.ban?.title || 'your ban') + '.' + points];
    }
    if (!mine) return view.seated ? [bold('No answer this time.')] : null;
    if (mine.banned) return [bold('Banned!'), ' ' + mine.anime.title + ' was the banned anime, so no points.'];
    if (mine.winner) return [bold('Biggest group!'), ' +' + pointsText(award?.points || 0) + ' with ' + mine.anime.title + '.'];
    if (mine.players.length === 1) return [bold('Only you'), ' named ' + mine.anime.title + '.'];
    return [bold('Not the biggest.'), ' ' + mine.players.length + ' of you named ' + mine.anime.title + '.'];
  }

  function renderResultBox() {
    const parts = resultParts();
    resultBox.hidden = !parts;
    if (!parts) return;
    const key = JSON.stringify([view.turn, view.phase === 'result' || view.phase === 'recap', parts.map(String)]);
    if (resultBox.dataset.key === key) return;
    resultBox.dataset.key = key;
    resultBox.replaceChildren(...parts);
  }

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.ban_setting, view.host_picks, view.reroll]);
    const rules = panel.querySelector('.mj-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    const item = (...parts) => {
      const li = document.createElement('li');
      li.append(...parts);
      return li;
    };
    rules.replaceChildren(
      view.host_picks ? item('The host picks a ', bold('prompt'), ' each round, like “An anime with a vampire”, or writes one.')
        : item('Each round, one player picks a ', bold('prompt'), ' from three, like “An anime with a vampire”, or writes one.'),
      ...(view.reroll ? [item('Once a round, the ' + (view.host_picks ? 'host' : 'picker') + ' can ', bold('re-roll'),
        ' for three new prompts. The old ones don’t come back.')] : []),
      item('Everyone names ', bold('an anime'), ' that fits: search for it by name.'),
      item('Name what you think ', bold('most people'), ' will. Answers from the same franchise count as the same answer.'),
      ...(view.ban_setting ? [item(bold('Banned answer:'), ' another player secretly bans an anime instead of answering. '
        + 'Anyone who names it scores nothing. (Needs ' + view.ban_minimum + ' players.)')] : []));
    const scoring = panel.querySelector('.mj-scoring');
    scoring.replaceChildren(
      item(bold('Biggest group:'), ' +' + pointsText(view.scoring.majority) + ' each. Tied groups all score; an anime only one player named never does.'),
      ...(view.ban_setting ? [item(bold('Banner:'), ' +' + pointsText(view.scoring.banner) + ' for each player who names the banned anime, up to +'
        + pointsText(view.scoring.banner_most) + '.')] : []));
  }

  function infoText() {
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const picker = view.host_picks ? 'The host' : (view.picker || 'The picker');
    switch (view.phase) {
      case 'lobby': return view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
      case 'waiting': return needMore || view.status || 'The next round starts soon.';
      case 'pick': return view.can_pick ? 'Pick a prompt for everyone, or write your own.' : picker + ' is picking a prompt.';
      case 'answer': {
        const count = view.answered + '/' + view.answering + ' in.';
        if (view.role === 'banner') return 'You’re the banner this round: you don’t answer. ' + count;
        return (view.banner ? view.banner + ' is secretly banning an anime. ' : '') + count;
      }
      case 'reveal': return 'Watch the screen.';
      case 'recap': return 'Round ' + view.round;
      default: return '';
    }
  }

  function render(snapshot, fresh) {
    view = snapshot;
    const key = [view.game, view.turn, view.role_revision].join('/');
    if (key !== roundKey) {         // a new round: a clean search box and prompt form
      roundKey = key;
      search.value = '';
      writeInput.value = '';
      results = [];
      resultsFor = '';
      clearTimeout(searchTimer);
    }
    renderRules();
    const titles = { lobby: 'Get ready', waiting: 'Next round', pick: view.can_pick ? 'Pick the prompt' : 'Choosing a prompt',
      answer: view.role === 'banner' ? 'Ban an anime' : 'Name an anime', reveal: 'The answers', result: 'The answers',
      recap: 'Round scores', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Majority');
    setText(panel.querySelector('.pp-info'), infoText());
    const showPrompt = view.prompt && ['answer', 'reveal', 'result', 'recap'].includes(view.phase);
    promptBox.hidden = !showPrompt;
    if (showPrompt) {
      const by = view.host_picks ? 'the host' : view.picker;
      const promptKey = JSON.stringify([view.prompt, by, view.written]);
      if (promptBox.dataset.key !== promptKey) {
        promptBox.dataset.key = promptKey;
        promptBox.replaceChildren(view.prompt, Object.assign(document.createElement('small'), {
          textContent: (view.written ? 'Written by ' : 'Picked by ') + (by || 'the picker') }));
      }
    }
    renderPick();
    renderAnswer();
    renderResultBox();
    renderGroups();
  }

  Party.register('majority', {
    panel, render, title: 'Majority',
    reset: () => { roundKey = ''; results = []; },
    acting: v => v.can_pick || ((v.can_answer && !v.own_answer) || (v.can_ban && !v.own_ban)),
    typing: v => (v.can_answer && !v.own_answer) || (v.can_ban && !v.own_ban) ? search : null,
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
