"""The comparison phrases a Getting Warmer clue is made from. Each one compares the secret anime with one anime the
room has already guessed, whose title goes on the end: "It has more action than" + "K-On!".

Add or change phrases here. An id is saved in the session log, so keep it when only the wording changes. The topic
ties together phrases that say nearly the same thing or the opposite (more action, less action): a hand never holds
two from one topic, nor more from one category than MOST allows.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Phrase:
    id: str
    text: str           # what comes before the anime's title
    category: str
    topic: str = ""     # its own id, if nothing else shares it


MOST = {"general": 1, "factual": 1}     # phrases of a category in one hand...
MOST_OTHERS = 2                         # ...and of any other

_PHRASES = {
    "general": (
        ("reminds", "It reminds me of", "overall"),
        ("different", "It's very different from", "overall"),
    ),
    "story": (
        ("premise", "Its premise is similar to", ""),
        ("conflict", "Its central conflict reminds me of", ""),
        ("adventure", "It's more of an adventure than", "adventure"),
        ("ordinary", "It focuses more on ordinary life than", "adventure"),
        ("complicated", "Its story is more complicated than", ""),
    ),
    "world": (
        ("world", "Its world reminds me of", ""),
        ("realistic", "Its setting feels more realistic than", "realism"),
        ("fantastical", "Its world is more fantastical than", "realism"),
    ),
    "characters": (
        ("hero_like", "Its protagonist reminds me of the protagonist in", "protagonist"),
        ("hero_unlike", "Its protagonist has a very different personality from the protagonist in", "protagonist"),
        ("goal", "Its main characters have a similar goal to those in", ""),
        ("dynamic", "Its cast has a similar dynamic to the cast of", ""),
        ("group", "It focuses more on a group of characters than", ""),
    ),
    "relationships": (
        ("friendship", "It focuses more on friendship than", ""),
        ("family", "It focuses more on family than", ""),
        ("rivalry", "It focuses more on rivalry than", ""),
        ("relationships", "Its relationships remind me of", ""),
        ("themes", "Its themes are similar to those in", ""),
    ),
    "mood": (
        ("lighthearted", "It's more lighthearted than", "tone"),
        ("serious", "It's more serious than", "tone"),
        ("darker", "It's darker than", "tone"),
        ("relaxing", "It's more relaxing than", "energy"),
        ("chaotic", "It's more chaotic than", "energy"),
        ("suspenseful", "It's more suspenseful than", "energy"),
        ("humor", "Its humor reminds me of", ""),
        ("atmosphere", "It has a similar atmosphere to", ""),
        ("art", "Its art style reminds me of", ""),
        ("emotional", "It's more emotional than", ""),
    ),
    "content": (
        ("genres", "It shares some of the genres of", ""),
        ("action_more", "It has more action than", "action"),
        ("action_less", "It has less action than", "action"),
        ("comedy_more", "It has more comedy than", "comedy"),
        ("comedy_less", "It has less comedy than", "comedy"),
        ("romance_more", "It has more romance than", "romance"),
        ("romance_less", "It has less romance than", "romance"),
        ("magic_more", "It has more supernatural elements than", "supernatural"),
        ("magic_less", "It has fewer supernatural elements than", "supernatural"),
    ),
    "factual": (
        ("before", "It was released before", "release"),
        ("after", "It was released after", "release"),
        ("popular_more", "It's more popular than", "popularity"),
        ("popular_less", "It's less popular than", "popularity"),
    ),
}

PHRASES = {name: Phrase(name, text, category, topic or name)
           for category, phrases in _PHRASES.items() for name, text, topic in phrases}


def ending(title):
    """The full stop after a clue's title, unless the title brings its own ("K-On!")."""
    return "" if title.endswith((".", "!", "?", "…")) else "."


def sentence(phrase, title):
    """The whole clue: "It has more action than K-On!"."""
    return f"{phrase.text} {title}{ending(title)}"


def deal(pile, count, blocked):
    """Deal count phrase ids from the top (the end) of the pile, leaving out the blocked ones and keeping the hand
    varied. The dealt ones go back in the pile's lower half, so the next hands are all fresh. Changes the pile."""
    # Reserve a broad comparison before dealing the more specific phrases.
    general = next((name for name in reversed(pile) if PHRASES[name].category == "general" and name not in blocked), None)
    hand = [general] if general else []
    topics = {PHRASES[general].topic} if general else set()
    categories = {"general": 1} if general else {}
    if len(hand) == count:
        return hand
    for name in reversed(pile):
        phrase = PHRASES[name]
        if (name in blocked or phrase.topic in topics
                or categories.get(phrase.category, 0) >= MOST.get(phrase.category, MOST_OTHERS)):
            continue
        hand.append(name)
        topics.add(phrase.topic)
        categories[phrase.category] = categories.get(phrase.category, 0) + 1
        if len(hand) == count:
            break
    return hand


def put_back(pile, hand, rng):
    """Move a dealt hand to random places in the bottom half of the pile."""
    for name in hand:
        pile.remove(name)
    half = len(pile) // 2
    for name in hand:
        pile.insert(rng.randint(0, half), name)
