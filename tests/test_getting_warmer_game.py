import random
from collections import Counter

import pytest

from _app_scripts.queue_round.getting_warmer_game import (
    EARLY, GIVER_GRACE, GUESS_GAP, HAND, HINT_BLANKS, HINT_LETTER, NEW_PHRASES, REVEAL_AT, Card, Clue, Game, Settings,
    hint_text,
)
from _app_scripts.queue_round.getting_warmer_phrases import CARDS, KINDS, MOST, PHRASES, REST, ending, sentence
from _app_scripts.queue_round.getting_warmer_tags import (
    FRAMES, KIND, KINDS as TAG_KINDS, LABELS, NOT, WORDS, anilist_tags, broad_tags, deal_tags, sentence as tag_sentence,
)
from _app_scripts.queue_round.majority_search import Anime
from _app_scripts.queue_round.party_game import RECAP_SECONDS


ANIME = {
    "naruto": Anime("mal:20", "Naruto", "https://example.com/n.png", "series:naruto", tracks=("Naruto-OP1.webm",)),
    "shippuden": Anime("mal:1735", "Naruto Shippuden", "https://example.com/s.png", "series:naruto"),
    "bleach": Anime("mal:269", "Bleach", "https://example.com/b.png", "series:bleach"),
    "onepiece": Anime("mal:21", "One Piece", "https://example.com/o.png", "series:one piece"),
    "frieren": Anime("mal:52991", "Frieren", "https://example.com/f.png", "mal:52991", alt="Sousou no Frieren"),
    "aot": Anime("mal:16498", "Attack on Titan", "https://example.com/a.png", "series:attack on titan"),
    "spy": Anime("mal:50265", "Spy x Family", "https://example.com/x.png", "series:spy x family"),
    "kon": Anime("mal:5680", "K-On!", "https://example.com/k.png", "series:k-on"),
    "gintama": Anime("mal:918", "Gintama", "https://example.com/g.png", "series:gintama"),
    "clannad": Anime("mal:2167", "Clannad", "https://example.com/c.png", "series:clannad",
                     tracks=("Clannad-OP1.webm",), metadata_entry="Clannad-OP1.webm"),
}
DECK = ("naruto", "bleach", "onepiece", "frieren", "aot", "spy")
TIERS = {"naruto": 0, "onepiece": 0, "aot": 1, "spy": 1, "bleach": 2, "frieren": 2}
# Tags each anime counts for (genres at 100) as anilist_tags gives them, and ones it has only at a low rank. In the
# deck, Action, Adventure, Comedy, Drama, Fantasy and Super Power are broad (on two anime or more); the rest are rare.
TAGS = {
    "naruto": {"Action": 100, "Adventure": 100, "Ninja": 95, "Martial Arts": 80, "Orphan": 75, "Super Power": 70},
    "shippuden": {"Action": 100, "Adventure": 100, "Ninja": 95, "Martial Arts": 80, "Orphan": 75},
    "bleach": {"Action": 100, "Supernatural": 100, "Swordplay": 90, "Afterlife": 85, "Ghost": 70, "Super Power": 80},
    "onepiece": {"Action": 100, "Adventure": 100, "Comedy": 100, "Fantasy": 100, "Pirates": 98, "Ships": 85,
                 "Super Power": 90},
    "frieren": {"Adventure": 100, "Fantasy": 100, "Drama": 100, "Elf": 95, "Magic": 90, "Travel": 85, "Iyashikei": 70},
    "aot": {"Action": 100, "Drama": 100, "Military": 90, "Gore": 85, "Survival": 80, "Post-Apocalyptic": 75},
    "spy": {"Action": 100, "Comedy": 100, "Espionage": 95, "Found Family": 90, "Assassins": 80, "Family Life": 70},
    "kon": {"Comedy": 100, "Music": 100, "Slice of Life": 100, "Band": 95, "School Club": 90, "School": 85,
            "Cute Girls Doing Cute Things": 80},
    "gintama": {"Action": 100, "Comedy": 100, "Sci-Fi": 100, "Parody": 95, "Samurai": 90, "Aliens": 85, "Slapstick": 80},
    "clannad": {"Drama": 100, "Romance": 100, "Slice of Life": 100, "School": 90, "Family Life": 85, "Tragedy": 80},
}
NEAR = {"frieren": {"Medieval"}, "kon": {"Romance"}}
BY_ID = {anime.id: name for name, anime in ANIME.items()}


class Catalog:
    def get(self, answer_id):
        return next((anime for anime in ANIME.values() if anime.id == answer_id), None)


def near(name):
    return frozenset(TAGS[name]) | NEAR.get(name, set())


def tags_of(anime_id):
    name = BY_ID.get(anime_id)
    return (dict(TAGS[name]), near(name)) if name else None


def card(name):
    anime = ANIME[name]
    return Card(anime.id, anime.title, anime.cover, anime.alt, frozenset({anime.franchise, anime.id}), anime.tracks,
                tier=TIERS[name], tags=tuple(sorted(TAGS[name].items())), near=near(name))


def make_game(players=4, start=True, seed=3, past=None, **settings):
    game = Game([card(name) for name in DECK], Settings(**settings), Catalog(), tags=tags_of, rng=random.Random(seed),
                past=past)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, "deal": game.deal, **fields}, now)


def prepare(game, name=None, now=1):
    """The Clue Giver chooses an anime (put among the offers if it isn't one)."""
    if name and ANIME[name].id not in game.offers:
        game.offers[0] = ANIME[name].id
    index = game.offers.index(ANIME[name].id) if name else 0
    assert act(game, game.giver, now, choice=str(index))
    return game.card


def say(game, now, card_id=None, tag=None):
    """A tag clue: the given one, or the first tag on the first card that has any."""
    if card_id is None:
        card_id, tags = next((card_id, tags) for card_id, tags in game.tag_cards if tags)
        tag = tags[0]
    return act(game, game.giver, now, question=card_id, tag=tag)


def pick(game, name=None, now=1):
    """Choose a target and submit the first clue (a tag sentence), opening the guessing phase."""
    chosen = prepare(game, name, now)
    assert game.phase == "prepare"
    assert say(game, now)
    assert game.phase == "guess"
    return chosen


def guess(game, key, name, now):
    return act(game, key, now, card=ANIME[name].id)


def clue(game, name, now, phrase=None):
    """A comparison with a guess that's up."""
    reference = ANIME[name].id
    phrase = phrase or next((held for held in game.hand if reference not in game._used_with(held)), None)
    return act(game, game.giver, now, question=phrase, card=reference)


def titles(game):
    return [reference.title for reference in game.references]


def offered(game):
    return {tag for _card_id, tags in game.tag_cards for tag in tags}


# ── phrases ─────────────────────────────────────────────────────────────────
def test_every_phrase_reads_as_a_sentence_with_a_title_after_it():
    assert len(CARDS) == 18 and len(PHRASES) == 26
    assert all(len(CARDS[card]) == (2 if KINDS[card] in ("fact", "scale") else 1) for card in CARDS)
    assert len({phrase.text.casefold() for phrase in PHRASES.values()}) == len(PHRASES)
    for name, phrase in PHRASES.items():
        assert name == phrase.id and len(name) <= 64         # the web action's limit
        assert phrase.text.startswith(("It ", "Its ", "It's ")) and phrase.text == phrase.text.strip()
        assert phrase.text.split()[-1] in ("than", "of", "in", "to", "as", "from", "with", "after", "before"), phrase.text
    assert sentence(next(iter(PHRASES.values())), "K-On!").endswith("K-On!")
    assert ending("Naruto") == "." and ending("K-On!") == ""


def test_every_tag_reads_as_a_sentence_both_ways():
    assert set(KIND) == set(WORDS) and set(KIND.values()) == set(TAG_KINDS) == set(FRAMES)
    assert set(LABELS) == set(TAG_KINDS) | {NOT}
    for name in WORDS:
        assert len(name) <= 64          # the web action's limit
        for negative in (False, True):
            text = tag_sentence(name, negative)
            assert text.startswith(("It's ", "It isn't ", "Its cast ", "It involves ", "It doesn't ")), text
            assert text.endswith(".") and "  " not in text, text
    assert tag_sentence("Comedy") == "It's a comedy anime."
    assert tag_sentence("Afterlife", True) == "It isn't set in the afterlife."
    assert tag_sentence("Pirates", True) == "Its cast doesn't include pirates."
    for left_out in ("Nudity", "Ecchi", "Incest", "Time Skip", "Shounen"):
        assert left_out not in WORDS


def test_anilist_tags_count_strong_unspoiled_tags_and_remember_the_rest():
    entry = {"genres": ["Comedy", "Ecchi"], "tags": [
        {"name": "School", "rank": 90}, {"name": "Band", "rank": 40}, {"name": "Assassins", "rank": 95, "spoiler": True},
        {"name": "Nudity", "rank": 99}, {"name": "Not A Tag", "rank": 99}, "junk"]}
    strong, near_ = anilist_tags(entry)
    assert strong == {"Comedy": 100, "School": 90}
    assert near_ == {"Comedy", "School", "Band", "Assassins"}
    assert anilist_tags(None) == ({}, frozenset())


def test_broad_tags_are_on_a_share_of_the_deck_and_two_anime_at_least():
    counts = Counter({"Comedy": 60, "School": 30, "Band": 2, "Elf": 1, "Not A Tag": 99})
    assert broad_tags(counts, 1000) == {"Comedy", "School"}
    assert broad_tags(counts, 20) == {"Comedy", "School", "Band"}


def _deal(answer, *, near_=(), guessed=(), said=(), late=False, counts=None, broad=(), seed=0):
    return deal_tags(answer, frozenset(near_) | set(answer), list(guessed), set(said), late,
                     Counter(counts or {}), frozenset(broad), random.Random(seed))


def test_a_hand_is_three_kinds_and_the_not_card_with_no_tag_twice():
    broad = {"Comedy", "Action", "School", "Space", "Orphan", "Pirates", "Magic", "Gore"}
    for seed in range(40):
        cards = _deal({"Comedy": 100, "School": 90}, broad=broad, counts=dict.fromkeys(broad, 30), seed=seed)
        kinds = [card_id for card_id, _tags in cards]
        assert len(kinds) == 4 and kinds[-1] == NOT and len(set(kinds[:3])) == 3 and set(kinds[:3]) <= set(TAG_KINDS)
        everything = [tag for _card_id, tags in cards for tag in tags]
        assert len(everything) == len(set(everything))
        for card_id, tags in cards[:3]:
            assert all(KIND[tag] == card_id for tag in tags) and len(tags) <= 3


def test_until_half_time_only_broad_tags_come_up():
    answer = {"Elf": 95, "Orphan": 100, "Comedy": 100}
    for seed in range(60):
        cards = _deal(answer, guessed=[{"Pirates": 90, "Ninja": 90}], broad={"Orphan", "Comedy", "Ninja"},
                      counts={"Elf": 1, "Pirates": 1, "Orphan": 40, "Comedy": 40, "Ninja": 40}, seed=seed)
        assert not {"Elf", "Pirates"} & {tag for _card_id, tags in cards for tag in tags}


def test_from_half_time_the_answers_defining_tags_come_up_most():
    cast, seen = {"Ninja", "Pirates", "Samurai", "Aliens", "Ghost"}, Counter()
    for seed in range(200):
        cards = _deal({"Elf": 90, "Orphan": 100}, late=True, broad=cast,
                      counts={"Elf": 1, "Orphan": 40, **dict.fromkeys(cast, 40)}, seed=seed)
        seen.update(dict(cards).get("cast", []))
    assert seen["Elf"] > 5 * seen["Orphan"] and seen["Ninja"]        # Orphan is on 40 anime, Elf on this one


def test_the_not_card_turns_round_only_tags_the_answer_lacks_guesses_first():
    for seed in range(40):
        cards = _deal({"Comedy": 100}, near_={"Elf", "Romance"}, late=True, guessed=[{"Elf": 80, "Pirates": 90}],
                      broad={"Romance", "Action", "Gore", "Comedy", "Space"}, counts={"Elf": 1, "Pirates": 1},
                      seed=seed)
        lacking = dict(cards)[NOT]
        elsewhere = {tag for card_id, tags in cards[:3] for tag in tags}     # no tag on two cards
        assert ("Pirates" in lacking) != ("Pirates" in elsewhere)
        assert not {"Elf", "Romance", "Comedy"} & set(lacking)


def test_a_said_tag_is_never_offered_again():
    for seed in range(40):
        cards = _deal({"Elf": 90, "Comedy": 100}, late=True, said={"Elf", "Action"}, broad={"Action", "Comedy"},
                      counts={"Elf": 1}, seed=seed)
        assert not {"Elf", "Action"} & {tag for _card_id, tags in cards for tag in tags}


def test_comparison_hands_are_three_cards_and_wait_for_a_guess():
    for seed in range(20):
        game, _ = make_game(seed=seed)
        prepare(game, "frieren")
        assert len(game.hand) == HAND
        assert not act(game, "seat0", 1, question=game.hand[0], card=ANIME["kon"].id)    # nothing up to compare with
        assert say(game, 1)
        for now, name in enumerate(("kon", "bleach", "spy", "gintama"), 2):
            assert guess(game, f"seat{now % 3 + 1}", name, now)
        now = 10
        while len(game.clues) < 10:
            hand = [PHRASES[name] for name in game.hand]
            assert len(hand) == HAND and len({phrase.card for phrase in hand}) == HAND
            for kind, most in MOST.items():
                assert sum(phrase.kind == kind for phrase in hand) <= most
            assert clue(game, ("kon", "bleach", "spy", "gintama")[len(game.clues) % 4], now)
            now += 1


def test_a_used_card_rests_for_two_clues_and_a_phrase_is_never_said_twice_about_one_anime():
    game, _ = make_game(seed=5)
    pick(game, "frieren")
    for now, name in enumerate(("kon", "bleach", "spy", "gintama"), 2):
        assert guess(game, f"seat{now % 3 + 1}", name, now)
    for number in range(12):
        resting = {PHRASES[said.phrase].card for said in game.clues[-REST:] if said.phrase}
        assert not resting & {PHRASES[name].card for name in game.hand}
        assert clue(game, ("kon", "bleach", "spy", "gintama")[number % 4], 10 + number)
    said = [(one.phrase, one.reference.id) for one in game.clues if one.phrase]
    assert len(said) == len(set(said))
    names = [phrase for phrase, _reference in said]
    assert any(names.count(name) > 1 for name in names), "a card comes round again once it has rested"


# ── choosing ────────────────────────────────────────────────────────────────
def test_the_giver_alone_sees_three_anime_easy_medium_and_hard_with_their_bonus():
    game, _ = make_game()
    assert game.phase == "pick" and game.giver == "seat0"
    mine, theirs, screen = game.view(1, "seat0"), game.view(1, "seat1"), game.view(1)
    assert [(offer["difficulty"], offer["bonus"]) for offer in mine["offers"]] == [("Easy", 0), ("Medium", 3), ("Hard", 5)]
    assert mine["can_pick"] and mine["can_reroll"] and not mine["can_clue"] and mine["hand"] == [] and mine["tags"] == []
    for other in (theirs, screen):
        assert other["offers"] == [] and not other["can_pick"] and other["giver"] == "Player 0"
        assert other["difficulty"] is None
    assert not act(game, "seat1", choice="0") and not act(game, "seat0", choice="3")


def test_the_giver_can_reroll_once_and_a_late_tap_on_the_old_three_doesnt_land():
    game, _ = make_game()
    first, deal = set(game.offers), game.deal
    assert act(game, "seat0", choice="reroll")
    assert not first & set(game.offers)
    assert not game.submit("seat0", {"game": game.id, "turn": game.turn, "phase": "pick", "deal": deal, "choice": "0"}, 1)
    assert not act(game, "seat0", choice="reroll")


def test_no_choice_in_time_skips_the_round_and_the_next_player_gives():
    game, _ = make_game()
    game.advance(20)
    assert game.phase == "pick" and game.giver == "seat1" and game.rounds == 0
    assert game.view(20)["skipped"] == "Round skipped: Player 0 didn’t choose an anime."


def test_first_clue_is_a_tag_sentence_prepared_privately_before_guessing_opens():
    from _app_scripts.queue_round.getting_warmer import Session

    game, _ = make_game()
    prepare(game, "frieren", now=1)
    assert game.phase == "prepare" and game.remaining(1) == game.settings.prepare and game.references == []
    giver, guesser, screen = game.view(2, "seat0"), game.view(2, "seat1"), game.view(2)
    assert giver["can_clue"] and giver["target"]["title"] == "Frieren" and len(giver["hand"]) == HAND
    assert giver["tags"][-1]["id"] == NOT and giver["tags"][-1]["label"] == "It doesn't…"
    for shown in giver["tags"]:
        for option in shown["options"]:
            assert option["stem"].startswith("It") and option["words"] == WORDS[option["id"]]
    # Everyone sees how hard it is, but nothing names it.
    for other in (guesser, screen):
        assert other["difficulty"] == "Hard" and "Frieren" not in str(other) and other["tags"] == []
    assert not guesser["can_guess"] and guesser["target"] is None and not guesser["references"]
    assert not guess(game, "seat1", "frieren", 2) and not game.view(2)["playing"]
    assert say(game, 7)
    assert game.phase == "guess" and game.remaining(7) == game.settings.guess
    assert game.view(7, "seat1")["can_guess"] and len(game.clues) == 1
    assert game.view(7)["playing"] is None                   # no reference anime yet: no theme
    session = Session.__new__(Session)
    assert session._info_card(game.view(7)) is None
    assert guess(game, "seat1", "kon", 8)
    assert game.view(8)["playing"] is None                   # a guess alone does not change the music
    assert clue(game, "kon", 9)
    assert session._info_card(game.view(9)) == ANIME["kon"].id
    assert say(game, 10)
    assert game.view(10)["playing"] == ANIME["kon"].id      # a tag clue keeps the last comparison's theme


def test_until_half_time_tags_are_broad_then_the_answers_rarer_ones_come_up():
    early, late = set(), set()
    for seed in range(30):
        game, _ = make_game(seed=seed)
        prepare(game, "frieren")
        early |= offered(game)
        assert say(game, 1)
        early |= offered(game)
        deal = game.deal
        assert act(game, "seat0", 1 + game.settings.guess / 2, choice=NEW_PHRASES)   # half time: at once
        assert game.deal > deal and game.hand_late
        late |= offered(game)
    rare = {"Elf", "Magic", "Travel", "Iyashikei"}
    assert not early & rare and late & rare
    assert "Medieval" not in late | early           # Frieren has it at a low rank: never said either way


def test_a_tag_clue_needs_a_tag_on_that_card_and_is_said_once():
    game, _ = make_game()
    prepare(game, "frieren")
    card_id, tags = next((card_id, tags) for card_id, tags in game.tag_cards if tags)
    other = next(name for name in WORDS if name not in tags)
    assert not say(game, 1, card_id, other)
    assert not say(game, 1, "nonsense", tags[0])
    assert not act(game, "seat1", 1, question=card_id, tag=tags[0])
    deal = game.deal
    assert say(game, 1, card_id, tags[0])
    assert game.clues[0].tag == tags[0] and game.clues[0].negative == (card_id == NOT)
    assert tags[0] not in offered(game)
    assert not game.submit("seat0", {"game": game.id, "turn": game.turn, "phase": "guess", "deal": deal,
                                     "question": card_id, "tag": tags[0]}, 2)          # from the hand before
    assert len(game.clues) == 1


def test_a_not_clue_turns_the_sentence_round():
    game, _ = make_game()
    prepare(game, "frieren")
    lacking = dict(game.tag_cards)[NOT]
    assert lacking and not set(lacking) & near("frieren")
    assert say(game, 1, NOT, lacking[0])
    shown = game.view(2, "seat1")["clues"][0]
    assert shown["cover"] is None and shown["end"] == "."
    assert " ".join(filter(None, (shown["text"], shown["title"], shown["after"]))) + "." == tag_sentence(lacking[0], True)


# ── clues and guesses ───────────────────────────────────────────────────────
def test_what_each_side_sees_while_guessing():
    game, _ = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "kon", 2)
    assert clue(game, "kon", 3)
    giver, guesser, screen = game.view(3, "seat0"), game.view(3, "seat1"), game.view(3)
    assert giver["target"]["title"] == "Frieren" and giver["can_clue"] and len(giver["hand"]) == HAND
    assert [entry["id"] for entry in giver["references"]] == [ANIME["kon"].id]
    assert giver["fresh_in"] == 15
    assert guesser["can_guess"] and not guesser["can_clue"] and guesser["target"] is None and guesser["hand"] == []
    assert guesser["references"] == [{"title": "K-On!", "by": "Player 1", "used": 1}]     # no covers: light views
    assert screen["references"][0]["cover"] == ANIME["kon"].cover
    assert guesser["clues"][-1]["title"] == "K-On!" and guesser["clues"][-1]["end"] == ""
    assert guesser["clues"][-1]["cover"] == ANIME["kon"].cover and guesser["clues"][0]["cover"] is None
    for other in (guesser, screen):
        assert "Frieren" not in str(other) and other["difficulty"] == "Hard" and other["hint"] is None
        assert other["card"] is None and other["playing"] == ANIME["kon"].id and other["points"] == {}


def test_a_wrong_guess_goes_up_once_per_franchise_and_tells_the_guesser():
    game, _ = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "naruto", 2)
    assert game.view(2, "seat1")["own_wrong"] == {"title": "Naruto", "repeat": False}
    assert guess(game, "seat2", "shippuden", 2)
    assert game.view(2, "seat2")["own_wrong"] == {"title": "Naruto", "repeat": True}
    assert titles(game) == ["Naruto"] and game.references[0].owner == "seat1"
    assert game.view(2, "seat3")["own_wrong"] is None


def test_guesses_are_real_anime_not_too_quick_and_never_the_givers():
    game, _ = make_game()
    pick(game, "frieren")
    assert not act(game, "seat1", 2, card="mal:0") and not guess(game, "seat0", "naruto", 2)
    assert guess(game, "seat1", "naruto", 2)
    assert not guess(game, "seat1", "bleach", 2 + GUESS_GAP / 2)
    assert guess(game, "seat1", "bleach", 2 + GUESS_GAP)


def test_a_comparison_needs_a_phrase_in_hand_and_an_anime_thats_up():
    game, _ = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "kon", 2)
    missing = next(name for name in PHRASES if name not in game.hand)
    assert not clue(game, "kon", 2, phrase=missing)
    assert not clue(game, "bleach", 2)
    assert not act(game, "seat1", 2, question=game.hand[0], card=ANIME["kon"].id)
    assert len(game.clues) == 1
    deal, held = game.deal, game.hand[1]
    assert clue(game, "kon", 2)
    assert not game.submit("seat0", {"game": game.id, "turn": game.turn, "phase": "guess", "deal": deal,
                                     "question": held, "card": ANIME["kon"].id}, 2)        # from the hand before
    assert len(game.clues) == 2


def test_a_tag_clue_keeps_the_comparison_phrases_and_a_comparison_deals_new_ones():
    game, _ = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "kon", 2)
    phrases = list(game.hand)
    assert say(game, 3) and game.hand == phrases
    assert clue(game, "kon", 4) and game.hand != phrases


def test_new_sentences_only_after_a_wait_without_a_clue():
    game, _ = make_game()
    pick(game, "frieren", now=1)
    assert not act(game, "seat0", 10, choice=NEW_PHRASES)
    assert say(game, 11)                                # a clue starts the wait again
    assert not act(game, "seat0", 20, choice=NEW_PHRASES)
    before = list(game.tag_cards)
    assert not act(game, "seat1", 26, choice=NEW_PHRASES)
    assert act(game, "seat0", 26 - EARLY / 2, choice=NEW_PHRASES)
    assert game.tag_cards != before and game.fresh_hands == 1
    assert game.view(27, "seat0")["fresh_in"] > 10


def test_new_sentences_straight_away_once_half_time_has_passed():
    game, _ = make_game()
    pick(game, "frieren", now=1)
    half = 1 + game.settings.guess / 2
    assert say(game, half - 1)
    assert game.view(half - .5, "seat0")["fresh_in"] > 10
    assert game.view(half, "seat0")["fresh_in"] == 0
    assert act(game, "seat0", half, choice=NEW_PHRASES)
    assert game.view(half + 1, "seat0")["fresh_in"] > 10            # dealt late: the usual wait again


def test_pausing_stops_the_wait_for_new_sentences():
    game, _ = make_game()
    pick(game, "frieren", now=1)
    game.pause(6)
    assert game.view(60, "seat0")["fresh_in"] == 10
    game.pause(66)
    assert game.view(66, "seat0")["fresh_in"] == 10
    assert not act(game, "seat0", 70, choice=NEW_PHRASES) and act(game, "seat0", 76, choice=NEW_PHRASES)


def test_the_title_shows_as_blanks_with_thirty_seconds_left_and_its_first_letter_with_ten():
    assert hint_text("K-On! 2", set()) == "_-__! _" and hint_text("K-On! 2", {0}) == "K-__! _"
    game, _ = make_game()
    pick(game, "frieren", now=1)
    end = 1 + game.settings.guess
    game.tick(end - HINT_BLANKS - 1)
    assert game.view(end - HINT_BLANKS - 1, "seat1")["hint"] is None
    revision = game.revision
    game.tick(end - HINT_BLANKS)
    assert game.revision > revision and game.view(end - HINT_BLANKS, "seat1")["hint"] == "_______"
    assert game.extend({"game": game.id, "turn": game.turn, "phase": "guess"}, end - 20)
    game.tick(end - 20)
    assert game.view(end - 20, "seat1")["hint"] == "_______"         # more time doesn't take it back
    game.tick(game.deadline - HINT_LETTER)
    assert game.view(game.deadline - HINT_LETTER, "seat1")["hint"] == "F______"
    assert guess(game, "seat1", "frieren", game.deadline - 5)
    assert game.turn_record()["hints"] == 2

    game, _ = make_game(hints=False)
    pick(game, "frieren", now=1)
    game.tick(1 + game.settings.guess - 1)
    assert game.view(1 + game.settings.guess - 1, "seat1")["hint"] is None


# ── the answer and points ───────────────────────────────────────────────────
def test_the_first_right_guess_ends_the_round_and_scores():
    game, _ = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "kon", 2) and guess(game, "seat2", "bleach", 2)
    assert clue(game, "kon", 3) and clue(game, "kon", 4)
    assert guess(game, "seat3", "frieren", 10)
    assert game.phase == "result" and game.winner == "seat3" and game.solved_in == 9
    assert game.results == {"seat3": 5, "seat0": 8, "seat1": 1}      # hard: 3 each, +2 and +5; K-On! used, twice
    view = game.view(10, "seat2")
    assert view["winner"] == "Player 3" and view["card"] is None and view["seconds"] == 9
    assert view["points"] == {"solver": 5, "giver": 8} and game.player_view(10, "seat2")["points"] == {}
    assert view["helpers"] == [{"name": "Player 1", "used": 1}]      # an anime counts once however many clues use it
    assert view["playing"] == ANIME["kon"].id                         # the reference theme carries on until the flip
    assert game.player_view(10, None)["card"] is None
    revision = game.revision
    game.tick(10 + REVEAL_AT + .01)
    assert game.revision > revision
    assert game.player_view(10 + REVEAL_AT + .01, "seat2")["card"]["title"] == "Frieren"
    assert game.player_view(10 + REVEAL_AT + .01, "seat2")["points"] == {"solver": 5, "giver": 8}
    assert game.view(10 + REVEAL_AT, "seat2")["playing"] == ANIME["frieren"].id
    assert not guess(game, "seat2", "frieren", 11)


def test_any_anime_of_the_franchise_is_right():
    game, _ = make_game()
    pick(game, "naruto")
    assert guess(game, "seat1", "shippuden", 2)
    assert game.winner == "seat1" and game.results == {"seat1": 3, "seat0": 3}


@pytest.mark.parametrize("name, solver, giver", [("naruto", 3, 3), ("spy", 4, 6), ("bleach", 5, 8)])
def test_a_harder_anime_is_worth_more_most_of_all_to_the_giver(name, solver, giver):
    game, _ = make_game()
    pick(game, name)
    assert guess(game, "seat1", name, 2)
    assert game.results == {"seat1": solver, "seat0": giver}


@pytest.mark.parametrize("seconds, points", [(0, 3), (39.9, 3), (40, 2), (79.9, 2), (80, 1), (119, 1)])
def test_a_right_guess_is_worth_one_less_each_third_of_the_guessing_time(seconds, points):
    game, _ = make_game()
    pick(game, "naruto", now=1)
    assert guess(game, "seat1", "naruto", 1 + seconds)
    assert game.results == {"seat1": points, "seat0": points}


def test_points_never_drop_below_one():
    game, _ = make_game(guess=300)
    assert game.band() == 100
    assert [game.time_points(seconds) for seconds in (99.9, 100, 200, 299, 450)] == [3, 2, 1, 1, 1]  # added time: 1
    assert game.time_points(0, hinted=True) == 1
    game, _ = make_game(solver=0)
    assert game.time_points(0) == 0 and game.time_points(200) == 0 and game.time_points(0, hinted=True) == 0


@pytest.mark.parametrize("hints, seconds, points", [(True, 29, 2), (True, 31, 1), (False, 31, 2)])
def test_a_guess_once_the_title_hints_show_scores_the_lowest(hints, seconds, points):
    game, _ = make_game(guess=60, hints=hints)      # 20 s steps: the blanks come with 30 s left, in the 2-point step
    pick(game, "naruto", now=1)
    assert guess(game, "seat1", "naruto", 1 + seconds)
    assert game.results == {"seat1": points, "seat0": points}
    assert game.view(1 + seconds, None)["scoring"]["hint_floor"] is hints


def test_the_rules_give_the_step_in_whole_seconds_or_tenths():
    game, _ = make_game()
    assert game.view(0, None)["scoring"]["band"] == 40
    game, _ = make_game(guess=100, solver=3)
    assert game.view(0, None)["scoring"]["band"] == 33.3


def test_everyone_tied_for_the_most_used_scores_once_someone_gets_it():
    game, _ = make_game()
    pick(game, "frieren")
    for now, (key, name) in enumerate([("seat1", "kon"), ("seat1", "bleach"), ("seat2", "spy"), ("seat3", "gintama")], 2):
        assert guess(game, key, name, now)
    for name in ("kon", "spy"):
        assert clue(game, name, 6)
    assert say(game, 6)                                  # a tag clue uses nobody's guess
    assert guess(game, "seat3", "frieren", 8)
    assert game.results == {"seat3": 5, "seat0": 8, "seat1": 1, "seat2": 1}


def test_nobody_scores_if_nobody_gets_it():
    game, _ = make_game()
    pick(game, "frieren")
    for now, (key, name) in enumerate([("seat1", "kon"), ("seat2", "spy")], 2):
        assert guess(game, key, name, now)
    for name in ("kon", "spy"):
        assert clue(game, name, 6)
    game.advance(game.deadline)
    assert game.phase == "result" and game.winner is None and game.results == {} and game.rounds == 1
    view = game.view(100, "seat0")
    assert view["winner"] is None and view["helpers"] == [] and view["awards"] == [] and view["points"] == {}


def test_a_round_without_a_clue_or_a_guess_is_skipped():
    game, _ = make_game()
    prepare(game, "frieren")
    assert not guess(game, "seat1", "kon", 2)
    game.advance(game.deadline)
    assert game.phase == "pick" and game.giver == "seat1" and game.rounds == 0
    assert game.view(100)["skipped"] == "Round skipped: Player 0 didn’t give a clue."

    game, _ = make_game()
    pick(game, "frieren")
    assert say(game, 2)
    game.advance(game.deadline)
    assert game.phase == "pick" and game.giver == "seat1" and game.rounds == 0
    assert game.view(100)["skipped"] == "Round skipped: nobody guessed."


def test_rounds_go_round_the_table_and_the_game_ends_after_its_rounds():
    game, _ = make_game(players=2, rounds=2)
    givers, now = [], 1
    while game.phase != "finished":
        givers.append(game.giver)
        chosen = pick(game, now=now)
        name = next(name for name in DECK if ANIME[name].id == chosen)
        other = game.guessers()[0]
        assert guess(game, other, name, now + 1)
        game.advance(now + 2)
        assert game.phase == "recap"
        game.advance(now + 2 + RECAP_SECONDS)
        now += 20
    assert givers == ["seat0", "seat1"] and game.rounds == 2


def test_the_giver_leaving_ends_a_round_thats_going_and_skips_one_that_isnt():
    game, names = make_game()
    pick(game, "frieren")
    game.sit_out("seat0", True, 2)
    assert game.phase == "pick" and game.giver == "seat1" and game.rounds == 0

    game, names = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "kon", 2) and clue(game, "kon", 3)
    here = {key: name for key, name in names.items() if key != "seat0"}
    game.synchronize_players(here, 4)
    game.tick(4)
    game.tick(4 + GIVER_GRACE / 2)
    assert game.phase == "guess"            # a dropped connection has a moment to come back
    game.tick(4 + GIVER_GRACE)
    assert game.phase == "result" and game.results == {}         # nobody got it


def test_the_host_handing_the_role_on_deals_new_anime():
    game, _ = make_game()
    first = set(game.offers)
    request = {"game": game.id, "turn": game.turn, "phase": "pick", "role_revision": 0, "seat": 2}
    assert game.assign_turn(request, 2)
    assert game.giver == "seat2" and not first & set(game.offers) and game.view(2, "seat2")["can_pick"]


def test_anime_chosen_lately_on_the_playlist_are_offered_last():
    lately = {ANIME[name].id: age for age, name in enumerate(("naruto", "aot", "bleach"), 1)}
    for seed in range(8):
        game, _ = make_game(seed=seed, past=lately)
        assert not set(game.offers) & set(lately)


def test_turn_record_for_the_session_log():
    from _app_scripts.playlists.infinite import session_stats

    game, _ = make_game()
    pick(game, "frieren")
    assert game.turn_record() is None
    assert guess(game, "seat1", "kon", 2) and clue(game, "kon", 3) and guess(game, "seat2", "frieren", 5)
    record = game.turn_record()
    assert record["anime"]["title"] == "Frieren" and record["difficulty"] == "Hard" and record["winner"] == "Player 2"
    first = game.clues[0]
    assert record["clues"] == [{"tag": first.tag, "not": first.negative},
                               {"phrase": game.clues[1].phrase, "anime": "K-On!"}] and record["used"] == {"Player 1": 1}
    assert record["points"] == {"Player 2": 5, "Player 0": 8, "Player 1": 1} and record["guessers"] == 3
    assert record["hints"] == 0 and record["seconds"] == 4
    assert "getting_warmer" in session_stats.PARTY_GAMES


def test_finishing_mid_round_scores_nothing_for_it():
    game, _ = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "kon", 2) and clue(game, "kon", 3)
    game.finish(4)
    assert game.phase == "finished" and game.results == {} and game.seats["seat1"].score == 0


def test_saved_defaults_update_and_custom_values_stay():
    from _app_scripts.queue_round import getting_warmer

    try:
        getting_warmer.load_settings({"version": 3, "guess": 120, "medium": 5, "hard": 7, "helper": 2, "fresh": 20})
        saved = getting_warmer.settings_config()
        assert (saved["medium"], saved["hard"], saved["helper"], saved["fresh"]) == (3, 5, 1, 20)
        getting_warmer.load_settings({"version": 1, "guess": 90, "solver": 2, "medium": 3, "hard": 4})
        saved = getting_warmer.settings_config()
        assert (saved["guess"], saved["solver"], saved["medium"], saved["hard"]) == (120, 3, 3, 5)
        getting_warmer.load_settings({"version": 4, "prepare": 20, "medium": 6, "hard": 9})
        saved = getting_warmer.settings_config()
        assert (saved["prepare"], saved["medium"], saved["hard"], saved["version"]) == (90, 6, 9, 6)
        getting_warmer.load_settings({"version": 4, "prepare": 45})
        assert getting_warmer.settings_config()["prepare"] == 45
        getting_warmer.load_settings({"version": 5, "solver": 5})        # the old quick-guess default
        assert getting_warmer.settings_config()["solver"] == 3
        getting_warmer.load_settings({"version": 5, "solver": 4})
        assert getting_warmer.settings_config()["solver"] == 4
    finally:
        getting_warmer.load_settings({})


# ── the board ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("width, height", [(1280, 720), (1920, 1080), (1024, 768)])
def test_long_titles_and_long_rounds_fit_the_board(width, height):
    from _app_scripts.queue_round.getting_warmer_stage import fit_clue

    longest = max((phrase.text for phrase in PHRASES.values()), key=len)
    title = "I've Been Killing Slimes for 300 Years and Maxed Out My Level"
    tag = max(WORDS, key=lambda name: len(tag_sentence(name, True)))
    for box_w, box_h in ((width * .17, height * .22), (width * .38, height * .045)):
        for shown in ({"text": longest, "title": title, "after": "", "end": "."},
                      Game.clue_view(Clue(tag=tag, negative=True))):
            px, (lines, *_rest) = fit_clue(shown, box_w, box_h, 40, 9)
            assert 9 <= px <= 40 and len(lines) * px * 1.3 <= box_h + px * 1.3


def test_recent_rows_slide_down_and_oldest_rows_leave_the_viewport():
    from _app_scripts.queue_round.getting_warmer_stage import stacked_rows

    height, begin = stacked_rows(4, 120, 40, 60, added=1, progress=0)
    assert height == 40 and begin == [(1, 0), (2, 40), (3, 80)]
    _, halfway = stacked_rows(4, 120, 40, 60, added=1, progress=.5)
    assert halfway == [(0, -20), (1, 20), (2, 60), (3, 100)]
    _, end = stacked_rows(4, 120, 40, 60, added=1, progress=1)
    assert end == [(0, 0), (1, 40), (2, 80)]


def test_the_board_draws_every_phase(monkeypatch):
    from test_party_sounds import make_board, pump
    from _app_scripts.queue_round.getting_warmer_stage import Stage

    game, _ = make_game()
    stage, _played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, .5, 1)
    prepare(game, "frieren", now=now)
    now = pump(stage, clock, game, now, .3)
    assert say(game, now)
    for index, name in enumerate(("naruto", "kon", "bleach", "gintama", "spy", "onepiece", "aot")):
        assert guess(game, f"seat{index % 3 + 1}", name, now)
        assert clue(game, name, now) if index % 2 else say(game, now)
        now = pump(stage, clock, game, now, 1.1)
    for _ in range(4):
        assert clue(game, "kon", now)
        now = pump(stage, clock, game, now, .5)
    now = pump(stage, clock, game, game.deadline - HINT_LETTER + .5, .5)       # the title hint in the header
    assert game.hint() == "F______"
    assert guess(game, "seat1", "frieren", now)
    now = pump(stage, clock, game, now, 3)
    game.advance(now)
    pump(stage, clock, game, now, .5)
    assert game.phase == "recap"


def test_teams_only_the_clue_givers_team_guesses():
    game, _ = make_game(start=False)
    game.set_teams({"seat0": "A", "seat1": "A", "seat2": "B", "seat3": "B"}, ["A", "B"], True)
    game.advance(0)
    game.advance(0)
    giver = game.giver
    mate = next(key for key in game.rotation if key != giver and game.teams[key] == game.teams[giver])
    rival = next(key for key in game.rotation if game.teams[key] != game.teams[giver])
    pick(game, "naruto")
    assert game.guessers() == [mate]
    view = game.view(2, rival)
    assert view["role"] == "watcher" and not view["can_guess"] and view["turn_team"] == game.teams[giver]
    assert not guess(game, rival, "naruto", 2)
    assert guess(game, mate, "naruto", 2)
    assert game.winner == mate and set(game.results) == {mate, giver}


def test_teams_a_team_of_one_gives_clues_to_every_team():
    game, _ = make_game(start=False)
    game.set_teams({"seat0": "A", "seat1": "B", "seat2": "B", "seat3": "B"}, ["A", "B"], True)
    game.advance(0)
    game.advance(0)
    assert game.giver == "seat0"            # the first team in order goes first
    assert game.open_turn and sorted(game.guessers()) == ["seat1", "seat2", "seat3"]
