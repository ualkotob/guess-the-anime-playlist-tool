"""Majority's prompts: reading the list, which anime fit each one, and which three to offer each round.

The list is plain text in majority_prompt_list.py. A prompt played on a playlist isn't offered there again
until every prompt has been played there (kept with the playlist, like the lightning rounds' history). Across
the whole program, prompts played least often anywhere are offered first, so a host playing with several
groups meets new prompts for as long as possible.
"""

from collections import Counter
from dataclasses import dataclass, field
import json
import os
import random
import re


HISTORY_KEY = "majority_history"        # in the playlist: prompts played on it, oldest first
GLOBAL_HISTORY = os.path.join("config", "majority_prompt_history.json")    # {"counts": {prompt: plays}}
TAG_RANK = 60           # an AniList tag counts when AniList ranks it at least this much (and it's no spoiler)
FIT_MINIMUM = 3         # franchises in the playlist a prompt needs to count as fitting it
EXAMPLES = 4            # the best-known franchises kept for each prompt that fits, for the lobby's sample
KEEP_ON_RESET = 20      # once every prompt has been played on a playlist, the latest ones still rest this long
KINDS = ("tag", "theme", "genre", "demographic", "studio", "source", "type", "episodes")


@dataclass(frozen=True)
class Prompt:
    text: str
    section: str
    rule: tuple = ()        # alternatives, each a tuple of must-haves (kind, value); () for a hand-written prompt

    @property
    def key(self):
        return prompt_key(self.text)


def prompt_key(text):
    """A prompt's identity in the history: its words, ignoring case and spacing."""
    return " ".join(str(text).casefold().split())


def _parse_rule(text, line_number):
    alternatives = []
    for alternative in text.split(";"):
        musts = []
        for must in alternative.split("&"):
            kind, sep, value = must.partition(":")
            kind, value = kind.strip().casefold(), value.strip()
            if not sep or kind not in KINDS or not value:
                raise ValueError(f"Prompt list line {line_number}: can't read “{must.strip()}”")
            if kind == "episodes" and not re.fullmatch(r"\d+\+", value):
                raise ValueError(f"Prompt list line {line_number}: episodes needs a number and a +, like 100+")
            musts.append((kind, value.casefold()))
        alternatives.append(tuple(musts))
    return tuple(alternatives)


def parse(text):
    """The prompts in the list's text, in order; a line that can't be read raises ValueError."""
    prompts, section, seen = [], "Prompts", set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip() or section
            continue
        words, sep, rule = line.partition("|")
        words = " ".join(words.split())
        if not words or prompt_key(words) in seen:
            continue
        seen.add(prompt_key(words))
        prompts.append(Prompt(words, section, _parse_rule(rule, number) if sep else ()))
    return prompts


def load_prompts():
    from _app_scripts.queue_round.majority_prompt_list import PROMPTS
    return parse(PROMPTS)


# ── which anime fit ──────────────────────────────────────────────────────
def facets(mal_data, anilist_data=None):
    """What a prompt's rule can ask of an anime: {(kind, value)} and its episode count."""
    found = set()
    for kind, name in (("theme", "themes"), ("genre", "genres"), ("demographic", "demographics"),
                       ("studio", "studios")):
        for value in mal_data.get(name) or ():
            found.add((kind, str(value).casefold()))
    for kind in ("source", "type"):
        if mal_data.get(kind):
            found.add((kind, str(mal_data[kind]).casefold()))
    for tag in (anilist_data or {}).get("tags") or ():
        if isinstance(tag, dict) and not tag.get("spoiler") and (tag.get("rank") or 0) >= TAG_RANK and tag.get("name"):
            found.add(("tag", str(tag["name"]).casefold()))
    try:
        episodes = int(mal_data.get("episodes") or 0)
    except (TypeError, ValueError):
        episodes = 0
    return found, episodes


def fits(prompt, found, episodes):
    """Whether an anime with these facets fits the prompt's rule (a hand-written prompt fits nothing)."""
    for alternative in prompt.rule:
        if all(episodes >= int(value[:-1]) if kind == "episodes" else (kind, value) in found
               for kind, value in alternative):
            return True
    return False


def fit_examples(prompts, anime, most=EXAMPLES):
    """{prompt key: up to most of anime (in order, as (facets, card)) that fit it}, for prompts with a rule that at
    least FIT_MINIMUM fit."""
    found = {}
    for prompt in prompts:
        if prompt.rule:
            fitting = [card for (facts, episodes), card in anime if fits(prompt, facts, episodes)][:most]
            if len(fitting) >= FIT_MINIMUM:
                found[prompt.key] = fitting
    return found


def playlist_fit(prompts, anime_facets):
    """{prompt key: how many of the playlist's franchises fit it}, for prompts with a rule."""
    counts = Counter()
    for found, episodes in anime_facets:
        for prompt in prompts:
            if prompt.rule and fits(prompt, found, episodes):
                counts[prompt.key] += 1
    return counts


# ── history ──────────────────────────────────────────────────────────────
def load_global_counts(path=GLOBAL_HISTORY):
    try:
        with open(path, encoding="utf-8") as file:
            counts = json.load(file).get("counts", {})
    except (OSError, ValueError, AttributeError):
        return Counter()
    return Counter({str(key): value for key, value in counts.items() if type(value) is int and value > 0})


def save_global_count(key, path=GLOBAL_HISTORY):
    """Count one more play of a prompt anywhere in the program."""
    from _app_scripts import utils

    counts = load_global_counts(path)
    counts[key] += 1
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    utils._atomic_json_write(path, {"counts": dict(counts)}, indent=1)


def record_play(playlist, key):
    """Note a played prompt in the playlist (saved with it, like the lightning history)."""
    history = playlist.get(HISTORY_KEY)
    if not isinstance(history, list):
        history = playlist[HISTORY_KEY] = []
    if key in history:
        history.remove(key)
    history.append(key)


# ── offering ─────────────────────────────────────────────────────────────
@dataclass
class PromptPool:
    """The prompts a game offers from: three a round, from different sections where it can."""
    prompts: list
    fit: Counter = field(default_factory=Counter)       # prompt key -> franchises in the playlist that fit it
    played_here: list = field(default_factory=list)     # played on this playlist, oldest first
    played_anywhere: Counter = field(default_factory=Counter)
    rng: random.Random = field(default_factory=random.Random)
    examples: dict = field(default_factory=dict)        # prompt key -> the best-known anime that fit it, for the lobby

    def __post_init__(self):
        self.played_here = list(self.played_here)
        self.offered = set()        # offered this game: not offered again in it

    def _fits(self, prompt):
        return not prompt.rule or self.fit[prompt.key] >= FIT_MINIMUM

    def _candidates(self, avoid=frozenset()):
        resting = set(self.played_here) | self.offered | avoid
        fresh = [prompt for prompt in self.prompts if prompt.key not in resting]
        if not any(self._fits(prompt) for prompt in fresh):
            # Every prompt that suits this playlist has been played here: start over, but let the latest rest.
            del self.played_here[:-KEEP_ON_RESET]
            resting = set(self.played_here) | self.offered | avoid
            fresh = [prompt for prompt in self.prompts if prompt.key not in resting]
        fitting = [prompt for prompt in fresh if self._fits(prompt)]
        return fitting, [prompt for prompt in fresh if not self._fits(prompt)]

    def offer(self, count=3, avoid=()):
        """Up to count prompts: each from a different section where possible, the least played anywhere
        first, and ones that suit the playlist before ones that don't. None of avoid (keys): a re-roll's old
        ones."""
        avoid = frozenset(avoid)
        fitting, others = self._candidates(avoid)
        if len(fitting) + len(others) < count:      # a long game has offered nearly everything: offer again
            self.offered.clear()
            fitting, others = self._candidates(avoid)
        chosen = []
        for pool in (fitting, others):
            pool = [prompt for prompt in pool if prompt not in chosen]
            self.rng.shuffle(pool)
            pool.sort(key=lambda prompt: self.played_anywhere[prompt.key])
            sections = list(dict.fromkeys(prompt.section for prompt in pool))
            self.rng.shuffle(sections)
            taken = {prompt.section for prompt in chosen}
            for section in sections:        # the least played prompt of each section not offered yet
                if len(chosen) == count:
                    break
                if section not in taken:
                    chosen.append(next(prompt for prompt in pool if prompt.section == section))
                    taken.add(section)
            for prompt in pool:             # fewer sections than prompts wanted: fill from the rest
                if len(chosen) == count:
                    break
                if prompt not in chosen:
                    chosen.append(prompt)
        self.rng.shuffle(chosen)
        self.offered.update(prompt.key for prompt in chosen)
        return chosen

    def played(self, prompt):
        """A prompt was picked: it rests on this playlist, and counts as played once more anywhere."""
        if prompt.key in self.played_here:
            self.played_here.remove(prompt.key)
        self.played_here.append(prompt.key)
        self.played_anywhere[prompt.key] += 1
