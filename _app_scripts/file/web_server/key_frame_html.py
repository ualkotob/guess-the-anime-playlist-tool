"""Key Frame on the player page: pick a theme (or re-roll them all once), then set the second each frame appears (tap a number from 1 to 20),
then where it was and what you got (shared parts in party_html).

The page never shows where the song is: its sound can be a few seconds behind on a stream, and the seconds that count
are the ones on the screen. A tap is shown here at once, and nobody else's page hears of it."""

HTML = r"""
<style>
  #key_frame .kf-page { display: flex; flex-direction: column; gap: 12px; margin-bottom: 14px }
  #key_frame .kf-page .pp-head { margin: 0 }
  #key_frame .kf-refused { margin: 0; padding: 10px 12px; background: #2c2213; border: 1px solid #a8742a; border-radius: 10px;
    font-weight: 700; line-height: 1.4 }

  #key_frame .pp-reroll { margin-top: 0 }

  /* the themes to pick from */
  #key_frame .kf-themes { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px }
  #key_frame .kf-theme { position: relative; background: #1e1e1e; border: 2px solid #333; border-radius: 6px; overflow: hidden }
  #key_frame .kf-theme[data-on="true"] { border-color: #3a7abf; box-shadow: 0 0 0 2px #3a7abf; background: #16263a }
  #key_frame .kf-pick { display: block; width: 100%; height: 100%; padding: 0; border: 0; background: transparent; color: #ccc;
    font: inherit; text-align: center; cursor: pointer }
  #key_frame .kf-pick:disabled { cursor: default }
  #key_frame .kf-pick img { display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain; background: #000 }
  #key_frame .kf-words { display: block; min-width: 0; padding: 5px 6px 7px }
  #key_frame .kf-words > * { display: -webkit-box; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere;
    line-height: 1.25 }
  #key_frame .kf-words strong { color: #fff; font-size: .85em; -webkit-line-clamp: 2 }
  #key_frame .kf-words b { margin-top: 3px; color: #9ccdf7; font-size: .8em; -webkit-line-clamp: 1 }
  #key_frame .kf-words small { margin-top: 2px; color: #999; font-size: .75em; -webkit-line-clamp: 2 }

  /* the theme that's up, and the seconds */
  #key_frame .kf-up { display: flex; gap: 12px; align-items: center; padding: 10px 12px; background: #1a1a1a;
    border: 1px solid #2a2a2a; border-radius: 10px }
  #key_frame .kf-up img { flex: none; width: 52px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000;
    cursor: zoom-in }
  #key_frame .kf-up div { min-width: 0; line-height: 1.4; overflow-wrap: anywhere }
  #key_frame .kf-up strong { display: block; color: #fff; font-size: 1.05em }
  #key_frame .kf-up small { display: block; margin-top: 4px; color: #aaa; font-size: .85em }
  #key_frame .kf-seconds { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px }
  #key_frame .kf-second { min-height: 58px; padding: 4px; background: #222; border: 2px solid #3a3a3a; border-radius: 10px;
    color: #eee; font: inherit; font-size: 1.35em; font-weight: 800; cursor: pointer }
  #key_frame .kf-second:hover:not(:disabled):not([aria-pressed="true"]) { border-color: #3a7abf }
  #key_frame .kf-second[aria-pressed="true"] { background: #2a6fb5; border-color: #9ccdf7; color: #fff }
  #key_frame .kf-second:disabled { opacity: .55; cursor: default }
  #key_frame .kf-second[aria-pressed="true"]:disabled { opacity: 1 }
  #key_frame .kf-second[data-off="0"] { background: #2f9e4c; border-color: #3cc85a; color: #fff; opacity: 1 }
  #key_frame .kf-second[data-off="1"] { border-color: #ffc83c; opacity: 1 }
  #key_frame .kf-second[data-off="2"] { border-color: #ff963c; opacity: 1 }
  #key_frame .kf-second[data-mine="true"] { outline: 3px solid #fff; outline-offset: 1px; opacity: 1 }
  #key_frame .kf-result { margin: 0; padding: 12px; border-radius: 10px; background: #111; border: 2px solid #555; text-align: center;
    font-weight: 700; line-height: 1.4 }
  #key_frame .kf-result[data-got="true"] { border-color: #3cc85a }
  #key_frame .kf-result b { display: block; font-size: 1.5em; line-height: 1.2 }

  @container party-content (max-width: 559px) {
    #key_frame .kf-themes { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px }
    #key_frame .kf-pick { display: flex; gap: 8px; align-items: center; padding: 5px 40px 5px 5px; text-align: left }
    #key_frame .kf-pick img { flex: none; width: 48px; border-radius: 3px }
    #key_frame .kf-words { flex: 1; padding: 0 }
    #key_frame .kf-words small { -webkit-line-clamp: 1 }
  }
</style>
<section id="key_frame" class="party-panel" hidden aria-label="Key Frame">
  <div class="kf-page">
    <div class="pp-head">
      <header class="pp-header">
        <div><div class="pp-mode">Key Frame</div><h2 class="pp-title"></h2></div>
      </header>
      <p class="pp-info" role="status"></p>
      <p class="pp-action-status" role="status" hidden></p>
    </div>
    <p class="kf-refused" role="alert" hidden></p>
    <div class="kf-themes" role="group" aria-label="Themes" hidden></div>
    <div class="kf-up" hidden></div>
    <p class="kf-result" role="status" hidden></p>
    <div class="kf-seconds" role="group" aria-label="Seconds" hidden></div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="kf-rules"></ol>
    <h4>Scoring</h4>
    <ul class="kf-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('key_frame');
  const { setText } = Party;
  const $ = selector => panel.querySelector(selector);
  const themes = $('.kf-themes'), up = $('.kf-up'), seconds = $('.kf-seconds'), result = $('.kf-result'), refused = $('.kf-refused');
  const SETTLE = 1500;          // a tap is trusted over the PC's word this long: a view sent before it got there would undo it
  const GUESSING = ['cue', 'song', 'late'], THEME = [...GUESSING, 'land', 'reveal', 'result'];
  let view = null;
  let tapped = { key: '', value: null, at: 0 };

  const make = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const item = (...parts) => {
    const li = document.createElement('li');
    li.append(...parts);
    return li;
  };
  const bold = text => make('strong', text);
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const secondsText = second => second + (second === 1 ? ' second' : ' seconds');
  const image = (card, onclick) => {
    const img = document.createElement('img');
    img.src = card.cover;
    img.alt = '';
    img.loading = 'lazy';
    if (onclick) img.onclick = onclick;
    return img;
  };
  const themeKey = () => [view.game, view.turn, view.phase === 'pick' ? 'pick' : view.number].join('/');
  // What this player has chosen: their tap until the PC has had time to answer, then the PC's word. (A theme they've
  // re-rolled away since isn't theirs any more.)
  const chosen = own => (tapped.key === themeKey() && performance.now() - tapped.at < SETTLE
    && (view.phase !== 'pick' || view.offers.some(card => card.id === tapped.value)) ? tapped.value : own ?? null);
  function tap(value, fields) {
    tapped = { key: themeKey(), value, at: performance.now() };
    Party.send(fields);
    render(view);
  }

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.seconds, view.offer_count, view.endings, view.reroll]);
    const rules = $('.kf-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    rules.replaceChildren(
      item('Everyone ', bold('picks a theme'), ' from ' + view.offer_count + ' of their own. The picks are played one after another, in a random order.'),
      ...(view.reroll ? [item('Once a round, you can ', bold('re-roll'), ' for ' + view.offer_count + ' new themes. The old ones don’t come back.')] : []),
      item('One ', bold('frame'), ' of the theme’s video is shown, and ', bold(view.seconds + ' seconds'), ' of its song play with the video hidden. The screen counts the seconds.'),
      item('Set the ', bold('second'), ' you think the frame first appears. You can change it until the last countdown on the screen ends.'),
      item('Then the video plays. The closer your second, the more points.'));
    const { exact, near, far } = view.scoring;
    $('.kf-scoring').replaceChildren(...[[exact, 'The right second'], [near, 'One second off'], [far, 'Two seconds off']]
      .filter(([points]) => points).map(([points, text]) => item(bold(text + ':'), ' +' + pointsText(points) + '.')));
  }

  function renderThemes() {
    refused.hidden = !view.refused;
    if (view.refused) setText(refused, view.refused + ' can’t be played. Pick another theme.');
    themes.hidden = !view.can_pick;
    Party.reroll(refused, view.offer_count + ' new themes, once a round. These won’t come back.');      // over them: under ten, it's out of sight
    if (themes.hidden) { themes.replaceChildren(); return; }
    const own = chosen(view.own_pick);
    const key = JSON.stringify([view.turn, view.offers.map(card => card.id)]);
    if (themes.dataset.key !== key) {       // built once, so a tap doesn't reload the covers
      themes.dataset.key = key;
      themes.replaceChildren();
    }
    if (!themes.children.length) {
      themes.append(...view.offers.map(card => {
        const box = make('article', undefined, 'kf-theme');
        box.dataset.id = card.id;
        const pick = make('button', undefined, 'kf-pick');
        pick.type = 'button';
        pick.setAttribute('aria-label', 'Pick ' + card.title + ', ' + card.theme);
        pick.onclick = () => { if (view.can_pick) tap(card.id, { card: card.id }); };
        const words = make('span', undefined, 'kf-words');
        words.append(bold(card.title), make('b', card.theme), make('small', card.song));
        pick.append(image(card), words);
        box.append(pick, Party.zoomButton(card));
        return box;
      }));
    }
    for (const box of themes.children) {
      const on = box.dataset.id === own;
      box.dataset.on = String(on);
      const pick = box.querySelector('.kf-pick');
      pick.setAttribute('aria-pressed', String(on));
      pick.disabled = !socket.connected;
    }
  }

  function renderUp() {
    const card = view.card;
    up.hidden = !card || !THEME.includes(view.phase);
    if (up.hidden) return;
    const key = JSON.stringify([card.id, view.picker, view.number, view.total]);
    if (up.dataset.key === key) return;
    up.dataset.key = key;
    const words = document.createElement('div');
    words.append(bold(card.title), card.theme + (card.song ? ': ' + card.song : ''));
    if (view.picker) {
      const by = make('small', 'Picked by ');
      by.append(Party.chip(view.picker));
      words.append(by);
    }
    up.replaceChildren(image(card, () => Party.preview(card)), words);
  }

  function renderSeconds() {
    const guessing = view.can_guess;
    seconds.hidden = !(guessing || (THEME.includes(view.phase) && !GUESSING.includes(view.phase)));
    if (seconds.hidden) return;
    if (seconds.children.length !== view.seconds) {
      seconds.replaceChildren(...Array.from({ length: view.seconds }, (_, index) => {
        const button = make('button', index + 1, 'kf-second');
        button.type = 'button';
        button.setAttribute('aria-label', 'Second ' + (index + 1));
        button.onclick = () => {
          if (view.can_guess) tap(index + 1, { question: String(view.number), choice: String(index + 1) });
        };
        return button;
      }));
    }
    const own = guessing ? chosen(view.own_guess) : view.own_guess;
    [...seconds.children].forEach((button, index) => {
      const second = index + 1;
      const off = view.answer === null ? 9 : Math.abs(second - view.answer);
      button.setAttribute('aria-pressed', String(own === second && view.answer === null));
      button.disabled = !guessing || !socket.connected;
      if (off <= 2) button.dataset.off = off;
      else delete button.dataset.off;
      button.dataset.mine = String(own === second && view.answer !== null);
    });
  }

  function renderResult() {
    result.hidden = view.phase !== 'result';
    if (result.hidden) return;
    const own = view.own_guess, points = view.own_points || 0;
    result.dataset.got = String(points > 0);
    const off = own === null || own === undefined ? null : Math.abs(own - view.answer);
    result.replaceChildren(make('b', points ? '+' + pointsText(points) : off === null ? 'You didn’t set a second' : 'No points this time'),
      'It was at second ' + view.answer + '.' + (off === null ? '' : off === 0 ? ' Exactly right!'
        : ' You said ' + own + ': ' + secondsText(off) + ' off.'));
  }

  function render(snapshot) {
    view = snapshot;
    renderRules();
    const own = view.can_guess ? chosen(view.own_guess) : view.own_guess;
    const titles = { lobby: 'Get ready', waiting: 'Next round', pick: 'Pick a theme', loading: 'Finding the frames',
      land: 'Here it comes', reveal: 'Here it comes', result: 'Theme ' + view.number + ' of ' + view.total,
      recap: 'Round scores', finished: 'Final standings' };
    setText($('.pp-title'), view.phase === 'late' ? 'Last chance!' : GUESSING.includes(view.phase) ? 'When does the frame appear?' : titles[view.phase] || 'Key Frame');
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const guessing = view.can_guess ? (own ? 'You set ' + own + '. Tap another to change it until ' + (view.phase === 'late' ? 'time’s up.' : 'the last countdown ends.')
      : 'Look at the frame on the screen, listen to the song, and tap the second you think it appears.')
      : 'Theme ' + view.number + ' of ' + view.total + '.';
    const lost = view.lost || [];
    const info = {
      lobby: view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.')),
      waiting: needMore || view.status || 'The next round starts soon.',
      pick: (view.can_pick ? (chosen(view.own_pick) ? 'Tap another to change your pick until time’s up. ' : 'You’ll ' + (view.players.length > 1 ? 'all ' : '') + 'guess when a frame of it appears. ')
        : '') + view.players.filter(player => player.done).length + '/' + view.players.length + ' picked.',
      loading: 'The first theme starts in a moment.',
      cue: guessing, song: guessing, late: guessing,
      land: own ? 'You set ' + own + '. Watch the screen for the frame.' : 'Watch the screen for the frame.',
      reveal: own ? 'You set ' + own + '. Watch the screen for the frame.' : 'Watch the screen for the frame.',
      result: '',
      recap: 'Round ' + view.round + '.' + (lost.length ? ' Couldn’t be played: the pick' + (lost.length > 1 ? 's' : '') + ' from '
        + lost.join(', ') + '.' : ''),
      finished: '',
    }[view.phase] || '';
    setText($('.pp-info'), info);
    renderThemes();
    renderUp();
    renderResult();
    renderSeconds();
  }

  Party.register('key_frame', {
    panel, render, title: 'Key Frame',
    reset: () => { tapped = { key: '', value: null, at: 0 }; },
    acting: v => (v.can_pick && !v.own_pick) || (v.can_guess && !v.own_guess && !(tapped.key === [v.game, v.turn, v.number].join('/'))),
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""
