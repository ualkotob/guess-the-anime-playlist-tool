"""Cash Out on the player page: the round's category, the anime up now with its coins, STAY or CASH OUT, your
coins (held while in, banked once out), the strikes, who's in with their coins, and the round's places (shared parts
in party_html)."""

HTML = r"""
<style>
  #cash-out .pp-head { padding: 10px 14px; margin-bottom: 10px }
  #cash-out .pp-header { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px 8px }
  #cash-out .pp-header > div:first-child { display: contents }
  #cash-out .pp-mode { grid-area: 1 / 1 }
  #cash-out .pp-title { grid-area: 2 / 1 / 3 / -1; margin: 0 }
  #cash-out .pp-header-actions { grid-area: 1 / 2; min-width: 0 }
  #cash-out .pp-header-actions .pp-seat-btn { min-height: 32px; padding: 4px 9px }
  #cash-out .pp-header-actions:has(.pp-host-actions:not([hidden])) { grid-area: 3 / 1 / 4 / -1; margin-left: 0 }
  #cash-out .pp-info { margin-top: 4px }
  #cash-out .co-category { display: block; font-size: 1.25em; font-weight: 800; line-height: 1.15;
    overflow-wrap: anywhere }
  #cash-out .co-coin { display: inline-block; width: 1em; height: 1em; margin-right: .3em; vertical-align: -.12em;
    border-radius: 50%; background: radial-gradient(circle at 35% 35%, #ffe68a 0 18%, #f6c434 19% 58%, #c48c14 59% 66%, #f6c434 67%);
    box-shadow: 0 0 0 1.5px #5c3a00 }
  #cash-out .co-up-shelf, #cash-out .co-people-shelf { max-width: 680px; margin-inline: auto }
  #cash-out .co-up { display: flex; gap: 12px; align-items: flex-start;
    background: #1a1a1a; border: 2px solid #333; border-radius: 10px; padding: 10px }
  #cash-out .co-up[data-verdict="fits"] { border-color: #3cc85a }
  #cash-out .co-up[data-verdict="misfit"] { border-color: #e64040 }
  #cash-out .co-art { position: relative; flex: 0 0 24%; max-width: 104px; padding: 0; border: 0; background: #000;
    border-radius: 6px; overflow: hidden; cursor: zoom-in }
  #cash-out .co-art img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain }
  #cash-out .co-zoom-label { position: absolute; right: 3px; bottom: 3px; padding: 2px 5px; border-radius: 4px;
    background: rgba(0, 0, 0, .8); color: #fff; font: inherit; font-size: .72em }
  #cash-out .co-about { flex: 1; min-width: 0 }
  #cash-out .co-count { color: #889; font-size: .8em; font-weight: 700; letter-spacing: .06em; text-transform: uppercase }
  #cash-out .co-name { margin: 4px 0 8px; font-size: 1.1em; font-weight: 800; line-height: 1.25; overflow-wrap: anywhere }
  #cash-out .co-value { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 10px; font-weight: 800 }
  #cash-out .co-pay { font-size: 1.6em; color: #ffd75a; white-space: nowrap }
  #cash-out .co-or { color: #889; font-size: 1.2em }
  #cash-out .co-miss { font-size: 1.15em; color: #ff8a80; white-space: nowrap }
  #cash-out .co-pay small, #cash-out .co-miss small { font-size: .6em; font-weight: 700; letter-spacing: .03em }
  #cash-out .co-x { display: inline-block; width: 1em; height: 1em; margin-right: .3em; vertical-align: -.12em;
    border-radius: 50%; background: #e64040; box-shadow: 0 0 0 1.5px #000; color: #fff; font-size: 1em;
    line-height: 1em; text-align: center }
  #cash-out .co-x::before { content: '✕'; font-size: .7em; font-weight: 900; vertical-align: .12em }
  #cash-out .co-up[data-verdict="fits"] .co-miss, #cash-out .co-up[data-verdict="misfit"] .co-pay {
    opacity: .35; text-decoration: line-through 3px }
  #cash-out .co-verdict { margin-top: 6px; font-weight: 700; line-height: 1.4 }
  #cash-out .co-tag { display: inline-block; margin-right: 6px; padding: 1px 8px; border-radius: 5px; font-weight: 800 }
  #cash-out .co-tag.fits { background: #3cc85a; color: #000 }
  #cash-out .co-tag.misfit { background: #e64040; color: #fff }
  #cash-out .co-choose { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 8px auto 0 }
  #cash-out .co-choose button { min-height: 52px; padding: 8px 4px; border: 3px solid transparent; border-radius: 10px; color: #fff;
    font: inherit; font-size: 1.25em; font-weight: 800; letter-spacing: .04em; cursor: pointer; transition: background .15s }
  #cash-out .co-stay { background: #24466e }
  #cash-out .co-stay:hover:not(:disabled) { background: #2e5a8c }
  #cash-out .co-leave { background: #7a5a10 }
  #cash-out .co-leave:hover:not(:disabled) { background: #96701a }
  #cash-out .co-choose button[aria-pressed="true"] { border-color: #fff; box-shadow: 0 0 0 3px #5af }
  #cash-out .co-choose button:disabled { opacity: .5; cursor: default }
  #cash-out .co-hint { margin: 5px auto 0; color: #999; font-size: .85em; text-align: center }
  #cash-out .co-mine { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; max-width: 680px;
    margin: 0 auto 8px; padding: 6px 10px;
    background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 10px; color: #ccc }
  #cash-out .co-mine[data-ending="true"] { grid-template-columns: 1fr }
  #cash-out .co-mine > span { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 1px }
  #cash-out .co-mine .co-metric-label { color: #aaa; font-size: .8em; line-height: 1.2 }
  #cash-out .co-mine strong { color: #fff; font-size: 1.25em; font-variant-numeric: tabular-nums }
  #cash-out .co-mine .co-strikes strong { color: #ff8a80 }
  #cash-out .co-mine .co-danger { background: #512023; border-radius: 6px }
  @container party-content (max-width: 400px) {
    #cash-out .co-up { padding: 8px; gap: 8px }
    #cash-out .co-art { max-width: 76px }
    #cash-out .co-value { column-gap: 6px }
    #cash-out .co-pay { font-size: 1.35em }
    #cash-out .co-miss { font-size: 1em }
  }
  #cash-out .co-people { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px }
  #cash-out .co-people li { display: flex; align-items: center; gap: 8px; padding: 6px 10px; background: #1a1a1a;
    border: 1px solid #2a2a2a; border-radius: 8px; color: #888 }
  #cash-out .co-people li[data-status="out"] { opacity: .7 }
  #cash-out .co-people .co-coins { margin-left: auto; color: #ccc; font-variant-numeric: tabular-nums; white-space: nowrap }
  #cash-out .co-people .co-bust { padding: 0 6px; border-radius: 4px; background: #e64040; color: #fff; font-weight: 800 }
  #cash-out .co-people .co-in { padding: 0 6px; border-radius: 4px; background: #3cc85a; color: #000; font-weight: 800 }
  #cash-out .co-people .co-pts { padding: 0 6px; border-radius: 4px; background: #fff; color: #000; font-weight: 800 }
</style>
<section id="cash-out" class="party-panel" hidden aria-label="Cash Out">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Cash Out</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="co-rules"></ol>
    <h4>Scoring</h4>
    <ul class="co-scoring"></ul>
  </div>
  <div class="co-mine" hidden></div>
  <section class="pp-shelf co-up-shelf" hidden aria-label="Up now">
    <div class="co-up">
      <button type="button" class="co-art"><img alt=""><span class="co-zoom-label" aria-hidden="true">Zoom</span></button>
      <div class="co-about">
        <div class="co-count"></div>
        <div class="co-name"></div>
        <div class="co-value"></div>
        <div class="co-verdict" hidden></div>
      </div>
    </div>
    <div class="co-choose" hidden>
      <button type="button" class="co-stay" data-choice="stay">STAY</button>
      <button type="button" class="co-leave" data-choice="leave">CASH OUT</button>
    </div>
    <p class="co-hint" hidden></p>
  </section>
  <section class="pp-shelf co-people-shelf" hidden><h3>Coins</h3><ul class="co-people"></ul></section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('cash-out');
  const { chip, setText } = Party;
  const upShelf = panel.querySelector('.co-up-shelf');
  const up = panel.querySelector('.co-up');
  const art = panel.querySelector('.co-art');
  const choose = panel.querySelector('.co-choose');
  const hint = panel.querySelector('.co-hint');
  const mine = panel.querySelector('.co-mine');
  const peopleShelf = panel.querySelector('.co-people-shelf');
  let view = null;

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const coin = () => Object.assign(document.createElement('span'), { className: 'co-coin', ariaHidden: 'true' });
  const coins = n => n + (n === 1 ? ' coin' : ' coins');
  const points = n => n + (n === 1 ? ' point' : ' points');
  const nth = n => ({ 1: 'first', 2: 'second', 3: 'third' })[n] || n + 'th';
  const item = (...parts) => {
    const li = document.createElement('li');
    li.append(...parts);
    return li;
  };

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.strike_limit]);
    const rules = panel.querySelector('.co-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    rules.replaceChildren(
      item('Each round has a ', bold('category'), ', and a deck of anime: ', bold('most fit it, some don’t'), '.'),
      item('The anime turn up one at a time, each with its theme and the ', bold('coins'), ' it pays if it fits.'),
      item('Before each verdict, choose in secret: ', bold('STAY'), ' or ', bold('CASH OUT'), '.'),
      item('You can join until the first decision closes. After that, join from the next deck.'),
      item('Cashing out ', bold('banks your coins'), ', plus your share of the coins lying on the path.'),
      item('If it fits, everyone who stayed ', bold('shares its coins'), '. If not, it’s a ', bold('strike'),
        ': the ' + nth(view.strike_limit) + ' strike ', bold('busts'), ' everyone still in.'));
    panel.querySelector('.co-scoring').replaceChildren(
      item(bold('Most coins banked in a round:'), ' +' + points(view.scoring.first) + '.'),
      item(bold('Second:'), ' +' + points(view.scoring.second) + '. ', bold('Third:'), ' +' + points(view.scoring.third) + '.'),
      item(bold('From 7 players:'), ' every other place in the top half +' + points(view.scoring.third) + ' too.'),
      item('Coins start from nothing ', bold('every round'), '.'));
  }

  // ── the anime up now ──
  function verdictText(verdict) {
    const tag = Object.assign(document.createElement('span'), {
      className: 'co-tag ' + (verdict.fits ? 'fits' : 'misfit'), textContent: verdict.fits ? 'FITS' : 'DOESN’T FIT' });
    let line;
    if (verdict.fits) {
      // The split spelled out: N coins dealt round the players who stayed, the rest left lying on the path.
      const ways = verdict.stayers.length;
      const left = verdict.left ? ', ' + verdict.left + ' left on the path' : '';
      if (!ways) line = 'Nobody stayed for it: all ' + coins(verdict.coins) + ' left on the path.';
      else if (!verdict.each) line = coins(verdict.coins) + ' split ' + ways + ' ways: too few to share' + left + '.';
      else if (ways === 1) line = '+' + coins(verdict.each) + ' for the only one who stayed.';
      else line = coins(verdict.coins) + ' split ' + ways + ' ways: +' + verdict.each + ' each' + left + '.';
    } else if (verdict.bust) {
      line = 'Bust! Everyone still in loses the coins they were holding.';
    } else {
      line = 'Strike ' + verdict.strike + ' of ' + view.strike_limit + '.';
    }
    return [tag, verdict.fact + '. ' + line];
  }

  function renderUp() {
    const current = view.current;
    upShelf.hidden = !current;
    if (!current) return;
    const verdict = current.verdict;
    up.dataset.verdict = verdict ? (verdict.fits ? 'fits' : 'misfit') : '';
    const image = art.querySelector('img');
    if (image.getAttribute('src') !== current.cover) image.src = current.cover;
    image.alt = current.title;
    art.setAttribute('aria-label', 'View ' + current.title);
    art.onclick = () => Party.preview(current);
    setText(panel.querySelector('.co-count'), 'Anime ' + current.number + ' of ' + current.of);
    setText(panel.querySelector('.co-name'), current.title);
    const value = panel.querySelector('.co-value');
    const valueKey = String(current.coins);
    if (value.dataset.key !== valueKey) {
      // What it can come to: its coins if it fits, or a strike (and no coins) if it doesn't.
      value.dataset.key = valueKey;
      const pay = Object.assign(document.createElement('span'), { className: 'co-pay' });
      pay.append(coin(), coins(current.coins), ' ', Object.assign(document.createElement('small'), { textContent: 'if it fits' }));
      const miss = Object.assign(document.createElement('span'), { className: 'co-miss' });
      miss.append(Object.assign(document.createElement('span'), { className: 'co-x', ariaHidden: 'true' }), 'strike ',
        Object.assign(document.createElement('small'), { textContent: 'if not' }));
      value.replaceChildren(pay, Object.assign(document.createElement('span'), { className: 'co-or', textContent: '/' }), miss);
    }
    const box = panel.querySelector('.co-verdict');
    const cash = current.cash_out;
    box.hidden = !cash;
    if (cash) {
      const key = JSON.stringify([current.id, cash, verdict]);
      if (box.dataset.key !== key) {
        box.dataset.key = key;
        if (verdict) box.replaceChildren(...verdictText(verdict));
        else setText(box, cash.leavers.length
          ? cash.leavers.join(', ') + ' cashed out' + (cash.taken ? ' · +' + coins(cash.taken) + ' each off the path' : '') + '.'
          : 'Everyone stayed.');
      }
    }
    choose.hidden = !view.can_choose;
    hint.hidden = !view.can_choose;
    if (view.can_choose) {
      choose.querySelectorAll('button').forEach(button => {
        button.setAttribute('aria-pressed', view.choice === button.dataset.choice);
        button.disabled = !socket.connected;
      });
      setText(hint, view.choice
        ? 'Selected ' + (view.choice === 'stay' ? 'STAY' : 'CASH OUT') + ' · Change until time’s up.'
        : 'No choice = stay · Change until time’s up.');
    }
  }
  choose.querySelectorAll('button').forEach(button => {
    button.onclick = () => {
      if (!button.disabled && view?.can_choose) Party.send({ choice: button.dataset.choice });
    };
  });

  // ── your coins, the strikes, the path ──
  function renderMine() {
    const own = view.own;
    const show = Boolean(own) && ['decide', 'verdict', 'intro', 'end'].includes(view.phase);
    mine.hidden = !show;
    if (!show) return;
    const key = JSON.stringify([own, view.strikes, view.on_path, view.phase === 'end']);
    if (mine.dataset.key !== key) {
      mine.dataset.key = key;
      const metric = (label, value, coinIcon = false, className = '') => {
        const cell = Object.assign(document.createElement('span'), { className });
        const caption = Object.assign(document.createElement('span'), { className: 'co-metric-label', textContent: label });
        const amount = bold(String(value));
        if (coinIcon) amount.prepend(coin());
        cell.append(caption, amount);
        return cell;
      };
      const ending = view.phase === 'end';
      const label = own.status === 'bust' ? 'Bust · lost coins' : own.status === 'in' && !ending ? 'You’re holding' : 'You banked';
      mine.dataset.ending = String(ending);
      const parts = [metric(label, (own.pouch || 0) + (own.chest || 0), true)];
      if (!ending) {
        const warning = view.strikes === view.strike_limit - 1;
        parts.push(metric(warning ? 'One more busts' : 'Strikes', view.strikes + ' / ' + view.strike_limit,
          false, 'co-strikes' + (warning ? ' co-danger' : '')), metric('On the path', view.on_path, true));
      }
      mine.replaceChildren(...parts);
    }
  }

  function renderPeople() {
    const ending = view.phase === 'end';
    const rows = ending ? view.places : view.players;
    peopleShelf.hidden = !rows?.length;
    if (peopleShelf.hidden) return;
    setText(peopleShelf.querySelector('h3'), ending ? 'This round' : 'Players');
    const key = JSON.stringify(rows);
    const list = peopleShelf.querySelector('.co-people');
    if (list.dataset.key === key) return;
    list.dataset.key = key;
    list.replaceChildren(...rows.map(row => {
      const li = document.createElement('li');
      const amount = Object.assign(document.createElement('span'), { className: 'co-coins' });
      if (ending) {
        li.append(row.coins ? nth(row.place).replace(/^./, c => c.toUpperCase()) : '—', chip(row.name));
        amount.append(coin(), String(row.coins));
        if (row.points) amount.append(' ', Object.assign(document.createElement('span'), {
          className: 'co-pts', textContent: '+' + row.points }));
      } else {
        li.dataset.status = row.status;
        li.append(chip(row.name));
        if (row.status === 'bust') li.append(Object.assign(document.createElement('span'), { className: 'co-bust', textContent: 'BUST' }));
        else if (row.status === 'in') li.append(Object.assign(document.createElement('span'), { className: 'co-in', textContent: 'IN' }));
        else li.append('cashed out');
        amount.append(coin(), String((row.pouch || 0) + (row.chest || 0)));
      }
      li.append(amount);
      return li;
    }));
  }

  function render(snapshot, fresh) {
    view = snapshot;
    renderRules();
    const titles = { lobby: 'Get ready', waiting: 'Next round', recap: 'Round scores', finished: 'Final standings' };
    const title = panel.querySelector('.pp-title');
    if (view.category && ['intro', 'decide', 'verdict', 'end'].includes(view.phase)) {
      const key = view.category.title;
      if (title.dataset.key !== key) {
        title.dataset.key = key;
        title.replaceChildren(Object.assign(document.createElement('span'), {
          className: 'co-category', textContent: view.category.title }));
      }
    } else {
      title.dataset.key = '';
      setText(title, titles[view.phase] || 'Cash Out');
    }
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const late = view.joined_late ? 'You’ll be dealt in next round. ' : '';
    const ended = { bust: 'Bust! ', out: 'Everyone cashed out. ', deck: 'The deck ran out. ' }[view.outcome] || '';
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || view.status || 'The next round starts soon.',
      intro: late + (view.category ? view.category.rule + ' ' : '') + view.deck + ' anime, ' + view.misfits + ' don’t fit.',
      decide: late + (view.can_choose ? 'Choose in secret. '
        : view.own && view.own.status !== 'in' ? 'You’re out of this round: watch the rest play it out. ' : '')
        + view.decided + '/' + view.deciding + ' chosen.',
      verdict: late + (view.current?.verdict ? '' : 'Choices locked. Checking the category…'),
      end: ended + 'The places score.',
      recap: 'Round ' + view.round, finished: '',
    }[view.phase] || '';
    setText(panel.querySelector('.pp-info'), info);
    renderUp();
    renderMine();
    renderPeople();
  }

  Party.register('cash_out', {
    panel, render, title: 'Cash Out',
    acting: v => v.can_choose && !v.choice,
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
