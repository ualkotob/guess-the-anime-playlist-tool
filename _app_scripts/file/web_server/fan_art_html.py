"""Fan Art on the player page: the artist's choice and drawing pad, everyone else's live view of the drawing and
their guesses (searching any anime), the feed of guesses, and the answer (shared parts in party_html).

The drawing goes up as strokes, never as an image: the artist's phone sends each stroke when it's finished (every
few seconds in a batch on HTTP polling, where each message is a request), and the others get the strokes they're
missing from the server, apart from the player views. The drawing is on the TV, so for everyone but the artist it's
hidden until they open it (the page remembers), and only pages that have it open get the strokes."""

import json

from _app_scripts.queue_round.fan_art_game import BUCKET_SIZE, CANVAS, ERASER, FILL_SIZE, MOST_INK, MOST_OPS, MOST_POINTS, PALETTE, SIZES


HTML = r"""
<style>
  #fan-art .fa-target { margin: 12px 0 0; padding: 12px 14px; background: #111; border: 1px solid #2a2a2a;
    border-radius: 8px; font-size: 1.2em; font-weight: 800; line-height: 1.3; overflow-wrap: break-word }
  #fan-art .fa-target small { display: block; margin-top: 2px; color: #aaa; font-size: .68em; font-weight: 600 }
  #fan-art .fa-target em { display: block; margin-top: 6px; color: #f6b26b; font-size: .62em; font-style: normal; font-weight: 600 }
  #fan-art .fa-offers { display: grid; gap: 8px; margin-top: 12px }
  #fan-art .fa-offer { width: 100%; padding: 12px; background: #1a1a1a; border: 2px solid #2a2a2a; border-radius: 8px;
    color: #fff; font: inherit; font-size: 1.05em; font-weight: 700; text-align: left; cursor: pointer;
    transition: background .15s, border-color .15s }
  #fan-art .fa-offer small { display: block; color: #999; font-size: .8em; font-weight: 600 }
  #fan-art .fa-offer:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #fan-art .fa-offer:disabled { cursor: default; opacity: .55 }
  #fan-art .fa-hint { margin: 12px 0 0; text-align: center; font-family: Consolas, monospace; font-size: 1.35em;
    font-weight: 700; letter-spacing: .28em; white-space: pre-wrap; overflow-wrap: anywhere; color: #fff }
  #fan-art .fa-show { display: flex; align-items: center; gap: 8px; width: 100%; max-width: 520px; margin: 12px auto 0;
    padding: 10px 12px; background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px; color: #ddd; font: inherit;
    font-size: .95em; text-align: left; cursor: pointer }
  #fan-art .fa-show::before { content: '\25B8'; color: #888 }
  #fan-art .fa-show[aria-expanded="true"]::before { content: '\25BE' }
  #fan-art .fa-show:hover:not(:disabled) { background: #222; color: #fff }
  #fan-art .fa-show:disabled { cursor: default; opacity: .55 }
  #fan-art .fa-show small { margin-left: auto; color: #888; font-size: .85em }
  #fan-art .fa-board { position: relative; width: 100%; max-width: 520px; aspect-ratio: 1; margin: 12px auto 0;
    background: #fff; border-radius: 6px; overflow: hidden; user-select: none; -webkit-user-select: none }
  #fan-art .fa-board[data-drawing="true"] { cursor: crosshair; touch-action: none; box-shadow: 0 0 0 2px #3a7abf }
  #fan-art .fa-board canvas { display: block; width: 100%; height: 100% }
  #fan-art .fa-full { position: absolute; left: 8px; right: 8px; bottom: 8px; margin: 0; padding: 6px 8px; border-radius: 6px;
    background: rgba(0, 0, 0, .75); color: #fff; font-size: .85em; text-align: center }
  #fan-art .fa-tools { max-width: 520px; margin: 10px auto 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px }
  #fan-art .fa-palette { display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px }
  #fan-art .fa-swatch { aspect-ratio: 1; min-height: 32px; border: 2px solid #444; border-radius: 6px; cursor: pointer; padding: 0 }
  #fan-art .fa-swatch[aria-pressed="true"] { border-color: #fff; box-shadow: 0 0 0 2px #3a7abf }
  /* One row under the palette, so Undo and Clear show with the canvas: the brush sizes narrow to fit. */
  #fan-art .fa-tool-row { display: flex; gap: 6px; align-items: stretch }
  #fan-art .fa-tool { min-width: 44px; min-height: 44px; padding: 6px 8px; background: #222; border: 1px solid #444;
    border-radius: 6px; color: #ddd; font: inherit; font-size: .9em; cursor: pointer; display: grid; place-items: center }
  #fan-art .fa-tool:hover:not(:disabled) { background: #2a2a2a; color: #fff }
  #fan-art .fa-tool:disabled { opacity: .45; cursor: default }
  #fan-art .fa-tool[aria-pressed="true"] { border-color: #3a7abf; background: #1d2a3a; color: #fff }
  #fan-art .fa-tool .fa-dot { display: block; border-radius: 50%; background: currentColor }
  #fan-art .fa-shapes { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px }
  #fan-art .fa-shapes .fa-tool { min-width: 0; padding: 5px 3px; gap: 3px; min-height: 46px; text-align: center }
  #fan-art .fa-icon { display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 20px;
    font-family: "Segoe UI Symbol", sans-serif; font-size: 23px; line-height: 1; color: #eee }
  #fan-art .fa-icon-label { font-size: .85em; line-height: 1.1 }
  #fan-art .fa-icon-line::before { content: ''; width: 23px; height: 2px; background: currentColor; border-radius: 2px;
    transform: rotate(-45deg) }
  #fan-art .fa-icon-box::before, #fan-art .fa-icon-oval::before { content: ''; width: 19px; height: 14px;
    box-sizing: border-box; border: 2px solid currentColor; border-radius: 1px }
  #fan-art .fa-icon-oval::before { border-radius: 50% }
  #fan-art .fa-icon-filled::before { background: currentColor }
  #fan-art .fa-icon-eraser::before { content: ''; width: 17px; height: 11px; border: 2px solid currentColor;
    box-sizing: border-box; border-radius: 2px; transform: rotate(-40deg);
    background: linear-gradient(90deg, transparent 0 52%, currentColor 52% 100%) }
  #fan-art .fa-edits :is(.fa-undo, .fa-redo) { display: flex; gap: 4px; align-items: center; justify-content: center }
  #fan-art .fa-board[data-bucket="true"] { cursor: copy }
  @container party-content (max-width: 600px) {
    #fan-art .fa-edits :is(.fa-undo, .fa-redo) .fa-icon-label { display: none }
  }
  #fan-art .fa-sizes { display: flex; gap: 4px; flex: 0 1 auto; min-width: 0 }
  #fan-art .fa-sizes .fa-tool { flex: 0 1 auto; width: 44px; min-width: 30px; padding: 6px 0 }
  #fan-art .fa-eraser, #fan-art .fa-edits { flex: none }
  #fan-art .fa-clear { min-width: 56px }       /* room for "Sure?" too */
  #fan-art .fa-edits { display: flex; gap: 6px; margin-left: auto }
  @container party-content (max-width: 340px) { #fan-art .fa-tool-row { flex-wrap: wrap } }
  #fan-art .fa-clear[data-armed="true"] { border-color: #a96c60; background: #3d2725; color: #ffe1db }
  #fan-art .fa-guess { display: flex; flex-direction: column; gap: 6px; min-width: 0 }
  #fan-art .fa-label { margin: 0 0 6px; color: #bbb; font-size: .9em }
  #fan-art .fa-got { margin: 0; padding: 10px 12px; background: #16261a; border: 2px solid #3cc85a; border-radius: 8px;
    font-weight: 800 }
  #fan-art .fa-input { width: 100%; box-sizing: border-box; padding: 12px; background: #222; border: 1px solid #444;
    border-radius: 8px; color: #fff; font: inherit; font-size: 1em }
  #fan-art .fa-input:focus { outline: none; border-color: #3a7abf }
  #fan-art .fa-results { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr));
    gap: 6px; max-height: min(160px, 23vh); overflow-y: auto; overscroll-behavior: contain; padding: 3px }
  #fan-art .fa-results:empty { display: none }
  #fan-art .fa-result { display: flex; gap: 10px; align-items: center; width: 100%; padding: 6px; background: #1a1a1a;
    border: 2px solid #2a2a2a; border-radius: 8px; color: #fff; font: inherit; text-align: left; cursor: pointer }
  #fan-art .fa-result:hover:not(:disabled) { background: #222; border-color: #3a7abf }
  #fan-art .fa-result:disabled { cursor: default; opacity: .55 }
  #fan-art .fa-result[data-wrong="true"] { border-color: #6a2a2a }
  #fan-art .fa-result img { flex: none; width: 32px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: #000 }
  #fan-art .fa-result div { min-width: 0; line-height: 1.25 }
  #fan-art .fa-result strong { display: block; font-size: .92em; overflow-wrap: break-word }
  #fan-art .fa-result small { display: block; color: #999; font-size: .78em; overflow-wrap: break-word }
  #fan-art .fa-search-hint { margin: 0; color: #888; font-size: .85em; order: -1 }
  #fan-art .fa-feed { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px }
  #fan-art .fa-feed li { display: flex; align-items: flex-start; gap: 8px; padding: 5px 2px;
    border-bottom: 1px solid #292929; color: #ccc; font-size: .9em; min-width: 0 }
  #fan-art .fa-feed li:last-child { border-bottom: 0 }
  #fan-art .fa-feed li .pp-chip { flex: none; max-width: 45%; overflow-wrap: anywhere }
  #fan-art .fa-feed li span:last-child { min-width: 0; overflow-wrap: anywhere }
  #fan-art .fa-feed .fa-right { color: #6fdc86; font-weight: 700 }
  #fan-art .fa-feed .fa-wrong { color: #e66 }
  #fan-art .fa-chat { display: flex; flex-direction: column; gap: 10px; min-width: 0; margin-top: 12px;
    padding: 10px; background: #111; border: 1px solid #333; border-radius: 10px }
  #fan-art .fa-chat[data-entry="true"] { height: min(440px, max(380px, calc(100dvh - 270px))) }
  #fan-art .fa-feed-box { display: flex; flex-direction: column; flex: 1; min-height: 0 }
  #fan-art .fa-feed-heading { display: flex; justify-content: space-between; align-items: center; gap: 8px }
  #fan-art .fa-feed-heading h3 { margin: 0 0 4px }
  #fan-art .fa-log-toggle { display: none; border: 0; background: transparent; color: #9ccdf7; font: inherit;
    font-size: .8em; cursor: pointer; min-height: 30px; padding: 3px 6px }
  #fan-art .fa-latest { display: none }
  @media (max-width: 699px), (max-height: 500px) {
    #fan-art .fa-chat[data-artist="true"] .fa-log-toggle { display: block }
    #fan-art .fa-chat[data-artist="true"][data-expanded="false"] .fa-feed-window { display: none }
    #fan-art .fa-chat[data-artist="true"][data-expanded="false"] .fa-latest { display: grid }
    #fan-art .fa-chat[data-artist="true"] { padding: 6px 9px }
    #fan-art .fa-latest li { padding-block: 3px; font-size: .9em; min-width: 0 }
    #fan-art .fa-latest li span:last-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
  }
  @media (max-height: 730px) {
    #fan-art .fa-latest li:not(:last-child) { display: none }
  }
  #fan-art .fa-feed-window { flex: 1; min-height: 90px; overflow-y: auto; overscroll-behavior: contain; padding: 4px }
  #fan-art .fa-chat[data-entry="false"] .fa-feed-window { min-height: 24px; max-height: min(220px, 32vh) }
  #fan-art .fa-chat[data-entry="true"] .fa-guess { flex: none; padding-bottom: 8px; border-bottom: 1px solid #333 }
  #fan-art .fa-feed-empty { color: #888; font-size: .9em }
  #fan-art .fa-answer { display: flex; gap: 12px; align-items: flex-start; margin: 12px 0 0; padding: 10px 12px;
    background: #111; border: 2px solid #ffc428; border-radius: 10px; line-height: 1.45 }
  #fan-art .fa-answer img { flex: none; width: 72px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 5px;
    background: #000; cursor: zoom-in }
  #fan-art .fa-answer div { min-width: 0 }
  #fan-art .fa-answer strong { display: block; color: #fff; font-size: 1.1em; overflow-wrap: break-word }
  #fan-art .fa-answer small { display: block; color: #aaa; overflow-wrap: break-word }
  #fan-art .fa-answer p { margin: 6px 0 0 }
  @media (min-width: 761px) {
    #question-box.party-active:has(#fan-art:not([hidden]) .fa-workspace:is([data-layout="artist"], [data-layout="viewer-open"], [data-layout="review-open"])) { max-width: 1160px }
  }
  #fan-art .fa-workspace[data-layout="viewer-closed"] .fa-show { max-width: none }
  @container party-content (min-width: 720px) {
    #fan-art .fa-workspace:is([data-layout="artist"], [data-layout="viewer-open"], [data-layout="review-open"]) {
      display: grid; gap: 12px; align-items: start; margin-top: 12px;
      grid-template-columns: minmax(0, 45%) minmax(0, 1fr); grid-template-rows: auto 1fr;
      grid-template-areas: "drawing target" "drawing chat" }
    #fan-art .fa-workspace[data-layout="artist"] { grid-template-rows: auto auto 1fr;
      grid-template-areas: "drawing target" "drawing tools" "drawing chat" }
    #fan-art .fa-workspace .fa-target, #fan-art .fa-workspace .fa-hint { grid-area: target }
    #fan-art .fa-workspace .fa-drawing-area { grid-area: drawing; min-width: 0 }
    #fan-art .fa-workspace .fa-tools { grid-area: tools; min-width: 0 }
    #fan-art .fa-workspace .fa-chat { grid-area: chat; min-width: 0 }
    #fan-art .fa-workspace:is([data-layout="artist"], [data-layout="viewer-open"], [data-layout="review-open"]) :is(.fa-target, .fa-hint, .fa-show, .fa-tools, .fa-chat) { margin: 0 }
    #fan-art .fa-workspace .fa-board { max-width: min(100%, 520px, max(220px, calc(100dvh - 265px))); margin-inline: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-board { max-width: min(100%, 520px, max(220px, calc(100dvh - 260px)));
      margin-top: 0 }
    #fan-art .fa-tools { max-width: 420px }
    #fan-art .fa-palette { grid-template-columns: repeat(7, minmax(0, 40px)) }
    #fan-art .fa-tool-row { flex-wrap: wrap }
  }
  @container party-content (min-width: 500px) and (width < 720px) {
    #fan-art .fa-workspace:is([data-layout="viewer-open"], [data-layout="review-open"]) { display: grid;
      grid-template-columns: minmax(0, 36%) minmax(0, 1fr); grid-template-areas: "drawing target" "drawing chat";
      grid-template-rows: auto 1fr; gap: 10px; align-items: start; margin-top: 12px }
    #fan-art .fa-workspace:is([data-layout="viewer-open"], [data-layout="review-open"]) .fa-drawing-area { grid-area: drawing; min-width: 0 }
    #fan-art .fa-workspace:is([data-layout="viewer-open"], [data-layout="review-open"]) .fa-hint { grid-area: target; margin: 0 }
    #fan-art .fa-workspace:is([data-layout="viewer-open"], [data-layout="review-open"]) .fa-chat { grid-area: chat; margin: 0 }
    #fan-art .fa-workspace:is([data-layout="viewer-open"], [data-layout="review-open"]) .fa-show { margin: 0 }
    #fan-art .fa-chat[data-entry="true"] { height: 380px }
    #fan-art .fa-results { max-height: min(112px, 23vh) }
    #fan-art .fa-workspace[data-layout="artist"] { display: grid; gap: 10px; align-items: start; margin-top: 12px;
      grid-template-columns: minmax(0, 1fr) minmax(0, 180px); grid-template-areas: "target target" "drawing tools" "chat chat" }
    #fan-art .fa-workspace[data-layout="artist"] .fa-target { grid-area: target; margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-drawing-area { grid-area: drawing; min-width: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-tools { grid-area: tools; min-width: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-chat { grid-area: chat; margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-board { margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-tools { margin: 0 }
    #fan-art .fa-workspace[data-layout="artist"] .fa-palette { grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 4px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-shapes { gap: 4px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-tool-row { flex-wrap: wrap; gap: 4px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-sizes .fa-tool { width: 36px }
    #fan-art .fa-workspace[data-layout="artist"] .fa-edits { margin: 0 }
  }
  /* An optional artist workspace. The normal page and its side panels are available on exit. */
  html:has(#fan-art[data-focus="true"]:not([hidden])) { overflow: hidden }
  #fan-art .fa-focus-header { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 8px;
    border: 1px solid #2a2a2a; background: #1a1a1a; border-radius: 8px; padding: 7px 10px; flex: none }
  #fan-art .fa-focus-prompt { flex: 1; min-width: 0; overflow-wrap: anywhere; line-height: 1.25 }
  #fan-art .fa-focus-prompt strong { display: block }
  #fan-art .fa-focus-prompt small { display: block; color: #aaa; font-size: .85em }
  #fan-art .fa-focus-timer { flex: none; min-width: 42px; text-align: center; font-size: 1.5em; font-weight: 800;
    padding: 6px 10px; background: #121221; border: 1px solid #424258; border-radius: 10px }
  #fan-art .fa-focus-timer[data-warning="true"] { color: #ff9c90 }
  #fan-art .fa-focus-actions { display: flex; justify-content: end; align-items: center; gap: 5px }
  #fan-art .fa-focus-rules { min-width: 36px; min-height: 38px }
  #fan-art .fa-focus-exit { min-height: 38px; flex: none }
  #fan-art[data-focus="true"]:not([hidden]) { position: fixed; inset: 0; z-index: 10000; width: auto; height: auto;
    max-width: none; box-sizing: border-box; padding: 12px; margin: 0; background: #131313; border: 0;
    overflow: auto; font-size: 14px }
  #fan-art[data-focus="true"] .pp-head { display: flex; flex-direction: column; box-sizing: border-box;
    height: 100%; margin: 0; padding: 0; gap: 10px; background: transparent; border: 0 }
  #fan-art[data-focus="true"] :is(.pp-header, .pp-info, .fa-target, .pp-action-status) { display: none !important }
  #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] { display: grid; flex: 1; min-height: 0;
    width: 100%; max-width: 1100px; margin: 0 auto; grid-template-columns: minmax(0, 1fr) minmax(300px, 380px);
    grid-template-rows: auto minmax(0, 1fr); grid-template-areas: "drawing tools" "drawing chat"; align-items: stretch;
    gap: 10px 14px }
  #fan-art[data-focus="true"] .fa-drawing-area { grid-area: drawing; min-width: 0; min-height: 0; container-type: size;
    display: grid; place-items: center }
  #fan-art[data-focus="true"] .fa-board { width: min(100cqw, 100cqh); max-width: none !important; margin: 0 !important }
  #fan-art[data-focus="true"] .fa-tools { grid-area: tools; min-width: 0; width: 100%; max-width: none; margin: 0;
    align-self: start; gap: 5px }
  #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] .fa-palette { grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 5px }
  #fan-art[data-focus="true"] .fa-swatch { aspect-ratio: auto; min-height: 0; height: 42px }
  #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] .fa-shapes { gap: 5px }
  #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] .fa-tool-row { flex-wrap: nowrap; gap: 5px }
  #fan-art[data-focus="true"] .fa-sizes .fa-tool { width: 36px }
  #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] .fa-edits { margin-left: auto; gap: 4px }
  #fan-art[data-focus="true"] .fa-chat { grid-area: chat; min-height: 0; margin: 0; align-self: start }
  #fan-art[data-focus="true"] .fa-chat[data-expanded="true"] { align-self: stretch }
  #fan-art[data-focus="true"] .fa-feed-window { max-height: none }
  @media (max-width: 699px) {
    #fan-art[data-focus="true"] { padding: 8px }
    #fan-art[data-focus="true"] .pp-head { gap: 8px }
    #fan-art[data-focus="true"] .fa-focus-header { gap: 5px; padding: 5px 7px }
    #fan-art[data-focus="true"] .fa-focus-timer { font-size: 1.3em; min-width: 32px; padding: 5px 7px }
    #fan-art[data-focus="true"] .fa-focus-exit { font-size: .8em; padding-inline: 6px }
    #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] { grid-template-columns: minmax(0, 1fr);
      grid-template-rows: minmax(160px, 1fr) auto auto; grid-template-areas: "drawing" "tools" "chat"; gap: 6px }
    #fan-art[data-focus="true"] .fa-tools { gap: 4px }
    #fan-art[data-focus="true"] .fa-palette { gap: 4px }
    #fan-art[data-focus="true"] .fa-swatch { height: 36px }
    #fan-art[data-focus="true"] .fa-tool { min-height: 42px }
    #fan-art[data-focus="true"] .fa-shapes .fa-tool { min-height: 46px }
    #fan-art[data-focus="true"] .fa-edits :is(.fa-undo, .fa-redo) .fa-icon-label { display: none }
    #fan-art[data-focus="true"] .fa-chat[data-expanded="true"] .fa-feed-window { max-height: 140px }
  }
  @media (min-width: 700px) and (max-height: 500px) {
    #fan-art[data-focus="true"] { padding: 8px }
    #fan-art[data-focus="true"] .pp-head { gap: 6px }
    #fan-art[data-focus="true"] .fa-workspace[data-layout="artist"] { grid-template-columns: minmax(0, 1fr) minmax(280px, 370px);
      grid-template-rows: auto minmax(0, 1fr); gap: 6px 10px }
    #fan-art[data-focus="true"] .fa-swatch { height: 30px }
    #fan-art[data-focus="true"] .fa-chat[data-expanded="true"] .fa-feed-window { max-height: 85px }
  }
</style>
<section id="fan-art" class="party-panel" hidden aria-label="Fan Art">
  <div class="pp-head">
    <header class="pp-header">
      <div><div class="pp-mode">Fan Art</div><h2 class="pp-title"></h2></div>
      <button type="button" class="fa-tool fa-focus-open" hidden>Focus drawing</button>
    </header>
    <p class="pp-info" role="status"></p>
    <p class="pp-action-status" role="status" hidden></p>
    <div class="fa-focus-header" hidden>
      <div class="fa-focus-prompt"><strong></strong><small></small></div>
      <span class="fa-focus-timer" aria-label="Time remaining"></span>
      <div class="fa-focus-actions">
        <button type="button" class="fa-tool fa-focus-rules" title="Rules" aria-label="Rules">?</button>
        <button type="button" class="fa-tool fa-focus-exit">Exit focus</button>
      </div>
    </div>
    <div class="fa-answer" hidden></div>
    <div class="fa-offers" hidden></div>
    <div class="fa-workspace">
      <div class="fa-target" hidden></div>
      <p class="fa-hint" hidden aria-live="polite"></p>
      <div class="fa-drawing-area" hidden>
        <button type="button" class="fa-show" aria-expanded="false" hidden><span>Show the drawing</span><small>It’s on the screen</small></button>
        <div class="fa-board" hidden><canvas aria-label="The drawing"></canvas><p class="fa-full" hidden>The canvas is full. Undo or clear to keep drawing.</p></div>
      </div>
      <div class="fa-tools" hidden>
        <div class="fa-palette" role="group" aria-label="Colours"></div>
        <div class="fa-shapes" role="group" aria-label="Drawing tool">
          <button type="button" class="fa-tool" data-tool="brush" aria-pressed="true" title="Brush"><span class="fa-icon" aria-hidden="true">&#9998;</span><span class="fa-icon-label">Brush</span></button>
          <button type="button" class="fa-tool" data-tool="line" aria-pressed="false" title="Line"><span class="fa-icon fa-icon-line" aria-hidden="true"></span><span class="fa-icon-label">Line</span></button>
          <!-- Lucide paint-bucket (0.562.0), https://lucide.dev/icons/paint-bucket
          ISC License
          Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2023 as part of Feather (MIT). All other copyright (c) for Lucide are held by Lucide Contributors 2025.
          Permission to use, copy, modify, and/or distribute this software for any
          purpose with or without fee is hereby granted, provided that the above
          copyright notice and this permission notice appear in all copies.
          THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
          WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
          MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
          ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
          WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
          ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
          OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE. -->
          <button type="button" class="fa-tool" data-tool="bucket" aria-pressed="false" title="Paint bucket" aria-label="Paint bucket">
            <svg class="fa-icon" aria-hidden="true" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"
              fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M11 7 6 2" />
              <path d="M18.992 12H2.041" />
              <path d="M21.145 18.38A3.34 3.34 0 0 1 20 16.5a3.3 3.3 0 0 1-1.145 1.88c-.575.46-.855 1.02-.855 1.595A2 2 0 0 0 20 22a2 2 0 0 0 2-2.025c0-.58-.285-1.13-.855-1.595" />
              <path d="m8.5 4.5 2.148-2.148a1.205 1.205 0 0 1 1.704 0l7.296 7.296a1.205 1.205 0 0 1 0 1.704l-7.592 7.592a3.615 3.615 0 0 1-5.112 0l-3.888-3.888a3.615 3.615 0 0 1 0-5.112L5.67 7.33" />
            </svg><span class="fa-icon-label">Bucket</span>
          </button>
          <button type="button" class="fa-tool fa-eraser" aria-pressed="false" title="Eraser"><span class="fa-icon fa-icon-eraser" aria-hidden="true"></span><span class="fa-icon-label">Eraser</span></button>
          <button type="button" class="fa-tool" data-tool="rectangle" aria-label="Outline rectangle" aria-pressed="false" title="Outline rectangle"><span class="fa-icon fa-icon-box" aria-hidden="true"></span><span class="fa-icon-label">Box</span></button>
          <button type="button" class="fa-tool" data-tool="rectangle-filled" aria-label="Filled rectangle" aria-pressed="false" title="Filled rectangle"><span class="fa-icon fa-icon-box fa-icon-filled" aria-hidden="true"></span><span class="fa-icon-label">Filled box</span></button>
          <button type="button" class="fa-tool" data-tool="ellipse" aria-label="Outline oval" aria-pressed="false" title="Outline oval"><span class="fa-icon fa-icon-oval" aria-hidden="true"></span><span class="fa-icon-label">Oval</span></button>
          <button type="button" class="fa-tool" data-tool="ellipse-filled" aria-label="Filled oval" aria-pressed="false" title="Filled oval"><span class="fa-icon fa-icon-oval fa-icon-filled" aria-hidden="true"></span><span class="fa-icon-label">Filled oval</span></button>
        </div>
        <div class="fa-tool-row">
          <div class="fa-sizes" role="group" aria-label="Brush size"></div>
          <div class="fa-edits">
            <button type="button" class="fa-tool fa-undo" title="Undo" aria-label="Undo"><span class="fa-icon" aria-hidden="true">&#8630;</span><span class="fa-icon-label">Undo</span></button>
            <button type="button" class="fa-tool fa-redo" title="Redo" aria-label="Redo"><span class="fa-icon" aria-hidden="true">&#8631;</span><span class="fa-icon-label">Redo</span></button>
            <button type="button" class="fa-tool fa-clear">Clear</button>
          </div>
        </div>
      </div>
      <section class="fa-chat" hidden aria-label="Guess log and entry">
        <div class="fa-guess" hidden>
          <p class="fa-label"></p>
          <p class="fa-got" hidden></p>
          <input class="fa-input fa-search" type="search" maxlength="80" placeholder="Search for an anime…"
                 aria-label="Search for an anime" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="search">
          <div class="fa-results"></div>
          <p class="fa-search-hint" hidden></p>
        </div>
        <div class="fa-feed-box">
          <div class="fa-feed-heading"><h3>Guess log</h3><button type="button" class="fa-log-toggle" aria-expanded="false" aria-controls="fa-full-log">Expand</button></div>
          <div class="fa-feed-window" id="fa-full-log"><p class="fa-feed-empty">No guesses yet.</p>
            <ul class="fa-feed" role="log" aria-label="Guesses"></ul></div>
          <ul class="fa-feed fa-latest" aria-label="Latest guesses"></ul>
        </div>
      </section>
    </div>
  </div>
  <div class="pp-rules" hidden>
    <h4>How to play</h4>
    <ol class="fa-rules"></ol>
    <h4>Scoring</h4>
    <ul class="fa-scoring"></ul>
  </div>
  <section class="pp-shelf pp-scores" hidden><h3>Standings</h3><ul class="pp-ranks"></ul></section>
</section>
<script>
(() => {
  const PALETTE = __PALETTE__, SIZES = __SIZES__, ERASER = __ERASER__, FILL_SIZE = __FILL_SIZE__, BUCKET_SIZE = __BUCKET_SIZE__;
  const CANVAS = __CANVAS__, MOST_INK = __MOST_INK__, MOST_OPS = __MOST_OPS__, MOST_POINTS = __MOST_POINTS__;
  const STEP = 3;                 // canvas units a point has to move before it's kept
  const SIMPLIFY = 1.5;           // how far the finished line may stray from the points dropped (units)
  const POLL_BATCH = 3000;        // ms between batches of strokes on HTTP polling
  const STROKE_MOST = 1.5, CATCH_UP = 4;      // strokes from others draw in like on the TV
  const GUESS_GAP = 1100;         // ms between guesses (the server allows one a second)

  const panel = document.getElementById('fan-art');
  const { chip, setText } = Party;
  const workspace = panel.querySelector('.fa-workspace');
  const drawingArea = panel.querySelector('.fa-drawing-area');
  const target = panel.querySelector('.fa-target');
  const offersBox = panel.querySelector('.fa-offers');
  const hintBox = panel.querySelector('.fa-hint');
  const showButton = panel.querySelector('.fa-show');
  const board = panel.querySelector('.fa-board');
  const canvas = board.querySelector('canvas');
  const fullNote = board.querySelector('.fa-full');
  const tools = panel.querySelector('.fa-tools');
  const paletteBox = panel.querySelector('.fa-palette');
  const shapeButtons = panel.querySelectorAll('.fa-shapes [data-tool]');
  const sizesBox = panel.querySelector('.fa-sizes');
  const eraserButton = panel.querySelector('.fa-eraser');
  const undoButton = panel.querySelector('.fa-undo');
  const redoButton = panel.querySelector('.fa-redo');
  const focusHeader = panel.querySelector('.fa-focus-header');
  const focusOpen = panel.querySelector('.fa-focus-open');
  const focusExit = panel.querySelector('.fa-focus-exit');
  const focusTimer = panel.querySelector('.fa-focus-timer');
  const focusPrompt = panel.querySelector('.fa-focus-prompt');
  const clearButton = panel.querySelector('.fa-clear');
  const guessBox = panel.querySelector('.fa-guess');
  const gotBox = panel.querySelector('.fa-got');
  const search = panel.querySelector('.fa-search');
  const resultsBox = panel.querySelector('.fa-results');
  const searchHint = panel.querySelector('.fa-search-hint');
  const feedBox = panel.querySelector('.fa-feed');
  const chat = panel.querySelector('.fa-chat');
  const feedWindow = panel.querySelector('.fa-feed-window');
  const feedEmpty = panel.querySelector('.fa-feed-empty');
  const latestFeed = panel.querySelector('.fa-latest');
  const logToggle = panel.querySelector('.fa-log-toggle');
  const answerBox = panel.querySelector('.fa-answer');
  let view = null;
  let turnKey = '';

  const bold = text => Object.assign(document.createElement('strong'), { textContent: text });
  const pointsText = points => points + (points === 1 ? ' point' : ' points');
  const ordinal = n => n + (n === 1 ? 'st' : n === 2 ? 'nd' : n === 3 ? 'rd' : 'th');

  // ── the drawing: strokes are [colour, size, tenths, x, y, dx, dy, ...] on a 0-1000 square ──
  let strokes = [];           // the drawing for inkKey, as far as this phone knows it
  let redoStrokes = [];         // undone strokes on the artist's page, most recently undone last
  let inkKey = '';            // game/turn the strokes belong to
  let drawnHere = false;      // this page drew some of it (the artist): the server's copy can't add anything
  let inkSize = 0;
  let shown = 0;              // strokes painted on the page underneath (the rest are drawing in)
  let animStart = null;
  let animating = false;
  let catchUp = true;         // the next strokes from the server paint at once: the drawing just opened, a new
                              // turn began, or the page reconnected (then the ones after draw in)
  let showDrawing = false;    // everyone but the artist sees the drawing on the TV, unless they open it here
  try { showDrawing = localStorage.getItem('fa_show_drawing') === '1'; } catch (error) { /* private browsing */ }
  let watched = { key: '', on: false };     // what the server has for this page: game/connection, open or not
  const page = document.createElement('canvas');      // the strokes that have drawn in, ready to copy
  const pageContext = page.getContext('2d');
  const context = canvas.getContext('2d');

  const pointsOf = stroke => {
    const points = [[stroke[3], stroke[4]]];
    for (let i = 5; i + 1 < stroke.length; i += 2) {
      const [x, y] = points[points.length - 1];
      points.push([x + stroke[i], y + stroke[i + 1]]);
    }
    return points;
  };
  function paint(ctx, stroke, share = 1) {
    const scale = ctx.canvas.width / CANVAS;
    if (stroke[1] === BUCKET_SIZE) {
      ctx.fillStyle = PALETTE[stroke[0]];
      for (let i = 3; i < stroke.length; i += 4) {
        const [x, y, w, h] = stroke.slice(i, i + 4);
        const left = Math.round(x * scale), top = Math.round(y * scale);
        const right = Math.round((x + w) * scale), bottom = Math.round((y + h) * scale);
        ctx.fillRect(left, top, right - left, bottom - top);
      }
      return;
    }
    let points = pointsOf(stroke);
    points = points.slice(0, Math.max(1, Math.ceil(points.length * share)));
    const filled = stroke[1] === FILL_SIZE;
    ctx.strokeStyle = ctx.fillStyle = PALETTE[stroke[0]];
    ctx.lineWidth = Math.max(1, SIZES[filled ? 0 : stroke[1]] * scale);
    ctx.lineCap = ctx.lineJoin = 'round';
    if (points.length === 1) {
      ctx.beginPath();
      ctx.arc(points[0][0] * scale, points[0][1] * scale, ctx.lineWidth / 2, 0, Math.PI * 2);
      ctx.fill();
      return;
    }
    ctx.beginPath();
    ctx.moveTo(points[0][0] * scale, points[0][1] * scale);
    for (const [x, y] of points.slice(1)) ctx.lineTo(x * scale, y * scale);
    if (filled && share >= 1) {
      ctx.closePath();
      ctx.fill();
    } else ctx.stroke();
  }
  function repaintPage() {
    pageContext.fillStyle = '#fff';
    pageContext.fillRect(0, 0, page.width, page.height);
    for (const stroke of strokes.slice(0, shown)) paint(pageContext, stroke);
  }
  function present() {
    context.drawImage(page, 0, 0);
  }
  function fitCanvas() {
    const box = board.getBoundingClientRect();
    if (!box.width) return;
    const size = Math.round(box.width * Math.min(2, window.devicePixelRatio || 1));
    if (canvas.width === size) return;
    canvas.width = canvas.height = page.width = page.height = size;
    repaintPage();
    present();
    if (current) paint(context, encode(current));
  }
  new ResizeObserver(fitCanvas).observe(board);

  function animate(now) {
    const waiting = strokes.length - shown;
    if (waiting <= 0) { animating = false; animStart = null; present(); return; }
    const stroke = strokes[shown];
    const seconds = view?.phase === 'draw' ? Math.min(stroke[2] / 10, STROKE_MOST) / Math.min(waiting, CATCH_UP) : 0;
    if (animStart === null) animStart = now;
    const share = seconds > 0 ? (now - animStart) / 1000 / seconds : 1;
    if (share >= 1) {
      paint(pageContext, stroke);
      shown += 1;
      animStart = shown < strokes.length ? animStart + seconds * 1000 : null;
      if (seconds === 0) { animate(now); return; }
      present();
    } else {
      present();
      paint(context, stroke, share);
    }
    requestAnimationFrame(animate);
  }
  function drawIn() {
    if (!animating) { animating = true; requestAnimationFrame(animate); }
  }
  function resetInk(key) {
    inkKey = key;
    strokes = [];
    redoStrokes = [];
    cancelLine();
    drawnHere = false;
    inkSize = 0;
    shown = 0;
    animStart = null;
    catchUp = true;
    sendQueue = [];
    clearTimeout(sendTimer);
    sendTimer = null;
    repaintPage();
    present();
  }

  // Strokes from the server: keep that many of ours, then add these.
  socket.on('party_ink', data => {
    if (!data || !Array.isArray(data.strokes) || typeof data.keep !== 'number') return;
    const key = data.game + '/' + data.turn;
    if (key !== inkKey) resetInk(key);
    if (drawnHere) { catchUp = false; return; }     // the artist's own phone already has every stroke
    strokes = strokes.slice(0, data.keep).concat(data.strokes);
    if (Array.isArray(data.redo)) redoStrokes = data.redo.slice();
    inkSize = strokes.reduce((total, stroke) => total + stroke.length, 0);
    if (catchUp || board.hidden) {      // what was drawn before the page had it: all at once
      catchUp = false;
      shown = strokes.length;
      animStart = null;
      repaintPage();
      present();
      renderTools();
      return;
    }
    if (shown > data.keep) {
      shown = data.keep;
      repaintPage();
      present();
    }
    drawIn();
  });

  // ── the artist's pad ──
  let color = 0, size = 1, erasing = false, tool = 'brush';
  function preference(key, fallback) {
    try {
      const value = localStorage.getItem(key);
      return value === null ? fallback : value === '1';
    } catch (error) { return fallback; }
  }
  function remember(key, value) {
    try { localStorage.setItem(key, value ? '1' : '0'); } catch (error) { /* private browsing */ }
  }
  let focusPreference = preference('fa_drawing_focus', null);
  let pointer = null, current = null;
  let sendQueue = [], sendTimer = null;
  const canDraw = () => Boolean(view?.can_draw && socket.connected);
  const polling = () => socket.io?.engine?.transport?.name === 'polling';

  function flush() {
    clearTimeout(sendTimer);
    sendTimer = null;
    if (!view || !sendQueue.length) return;
    const [game, turn] = inkKey.split('/');
    while (sendQueue.length) {
      socket.emit('party_ink', { game, turn: Number(turn), ops: sendQueue.splice(0, MOST_OPS) });
    }
  }
  function queueOp(op) {
    sendQueue.push(op);
    drawnHere = true;
    if (!polling() || sendQueue.length >= MOST_OPS) flush();
    else if (!sendTimer) sendTimer = setTimeout(flush, POLL_BATCH);
  }

  const toUnits = event => {
    const box = canvas.getBoundingClientRect();
    const clamp = value => Math.max(0, Math.min(CANVAS, Math.round(value)));
    return [clamp((event.clientX - box.left) / box.width * CANVAS), clamp((event.clientY - box.top) / box.height * CANVAS)];
  };
  function simplify(points) {        // Ramer-Douglas-Peucker: drop points the line runs near anyway
    if (points.length < 3) return points;
    const keep = new Uint8Array(points.length);
    keep[0] = keep[points.length - 1] = 1;
    const stack = [[0, points.length - 1]];
    while (stack.length) {
      const [first, last] = stack.pop();
      const [ax, ay] = points[first], [bx, by] = points[last];
      const dx = bx - ax, dy = by - ay;
      const lengthSquared = dx * dx + dy * dy;
      let far = -1, distance = SIMPLIFY;
      for (let i = first + 1; i < last; i++) {
        const [px, py] = points[i];
        // For a closed freehand loop the endpoints coincide. Measure from that point
        // so the loop's interior is preserved when simplifying it for the bucket.
        const share = lengthSquared ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / lengthSquared)) : 0;
        const d = Math.hypot(px - (ax + share * dx), py - (ay + share * dy));
        if (d > distance) { distance = d; far = i; }
      }
      if (far > 0) { keep[far] = 1; stack.push([first, far], [far, last]); }
    }
    return points.filter((_, i) => keep[i]);
  }
  function encode(line) {
    const points = line.tool === 'brush' ? simplify(line.points) : line.points;
    const filled = line.filled && new Set(points.map(point => point.join(','))).size >= 3 &&
      points[0][0] === points[points.length - 1][0] && points[0][1] === points[points.length - 1][1];
    const stroke = [line.color, filled ? FILL_SIZE : line.size,
      Math.min(600, Math.round((performance.now() - line.started) / 100)), points[0][0], points[0][1]];
    for (let i = 1; i < points.length; i++) stroke.push(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]);
    return stroke;
  }
  function shapePoints(kind, anchor, end) {
    const [x0, y0] = anchor, [x1, y1] = end;
    if (kind === 'line' || x0 === x1 || y0 === y1) return [anchor, end];
    if (kind === 'rectangle') return [anchor, [x1, y0], end, [x0, y1], anchor];
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const rx = Math.abs(x1 - x0) / 2, ry = Math.abs(y1 - y0) / 2;
    const segments = 48;
    return Array.from({ length: segments + 1 }, (_, i) => {
      const angle = i * Math.PI * 2 / segments;
      return [Math.round(cx + rx * Math.cos(angle)), Math.round(cy + ry * Math.sin(angle))];
    });
  }
  let bucketSurface = null;
  function fillBucket(point) {
    // Resolve the region at one canonical resolution and transmit its geometry. Repeating a flood fill
    // on the TV or on a differently sized browser canvas could leak through a differently rasterized edge.
    if (bucketSurface === null) {
      bucketSurface = document.createElement('canvas');
      bucketSurface.width = bucketSurface.height = CANVAS;
    }
    const ctx = bucketSurface.getContext('2d', { willReadFrequently: true });
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, CANVAS, CANVAS);
    for (const stroke of strokes) paint(ctx, stroke);
    const pixels = ctx.getImageData(0, 0, CANVAS, CANVAS).data;
    const x = Math.min(CANVAS - 1, point[0]), y = Math.min(CANVAS - 1, point[1]);
    const seed = y * CANVAS + x;
    const target = [pixels[seed * 4], pixels[seed * 4 + 1], pixels[seed * 4 + 2]];
    const rgb = parseInt(PALETTE[color].slice(1), 16);
    if (target[0] === (rgb >> 16) && target[1] === ((rgb >> 8) & 255) && target[2] === (rgb & 255)) return;

    const mask = floodMask(pixels, seed, target);
    const rectangles = packMask(mask);
    if (rectangles === null) {
      fullNote.hidden = false;
      return;
    }
    const stroke = [color, BUCKET_SIZE, 0];
    for (const rectangle of rectangles) stroke.push(...rectangle);
    commitStroke(stroke);
  }
  function floodMask(pixels, seed, target) {
    // Scanline flood fill: visit complete horizontal runs, queuing adjacent runs above or below.
    // A modest tolerance includes the light fringe of antialiased edges without crossing solid ink.
    const tolerance = 32;
    const mask = new Uint8Array(CANVAS * CANVAS);
    const matches = i => {
      if (mask[i]) return false;
      const p = i * 4;
      return Math.abs(pixels[p] - target[0]) <= tolerance &&
        Math.abs(pixels[p + 1] - target[1]) <= tolerance &&
        Math.abs(pixels[p + 2] - target[2]) <= tolerance;
    };
    const stack = [seed];
    while (stack.length) {
      const i = stack.pop();
      if (!matches(i)) continue;
      const y = Math.floor(i / CANVAS), row = y * CANVAS;
      let left = i - row, right = left + 1;
      while (left > 0 && matches(row + left - 1)) left--;
      while (right < CANVAS && matches(row + right)) right++;
      mask.fill(1, row + left, row + right);
      for (const nearby of [y - 1, y + 1]) {
        if (nearby < 0 || nearby >= CANVAS) continue;
        const neighbour = nearby * CANVAS;
        let x = left;
        while (x < right) {
          if (!matches(neighbour + x)) { x++; continue; }
          stack.push(neighbour + x);
          do { x++; } while (x < right && matches(neighbour + x));
        }
      }
    }
    return mask;
  }
  function packMask(mask) {
    // Merge equal spans on adjacent rows into a rectangle. A whole-canvas fill is just seven numbers.
    const rectangles = [];
    let active = new Map();
    for (let y = 0; y < CANVAS; y++) {
      const row = y * CANVAS;
      const next = new Map();
      let x = 0;
      while (x < CANVAS) {
        if (!mask[row + x]) { x++; continue; }
        const left = x;
        do { x++; } while (x < CANVAS && mask[row + x]);
        const key = left * (CANVAS + 1) + x;
        let rectangle = active.get(key);
        if (rectangle) rectangle[3]++;
        else {
          rectangle = [left, y, x - left, 1];
          rectangles.push(rectangle);
          if (inkSize + 3 + rectangles.length * 4 > MOST_INK) return null;
        }
        next.set(key, rectangle);
      }
      active = next;
    }
    return rectangles;
  }
  function startLine(point) {
    current = { color: erasing ? ERASER : color, size, tool: erasing ? 'brush' : tool.replace('-filled', ''),
      filled: !erasing && tool.endsWith('-filled'),
      started: performance.now(), anchor: point, points: [point] };
    present();
    paint(context, encode(current));
  }
  function cancelLine() {
    const active = pointer;
    pointer = null;
    current = null;
    if (active !== null && canvas.hasPointerCapture(active)) canvas.releasePointerCapture(active);
    present();
  }
  function endLine() {
    if (!current) return;
    const stroke = encode(current);
    current = null;
    commitStroke(stroke);
  }
  function commitStroke(stroke) {
    if (inkSize + stroke.length > MOST_INK) {       // the server stops at the same point
      fullNote.hidden = false;
      present();
      renderTools();
      return;
    }
    redoStrokes = [];
    strokes.push(stroke);
    inkSize += stroke.length;
    paint(pageContext, stroke);
    shown = strokes.length;
    present();
    queueOp(stroke);
    renderTools();
  }
  function addPoint(point) {
    if (current.tool !== 'brush') {
      current.points = shapePoints(current.tool, current.anchor, point);
      present();
      paint(context, encode(current));
      return;
    }
    const last = current.points[current.points.length - 1];
    if (Math.hypot(point[0] - last[0], point[1] - last[1]) < STEP) return;
    current.points.push(point);
    const scale = canvas.width / CANVAS;
    context.strokeStyle = PALETTE[current.color];
    context.lineWidth = Math.max(1, SIZES[current.size] * scale);
    context.lineCap = context.lineJoin = 'round';
    context.beginPath();
    context.moveTo(last[0] * scale, last[1] * scale);
    context.lineTo(point[0] * scale, point[1] * scale);
    context.stroke();
    if (current.points.length >= MOST_POINTS) {     // a very long line goes up in pieces
      endLine();
      startLine(point);
    }
  }
  canvas.addEventListener('pointerdown', event => {
    if (!canDraw() || pointer !== null || (event.pointerType === 'mouse' && event.button !== 0)) return;
    if (shown < strokes.length) { shown = strokes.length; repaintPage(); }
    event.preventDefault();
    canvas.setPointerCapture(event.pointerId);
    pointer = event.pointerId;
    if (!erasing && tool === 'bucket') fillBucket(toUnits(event));
    else startLine(toUnits(event));
  });
  canvas.addEventListener('pointermove', event => {
    if (event.pointerId !== pointer || !current) return;
    event.preventDefault();
    const events = event.getCoalescedEvents ? event.getCoalescedEvents() : [];
    if (current.tool !== 'brush') addPoint(toUnits(events[events.length - 1] || event));
    else for (const each of events.length ? events : [event]) addPoint(toUnits(each));
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    canvas.addEventListener(name, event => {
      if (event.pointerId !== pointer) return;
      pointer = null;
      if (current && current.tool !== 'brush') {
        if (name !== 'pointerup') { cancelLine(); renderTools(); return; }
        addPoint(toUnits(event));
      } else if (current && name === 'pointerup') {
        addPoint(toUnits(event));
      }
      endLine();
    });
  }
  board.addEventListener('touchmove', event => { if (pointer !== null) event.preventDefault(); }, { passive: false });

  function repaintDrawing() {
    shown = strokes.length;
    repaintPage();
    present();
    renderTools();
  }
  function undo() {
    if (!canDraw()) return;
    if (current) {
      cancelLine();
      renderTools();
      return;
    }
    if (!strokes.length) return;
    const stroke = strokes.pop();
    redoStrokes.push(stroke);
    inkSize -= stroke.length;
    fullNote.hidden = true;
    queueOp('u');
    repaintDrawing();
  }
  function redo() {
    if (!canDraw() || !redoStrokes.length) return;
    cancelLine();
    const stroke = redoStrokes.pop();
    strokes.push(stroke);
    inkSize += stroke.length;
    queueOp('r');
    repaintDrawing();
  }
  undoButton.onclick = undo;
  redoButton.onclick = redo;
  document.addEventListener('keydown', event => {
    if (!view?.can_draw || panel.hidden || document.querySelector('dialog[open]')) return;
    if (event.key === 'Escape' && current) {
      event.preventDefault();
      cancelLine();
      renderTools();
    } else if ((event.ctrlKey || event.metaKey) && !event.altKey &&
               !event.target.matches('input, textarea, [contenteditable]')) {
      if (event.key.toLowerCase() === 'z') {
        event.preventDefault();
        if (event.shiftKey) redo(); else undo();
      } else if (event.key.toLowerCase() === 'y') {
        event.preventDefault();
        redo();
      }
    }
  });
  let clearArmed = null;
  clearButton.onclick = () => {
    if (!canDraw() || !strokes.length) return;
    if (!clearArmed) {          // a second tap clears: there's no undoing it
      clearButton.dataset.armed = 'true';
      setText(clearButton, 'Sure?');       // no wider than Clear: the button stays under the finger
      clearArmed = setTimeout(disarmClear, 2500);
      return;
    }
    disarmClear();
    cancelLine();
    strokes = [];
    redoStrokes = [];
    inkSize = shown = 0;
    fullNote.hidden = true;
    repaintPage();
    present();
    queueOp('c');
    renderTools();
  };
  function disarmClear() {
    clearTimeout(clearArmed);
    clearArmed = null;
    clearButton.dataset.armed = 'false';
    setText(clearButton, 'Clear');
  }

  PALETTE.forEach((hex, index) => {
    const swatch = document.createElement('button');
    swatch.type = 'button';
    swatch.className = 'fa-swatch';
    swatch.style.background = hex;
    const name = ['Black', 'Dark grey', 'Light grey', 'White', 'Peach', 'Brown', 'Red',
      'Orange', 'Yellow', 'Green', 'Teal', 'Blue', 'Purple', 'Pink'][index];
    swatch.setAttribute('aria-label', name);
    swatch.title = name;
    swatch.onclick = () => { cancelLine(); color = index; erasing = false; renderTools(); };
    paletteBox.append(swatch);
  });
  SIZES.forEach((width, index) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'fa-tool';
    button.setAttribute('aria-label', ['Small', 'Medium', 'Large'][index] + ' brush');
    const dot = document.createElement('span');
    dot.className = 'fa-dot';
    dot.style.width = dot.style.height = (6 + index * 7) + 'px';
    button.append(dot);
    button.onclick = () => { cancelLine(); size = index; renderTools(); };
    sizesBox.append(button);
  });
  shapeButtons.forEach(button => {
    button.onclick = () => { cancelLine(); tool = button.dataset.tool; erasing = false; renderTools(); };
  });
  eraserButton.onclick = () => { cancelLine(); erasing = !erasing; renderTools(); };

  function renderTools() {
    const drawing = Boolean(view?.can_draw);
    tools.hidden = !drawing;
    board.dataset.drawing = drawing;
    board.dataset.bucket = String(drawing && !erasing && tool === 'bucket');
    if (!drawing) return;
    // Losing the connection disables every button on the panel: these come back with it.
    paletteBox.querySelectorAll('button').forEach((swatch, index) => {
      swatch.setAttribute('aria-pressed', String(!erasing && index === color));
      swatch.disabled = !socket.connected;
    });
    sizesBox.querySelectorAll('button').forEach((button, index) => {
      button.setAttribute('aria-pressed', String(index === size));
      button.style.color = '#ddd';  // keep the brush widths visible even when the selected colour is black
      button.disabled = !socket.connected;
    });
    shapeButtons.forEach(button => {
      button.setAttribute('aria-pressed', String(!erasing && button.dataset.tool === tool));
      button.disabled = !socket.connected;
    });
    eraserButton.setAttribute('aria-pressed', String(erasing));
    eraserButton.disabled = !socket.connected;
    undoButton.disabled = !socket.connected || !strokes.length;
    redoButton.disabled = !socket.connected || !redoStrokes.length;
    clearButton.disabled = !socket.connected || !strokes.length;
  }

  // Strokes still waiting for a batch go up before time runs out.
  setInterval(() => {
    if (sendQueue.length && view?.can_draw && (Party.secondsLeft() ?? 99) <= 4) flush();
  }, 500);
  socket.on('disconnect', () => {
    if (!view?.can_draw) return;
    cancelLine();
    // Exiting the full-screen workspace and reading the local rules don't need a connection.
    focusOpen.disabled = focusExit.disabled = panel.querySelector('.fa-focus-rules').disabled = false;
    logToggle.disabled = false;
    updateFocusClock();
  });
  socket.on('connect', () => {
    catchUp = true;
    if (sendQueue.length && view?.can_draw) flush();
  });

  // ── the drawing on this page: open or closed, and the server told, so a closed page gets no strokes ──
  function syncWatch() {
    if (!view?.game || !socket.connected) return;
    const key = view.game + '/' + socket.id;
    const on = key === watched.key && watched.on;
    if (on !== showDrawing) socket.emit('party_ink_watch', { game: view.game, on: showDrawing });
    watched = { key, on: showDrawing };
  }
  showButton.onclick = () => {
    showDrawing = !showDrawing;
    try { localStorage.setItem('fa_show_drawing', showDrawing ? '1' : '0'); } catch (error) { /* not kept */ }
    if (showDrawing) catchUp = true;
    if (view) renderBoard(false);
  };

  // ── searching: a guess ──
  let lastGuess = -Infinity;
  const animeSearch = Party.animeSearch(search, resultsBox, { mode: 'fan_art',
    allowed: () => Boolean(view?.can_guess), render: renderResults });

  function choose(result) {
    const now = performance.now();
    if (!view?.can_guess || now - lastGuess < GUESS_GAP) return;
    lastGuess = now;
    setTimeout(renderResults, GUESS_GAP);
    Party.send({ card: result.id });
    animeSearch.clear();            // a clean box, ready for the next guess
    Party.focusTyping();
  }
  function renderResults() {
    const follow = feedAtLatest();
    const guessing = Boolean(view?.can_guess);
    const wrong = new Set((view?.feed || []).filter(entry => entry.title && entry.name === playerName)
      .map(entry => entry.title));
    const waiting = performance.now() - lastGuess < GUESS_GAP;
    resultsBox.replaceChildren(...animeSearch.results.map(result => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'fa-result';
      button.dataset.resultId = result.id;
      const text = document.createElement('div');
      const details = [result.year || '', result.kind || ''].filter(Boolean).join(' · ');
      text.append(bold(result.title), Object.assign(document.createElement('small'), {
        textContent: [result.alt, details].filter(Boolean).join(' · ') }));
      // Only guessers search, and covers help them tell anime apart.
      button.append(Object.assign(document.createElement('img'), { src: result.cover, alt: '', loading: 'lazy' }), text);
      button.dataset.wrong = wrong.has(result.title);
      button.disabled = !socket.connected || !guessing || waiting;
      button.onclick = () => choose(result);
      return button;
    }));
    const query = search.value.trim();
    searchHint.hidden = !(animeSearch.pending || (query.length >= 2 && animeSearch.resultsFor === query && !animeSearch.results.length));
    setText(searchHint, animeSearch.pending ? 'Searching…' : 'Nothing found. Try another spelling, or its English or Japanese title.');
    animeSearch.mark();
    if (follow) feedWindow.scrollTop = feedWindow.scrollHeight;
  }

  // ── rendering ──
  function renderPick() {
    const picking = Boolean(view.can_pick);
    offersBox.hidden = !picking;
    Party.reroll(offersBox, 'Three new anime. These three won’t come back.');
    if (!picking) return;
    const key = JSON.stringify([view.turn, view.role_revision, view.offers]);
    if (offersBox.dataset.key !== key) {
      offersBox.dataset.key = key;
      offersBox.replaceChildren(...view.offers.map((offer, index) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'fa-offer';
        button.append(offer.title);
        if (offer.alt) button.append(Object.assign(document.createElement('small'), { textContent: offer.alt }));
        button.onclick = () => { if (view.can_pick) Party.send({ choice: String(index) }); };
        return button;
      }));
    }
    offersBox.querySelectorAll('button').forEach(button => { button.disabled = !socket.connected; });
  }

  function updateFocusClock() {
    if (panel.dataset.focus !== 'true' || panel.hidden || !view?.can_draw) return;
    if (!socket.connected) { setText(focusTimer, 'Offline'); focusTimer.dataset.warning = 'false'; return; }
    const time = Party.secondsLeft();
    setText(focusTimer, view.paused ? 'Paused' : time === null ? '—' : String(time));
    focusTimer.dataset.warning = String(!view.paused && time !== null && time <= 5);
  }

  function renderFocus() {
    const drawing = Boolean(view?.can_draw);
    // Small and short screens start in the drawing workspace, unless the artist chose otherwise.
    const autoFocus = window.matchMedia('(max-width: 760px), (max-height: 500px)').matches;
    const active = drawing && (focusPreference ?? autoFocus);
    panel.dataset.focus = String(active);
    focusOpen.hidden = !drawing || active;
    focusHeader.hidden = !active;
    focusOpen.disabled = focusExit.disabled = panel.querySelector('.fa-focus-rules').disabled = false;
    if (active && view.target) {
      setText(focusPrompt.querySelector('strong'), 'Draw: ' + view.target.title);
      const alt = view.target.alt && view.target.alt.toLowerCase() !== view.target.title.toLowerCase() ? view.target.alt + ' · ' : '';
      setText(focusPrompt.querySelector('small'), alt + view.right + '/' + view.guessing + ' got it');
      updateFocusClock();
    }
  }
  function chooseFocus(value) {
    cancelLine();
    focusPreference = value;
    remember('fa_drawing_focus', value);
    renderFocus();
    fitCanvas();
  }
  focusOpen.onclick = () => chooseFocus(true);
  focusExit.onclick = () => chooseFocus(false);
  panel.querySelector('.fa-focus-rules').onclick = () => panel.querySelector('.pp-rules-btn')?.click();
  setInterval(updateFocusClock, 200);
  window.addEventListener('resize', () => {
    if (view?.can_draw && !panel.hidden) renderFocus();
  });

  function renderTarget() {
    const shown = view.target;
    target.hidden = !shown;
    if (!shown) return;
    const key = JSON.stringify(shown);
    if (target.dataset.key === key) return;
    target.dataset.key = key;
    target.replaceChildren('Draw: ' + shown.title);
    if (shown.alt) target.append(Object.assign(document.createElement('small'), { textContent: shown.alt }));
    target.append(Object.assign(document.createElement('em'), { textContent: 'No writing the title! Draw the story, a character, or the words in the title.' }));
  }

  function renderGuess() {
    const got = view.own_place !== null && view.phase === 'draw';
    guessBox.hidden = !(view.can_guess || got);
    chat.dataset.entry = String(!guessBox.hidden);
    if (guessBox.hidden) return;
    gotBox.hidden = !got;
    if (got) setText(gotBox, 'You got it! ' + ordinal(view.own_place) + '. Your points show at the answer.');
    const label = panel.querySelector('.fa-label');
    label.hidden = !view.can_guess;
    setText(label, 'Any season of the right anime counts.');
    search.hidden = resultsBox.hidden = got;
    search.disabled = !socket.connected || !view.can_guess;
    renderResults();
  }

  function feedAtLatest() {
    return feedWindow.scrollHeight - feedWindow.scrollTop - feedWindow.clientHeight <= 24;
  }

  logToggle.onclick = () => {
    const expanded = chat.dataset.expanded !== 'true';
    chat.dataset.expanded = String(expanded);
    logToggle.setAttribute('aria-expanded', String(expanded));
    setText(logToggle, expanded ? 'Collapse' : 'Expand');
    if (expanded) feedWindow.scrollTop = feedWindow.scrollHeight;
  };

  function renderFeed() {
    const shownFeed = ['draw', 'result'].includes(view.phase);
    const round = view.game + '/' + view.turn;
    const follow = chat.hidden || feedBox.dataset.round !== round || feedAtLatest();
    chat.hidden = !shownFeed;
    chat.dataset.artist = String(Boolean(view.can_draw));
    logToggle.disabled = false;
    if (chat.dataset.round !== round) {
      chat.dataset.round = round;
      chat.dataset.expanded = 'false';
      logToggle.setAttribute('aria-expanded', 'false');
      setText(logToggle, 'Expand');
    }
    if (!shownFeed) return;
    feedEmpty.hidden = Boolean(view.feed.length);
    feedBox.hidden = !view.feed.length;
    const key = JSON.stringify([round, view.feed, view.colors]);
    if (feedBox.dataset.key === key) return;
    feedBox.dataset.key = key;
    feedBox.dataset.round = round;
    const entries = view.feed.map(entry => {
      const li = document.createElement('li');
      const text = document.createElement('span');
      if (entry.place) {
        text.className = 'fa-right';
        text.textContent = '✓ Got it · ' + ordinal(entry.place);
      } else {
        const mark = Object.assign(document.createElement('span'), { className: 'fa-wrong', textContent: '✗ ' });
        text.append(mark, entry.title);
      }
      li.append(chip(entry.name), text);
      return li;
    });
    feedBox.replaceChildren(...entries);
    latestFeed.replaceChildren(...entries.slice(-2).map(li => li.cloneNode(true)));
    if (!entries.length) latestFeed.append(Object.assign(document.createElement('li'), { textContent: 'No guesses yet.' }));
    if (follow) feedWindow.scrollTop = feedWindow.scrollHeight;
  }

  function renderBoard(fresh) {
    const drawing = Boolean(view.can_draw);
    const offered = !drawing && (['draw', 'result'].includes(view.phase) || (view.phase === 'finished' && strokes.length > 0));
    showButton.hidden = !offered;
    showButton.disabled = !socket.connected;
    showButton.setAttribute('aria-expanded', String(showDrawing));
    setText(showButton.querySelector('span'), showDrawing ? 'Hide the drawing' : 'Show the drawing');
    showButton.querySelector('small').hidden = showDrawing;
    const showing = drawing || (offered && showDrawing);
    drawingArea.hidden = !(drawing || offered);
    board.hidden = !showing;
    workspace.dataset.layout = drawing ? 'artist' : view.phase === 'draw' ? (showing ? 'viewer-open' : 'viewer-closed')
      : showing ? 'review-open' : 'stacked';
    const key = view.game + '/' + view.turn;
    if (key !== inkKey && ['pick', 'draw'].includes(view.phase)) resetInk(key);
    if (showing) {
      fitCanvas();
      if (view.phase !== 'draw' && shown < strokes.length) drawIn();     // the answer: the whole drawing at once
    }
    fullNote.hidden = !(view.can_draw && view.ink_full);
    if (fresh && current && !view.can_draw) cancelLine();
    if (!view.can_draw && sendQueue.length) flush();
    renderTools();
    syncWatch();
  }

  function renderHint() {
    const text = view.phase === 'draw' && view.role !== 'artist' && view.own_place === null ? view.hint : null;
    hintBox.hidden = !text;
    if (text) setText(hintBox, text.replace(/ /g, '  '));     // the letters are spaced out already
  }

  function renderAnswer() {
    const card = ['result', 'recap'].includes(view.phase) || (view.phase === 'finished' && view.card) ? view.card : null;
    answerBox.hidden = !card;
    if (!card) return;
    const award = (view.awards || []).find(entry => view.standings.some(player => player.you && player.name === entry.name));
    const key = JSON.stringify([view.turn, card, award, view.role, view.own_place, view.right, view.guessing]);
    if (answerBox.dataset.key === key) return;
    answerBox.dataset.key = key;
    const img = Object.assign(document.createElement('img'), { src: card.cover, alt: card.title });
    img.onclick = () => Party.preview(card);
    const text = document.createElement('div');
    text.append(bold(card.title));
    if (card.alt) text.append(Object.assign(document.createElement('small'), { textContent: card.alt }));
    const outcome = document.createElement('p');
    const got = view.right + ' of ' + view.guessing + ' guessers got it';
    if (view.role === 'artist') outcome.append(got + '.' + (award ? ' +' + pointsText(award.points) + ' for you.' : ''));
    else if (view.own_place) outcome.append(bold('You got it! '), ordinal(view.own_place) + ', +' + pointsText(award?.points || 0) + '.');
    else if (view.role === 'guesser') outcome.append('Not this time. ' + got + '.');
    else outcome.append(got + '.');
    text.append(outcome);
    answerBox.replaceChildren(img, text);
  }

  function renderRules() {
    const key = JSON.stringify([view.scoring, view.hints, view.reroll]);
    const rules = panel.querySelector('.fa-rules');
    if (rules.dataset.key === key) return;
    rules.dataset.key = key;
    const item = (...parts) => {
      const li = document.createElement('li');
      li.append(...parts);
      return li;
    };
    rules.replaceChildren(
      item('Each round, one player is the ', bold('artist'), ': they choose one of three anime, from well known to obscure, and draw it.'),
      ...(view.reroll ? [item('Once a round, the artist can ', bold('re-roll'), ' for three new anime. The old ones don’t come back.')] : []),
      item('Everyone else ', bold('guesses the anime'), ': search for it by name and tap it. Any season or spin-off of the right show counts.'),
      item('Wrong guesses show for everyone; a right one only shows a check mark. ', bold('No writing'), ' the title in the drawing!'),
      item(bold('Drawing tools:'), ' Drag to draw lines, boxes and ovals. Use the filled box or oval tools to draw solid shapes. Tap an area with the paint bucket to colour it.'),
      ...(view.hints ? [item('At half time the title shows as ', bold('blanks'), ', and a couple of its letters fill in near the end.')] : []),
      item('The artist changes every round, round the table. Join any time while the artist is choosing or drawing.'));
    panel.querySelector('.fa-scoring').replaceChildren(
      item(bold('First right guess:'), ' +' + pointsText(view.scoring.first) + '. ', bold('Second:'),
        ' +' + pointsText(view.scoring.second) + '. ', bold('Later:'), ' +' + pointsText(view.scoring.later) + '.'),
      item(bold('Artist:'), ' Points depend on the share of this round’s guessers who get it. Late arrivals count only if they guess.'),
      item(view.scoring.share_tiers + ' points.'));
  }

  function infoText() {
    const missing = view.min_players - view.active_players;
    const needMore = missing > 0 ? 'Waiting for ' + missing + ' more player' + (missing > 1 ? 's' : '') + '.' : '';
    const artist = view.artist || 'The artist';
    const count = view.right + '/' + view.guessing + ' got it.';
    switch (view.phase) {
      case 'lobby': return view.active_players + ' joined. ' + (needMore || (view.starting ? 'Starting…' : 'Waiting for the host to start.'));
      case 'waiting': return needMore || view.status || 'The next round starts soon.';
      case 'pick': return view.can_pick ? 'Pick one to draw. Only you can see these.' : artist + ' is choosing what to draw.';
      case 'draw':
        if (view.role === 'artist') return count + (view.status ? ' ' + view.status : '');
        return artist + ' is drawing. ' + count;
      case 'result': return view.status || '';
      case 'recap': return 'Round ' + view.round;
      default: return '';
    }
  }

  function render(snapshot, fresh) {
    view = snapshot;
    const key = [view.game, view.turn, view.phase, view.role_revision].join('/');
    if (key !== turnKey) {          // a new phase: a clean search box
      turnKey = key;
      animeSearch.clear();
      disarmClear();
    }
    renderRules();
    const titles = { lobby: 'Get ready', waiting: 'Next round', pick: view.can_pick ? 'Choose what to draw' : 'Choosing an anime',
      draw: view.role === 'artist' ? 'Draw it!' : view.own_place ? 'You got it!' : 'Guess the anime',
      result: 'The answer', recap: 'Round scores', finished: 'Final standings' };
    setText(panel.querySelector('.pp-title'), titles[view.phase] || 'Fan Art');
    setText(panel.querySelector('.pp-info'), infoText());
    renderPick();
    renderTarget();
    renderHint();
    renderFocus();
    renderBoard(fresh);
    renderGuess();
    renderFeed();
    renderAnswer();
  }

  Party.register('fan_art', {
    panel, render, title: 'Fan Art',
    reset: () => { turnKey = ''; animeSearch.clear(); cancelLine(); panel.dataset.focus = 'false'; },
    acting: v => v.can_pick || v.can_draw || v.can_guess,
    typing: v => v.can_guess ? search : null,
    sitOutNote: (v, _name, you) => v.phase === 'draw' && v.artist && v.role === 'artist' && you
      ? ' Your drawing ends now.' : '',
    standings: v => v.phase === 'recap' ? { heading: 'Round points / Game total', round: true }
      : v.phase === 'finished' ? { heading: 'Final standings', round: false } : null,
  });
})();
</script>
"""

HTML = (HTML.replace("__PALETTE__", json.dumps(list(PALETTE))).replace("__SIZES__", json.dumps(list(SIZES)))
        .replace("__ERASER__", str(ERASER)).replace("__FILL_SIZE__", str(FILL_SIZE)).replace("__BUCKET_SIZE__", str(BUCKET_SIZE)).replace("__CANVAS__", str(CANVAS)).replace("__MOST_INK__", str(MOST_INK))
        .replace("__MOST_OPS__", str(MOST_OPS)).replace("__MOST_POINTS__", str(MOST_POINTS)))
