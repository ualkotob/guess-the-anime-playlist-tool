"""Bidding War on the player page: your two secret goals and credits, the anime up for bid, a keypad of amounts (each
in the same place all game), each sale's result, and what you've bought (shared parts in party_html)."""

HTML = r"""
<style>
  #bidding-war .bw-goals { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px }
  #bidding-war .bw-goal { padding: 10px 12px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px;
    border-left: 5px solid #4696eb }
  #bidding-war .bw-goal small { display: block; color: #889; font-size: .75em; font-weight: 700; letter-spacing: .06em;
    text-transform: uppercase }
  #bidding-war .bw-goal strong { display: block; margin-top: 2px; font-size: 1.15em; overflow-wrap: anywhere }
  #bidding-war .bw-credits { margin: 8px 0 0; color: #ccc; font-size: .95em }
  #bidding-war .bw-credits strong { color: #fff; font-size: 1.2em }
  #bidding-war .bw-lot { display: flex; gap: 12px; align-items: flex-start; padding: 10px; background: #1a1a1a;
    border: 1px solid #2a2a2a; border-radius: 8px }
  #bidding-war .bw-lot img { flex: none; width: 96px; aspect-ratio: 2 / 3; object-fit: contain; background: #000;
    border-radius: 5px; cursor: zoom-in }
  #bidding-war .bw-lot-body { min-width: 0; flex: 1 }
  #bidding-war .bw-lot-title { margin: 0 0 6px; font-weight: 700; font-size: 1.05em; overflow-wrap: anywhere }
  #bidding-war .bw-price { margin: 0; color: #aaa }
  #bidding-war .bw-price strong { color: #fff; font-size: 1.6em; margin-right: 6px }
  #bidding-war .bw-tags { display: flex; flex-wrap: wrap; gap: 5px; margin: 8px 0 0 }
  #bidding-war .bw-tag { padding: 2px 8px; border-radius: 4px; background: #eee; color: #000; font-size: .85em; font-weight: 700 }
  #bidding-war .bw-tag[data-mine="true"] { background: #3cc85a }
  #bidding-war .bw-result { display: inline-block; margin-top: 6px; padding: 2px 10px; border-radius: 5px;
    background: #3cc85a; color: #000; font-weight: 800 }
  #bidding-war .bw-result[data-points="0"] { background: #555; color: #fff }
  #bidding-war .bw-pad { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 6px }
  @container party-content (max-width: 480px) { #bidding-war .bw-pad { grid-template-columns: repeat(4, minmax(0, 1fr)) } }
  #bidding-war .bw-pad button { min-height: 52px; padding: 0; background: #2a6a2a; border: none; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1.3em; font-weight: 800; cursor: pointer; transition: background .15s }
  #bidding-war .bw-pad button:hover:not(:disabled) { background: #3a8a3a }
  #bidding-war .bw-pad button:disabled { background: #222; color: #555; cursor: default }
  #bidding-war .bw-pad-note { margin: 8px 0 0; color: #aaa; font-size: .9em; line-height: 1.4 }
  #bidding-war .bw-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px }
  #bidding-war .bw-list li { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; padding: 8px 10px;
    background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px }
  #bidding-war .bw-list .bw-name { flex: 1 1 12em; min-width: 0; font-weight: 700; overflow-wrap: anywhere }
  #bidding-war .bw-list .bw-meta { color: #aaa; font-size: .85em }
  #bidding-war .bw-everyone li { display: block }
  #bidding-war .bw-everyone p { margin: 4px 0 0; color: #aaa; font-size: .88em }
  #bidding-war .bw-everyone .bw-savings-won { color: #ffc428; font-weight: 700 }
</style>
<section id="bidding-war" class="party-panel" hidden aria-label="Bidding War">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Bidding War</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="bw-rules"></ol>
    <h4>Scoring</h4>
    <ul class="bw-scoring"></ul>
  </div>
  <section class="pp-shelf bw-own" hidden>
    <h3>Your secret goals</h3>
    <div class="bw-goals"></div>
    <p class="bw-credits"></p>
  </section>
  <section class="pp-shelf bw-lot-shelf" hidden>
    <h3>Up for bid</h3>
    <div class="bw-lot">
      <img alt="" referrerpolicy="no-referrer">
      <div class="bw-lot-body"><p class="bw-lot-title"></p><div class="bw-lot-detail"></div></div>
    </div>
  </section>
  <section class="pp-shelf bw-pad-shelf" hidden>
    <h3>Bid</h3>
    <div class="bw-pad"></div>
    <p class="bw-pad-note"></p>
  </section>
  <section class="pp-shelf bw-bought-shelf" hidden><h3>Your anime</h3><ul class="bw-list bw-bought"></ul></section>
  <section class="pp-shelf bw-everyone-shelf" hidden><h3>Everyone’s goals</h3><ul class="bw-list bw-everyone"></ul></section>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('bidding-war');
  const { chip, setText } = Party;
  const $ = selector => panel.querySelector(selector);
  const pad = $('.bw-pad');
  let view = null;

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const creditsText = credits => credits + (credits === 1 ? ' credit' : ' credits');
  const item = (...parts) => {
    const li = document.createElement('li');
    li.append(...parts);
    return li;
  };
  const tag = (text, mine = false) => {
    const span = Object.assign(document.createElement('span'), { className: 'bw-tag', textContent: text });
    span.dataset.mine = mine;
    return span;
  };

  function renderRules() {
    const scoring = view.scoring;
    const key = JSON.stringify(scoring);
    const rules = $('.bw-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    rules.replaceChildren(
      item('Anime from the playlist go up for auction ', bold('one at a time'), ', each with its theme.'),
      item('You have ', bold('two secret goals'), ': AniList tags or genres, like Mecha or Time Manipulation. Buy the anime that carry them.'),
      item('You have ', bold(creditsText(scoring.credits)), ' per auction. Each bid restarts the clock; the top bid when it runs out buys the anime.'),
      item('At the end of each auction all goals and credits are revealed. The next auction deals new goals and credits. Points carry across auctions.'));
    // What each goal is worth, never which is the easy one to spot.
    const [low, high] = [scoring.easy, scoring.hard].sort((a, b) => a - b);
    const each = low === high ? '+' + pointsText(low) : '+' + low + ' or +' + pointsText(high);
    $('.bw-scoring').replaceChildren(
      item(bold('Each of your goals'), ' on an anime you buy: ' + each + ', as shown with it.'),
      item(bold('Both on one anime:'), ' +' + pointsText(scoring.easy + scoring.hard) + '.'),
      ...(scoring.savings ? [item(bold('Most credits left in each auction:'), ' +' + pointsText(scoring.savings)
        + '. Tied players all score. Nobody gets the bonus if everyone spends all their credits.')] : []));
  }

  function renderOwn() {
    const own = view.own;
    const shelf = $('.bw-own');
    shelf.hidden = !own || view.phase === 'lobby';
    if (shelf.hidden) return;
    const key = JSON.stringify(own.goals);
    const goals = $('.bw-goals');
    if (goals.dataset.key !== key) {
      goals.dataset.key = key;
      goals.replaceChildren(...own.goals.map(goal => {
        const box = document.createElement('div');
        box.className = 'bw-goal';
        box.append(Object.assign(document.createElement('small'), { textContent: '+' + pointsText(goal.points) }),
          bold(goal.goal));
        return box;
      }));
    }
    const credits = $('.bw-credits');
    credits.replaceChildren(bold(String(own.credits)), (own.credits === 1 ? ' credit' : ' credits') + ' left');
    if (view.scoring.savings && ['briefing', 'bidding', 'sold', 'unsold'].includes(view.phase)) {
      credits.append(' · Most left this auction: +' + pointsText(view.scoring.savings));
    }
  }

  function renderLot() {
    const sale = view.phase === 'sold' ? view.sale : null;
    const lot = view.lot;
    const shelf = $('.bw-lot-shelf');
    shelf.hidden = !lot;
    if (!lot) return;
    setText(shelf.querySelector('h3'), sale ? (sale.buyer ? 'Sold' : 'Unsold') : 'Up for bid · lot ' + lot.number + ' of ' + lot.of);
    const image = $('.bw-lot img');
    if (image.getAttribute('src') !== lot.cover) image.src = lot.cover;
    image.alt = lot.title;
    image.onclick = () => Party.preview(lot);
    setText($('.bw-lot-title'), lot.title);
    const detail = $('.bw-lot-detail');
    const key = JSON.stringify([view.phase, view.price, view.leader, sale, view.colors]);
    if (detail.dataset.key === key) return;
    detail.dataset.key = key;
    if (!sale) {
      const price = document.createElement('p');
      price.className = 'bw-price';
      if (view.leader) price.append(bold(String(view.price)), 'top bid · ', chip(view.leader));
      else price.append('No bids yet. Any amount opens it.');
      detail.replaceChildren(price);
      return;
    }
    const parts = [];
    const line = document.createElement('p');
    line.className = 'bw-price';
    if (sale.buyer) {
      line.append(chip(sale.buyer), ' bought it for ', bold(String(sale.price)));
      const result = Object.assign(document.createElement('span'),
        { className: 'bw-result', textContent: '+' + pointsText(sale.points) });
      result.dataset.points = sale.points;
      parts.push(line, result);
    } else {
      line.textContent = 'Nobody bid.';
      parts.push(line);
    }
    const tags = document.createElement('div');
    tags.className = 'bw-tags';
    const matched = new Set(sale.matched || []);
    if (sale.tags.length) tags.append(...sale.tags.map(text => tag(text, matched.has(text))));
    else tags.append(Object.assign(document.createElement('span'), { className: 'bw-meta', textContent: 'None.' }));
    const label = Object.assign(document.createElement('p'), { className: 'bw-pad-note', textContent: 'Goals in play on it:' });
    parts.push(label, tags);
    detail.replaceChildren(...parts);
  }

  function renderPad() {
    const shelf = $('.bw-pad-shelf');
    const own = view.own;
    shelf.hidden = !own || view.phase !== 'bidding';
    if (shelf.hidden) return;
    const keys = view.start_credits;
    if (pad.children.length !== keys) {
      pad.replaceChildren(...Array.from({ length: keys }, (_, index) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = String(index + 1);
        button.setAttribute('aria-label', 'Bid ' + (index + 1));
        button.onclick = () => {
          if (!button.disabled && view?.can_bid) Party.send({ choice: String(index + 1) });
        };
        return button;
      }));
    }
    [...pad.children].forEach((button, index) => {
      const amount = index + 1;
      button.disabled = !socket.connected || !view.can_bid || amount <= view.price || amount > own.credits;
    });
    let note = '';
    if (view.paused) note = 'Paused: bids wait until the game carries on.';
    else if (view.leading) note = 'You’re the top bidder. Wait for someone to raise.';
    else if (own.credits <= 0) note = 'You’re out of credits. Watch the rest go.';
    else if (own.credits <= view.price) note = 'The bid is past the ' + creditsText(own.credits) + ' you have left.';
    else note = 'Tap an amount to bid it. Each bid restarts the clock.';
    setText($('.bw-pad-note'), note);
  }

  function renderBought() {
    const shelf = $('.bw-bought-shelf');
    const bought = view.own?.bought || [];
    shelf.hidden = !bought.length;
    const list = $('.bw-bought');
    const key = JSON.stringify(bought);
    if (shelf.hidden || list.dataset.key === key) return;
    list.dataset.key = key;
    list.replaceChildren(...bought.map(entry => {
      const name = Object.assign(document.createElement('span'), { className: 'bw-name', textContent: entry.title });
      const meta = Object.assign(document.createElement('span'), { className: 'bw-meta', textContent: creditsText(entry.price) });
      const result = Object.assign(document.createElement('span'), { className: 'bw-result', textContent: '+' + entry.points });
      result.dataset.points = entry.points;
      const tags = document.createElement('div');
      tags.className = 'bw-tags';
      tags.append(...entry.matched.map(text => tag(text, true)));
      const li = item(name, meta, result);
      if (entry.matched.length) li.append(tags);
      return li;
    }));
  }

  function renderEveryone() {
    const shelf = $('.bw-everyone-shelf');
    const everyone = view.everyone || [];
    shelf.hidden = !everyone.length;
    const list = $('.bw-everyone');
    const key = JSON.stringify([everyone, view.colors]);
    if (shelf.hidden || list.dataset.key === key) return;
    list.dataset.key = key;
    list.replaceChildren(...everyone.map(player => {
      const goals = Object.assign(document.createElement('p'),
        { textContent: player.goals.map(goal => goal.goal + ' (+' + goal.points + ')').join(' · ') });
      const bought = Object.assign(document.createElement('p'), {
        textContent: player.bought.length
          ? player.bought.map(entry => entry.title + ' +' + entry.points).join(' · ')
          : 'Bought nothing.'
      });
      const balance = Object.assign(document.createElement('p'), { textContent: creditsText(player.credits_left) + ' left' });
      if (player.savings_bonus) {
        balance.append(' · +' + pointsText(player.savings_bonus) + ' savings bonus');
        balance.className = 'bw-savings-won';
      }
      return item(chip(player.name), ' +' + player.total, goals, bought, balance);
    }));
  }

  function render(snapshot) {
    view = snapshot;
    renderRules();
    const lot = view.lot;
    const sale = view.sale;
    const titles = { lobby: 'Get ready', waiting: 'Next auction', briefing: 'Your goals', unsold: 'Out of credits', recap: 'Auction results',
                     finished: 'Final standings' };
    setText($('.pp-title'), view.phase === 'bidding' && lot ? lot.title
      : view.phase === 'sold' && sale ? (sale.buyer ? 'Sold to ' + sale.buyer : 'Unsold') : titles[view.phase] || 'Bidding War');
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    let info = '';
    const auction = view.round ? 'Auction ' + view.round + (view.ends.rounds ? ' of ' + view.ends.rounds : '') + ' · ' : '';
    if (view.watching) info = auction + 'The goals were dealt before you joined. '
      + (view.ends.rounds && view.round >= view.ends.rounds ? 'You’ll play the next time Bidding War starts.' : 'You’ll play in the next auction.');
    else if (view.phase === 'lobby') {
      info = (view.status ? view.status + ' ' : '') + view.active_players + ' joined. '
        + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
    } else if (view.phase === 'waiting') {
      info = needMore || view.status || 'The next auction starts soon.';
    } else if (view.phase === 'briefing') {
      info = auction + 'These are your new goals. Buy anime that carry them: ' + view.lot_count + ' go up for auction, one at a time.';
    } else if (view.phase === 'sold' && sale && sale.matched) {
      // The lot card below has the price, points and goals; this line only says what's new to the buyer.
      info = sale.matched.length ? 'It’s yours. Your goals on it are in green.' : 'It’s yours, but neither of your goals is on it.';
    } else if (view.phase === 'unsold') info = auction + 'Nobody can bid any more, so the rest go unsold.';
    else if (view.phase === 'recap') info = auction + (view.last_turn ? 'Final standings next.' : 'New goals and credits in the next auction.');
    else if (view.phase === 'bidding') info = auction.replace(/ · $/, '');
    setText($('.pp-info'), info);
    renderOwn();
    renderLot();
    renderPad();
    renderBought();
    renderEveryone();
  }

  Party.register('bidding_war', {
    panel, render, title: 'Bidding War',
    acting: v => v.can_bid,
    standings: v => v.phase === 'recap' ? { heading: 'Overall standings', round: true }
      : ['sold', 'unsold'].includes(v.phase) ? { heading: 'Standings', round: false }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
