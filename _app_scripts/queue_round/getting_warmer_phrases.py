"""The comparison phrases a Getting Warmer clue can be made from (the other sort is a tag sentence:
getting_warmer_tags). Each one compares the secret anime with an anime someone has guessed, whose title goes on the
end: "Its world reminds me of" + "K-On!". A hand has them from the start, though they wait for a first guess.

The phrases are on cards, and a hand is dealt from the cards. Most cards carry one phrase. A two-way card carries a
pair ("more action than" and "less action than") and is dealt facing one way at random: either is usable, since the
Clue Giver picks the anime that makes it true. Kinds:
  general  a broad comparison: a hand always has one, when one is free
  like     one part of it is like another anime's: the heart of the deck
  fact     when it came out, and how popular it is: one a hand at most
  scale    more or less of something: one a hand at most, for the start of a round, when nothing close is up yet

Add or change phrases here. A phrase id is saved in the session log, so keep it when only the wording changes.
"""

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Phrase:
    id: str
    text: str           # what comes before the anime's title
    card: str           # the card it's on
    kind: str


MOST = {"general": 1, "fact": 1, "scale": 1}    # cards of a kind in one hand; any number of "like" cards
REST = 2                # a card used in a clue rests until this many other clues have been given

_CARDS = (      # (kind, card, ((phrase id, text), ...))
    ("general", "reminds", (("reminds", "It reminds me of"),)),
    ("general", "different", (("different", "It's very different from"),)),
    ("like", "premise", (("premise", "Its premise is similar to"),)),
    ("like", "world", (("world", "Its world reminds me of"),)),
    ("like", "protagonist", (("hero_like", "Its protagonist reminds me of the protagonist in"),)),
    ("like", "villain", (("villain", "Its villain reminds me of the villain in"),)),
    ("like", "powers", (("powers", "Its powers or abilities remind me of those in"),)),
    ("like", "dynamic", (("dynamic", "Its cast has a similar dynamic to the cast of"),)),
    ("like", "art", (("art", "Its art style reminds me of"),)),
    ("like", "genres", (("genres", "It shares some of the genres of"),)),
    ("fact", "release", (("before", "It was released before"), ("after", "It was released after"))),
    ("fact", "popularity", (("popular_more", "It's more popular than"), ("popular_less", "It's less popular than"))),
    ("scale", "action", (("action_more", "It has more action than"), ("action_less", "It has less action than"))),
    ("scale", "comedy", (("comedy_more", "It has more comedy than"), ("comedy_less", "It has less comedy than"))),
    ("scale", "romance", (("romance_more", "It has more romance than"), ("romance_less", "It has less romance than"))),
    ("scale", "supernatural", (("magic_more", "It has more supernatural elements than"),
                               ("magic_less", "It has fewer supernatural elements than"))),
    ("scale", "tone", (("darker", "It's darker than"), ("lighthearted", "It's more lighthearted than"))),
    ("scale", "adventure", (("adventure", "It's more of an adventure than"),
                            ("ordinary", "It focuses more on ordinary life than"))),
)

CARDS = {card: tuple(name for name, _text in phrases) for _kind, card, phrases in _CARDS}
KINDS = {card: kind for kind, card, _phrases in _CARDS}
PHRASES = {name: Phrase(name, text, card, kind) for kind, card, phrases in _CARDS for name, text in phrases}


def ending(title):
    """The full stop after a clue's title, unless the title brings its own ("K-On!")."""
    return "" if title.endswith((".", "!", "?", "…")) else "."


def sentence(phrase, title):
    """The whole clue: "It has more action than K-On!"."""
    return f"{phrase.text} {title}{ending(title)}"


def deal(pile, count, resting, usable, rng):
    """A hand of count phrase ids from the cards on top of the pile (its end): a general one first, then the rest in
    pile order, at most MOST of a kind, none of the resting cards. A two-way card faces one way at random; a phrase
    usable() turns down (it's been said with every anime that's up) is never dealt."""
    hand, kinds, dealt = [], Counter(), set()

    def take(card):
        options = [name for name in CARDS[card] if usable(name)]
        if options:
            hand.append(rng.choice(options))
            kinds[KINDS[card]] += 1
            dealt.add(card)

    for card in reversed(pile):         # a broad comparison first, when one's free
        if KINDS[card] == "general" and card not in resting:
            take(card)
            if hand:
                break
    for card in reversed(pile):
        if len(hand) >= count:
            break
        if card not in dealt and card not in resting and kinds[KINDS[card]] < MOST.get(KINDS[card], count):
            take(card)
    return hand


def put_back(pile, cards, rng):
    """Move the dealt cards to random places in the bottom half of the pile, so the next hand is all fresh ones."""
    for card in cards:
        pile.remove(card)
    half = len(pile) // 2
    for card in cards:
        pile.insert(rng.randint(0, half), card)
