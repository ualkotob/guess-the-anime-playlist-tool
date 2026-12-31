"""What the party-game panels share on the player page: styles, the seat key, the clock, actions,
sitting out, the host's player list and standings. Each game's panel registers with window.Party."""

HTML = r"""
<style>
  /* Matches the player page: Segoe UI, #1a1a1a cards, blue selection, green submit. */
  .party-panel[hidden], .party-panel [hidden] { display: none !important }
  #question-box.party-active { max-width: 840px; margin-top: 30px; min-width: 0;
    container-type: inline-size; container-name: party-content }
  #question-box.party-active > :is(#waiting, #question-area, #prev-question, #vote-skip-pane) { display: none !important }
  .party-panel { width: 100%; margin: 0 auto; color: #fff; text-align: left; font-family: 'Segoe UI', sans-serif }
  .party-panel .pp-head { background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 10px; padding: 14px 18px; margin-bottom: 14px }
  .party-panel .pp-header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px }
  .party-panel .pp-mode { font-size: .78em; color: #5566aa; letter-spacing: .22em; text-transform: uppercase; font-weight: 700 }
  .party-panel .pp-title { font-size: 1.15em; font-weight: bold; line-height: 1.3; color: #fff; margin: 4px 0 0 }
  .party-panel :is(.pp-header-actions, .pp-host-actions) { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 8px }
  .party-panel .pp-header-actions { margin-left: auto }
  .party-panel .pp-header-actions .pp-seat-btn { min-height: 40px }
  .party-panel .pp-round-end { text-align: right }
  .party-panel .pp-round-end .pp-seat-btn { border-color: #77453f; background: #2c1f1e; color: #ffc2b8; font-weight: 600 }
  .party-panel .pp-round-end .pp-seat-btn:hover:not(:disabled) { border-color: #a96c60; background: #3d2725; color: #ffe1db }
  .party-panel .pp-round-end-status { margin: 6px 0 0; color: #ffc2b8; font-size: .85em; text-align: right }
  @container party-content (max-width: 600px) {
    .party-panel .pp-header-actions:has(.pp-host-actions:not([hidden])) { flex-basis: 100% }
  }
  .party-panel .pp-info { font-size: .88em; color: #888; line-height: 1.5; margin: 8px 0 0 }
  .party-panel .pp-action-status { color: #5af; font-size: .9em; margin: 6px 0 0 }
  .party-panel .pp-rules { margin: 0 0 14px; background: #1a1a1a; border: 1px solid #333; border-radius: 10px;
    padding: 14px 18px; color: #aaa; font-size: .88em; line-height: 1.6 }
  .party-panel .pp-rules h4 { font-size: 1.15em; font-weight: bold; text-decoration: underline; color: #ccc; margin: 0 0 4px }
  .party-panel .pp-rules h4 + * { margin-top: 0 }
  .party-panel .pp-rules ol, .party-panel .pp-rules ul { margin: 0 0 10px; padding-left: 1.4em }
  .party-panel .pp-rules li { margin: 2px 0 }
  .party-panel .pp-rules li:last-child { margin-bottom: 0 }
  .party-panel .pp-rules strong { color: #fff }
  /* How to play in pictures, as the screen's lobby shows it: the goal, numbered steps, the scoring and the game's end,
     with the game's fuller rules folded under it. One column on a narrow page, the screen's columns on a wide one. */
  .party-panel .pp-goal { margin: 0 0 12px; color: #ccc; font-size: 1.12em; line-height: 1.4 }
  .party-panel .pp-tag { display: inline-block; margin-right: 6px; padding: 1px 8px; border-radius: 4px; background: #ddd;
    color: #111; font-size: .8em; font-weight: bold; letter-spacing: .04em; text-transform: uppercase; vertical-align: 2px }
  .party-panel .pp-rules .pp-steps { list-style: none; margin: 0 0 14px; padding: 0; display: grid; gap: 10px }
  .party-panel .pp-rules .pp-steps li { display: grid; grid-template-rows: auto 1fr; gap: 8px; margin: 0; padding: 10px;
    border-radius: 8px; background: #242424 }
  .party-panel .pp-step-pic { width: 100%; aspect-ratio: 404 / 236; background-repeat: no-repeat }
  .party-panel .pp-rules .pp-steps p { margin: 0; align-self: center; color: #ccc; line-height: 1.35; text-align: center }
  .party-panel .pp-step-n { display: inline-block; width: 21px; height: 21px; margin-right: 7px; border-radius: 50%;
    background: #ddd; color: #111; font-size: .82em; font-weight: bold; line-height: 21px; text-align: center;
    vertical-align: 1px }
  @container party-content (min-width: 520px) {
    .party-panel .pp-steps:is([data-count="2"], [data-count="4"]) { grid-template-columns: repeat(2, minmax(0, 1fr)) }
  }
  @container party-content (min-width: 640px) {
    .party-panel .pp-steps[data-count="3"] { grid-template-columns: repeat(3, minmax(0, 1fr)) }
  }
  .party-panel .pp-rules .pp-score { display: flex; align-items: baseline; gap: 8px; margin: 0 0 6px }
  .party-panel .pp-pts { flex: none; min-width: 2.2em; padding: 0 6px; border-radius: 5px; background: #ddd; color: #111;
    font-weight: bold; text-align: center }
  .party-panel .pp-places { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 10px }
  .party-panel .pp-places span { min-width: 48px; padding: 3px 6px; border-radius: 6px; background: #ddd; color: #111;
    font-size: 1.15em; font-weight: bold; line-height: 1.1; text-align: center }
  .party-panel .pp-places small { display: block; font-size: .6em; text-transform: uppercase; opacity: .75 }
  .party-panel .pp-places .pp-gap { min-width: 0; align-self: center; background: none; color: #888 }
  .party-panel .pp-rules .pp-game-end { margin: 4px 0 0 }
  .party-panel .pp-game-end::before { content: "\1F3C1"; margin-right: 6px }
  .party-panel .pp-rules details.pp-more { margin-top: 12px; padding-top: 10px; border-top: 1px solid #333 }
  .party-panel .pp-rules details.pp-more summary { color: #9cf; font-weight: bold; cursor: pointer }
  .party-panel .pp-rules details.pp-more[open] summary { margin-bottom: 8px }
  .party-panel .pp-shelf { margin: 0 0 14px }
  .party-panel h3 { font-size: .82em; color: #889; text-transform: uppercase; letter-spacing: .07em; font-weight: 700; margin: 0 0 8px }
  .party-panel .pp-chip { display: inline-block; margin: 1px 2px; padding: 0 6px; border-radius: 4px; background: #333; color: #fff; font-weight: 700 }
  .party-panel .pp-chip-waiting { background: transparent; color: #777; font-weight: 400; box-shadow: inset 0 0 0 1px #444 }
  .party-panel .pp-ranks { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px }
  .party-panel .pp-ranks li { display: flex; align-items: center; gap: 8px; padding: 6px 10px;
    background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px; color: #888 }
  .party-panel .pp-ranks strong { margin-left: auto; color: #fff; font-family: monospace; font-size: 1.1em }
  .party-panel .pp-seat-btn { padding: 6px 12px; background: #222; border: 1px solid #444; border-radius: 6px; color: #aaa;
    font: inherit; font-size: .85em; cursor: pointer; transition: background .15s, color .15s }
  .party-panel .pp-seat-btn:hover:not(:disabled) { background: #2a2a2a; color: #fff }
  .party-panel .pp-seat-btn:disabled { opacity: .5; cursor: default }
  .party-panel .pp-seat-btn.pp-back { background: #2a6a2a; border-color: #2a6a2a; color: #fff }
  .party-panel .pp-seat-btn.pp-back:hover:not(:disabled) { background: #3a8a3a }
  .party-panel .pp-manage li { flex-wrap: wrap }
  .party-panel .pp-manage li > span:not(.pp-chip) { font-size: .85em }
  .party-panel .pp-player-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; margin-left: auto }
  .party-panel .pp-zoom-btn { position: absolute; right: 5px; top: 5px; display: grid; place-items: center; width: 30px; height: 30px;
    border: 1px solid #444; border-radius: 6px; background: rgba(0, 0, 0, .7); color: #ccc; cursor: zoom-in }
  .party-panel .pp-zoom-btn:hover { color: #fff; border-color: #666 }
  .party-panel .pp-zoom-btn svg { width: 15px; height: 15px }
  #storyteller-question .party-panel button[data-search-active="true"] { border-color: #5af; background: #1a2e45;
    box-shadow: 0 0 0 2px #3a7abf }
  .party-panel .pp-lobby-host { margin: 12px 0 0; padding: 12px 0 0; border-top: 1px solid #2a2a2a }
  .party-panel .pp-lobby-host h4 { margin: 0 0 8px; font-size: .82em; color: #889; text-transform: uppercase; letter-spacing: .07em }
  .party-panel .pp-settings { display: grid; gap: 8px; margin: 0 0 12px }
  .party-panel .pp-end-settings { min-width: 0; margin: 0 0 4px; padding: 8px 10px 10px; display: grid; gap: 8px;
    border: 1px solid #677f9e; border-radius: 7px; background: #202a36 }
  .party-panel .pp-end-settings legend { padding: 0 5px; color: #b8d8ff; font-size: .85em; font-weight: 700 }
  .party-panel .pp-end-settings .pp-setting { color: #eee }
  .party-panel .pp-setting { display: flex; align-items: center; justify-content: space-between; gap: 10px; color: #ccc; font-size: .9em }
  .party-panel .pp-setting input { flex: none; width: 5.5em; padding: 6px 8px; background: #222; border: 1px solid #444; border-radius: 6px;
    color: #fff; font: inherit; text-align: right }
  .party-panel .pp-setting input:focus { outline: none; border-color: #3a7abf }
  .party-panel .pp-setting select { flex: none; width: auto; min-width: 7.5em; max-width: 60%; padding: 6px 8px; background: #222; color: #eee; border: 1px solid #444;
    border-radius: 6px; font: inherit }
  .party-panel .pp-setting select:focus { outline: none; border-color: #3a7abf }
  .party-panel .pp-setting input[type="checkbox"] { width: 20px; height: 20px; flex: none; accent-color: #3a7abf }
  .party-panel .pp-reroll { display: flex; align-items: center; gap: 10px; margin-top: 10px; color: #888; font-size: .85em;
    line-height: 1.4 }
  .party-panel .pp-reroll[hidden] { display: none }
  .party-panel .pp-reroll .pp-seat-btn { flex: none; color: #fff; font-weight: 700 }
  /* Teams: the host's box in the lobby, your team, standings by team */
  .party-panel .pp-teams { margin: 0 0 12px; padding: 10px 12px 12px; border: 1px solid #3a4a62; border-radius: 8px; background: #1b222d }
  .party-panel .pp-teams h4 { margin: 0 0 6px }
  .party-panel .pp-team-source { margin: 2px 0 10px; color: #9fb4d2; font-size: .85em; line-height: 1.45 }
  .party-panel .pp-team-tools { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 0 0 8px }
  .party-panel .pp-team-count { display: inline-flex; align-items: center; gap: 6px; color: #ddd; font-size: .9em }
  .party-panel .pp-team-count button { width: 34px; height: 34px; border-radius: 6px; border: 1px solid #444; background: #222;
    color: #fff; font: inherit; font-weight: 700; cursor: pointer }
  .party-panel .pp-team-count button:disabled { opacity: .4; cursor: default }
  .party-panel .pp-team-tools .pp-seat-btn { color: #fff; font-weight: 700; min-height: 34px }
  .party-panel .pp-team-hint { margin: 0 0 8px; color: #888; font-size: .82em }
  .party-panel .pp-team-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 8px }
  .party-panel .pp-team-card { padding: 8px; border: 1px solid #333; border-radius: 8px; background: #151515; color: inherit;
    font: inherit; text-align: left; cursor: pointer; min-width: 0 }
  .party-panel .pp-team-card[data-target="true"] { border-color: #5af; background: #172435 }
  .party-panel .pp-team-card[data-target="true"]:hover { box-shadow: 0 0 0 1px #5af inset }
  .party-panel .pp-team-head { display: flex; justify-content: space-between; gap: 8px; margin: 0 0 6px; color: #fff;
    font-weight: 800; font-size: .88em; letter-spacing: .04em; overflow-wrap: anywhere }
  .party-panel .pp-team-head span { color: #888; font-weight: 600 }
  .party-panel .pp-team-card .pp-chip { padding: 3px 8px; border: 0; font: inherit; font-weight: 700; cursor: pointer }
  .party-panel .pp-team-card .pp-chip[aria-pressed="true"] { outline: 2px solid #5af; outline-offset: 2px }
  .party-panel .pp-team-empty { color: #666; font-size: .85em }
  .party-panel .pp-team-tag { display: inline-block; padding: 1px 7px; border-radius: 4px; background: #e9e9e9; color: #000;
    font-weight: 800; font-size: .82em; letter-spacing: .04em }
  .party-panel .pp-team-note { margin: 12px 0 0; padding: 10px 12px; border-radius: 8px; background: #1b222d;
    border: 1px solid #3a4a62; line-height: 1.8 }
  .party-panel .pp-team-turn { margin: 0 0 12px; padding: 10px 12px; border-radius: 8px; line-height: 1.6 }
  .party-panel .pp-team-turn[data-you="true"] { background: #16261a; border: 2px solid #3cc85a }
  .party-panel .pp-team-turn[data-you="false"] { background: #1a1a1a; border: 1px solid #333; color: #bbb }
  .party-panel .pp-team-turn strong { color: #fff }
  .party-panel .pp-ranks li.pp-team-row { margin-top: 6px; background: #e9e9e9; border-color: #e9e9e9; color: #000; font-weight: 800 }
  .party-panel .pp-ranks li.pp-team-row:first-child { margin-top: 0 }
  .party-panel .pp-ranks li.pp-team-row strong { color: #000 }
  .party-panel .pp-ranks li.pp-team-member { margin-left: 18px }
  .party-panel .pp-ranks em { margin-left: auto; font-style: normal; font-family: monospace; color: #6fdc86 }
  .party-panel .pp-ranks li.pp-team-row em { color: #176b2c }
  .party-panel .pp-ranks em + strong { margin-left: 10px }
  .party-panel .pp-start { width: 100%; padding: 12px 18px; background: #2a6a2a; border: none; border-radius: 8px; color: #fff;
    font: inherit; font-size: 1em; font-weight: 700; cursor: pointer; transition: background .15s }
  .party-panel .pp-start:hover:not(:disabled) { background: #3a8a3a }
  .party-panel .pp-start:disabled { background: #444; cursor: default }
  #pp-zoom { margin: auto; max-width: calc(100vw - 24px); max-height: 94dvh; padding: 12px; text-align: center;
    border: 1px solid #333; border-radius: 10px; color: #fff; background: #1a1a1a; font-family: 'Segoe UI', sans-serif }
  #pp-zoom::backdrop { background: rgba(0, 0, 0, .75) }
  #pp-zoom img { display: block; margin: auto; max-width: 100%; width: auto; max-height: 72dvh; background: #000; border-radius: 5px }
  #pp-zoom p { margin: 8px 0; font-weight: bold; overflow-wrap: anywhere }
  #pp-zoom button { width: 100%; padding: 12px; background: #222; border: 1px solid #444; border-radius: 8px;
    color: #fff; font: inherit; cursor: pointer; transition: background .15s }
  #pp-zoom button:hover { background: #2a2a2a }
  .pp-choice-dialog { margin: auto; width: min(360px, calc(100vw - 32px)); padding: 18px;
    border: 1px solid #444; border-radius: 10px; color: #fff; background: #1a1a1a; font-family: 'Segoe UI', sans-serif }
  .pp-choice-dialog::backdrop { background: rgba(0, 0, 0, .75) }
  .pp-choice-dialog form { display: grid; gap: 8px }
  .pp-choice-dialog h2 { margin: 0 0 4px; font-size: 1.1em }
  .pp-choice-dialog p { margin: 0 0 4px; color: #ccc; line-height: 1.5 }
  .pp-choice-dialog button { min-height: 44px; padding: 8px 12px; background: #222; border: 1px solid #444;
    border-radius: 6px; color: #fff; font: inherit; cursor: pointer }
  .pp-choice-dialog button:hover:not(:disabled) { background: #2a2a2a }
  #pp-end-game button[value="immediately"] { background: #2c1f1e; border-color: #77453f; color: #ffc2b8 }
  #pp-end-game button[value="immediately"]:hover { background: #3d2725 }
  .pp-choice-dialog button:disabled { opacity: .5; cursor: default }
  .pp-dialog { margin: auto; width: min(520px, calc(100vw / var(--ui-zoom, 1) - 32px));
    max-height: calc(100dvh / var(--ui-zoom, 1) - 32px);
    padding: 0; overflow: hidden; background: #1a1a1a; border: 1px solid #444; border-radius: 10px }
  .pp-dialog::backdrop { background: rgba(0, 0, 0, .75) }
  .pp-dialog[open] { display: flex; flex-direction: column }
  .pp-dialog header { display: flex; flex: none; align-items: center; justify-content: space-between; gap: 12px;
    padding: 10px 16px; border-bottom: 1px solid #333 }
  .pp-dialog h2 { margin: 0; font-size: 1.1em }
  .pp-dialog button { min-height: 40px }
  .pp-dialog-body { overflow-y: auto; overscroll-behavior: contain }
  #pp-rules-dialog .pp-rules { margin: 0; border: 0; container-type: inline-size; container-name: party-content }
  #pp-rules-dialog:has(.pp-steps) { width: min(880px, calc(100vw / var(--ui-zoom, 1) - 32px)) }
  /* Browsing the games between them: a list of banners and summaries, then a game's how to play. */
  #pp-games-dialog h2 { flex: 1 }
  #pp-games-dialog:has(.pp-games-rules:not([hidden]) .pp-steps) { width: min(880px, calc(100vw / var(--ui-zoom, 1) - 32px)) }
  #pp-games-dialog .pp-games-rules { margin: 0; border: 0; container-type: inline-size; container-name: party-content }
  #pp-games-dialog .pp-games-status { margin: 0; padding: 14px 16px; color: #888; font-size: .9em }
  #pp-games-dialog .pp-games-list { list-style: none; margin: 0; padding: 10px; display: grid; gap: 6px }
  #pp-games-dialog .pp-games-list button { display: grid; grid-template-columns: 96px minmax(0, 1fr); gap: 12px;
    align-items: center; width: 100%; padding: 8px; border: 1px solid #2e2e2e; border-radius: 8px; background: #202020;
    color: #fff; font: inherit; text-align: left; cursor: pointer }
  #pp-games-dialog .pp-games-list button:hover { border-color: #4a4a4a; background: #262626 }
  #pp-games-dialog .pp-game-banner { width: 96px; aspect-ratio: 16 / 9; border-radius: 5px; background-color: #242424;
    background-repeat: no-repeat }
  #pp-games-dialog .pp-game-name { display: block; font-weight: bold; line-height: 1.3 }
  #pp-games-dialog .pp-game-chip { margin-left: 8px; color: #8899dd; font-size: .72em; letter-spacing: .06em;
    text-transform: uppercase }
  #pp-games-dialog .pp-game-about { display: -webkit-box; margin-top: 2px; overflow: hidden; color: #999; font-size: .84em;
    line-height: 1.35; -webkit-line-clamp: 2; -webkit-box-orient: vertical }
  #pp-games-dialog .pp-games-rules > p { margin: 0 0 10px; color: #ccc }
  #pp-games-dialog .pp-games-rules > .pp-games-note { margin: 12px 0 0; color: #888; font-style: italic }
  #pp-manage-dialog .pp-dialog-body { padding: 12px 16px 16px }
  #pp-manage-dialog .pp-action-status { margin: 0 0 8px }
  #pp-settings-dialog .pp-dialog-body { padding: 12px 16px 16px }
  #pp-settings-dialog .pp-action-status { margin: 0 0 8px }
  #pp-settings-dialog .pp-settings { margin: 0 }
  #pp-settings-dialog .pp-settings-note { margin: 0 0 12px; color: #888; font-size: .85em; line-height: 1.5 }
  .party-panel .pp-setting-later { margin-left: 6px; color: #8899dd; font-size: .78em; font-style: normal; font-weight: 700;
    letter-spacing: .05em; text-transform: uppercase; white-space: nowrap }
</style>
<dialog id="pp-zoom" aria-label="Anime card preview"><img alt="" referrerpolicy="no-referrer"><p></p><button type="button">Close</button></dialog>
<dialog id="pp-end-game" class="pp-choice-dialog" aria-labelledby="pp-end-game-title">
  <form method="dialog">
    <h2 id="pp-end-game-title">End Game</h2>
    <button type="submit" value="after">End Game After This Round</button>
    <button type="submit" value="immediately">End Game Immediately</button>
    <button type="submit" value="cancel" autofocus>Cancel</button>
  </form>
</dialog>
<dialog id="pp-rules-dialog" class="party-panel pp-dialog" aria-labelledby="pp-rules-title">
  <header>
    <h2 id="pp-rules-title"></h2>
    <form method="dialog"><button type="submit" class="pp-seat-btn" autofocus>Close</button></form>
  </header>
  <div class="pp-rules pp-dialog-body" tabindex="0"></div>
</dialog>
<dialog id="pp-games-dialog" class="party-panel pp-dialog" aria-labelledby="pp-games-title">
  <header>
    <button type="button" class="pp-seat-btn pp-games-back" hidden>&lsaquo; All games</button>
    <h2 id="pp-games-title">Party games</h2>
    <form method="dialog"><button type="submit" class="pp-seat-btn">Close</button></form>
  </header>
  <div class="pp-dialog-body" tabindex="0">
    <p class="pp-games-status" role="status" hidden></p>
    <ul class="pp-games-list"></ul>
    <div class="pp-rules pp-games-rules" hidden></div>
  </div>
</dialog>
<dialog id="pp-manage-dialog" class="party-panel pp-dialog" aria-labelledby="pp-manage-title">
  <header>
    <h2 id="pp-manage-title">Manage Players</h2>
    <form method="dialog"><button type="submit" class="pp-seat-btn" autofocus>Close</button></form>
  </header>
  <div class="pp-dialog-body">
    <p class="pp-action-status" role="status" hidden></p>
    <ul class="pp-ranks pp-manage"></ul>
  </div>
</dialog>
<dialog id="pp-settings-dialog" class="party-panel pp-dialog" aria-labelledby="pp-settings-title">
  <header>
    <h2 id="pp-settings-title">Settings</h2>
    <form method="dialog"><button type="submit" class="pp-seat-btn" autofocus>Close</button></form>
  </header>
  <div class="pp-dialog-body">
    <p class="pp-settings-note" hidden></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="pp-settings"></div>
  </div>
</dialog>
<dialog id="pp-sit-out-dialog" class="pp-choice-dialog" aria-labelledby="pp-sit-out-title" aria-describedby="pp-sit-out-message">
  <form method="dialog">
    <h2 id="pp-sit-out-title">Sit out</h2>
    <p id="pp-sit-out-message"></p>
    <button type="submit" value="sit-out">Sit out</button>
    <button type="submit" value="cancel" autofocus>Cancel</button>
  </form>
</dialog>
<script>
(() => {
  const question = document.getElementById('question-box');
  const home = document.getElementById('storyteller-question');     // where the panels live on the page
  const zoom = document.getElementById('pp-zoom');
  const endDialog = document.getElementById('pp-end-game');
  const endAfterRound = endDialog.querySelector('[value="after"]');
  const rulesDialog = document.getElementById('pp-rules-dialog');
  const rulesTitle = document.getElementById('pp-rules-title');
  const rulesBody = rulesDialog.querySelector('.pp-rules');
  const manageDialog = document.getElementById('pp-manage-dialog');
  const manageList = manageDialog.querySelector('.pp-manage');
  const manageStatus = manageDialog.querySelector('.pp-action-status');
  const settingsDialog = document.getElementById('pp-settings-dialog');
  const settingsTitle = document.getElementById('pp-settings-title');
  const settingsNote = settingsDialog.querySelector('.pp-settings-note');
  const settingsStatus = settingsDialog.querySelector('.pp-action-status');
  const settingsForm = settingsDialog.querySelector('.pp-settings');
  let settingsGame = null;
  const sitOutDialog = document.getElementById('pp-sit-out-dialog');
  const sitOutMessage = document.getElementById('pp-sit-out-message');
  const panels = new Map();    // mode -> {panel, render, acting, typing, ...}
  let view = null;
  let receivedAt = null;
  let phaseKey = '';
  let actionNumber = 0;
  let searchNumber = 0;
  let pendingAction = null;
  let endGame = null;
  let sitOutRequest = null;

  // ── the seat key: one per name on this device, so a reconnect keeps your seat ──
  const keys = new Map();
  let seatKey;
  function hello({ name = playerName } = {}) {
    if (!name) return;
    const storageKey = 'gta_storyteller_seat:' + name;
    let key = keys.get(name);
    try { key ||= localStorage.getItem(storageKey); } catch {}
    if (!/^[a-f0-9]{48}$/.test(key || '')) {
      key = [...crypto.getRandomValues(new Uint8Array(24))].map(n => n.toString(16).padStart(2, '0')).join('');
      try { localStorage.setItem(storageKey, key); } catch {}
    }
    keys.set(name, key);
    seatKey = key;
    socket.emit('party_hello', { key, name });
  }
  socket.on('party_hello', hello);
  if (socket.connected && playerName) socket.emit('set_name', { name: playerName });
  socket.on('name_forced', ({ name }) => {
    if (!name || !seatKey) return;
    keys.set(name, seatKey);
    try { localStorage.setItem('gta_storyteller_seat:' + name, seatKey); } catch {}
  });

  // ── small helpers ──
  const setText = (element, text) => { if (element.textContent !== String(text)) element.textContent = text; };
  // Player colours come resolved with each view (saved, or derived like the scoreboard's); the page's own
  // map covers a colour someone just picked here.
  const colorOf = name => view?.colors?.[name] || (typeof _playerColors === 'object' && _playerColors[name]) || {};
  function chip(name, label = name, colored = true) {
    const item = document.createElement('span');
    item.className = colored ? 'pp-chip' : 'pp-chip pp-chip-waiting';
    const colors = colored ? colorOf(name) : {};
    if (colors.bg) item.style.background = colors.bg;
    if (colors.text) item.style.color = colors.text;
    item.textContent = label;
    return item;
  }
  const ZOOM_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
    + '<circle cx="10" cy="10" r="6"/><path d="m15 15 5 5m-10-13v6m-3-3h6"/></svg>';
  function zoomButton(card) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'pp-zoom-btn';
    button.innerHTML = ZOOM_ICON;
    button.setAttribute('aria-label', 'Enlarge ' + card.title);
    button.onclick = event => { event.stopPropagation(); preview(card); };
    return button;
  }
  function preview(card) {
    zoom.querySelector('img').src = card.cover;
    zoom.querySelector('img').alt = card.title;
    setText(zoom.querySelector('p'), card.title);
    if (!zoom.open) zoom.showModal();
  }
  zoom.querySelector('button').onclick = () => zoom.close();
  zoom.addEventListener('click', event => { if (event.target === zoom) zoom.close(); });

  const current = () => (view && panels.get(view.mode)) || null;
  function showStatus(text) {
    manageStatus.hidden = !text;
    setText(manageStatus, text);
    const entry = current();
    if (!entry) return;
    const status = entry.panel.querySelector('.pp-action-status');
    status.hidden = !text;
    setText(status, text);
  }

  // ── actions: each names the game, turn, phase and role assignment (and the deal, in a game with re-rolls) ──
  function send(fields, event = 'party_action') {
    const actionId = String(++actionNumber);
    pendingAction = actionId;
    showStatus('Submitting…');
    socket.timeout(5000).emit(event, {
      game: view.game, turn: view.turn, phase: view.phase, role_revision: view.role_revision,
      ...(Number.isInteger(view.deal) ? { deal: view.deal } : {}),
      ...fields, action_id: actionId
    }, (error, queued) => {
      if (pendingAction !== actionId || (!error && queued)) return;
      pendingAction = null;
      showStatus(error ? 'Connection interrupted. Try again.' : 'This action expired. Check the current phase.');
    });
  }
  socket.on('party_action_result', ({ id, accepted }) => {
    if (pendingAction !== id) return;
    pendingAction = null;
    showStatus(accepted ? '' : 'This action expired. Check the current phase.');
  });

  // ── sitting out keeps your seat and score; the host can do it for anyone, from the Players list ──
  function sitOut(out, seat = null) {
    socket.emit('party_sit_out', seat === null ? { game: view.game, out } : { game: view.game, out, seat });
  }
  function askSitOut(name, seat = null) {
    const you = seat === null;
    const entry = current();
    const title = entry?.title || 'the game';
    const message = (you ? 'Sit out of ' + title + '?' : 'Sit ' + name + ' out of ' + title + '?')
      + (entry?.sitOutNote ? entry.sitOutNote(view, name, you) : '')
      + (you ? ' You can come back any time.' : ' They can come back any time.');
    sitOutRequest = { game: view.game, seat };
    setText(sitOutMessage, message);
    sitOutDialog.returnValue = '';
    sitOutDialog.showModal();
  }

  sitOutDialog.addEventListener('close', () => {
    const request = sitOutRequest;
    sitOutRequest = null;
    if (sitOutDialog.returnValue === 'sit-out' && request && view?.game === request.game
        && view.phase !== 'finished' && socket.connected) sitOut(true, request.seat);
  });

  function closePlayerDialogs() {
    if (zoom.open) zoom.close();
    if (sitOutDialog.open) sitOutDialog.close('cancel');
    if (manageDialog.open) manageDialog.close();
    if (settingsDialog.open) settingsDialog.close();
  }

  function renderSeat(entry) {
    const button = entry.seatButton;
    button.hidden = !view.seated || view.phase === 'finished';
    button.disabled = !socket.connected;
    button.classList.toggle('pp-back', view.sitting_out);
    button.setAttribute('aria-haspopup', view.sitting_out ? 'false' : 'dialog');
    setText(button, view.sitting_out ? 'Deal me back in' : 'Sit out');
    button.onclick = () => view.sitting_out ? sitOut(false) : askSitOut(playerName);
  }

  function renderManage(entry) {
    const seats = view.seat_list || [];
    entry.manageButton.hidden = !seats.length;
    if (!seats.length) {
      if (manageDialog.open) closePlayerDialogs();
      return;
    }
    entry.manageButton.disabled = !socket.connected;
    const playing = seats.filter(seat => !seat.out && seat.online).length;
    const out = seats.filter(seat => seat.out).length;
    entry.manageButton.title = playing + ' playing' + (out ? ', ' + out + ' sitting out' : '');
    if (!manageDialog.open) return;
    const assignment = view.turn_assignment;
    const key = JSON.stringify([view.game, seats, view.colors, view.phase, assignment, socket.connected]);
    if (manageList.dataset.key === key) return;
    manageList.dataset.key = key;
    manageList.replaceChildren(...seats.map(seat => {
      const li = document.createElement('li');
      const state = document.createElement('span');
      const role = assignment?.seat === seat.seat ? assignment.label : '';
      state.textContent = [seat.online ? '' : 'Offline', seat.out ? 'Sitting out' : role || (seat.online ? 'Playing' : '')]
        .filter(Boolean).join(' · ');
      const actions = document.createElement('div');
      actions.className = 'pp-player-actions';
      if (assignment?.eligible.includes(seat.seat)) {
        const assign = document.createElement('button');
        assign.type = 'button';
        assign.className = 'pp-seat-btn';
        assign.textContent = 'Make ' + assignment.label;
        assign.setAttribute('aria-label', 'Make ' + seat.name + ' ' + assignment.label);
        assign.disabled = !socket.connected;
        assign.onclick = () => send({ seat: seat.seat }, 'party_assign_turn');
        actions.append(assign);
      }
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'pp-seat-btn';
      button.textContent = seat.out ? 'Deal in' : 'Sit out';
      button.setAttribute('aria-label', seat.out ? 'Deal ' + seat.name + ' in' : 'Sit ' + seat.name + ' out');
      button.disabled = !socket.connected || view.phase === 'finished';
      button.onclick = () => seat.out ? sitOut(false, seat.seat) : askSitOut(seat.name, seat.seat);
      actions.append(button);
      li.append(chip(seat.name), state, actions);
      return li;
    }));
  }

  function renderRoundEnd(entry) {
    const settings = Boolean(view.host) && view.phase !== 'finished';
    entry.settingsButton.hidden = !settings;
    entry.settingsButton.disabled = !socket.connected;
    if (!settings && settingsDialog.open) settingsDialog.close();
    entry.hostActions.hidden = !settings && !view.seat_list?.length && !view.can_end_after_round && !view.can_extend;
    entry.extendButton.hidden = !view.can_extend;
    entry.extendButton.disabled = !socket.connected;
    setText(entry.extendButton, '+' + (view.extend_seconds || 15) + ' sec');
    entry.extendButton.setAttribute('aria-label', 'Add ' + (view.extend_seconds || 15) + ' seconds to the clock');
    const control = entry.roundEnd;
    control.hidden = !view.can_end_after_round;
    if (control.hidden) return;
    const button = control.querySelector('button');
    const status = control.querySelector('[role="status"]');
    const noun = view.end_after_noun || 'round';
    button.disabled = !socket.connected;
    endAfterRound.disabled = Boolean(view.ending_after_round);
    setText(endAfterRound, 'End Game After This ' + noun[0].toUpperCase() + noun.slice(1));
    setText(status, view.ending_after_round ? 'Ending after this ' + noun : '');
    status.hidden = !view.ending_after_round;
    button.onclick = () => {
      endGame = view.game;
      endDialog.returnValue = '';
      endDialog.showModal();
    };
  }

  endDialog.addEventListener('close', () => {
    const game = endGame;
    endGame = null;
    const choice = endDialog.returnValue;
    if (!game || view?.game !== game || !view.can_end_after_round || !socket.connected) return;
    if (choice !== 'immediately' && (choice !== 'after' || view.ending_after_round)) return;
    const event = choice === 'immediately' ? 'party_end_now' : 'party_end_after_round';
    socket.timeout(5000).emit(event, { game }, (error, queued) => {
      if (view?.game !== game || (!error && queued)) return;
      showStatus(error ? 'Connection interrupted. Try again.' : 'Could not end the game.');
    });
  });

  // Standings: a game total, or this round's points with it ("+3 / 12").
  function renderStandings(entry) {
    const scores = entry.panel.querySelector('.pp-scores');
    if (!scores) return;
    const shown = entry.standings ? entry.standings(view) : null;
    scores.hidden = !shown;
    if (!shown) return;
    setText(scores.querySelector('h3'), shown.heading);
    const ranks = scores.querySelector('ul');
    const key = JSON.stringify([shown, view.standings, view.teams, view.colors]);
    if (ranks.dataset.key === key) return;
    ranks.dataset.key = key;
    if (view.teams?.length) {
      ranks.replaceChildren(...teamStandings(shown));
      return;
    }
    ranks.replaceChildren(...view.standings.map(player => {
      const li = document.createElement('li');
      li.append(chip(player.name), player.you ? ' (you)' : '');
      const score = document.createElement('strong');
      // Vibe Check's points can go below zero: a real minus sign, like the screen's
      const signed = points => (points < 0 ? '−' + -points : String(points));
      score.textContent = shown.round ? (player.round_points < 0 ? '' : '+') + signed(player.round_points) + ' / '
        + signed(player.score) : signed(player.score);
      li.append(score);
      return li;
    }));
  }

  // Standings by team: each team's total on its own row, its players under it (this round's points too, if shown).
  function teamStandings(shown) {
    const signed = points => (points < 0 ? '−' + -points : String(points));
    const players = new Map(view.standings.map(player => [player.name, player]));
    const row = (className, label, gained, total) => {
      const li = document.createElement('li');
      li.className = className;
      li.append(label);
      if (shown.round && gained) li.append(Object.assign(document.createElement('em'), { textContent: (gained > 0 ? '+' : '') + signed(gained) }));
      li.append(Object.assign(document.createElement('strong'), { textContent: signed(total) }));
      return li;
    };
    return view.teams.flatMap(team => {
      const members = team.players.map(name => players.get(name)).filter(Boolean);
      const gained = members.reduce((sum, player) => sum + (player.round_points || 0), 0);
      return [row('pp-team-row', team.name || 'No team', gained, team.score),
        ...members.map(player => {
          const label = document.createDocumentFragment();
          label.append(chip(player.name), player.you ? ' (you)' : '');
          return row('pp-team-member', label, player.round_points, player.score);
        })];
    });
  }

  // Your team, in the lobby: its name and who else is on it.
  function renderTeamNote(entry) {
    const head = entry.panel.querySelector('.pp-head');
    let note = head.querySelector(':scope > .pp-team-note');
    const team = view.phase === 'lobby' ? view.your_team : null;
    if (!team) { if (note) note.remove(); return; }
    if (!note) {
      note = document.createElement('div');
      note.className = 'pp-team-note';
      head.querySelector('.pp-info').after(note);
    }
    const key = JSON.stringify([team, view.colors]);
    if (note.dataset.key === key) return;
    note.dataset.key = key;
    note.replaceChildren('You’re on ', teamTag(team.name), ...(team.mates.length ? [' with ', ...team.mates.flatMap(name => [chip(name), ' '])]
      : [' on your own.']));
  }
  function teamTag(name) {
    return Object.assign(document.createElement('span'), { className: 'pp-team-tag', textContent: name || 'No team' });
  }

  // Teams: whose turn it is, in a banner before anchor; shown is whether there's a team turn now. text has the
  // parts for the one playing the turn ("you"), an open turn ("open"), their teammates ("mine") and the other teams
  // ("theirs"); the banner's lit for the first three.
  function teamTurn(anchor, shown, text) {
    let box = anchor.parentElement.querySelector(':scope > .pp-team-turn');
    if (!(shown && view.team_play && view.turn_team)) { if (box) box.remove(); return; }
    if (!box) {
      box = document.createElement('div');
      box.className = 'pp-team-turn';
      anchor.before(box);
    }
    const which = text.you ? 'you' : view.open_turn ? 'open' : view.plays_turn ? 'mine' : 'theirs';
    const key = JSON.stringify([which, view.turn_team, view.colors, text[which].map(part => part.textContent ?? part)]);
    if (box.dataset.key === key) return;
    box.dataset.key = key;
    box.dataset.you = String(which !== 'theirs');
    box.replaceChildren(...text[which]);
  }

  // The host's Teams box in the lobby: the Teams switch of a game with team rules, how many teams, random teams, and
  // a player moved by tapping them, then a team. Teams go to the scoreboard too while it's running.
  let teamPick = null;      // [game, seat] of the player tapped
  const teamAction = fields => socket.emit('party_teams', { game: view.game, ...fields });
  function renderTeams(box) {
    const editor = view.phase === 'lobby' ? view.team_editor : null;
    let teams = box.querySelector('.pp-teams');
    if (!teams) {
      teams = document.createElement('div');
      teams.className = 'pp-teams';
      box.insertBefore(teams, box.querySelector('.pp-start'));
    }
    teams.hidden = !editor;
    if (!editor) return;
    const picked = teamPick && teamPick[0] === view.game ? teamPick[1] : null;
    const key = JSON.stringify([editor, view.colors, picked, socket.connected]);
    if (teams.dataset.key === key) return;
    teams.dataset.key = key;
    const count = editor.teams.length;
    const parts = [Object.assign(document.createElement('h4'), { textContent: 'Teams' })];
    if (editor.switch) {
      const row = document.createElement('label');
      row.className = 'pp-setting';
      const toggle = Object.assign(document.createElement('input'), { type: 'checkbox', checked: editor.on, disabled: !socket.connected });
      toggle.onchange = () => teamAction({ op: 'switch', on: toggle.checked });
      row.append(Object.assign(document.createElement('span'), { textContent: 'Play in teams: this game’s team rules' }), toggle);
      parts.push(row);
    }
    const source = editor.source === 'scoreboard' ? 'From the scoreboard. Moving a player here moves them on the scoreboard too.'
      : editor.source === 'game' ? (editor.scoreboard ? 'Set here. They go to the scoreboard too.'
        : 'Set here, since the scoreboard isn’t running. If it starts, it gets these teams.')
      : 'No teams yet. Add some here' + (editor.scoreboard ? '; they go to the scoreboard too.' : '.');
    parts.push(Object.assign(document.createElement('p'), { className: 'pp-team-source', textContent: source }));
    const tools = document.createElement('div');
    tools.className = 'pp-team-tools';
    const stepper = document.createElement('span');
    stepper.className = 'pp-team-count';
    const fewer = Object.assign(document.createElement('button'), { type: 'button', textContent: '−', disabled: !socket.connected || !count });
    fewer.setAttribute('aria-label', 'One team fewer');
    fewer.onclick = () => teamAction({ op: 'count', count: count - 1 });
    const more = Object.assign(document.createElement('button'), { type: 'button', textContent: '+',
      disabled: !socket.connected || count >= Math.min(editor.most, editor.teams.reduce((n, t) => n + t.players.length, 0) + editor.unassigned.length) });
    more.setAttribute('aria-label', 'One team more');
    more.onclick = () => teamAction({ op: 'count', count: count ? count + 1 : 2 });
    stepper.append(fewer, count === 1 ? '1 team' : count + ' teams', more);
    const random = Object.assign(document.createElement('button'), { type: 'button', className: 'pp-seat-btn', textContent: 'Random teams',
      disabled: !socket.connected });
    random.onclick = () => teamAction({ op: 'random' });
    tools.append(stepper, random);
    parts.push(tools);
    if (count) {
      const pickedName = [...editor.teams.flatMap(team => team.players), ...editor.unassigned].find(player => player.seat === picked)?.name;
      parts.push(Object.assign(document.createElement('p'), { className: 'pp-team-hint',
        textContent: pickedName ? pickedName + ' selected: tap a team to move them.' : 'Tap a player, then the team to move them to.' }));
      const grid = document.createElement('div');
      grid.className = 'pp-team-grid';
      const groups = [...editor.teams, ...(editor.unassigned.length ? [{ name: '', players: editor.unassigned }] : [])];
      grid.append(...groups.map(team => {
        const card = document.createElement('div');
        card.className = 'pp-team-card';
        card.setAttribute('role', 'group');
        card.setAttribute('aria-label', team.name || 'No team');
        const target = picked !== null && team.name && !team.players.some(player => player.seat === picked);
        card.dataset.target = String(Boolean(target));
        if (target) {
          card.tabIndex = 0;
          card.setAttribute('role', 'button');
          const move = () => { teamPick = null; teamAction({ op: 'move', seat: picked, team: team.name }); };
          card.onclick = move;
          card.onkeydown = event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); move(); } };
        }
        const head = document.createElement('div');
        head.className = 'pp-team-head';
        head.append(team.name || 'No team', Object.assign(document.createElement('span'), { textContent: team.players.length }));
        card.append(head);
        if (!team.players.length) card.append(Object.assign(document.createElement('span'), { className: 'pp-team-empty', textContent: 'Nobody yet' }));
        for (const player of team.players) {
          const button = document.createElement('button');
          button.type = 'button';
          const look = chip(player.name);
          button.className = look.className;
          button.style.cssText = look.style.cssText;
          button.textContent = player.name;
          button.setAttribute('aria-pressed', String(player.seat === picked));
          button.disabled = !socket.connected;
          button.onclick = event => {
            event.stopPropagation();
            teamPick = player.seat === picked ? null : [view.game, player.seat];
            renderTeams(box);
          };
          card.append(button, ' ');
        }
        return card;
      }));
      parts.push(grid);
    }
    teams.replaceChildren(...parts);
  }

  // ── the host's settings: a row per setting, sent as soon as it changes (a number out of range is brought in) ──
  function settingRow(field) {
    const row = document.createElement('label');
    row.className = 'pp-setting';
    const input = document.createElement(field.type === 'choice' ? 'select' : 'input');
    input.dataset.key = field.key;
    const change = value => socket.emit('party_settings', { game: view.game, values: { [field.key]: value } });
    if (field.type === 'choice') {      // named values: a dropdown, sending the value's number
      input.append(...field.choices.map((name, index) => new Option(name, String(index))));
      input.onchange = () => change(Number(input.value));
    } else if (field.type === 'bool') {        // a yes/no setting: a tick box
      input.type = 'checkbox';
      input.onchange = () => change(input.checked);
    } else {
      Object.assign(input, { type: 'number', min: field.min, max: field.max, step: 1, inputMode: 'numeric' });
      input.onchange = () => {
        const typed = Math.round(Number(input.value));
        if (input.value === '' || !Number.isFinite(typed)) return;
        const value = Math.min(field.max, Math.max(field.min, typed));
        if (String(value) !== input.value) input.value = value;
        change(value);
      };
      input.onkeydown = event => {
        if (event.key === 'Enter' && !event.isComposing) {
          event.preventDefault();
          if (!event.repeat) input.blur();
        }
      };
    }
    const label = document.createElement('span');
    label.textContent = field.label;
    if (field.next_game || field.next_auction) {
      label.append(Object.assign(document.createElement('em'), { className: 'pp-setting-later', textContent: field.next_auction ? 'Next auction' : 'Next game' }));
    }
    row.append(label, input);
    return row;
  }
  function fillSettings(form, fields) {
    const key = JSON.stringify(fields.map(field => [field.key, field.label, field.min, field.max, field.choices || null,
      Boolean(field.next_game), Boolean(field.next_auction), Boolean(field.end_condition)]));
    if (form.dataset.key !== key) {
      form.dataset.key = key;
      const limits = fields.filter(field => field.end_condition);
      const others = fields.filter(field => !field.end_condition);
      form.replaceChildren();
      if (limits.length) {
        const group = document.createElement('fieldset');
        group.className = 'pp-end-settings';
        group.append(Object.assign(document.createElement('legend'), { textContent: 'Game end' }), ...limits.map(settingRow));
        form.append(group);
      }
      form.append(...others.map(settingRow));
    }
    for (const field of fields) {
      const input = form.querySelector('[data-key="' + field.key + '"]');
      if (!input || document.activeElement === input) continue;
      if (field.type === 'bool') input.checked = Boolean(field.value);
      else input.value = String(field.value);
    }
  }

  // Every setting, in a dialog from the header: fetched when it opens (not sent with every view), and changes apply
  // to the game being played where they can.
  function openSettings(entry) {
    settingsGame = view.game;
    setText(settingsTitle, entry.title + ' Settings');
    settingsNote.hidden = true;
    settingsStatus.hidden = false;
    setText(settingsStatus, 'Loading…');
    settingsForm.dataset.key = '';
    settingsForm.replaceChildren();
    settingsDialog.showModal();
    socket.timeout(5000).emit('party_settings_form', { game: view.game }, (error, queued) => {
      if (settingsGame !== view?.game || !settingsDialog.open || (!error && queued)) return;
      setText(settingsStatus, error ? 'Connection interrupted. Try again.' : 'Could not load the settings.');
    });
  }
  socket.on('party_settings_form', form => {
    if (!settingsDialog.open || form?.game !== settingsGame || form.game !== view?.game) return;
    settingsStatus.hidden = true;
    setText(settingsStatus, '');
    const later = (form.fields.some(field => field.next_game) ? ' Settings marked Next game wait for the next game.' : '')
      + (form.fields.some(field => field.next_auction) ? ' Settings marked Next auction apply when the next auction is dealt.' : '');
    setText(settingsNote, (form.lobby ? 'Changes apply to this game, and the next game keeps them.'
      : 'Changes apply straight away, and the next game keeps them. Changing the time of a clock that’s running moves that clock.') + later);
    settingsNote.hidden = false;
    fillSettings(settingsForm, form.fields);
  });

  // The host's lobby box: how the game ends, and the button that starts it (a short countdown first).
  function renderHost(entry) {
    let box = entry.panel.querySelector('.pp-lobby-host');
    if (!box) {
      box = document.createElement('div');
      box.className = 'pp-lobby-host';
      box.innerHTML = '<h4>Game settings</h4><div class="pp-settings"></div><button type="button" class="pp-start"></button>';
      entry.panel.querySelector('.pp-head').append(box);
    }
    const fields = view.settings_form;
    box.hidden = view.phase !== 'lobby' || !Array.isArray(fields);
    if (box.hidden) return;
    fillSettings(box.querySelector('.pp-settings'), fields);
    renderTeams(box);
    const start = box.querySelector('.pp-start');
    const missing = view.min_players - view.active_players;
    start.disabled = !socket.connected || missing > 0;
    setText(start, missing > 0 ? 'Need ' + missing + ' more player' + (missing > 1 ? 's' : '')
      : view.starting ? 'Start now' : 'Start game');
    start.onclick = () => socket.emit('party_start', { game: view.game });
  }

  const bold = text => String(text ?? '').split('**').map((part, index) =>
    index % 2 ? Object.assign(document.createElement('strong'), { textContent: part }) : document.createTextNode(part));
  function element(tag, className, ...children) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...children);
    return node;
  }

  // "Game end" under each game's rules, from the game's own settings (**text** is bold).
  function renderEnds(entry) {
    const rules = entry.panel.querySelector('.pp-rules');
    let ends = rules.querySelector('.pp-ends');
    if (!ends) {
      const home = rules.querySelector(':scope > .pp-more') || rules;
      home.append(Object.assign(document.createElement('h4'), { textContent: 'Game end' }));
      ends = home.appendChild(Object.assign(document.createElement('p'), { className: 'pp-ends' }));
      ends.style.margin = '0';
    }
    const text = view.ends?.text || '';
    if (ends.dataset.text === text) return;
    ends.dataset.text = text;
    ends.replaceChildren(...bold(text));
  }

  // ── how to play in pictures, as the screen's lobby shows it: the goal, numbered steps (a picture over a caption
  //    each), the scoring and the game's end, with the game's own fuller rules folded under "All the rules". The
  //    doc comes once with a view (view.rules), and every view after names it (view.rules_key), so the Rules
  //    button still has it mid-game. A game without one keeps its own rules as they are. ──
  function renderHowTo(entry) {
    if (view.rules?.key) entry.rulesDoc = view.rules;
    const rules = entry.panel.querySelector('.pp-rules');
    let more = rules.querySelector(':scope > .pp-more');
    if (!view.rules_key) {
      if (more) {
        rules.append(...Array.from(more.childNodes).filter(node => node.nodeName !== 'SUMMARY'));
        more.remove();
      }
      rules.querySelector(':scope > .pp-howto')?.remove();
      return;
    }
    const doc = entry.rulesDoc?.key === view.rules_key ? entry.rulesDoc : null;
    if (!doc) return;       // it comes with the next view
    if (!more) {
      more = element('details', 'pp-more', element('summary', '', 'All the rules'));
      more.append(...rules.childNodes);
      rules.append(more);
    }
    const shown = rules.querySelector(':scope > .pp-howto');
    if (shown?.dataset.key === doc.key) return;
    const howTo = howToBox(doc);
    if (shown) shown.replaceWith(howTo);
    else rules.prepend(howTo);
  }

  function howToBox(doc) {
    const box = element('div', 'pp-howto', element('p', 'pp-goal', element('span', 'pp-tag', 'Goal'), ' ', ...bold(doc.goal)));
    box.dataset.key = doc.key;
    const count = doc.steps.length;
    const image = /^\/party_image\/[\w-]+$/.test(doc.image || '') ? doc.image : null;
    const steps = element('ol', 'pp-steps');
    steps.dataset.count = count;
    doc.steps.forEach((caption, index) => {
      const step = element('li');
      if (image) {         // the steps' pictures, one under the other in one image
        const picture = element('div', 'pp-step-pic');
        picture.style.backgroundImage = 'url("' + image + '")';
        picture.style.backgroundSize = '100% ' + count * 100 + '%';
        picture.style.backgroundPosition = '0 ' + (count > 1 ? index / (count - 1) * 100 : 0) + '%';
        step.append(picture);
      }
      step.append(element('p', '', element('span', 'pp-step-n', String(index + 1)), ...bold(caption)));
      steps.append(step);
    });
    box.append(steps);
    if (doc.scoring.length) box.append(element('h4', '', 'Scoring'));
    doc.scoring.forEach(row => {
      if (row.pts !== undefined) {
        box.append(element('p', 'pp-score', element('span', 'pp-pts', '+' + row.pts), element('span', '', ...bold(row.text))));
        return;
      }
      box.append(element('p', 'pp-score', element('span', '', ...bold(row.text))));
      if (row.places) {
        box.append(element('div', 'pp-places', ...row.places.map(([place, points]) => points === null
          ? element('span', 'pp-gap', '…') : element('span', '', element('small', '', place), '+' + points))));
      }
    });
    if (doc.ending) box.append(element('p', 'pp-game-end', ...bold(doc.ending)));
    return box;
  }

  let rulesShown = null;      // the panel's rules the dialog last copied (its fold's open or not of its own)
  function renderRulesDialog(entry, opening = false) {
    const rules = entry.panel.querySelector('.pp-rules');
    if (!opening && rulesShown === rules.innerHTML) return;
    const open = !opening && Boolean(rulesBody.querySelector(':scope > .pp-more')?.open);
    rulesShown = rules.innerHTML;
    rulesBody.replaceChildren(...Array.from(rules.childNodes, child => child.cloneNode(true)));
    const more = rulesBody.querySelector(':scope > .pp-more');
    if (more) more.open = open;
  }

  function secondsLeft() {
    return view.remaining === null ? null
      : Math.max(0, Math.ceil(view.remaining - (view.paused ? 0 : (performance.now() - receivedAt) / 1000)));
  }
  function updateClock() {
    const entry = current();
    if (!entry || receivedAt === null) return;
    const seconds = secondsLeft();
    const acting = entry.acting ? entry.acting(view) : false;
    _setPartyTimer({ seconds, paused: view.paused, warning: acting && !view.paused && seconds !== null && seconds <= 5 });
  }

  // ── the box to type in: a mode names it (typing: view => the element, or null), and the page puts the cursor
  //    there when it's needed, so a player at a keyboard can just type. It never takes the cursor from another
  //    box being typed in, or from under an open dialog. ──
  let typingBox = null;
  const TEXT_BOX = 'textarea, select, input:not([type=checkbox], [type=radio], [type=range], [type=button], [type=submit])';
  const usable = element => Boolean(element?.isConnected && !element.disabled && element.offsetParent);
  const typingFor = entry => (entry?.typing && view ? entry.typing(view) : null);
  function focusTyping(box = typingFor(current())) {
    const active = document.activeElement;
    if (!usable(box) || document.querySelector('dialog[open]')) return;
    if (active === box) { box.scrollIntoView({ block: 'nearest' }); return; }
    if (active?.matches(TEXT_BOX) && usable(active)) return;
    box.focus({ preventScroll: true });
    box.scrollIntoView({ block: 'nearest' });
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) focusTyping(); });
  window.addEventListener('focus', () => focusTyping());

  // Shared anime search: only results for the current typed query are actionable. Arrow keys
  // highlight enabled choices without taking focus out of the search field; Enter picks one.
  function animeSearch(input, list, { mode, allowed, render, delay = 220, minimum = 2 }) {
    let timer = null, request = null, results = [], resultsFor = null, pending = false, selected = null;
    list.id = mode + '-search-results';
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', 'Anime search results');
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-controls', list.id);
    input.setAttribute('aria-expanded', 'false');
    input.setAttribute('enterkeyhint', 'send');
    input.title = 'Enter submits the highlighted result. Use the arrow keys to choose another.';

    function mark(preferFirst = true) {
      const buttons = [...list.querySelectorAll('button')];
      const active = buttons.find(button => !button.disabled && button.dataset.resultId === selected)
        || (preferFirst ? buttons.find(button => !button.disabled) : null);
      selected = active?.dataset.resultId ?? null;
      buttons.forEach((button, index) => {
        button.id = list.id + '-' + index;
        button.setAttribute('role', 'option');
        button.setAttribute('aria-selected', String(button === active));
        button.dataset.searchActive = String(button === active);
      });
      input.setAttribute('aria-expanded', String(buttons.length > 0 && !list.hidden));
      if (active) input.setAttribute('aria-activedescendant', active.id);
      else input.removeAttribute('aria-activedescendant');
    }

    function invalidate() {
      clearTimeout(timer);
      request = null;
      results = [];
      resultsFor = null;
      pending = false;
      selected = null;
    }

    function clear() {
      invalidate();
      input.value = '';
      render();
    }

    function run(submit = false) {
      clearTimeout(timer);
      const query = input.value.trim();
      if (!allowed() || !socket.connected || view?.mode !== mode || query.length < minimum) {
        invalidate();
        resultsFor = query;
        render();
        return;
      }
      const intent = submit ? { turn: view.turn, phase: view.phase } : null;
      if (request?.query === query) {
        if (intent) request.submit = intent;
        return;
      }
      invalidate();
      request = { id: ++searchNumber, game: view.game, query, submit: intent };
      pending = true;
      render();
      socket.emit('party_search', { game: request.game, q: query, id: request.id });
    }

    input.addEventListener('input', () => {
      invalidate();
      pending = input.value.trim().length >= minimum;
      if (pending) timer = setTimeout(run, delay);
      else resultsFor = input.value.trim();
      render();
    });
    input.addEventListener('keydown', event => {
      if (event.isComposing || !allowed()) return;
      const buttons = [...list.querySelectorAll('button:not(:disabled)')];
      const index = buttons.findIndex(button => button.dataset.resultId === selected);
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        if (!buttons.length) return;
        event.preventDefault();
        const next = Math.max(0, Math.min(buttons.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1)));
        selected = buttons[next]?.dataset.resultId ?? null;
        mark();
        buttons[next]?.scrollIntoView({ block: 'nearest' });
      } else if (event.key === 'Enter') {
        event.preventDefault();
        if (event.repeat || !input.value.trim()) return;
        if (resultsFor === input.value.trim()) (buttons[index] || buttons[0])?.click();
        else run(true);
      } else if (event.key === 'Escape') {
        if (request) request.submit = null;
        selected = null;
        mark(false);
      }
    });
    socket.on('party_search_results', data => {
      if (!request || data?.id !== request.id || view?.mode !== mode || view.game !== request.game
          || data.q !== request.query || data.q !== input.value.trim() || !allowed()) return;
      results = Array.isArray(data.results) ? data.results : [];
      resultsFor = data.q;
      pending = false;
      const intent = request.submit;
      request = null;
      render();
      if (intent && view.turn === intent.turn && view.phase === intent.phase) {
        list.querySelector('button:not(:disabled)[data-search-active="true"]')?.click();
      }
    });
    socket.on('disconnect', () => {
      invalidate();
      render();
    });
    return { get results() { return results; }, get resultsFor() { return resultsFor; },
      get pending() { return pending; }, clear, mark };
  }

  socket.on('party_state', snapshot => {
    const previous = view;
    if (snapshot?.game !== view?.game) {
      closePlayerDialogs();
      if (rulesDialog.open) rulesDialog.close();
    }
    view = snapshot;
    if (endDialog.open && (!view?.can_end_after_round || view.game !== endGame)) endDialog.close('cancel');
    if (sitOutDialog.open && view?.phase === 'finished') sitOutDialog.close('cancel');
    receivedAt = performance.now();
    const entry = current();
    panels.forEach(other => { other.panel.hidden = other !== entry; });
    question.classList.toggle('party-active', Boolean(entry));
    if (!entry) {
      _setPartyTimer(null);
      if (zoom.open) zoom.close();
      phaseKey = '';
      pendingAction = null;
      typingBox = null;
      panels.forEach(other => other.reset && other.reset());
      return;
    }
    const newPhase = [view.mode, view.game, view.turn, view.phase, view.role_revision].join('/');
    const fresh = phaseKey !== newPhase;
    if ((fresh || view.deal !== previous?.deal) && zoom.open) zoom.close();
    if (fresh) {
      phaseKey = newPhase;
      pendingAction = null;
      showStatus('');
    }
    entry.render(view, fresh);
    const info = entry.panel.querySelector('.pp-info');
    if (view.sitting_out) setText(info, entry.sittingOut || 'You’re sitting out. Your score is kept for when you come back.');
    else {
      if (view.skipped && !info.textContent.includes(view.skipped)) {       // why the last round was skipped
        info.textContent = (view.skipped + ' ' + info.textContent).trim();
      }
      if (view.tiebreak && !info.textContent.startsWith('Tiebreak')) {
        info.textContent = 'Tiebreak: the lead is tied, so it plays on until someone’s ahead. ' + info.textContent;
      }
    }
    entry.panel.querySelector('.pp-rules').hidden = view.phase !== 'lobby';
    renderHowTo(entry);
    renderEnds(entry);
    if (rulesDialog.open) renderRulesDialog(entry);
    renderHost(entry);
    renderTeamNote(entry);
    renderRoundEnd(entry);
    renderSeat(entry);
    renderManage(entry);
    renderStandings(entry);
    updateClock();
    const box = typingFor(entry);
    if (fresh && (!box || box !== typingBox || view.turn !== previous?.turn || view.game !== previous?.game)
        && !document.querySelector('dialog[open]')) window.scrollTo(0, 0);
    if (fresh || box !== typingBox) focusTyping(box);
    typingBox = box;
  });
  socket.on('disconnect', () => {
    receivedAt = null;
    typingBox = null;
    _setPartyTimer(null);
    if (endDialog.open) endDialog.close('cancel');
    closePlayerDialogs();
    pendingAction = null;
    showStatus('');
    const entry = current();
    if (!entry) return;
    entry.panel.querySelector('.pp-info').textContent = 'Reconnecting…';
    entry.panel.querySelectorAll('button:not(.pp-zoom-btn, .pp-rules-btn)').forEach(button => { button.disabled = true; });
  });
  setInterval(updateClock, 160);

  // ── re-roll: under the chooser's choices, a button that swaps all three for new ones, once a round ──
  function reroll(box, text) {
    let row = box.nextElementSibling;
    if (!row?.classList.contains('pp-reroll')) {
      row = document.createElement('div');
      row.className = 'pp-reroll';
      const button = Object.assign(document.createElement('button'),
                                   { type: 'button', className: 'pp-seat-btn', textContent: 'Re-roll' });
      button.onclick = () => { if (view.can_reroll) send({ choice: 'reroll' }); };
      row.append(button, document.createElement('span'));
      box.after(row);
    }
    row.hidden = !view.can_reroll;
    setText(row.querySelector('span'), text);
    row.querySelector('button').disabled = !socket.connected;
  }

  // ── browsing the games between them: the Party games link in the waiting box opens the list (asked for each time
  //    it opens, so what's queued is current), and a game opens its lobby's how to play. Until the host's PC has drawn
  //    a game's pictures (a few seconds, the first time) its page shows the game's summary. ──
  const gamesDialog = document.getElementById('pp-games-dialog');
  const gamesTitle = document.getElementById('pp-games-title');
  const gamesBack = gamesDialog.querySelector('.pp-games-back');
  const gamesStatus = gamesDialog.querySelector('.pp-games-status');
  const gamesList = gamesDialog.querySelector('.pp-games-list');
  const gamesRules = gamesDialog.querySelector('.pp-games-rules');
  const gamesBody = gamesRules.parentElement;
  const gamePages = new Map();        // key -> the last page the PC sent for it
  let gamesCatalog = null;
  let gameShown = null;
  function status(text) {
    gamesStatus.hidden = !text;
    gamesStatus.textContent = text || '';
  }
  function showGameList() {
    gameShown = null;
    gamesBack.hidden = true;
    gamesRules.hidden = true;
    gamesList.hidden = false;
    setText(gamesTitle, 'Party games');
    const games = gamesCatalog?.games || [];
    status(!gamesCatalog ? 'Loading the games…' : games.length ? '' : 'No party games are available.');
    const sheet = /^\/party_image\/[\w-]+$/.test(gamesCatalog?.banners || '') ? gamesCatalog.banners : null;
    gamesList.replaceChildren(...games.map((game, index) => {
      const banner = element('span', 'pp-game-banner');
      if (sheet) {         // every banner, one under the other in one image
        banner.style.backgroundImage = 'url("' + sheet + '")';
        banner.style.backgroundSize = '100% ' + games.length * 100 + '%';
        banner.style.backgroundPosition = '0 ' + (games.length > 1 ? index / (games.length - 1) * 100 : 0) + '%';
      }
      const name = element('span', 'pp-game-name', game.title);
      if (game.chip) name.append(element('span', 'pp-game-chip', game.chip));
      const button = element('button', '', banner, element('span', '', name, element('span', 'pp-game-about', game.about)));
      button.type = 'button';
      button.onclick = () => showGame(game.key, game.title);
      return element('li', '', button);
    }));
  }
  function showGame(key, title) {
    gameShown = key;
    gamesBack.hidden = false;
    gamesList.hidden = true;
    gamesRules.hidden = false;
    setText(gamesTitle, title);
    renderGamePage(gamePages.get(key));
    gamesBody.scrollTop = 0;
    socket.emit('party_game_rules', { key });
  }
  function renderGamePage(page) {
    if (!page) {
      status('Loading the rules…');
      gamesRules.replaceChildren();
      return;
    }
    status('');
    if (page.rules) {
      gamesRules.replaceChildren(howToBox(page.rules));
      return;
    }
    // The summary: its paragraphs, each with the screen's line breaks taken out.
    gamesRules.replaceChildren(...String(page.about || '').split(/\n\s*\n/).filter(Boolean)
      .map(paragraph => element('p', '', paragraph.replace(/\s*\n\s*/g, ' '))));
    const note = page.pending ? 'The pictures are on their way…' : page.note;
    if (note) gamesRules.append(element('p', 'pp-games-note', note));
  }
  function openGames() {
    showGameList();
    if (!gamesDialog.open) gamesDialog.showModal();
    gamesBody.scrollTop = 0;
    socket.emit('party_games');
  }
  gamesBack.onclick = () => {
    showGameList();
    gamesBody.scrollTop = 0;
  };
  socket.on('party_games', catalog => {
    gamesCatalog = catalog;
    if (gamesDialog.open && gameShown === null) showGameList();
  });
  socket.on('party_game_rules', page => {
    if (!page?.key) return;
    gamePages.set(page.key, page);
    if (gamesDialog.open && gameShown === page.key) renderGamePage(page);
  });

  window.Party = {
    openGames,
    register(mode, entry) {
      const actions = document.createElement('div');
      actions.className = 'pp-header-actions';
      actions.innerHTML = '<button type="button" class="pp-seat-btn pp-rules-btn" aria-haspopup="dialog" aria-controls="pp-rules-dialog">Rules</button>'
        + '<button type="button" class="pp-seat-btn pp-self-seat-btn" hidden>Sit out</button>'
        + '<div class="pp-host-actions" hidden>'
        + '<button type="button" class="pp-seat-btn pp-settings-btn" aria-haspopup="dialog" aria-controls="pp-settings-dialog" hidden>Settings</button>'
        + '<button type="button" class="pp-seat-btn pp-manage-btn" aria-haspopup="dialog" aria-controls="pp-manage-dialog" hidden>Manage Players</button>'
        + '<button type="button" class="pp-seat-btn pp-extend-btn" hidden></button>'
        + '<div class="pp-round-end" hidden><button type="button" class="pp-seat-btn" aria-haspopup="dialog">End Game</button>'
        + '<p class="pp-round-end-status" role="status" hidden></p></div></div>';
      actions.querySelector('.pp-rules-btn').onclick = () => {
        setText(rulesTitle, entry.title + ' Rules');
        renderRulesDialog(entry, true);
        rulesDialog.showModal();
        rulesBody.scrollTop = 0;
      };
      const manageButton = actions.querySelector('.pp-manage-btn');
      manageButton.onclick = () => {
        manageDialog.showModal();
        renderManage(entry);
        manageList.parentElement.scrollTop = 0;
      };
      entry.settingsButton = actions.querySelector('.pp-settings-btn');
      entry.settingsButton.onclick = () => openSettings(entry);
      entry.panel.querySelector('.pp-header').append(actions);
      entry.seatButton = actions.querySelector('.pp-self-seat-btn');
      entry.manageButton = manageButton;
      entry.hostActions = actions.querySelector('.pp-host-actions');
      entry.roundEnd = actions.querySelector('.pp-round-end');
      entry.extendButton = actions.querySelector('.pp-extend-btn');
      // More time for the players without pausing (which stops the music); the game checks it's still this phase.
      entry.extendButton.onclick = () => send({}, 'party_extend');
      panels.set(mode, entry);
      home.append(entry.panel);
    },
    get view() { return view; },
    send, chip, setText, preview, zoomButton, secondsLeft, reroll, animeSearch, teamTag, teamTurn,
    focusTyping: () => focusTyping(),
  };
})();
</script>
"""
