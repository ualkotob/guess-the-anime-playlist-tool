"""Plot Points' words, read from the hand-edited list (plot_points_word_list), and which anime titles give one
away.

A word's forms (the word itself, then what follows its |) keep any anime with one of them in a title off the offers
while the word is on the board. Titles and forms are compared as whole words, ignoring case and accents, so "Bar"
keeps "Bar" away but not "Barakamon", and a form of two words ("first love") only matches them side by side.
"""

from dataclasses import dataclass
import re
import unicodedata

_TOKEN = re.compile(r"[^\W_]+")


@dataclass(frozen=True)
class Word:
    text: str               # as shown, like "Hot Spring"
    forms: tuple = ()       # each form as its words, the word's own first: (("hot", "spring"), ("onsen",), ...)
    section: str = ""

    @property
    def key(self):
        """Its name in the playlist's history."""
        return "word:" + self.text.casefold()


def words_of(text):
    """The words of a title or a form: lower case, accents dropped, split at anything that isn't a letter or digit
    ("Journey's" is "journey" and "s")."""
    plain = unicodedata.normalize("NFKD", str(text or ""))
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return tuple(_TOKEN.findall(plain.casefold()))


def load_words(text=None):
    """Every word on the list, in its order. A line that can't be read raises ValueError naming it."""
    if text is None:
        from _app_scripts.queue_round.plot_points_word_list import WORDS as text
    words, seen, section = [], set(), ""
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        head, _, rest = line.partition("|")
        head = head.strip()
        forms = [words_of(head)] + [words_of(form) for form in rest.split(",")]
        forms = tuple(dict.fromkeys(form for form in forms if form))
        if not head or not forms[0] or head.casefold() in seen:
            raise ValueError(f"Plot Points word list, line {number}: {raw.strip()!r}")
        seen.add(head.casefold())
        words.append(Word(head, forms, section))
    return words


class Titles:
    """An anime's titles, as words, for checking which board words they give away."""

    def __init__(self, titles):
        self.titles = tuple(dict.fromkeys(words for words in map(words_of, titles) if words))
        self.words = frozenset(word for title in self.titles for word in title)

    def holds(self, form):
        if len(form) == 1:
            return form[0] in self.words
        size = len(form)
        return any(title[index:index + size] == form for title in self.titles for index in range(len(title) - size + 1))

    def gives_away(self, word):
        return any(self.holds(form) for form in word.forms)
