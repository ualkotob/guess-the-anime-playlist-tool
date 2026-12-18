"""Bidding War's goals: AniList genres and tags players can guess and argue about, each rated by hand as easy to see
(it usually shows on the cover or in the title) or hard to see (you have to know the show). The hard ones score more.

A lot carries a goal when it's one of the anime's AniList genres, or one of its tags ranked at least RANK (how much
AniList's voters say it fits) and not marked a spoiler. Everything is judged on the exact entry dealt: a second season
can have different tags from the first.

Left out on purpose: cast make-up (Male Protagonist, Primarily Teen Cast), demographics, technical tags (CGI,
Episodic), sexuality, Ecchi, Hentai, Nudity and Gore, and tags too vague to argue about well (Parody, Meta).
"""

RANK = 60       # the lowest AniList tag rank that counts

# AniList name -> the name players see (mostly the same).
EASY = {
    "Action": "Action", "Comedy": "Comedy", "Fantasy": "Fantasy", "Romance": "Romance", "Sci-Fi": "Sci-Fi",
    "Sports": "Sports", "Mecha": "Mecha", "Music": "Music", "Mahou Shoujo": "Magical Girl", "Horror": "Horror",
    "Slice of Life": "Slice of Life", "Isekai": "Isekai", "Idol": "Idols", "Swordplay": "Swordplay", "Guns": "Guns",
    "Space": "Space", "Military": "Military", "School Club": "School Club", "Martial Arts": "Martial Arts",
    "Food": "Food", "Robots": "Robots", "Demons": "Demons", "Vampire": "Vampires", "Ninja": "Ninja",
    "Samurai": "Samurai", "Maids": "Maids", "Kemonomimi": "Animal Ears", "Dragons": "Dragons", "Band": "Band",
    "Card Battle": "Card Battle", "Video Games": "Video Games", "Superhero": "Superhero", "Historical": "Historical",
    "Medieval": "Medieval", "Cute Girls Doing Cute Things": "Cute Girls Doing Cute Things",
    "Female Harem": "Harem", "Kaiju": "Kaiju", "Pirates": "Pirates", "Aliens": "Aliens", "Dancing": "Dancing",
    "Baseball": "Baseball", "Magic": "Magic", "Monster Girl": "Monster Girls", "Elf": "Elves", "Witch": "Witches",
    "Cars": "Cars", "Ships": "Ships", "Aviation": "Aviation",
}
HARD = {
    "Mystery": "Mystery", "Psychological": "Psychological", "Drama": "Drama", "Supernatural": "Supernatural",
    "Thriller": "Thriller", "Time Manipulation": "Time Manipulation", "Tragedy": "Tragedy", "Revenge": "Revenge",
    "Philosophy": "Philosophy", "Found Family": "Found Family", "Iyashikei": "Iyashikei (Healing)",
    "Coming of Age": "Coming of Age", "Conspiracy": "Conspiracy", "Post-Apocalyptic": "Post-Apocalyptic",
    "Dystopian": "Dystopian", "Reincarnation": "Reincarnation", "Amnesia": "Amnesia", "Death Game": "Death Game",
    "Survival": "Survival", "Politics": "Politics", "Crime": "Crime", "Detective": "Detective",
    "Virtual World": "Virtual World", "Afterlife": "Afterlife", "Love Triangle": "Love Triangle",
    "Unrequited Love": "Unrequited Love", "Anti-Hero": "Anti-Hero", "Gods": "Gods", "Mythology": "Mythology",
    "Youkai": "Youkai", "Curses": "Curses", "Cohabitation": "Living Together", "Family Life": "Family Life",
    "Travel": "Travel", "Bullying": "Bullying", "Artificial Intelligence": "Artificial Intelligence",
    "Cyberpunk": "Cyberpunk", "Ghost": "Ghosts", "Assassins": "Assassins", "Rural": "Countryside",
    "Orphan": "Orphans", "Royal Affairs": "Royalty", "Shapeshifting": "Shapeshifting", "Fugitive": "On the Run",
    "Espionage": "Spies", "Memory Manipulation": "Memory Manipulation", "Super Power": "Super Powers",
}
LABELS = {**EASY, **HARD}

# Pairs one player never gets together: one mostly holds the other, so a single anime would nearly always score both.
NESTED = frozenset(frozenset(pair) for pair in (
    ("Mecha", "Robots"), ("Sci-Fi", "Space"), ("Sci-Fi", "Cyberpunk"), ("Sci-Fi", "Artificial Intelligence"),
    ("Music", "Idol"), ("Music", "Band"), ("Fantasy", "Magic"), ("Fantasy", "Isekai"), ("Isekai", "Reincarnation"),
    ("Horror", "Ghost"), ("Mystery", "Detective"), ("Mystery", "Crime"), ("Romance", "Love Triangle"),
    ("Romance", "Unrequited Love"), ("Slice of Life", "Iyashikei"), ("Slice of Life", "Family Life"),
    ("Superhero", "Super Power"), ("Action", "Super Power"), ("Fantasy", "Mythology"), ("Fantasy", "Gods"),
))


def is_easy(goal):
    return goal in EASY


def goals_of(anilist):
    """The goals an AniList entry ({"genres": [...], "tags": [{"name", "rank", "spoiler"}]}) carries, or None if
    there's no AniList entry to judge it by."""
    if not isinstance(anilist, dict):
        return None
    names = {genre for genre in anilist.get("genres") or [] if isinstance(genre, str)}
    for tag in anilist.get("tags") or []:
        if isinstance(tag, dict) and not tag.get("spoiler") and (tag.get("rank") or 0) >= RANK:
            names.add(tag.get("name"))
    return frozenset(name for name in names if name in LABELS)
