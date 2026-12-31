"""Finds a theme's frame for Key Frame: where its part of the song starts, the second the frame appears, and the frame.

The app's own mpv does the reading (ffmpeg is optional here): it runs through the file as fast as it can and writes
tiny pictures, a dozen a second. The cuts are where one differs sharply from the last. A shot makes a good frame when
it stays up long enough to notice, isn't dark, blank or blurred, looks from its first moment like the frame shown (or near enough),
and has nothing like it anywhere else in the part, which would make a second right answer.
"""

import os
import shutil
import tempfile
from threading import Thread
import time

import numpy as np
from PIL import Image

from _app_scripts.queue_round.key_frame_game import LATE, LEAD_IN, SLACK, SNIPPET, VIDEO_LEAD, VIDEO_TAIL, Shot


FPS = 12                # small pictures a second: a cut is found to within a twelfth of one
SMALL = (64, 36)
LONGEST = 150           # seconds of a file looked through (a film's full song is longer than any opening)
STREAM_LENGTH = 50      # ...and of one that has to be downloaded
READ_LIMIT = 30.0       # seconds to read a file before making do with what there is
CUT = 14.0              # mean difference (0-255) between two pictures that makes a cut...
CUT_RATIO = 3.0         # ...when it's also this many times what's normal around it
SHORTEST = 0.8          # seconds a shot stays up
STILL_AT = (0.4, 0.25, 0.17)     # the frame is from this far into its shot: sooner when the shot moves a lot
SAME = 13.0             # mean difference under which two pictures look alike
MOVED = 34.0            # ...and over which a frame is too unlike how its shot starts
SAME_SCENE = 0.72       # how alike two pictures' shapes are (1: the same) when it's one scene, whatever its light
SOFT = 5.0              # a frame's detail, at least: under it, it's a blur
DARK, FLAT = 30.0, 20.0     # a frame's brightness and contrast, at least
EASIER = (1.0, 1.7, 2.5)    # a soft or dim video with no such frame is asked for less: these limits, this many times easier
STILL_HEIGHT = 720


def _player(**options):
    import mpv

    return mpv.MPV(config=False, aid="no", sid="no", idle="yes", untimed=True, osd_level=0, hwdec="no",
                   input_default_bindings=False, **options)


def _write_pictures(source, folder, filters, limit, stop, wanted=None, **options):
    """Run a file through mpv into numbered pictures in folder; returns once it's done, or time or stop cuts it short."""
    player = _player(vo="image", vo_image_outdir=folder, vf=f"lavfi=[{filters}]", vd_lavc_threads=4, **options)
    try:
        player.command("loadfile", source)
        ends = time.monotonic() + limit
        begun = False
        while time.monotonic() < ends and not (stop and stop.is_set()):
            time.sleep(.05)
            idle = player.idle_active
            begun = begun or not idle or bool(os.listdir(folder))      # (one picture is over between two looks)
            if begun and idle:
                break
            if wanted and len(os.listdir(folder)) > wanted:
                break
        player.command("stop")
    finally:
        done = Thread(target=player.terminate, daemon=True)
        done.start()
        done.join(3)


def read_small(source, start=0.0, length=LONGEST, stop=None):
    """The file's pictures, FPS a second from start: an array of (height, width, 3) each."""
    folder = tempfile.mkdtemp(prefix="gta-key-frame-")
    try:
        _write_pictures(source, folder, f"fps={FPS},scale={SMALL[0]}:{SMALL[1]}:flags=area", READ_LIMIT, stop,
                        vo_image_format="png", vo_image_png_compression=1, start=str(start), length=str(length))
        pictures = []
        for name in sorted(os.listdir(folder)):
            try:
                with Image.open(os.path.join(folder, name)) as picture:
                    pictures.append(np.asarray(picture.convert("RGB"), dtype=np.float32))
            except OSError:
                break           # the one it was writing when it was cut short
        return np.stack(pictures) if pictures else np.zeros((0, SMALL[1], SMALL[0], 3), np.float32)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def read_still(source, at, stop=None):
    """The file's picture at a moment, as it looks on the screen (its own shape, at most STILL_HEIGHT tall)."""
    folder = tempfile.mkdtemp(prefix="gta-key-frame-")
    try:
        height = f"trunc(min(ih,{STILL_HEIGHT})/2)*2"
        _write_pictures(source, folder, f"scale=w='trunc({height}*dar/2)*2':h='{height}',setsar=1", READ_LIMIT / 2, stop,
                        vo_image_format="png", vo_image_png_compression=1, start=str(at), frames="1")
        for name in sorted(os.listdir(folder)):
            with Image.open(os.path.join(folder, name)) as picture:
                return picture.convert("RGB")
        return None
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def find_cuts(pictures):
    """The pictures that start a new shot (the first one too)."""
    if len(pictures) < 2:
        return [0] if len(pictures) else []
    jumps = np.abs(np.diff(pictures, axis=0)).mean(axis=(1, 2, 3))
    cuts = [0]
    for index, jump in enumerate(jumps):
        around = np.concatenate((jumps[max(0, index - FPS // 2):index], jumps[index + 1:index + 1 + FPS // 2]))
        if jump >= CUT and jump >= CUT_RATIO * float(np.median(around)):
            cuts.append(index + 1)
    return cuts


def _shapes(pictures):
    """Each picture's shapes alone, its brightness and contrast evened out: two multiplied together say how alike
    they are, so a flash or a fade over a scene still counts as that scene."""
    grey = pictures.mean(axis=3).reshape(len(pictures), -1)
    grey = grey - grey.mean(axis=1, keepdims=True)
    return grey / (np.linalg.norm(grey, axis=1, keepdims=True) + 1e-6)


def _detail(light):
    """How much a picture changes from one point to the next, in its sharpest quarter."""
    steps = np.abs(np.diff(light, axis=0))[:, :-1] + np.abs(np.diff(light, axis=1))[:-1]
    return float(np.sort(steps, axis=None)[-steps.size // 4:].mean())


def _clear(span, blocked):
    return all(end <= span[0] or start >= span[1] for start, end in blocked)


def choose_shot(pictures, rng, *, offset=0.0, blocked=(), end=None):
    """(Shot, when to take its frame in the file), or None if the video has nothing that will do. offset is where the pictures start in the file, end where
    the file does; blocked is the (start, end) spans the video can't be shown in (the host's censors)."""
    if not len(pictures):
        return None
    end = offset + len(pictures) / FPS if end is None else end
    cuts, shapes = find_cuts(pictures), _shapes(pictures)
    return next(filter(None, (_choose(pictures, cuts, shapes, rng, offset, blocked, end, ease) for ease in EASIER)), None)


def _choose(pictures, cuts, shapes, rng, offset, blocked, end, ease):
    count = len(pictures)
    same, same_scene = SAME / ease, 1 - (1 - SAME_SCENE) / ease

    def away(still, low, high):
        """How unlike a frame each of these pictures is: nothing, if it's the same scene in another light."""
        apart = np.abs(pictures[low:high] - pictures[still]).mean(axis=(1, 2, 3))
        apart[shapes[low:high] @ shapes[still] > same_scene] = 0
        return apart

    shots = []
    for first, following in zip(cuts, cuts[1:] + [count]):
        length = (following - first) / FPS
        appears = offset + first / FPS
        if first == 0 or length < SHORTEST or appears + VIDEO_TAIL > end or appears - VIDEO_LEAD < 0:
            continue
        if not _clear((appears - VIDEO_LEAD, appears + VIDEO_TAIL), blocked):
            continue
        still = next((still for still in (first + round(after * FPS) for after in STILL_AT)
                      if np.abs(pictures[still] - pictures[first]).mean() < same), first + round(STILL_AT[1] * FPS))
        picture = pictures[still]
        light = picture.mean(axis=2)
        detail = _detail(light)
        if light.mean() < DARK / ease or light.std() < FLAT / ease or detail < SOFT / ease:
            continue
        moved = float(np.abs(pictures[first] - picture).mean())
        if moved > MOVED or away(still, first - 1, first)[0] < same:
            continue            # it isn't there yet as the shot starts, or it already was
        colour = float((picture.max(axis=2) - picture.min(axis=2)).mean())
        score = float(light.std()) * .6 + detail + colour * .4 + min(length, 2.0) * 10 - moved
        shots.append((score, first, following, still, appears))
    # The better half of them, in a random order, each at a random second.
    shots.sort(key=lambda shot: -shot[0])
    good = shots[:max(4, (len(shots) + 1) // 2)]
    rng.shuffle(good)
    for _score, first, following, still, appears in good + shots:
        # Every part it could be in.
        begin, finish = max(0, first - (SNIPPET + 1) * FPS), min(count, following + (SNIPPET + 1) * FPS)
        before, after = away(still, begin, first), away(still, following, finish)
        answers = list(range(1, SNIPPET + 1))
        rng.shuffle(answers)
        for answer in answers:
            start = appears - (answer - 1) - SLACK
            if start - LEAD_IN < 0 or start + SNIPPET + LATE > end:
                continue
            low = max(0, round((start - offset) * FPS))
            high = min(count, round((start + SNIPPET - offset) * FPS))
            others = np.concatenate((before[max(0, low - begin):], after[:max(0, high - following)]))
            if len(others) and others.min() < same:
                continue        # something just like it elsewhere in the part
            return Shot(round(start, 3), answer), offset + still / FPS
    return None


def find(source, rng, *, blocked=(), stop=None):
    """(Shot, its frame) for a file or a stream, or None if nothing in it will do. Takes a few seconds."""
    remote = "://" in source
    start = rng.uniform(0, 20) if remote else 0.0
    pictures = read_small(source, start, STREAM_LENGTH if remote else LONGEST, stop)
    if stop and stop.is_set():
        return None
    chosen = choose_shot(pictures, rng, offset=start, blocked=blocked)
    if chosen is None:
        return None
    shot, at = chosen
    still = read_still(source, at, stop)
    return (shot, still) if still is not None else None
