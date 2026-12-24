"""Hot Takes on the player page: writing your answer, or two (a review with its stars), voting on each matchup,
and who wrote what once it's in (shared parts in party_html). The page only ever gets text, and the covers come from the
anime sites."""

HTML = r"""
<style>
  #hot-takes .ht-prompt { display: flex; gap: 12px; align-items: center; margin-top: 12px; padding: 10px;
    background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 10px }
  #hot-takes .ht-cover { flex: none; width: 56px; aspect-ratio: 2 / 3; object-fit: cover; background: #000;
    border-radius: 4px; cursor: zoom-in }
  #hot-takes .ht-prompt-body { min-width: 0; flex: 1 }
  #hot-takes .ht-tag { display: inline-block; padding: 2px 7px; border-radius: 4px; color: #000; font-size: .75em;
    font-weight: 800; letter-spacing: .03em; text-transform: uppercase }
  #hot-takes .ht-tag[data-type="review"] { background: #6ebeff }
  #hot-takes .ht-tag[data-type="rejected_title"] { background: #ff965a }
  #hot-takes .ht-tag[data-type="filler_arc"] { background: #8cd76e }
  #hot-takes .ht-tag[data-type="bad_description"] { background: #e18ceb }
  #hot-takes .ht-tag[data-type="never_said"] { background: #ffe164 }
  #hot-takes .ht-prompt-text { margin: 5px 0 0; font-size: 1.15em; font-weight: 700; line-height: 1.3;
    overflow-wrap: break-word }
  #hot-takes .ht-step { margin: 12px 0 6px; color: #bbb; font-size: .9em }
  #hot-takes .ht-field { position: relative }
  #hot-takes .ht-field[data-quote="true"] { padding: 0 1.05em }
  #hot-takes .ht-field[data-quote="true"]::before, #hot-takes .ht-field[data-quote="true"]::after {
    position: absolute; top: -.05em; color: #888; font-size: 2em; font-weight: 700; line-height: 1 }
  #hot-takes .ht-field[data-quote="true"]::before { content: '“'; left: 0 }
  #hot-takes .ht-field[data-quote="true"]::after { content: '”'; right: 0 }
  #hot-takes .ht-input { display: block; box-sizing: border-box; width: 100%; min-height: 4.6em; padding: 10px 12px; resize: none;
    background: #222; border: 1px solid #444; border-radius: 8px; color: #fff; font: inherit; font-size: 1em;
    line-height: 1.35 }
  #hot-takes .ht-input:focus { outline: none; border-color: #3a7abf }
  #hot-takes .ht-stars { display: flex; align-items: center; margin: -4px 0 6px }
  #hot-takes .ht-star { padding: 0 3px; background: none; border: none; color: #444; font: inherit; font-size: 2em;
    line-height: 1.1; cursor: pointer; transition: color .1s }
  #hot-takes .ht-star[data-on="true"] { color: #ffc428 }
  #hot-takes .ht-stars-hint { margin-left: 8px; color: #999; font-size: .85em }
  #hot-takes .ht-stars[data-missing="true"] .ht-stars-hint { color: #ff9a9a; font-weight: 700 }
  #hot-takes .ht-rating { color: #ffc428; letter-spacing: .08em; line-height: 1.2 }
  #hot-takes .ht-rating span { color: #555 }
  #hot-takes .ht-form-row { display: flex; gap: 8px; align-items: center; margin-top: 8px }
  #hot-takes .ht-count { flex: 1; color: #888; font-size: .85em }
  #hot-takes .ht-count[data-full="true"] { color: #ff9a9a }
  #hot-takes .ht-submit { padding: 10px 18px; background: #2a6a2a; border: none; border-radius: 8px; color: #fff;
    font: inherit; font-size: 1em; cursor: pointer }
  #hot-takes .ht-submit:hover:not(:disabled) { background: #3a8a3a }
  #hot-takes .ht-submit:disabled { background: #444; cursor: default }
  #hot-takes .ht-mine { display: grid; gap: 8px; margin-top: 14px }
  #hot-takes .ht-mine h4 { margin: 0; color: #bbb; font-size: .9em; font-weight: 600 }
  #hot-takes .ht-mine-item { display: flex; gap: 10px; align-items: center; padding: 8px 10px; background: #16261a;
    border: 1px solid #2e5a36; border-radius: 8px }
  #hot-takes .ht-mine-item[data-open="true"] { background: #1a2e45; border-color: #3a7abf }
  #hot-takes .ht-mine-item[data-blank="true"] { background: #1a1a1a; border-color: #333 }
  #hot-takes .ht-mine-body { min-width: 0; flex: 1; line-height: 1.3 }
  #hot-takes .ht-mine-body small { display: block; color: #999; font-size: .78em }
  #hot-takes .ht-mine-text { font-weight: 700; overflow-wrap: break-word }
  #hot-takes .ht-mine-item[data-blank="true"] .ht-mine-text { color: #777; font-weight: 600 }
  #hot-takes .ht-change { flex: none; padding: 6px 10px; background: #222; border: 1px solid #555; border-radius: 6px;
    color: #ddd; font: inherit; font-size: .85em; cursor: pointer }
  #hot-takes .ht-change:disabled { opacity: .5; cursor: default }
  #hot-takes .ht-note { margin: 12px 0 0; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; line-height: 1.45 }
  #hot-takes .ht-answers { display: grid; gap: 8px; margin-top: 12px }
  @container party-content (min-width: 720px) {
    #hot-takes .ht-answers { grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: stretch }
    #hot-takes .ht-answer:only-child { grid-column: 1 / -1 }
  }
  #hot-takes .ht-answer { display: flex; gap: 10px; align-items: flex-start; box-sizing: border-box; width: 100%;
    padding: 12px;
    background: #1a1a1a; border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit; text-align: left }
  #hot-takes .ht-answer[data-style="title"] .ht-answer-text, #hot-takes .ht-mine-text[data-style="title"] {
    font-family: 'Arial Black', 'Segoe UI Black', sans-serif; font-weight: 900 }
  #hot-takes .ht-answer[data-style="title"] .ht-line { display: block; width: fit-content; max-width: 100%;
    padding: 4px 2px; border-block: 2px solid #ff965a; font-size: 1.1em }
  #hot-takes .ht-mark { color: #ffe164; font-family: 'Arial Black', 'Segoe UI Black', sans-serif; font-size: 1.7em;
    line-height: 0; vertical-align: -.32em }
  #hot-takes .ht-mark:first-child { margin-right: 3px }
  #hot-takes .ht-mark:last-child { margin-left: 3px }
  #hot-takes button.ht-answer { cursor: pointer; transition: background .15s, border-color .15s }
  #hot-takes button.ht-answer:hover:not(:disabled):not([data-selected="true"]) { background: #222; border-color: #3a7abf }
  #hot-takes button.ht-answer:disabled { cursor: default; opacity: .6 }
  #hot-takes .ht-answer[data-selected="true"] { background: #1a2e45; border-color: #3a7abf; opacity: 1 }
  #hot-takes .ht-answer[data-own="true"] { border-style: dashed; border-color: #555 }
  #hot-takes .ht-answer[data-winner="true"] { background: #2a2410; border-color: #ffc428; border-style: solid;
    box-shadow: 0 0 16px rgba(255, 196, 40, .35) }
  #hot-takes .ht-answer[data-lost="true"] { opacity: .5; transform: scale(.9); animation: ht-lose .45s ease-out }
  @keyframes ht-lose { from { opacity: 1; transform: none } }
  #hot-takes .ht-answer[data-swept="true"] { opacity: .4; transform: scale(.85) rotate(-3deg); transform-origin: 0 100%;
    animation: ht-swept .6s cubic-bezier(.3, 1.4, .5, 1) }
  @keyframes ht-swept { from { opacity: 1; transform: none } }
  #hot-takes .ht-answer[data-lost="true"] .ht-points { background: #555; color: #fff }
  #hot-takes .ht-letter { flex: none; width: 1.7em; height: 1.7em; display: grid; place-items: center; background: #000;
    border-radius: 4px; font-weight: 800 }
  #hot-takes .ht-answer[data-winner="true"] .ht-letter { background: #ffc428; color: #000 }
  #hot-takes .ht-answer-body { min-width: 0; flex: 1 }
  #hot-takes .ht-answer-text { font-weight: 700; line-height: 1.35; overflow-wrap: break-word }
  #hot-takes .ht-answer-text small { margin-left: 6px; color: #999; font-size: .8em; font-weight: 600 }
  #hot-takes .ht-answer-text[data-blank="true"] { color: #777 }
  #hot-takes .ht-answer-who { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; margin-top: 6px;
    color: #aaa; font-size: .8em }
  #hot-takes .ht-points { margin-left: auto; padding: 1px 6px; background: #ffc428; border-radius: 4px; color: #000;
    font-weight: 800 }
  #hot-takes .ht-offer { margin-top: 12px; padding: 12px 14px; background: #1f1a0c; border: 1px solid #6b5418;
    border-radius: 10px }
  #hot-takes .ht-offer .ht-step { margin-top: 0; color: #ffd36a; font-weight: 700 }
  #hot-takes .ht-offer .ht-prompt { margin-top: 8px; background: #141414 }
  #hot-takes .ht-offer-note { margin: 8px 0 10px; color: #bbb; font-size: .9em; line-height: 1.4 }
  #hot-takes .ht-give-back { margin-left: auto }
  #hot-takes .ht-result { margin: 12px 0 0; padding: 12px 14px; background: #1a1a1a; border: 1px solid #2a2a2a;
    border-radius: 10px; line-height: 1.5 }
  #hot-takes .ht-result strong { color: #fff }
</style>
<section id="hot-takes" class="party-panel" hidden aria-label="Hot Takes">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Hot Takes</div><h2 class="pp-title"></h2></div>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="ht-write" hidden>
      <p class="ht-step"></p>
      <div class="ht-prompt ht-write-prompt">
        <img class="ht-cover" alt="">
        <div class="ht-prompt-body"><span class="ht-tag"></span><p class="ht-prompt-text"></p></div>
      </div>
      <form class="ht-form">
        <p class="ht-step ht-form-label">Your answer:</p>
        <div class="ht-stars" role="group" aria-label="Your star rating" hidden><span class="ht-stars-hint"></span></div>
        <div class="ht-field">
          <textarea class="ht-input" maxlength="100" rows="3" aria-label="Your answer" autocomplete="off"
            enterkeyhint="send"></textarea>
        </div>
        <div class="ht-form-row"><span class="ht-count"></span>
          <button type="button" class="ht-change ht-give-back" hidden>Give it back</button>
          <button type="submit" class="ht-submit">Send</button></div>
      </form>
    </div>
    <p class="ht-note ht-done" hidden></p>
    <div class="ht-offer" hidden>
      <p class="ht-step">Bonus prompt: want another matchup?</p>
      <div class="ht-prompt">
        <img class="ht-cover" alt="">
        <div class="ht-prompt-body"><span class="ht-tag"></span><p class="ht-prompt-text"></p></div>
      </div>
      <p class="ht-offer-note">With an odd number of you, this prompt has only one writer. Take it on and your answer
        goes head to head with theirs. If nobody does, theirs wins by default.</p>
      <button type="button" class="ht-submit ht-take">Take it on</button>
    </div>
    <div class="ht-mine" hidden><h4>Your answers</h4></div>
    <div class="ht-matchup" hidden>
      <div class="ht-prompt">
        <img class="ht-cover" alt="">
        <div class="ht-prompt-body"><span class="ht-tag"></span><p class="ht-prompt-text"></p></div>
      </div>
      <div class="ht-answers"></div>
    </div>
    <div class="ht-result" hidden></div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol>
      <li>Everyone gets <strong class="ht-rule-count">a prompt</strong> about anime, like “Write a
        review of Bleach”, and writes a funny answer<span class="ht-rule-each"></span>.</li>
      <li>Each prompt goes to two players. Their answers go <strong>head to head</strong> on the screen, without
        names.</li>
      <li>Everyone else <strong>votes</strong> for the one they like best.</li>
      <li class="ht-rule-bonus">With an odd number of players, one prompt has only one writer: once your answer’s
        in, you can take it on as a <strong>bonus prompt</strong>, for another matchup. If nobody does, its answer wins
        by default.</li>
      <li>Join any time: vote straight away, or take an unclaimed extra prompt while everyone is writing.</li>
    </ol>
    <h4>Scoring</h4>
    <ul class="ht-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const panel = document.getElementById('hot-takes');
  const { chip, setText } = Party;
  const writeBox = panel.querySelector('.ht-write');
  const step = writeBox.querySelector('.ht-step');
  const writePrompt = writeBox.querySelector('.ht-write-prompt');
  const form = writeBox.querySelector('.ht-form');
  const field = form.querySelector('.ht-field');
  const input = form.querySelector('textarea');
  const count = form.querySelector('.ht-count');
  const formLabel = form.querySelector('.ht-form-label');
  const starsBox = form.querySelector('.ht-stars');
  const starsHint = starsBox.querySelector('.ht-stars-hint');
  const submit = form.querySelector('.ht-submit');
  const giveBack = form.querySelector('.ht-give-back');
  const offer = panel.querySelector('.ht-offer');
  const take = offer.querySelector('.ht-take');
  const doneNote = panel.querySelector('.ht-done');
  const mine = panel.querySelector('.ht-mine');
  const matchupBox = panel.querySelector('.ht-matchup');
  const answersBox = matchupBox.querySelector('.ht-answers');
  const result = panel.querySelector('.ht-result');
  const MOST = 100;
  const STARS = 5;
  let view = null;
  let roundKey = '';
  let editing = null;         // the prompt being changed, or null for the first one not answered yet
  let open = -1;              // the prompt the box is for
  const drafts = new Map();   // prompt -> text typed but not sent
  const ratings = new Map();  // prompt -> stars picked (a review)
  let rated = false;          // the prompt open asks for stars

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const clean = text => text.replace(/\s+/g, ' ').trim();
  const OPENING = '"“‘\'「『«', CLOSING = '"”’\'」』»';
  const quoted = text => (text.length >= 2 && OPENING.includes(text[0]) && CLOSING.includes(text.at(-1)))
    ? text : '“' + text + '”';
  const shown = (text, style) => style === 'quote' ? quoted(text) : text;
  function rating(stars) {
    const line = Object.assign(document.createElement('div'), { className: 'ht-rating', textContent: '★'.repeat(stars) });
    line.setAttribute('role', 'img');
    line.setAttribute('aria-label', stars + ' out of ' + STARS + ' stars');
    line.append(Object.assign(document.createElement('span'), { textContent: '★'.repeat(STARS - stars) }));
    return line;
  }

  const starButtons = Array.from({ length: STARS }, (_, index) => {
    const button = Object.assign(document.createElement('button'), { type: 'button', className: 'ht-star',
      textContent: '★' });
    button.setAttribute('aria-label', (index + 1) + (index ? ' stars' : ' star'));
    button.onclick = () => {
      if (open < 0) return;
      ratings.set(open, index + 1);
      starsBox.dataset.missing = false;
      renderStars();
    };
    return button;
  });
  starsBox.prepend(...starButtons);

  function renderStars() {
    const picked = ratings.get(open) || 0;
    starButtons.forEach((button, index) => {
      button.dataset.on = index < picked;
      button.setAttribute('aria-pressed', index < picked);
    });
    setText(starsHint, picked ? '' : starsBox.dataset.missing === 'true' ? 'Rate it first' : 'Tap to rate');
  }

  function fillPrompt(box, prompt) {
    const cover = box.querySelector('.ht-cover');
    if (cover.getAttribute('src') !== prompt.cover) cover.src = prompt.cover;
    cover.alt = prompt.anime;
    cover.onclick = () => Party.preview({ cover: prompt.cover, title: prompt.anime });
    const tag = box.querySelector('.ht-tag');
    tag.dataset.type = prompt.type;
    setText(tag, prompt.label);
    setText(box.querySelector('.ht-prompt-text'), prompt.text);
  }

  function send() {
    const text = clean(input.value);
    if (!view?.can_write || open < 0 || !text || text.length > MOST) return;
    const stars = ratings.get(open);
    if (rated && !stars) {
      starsBox.dataset.missing = true;
      renderStars();
      return;
    }
    drafts.set(open, text);
    editing = null;
    Party.send(rated ? { choice: String(open), clue: text, stars } : { choice: String(open), clue: text });
    Party.focusTyping();            // the box moves on to the next prompt
  }
  form.addEventListener('submit', event => { event.preventDefault(); send(); });
  take.onclick = () => {
    if (view?.bonus_offer) Party.send({ choice: 'take' });
  };
  giveBack.onclick = () => {
    if (!view?.can_give_back) return;
    drafts.delete(open);
    ratings.delete(open);
    Party.send({ choice: 'give_back' });
  };
  input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); if (!event.repeat) send(); }
  });
  input.addEventListener('input', () => {
    if (open >= 0) drafts.set(open, input.value);
    renderCount();
  });

  function renderCount() {
    const length = input.value.length;
    setText(count, length + '/' + MOST);
    count.dataset.full = length >= MOST;
    submit.disabled = !socket.connected || !view?.can_write || !clean(input.value);
  }

  function renderRules() {
    const one = view.prompts_each !== 2;
    setText(panel.querySelector('.ht-rule-count'), one ? 'a prompt' : 'two prompts');
    setText(panel.querySelector('.ht-rule-each'), one ? '' : ' to each');
    panel.querySelector('.ht-rule-bonus').hidden = !one;
    const list = panel.querySelector('.ht-scoring');
    const scoring = JSON.stringify(view.scoring);
    if (list.dataset.key === scoring) return;
    list.dataset.key = scoring;
    const item = (lead, text) => {
      const li = document.createElement('li');
      li.append(bold(lead), ' ', text);
      return li;
    };
    const { win, sweep, loser, tie } = view.scoring;
    const half = Math.floor(tie / 2);
    list.replaceChildren(
      item('Winning a matchup:', '+' + pointsText(win)
        + (sweep !== win ? ', or +' + pointsText(sweep) + ' with every vote: a clean sweep.' : '.')),
      item('Losing:', (loser ? '+' + pointsText(loser) + ' if anyone voted for you. ' : '')
        + 'A blank answer loses outright.'),
      item('A tie:', '+' + pointsText(tie) + ' each' + (half !== tie ? ', or ' + (half ? '+' + pointsText(half) : 'nothing') + ' if nobody voted.' : '.')));
  }

  // ── writing ──
  function renderWrite() {
    const prompts = view.can_write ? view.prompts : [];
    if (editing !== null && !prompts[editing]) editing = null;
    const next = editing !== null ? editing : prompts.findIndex(prompt => !prompt.answer);
    writeBox.hidden = next < 0;
    if (next >= 0) {
      const prompt = prompts[next];
      if (next !== open) {
        open = next;
        input.value = drafts.get(next) ?? prompt.answer ?? '';
        if (!ratings.has(next) && prompt.stars) ratings.set(next, prompt.stars);
        starsBox.dataset.missing = false;
      }
      rated = !!prompt.rated;
      starsBox.hidden = !rated;
      setText(formLabel, rated ? 'Your review:' : 'Your answer:');
      renderStars();
      const which = prompts.length === 1 ? 'Your prompt' : 'Prompt ' + (next + 1) + ' of ' + prompts.length;
      setText(step, which + (prompt.answer ? ': changing your answer'
        : prompt.bonus ? ': the bonus prompt you took on' : ''));
      giveBack.hidden = !(prompt.bonus && !prompt.answer && view.can_give_back);
      giveBack.disabled = !socket.connected;
      fillPrompt(writePrompt, prompt);
      field.dataset.quote = prompt.style === 'quote';
      input.placeholder = prompt.style === 'title' ? 'Your title' : prompt.style === 'quote' ? 'What they’d never say'
        : rated ? 'Your review' : 'Your answer';
      setText(submit, prompt.answer ? 'Change' : 'Send');
      renderCount();
    } else {
      open = -1;
      rated = false;
    }
    const done = view.can_write && prompts.length > 0 && next < 0;
    const joiner = view.phase === 'write' && !view.dealt && view.seated && !view.sitting_out;
    doneNote.hidden = !(done || joiner);
    setText(doneNote, done ? (prompts.length === 1 ? 'Your answer is in. Tap Change to rewrite it until time’s up.'
      : 'Both answers are in. Tap Change on either to rewrite it until time’s up.')
      : joiner ? (view.bonus_offer ? 'Take the open prompt to write an answer this round.' : 'You can vote on this round’s answers, and write from the next round.') : '');
    renderMine(prompts, next);
    renderOffer();
  }

  function renderOffer() {
    const bonus = view.bonus_offer;
    offer.hidden = !bonus;
    if (!bonus) return;
    fillPrompt(offer, bonus);
    take.disabled = !socket.connected;
  }

  function renderMine(prompts, next) {
    const answered = prompts.filter(prompt => prompt.answer);
    mine.hidden = !answered.length;
    if (mine.hidden) return;
    setText(mine.querySelector('h4'), prompts.length === 1 ? 'Your answer' : 'Your answers');
    const key = JSON.stringify([prompts.map(prompt => [prompt.text, prompt.answer, prompt.stars]), next,
      socket.connected]);
    if (mine.dataset.key === key) return;
    mine.dataset.key = key;
    const items = prompts.map((prompt, index) => {
      const item = document.createElement('div');
      item.className = 'ht-mine-item';
      item.dataset.open = index === next;
      item.dataset.blank = !prompt.answer;
      const body = document.createElement('div');
      body.className = 'ht-mine-body';
      body.append(Object.assign(document.createElement('small'), { textContent: prompt.text }));
      if (prompt.answer && prompt.stars) body.append(rating(prompt.stars));
      const mineText = Object.assign(document.createElement('div'), { className: 'ht-mine-text',
        textContent: prompt.answer ? shown(prompt.answer, prompt.style) : index === next ? 'Writing…' : 'Not yet' });
      if (prompt.answer) mineText.dataset.style = prompt.style;
      body.append(mineText);
      item.append(body);
      if (prompt.answer && index !== next) {
        const change = Object.assign(document.createElement('button'), { type: 'button', className: 'ht-change',
          textContent: 'Change' });
        change.disabled = !socket.connected;
        change.onclick = () => {
          drafts.set(index, prompt.answer);
          if (prompt.stars) ratings.set(index, prompt.stars);
          editing = index;
          open = -1;
          render(view);
          input.focus();
        };
        item.append(change);
      }
      return item;
    });
    mine.replaceChildren(mine.querySelector('h4'), ...items);
  }

  // ── a matchup ──
  function answerCard(answer, matchup) {
    const voting = view.can_vote;
    const element = document.createElement(voting ? 'button' : 'div');
    element.className = 'ht-answer';
    element.dataset.style = matchup.style;
    if (voting) element.type = 'button';
    const body = document.createElement('div');
    body.className = 'ht-answer-body';
    const text = document.createElement('div');
    text.className = 'ht-answer-text';
    text.dataset.blank = !answer.text;
    const line = Object.assign(document.createElement('span'), { className: 'ht-line' });
    const mark = glyph => Object.assign(document.createElement('span'), { className: 'ht-mark', textContent: glyph });
    // A line comes in quotes: big marks take their place.
    if (answer.text && matchup.style === 'quote') line.append(mark('“'), answer.text.slice(1, -1).trim(), mark('”'));
    else line.append(answer.text || (matchup.unopposed ? 'Nobody took it on' : 'No answer'));
    text.append(line);
    if (answer.id === matchup.own) text.append(Object.assign(document.createElement('small'), { textContent: '(yours)' }));
    if (answer.stars) body.append(rating(answer.stars));
    body.append(text);
    if ('name' in answer) {
      element.dataset.winner = answer.winner;
      element.dataset.lost = !answer.winner && !matchup.tie;
      element.dataset.swept = !answer.winner && matchup.sweep;     // knocked over, not just beaten
      const who = document.createElement('div');
      who.className = 'ht-answer-who';
      if (answer.name) who.append('By', chip(answer.name));
      if (answer.votes.length) {
        who.append(' Votes');
        answer.votes.forEach(name => who.append(chip(name)));
      } else if (!matchup.forfeit) who.append(' No votes');
      if (answer.points) who.append(Object.assign(document.createElement('span'), { className: 'ht-points',
        textContent: (answer.winner && matchup.sweep ? 'Clean sweep! +' : '+') + answer.points }));
      body.append(who);
    }
    element.dataset.selected = answer.id === matchup.own_vote;
    element.dataset.own = answer.id === matchup.own;
    element.append(Object.assign(document.createElement('span'), { className: 'ht-letter', textContent: answer.id }), body);
    if (voting) {
      element.disabled = !socket.connected;
      element.onclick = () => {
        if (view.can_vote && view.matchup.own_vote !== answer.id) {
          Party.send({ card: String(view.matchup.place), choice: answer.id });
        }
      };
    }
    return element;
  }

  function renderMatchup() {
    const matchup = view.matchup;
    matchupBox.hidden = !matchup;
    if (!matchup) return;
    fillPrompt(matchupBox, matchup);
    const key = JSON.stringify([view.turn, view.phase, matchup, view.can_vote, socket.connected]);
    if (answersBox.dataset.key === key) return;
    answersBox.dataset.key = key;
    answersBox.replaceChildren(...matchup.answers.map(answer => answerCard(answer, matchup)));
  }

  function renderResult() {
    const matchup = view.matchup;
    let parts = null;
    if (view.phase === 'result' && matchup && view.seated) {
      const own = matchup.answers.find(answer => answer.id === matchup.own);
      const picked = matchup.answers.find(answer => answer.id === matchup.own_vote);
      if (own) {
        parts = matchup.forfeit && !own.text ? [bold('You left this one blank.'), ' No points this time.']
          : matchup.forfeit && matchup.unopposed ? [bold('You win by default!'),
            ' Nobody took on your prompt: +' + pointsText(own.points) + '.']
          : matchup.forfeit ? [bold('You win by default!'), ' The other answer was blank: +' + pointsText(own.points) + '.']
          : matchup.tie ? [bold('A tie!'), own.points ? ' +' + pointsText(own.points) + '.' : '']
          : own.winner && matchup.sweep ? [bold('Clean sweep!'), ' Every vote went your way: +' + pointsText(own.points) + '.']
          : own.winner ? [bold('You won!'), ' +' + pointsText(own.points) + '.']
          : own.points ? [bold('Not this time,'), ' but your votes still earned +' + pointsText(own.points) + '.']
          : [bold('Not this time.'), ' The room went the other way.'];
      } else if (picked && !matchup.tie) {
        parts = picked.winner ? [bold('You picked the winner.')] : [bold('Your pick lost this one.')];
      }
    }
    result.hidden = !parts;
    if (parts) {
      const key = JSON.stringify([view.turn, matchup.place, parts.map(part => part.textContent ?? part)]);
      if (result.dataset.key !== key) {
        result.dataset.key = key;
        result.replaceChildren(...parts);
      }
    }
  }

  function infoText() {
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const matchup = view.matchup;
    switch (view.phase) {
      case 'lobby': return view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
      case 'waiting': return needMore || view.status || 'The next round starts soon.';
      case 'write': {
        const done = view.done + '/' + view.writers + ' done.';
        const clock = view.countdown || !view.needed ? ''
          : ' The clock starts once ' + view.needed + ' more ' + (view.needed === 1 ? 'is' : 'are') + ' done.';
        return (view.can_write ? 'Write something funny. ' : 'Everyone’s writing. ') + done + clock;
      }
      case 'vote': {
        const voted = view.voted + '/' + view.voters + ' in.';
        if (view.can_vote) return 'Which is funnier? Tap the other one to change your vote until time’s up. ' + voted;
        if (matchup?.own) return 'This one’s yours! Everyone else is voting. ' + voted;
        return 'Everyone’s voting. ' + voted;
      }
      case 'result': return matchup?.unopposed ? 'Nobody took on this prompt.'
        : matchup?.forfeit ? 'Only one answer came in.' : 'Watch the screen.';
      case 'recap': return 'Round ' + view.round;
      default: return '';
    }
  }

  function render(snapshot) {
    view = snapshot;
    const key = view.game + '/' + view.turn;
    if (key !== roundKey) {         // a new round: clean boxes
      roundKey = key;
      drafts.clear();
      ratings.clear();
      editing = null;
      open = -1;
      input.value = '';
    }
    renderRules();
    const matchup = view.matchup;
    const titles = { lobby: 'Get ready', waiting: 'Next round',
      write: view.prompts?.length === 1 ? 'Write your answer' : 'Write your answers', result: 'The result',
      recap: 'Round scores', finished: 'Final standings' };
    const title = view.phase === 'vote' && matchup ? 'Matchup ' + matchup.number + ' of ' + matchup.total
      : titles[view.phase] || 'Hot Takes';
    setText(panel.querySelector('.pp-title'), title);
    setText(panel.querySelector('.pp-info'), infoText());
    renderWrite();
    renderMatchup();
    renderResult();
  }

  Party.register('hot_takes', {
    panel, render, title: 'Hot Takes',
    reset: () => { roundKey = ''; },
    acting: v => (v.can_write && v.prompts.some(prompt => !prompt.answer)) || (v.can_vote && !v.matchup?.own_vote),
    typing: v => v.can_write && !writeBox.hidden ? input : null,
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
    sitOutNote: v => v.phase === 'write' ? ' Answers already in still count.' : '',
  });
})();
</script>
"""
