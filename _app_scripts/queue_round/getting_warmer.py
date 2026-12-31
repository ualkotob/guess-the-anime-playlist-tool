"""Getting Warmer in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime with AniList tags, one per franchise, each in its popularity group: the Clue Giver
chooses from one of each group. Guesses can be any anime the answer search finds; the tag sentences draw on the
AniList tags of the answer and of whatever's been guessed, indexed here when the deck is built.
"""

from core.game_state import state
from _app_scripts.queue_round import majority_search, party_history, party_session
from _app_scripts.queue_round.fan_art import _franchises
from _app_scripts.queue_round.getting_warmer_game import DECK_MINIMUM, TITLE, Card, Game, Settings, band_text
from _app_scripts.queue_round.getting_warmer_stage import Stage
from _app_scripts.queue_round.getting_warmer_tags import anilist_tags
from _app_scripts.queue_round.party_session import PartyMode, PartySession


BANNER = "banners/getting_warmer_round.webp"      # drawn by tools/build_getting_warmer_banner.py
THERMOMETER_BADGE = "\U0001F321"     # scoreboard badge for the Clue Giver
MIN_TAGS = 2                         # AniList tags an anime needs to be the secret: the tag clues lean on them
_tag_index = {}                      # anime id ("mal:…" / "al:…") -> its AniList tags, rebuilt with each deck


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    seconds = band_text(settings.guess / max(1, settings.solver))
    band = "1 second" if seconds == 1 else f"{seconds} seconds"
    hinted = ", 1 once the title hints show" if settings.hints and settings.solver > 1 else ""

    return ("One player secretly picks an anime and prepares the first clue. Everyone else guesses at once.\n"
            "Clues say what it is or has, or compare it with a guess. Rarer clues from half time.\n\n"
            f"Right guess in the first {band}: {points(settings.solver)} each to the guesser and the Clue Giver, "
            f"1 less every {band}{hinted}\n"
            f"Medium or hard: guesser +{settings.solver_medium} / +{settings.solver_hard}, Clue Giver "
            f"+{settings.medium} / +{settings.hard} · Most guesses used: {points(settings.helper)}")


def _index_tags():
    """Every anime AniList knows, by both its ids, with its tags (on the deck worker)."""
    index = {}
    for anilist_id, entry in (state.metadata.anilist_metadata or {}).items():
        tags = anilist_tags(entry)
        if not tags[1]:
            continue
        index[f"al:{anilist_id}"] = tags
        if entry.get("mal_id"):
            index[f"mal:{entry['mal_id']}"] = tags
    return index


def _tags_of(anime_id):
    return _tag_index.get(anime_id)


def _build_deck(source, ranges):
    """The playlist's anime with AniList tags, one per franchise, each in its popularity group (on the deck worker).
    They're all guessable, even ones the search would otherwise hide."""
    global _tag_index
    from _app_scripts.file.metadata import metadata_display

    majority_search.CATALOG.warm()          # the guess search's index, ready before anyone types
    _tag_index = index = _index_tags()
    cards, allowed = [], set()
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        mal = str(data.get("mal") or data.get("mal_id") or "")
        if not mal:
            continue
        allowed.add(f"mal:{mal}")
        anilist = str(data.get("anilist") or "")
        strong, near = index.get(f"al:{anilist}") or index.get(f"mal:{mal}") or ({}, frozenset())
        if len(strong) < MIN_TAGS:
            continue
        found = majority_search.CATALOG.get(f"mal:{mal}")
        japanese = str(data.get("title") or "").strip()
        alt = found.alt if found else (japanese if japanese != title else "")
        tracks = themes or (found.tracks if found else ())
        cards.append(Card(f"mal:{mal}", found.title if found else metadata_display.get_display_title(data),
                          data["cover"], alt, _franchises(data, mal, found), tuple(tracks),
                          tracks[0] if tracks else entry, party_session.tier_of(data, ranges),
                          tuple(sorted(strong.items())), near))
    majority_search.CATALOG.allow(allowed)
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "getting_warmer"
    LOG_PHASES = ("result", "recap", "finished")
    HISTORY = "getting_warmer"      # the secret anime: the next game on this playlist offers fresh ones first
    BADGE = ("getting_warmer", THERMOMETER_BADGE)

    def _info_card(self, view):
        if view["phase"] == "guess" or (view["phase"] == "result" and view.get("answer_revealed")):
            return view.get("playing")
        return None

    def _info_data(self, card_id, entry):
        if entry:
            data = super()._info_data(card_id, entry)
            if data:
                return data
        anime = self.game.catalog.get(card_id)
        if anime is None:
            return None
        data = {"title": anime.alt or anime.title, "eng_title": anime.title, "cover": anime.cover,
                "type": anime.kind, "aired": str(anime.year) if anime.year else ""}
        if card_id.startswith("mal:"):
            from _app_scripts.queue_round.fake_title import anime_info

            return data | anime_info(card_id.removeprefix("mal:"))
        return data | {"anilist": card_id.removeprefix("al:")}

    def _preload_cards(self):
        game = self.game
        self._prepare_clip(game.card)       # its theme and cover are ready for the answer
        if game.phase == "prepare" and game.references:
            self._prepare_clip(game.references[0].id)
        return [{"cover": game.cards[game.card].cover}] if game.card else []


POINTS = "Points:"
MODE = PartyMode(
    key="getting_warmer", title=TITLE, settings=Settings,
    # After the first playtest: 2 took clues and guesses from 90 to 120 seconds; 3 raised the points; 4 brought in
    # tag sentences and points that fall with time (medium and hard became bonuses on top). 5 extended first-clue prep.
    version=6,
    old_defaults={"guess": {1: 90},     # by the version they were saved with
                  "prepare": {1: 20, 2: 20, 3: 20, 4: 20},
                  "solver": {1: 2, 2: 2, 3: 5, 4: 5, 5: 5}, "medium": {1: 3, 2: 3, 3: 5}, "hard": {1: 4, 2: 4, 3: 7},
                  "helper": {1: 1, 2: 1, 3: 2}},
    labels={"pick": "Choose an anime (seconds)", "prepare": "Prepare the first clue (seconds)",
            "guess": "Clues and guesses (seconds)",
            "result": "Show the answer, with its theme (seconds)",
            "fresh": "New sentences: how long without a clue before the Clue Giver can ask for some (seconds)",
            "reroll": "Re-roll: the Clue Giver can swap all three anime for new ones, once a round",
            "hints": "Title hints: blanks with 30 seconds left, the first letter with 10",
            "rounds": "Rounds per game: one Clue Giver each (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "solver": f"{POINTS} a quick right guess, to the guesser and the Clue Giver each (the guessing time is "
                      "cut into one step per point: 1 less each step, at least 1, and 1 once the title hints show)",
            "solver_medium": f"{POINTS} extra for the guesser, if it's a medium anime",
            "solver_hard": f"{POINTS} extra for the guesser, if it's a hard anime",
            "medium": f"{POINTS} extra for the Clue Giver, if it's a medium anime",
            "hard": f"{POINTS} extra for the Clue Giver, if it's a hard anime",
            "helper": f"{POINTS} whoever had the most guesses used in clues, if it's guessed"},
    limits={"pick": (5, 120), "prepare": (5, 120), "guess": (20, 600), "result": (3, 60), "fresh": (0, 120), "reroll": (0, 1), "hints": (0, 1),
            "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1), "solver": (0, 10),
            "solver_medium": (0, 10), "solver_hard": (0, 10), "medium": (0, 10), "hard": (0, 10), "helper": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime with cover art and AniList tags (one per franchise)",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings, majority_search.CATALOG, tags=_tags_of,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "guess"),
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
