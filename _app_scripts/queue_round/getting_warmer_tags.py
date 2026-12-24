"""The tag sentences a Getting Warmer clue can be: AniList's genres and tags, each worded once (never per anime) to fill
one of four sentences, by the kind of tag it is:
  genre    "It's a comedy anime."            setting  "It's set in the countryside."
  cast     "Its cast includes a detective."  theme    "It involves card battles."
and the same four turned round for the "It doesn't…" card ("It isn't set in space.").

A tag counts for an anime when AniList's voters rank it at least MIN_RANK and it isn't marked a spoiler. Only the tags
worded here are ever offered: a tag AniList adds later stays out until it's worded. Left out on purpose: sexual
content, tags about how a show is told rather than what's in it (Time Skip), and a few that don't belong in a party
clue.

How a hand's tag cards are dealt (deal_tags):
- Three of the four kinds, each with CHOICES tags, and the "It doesn't…" card.
- In the first half of the guessing time only broad tags come up: ones at least BROAD_SHARE of the deck has. They find
  the area without giving the answer away. From half time on, the answer's and the guesses' rarer tags come up too,
  and the answer's own draws favour the tags that define it (ranked high, and on few anime): the push to finish.
- Each slot is one of the answer's own tags (a share that grows at half time), one of a guessed anime's, or any broad
  tag of that kind: a true one turns up often, never for sure. Picking it is the Clue Giver's skill.
- "It doesn't…" offers tags the guessed anime have and the answer doesn't (at any rank), to rule a guess's area out;
  broad ones it lacks make up the rest.
- A tag that's been said isn't offered again.
"""

MIN_RANK = 60           # the lowest AniList tag rank that counts for an anime
BROAD_SHARE = 0.03      # a tag is broad when at least this share of the deck has it
CHOICES = 3             # tags on each card
KINDS = ("genre", "setting", "cast", "theme")
NOT = "not"             # the card that turns a tag round
EARLY_SHARE = 0.25      # a slot's chance of being one of the answer's own tags, in the first half...
LATE_SHARE = 0.35       # ...and from half time
GUESS_SHARE = 0.35      # ...and of being one of a guessed anime's

FRAMES = {      # kind -> (stem, what follows the tag), as said, then turned round
    "genre": (("It's", "anime"), ("It isn't", "anime")),
    "setting": (("It's set", ""), ("It isn't set", "")),
    "cast": (("Its cast includes", ""), ("Its cast doesn't include", "")),
    "theme": (("It involves", ""), ("It doesn't involve", "")),
}
LABELS = {"genre": "It's ___ anime.", "setting": "It's set ___.", "cast": "Its cast includes ___.",
          "theme": "It involves ___.", NOT: "It doesn't…"}

GENRES = {
    "Action": "an action", "Adventure": "an adventure", "Comedy": "a comedy", "Drama": "a drama",
    "Fantasy": "a fantasy", "Horror": "a horror", "Mahou Shoujo": "a magical girl", "Mecha": "a mecha",
    "Music": "a music", "Mystery": "a mystery", "Psychological": "a psychological", "Romance": "a romance",
    "Sci-Fi": "a sci-fi", "Slice of Life": "a slice-of-life", "Sports": "a sports", "Supernatural": "a supernatural",
    "Thriller": "a thriller",
}
SETTINGS = {
    "Bar": "around a bar", "Boarding School": "at a boarding school", "Camping": "on camping trips",
    "Circus": "in a circus", "Coastal": "by the sea", "College": "at a college", "Desert": "in a desert",
    "Dungeon": "in dungeons", "Foreign": "outside Japan", "Inn": "at an inn", "Konbini": "at a convenience store",
    "Middle East": "in the Middle East", "Natural Disaster": "during a natural disaster", "Office": "in an office",
    "Outdoor Activities": "around outdoor activities", "Prison": "in a prison", "Restaurant": "in a restaurant",
    "Rural": "in the countryside", "School": "in a school", "School Club": "around a school club",
    "Snowscape": "somewhere snowy", "Urban": "in a city", "Wilderness": "in the wilderness", "Work": "at a workplace",
    "Anachronism": "in a world that mixes eras", "Ancient China": "in ancient China", "Dystopian": "in a dystopia",
    "Historical": "in the past", "Medieval": "in a medieval world", "Afterlife": "in the afterlife",
    "Alternate Universe": "in an alternate universe", "Augmented Reality": "around augmented reality",
    "Post-Apocalyptic": "after the end of the world", "Space": "in space",
    "Urban Fantasy": "in our world, with hidden magic or monsters", "Virtual World": "in a virtual world",
}
CAST = {
    "Age Regression": "someone who's been made younger", "Agender": "an agender character", "Aliens": "aliens",
    "Amnesia": "someone with amnesia", "Angels": "angels", "Anthropomorphism": "animals or objects as people",
    "Aromantic": "an aromantic character", "Arranged Marriage": "a couple in an arranged marriage",
    "Artificial Intelligence": "an AI", "Asexual": "an asexual character", "Bisexual": "a bisexual character",
    "Butler": "a butler", "Centaur": "centaurs", "Chimera": "chimeras", "Chuunibyou": "a chuunibyou",
    "Clone": "a clone", "Cosplay": "cosplayers", "Cowboys": "cowboys", "Crossdressing": "a crossdresser",
    "Cyborg": "a cyborg", "Delinquents": "delinquents", "Demons": "demons", "Detective": "a detective",
    "Dinosaurs": "dinosaurs", "Disability": "a disabled character",
    "Dissociative Identities": "someone with more than one personality", "Dragons": "dragons",
    "Dullahan": "a dullahan (a headless rider)", "Elf": "elves", "Fairy": "fairies", "Femboy": "a femboy",
    "Ghost": "ghosts", "Goblin": "goblins", "Gods": "gods", "Gyaru": "a gyaru",
    "Hikikomori": "a shut-in (hikikomori)", "Homeless": "a homeless character", "Idol": "idols",
    "Kemonomimi": "characters with animal ears", "Kuudere": "a kuudere", "Maids": "maids", "Mermaid": "a mermaid",
    "Monster Boy": "monster boys", "Monster Girl": "monster girls", "Nekomimi": "characters with cat ears",
    "Ninja": "ninja", "Nun": "a nun", "Office Lady": "an office lady", "Oiran": "an oiran (a courtesan)",
    "Ojou-sama": "a rich young lady (ojou-sama)", "Orphan": "an orphan", "Pirates": "pirates", "Robots": "robots",
    "Samurai": "samurai", "Shrine Maiden": "a shrine maiden", "Skeleton": "a skeleton", "Succubus": "a succubus",
    "Tanned Skin": "a tanned character", "Teacher": "a teacher", "Tomboy": "a tomboy",
    "Transgender": "a transgender character", "Tsundere": "a tsundere", "Twins": "twins", "VTuber": "a VTuber",
    "Vampire": "vampires", "Veterinarian": "a vet", "Vikings": "Vikings", "Villainess": "a villainess",
    "Werewolf": "a werewolf", "Witch": "witches", "Yandere": "a yandere", "Zombie": "zombies",
}
THEMES = {
    # action
    "Archery": "archery", "Battle Royale": "a battle royale", "Espionage": "spies", "Fugitive": "being on the run",
    "Guns": "gunfights", "Martial Arts": "martial arts", "Spearplay": "fighting with spears",
    "Swordplay": "sword fights",
    # arts and music
    "Acting": "acting", "Ballet": "ballet", "Calligraphy": "calligraphy", "Classic Literature": "classic literature",
    "Crafts": "crafts", "Drawing": "drawing", "Fashion": "fashion", "Food": "food", "Kabuki": "kabuki",
    "Makeup": "makeup", "Manzai": "manzai (comedy duos)", "Modeling": "modeling", "Photography": "photography",
    "Rakugo": "rakugo (comic storytelling)", "Writing": "writing", "Band": "a band",
    "Classical Music": "classical music", "Dancing": "dancing", "Hip-hop Music": "hip-hop", "Jazz Music": "jazz",
    "Metal Music": "metal music", "Musical Theater": "musical theater", "Rock Music": "rock music",
    # comedy and drama
    "Parody": "parody", "Satire": "satire", "Slapstick": "slapstick", "Surreal Comedy": "surreal comedy",
    "Bullying": "bullying", "Class Struggle": "class struggle", "Coming of Age": "growing up",
    "Conspiracy": "a conspiracy", "Eco-Horror": "nature turning deadly", "Fake Relationship": "a fake relationship",
    "Kingdom Management": "running a kingdom", "Rehabilitation": "recovery and rehabilitation",
    "Revenge": "revenge", "Tragedy": "tragedy",
    # fantasy and sci-fi
    "Alchemy": "alchemy", "Body Swapping": "body swapping", "Cultivation": "cultivation", "Curses": "curses",
    "Exorcism": "exorcism", "Fairy Tale": "fairy tales", "Henshin": "transformation sequences",
    "Isekai": "being sent to another world", "Kaiju": "giant monsters (kaiju)", "Magic": "magic",
    "Mythology": "mythology", "Necromancy": "necromancy",
    "Reverse Isekai": "visitors from another world coming to ours", "Shapeshifting": "shapeshifting",
    "Steampunk": "steampunk", "Super Power": "superpowers", "Superhero": "superheroes",
    "Wuxia": "wuxia martial arts", "Youkai": "youkai", "Cyberpunk": "cyberpunk", "Space Opera": "a space opera",
    "Time Loop": "a time loop", "Time Manipulation": "time travel or time control",
    "Tokusatsu": "tokusatsu heroes", "Real Robot": "realistic war robots", "Super Robot": "giant super robots",
    # games and sports
    "Board Game": "board games", "E-Sports": "e-sports", "Video Games": "video games",
    "Card Battle": "card battles", "Go": "the game of go", "Karuta": "karuta", "Mahjong": "mahjong",
    "Poker": "poker", "Shogi": "shogi", "Acrobatics": "acrobatics", "Airsoft": "airsoft",
    "American Football": "American football", "Athletics": "track and field", "Badminton": "badminton",
    "Baseball": "baseball", "Basketball": "basketball", "Bowling": "bowling", "Boxing": "boxing",
    "Cheerleading": "cheerleading", "Cycling": "cycling", "Fencing": "fencing", "Fishing": "fishing",
    "Fitness": "working out", "Football": "football (soccer)", "Golf": "golf", "Handball": "handball",
    "Ice Sports": "ice sports", "Judo": "judo", "Lacrosse": "lacrosse", "Parkour": "parkour", "Rugby": "rugby",
    "Scuba Diving": "scuba diving", "Skateboarding": "skateboarding", "Sumo": "sumo", "Surfing": "surfing",
    "Swimming": "swimming", "Table Tennis": "table tennis", "Tennis": "tennis", "Volleyball": "volleyball",
    "Wrestling": "wrestling",
    # everything else
    "Adoption": "adoption", "Animals": "animals", "Astronomy": "astronomy",
    "Autobiographical": "the author's own life", "Biographical": "a real person's life", "Blackmail": "blackmail",
    "Body Horror": "body horror", "Body Image": "body image", "Brainwashing": "brainwashing",
    "Cannibalism": "cannibalism", "Chibi": "chibi characters", "Cosmic Horror": "cosmic horror",
    "Creature Taming": "taming creatures", "Crime": "crime", "Crossover": "characters from other series",
    "Death Game": "a death game", "Denpa": "strange, unsettling weirdness (denpa)", "Drugs": "drugs",
    "Economics": "economics", "Educational": "teaching the viewer something", "Environmental": "the environment",
    "Exiled": "being exiled", "Filmmaking": "filmmaking", "Found Family": "a found family", "Gambling": "gambling",
    "Gender Bending": "gender bending", "Gore": "gore", "Human Experimentation": "human experiments",
    "Indigenous Cultures": "indigenous cultures", "LGBTQ+ Themes": "LGBTQ+ themes",
    "Language Barrier": "a language barrier", "Lost Civilization": "a lost civilization", "Marriage": "marriage",
    "Matriarchy": "a matriarchy", "Medicine": "medicine", "Memory Manipulation": "memory manipulation",
    "Mountaineering": "mountain climbing", "Noir": "noir", "Otaku Culture": "otaku culture",
    "Pandemic": "a pandemic", "Philosophy": "big philosophical questions", "Politics": "politics",
    "Pregnancy": "pregnancy", "Prophecy": "a prophecy",
    "Proxy Battle": "battles fought through partners or creatures", "Reincarnation": "reincarnation",
    "Religion": "religion", "Rescue": "rescue work", "Royal Affairs": "royalty", "Slavery": "slavery",
    "Software Development": "making software", "Survival": "survival", "Terrorism": "terrorism",
    "Torture": "torture", "Travel": "travel", "Vocal Synth": "vocal synths (like Hatsune Miku)", "War": "war",
    "Assassins": "assassins", "Criminal Organization": "a criminal organization", "Cult": "a cult",
    "Firefighters": "firefighters", "Gangs": "gangs", "Mafia": "the mafia", "Military": "the military",
    "Police": "the police", "Triads": "triads", "Yakuza": "the yakuza", "Aviation": "aircraft", "Cars": "cars",
    "Mopeds": "mopeds", "Motorcycles": "motorcycles", "Ships": "ships", "Tanks": "tanks", "Trains": "trains",
    # romance and everyday life
    "Age Gap": "an age-gap romance", "Boys' Love": "boys' love", "Cohabitation": "living together",
    "Female Harem": "a harem (one guy, lots of girls)", "Interspecies": "an interspecies romance",
    "Love Triangle": "a love triangle", "Male Harem": "a reverse harem (one girl, lots of guys)",
    "Matchmaking": "matchmaking", "Mixed Gender Harem": "a mixed harem", "Polyamorous": "polyamory",
    "Unrequited Love": "unrequited love", "Yuri": "yuri (girls' love)", "Agriculture": "farming",
    "Cute Boys Doing Cute Things": "cute boys doing cute things",
    "Cute Girls Doing Cute Things": "cute girls doing cute things", "Family Life": "family life",
    "Horticulture": "gardening", "Iyashikei": "a calm, healing mood (iyashikei)", "Parenthood": "raising a child",
}
WORDS = {**GENRES, **SETTINGS, **CAST, **THEMES}
KIND = {**dict.fromkeys(GENRES, "genre"), **dict.fromkeys(SETTINGS, "setting"), **dict.fromkeys(CAST, "cast"),
        **dict.fromkeys(THEMES, "theme")}


def anilist_tags(entry):
    """An AniList entry's ({tag: rank} it counts for, every worded tag and genre it has at any rank): the second is
    what an "It doesn't…" clue must stay clear of. Genres count as rank 100."""
    if not isinstance(entry, dict):
        return {}, frozenset()
    strong = {name: 100 for name in entry.get("genres") or () if name in WORDS}
    near = set(strong)
    for tag in entry.get("tags") or ():
        name = tag.get("name") if isinstance(tag, dict) else None
        if name not in WORDS:
            continue
        near.add(name)
        if not tag.get("spoiler") and (tag.get("rank") or 0) >= MIN_RANK:
            strong[name] = tag.get("rank") or MIN_RANK
    return strong, frozenset(near)


def broad_tags(counts, deck_size):
    """The tags on at least BROAD_SHARE of the deck (two anime at least, for a small playlist)."""
    least = max(2, BROAD_SHARE * deck_size)
    return frozenset(name for name, count in counts.items() if count >= least and name in WORDS)


def sentence_parts(name, negative=False):
    """(stem, the tag's words, what follows): ("It's", "a comedy", "anime")."""
    stem, after = FRAMES[KIND[name]][1 if negative else 0]
    return stem, WORDS[name], after


def sentence(name, negative=False):
    """The whole clue: "It isn't set in space."."""
    return " ".join(part for part in sentence_parts(name, negative) if part) + "."


def deal_tags(answer, near, guessed, said, late, counts, broad, rng):
    """A hand's tag cards, as [(card id, [tag names])]: three of the KINDS, then NOT.

    answer: {tag: rank} the secret counts for; near: every tag it has at any rank; guessed: a {tag: rank} for each
    guessed anime; said: tags already used; late: from half time on; counts: how many deck anime have each tag;
    broad: the broad tags."""
    open_to = (lambda name: name not in said) if late else (lambda name: name in broad and name not in said)
    share = LATE_SHARE if late else EARLY_SHARE
    taken, cards = set(), []
    for kind in rng.sample(KINDS, 3):
        mine = {name: rank for name, rank in answer.items() if KIND.get(name) == kind and open_to(name)}
        theirs = [names for names in ([name for name in sorted(tags) if KIND.get(name) == kind and open_to(name)]
                                      for tags in guessed) if names]
        anything = sorted(name for name in broad if KIND.get(name) == kind and name not in said)
        picked = []
        for _attempt in range(60):
            if len(picked) == CHOICES:
                break
            roll = rng.random()
            if roll < share and mine:
                names = sorted(mine)
                weights = [mine[name] ** 2 / max(1, counts.get(name, 1)) if late else 1 for name in names]
                name = rng.choices(names, weights)[0]
            elif roll < share + GUESS_SHARE and theirs:
                name = rng.choice(rng.choice(theirs))
            elif anything:
                name = rng.choice(anything)
            else:
                continue
            if name not in picked and name not in taken:
                picked.append(name)
        taken.update(picked)
        cards.append((kind, picked))
    lacking = lambda name: name not in near and name not in said and name not in taken     # noqa: E731
    from_guesses = sorted({name for tags in guessed for name in tags if open_to(name) and lacking(name)})
    rest = sorted(name for name in broad if lacking(name) and name not in from_guesses)
    picked = rng.sample(from_guesses, min(CHOICES, len(from_guesses)))
    picked += rng.sample(rest, min(CHOICES - len(picked), len(rest)))
    cards.append((NOT, picked))
    return cards
