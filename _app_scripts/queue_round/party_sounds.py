"""Short, local sound effects for the TV board, mixed independently of its music and theme clips.

Every effect is made here in code (no sound files), each for a moment on a board:
  tick_3, tick_2, tick_1   Safe Bet's countdown: marimba blips rising A5, B5, C#6 (any number works, lower)...
  go                       ...resolving up to a D major stab with a kick and a clap under it
  ban                      Majority's red X and Imposter's missed guess: a dark diminished stab sagging on a slam
  result                   Who'd Win's bar slamming to the final split: a taiko-like drum, a crack, a hall
  stamp                    Fake Title's FAKE or ANOTHER ANIME stamp: a rubber stamp pressed onto a desk
  real_stamp               the REAL stamp: the same stamp, then a rising two-bell "ding-ding"
  slot_right, slot_close,  Timeline's card dropping into its place: a wooden thock, then the REAL stamp's two bells
    slot_none                if anyone placed it right, one bell if only one off, a sighing "aww" if nobody did
  count, higher, lower     Higher or Lower's hidden number rolling up, then a whoop and three bells the way it went
  clue                     Imposter's clue popping up into the spotlight (a bloop, and air that slows with it)...
  accuse                   ..."NAME is…": a low drum, then a snare roll swelling under the wait...
  caught, cleared, sneaky  ...the verdict: a hit and a power chord; a sad trombone; plucks creeping away
  right                    a correct answer: the two bells
  card_up,                 Storyteller's card rising into the spotlight, the same pop as a clue...
    storyteller_card         ...glittering gold as it settles, for the storyteller's own
  win, sweep, tie          Hot Takes' result: a ding and applause; a punch, a bonk and the room going wild; one
                             note twice, even
  got_it_1, got_it_2...    Fan Art's right guesses: the two bells, a step higher for each one after the first
  hint, tada, nobody       a glockenspiel run as a hint shows; the answer: a bright chord, or the "aww"
  bid_1, bid_2...          Bidding War's bids: a thump and a bright stab with a bell, a step higher for each raise
  gavel                    ...and the gavel coming down on each sale
  coins_1, coins_2...      Cash Out: a fit's two bells, then the coins dealt rolling in like Higher or Lower's counter,
                             a tick and a clink as each lands, climbing, and a bell as the last lands (coins_<dealt>)
  cash, cash_1, cash_2...  ...a till's ka-ching as players cash out, then the same clinks for each coin they pick up off
                             the path (cash_<picked up>)
  bust                     ...the bust: the ban's dark stab over a cave-in (a boom, a rumble, rocks falling)
  clink_1, clink_2...      Not This Year's passes: a chip dropped on the pile, a whole tone higher for each on it
  grab_1, grab_2...        ...a take: the pile swept up, a clink for each chip (and each player's chips at the count)
  year_roll                ...the year rolling in on the plate: odometer ticks, a click per digit, a hit and a bell
  run, thud_1...thud_3     ...the card joining a run: a latch and the two bells; landing alone: a thud, heavier
                             the dearer its year
Each is levelled to a set loudness, and has its own body above 200 Hz so it carries on a TV's or a laptop's
speakers. A board makes its own effects in the background as it opens (each takes about a tenth of a second).
"""

from functools import cache
from io import BytesIO
import math
import threading
import wave

import numpy as np
import pygame

from core.game_state import state


RATE = 44100


# ── building blocks ─────────────────────────────────────────────────────────
def _axis(seconds):
    return np.arange(int(seconds * RATE)) / RATE


def _noise(seconds, seed):
    return np.random.default_rng(seed).uniform(-1, 1, int(seconds * RATE))


_SHAPES = {"sine": [(1, 1.0)],
           "square": [(k, 1 / k) for k in range(1, 40, 2)],
           "saw": [(k, 1 / k) for k in range(1, 40)]}


def _osc(freq, seconds=None, shape="sine", partials=None):
    """An oscillator at a fixed pitch, or along a glide (freq an array), band-limited under 16 kHz."""
    if np.isscalar(freq):
        freq = np.full(int(seconds * RATE), float(freq))
    phase = 2 * np.pi * np.cumsum(freq) / RATE
    out = np.zeros_like(phase)
    for multiple, amp in partials or _SHAPES[shape]:
        if multiple * freq.max() < 16000:
            out += amp * np.sin(multiple * phase)
    return out


def _env(n, attack=0.001, tau=0.1, hold=0.0):
    """A straight attack, a hold, then an exponential decay with time constant tau."""
    t = np.arange(n) / RATE
    rise = np.clip(t / max(attack, 1e-6), 0, 1)
    return rise * np.where(t < attack + hold, 1.0, np.exp(-(t - attack - hold) / tau))


def _biquad(x, kind, f0, q=0.7071, gain_db=0.0):
    """An RBJ-cookbook filter: lp, hp, bp, peak or hshelf."""
    w0 = 2 * math.pi * f0 / RATE
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2 * q)
    big = 10 ** (gain_db / 40)
    if kind == "lp":
        b, a = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2], [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "hp":
        b, a = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2], [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "bp":
        b, a = [alpha, 0.0, -alpha], [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "peak":
        b, a = [1 + alpha * big, -2 * cw, 1 - alpha * big], [1 + alpha / big, -2 * cw, 1 - alpha / big]
    else:   # hshelf
        root = 2 * math.sqrt(big) * alpha
        b = [big * ((big + 1) + (big - 1) * cw + root), -2 * big * ((big - 1) + (big + 1) * cw),
             big * ((big + 1) + (big - 1) * cw - root)]
        a = [(big + 1) - (big - 1) * cw + root, 2 * ((big - 1) - (big + 1) * cw), (big + 1) - (big - 1) * cw - root]
    b0, b1, b2 = (v / a[0] for v in b)
    a1, a2 = a[1] / a[0], a[2] / a[0]
    y = np.empty_like(x)
    x1 = x2 = y1 = y2 = 0.0
    for i, xi in enumerate(x.tolist()):
        yi = b0 * xi + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, xi, y1, yi
        y[i] = yi
    return y


def _sweep_lowpass(x, cutoff, res=0.3):
    """A state-variable lowpass whose cutoff moves sample by sample (cutoff an array): a synth's filter sweep."""
    y = np.empty_like(x)
    ic1 = ic2 = 0.0
    k = 2 - 2 * res
    for i, (xi, g) in enumerate(zip(x.tolist(), np.tan(np.pi * np.clip(cutoff, 20, RATE * 0.45) / RATE).tolist())):
        a1 = 1 / (1 + g * (g + k))
        a2 = g * a1
        a3 = g * a2
        v3 = xi - ic2
        v1 = a1 * ic1 + a2 * v3
        v2 = ic2 + a2 * ic1 + a3 * v3
        ic1, ic2 = 2 * v1 - ic1, 2 * v2 - ic2
        y[i] = v2
    return y


def _place(total, part, at):
    """Add part into total, starting at seconds."""
    start = int(at * RATE)
    end = min(len(total), start + len(part))
    total[start:end] += part[:end - start]
    return total


def _taper(x, fade=0.04):
    """Fade a layer's end, so cutting it off never clicks."""
    f = min(len(x), int(fade * RATE))
    x = x.copy()
    x[-f:] *= np.linspace(1, 0, f) ** 2
    return x


def _stereo(mono, sides=None):
    out = np.stack([mono, mono], axis=1)
    if sides is not None:
        out[:, 0] += sides[0]
        out[:, 1] += sides[1]
    return out


def _reverb(sound, seconds, wet, damp, seed=7):
    """A room: the sound convolved with decaying noise (a different noise each side, for width)."""
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    out = np.zeros((sound.shape[0] + n - 1, 2))
    for side in range(2):
        response = _biquad(_noise(seconds, seed + side) * np.exp(-t * 6.9 / seconds), "lp", damp)
        response[:int(0.012 * RATE)] *= np.linspace(0, 1, int(0.012 * RATE))
        response /= np.sqrt(np.sum(response ** 2))
        size = 1 << int(np.ceil(np.log2(len(response) + sound.shape[0])))
        out[:, side] = np.fft.irfft(np.fft.rfft(sound[:, side], size) * np.fft.rfft(response, size), size)[:out.shape[0]]
    dry = np.zeros_like(out)
    dry[:sound.shape[0]] = sound
    return dry + wet * out


def _loudest(sound):
    """Its loudest 400 ms, in LUFS (EBU R128's K-weighting)."""
    weighted = [_biquad(_biquad(sound[:, side], "hshelf", 1681.97, 0.7072, 3.99984), "hp", 38.135, 0.5003)
                for side in range(2)]
    win = int(0.4 * RATE)
    power = np.concatenate([np.sum(np.stack(weighted, axis=1) ** 2, axis=1), np.zeros(win)])
    total = np.concatenate([[0], np.cumsum(power)])
    sums = total[win::int(0.01 * RATE)] - total[:-win:int(0.01 * RATE)]
    return -0.691 + 10 * np.log10(sums.max() / win + 1e-12)


def _finish(sound, lufs, peak_db):
    """Bring it to a loudness (never past a peak), trim the silent tail and fade its last bit."""
    gain = min(10 ** ((lufs - _loudest(sound)) / 20), 10 ** (peak_db / 20) / np.abs(sound).max())
    sound = sound * gain
    level = np.abs(sound).max(axis=1)
    loud = np.nonzero(level > level.max() * 10 ** (-66 / 20))[0]
    sound = sound[:loud[-1] + 1]
    f = min(len(sound), int(0.02 * RATE))
    sound[-f:] *= np.linspace(1, 0, f)[:, None]
    return sound


# ── the effects ─────────────────────────────────────────────────────────────
_COUNT_PITCH = (1108.73, 987.77, 880.0, 783.99, 739.99, 659.26, 587.33)    # 1 = C#6, 2 = B5, 3 = A5... down D major


def _tick(number):
    """A countdown's number: a marimba blip, higher as it nears GO (1 is C#6, a step under GO's D)."""
    f = _COUNT_PITCH[min(max(number, 1), len(_COUNT_PITCH)) - 1]
    dur = 0.4
    t = _axis(dur)
    strike = 1 + 0.025 * np.exp(-t / 0.005)          # a mallet hits a hair sharp
    bar = _osc(f * strike) * _env(len(t), 0.0008, 0.075)
    bar += 0.22 * _osc(f * 3.93 * strike) * _env(len(t), 0.0005, 0.012)     # a marimba's tuned overtone
    bar += 0.30 * _osc(f / 2, dur) * _env(len(t), 0.002, 0.03)                # a little body under it
    click = _biquad(_noise(dur, 11 + number), "hp", 3500) * _env(len(t), 0.0002, 0.0025) * 0.35
    return _finish(_reverb(_stereo(_taper(bar + click)), 0.35, 0.10, 6000), -17, -3)


def _go():
    """A D major stab that slides up into place (the countdown's C#6 resolving), on a kick and a clap."""
    dur = 1.1
    t = _axis(dur)
    scoop = 2 ** (-2 / 12 * np.exp(-t / 0.022))
    left, right = np.zeros_like(t), np.zeros_like(t)
    for i, f in enumerate((587.33, 739.99, 880.0, 1174.66)):      # D5 F#5 A5 D6
        detune = 2 ** (5 / 1200)
        amp = 0.7 if i == 3 else 1.0
        left += amp * _osc(f * scoop / detune, shape="saw")
        right += amp * _osc(f * scoop * detune, shape="saw")
    cutoff = 900 + 4200 * np.clip(t / 0.03, 0, 1) * np.exp(-np.maximum(t - 0.03, 0) / 0.22) + 700
    shape = _env(len(t), 0.004, 0.2, hold=0.07)
    left = _sweep_lowpass(left, cutoff, 0.25) * shape * 0.22
    right = _sweep_lowpass(right, cutoff, 0.25) * shape * 0.22
    kick = _osc(55 + 110 * np.exp(-t / 0.025)) * _env(len(t), 0.001, 0.09) * 0.9
    clap = np.zeros_like(t)
    for k, at in enumerate((0.0, 0.009, 0.018)):
        burst = _biquad(_noise(0.12, 40 + k), "bp", 1400, 0.9)
        _place(clap, burst * _env(int(0.12 * RATE), 0.0005, 0.012 if k < 2 else 0.045), at)
    sparkle = _biquad(_noise(dur, 50), "hp", 7000) * _env(len(t), 0.002, 0.18) * 0.12
    sound = _stereo(_taper(kick * 0.7 + clap * 1.2 + sparkle), (_taper(left, 0.15), _taper(right, 0.15)))
    return _finish(_reverb(sound, 0.7, 0.16, 5000), -13, -1)


def _ban():
    """The ban's red X: a dark diminished stab (GO's bright major stab turned the other way), sagging as it dies,
    on a slam. A bad moment for whoever named it, so nothing bright in it."""
    dur = 1.3
    t = _axis(dur)
    sag = 2 ** (-0.6 / 12 * np.clip(t / 0.5, 0, 1))
    left, right = np.zeros_like(t), np.zeros_like(t)
    for i, f in enumerate((73.42, 146.83, 174.61, 207.65, 293.66)):      # D2, then D3 F3 Ab3 D4
        detune = 2 ** (7 / 1200)
        amp = 0.8 if i == 0 else 1.0
        left += amp * _osc(f * sag / detune, shape="saw")
        right += amp * _osc(f * sag * detune, shape="saw")
    cutoff = 400 + 3200 * np.clip(t / 0.015, 0, 1) * np.exp(-np.maximum(t - 0.015, 0) / 0.16) + 300
    shape = _env(len(t), 0.003, 0.22, hold=0.06)
    left = _sweep_lowpass(left, cutoff, 0.3) * shape * 0.2
    right = _sweep_lowpass(right, cutoff, 0.3) * shape * 0.2
    kick = np.tanh(1.5 * _osc(48 + 120 * np.exp(-t / 0.022)) * _env(len(t), 0.001, 0.12))
    crash = _biquad(_biquad(_noise(dur, 111), "hp", 2500), "lp", 9000) * _env(len(t), 0.001, 0.09) * 0.35
    smack = _biquad(_noise(dur, 112), "bp", 1200, 0.8) * _env(len(t), 0.0004, 0.02) * 1.5
    sound = _stereo(_taper(kick * 0.8 + crash + smack), (_taper(left, 0.2), _taper(right, 0.2)))
    return _finish(_reverb(sound, 1.0, 0.24, 4500), -12, -1)


def _result():
    """A big drum (taiko-like) for a result slamming in: its skin's modes sag as it settles; driven, so its overtones
    carry it up into the middle where small speakers play; a rim, a shell, a stick's crack and a hall."""
    dur = 2.2
    t = _axis(dur)
    sag = 1 + 0.12 * np.exp(-t / 0.04)
    drum = np.zeros_like(t)
    for ratio, amp, tau in ((1.0, 0.6, 0.42), (1.59, 0.5, 0.24), (2.14, 0.42, 0.16), (2.30, 0.36, 0.13),
                            (2.65, 0.28, 0.1), (2.92, 0.2, 0.08), (3.16, 0.15, 0.06)):
        drum += amp * _osc(98.0 * ratio * sag) * _env(len(t), 0.0015, tau)
    rim = np.zeros_like(t)
    for ratio, amp, tau in ((1.0, 1.0, 0.07), (1.59, 0.6, 0.05), (2.14, 0.4, 0.035)):
        rim += amp * _osc(265 * ratio * sag) * _env(len(t), 0.001, tau)
    punch = _osc(55 + 170 * np.exp(-t / 0.018)) * _env(len(t), 0.0008, 0.06) * 0.7
    shell = _biquad(_noise(dur, 33), "bp", 380, 0.7) * _env(len(t), 0.001, 0.11) * 2.6
    crack = _biquad(_biquad(_noise(dur, 31), "hp", 900), "lp", 7000) * _env(len(t), 0.0003, 0.018) * 1.7
    drum = np.tanh(2.6 * (drum * 0.8 + punch))
    return _finish(_reverb(_stereo(_taper(drum + rim * 0.55 + shell + crack)), 1.5, 0.34, 5000), -11, -1)


def _stamp_body(seed=61):
    """A rubber stamp pressed onto a desk: a thud, a wooden knock, the slap of rubber, and the handle settling."""
    dur = 0.35
    t = _axis(dur)
    thud = _osc(170 + 160 * np.exp(-t / 0.006)) * _env(len(t), 0.0006, 0.035) * 0.8
    knock = _biquad(_noise(dur, seed), "bp", 900, 1.1) * _env(len(t), 0.0004, 0.032) * 3.2
    slap = _biquad(_noise(dur, seed + 1), "hp", 2000) * _env(len(t), 0.0002, 0.007) * 0.9
    one = thud + knock + slap
    rattle = _biquad(_noise(dur, seed + 2), "bp", 1300, 1.5) * _env(len(t), 0.0003, 0.012) * 1.1
    _place(one, rattle, 0.024)
    one = np.tanh(2.2 * one / np.abs(one).max())      # pressed hard: denser, so it reads over a theme at the same peak
    return _taper(one)


def _stamp():
    return _finish(_reverb(_stereo(_stamp_body()), 0.3, 0.10, 4000), -16, -2)


def _bell(freq, seconds=1.2):
    """A struck bell, faded out by the end of seconds (it would still be ringing: cut off, it clicks)."""
    t = _axis(seconds)
    out = np.zeros_like(t)
    for ratio, amp, tau in ((1.0, 1.0, 0.45), (2.0, 0.35, 0.25), (3.0, 0.12, 0.12), (4.17, 0.08, 0.06)):
        out += amp * _osc(freq * ratio, seconds) * _env(len(t), 0.0007, tau)
    return _taper(out, seconds / 4)


def _real_stamp():
    dur = 1.9
    t = _axis(dur)
    total = np.zeros(len(t))
    _place(total, _stamp_body() * 0.9, 0.0)
    _place(total, _bell(1318.51) * 0.30, 0.02)       # E6...
    _place(total, _bell(1975.53) * 0.34, 0.12)       # ...up a fifth to B6
    sparkle = _biquad(_noise(dur, 71), "hp", 7500) * np.exp(-np.maximum(t - 0.12, 0) / 0.2) * (t >= 0.12) * 0.04
    return _finish(_reverb(_stereo(_taper(total + sparkle, 0.3)), 0.9, 0.22, 6000), -14, -1)


def _note(name):
    """A note's frequency: "A4" is 440 Hz; "F#5", "Bb3"."""
    steps = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}[name[0]]
    rest = name[1:]
    if rest.startswith("#"):
        steps, rest = steps + 1, rest[1:]
    elif rest.startswith("b"):
        steps, rest = steps - 1, rest[1:]
    return 440.0 * 2 ** ((steps + 12 * (int(rest) - 4)) / 12)


def _cut(sound, seconds, fade=0.08):
    """End a sound by seconds, where the next one cuts in, fading out rather than being stopped mid-tail."""
    sound = sound[:int(seconds * RATE)].copy()
    f = int(fade * RATE)
    sound[-f:] *= (np.linspace(1, 0, f) ** 2)[:, None]
    return sound


# ── right and wrong, in any game ────────────────────────────────────────────
def _right_bells(base="E6"):
    """Right: two bells, the second a fifth up (the REAL stamp's ding-ding), with a sparkle."""
    total = np.zeros(int(1.6 * RATE))
    low = _note(base)
    _place(total, _bell(low) * 0.30, 0.0)
    _place(total, _bell(low * 2 ** (7 / 12)) * 0.34, 0.1)
    t = _axis(1.6)
    sparkle = _biquad(_noise(1.6, 71), "hp", 7500) * np.exp(-np.maximum(t - 0.1, 0) / 0.2) * (t >= 0.1) * 0.04
    return _taper(total + sparkle, 0.3)


def _right():
    return _finish(_reverb(_stereo(_right_bells()), 0.9, 0.22, 6000), -15, -1)


def _aww():
    """Nobody got it: a muted horn sighing down a minor third, drooping at the end."""
    out = np.zeros(int(1.3 * RATE))
    for at, f, length, droop in ((0.0, _note("A4"), 0.26, 0.0), (0.27, _note("F#4"), 0.75, -1.2)):
        n = int(length * RATE)
        t = np.arange(n) / RATE
        bend = 2 ** (droop / 12 * np.clip((t - length * .45) / (length * .55), 0, 1) ** 2)
        cutoff = 700 + 700 * np.clip(t / 0.015, 0, 1) * np.exp(-t / 0.35)
        tone = _sweep_lowpass(_osc(f * bend, shape="saw"), cutoff, 0.2)
        _place(out, _taper(tone * _env(n, 0.004, length * .45, hold=length * .25) * 0.35, 0.06), at)
    return out


def _nobody():
    return _finish(_reverb(_stereo(_taper(_aww())), 0.8, 0.2, 3500), -10, -1)


# ── a card or a clue popping up into the spotlight ──────────────────────────
def _flick(move):
    """A card popping up: a bloop as it leaves, and air that slows with it (it eases out over move seconds)."""
    seconds = move + 0.25
    t = _axis(seconds)
    speed = (1 - np.clip(t / move, 0, 1)) ** 2                 # how fast an ease-out moves, 1 at the start
    swish = _biquad(_noise(seconds, 121), "hp", 700)
    swish = _sweep_lowpass(swish, 1200 + 7000 * speed, 0.25) * np.clip(t / 0.015, 0, 1) * speed * 0.45
    pop = _osc(620 + 380 * (1 - np.exp(-t / 0.012))) * np.exp(-t / 0.05) * 0.55
    pop += _biquad(_noise(seconds, 122), "bp", 2400, 1.0) * _env(len(t), 0.0003, 0.005) * 0.5
    return _taper(swish + pop)


def _clue():
    return _finish(_reverb(_stereo(_flick(0.3)), 0.4, 0.12, 5000), -20, -3)


def _card_up():
    return _finish(_reverb(_stereo(_flick(0.5)), 0.4, 0.12, 5000), -14, -1)


def _storyteller_card():
    """The storyteller's own card: it comes up like the others, then glitters as its gold frame shows."""
    from _app_scripts.queue_round.storyteller_stage import REVEAL_RISE

    glitter = np.zeros(int(1.5 * RATE))
    for k, name in enumerate(("D6", "F#6", "A6", "D7", "F#7")):
        _place(glitter, _bell(_note(name), 1.1) * (0.12 + 0.02 * k), 0.045 * k)
    glitter = _finish(_reverb(_stereo(_taper(glitter, 0.3)), 1.0, 0.25, 7000), -9, -1)
    out = np.zeros((int(REVEAL_RISE * RATE) + len(glitter), 2))
    _place(out, _card_up(), 0.0)                       # the same pop as every other card
    _place(out, glitter, REVEAL_RISE)
    return out * min(1.0, 10 ** (-1 / 20) / np.abs(out).max())


# ── Timeline: the card drops into its place ─────────────────────────────────
def _thock():
    """A card snapping into a slot: a wooden thock, then the click of it seating."""
    seconds = 0.3
    t = _axis(seconds)
    out = _osc(170 + 90 * np.exp(-t / 0.008)) * _env(len(t), 0.0005, 0.04) * 0.9
    out += _biquad(_noise(seconds, 131), "bp", 800, 1.2) * _env(len(t), 0.0004, 0.018) * 2.2
    click = _biquad(_noise(seconds, 132), "hp", 3000) * _env(len(t), 0.0002, 0.003) * 0.9
    _place(out, click[:int(0.05 * RATE)], 0.022)
    return np.tanh(1.8 * out / np.abs(out).max())


def _slotted(outcome, lufs=-9, damp=6000):
    """The card landing, and what the picks made of it a beat later."""
    out = np.zeros(int(0.1 * RATE) + len(outcome))
    _place(out, _thock() * 0.8, 0.0)
    _place(out, outcome, 0.1)
    return _finish(_reverb(_stereo(_taper(out, 0.3)), 0.8, 0.2, damp), lufs, -1)


def _slot_right():
    return _slotted(_right_bells(), -8)


def _slot_close():
    one = np.zeros(int(1.3 * RATE))
    _place(one, _bell(_note("E6")) * 0.3, 0.0)         # one bell of the two: half right
    return _slotted(one)


def _slot_none():
    return _slotted(_aww(), damp=3500)


# ── Higher or Lower: the hidden number counting up, then which way ──────────
def _count():
    """A rolling counter under the number: ticks spaced as it moves (slow, fast, slow), rising. None on the landing:
    higher or lower has that."""
    from _app_scripts.queue_round.higher_lower_game import COUNT_UP

    grid = np.linspace(0, 1, 2001)
    eased = grid * grid * (3 - 2 * grid)                # the number's smoothstep, to invert
    out = np.zeros(int(COUNT_UP * RATE))
    ticks = 22
    n = int(0.03 * RATE)
    for k in range(ticks):
        f = 1100 * 2 ** (k / ticks * 0.75)
        tick = _osc(f, 0.03) * _env(n, 0.0003, 0.007) * 0.5
        tick += _biquad(_noise(0.03, 140 + k), "hp", 2500) * _env(n, 0.0002, 0.0025) * 0.5
        _place(out, tick * (0.55 + 0.45 * k / ticks), max(0.0, COUNT_UP * np.interp(k / ticks, eased, grid) - 0.012))
    t = _axis(COUNT_UP)
    rise = _osc(220 * 2 ** (t / COUNT_UP), shape="saw")
    rise = _taper(_biquad(rise, "lp", 900) * (t / COUNT_UP) ** 2 * 0.06, 0.08)
    return _finish(_stereo(_taper(out, 0.02) + rise), -17, -1)


def _direction(up):
    """Which way it went: a whoop that way, and three bells stepping that way."""
    out = np.zeros(int(1.6 * RATE))
    t = _axis(0.16)
    a, b = (500, 1500) if up else (1500, 500)
    whoop = _osc(a * (b / a) ** (t / 0.16)) * np.clip(t / 0.003, 0, 1) * np.cos(np.pi / 2 * t / 0.16) ** 0.5 * 0.4
    _place(out, whoop, 0.0)
    for k, name in enumerate(("D6", "F#6", "A6") if up else ("A5", "F#5", "D5")):
        _place(out, _bell(_note(name)) * 0.26, 0.12 + 0.05 * k)
    return _finish(_reverb(_stereo(_taper(out, 0.3)), 0.9, 0.22, 6000), -8, -1)


# ── Imposter: the accusation, the verdict ───────────────────────────────────
def _drum_hit(f0, seconds, seed, bright=0.6):
    """A timpani-like hit: a skin's inharmonic modes, and the mallet."""
    t = _axis(seconds)
    out = np.zeros_like(t)
    for ratio, amp, tau in ((1.0, 1.0, 0.18), (1.5, 0.6, 0.1), (1.99, 0.45, 0.07), (2.44, 0.3, 0.05)):
        out += amp * _osc(f0 * ratio, seconds) * _env(len(t), 0.002, tau)
    out += _biquad(_noise(seconds, seed), "bp", 1800, 0.9) * _env(len(t), 0.0005, 0.012) * bright
    return out


def _snare(seed):
    """One snare stroke: a short drum tone, the crack of the stick, and the wires' hiss."""
    seconds = 0.2
    t = _axis(seconds)
    n = len(t)
    body = _osc(185 + 45 * np.exp(-t / 0.004)) * _env(n, 0.0005, 0.035) * 0.55
    body += _osc(335, seconds) * _env(n, 0.0005, 0.02) * 0.25
    crack = _biquad(_noise(seconds, seed + 50), "bp", 1700, 1.2) * _env(n, 0.0003, 0.008) * 1.4
    wires = _biquad(_noise(seconds, seed), "bp", 4500, 0.5) * _env(n, 0.0005, 0.055)
    return body + crack + wires


def _accuse():
    """"NAME is…": a low drum as the name comes up, then a snare roll swelling under the wait. It stops just short of
    the verdict, which brings the last hit."""
    from _app_scripts.queue_round.imposter_game import ACCUSE_SECONDS

    seconds = ACCUSE_SECONDS - 0.05
    t = _axis(seconds)
    strokes = [_snare(150 + 2 * k) for k in range(6)]
    rumbles = [_taper(_drum_hit(98 * (1 + 0.008 * k), 0.4, 165 + k, bright=0.5), 0.1) for k in range(3)]
    rng = np.random.default_rng(150)
    roll = np.zeros_like(t)
    at, k = 0.08, 0
    while at < seconds - 0.1:
        swell = (at / seconds) ** 2
        accent = 1.12 if k % 2 == 0 else 0.9          # two hands, one a little heavier
        _place(roll, strokes[k % 6] * (0.1 + 0.9 * swell) * accent * (0.85 + 0.2 * rng.random()), at)
        if k % 3 == 0:                                # a timpani rumbling under it, swelling too
            _place(roll, rumbles[k % 3] * 0.35 * swell, at)
        at += 1 / 22 + rng.uniform(-0.004, 0.004)
        k += 1
    _place(roll, _drum_hit(98, 1.2, 149, bright=1.4) * 0.9, 0.0)
    roll = np.tanh(1.6 * roll / np.abs(roll).max())     # driven: overtones a small speaker can play
    return _cut(_finish(_reverb(_stereo(_taper(roll, 0.06)), 1.2, 0.22, 5000), -14, -1), ACCUSE_SECONDS - 0.02)


def _caught():
    """"…the Imposter!": the crew got them. A big hit, a crash, and a bright power chord."""
    seconds = 1.8
    t = _axis(seconds)
    left, right = np.zeros_like(t), np.zeros_like(t)
    for name in ("D3", "A3", "D4", "A4", "D5"):
        detune = 2 ** (6 / 1200)
        left += _osc(_note(name) / detune, seconds, "saw")
        right += _osc(_note(name) * detune, seconds, "saw")
    cutoff = 1200 + 5200 * np.clip(t / 0.012, 0, 1) * np.exp(-np.maximum(t - 0.012, 0) / 0.3)
    shape = _env(len(t), 0.003, 0.32, hold=0.1)
    left = _sweep_lowpass(left, cutoff, 0.25) * shape * 0.14
    right = _sweep_lowpass(right, cutoff, 0.25) * shape * 0.14
    kick = np.tanh(1.6 * _osc(50 + 140 * np.exp(-t / 0.02)) * _env(len(t), 0.001, 0.14))
    crash = _biquad(_noise(seconds, 171), "hp", 3500) * _env(len(t), 0.001, 0.45) * 0.3
    crash = _sweep_lowpass(crash, 12000 * np.exp(-t / 0.9) + 2500, 0.1)
    sound = _stereo(_taper(kick * 0.8 + crash), (_taper(left, 0.2), _taper(right, 0.2)))
    return _finish(_reverb(sound, 1.3, 0.25, 5000), -12, -1)


def _cleared():
    """"…is not the Imposter": the vote got it wrong. A sad trombone: wah, wah, wah, wahhh."""
    out = np.zeros(int(2.3 * RATE))
    notes = (("G4", 0.0, 0.3), ("F#4", 0.34, 0.3), ("F4", 0.68, 0.3), ("E4", 1.02, 0.95))
    for name, at, length in notes:
        n = int(length * RATE)
        t = np.arange(n) / RATE
        last = name == "E4"
        wobble = 1 + (0.012 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - 0.2) / 0.2, 0, 1) if last else 0)
        wah = 650 + 1200 * np.sin(np.pi * np.clip(t / (length * .8), 0, 1)) ** 1.5
        tone = _sweep_lowpass(_osc(_note(name) * wobble * np.ones(n), shape="saw"), wah, 0.45)
        tone *= _env(n, 0.004, 0.25 if last else 0.12, hold=0.4 if last else 0.12)
        _place(out, _taper(tone * 0.32, 0.05), at)
    return _finish(_reverb(_stereo(_taper(out, 0.3)), 0.8, 0.18, 4000), -15, -1)


def _pizz(freq, seconds, tau):
    """A plucked string: harmonics that fade faster the higher they are, and the finger's thump."""
    t = _axis(seconds)
    out = np.zeros_like(t)
    for k in range(1, 16):
        if k * freq > 9000:
            break
        out += np.sin(2 * np.pi * k * freq * t + k) / k ** 1.3 * np.exp(-t / (tau / k ** 0.7))
    out *= np.clip(t / 0.002, 0, 1)
    out += _biquad(_noise(seconds, int(freq)), "bp", 900, 1.0) * _env(len(t), 0.0003, 0.008) * 0.25
    return _taper(out, 0.05)


def _sneaky():
    """The Imposter got away with it: plucks creeping down, then a sly low note."""
    out = np.zeros(int(1.9 * RATE))
    for name, at in (("D3", 0.0), ("C#3", 0.17), ("C3", 0.34), ("B2", 0.51)):
        _place(out, _pizz(_note(name), 0.4, 0.12) * 0.5, at)
    t = _axis(1.2)
    low = _biquad(_osc(_note("F2"), 1.2, "saw"), "lp", 700) * _env(len(t), 0.04, 0.35, hold=0.2) * 0.28
    _place(out, low, 0.72)
    _place(out, _pizz(_note("Ab3"), 0.8, 0.3) * 0.4, 0.72)
    return _finish(_reverb(_stereo(_taper(out, 0.3)), 0.9, 0.2, 4000), -15, -1)


# ── Hot Takes: the room's vote ──────────────────────────────────────────────
def _applause(seconds, claps, seed, peak_at=0.18):
    """A room clapping (left, right): it swells in fast, then thins out."""
    t = _axis(seconds)
    rng = np.random.default_rng(seed)
    density = np.minimum(t / peak_at, 1) * np.exp(-np.maximum(t - peak_at, 0) / (seconds * 0.35))
    left, right = np.zeros_like(t), np.zeros_like(t)
    n = int(0.03 * RATE)
    for k, start in enumerate(np.sort(rng.choice(len(t), size=claps, p=density / density.sum()))):
        clap = _biquad(_noise(0.03, seed * 1000 + k), "bp", rng.uniform(900, 2600), 1.4)
        clap *= _env(n, 0.0003, rng.uniform(0.003, 0.008)) * rng.uniform(0.4, 1.0)
        pan = rng.uniform(0.15, 0.85)
        _place(left, clap * (1 - pan) * 2, start / RATE)
        _place(right, clap * pan * 2, start / RATE)
    return left, right


def _win():
    """The winner grows, framed in gold: a bright ding for it, and the room applauding."""
    seconds = 1.6
    left, right = _applause(seconds, 150, 201)
    ding = np.zeros(int(seconds * RATE))
    _place(ding, _bell(_note("A6")) * 0.22 + _bell(_note("E6")) * 0.18, 0.0)
    sound = _stereo(_taper(ding, 0.2), (_taper(left * 0.9, 0.3), _taper(right * 0.9, 0.3)))
    return _finish(_reverb(sound, 0.9, 0.2, 6000), -15, -1)


def _sweep():
    """A clean sweep, the loser knocked down: a punch, a cartoon bonk as it tips over, and the room going wild."""
    seconds = 2.2
    t = _axis(seconds)
    punch = np.tanh(1.6 * _osc(55 + 150 * np.exp(-t / 0.02)) * _env(len(t), 0.001, 0.09))
    punch += _biquad(_noise(seconds, 211), "bp", 1500, 0.7) * _env(len(t), 0.0004, 0.025) * 1.3
    after = np.maximum(t - 0.12, 0)
    bonk = _osc(480 * 2 ** (-after / 0.25)) * np.exp(-after / 0.16) * 0.5
    bonk += _osc(960 * 2 ** (-after / 0.25)) * np.exp(-after / 0.06) * 0.15
    bonk *= t >= 0.12
    left, right = _applause(seconds, 260, 212, peak_at=0.3)
    after = np.maximum(t - 0.45, 0)
    whistle = _osc(2600 * (1 + 0.15 * np.clip(after / 0.12, 0, 1)) * (1 + 0.01 * np.sin(2 * np.pi * 7 * after)))
    whistle *= (t >= 0.45) * np.clip(after / 0.03, 0, 1) * np.exp(-np.maximum(after - 0.25, 0) / 0.08) * 0.08
    sound = _stereo(_taper(punch * 0.8 + bonk), (_taper(left + whistle, 0.3), _taper(right * 0.95, 0.3)))
    return _finish(_reverb(sound, 1.0, 0.2, 6000), -13, -1)


def _tie():
    """A tie: the same note twice, evenly."""
    out = np.zeros(int(1.0 * RATE))
    n = int(0.5 * RATE)
    f = _note("A5")
    bar = _osc(f, 0.5) * _env(n, 0.0008, 0.09) + 0.22 * _osc(f * 3.93, 0.5) * _env(n, 0.0005, 0.012)
    bar += 0.3 * _osc(f / 2, 0.5) * _env(n, 0.002, 0.03)
    for at in (0.0, 0.16):
        _place(out, bar, at)
    return _finish(_reverb(_stereo(_taper(out)), 0.5, 0.12, 6000), -12, -1)


# ── Fan Art: right guesses, hints, the answer ───────────────────────────────
_GOT_IT = ("E6", "F#6", "G#6", "A6", "B6", "C#7")      # the first right guess on E, each one after a step higher
GOT_IT_STEPS = len(_GOT_IT)                             # got_it_1 to got_it_6: later places share the top one


def _got_it(place):
    """A right guess: the right bells, a step higher for each one after the first."""
    base = _GOT_IT[min(max(place, 1), len(_GOT_IT)) - 1]
    return _finish(_reverb(_stereo(_right_bells(base)), 0.9, 0.22, 6000), -16, -1)


def _hint():
    """A hint on the screen: a quiet glockenspiel run up, so the room looks up."""
    out = np.zeros(int(1.0 * RATE))
    for k, name in enumerate(("A5", "C#6", "E6", "A6")):
        _place(out, _bell(_note(name), 0.8) * (0.3 if k == 0 else 0.2), 0.05 * k)
    return _finish(_reverb(_stereo(_taper(out, 0.2)), 0.8, 0.25, 7000), -20, -3)


def _tada():
    """The answer, when someone got it: a bright major chord blooming, on a soft hit."""
    seconds = 1.8
    t = _axis(seconds)
    left, right = np.zeros_like(t), np.zeros_like(t)
    for name in ("D5", "F#5", "A5", "D6"):
        detune = 2 ** (5 / 1200)
        left += _osc(_note(name) / detune, seconds, "saw")
        right += _osc(_note(name) * detune, seconds, "saw")
    cutoff = 1200 + 3000 * np.clip(t / 0.08, 0, 1) * np.exp(-np.maximum(t - 0.08, 0) / 0.5)
    shape = _env(len(t), 0.02, 0.4, hold=0.25)
    left = _sweep_lowpass(left, cutoff, 0.2) * shape * 0.12
    right = _sweep_lowpass(right, cutoff, 0.2) * shape * 0.12
    bells = np.zeros_like(t)
    for k, name in enumerate(("D6", "A6")):
        _place(bells, _bell(_note(name)) * 0.2, 0.02 + 0.06 * k)
    hit = _osc(60 + 100 * np.exp(-t / 0.02)) * _env(len(t), 0.001, 0.08) * 0.6
    sound = _stereo(_taper(bells + hit, 0.2), (_taper(left, 0.3), _taper(right, 0.3)))
    return _finish(_reverb(sound, 1.1, 0.24, 6000), -9, -1)


# ── Bidding War: a punchy hit for each bid, climbing with the raises; the gavel for each sale ─────
_BID = ("A4", "B4", "C#5", "D5", "E5", "F#5", "G#5", "A5")     # the first bid on a lot on A, each raise a step up
BID_STEPS = len(_BID)                                           # bid_1 to bid_8: later raises share the top one


def _bid(raise_number):
    """A bid: a thump and a slap under a bright major stab, with a bell on top that cuts through the theme. Each
    raise on the same lot lands a step higher, so a bidding war climbs."""
    seconds = 0.9
    t = _axis(seconds)
    root = _note(_BID[min(max(raise_number, 1), BID_STEPS) - 1])
    thump = np.tanh(1.8 * _osc(60 + 140 * np.exp(-t / 0.015)) * _env(len(t), 0.001, 0.07))
    slap = _biquad(_noise(seconds, 161), "bp", 2200, 0.8) * _env(len(t), 0.0003, 0.012) * 0.9
    left, right = np.zeros_like(t), np.zeros_like(t)
    detune = 2 ** (6 / 1200)
    for ratio in (1, 2 ** (4 / 12), 1.5, 2):        # root, major third, fifth, octave
        left += _osc(root * ratio / detune, seconds, "saw")
        right += _osc(root * ratio * detune, seconds, "saw")
    cutoff = 900 + 5000 * np.exp(-t / 0.12)         # bright on the hit, closing as it rings
    shape = _env(len(t), 0.003, 0.18)
    left = _sweep_lowpass(left, cutoff, 0.25) * shape * 0.15
    right = _sweep_lowpass(right, cutoff, 0.25) * shape * 0.15
    bell = np.zeros_like(t)
    _place(bell, _bell(root * 4, 0.6) * 0.18, 0.03)
    sound = _stereo(_taper(thump * 0.6 + slap + bell, 0.2), (_taper(left, 0.2), _taper(right, 0.2)))
    sound = np.tanh(2.2 * sound / np.abs(sound).max())     # driven a little, so it's loud without a sharp peak
    return _finish(_reverb(sound, 0.7, 0.16, 6000), -11, -1)


def _gavel():
    """Sold: the gavel coming down on the block, a hard wooden crack with the room behind it."""
    seconds = 0.5
    t = _axis(seconds)
    body = _osc(170 + 110 * np.exp(-t / 0.006)) * _env(len(t), 0.0004, 0.08) * 0.6   # weight a small speaker keeps
    body += _biquad(_noise(seconds, 151), "bp", 650, 1.1) * _env(len(t), 0.0003, 0.035) * 2.4
    crack = _biquad(_noise(seconds, 152), "hp", 2500) * _env(len(t), 0.0002, 0.004) * 1.2
    # Driven hard, so the sale lands at least as loud as the bids before it.
    out = np.tanh(3.5 * (body + crack) / np.abs(body + crack).max())
    return _finish(_reverb(_stereo(_taper(out)), 0.7, 0.18, 5000), -11, -1)


# ── Cash Out ────────────────────────────────────────────────────────────────
def _clink(freq, seed, seconds=0.35, level=1.0):
    """One coin striking another: a metal disc's inharmonic ring, very short, on a tiny tick."""
    t = _axis(seconds)
    ring = np.zeros_like(t)
    for ratio, amp, tau in ((1.0, 1.0, 0.07), (1.51, 0.7, 0.05), (2.24, 0.5, 0.035), (3.02, 0.3, 0.02)):
        ring += amp * _osc(freq * ratio, seconds) * _env(len(t), 0.0003, tau)
    tick = _biquad(_noise(seconds, seed), "hp", 5000) * _env(len(t), 0.0002, 0.003) * 0.6
    return _taper((ring * 0.5 + tick) * level, 0.05)


COINS_STEPS = 17        # coins_1 to coins_17: a deal of that many coins (17 is the most an anime pays)
CASH_STEPS = 16         # cash_1 to cash_16: a pickup of that many; a bigger one, a shower by then, sounds like 16
def _coin_run(times):
    """Coins landing on the players' rows at these times, rolling in like Higher or Lower's counter: a counter's tick
    and a little clink for each, gliding up in pitch as the shares fill, over a swell that rises with them; then a
    bell and a sparkle as the last one lands and the shares are in."""
    first, last = times[0], times[-1]
    seconds = last + 1.0
    total = np.zeros(int(seconds * RATE))
    rng = np.random.default_rng(221)
    n = int(0.03 * RATE)
    for index, at in enumerate(times):
        rise = index / max(len(times) - 1, 1)
        tick = _osc(1100 * 2 ** (rise * 0.75), 0.03) * _env(n, 0.0003, 0.007) * 0.5
        tick += _biquad(_noise(0.03, 230 + index % 16), "hp", 2500) * _env(n, 0.0002, 0.0025) * 0.5
        _place(total, tick * (0.9 + 0.6 * rise), at)
        _place(total, _clink(rng.uniform(2800, 3800), 222 + index % 8, level=0.45), at)
    if last > first:
        span = last - first
        t = _axis(span)
        swell = _osc(220 * 2 ** (t / span), shape="saw")
        _place(total, _taper(_biquad(swell, "lp", 900) * (0.3 + 0.7 * (t / span) ** 2) * 0.06, 0.05), first)
    _place(total, _bell(_note("E7"), 0.9) * 0.2, last)
    t = _axis(seconds)
    sparkle = _biquad(_noise(seconds, 240), "hp", 7000) * np.exp(-np.maximum(t - last, 0) / 0.25) * (t >= last) * 0.07
    return _taper(total + sparkle, 0.2)


def _coins(count):
    """A fit's coins dealt round the players who stayed: the two bells as it lands, then a clink for each coin as it
    reaches its player, in time with the board."""
    from _app_scripts.queue_round.cash_out_stage import coin_landings

    run = _coin_run(coin_landings("deal", count))
    bells = _right_bells() * 1.6          # the fit's bells lead; the coins roll in under them
    total = np.zeros(max(len(run), len(bells)))
    total[:len(bells)] += bells
    total[:len(run)] += run
    return _finish(_reverb(_stereo(_taper(total, 0.2)), 0.8, 0.2, 7000), -14, -1)


def _cash_pickup(count):
    """Players cashing out: the till, then a clink for each coin they pick up off the path as it reaches them."""
    from _app_scripts.queue_round.cash_out_stage import coin_landings

    run = _coin_run(coin_landings("pickup", count))
    till = _till()
    total = np.zeros(max(len(run), len(till)))
    total[:len(till)] += till
    total[:len(run)] += run
    return _finish(_reverb(_stereo(_taper(total, 0.2)), 0.8, 0.18, 6500), -14, -1)


def _cash():
    return _finish(_reverb(_stereo(_taper(_till())), 0.8, 0.18, 6500), -14, -1)


def _till():
    """Cashing out: a till's ka-ching, the lever's clack and the drawer's bell, with a few coins in it."""
    seconds = 1.3
    t = _axis(seconds)
    total = np.zeros_like(t)
    clack = _biquad(_noise(seconds, 191), "bp", 1500, 1.2) * _env(len(t), 0.0003, 0.02) * 2.0
    clack += _osc(240 + 120 * np.exp(-t / 0.008)) * _env(len(t), 0.0005, 0.03) * 0.6
    total += clack
    bell = np.zeros(int(1.1 * RATE))
    for ratio, amp, tau in ((1.0, 1.0, 0.5), (2.76, 0.4, 0.25), (5.4, 0.2, 0.1)):
        bell += amp * _osc(_note("C#7") * ratio, 1.1) * _env(len(bell), 0.0006, tau)
    _place(total, _taper(bell * 0.32, 0.3), 0.09)
    for index, at in enumerate((0.13, 0.19, 0.24)):
        _place(total, _clink(3000 + 300 * index, 195 + index, level=0.5), at)
    return total


def _bust():
    """The bust: the strike's dark stab, under a cave-in, a deep boom and a rumble, rocks clattering down."""
    seconds = 2.2
    t = _axis(seconds)
    # Driven hard, so its overtones carry the boom up to where a small speaker plays.
    boom = np.tanh(4.0 * _osc(45 + 110 * np.exp(-t / 0.05)) * _env(len(t), 0.002, 0.4)) * 0.45
    rumble = _biquad(_biquad(_noise(seconds, 201), "lp", 700), "hp", 60) * _env(len(t), 0.03, 0.55, hold=0.15) * 1.4
    debris = np.zeros_like(t)
    rng = np.random.default_rng(202)
    for index in range(18):
        at = 0.08 + rng.uniform(0, 1.1) ** 1.4
        hit = _biquad(_noise(0.12, 210 + index), "bp", rng.uniform(500, 1600), 1.4)
        hit = hit * _env(len(hit), 0.0004, 0.02) * rng.uniform(0.4, 1.0) * (1.2 - at / 1.6)
        _place(debris, _taper(hit, 0.02), at)
    ground = _stereo(_taper(boom + rumble + debris * 2.2, 0.3))
    stab = _ban()
    total = np.zeros((max(len(ground), len(stab)), 2))
    total[:len(ground)] += ground
    total[:len(stab)] += stab * 1.1
    return _finish(_reverb(total, 1.4, 0.26, 3500), -11, -1)


# ── Not This Year ───────────────────────────────────────────────────────────
_CLINK = ("C6", "D6", "E6", "F#6", "G#6", "A#6", "C7", "D7", "E7", "F#7", "G#7", "A#7")     # whole tones, climbing
CLINK_STEPS = len(_CLINK)       # clink_1 to clink_12: the pile's size after the pass; past that, the top one
GRAB_STEPS = 12                 # grab_1 to grab_12: chips swept up (or counted out); more sounds like 12
THUD_STEPS = 3                  # thud_1 to thud_3: a lone card landing, heavier the dearer its year


def _chip_clink(step):
    """A pass: a chip dropped onto the pile, a whole tone higher for each chip already on it, so a string of passes
    sounds like it's building to something. A small thud of the pile under the coin's ring."""
    seconds = 0.5
    freq = _note(_CLINK[min(step, CLINK_STEPS) - 1])
    t = _axis(seconds)
    ring = _clink(freq, 260 + step, seconds, level=1.0)
    ring += _clink(freq * 1.5, 270 + step, seconds, level=0.35)      # a second chip on the pile answering
    thud = _osc(180 + 90 * np.exp(-t / 0.01)) * _env(len(t), 0.0005, 0.03) * 0.35
    out = ring + thud
    out = _taper(np.tanh(2.6 * out / np.abs(out).max()), 0.1)    # driven a little, so a small chip still carries
    return _finish(_reverb(_stereo(out), 0.5, 0.14, 7500), -13, -1)


def _grab(count):
    """A take: the pile swept up into the taker's hand, a quick rattle of the chips sliding together, a clink for
    each (crowded together for a big pile), then the hand closing on them. Over in under 0.6 s, before the year rolls."""
    count = max(1, min(count, GRAB_STEPS))
    seconds = 0.6
    total = np.zeros(int(seconds * RATE))
    rng = np.random.default_rng(280)
    span = min(0.32, 0.04 * count)
    for index in range(count):
        at = span * (index / max(count - 1, 1)) ** 0.8      # the first chip on the cue, as the hand reaches the pile
        _place(total, _clink(rng.uniform(2600, 3900), 281 + index, 0.25, level=0.8 if index == 0 else 0.55), at)
    slide = _biquad(_noise(seconds, 300), "bp", 3200, 0.8) * _env(len(total), 0.01, 0.12, hold=span) * 0.25
    t = _axis(seconds)
    close = _osc(150 + 60 * np.exp(-t / 0.01)) * _env(len(t), 0.0005, 0.04) * 0.5
    closing = np.zeros_like(total)
    _place(closing, close[:int(0.2 * RATE)], 0.06 + span)
    return _finish(_reverb(_stereo(_taper(total + slide + closing, 0.05)), 0.5, 0.12, 7000), -13, -1)


def _odometer_tick(seed, level):
    n = int(0.02 * RATE)
    tick = _biquad(_noise(0.02, seed), "bp", 2400, 2.0) * _env(n, 0.0002, 0.003)
    return tick * level


def _year_roll():
    """The year rolling in on the plate: a clack as it starts, an odometer's fast ticks while the digits spin, a solid
    click as each of the first three lands, then a bright hit as the last one does (timed to the screen: 0.3, 0.6, 0.9,
    1.2 s)."""
    seconds = 2.0
    total = np.zeros(int(seconds * RATE))
    lands = (0.3, 0.6, 0.9, 1.2)
    start_t = _axis(0.12)
    start = _osc(700 + 500 * np.exp(-start_t / 0.004)) * _env(len(start_t), 0.0003, 0.015) * 0.6
    start += _biquad(_noise(0.12, 330), "bp", 2000, 1.2) * _env(len(start_t), 0.0002, 0.012) * 1.1
    _place(total, start, 0.0)
    at = 0.0
    index = 0
    while at < lands[-1] - 0.02:
        _place(total, _odometer_tick(320 + index % 12, 0.35 + 0.25 * (at / lands[-1])), at)
        at += 0.045
        index += 1
    t = _axis(0.15)
    for number, land in enumerate(lands[:-1]):
        click = _osc(900 + 200 * number, 0.15) * _env(len(t), 0.0003, 0.02) * 0.5
        click += _biquad(_noise(0.15, 340 + number), "bp", 1800, 1.5) * _env(len(t), 0.0002, 0.01) * 0.9
        _place(total, click, land)
    hit_t = _axis(0.8)
    hit = _osc(160 * np.exp(-hit_t / 0.08) + 70) * _env(len(hit_t), 0.0005, 0.12) * 0.7
    hit += _biquad(_noise(0.8, 350), "bp", 1200, 0.9) * _env(len(hit_t), 0.0003, 0.03) * 1.2
    _place(total, hit, lands[-1])
    _place(total, _bell(_note("A6"), 0.8) * 0.35, lands[-1])
    return _finish(_reverb(_stereo(_taper(total, 0.2)), 0.8, 0.16, 6500), -12, -1)


def _run():
    """A run: the card sliding in behind its run with a latch's two clicks, then the two bells of a right answer."""
    seconds = 1.8
    total = np.zeros(int(seconds * RATE))
    t = _axis(0.12)
    for index, at in enumerate((0.0, 0.07)):
        latch = _biquad(_noise(0.12, 360 + index), "bp", 2600 - 500 * index, 2.0) * _env(len(t), 0.0002, 0.012) * 1.4
        latch += _osc(1400 - 300 * index, 0.12) * _env(len(t), 0.0003, 0.015) * 0.3
        _place(total, latch, at)
    _place(total, _right_bells(), 0.14)
    return _finish(_reverb(_stereo(_taper(total, 0.2)), 0.9, 0.18, 7000), -11, -1)


def _thud(weight):
    """A lone card landing in a collection: a card slapped down on a table, deeper and heavier the dearer its year
    (1: a light tap, 3: a heavy thump). Not a bad sound, just weight: a lone card is a fair choice."""
    weight = max(1, min(weight, THUD_STEPS))
    seconds = 0.6 + 0.15 * weight
    t = _axis(seconds)
    pitch = (210, 150, 105)[weight - 1]
    body = _osc(pitch + pitch * 0.8 * np.exp(-t / 0.012)) * _env(len(t), 0.0005, 0.05 + 0.03 * weight) * (0.55 + 0.1 * weight)
    # The table's knock, well above the body: what a small speaker keeps of the weight.
    knock = _osc(480 - 40 * weight + 300 * np.exp(-t / 0.01)) * _env(len(t), 0.0005, 0.03 + 0.01 * weight) * 0.45 * weight
    slap = (_biquad(_noise(seconds, 370 + weight), "bp", 900 - 150 * weight, 1.0) * _env(len(t), 0.0003, 0.02)
            * (1.1 + 0.4 * weight))
    body = body + knock
    out = np.tanh((1.5 + weight) * (body + slap) / np.abs(body + slap).max())
    return _finish(_reverb(_stereo(_taper(out)), 0.6, 0.14, 4500), -12, -1)


_BUILD = {
    "go": _go, "ban": _ban, "result": _result, "stamp": _stamp, "real_stamp": _real_stamp,
    "right": _right, "nobody": _nobody,
    "clue": _clue, "card_up": _card_up, "storyteller_card": _storyteller_card,
    "slot_right": _slot_right, "slot_close": _slot_close, "slot_none": _slot_none,
    "count": _count, "higher": lambda: _direction(True), "lower": lambda: _direction(False),
    "accuse": _accuse, "caught": _caught, "cleared": _cleared, "sneaky": _sneaky,
    "win": _win, "sweep": _sweep, "tie": _tie,
    "hint": _hint, "tada": _tada,
    "gavel": _gavel,
    "cash": _cash, "bust": _bust,
    "year_roll": _year_roll, "run": _run,
}
NAMES = ("tick_5", "tick_4", "tick_3", "tick_2", "tick_1", *_BUILD, *(f"got_it_{place}" for place in range(1, GOT_IT_STEPS + 1)),
         *(f"bid_{step}" for step in range(1, BID_STEPS + 1)),
         *(f"coins_{count}" for count in range(1, COINS_STEPS + 1)),
         *(f"cash_{count}" for count in range(1, CASH_STEPS + 1)),
         *(f"clink_{step}" for step in range(1, CLINK_STEPS + 1)),
         *(f"grab_{count}" for count in range(1, GRAB_STEPS + 1)),
         *(f"thud_{weight}" for weight in range(1, THUD_STEPS + 1)))


def build(name):
    """An effect's samples: stereo floats at RATE. A countdown number is tick_<number>; Fan Art's right guesses are
    got_it_<place>; Bidding War's bids are bid_<raise>; Cash Out's deals are coins_<coins> and its pickups
    cash_<coins>; Not This Year's passes are clink_<chips on the pile>, its takes grab_<chips> and its lone cards
    thud_<weight>."""
    if name.startswith("tick_"):
        return _tick(int(name[5:]))
    if name.startswith("got_it_"):
        return _got_it(int(name[7:]))
    if name.startswith("bid_"):
        return _bid(int(name[4:]))
    if name.startswith("coins_"):
        return _coins(int(name[6:]))
    if name.startswith("cash_"):
        return _cash_pickup(int(name[5:]))
    if name.startswith("clink_"):
        return _chip_clink(int(name[6:]))
    if name.startswith("grab_"):
        return _grab(int(name[5:]))
    if name.startswith("thud_"):
        return _thud(int(name[5:]))
    return _BUILD[name]()


# ── made once, ahead of time ────────────────────────────────────────────────
_pcm = {}
_pcm_lock = threading.Lock()


def _wav(name):
    """The effect as a 16-bit stereo WAV, made once (whichever thread asks first)."""
    with _pcm_lock:
        if name not in _pcm:
            data = BytesIO()
            with wave.open(data, "wb") as wav:
                wav.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
                wav.writeframes((np.clip(build(name), -1, 1) * 32767).astype("<i2").tobytes())
            _pcm[name] = data.getvalue()
        return _pcm[name]


def warm_up(names):
    """Make a board's effects in the background, so the first one it plays doesn't hold up its frame."""
    names = [name for name in names if name not in _pcm]
    if not names:
        return

    def work():
        for name in names:
            try:
                _wav(name)
            except Exception:
                from core.app_logging import log_exception
                log_exception(f"Party sound {name} couldn't be made")

    threading.Thread(target=work, name="party-sounds", daemon=True).start()


@cache
def _sound(name):
    """The effect as a pygame Sound. A WAV lets SDL convert it to the active mixer format."""
    return pygame.mixer.Sound(file=BytesIO(_wav(name)))


def play_once(name):
    """Play an effect once away from a party board (Bingo cards' finished card over a regular theme), at the party
    effects volume."""
    if not pygame.mixer.get_init():
        return
    from _app_scripts.toggles.audio_toggles import mixer_volume

    volume = mixer_volume() * state.controls.party_effects_volume
    if volume <= 0:
        return
    sound = _sound(name)
    sound.set_volume(volume)
    sound.play()


class PartySounds:
    def __init__(self, names=()):
        """names: the effects this board can play, made ahead in the background."""
        self.last_cue = None
        self.playing = None
        warm_up(names)

    def update(self, scene, cue, quiet):
        """Play a visible beat once, including when the board repaints or the volume changes. cue is (the effect's
        name, which beat), so a beat that repeats within a scene (each countdown number, each title's stamp) plays
        each time."""
        key = (scene, cue) if cue else None
        new = cue is not None and key != self.last_cue
        self.last_cue = key
        if not new and self.playing is None:
            return
        if not pygame.mixer.get_init():
            self.playing = None
            return
        from _app_scripts.toggles.audio_toggles import mixer_volume

        volume = 0 if quiet else mixer_volume() * state.controls.party_effects_volume
        if volume <= 0:
            self.stop()
            return
        if new:
            self.stop()
            try:
                self.playing = _sound(cue[0])
            except Exception:       # a missing effect never holds up the board
                from core.app_logging import log_exception
                log_exception(f"Party sound {cue[0]} couldn't be played")
                return
            self.playing.set_volume(volume)
            self.playing.play()
        elif self.playing.get_num_channels():
            self.playing.set_volume(volume)
        else:
            self.playing = None

    def stop(self):
        if self.playing is not None:
            if pygame.mixer.get_init():
                self.playing.stop()
            self.playing = None
