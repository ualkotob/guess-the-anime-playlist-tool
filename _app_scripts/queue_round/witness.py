"""Witness in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group, with the main and supporting
characters its AniList entry pictures (AniList's face-and-shoulders close-ups suit a lineup; a character without a
picture of their own is left out). The game keeps the anime, characters and questions it used in the playlist's
history, so the next game on it starts with fresh ones.

The usual background music plays while the witness chooses and the others cut. A spotlit portrait's theme takes
over and carries on through the case; the target's plays at the end, with the info popup.
"""

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.party_session import PartyMode, PartySession
from _app_scripts.queue_round.witness_game import LINEUP, TITLE, Game, Settings, Suspect
from _app_scripts.queue_round.witness_stage import Stage


BANNER = "banners/witness_round.webp"      # drawn by tools/build_witness_banner.py
BADGE = "\U0001F50E"        # scoreboard badge for the witness
ROLES = ("MAIN", "SUPPORTING")


def _points(value):
    return f"{value} PT" if value == 1 else f"{value} PTS"


def _coming_up():
    settings = MODE.settings
    return ("A lineup of 12 anime characters. One player, the witness, secretly knows the target and answers four\n"
            "yes-or-no questions about them. Everyone else selects their most likely suspects to keep: "
            "8, then 5, then 3, before naming the target.\n\n"
            f"Each completed selection with the target kept: {_points(settings.safe)} · naming the target: "
            f"{_points(settings.named)}\nWitness: {_points(settings.witness)} per 25% of guessers who name the target, rounded up")


def _picture(url):
    """A character's own picture: AniList's placeholder doesn't count."""
    return (isinstance(url, str) and url.startswith("https://")
            and not url.rsplit("/", 1)[-1].startswith("default."))


def _build_deck(source, ranges):
    """The pictured main and supporting characters of the playlist's anime, one anime per franchise, each in its
    popularity group (on the deck worker)."""
    anilist = state.metadata.anilist_metadata
    cards = []
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        anilist_id = data.get("anilist")
        details = anilist.get(str(anilist_id)) if anilist_id else None
        if not isinstance(details, dict):
            continue
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        group = f"mal:{mal}" if mal else f"title:{title.casefold()}"
        tier = party_session.tier_of(data, ranges)
        seen = set()
        for character in details.get("characters") or []:
            if not isinstance(character, dict) or character.get("role") not in ROLES:
                continue
            name = " ".join(str(character.get("name") or "").split())
            if not name or name.casefold() in seen or not _picture(character.get("image")):
                continue
            seen.add(name.casefold())
            cards.append(Suspect(f"char:{group}:{name.casefold()}", name, character["image"], title, group,
                                 tuple(themes), entry, tier))
    return cards


def _anime_count(cards):
    return len({card.group for card in cards})


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "witness"
    LOG_PHASES = ("reveal", "lineup_reveal", "recap", "finished")
    HISTORY = "witness"     # the anime, characters and questions used: the next game on this playlist starts fresh
    BADGE = ("witness", BADGE)

    def _info_card(self, view):
        return view.get("playing") if view["phase"] in ("spotlight", "verdict", "return", "reveal", "lineup_reveal") else None

    def _clip_span(self, view):
        # A spotlit theme carries on through the rest of the case: start it early enough to last.
        settings = self.game.settings
        return max(super()._clip_span(view), 2 * settings.cut + settings.ask + settings.guess + settings.reveal)

    def _preload_cards(self):
        view = self.game.view(0)
        return [*view["lineup"], *([view["secret"]] if view.get("secret") else [])]


POINTS = "Points:"
MODE = PartyMode(
    key="witness", title=TITLE, settings=Settings, version=1, old_defaults={},
    labels={"ask": "The witness picks a question and answers it (seconds, once everyone's waiting)",
            "cut": "Narrow the suspect list (seconds)",
            "guess": "Name the target (seconds)",
            "verdict": "Show a spotlit character's verdict (seconds, after a pause for suspense)",
            "reveal": "Show the target at the end of a case, with its theme (seconds)",
            "names": "Show the characters' names and anime during the case",
            "rounds": "Cases per game: one witness each (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "safe": f"{POINTS} each completed selection with the target still in the shortlist",
            "named": f"{POINTS} naming the target",
            "witness": f"{POINTS} the witness, per 25% of guessers who name the target (rounded up)"},
    limits={"ask": (10, 300), "cut": (10, 300), "guess": (10, 300), "verdict": (2, 20), "reveal": (3, 60),
            "names": (0, 1), "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1),
            "safe": (0, 10), "named": (0, 10), "witness": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: LINEUP, requirement="anime with AniList character pictures (one per franchise)",
    count=_anime_count, count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "names"),
)
SETTINGS_VERSION = MODE.version

queued, queue_pending, active, finished, playing = MODE.queued, MODE.queue_pending, MODE.active, MODE.finished, MODE.playing
clear_queue, toggle_queue, open_settings = MODE.clear_queue, MODE.toggle_queue, MODE.open_settings
settings_config, load_settings = MODE.settings_config, MODE.load_settings
start, resume_playback, dismiss = MODE.start, MODE.resume_playback, MODE.dismiss
pause, advance, finish, close_window, click = MODE.pause, MODE.advance, MODE.finish, MODE.close_window, MODE.click


def __getattr__(name):
    if name == "_session":      # the running session, for tools poking at a live game
        return MODE._session
    raise AttributeError(name)
