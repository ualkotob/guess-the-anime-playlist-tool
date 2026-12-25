"""Not This Year on the player page: the anime up now with the chips on it, the two choices on your turn, your secret
chips and your collection, everyone's collections and a compact year ruler, and each deck's count (shared parts in
party_html). Collections come as years only, so each update stays small on the tunnel.

With Show the years on (to learn the rules), the anime up now shows its year and cost, a line says what taking it
would do to your score, your own score so far shows under your chips, and the ruler outlines its year. All of it is
worked out here from the view: no extra traffic."""

HTML = r"""
<style>
  #not-this-year .nty-workspace { display: grid; grid-template-columns: minmax(0, 1fr); column-gap: 12px;
    align-items: start }
  #not-this-year .nty-main, #not-this-year .nty-own-shelf { min-width: 0 }
  @container party-content (min-width: 500px) {
    #not-this-year .nty-workspace:has(.nty-main:not([hidden])):has(.nty-own-shelf:not([hidden])) {
      grid-template-columns: minmax(0, 3fr) minmax(0, 2fr) }
  }
  #not-this-year .nty-up { display: flex; gap: 12px; align-items: flex-start; padding: 10px; background: #1a1a1a;
    border: 1px solid #2a2a2a; border-radius: 8px }
  #not-this-year .nty-cover { position: relative; flex: none; width: 110px }
  #not-this-year .nty-up img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain;
    background: #000; border-radius: 5px; cursor: zoom-in }
  #not-this-year .nty-cost { position: absolute; top: -4px; left: -4px; min-width: 28px; padding: 2px 5px;
    text-align: center; background: #000; border: 2px solid #ffc428; color: #ffc428; font-weight: 800;
    font-size: 1.25em; line-height: 1.1; pointer-events: none }
  #not-this-year .nty-up-body { min-width: 0; flex: 1 }
  #not-this-year .nty-up-title { margin: 0 0 6px; font-weight: 700; font-size: 1.05em; overflow-wrap: anywhere }
  #not-this-year .nty-up-title:empty { display: none }
  #not-this-year .nty-pile { margin: 0; color: #aaa }
  #not-this-year .nty-pile strong { color: #ffc428; font-size: 1.8em; margin-right: 6px }
  #not-this-year .nty-year { display: inline-block; margin: 8px 0 0; padding: 2px 12px; border-radius: 5px;
    background: #ffc428; color: #000; font-size: 1.5em; font-weight: 800; letter-spacing: .04em }
  #not-this-year .nty-year[data-hidden="true"] { background: #222; color: #666 }
  #not-this-year .nty-whose { margin: 8px 0 0; color: #ccc }
  #not-this-year .nty-effect { margin: 8px 0 0; color: #ccc; font-size: .92em; line-height: 1.4 }
  #not-this-year .nty-effect strong, #not-this-year .nty-score strong { color: #fff }
  #not-this-year .nty-score { margin: 6px 0 0; color: #ccc; font-size: .92em; line-height: 1.4 }
  #not-this-year .nty-choices { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px }
  #not-this-year .nty-choices button { min-height: 64px; padding: 6px 8px; border: none; border-radius: 8px; color: #fff;
    font: inherit; font-size: 1.15em; font-weight: 800; cursor: pointer; transition: background .15s }
  #not-this-year .nty-choices button small { display: block; font-size: .78em; font-weight: 600; opacity: .85 }
  #not-this-year .nty-take { background: #2a6a2a }
  #not-this-year .nty-take:hover:not(:disabled) { background: #3a8a3a }
  #not-this-year .nty-pass { background: #7a2a2a }
  #not-this-year .nty-pass:hover:not(:disabled) { background: #9a3a3a }
  #not-this-year .nty-choices button:disabled { opacity: .42; cursor: default }
  #not-this-year .nty-note { margin: 8px 0 0; color: #aaa; font-size: .9em; line-height: 1.4 }
  #not-this-year .nty-own-shelf { padding: 10px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px }
  #not-this-year .nty-chips { margin: 0; color: #ccc }
  #not-this-year .nty-chips strong { color: #ffc428; font-size: 1.6em; margin-right: 4px }
  #not-this-year .nty-runs { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 0; padding: 0; list-style: none }
  #not-this-year .nty-runs li { padding: 3px 8px; border-radius: 5px; background: #2a2a2a; font-weight: 700 }
  #not-this-year .nty-runs li small { margin-left: 6px; padding: 0 5px; border-radius: 3px; background: #ffc428;
    color: #000; font-weight: 800 }
  #not-this-year .nty-runs .nty-none { background: none; color: #888; font-weight: 400; padding-left: 0 }
  #not-this-year .nty-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px }
  #not-this-year .nty-list > li { padding: 8px 10px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px }
  #not-this-year .nty-list > li[data-turn="true"] { border-color: #ffc428 }
  #not-this-year .nty-list .nty-meta { margin-left: 6px; color: #aaa; font-size: .85em }
  #not-this-year .nty-list .nty-runs { margin-top: 6px }
  #not-this-year .nty-ruler { display: grid; grid-template-columns: repeat(11, minmax(0, 1fr)); gap: 3px }
  #not-this-year .nty-ruler span { padding: 3px 0; border-radius: 3px; background: #1a1a1a; border: 1px solid #2a2a2a;
    color: #888; font-size: .72em; font-weight: 700; text-align: center; line-height: 1.15 }
  #not-this-year .nty-ruler span small { display: block; color: #ffc428; font-size: .95em }
  #not-this-year .nty-ruler span[data-out="true"] { background: #333; color: #bbb; text-decoration: line-through }
  #not-this-year .nty-ruler span[data-up="true"] { border-color: #fff; box-shadow: 0 0 0 1px #fff; color: #fff }
  #not-this-year .nty-results li { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px }
  #not-this-year .nty-results .nty-sum { flex: 1 1 10em; color: #ccc }
  #not-this-year .nty-results .nty-points { padding: 2px 10px; border-radius: 5px; background: #3cc85a; color: #000;
    font-weight: 800 }
  #not-this-year .nty-results .nty-points[data-points="0"] { background: #555; color: #fff }
</style>
<section id="not-this-year" class="party-panel" hidden aria-label="Not This Year">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Not This Year</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="nty-rules"></ol>
    <h4>Scoring</h4>
    <ul class="nty-scoring"></ul>
  </div>
  <div class="nty-workspace">
    <div class="nty-main" hidden>
      <section class="pp-shelf nty-up-shelf">
        <h3>Up now</h3>
        <div class="nty-up">
          <div class="nty-cover">
            <img alt="" referrerpolicy="no-referrer">
            <span class="nty-cost" aria-label="Card value">?</span>
          </div>
          <div class="nty-up-body">
            <p class="nty-up-title"></p>
            <p class="nty-pile"></p>
            <span class="nty-year"></span>
            <p class="nty-effect" hidden></p>
            <p class="nty-whose"></p>
          </div>
        </div>
      </section>
      <section class="pp-shelf nty-act-shelf">
        <div class="nty-choices">
          <button type="button" class="nty-take"></button>
          <button type="button" class="nty-pass"></button>
        </div>
        <p class="nty-note"></p>
      </section>
    </div>
    <section class="pp-shelf nty-own-shelf" hidden>
      <h3>Your chips and collection</h3>
      <p class="nty-chips"></p>
      <p class="nty-score" hidden></p>
      <ul class="nty-runs nty-own-runs"></ul>
    </section>
  </div>
  <section class="pp-shelf nty-results-shelf" hidden><h3>The count</h3><ul class="nty-list nty-results"></ul></section>
  <section class="pp-shelf nty-table-shelf" hidden><h3>Everyone’s collections</h3><ul class="nty-list nty-table"></ul></section>
  <section class="pp-shelf nty-ruler-shelf" hidden><h3>The years</h3><div class="nty-ruler"></div></section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('not-this-year');
  const { chip, setText } = Party;
  const $ = selector => panel.querySelector(selector);
  let view = null;

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const chipsText = chips => chips + (chips === 1 ? ' chip' : ' chips');
  const item = (...parts) => {
    const li = document.createElement('li');
    li.append(...parts);
    return li;
  };
  const span = (className, text) => Object.assign(document.createElement('span'), { className, textContent: text });
  const DECK = ['deal', 'turn', 'reveal', 'count'];
  let latest = null, revealKey = null, revealAt = 0, revealTimer = null;

  // Years in a row, grouped, oldest first, each group with its cost (its oldest year's).
  function runsOf(years, first, lowest) {
    const runs = [];
    [...years].sort((a, b) => a - b).forEach(year => {
      const run = runs[runs.length - 1];
      if (run && year === run.years[run.years.length - 1] + 1) run.years.push(year);
      else runs.push({ years: [year], cost: lowest + year - first });
    });
    return runs;
  }

  const cardsTotal = years => runsOf(years, view.first_year, view.lowest).reduce((sum, run) => sum + run.cost, 0);
  const signed = value => value > 0 ? '+' + value : value < 0 ? '−' + -value : '±0';

  // On a take the screen rolls the year in on its plate: the page keeps the year back until it lands there
  // (year_in seconds after the take), so nobody reads it here first.
  function holdYear(snapshot) {
    const last = snapshot.last;
    if (snapshot.phase !== 'reveal' || last?.kind !== 'take') return snapshot;
    const key = snapshot.game + ':' + snapshot.turn;
    if (key !== revealKey) {
      revealKey = key;
      revealAt = Date.now() + (snapshot.year_in || 0) * 1000;
    }
    const wait = revealAt - Date.now();
    if (wait <= 0) return snapshot;
    clearTimeout(revealTimer);
    revealTimer = setTimeout(() => { if (latest) render(latest); }, wait + 30);
    const without = years => years.filter(year => year !== last.year);
    const hide = years => ({ years: without(years), runs: runsOf(without(years), snapshot.first_year, snapshot.lowest) });
    return {
      ...snapshot,
      current: snapshot.current && { ...snapshot.current, year: undefined },
      last: { ...last, year: null, held: true },
      players: snapshot.players.map(row => row.name === last.name ? { ...row, ...hide(row.years) } : row),
      own: snapshot.own && last.yours ? { ...snapshot.own, ...hide(snapshot.own.years) } : snapshot.own,
    };
  }

  // A collection as its runs: "2009–2012" with the run's cost, which is its oldest card's.
  function runItems(runs) {
    if (!runs.length) return [Object.assign(document.createElement('li'), { className: 'nty-none', textContent: 'No anime yet.' })];
    return runs.map(run => {
      const years = run.years.length > 1 ? run.years[0] + '–' + run.years[run.years.length - 1] : String(run.years[0]);
      const li = item(years);
      li.append(Object.assign(document.createElement('small'), { textContent: String(run.cost) }));
      li.title = run.years.length > 1 ? 'A run of ' + run.years.length + ': costs only its oldest, ' + run.cost : 'Costs ' + run.cost;
      return li;
    });
  }

  function renderRules() {
    const first = view.first_year, last = view.first_year + view.years - 1, low = view.lowest;
    const shown = Boolean(view.open_years);
    const key = JSON.stringify([first, view.scoring, view.chips_each, shown]);
    const rules = $('.nty-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    rules.replaceChildren(
      item('Each card is an anime, and its number is ', bold('the year it aired'), ': ' + first + ' costs ' + low + ', '
        + last + ' costs ' + (low + view.years - 1) + '. ', ...(shown ? [bold('The years are shown'),
        ' while each anime is up, to learn the rules. The full game hides them until someone takes it.']
        : ['The year stays hidden until someone takes it.'])),
      item('On your turn, ', bold('take it'), ' (the anime and every chip on it) or ', bold('pay a chip to pass'),
        ' it on. With no chips, you have to take it.'),
      item('The first turn on each anime gets ', bold(view.scoring.first_turn_extra + ' extra seconds'), '.'),
      item(shown ? 'Whoever takes it turns up the next one.' : 'Whoever takes it sees its year with everyone, and turns up the next one.'),
      item(bold('A run of years in a row costs only its oldest.'), ' ' + view.set_aside
        + ' years are set aside unseen, so a run can have a gap nobody can fill.'),
      item('Everyone starts each deck with ' + chipsText(view.chips_each) + '. Chips are secret until the count.'));
    const points = view.scoring.points;
    $('.nty-scoring').replaceChildren(
      item(bold('Your score:'), ' each run’s oldest card added up, minus your chips. ', bold('Lowest wins.')),
      item(shown ? 'While the years are shown, your page keeps your score so far for you.'
        : 'No running totals: keep track yourself, as at the table.'),
      item(bold('Each deck:'), ' first place +' + pointsText(points) + ', last place nothing, and the places between '
        + 'evenly spread, to the nearest point. Ties share their places’ points, rounded down.'));
  }

  function renderUp() {
    const shelf = $('.nty-main');
    const current = view.current;
    shelf.hidden = !current;
    if (!current) return;
    const image = $('.nty-up img');
    if (image.getAttribute('src') !== current.cover) image.src = current.cover;
    image.alt = current.title || 'The anime up now';
    image.onclick = () => Party.preview({ cover: current.cover, title: current.title || 'Not This Year' });
    setText($('.nty-up-title'), current.title || '');
    const pile = $('.nty-pile');
    pile.replaceChildren(bold(String(view.pile)), view.pile === 1 ? 'chip on it' : 'chips on it');
    const year = $('.nty-year');
    year.dataset.hidden = !current.year;
    setText(year, current.year ? String(current.year) : '? ? ? ?');
    const cardValue = current.year ? view.lowest + current.year - view.first_year : '?';
    const badge = $('.nty-cost');
    setText(badge, String(cardValue));
    badge.setAttribute('aria-label', 'Card value: ' + cardValue);
    renderEffect(current);
    const whose = $('.nty-whose');
    const last = view.last;
    if (view.phase === 'reveal' && last) {
      whose.replaceChildren(chip(last.name), ' took it' + (last.chips ? ', with ' + chipsText(last.chips) : '') + '.');
    } else if (view.turn_player) {
      whose.replaceChildren(...(view.my_turn ? [bold('Your turn')] : ['Whose turn: ', chip(view.turn_player)]));
    } else whose.replaceChildren();
  }

  // With the years shown: what taking the anime up now would do to your score (lowest wins).
  function renderEffect(current) {
    const effect = $('.nty-effect');
    effect.hidden = !(view.open_years && current.year && view.own && view.phase === 'turn');
    if (effect.hidden) return;
    const mine = view.own.years, year = current.year;
    const cards = cardsTotal([...mine, year]) - cardsTotal(mine);
    const runs = runsOf(mine, view.first_year, view.lowest);
    const below = runs.find(run => run.years.at(-1) === year - 1), above = runs.find(run => run.years[0] === year + 1);
    const named = run => run.years.length > 1 ? run.years[0] + '–' + run.years.at(-1) : String(run.years[0]);
    const card = below && above ? 'it links your ' + named(below) + ' and ' + named(above) + ', so your cards cost ' + -cards + ' less'
      : below ? 'it follows your ' + named(below) + ', so it costs nothing more'
      : above ? 'it goes in front of your ' + named(above) + ', so your cards cost ' + -cards + ' less'
      : 'the card costs ' + cards;
    const chips = view.pile ? '; the ' + chipsText(view.pile) + ' on it ' + (view.pile === 1 ? 'takes' : 'take') + ' '
      + view.pile + ' off' : '';
    effect.replaceChildren(view.my_turn ? 'If you take it: ' : 'If you took it: ', bold('score ' + signed(cards - view.pile)),
      ' (' + card + chips + ').');
  }

  function renderChoices() {
    if (!view.current) return;
    const take = $('.nty-take'), pass = $('.nty-pass');
    take.replaceChildren('Take it', Object.assign(document.createElement('small'),
      { textContent: view.pile ? '+' + chipsText(view.pile) : 'no chips on it' }));
    pass.replaceChildren('Pass', Object.assign(document.createElement('small'), { textContent: '−1 chip' }));
    take.disabled = !socket.connected || !view.my_turn;
    pass.disabled = !socket.connected || !view.can_pass;
    take.onclick = () => { if (view?.my_turn) Party.send({ choice: 'take' }); };
    pass.onclick = () => { if (view?.can_pass) Party.send({ choice: 'pass' }); };
    setText($('.nty-note'), view.my_turn
      ? (view.can_pass ? 'Tap one: it’s final. Time’s up passes for you while you have chips.'
        : 'No chips left: you have to take it.')
      : view.phase === 'reveal' ? 'Waiting for the next anime.' : 'Waiting for your turn.');
  }

  function renderOwn() {
    const own = view.own;
    const shelf = $('.nty-own-shelf');
    shelf.hidden = !own;
    if (!own) return;
    $('.nty-chips').replaceChildren(bold(String(own.chips)), (own.chips === 1 ? 'chip' : 'chips') + ' · only you can see them');
    const score = $('.nty-score');
    score.hidden = !view.open_years;
    if (view.open_years) {
      const cards = cardsTotal(own.years);
      score.replaceChildren('Your score so far: cards ' + cards + ' − ' + chipsText(own.chips) + ' = ',
        bold(String(cards - own.chips)), '. Lowest wins.');
    }
    const list = $('.nty-own-runs');
    const key = JSON.stringify(own.runs);
    if (list.dataset.key !== key) {
      list.dataset.key = key;
      list.replaceChildren(...runItems(own.runs));
    }
  }

  function renderTable() {
    const shelf = $('.nty-table-shelf');
    const rows = DECK.includes(view.phase) ? view.players : [];
    shelf.hidden = !rows.length;
    const list = $('.nty-table');
    const key = JSON.stringify([rows, view.colors]);
    if (shelf.hidden || list.dataset.key === key) return;
    list.dataset.key = key;
    list.replaceChildren(...rows.map(row => {
      const li = item(chip(row.name));
      li.dataset.turn = row.turn;
      if (row.turn) li.append(span('nty-meta', 'their turn'));
      if (row.away) li.append(span('nty-meta', 'away'));
      const runs = document.createElement('ul');
      runs.className = 'nty-runs';
      runs.replaceChildren(...runItems(row.runs));
      li.append(runs);
      return li;
    }));
  }

  function renderRuler() {
    const shelf = $('.nty-ruler-shelf');
    shelf.hidden = !DECK.includes(view.phase);
    if (shelf.hidden) return;
    const owners = {};
    view.players.forEach(row => row.years.forEach(year => { owners[year] = row.name; }));
    const out = new Set(view.out || []);
    const ruler = $('.nty-ruler');
    const up = view.open_years && view.phase === 'turn' ? view.current?.year : null;
    const key = JSON.stringify([owners, [...out], view.first_year, view.colors, up]);
    if (ruler.dataset.key === key) return;
    ruler.dataset.key = key;
    ruler.replaceChildren(...Array.from({ length: view.years }, (_, index) => {
      const year = view.first_year + index;
      const cell = document.createElement('span');
      cell.append(String(year), Object.assign(document.createElement('small'), { textContent: String(view.lowest + index) }));
      const owner = owners[year];
      if (owner) {
        const colors = view.colors?.[owner] || {};
        cell.style.background = colors.bg || '#444';
        cell.style.color = colors.text || '#fff';
        cell.title = year + ': ' + owner;
      } else if (out.has(year)) {
        cell.dataset.out = 'true';
        cell.title = year + ': set aside';
      }
      if (year === up) {
        cell.dataset.up = 'true';
        cell.title = year + ': up now';
      }
      return cell;
    }));
  }

  function renderResults() {
    const shelf = $('.nty-results-shelf');
    // The screen counts the chips out one player at a time: the page shows the count once it's over.
    const rows = ['recap', 'finished'].includes(view.phase) ? view.players.filter(row => row.result) : [];
    shelf.hidden = !rows.length;
    const list = $('.nty-results');
    const key = JSON.stringify([rows, view.colors]);
    if (shelf.hidden || list.dataset.key === key) return;
    list.dataset.key = key;
    const ordered = [...rows].sort((a, b) => a.result.place - b.result.place);
    list.replaceChildren(...ordered.map(row => {
      const result = row.result;
      const points = span('nty-points', '+' + pointsText(result.points));
      points.dataset.points = result.points;
      return item(span('nty-meta', '#' + result.place), chip(row.name),
        span('nty-sum', result.cards + ' − ' + chipsText(result.chips) + ' = ' + result.score), points);
    }));
  }

  function render(snapshot) {
    latest = snapshot;
    view = holdYear(snapshot);
    renderRules();
    const last = view.last;
    const titles = { lobby: 'Get ready', waiting: 'Next deck', deal: 'Get ready', count: 'The count',
                     recap: 'Deck results', finished: 'Final standings' };
    let title = titles[view.phase] || 'Not This Year';
    if (view.phase === 'deal' && view.starter) title = view.i_start ? 'You start' : view.starter + ' starts';
    else if (view.phase === 'turn') title = view.my_turn ? 'Your turn' : (view.turn_player ? view.turn_player + '’s turn' : 'Not This Year');
    else if (view.phase === 'reveal' && last) title = last.held ? last.name + ' takes it' : last.name + ' took ' + last.year;
    setText($('.pp-title'), title);
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const deck = view.round ? 'Deck ' + view.round + (view.ends.rounds ? ' of ' + view.ends.rounds : '') + ' · ' : '';
    let info = '';
    if (view.watching) info = deck + 'This deck was dealt before you joined. You’ll play from the next deck.';
    else if (view.phase === 'lobby') {
      info = (view.status ? view.status + ' ' : '') + view.active_players + ' joined. '
        + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
    } else if (view.phase === 'waiting') info = needMore || view.status || 'The next deck starts soon.';
    else if (view.phase === 'deal') {
      info = deck + 'A new deck: ' + view.left + ' anime, ' + chipsText(view.chips_each) + ' each.'
        + (view.open_years ? ' The years are shown this deck.'
          : view.years_hidden_now ? ' The years are hidden from now on: a year shows only when someone takes it.' : '');
    }
    else if (view.phase === 'turn') info = deck + view.left + ' left in the deck after this one.';
    else if (view.phase === 'reveal' && last?.held) info = 'Its year is rolling in on the screen…';
    else if (view.phase === 'reveal' && last) {
      if (last.joined) {
        const change = last.cost_change;
        const effect = change < 0 ? 'Collection cost drops by ' + -change + '.'
          : change === 0 ? 'Collection cost stays the same.' : 'Collection cost increases by ' + change + '.';
        info = 'Run: ' + last.run[0] + '–' + last.run[last.run.length - 1] + ' costs only ' + last.cost + '. ' + effect;
      } else info = 'It stands alone: it costs ' + last.cost + '.';
    } else if (view.phase === 'count') info = deck + 'The count is on the screen: everyone’s chips, from the highest score down.';
    else if (view.phase === 'recap') info = deck + (view.last_turn ? 'Final standings next.' : 'A new deck next.');
    setText($('.pp-info'), info);
    renderUp();
    renderChoices();
    renderOwn();
    renderResults();
    renderTable();
    renderRuler();
  }

  Party.register('not_this_year', {
    panel, render, title: 'Not This Year',
    acting: v => v.my_turn,
    standings: v => v.phase === 'recap' ? { heading: 'Overall standings', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
