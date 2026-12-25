"""Bingo's squares. Edit the list below as plain text.

- One square per line, under a [Family] heading. Lines starting with # are notes.
- A line is: the square's words | which anime fit it | how easy a fit is to spot.
- Which anime fit, from the called anime's own MAL and AniList details (not its franchise's):
    tag: Vampire             an AniList tag, only when it's strong: ranked 60+ and not a spoiler (as Bidding War's goals)
    genre: Horror            a MAL genre or an AniList genre
    theme: / demographic: / source: / type:     the MAL fields of those names
    episodes: 12-13          that many episodes (24- for 24 or more); an anime still airing has no count yet
    openings: 3+             at least that many openings
    score: 8+ or 7-          rated at least, or under, that on MAL
    popular: 100             in MAL's that-many most popular
    years: 2010-2014         first aired in those years (-1999 for anything before 2000, 2023- for 2023 on)
    year: last / year: this  first aired last year or this year; {year} and {last year} in the words fill in
  Separate alternatives with ;  (tag: Vampire; theme: Vampire), and join must-haves with &.
- How easy a fit is to spot, for balancing the board's lines (no line obviously easier than the rest):
    seen     the cover or title usually shows it
    known    you have to know the show
    trivia   a production fact: when it aired, its source, its studio
- Studios and theme artists get squares of their own from the metadata (see bingo_board); they're trivia.
- Squares are measured on each game's playlist: how often a call fits them sorts them into broad, medium, specific and
  rare, and a square only goes on a board when enough of the playlist's anime fit it.
"""

SQUARES = r"""
[When it aired]
Aired before 1990 | years: -1989 | known
Aired in the 1990s | years: 1990-1999 | known
Aired before 2000 | years: -1999 | known
Aired 2000–2004 | years: 2000-2004 | trivia
Aired 2005–2009 | years: 2005-2009 | trivia
Aired in the 2000s | years: 2000-2009 | trivia
Aired 2010–2014 | years: 2010-2014 | trivia
Aired 2015–2019 | years: 2015-2019 | trivia
Aired in the 2010s | years: 2010-2019 | trivia
Aired 2020–2022 | years: 2020-2022 | trivia
Aired 2023 or later | years: 2023- | trivia
Aired in the 2020s | years: 2020-2029 | trivia
Aired in {last year} | year: last | trivia
Aired in {year} | year: this | known

[Source]
From a manga | source: manga | trivia
From a light novel | source: light novel | trivia
Original story | source: original | trivia
From a web manga | source: web manga | trivia
From any kind of novel | source: light novel; source: novel; source: web novel | trivia
From a novel (not light) | source: novel | trivia
From a video game | source: game | trivia
From a visual novel | source: visual novel | trivia
From a game or visual novel | source: game; source: visual novel; source: card game | trivia
From a four-panel comic | source: 4-koma manga | trivia

[Format and length]
A movie | type: movie | known
Not a TV series | type: movie; type: ova; type: ona; type: special; type: tv special | trivia
Under 12 episodes | episodes: 1-11 | trivia
24–26 episodes | episodes: 24-26 | trivia
24+ episodes | episodes: 24- | trivia
50+ episodes | episodes: 50- | known
100+ episodes | episodes: 100- | known
Two or more openings | openings: 2+ | trivia
Three or more openings | openings: 3+ | trivia

[Reception]
MAL score 8.5+ | score: 8.5+ | trivia
MAL score 8+ | score: 8+ | trivia
MAL score 7.5+ | score: 7.5+ | trivia
MAL score under 7 | score: 7- | trivia
MAL score under 6.5 | score: 6.5- | trivia
Top 100 most popular on MAL | popular: 100 | known
Top 250 most popular on MAL | popular: 250 | trivia
Top 500 most popular on MAL | popular: 500 | trivia
Award winner | genre: award winning | trivia

[Genre]
Action | genre: action | seen
Comedy | genre: comedy | seen
Drama | genre: drama | known
Fantasy | genre: fantasy | seen
Romance | genre: romance | seen
Adventure | genre: adventure | known
Slice of life | genre: slice of life | known
Sci-fi | genre: sci-fi | seen
Supernatural | genre: supernatural | known
Mystery | genre: mystery | known
Psychological | genre: psychological; theme: psychological | known
Thriller | genre: thriller; genre: suspense | known
Ecchi | genre: ecchi | seen
Horror | genre: horror | seen
Sports | genre: sports | seen
Music | genre: music; theme: music | seen
Mecha | genre: mecha; theme: mecha; tag: real robot; tag: super robot | seen
Magical girl | genre: mahou shoujo; theme: mahou shoujo | seen

[Audience]
Shounen | demographic: shounen | known
Seinen | demographic: seinen | trivia
Shoujo | demographic: shoujo | known
Josei | demographic: josei | trivia

[Cast]
Female lead | tag: female protagonist | seen
Ensemble cast | tag: ensemble cast | known
Teen cast | tag: primarily teen cast | seen
Adult cast | tag: primarily adult cast; theme: adult cast | seen
Child cast | tag: primarily child cast | seen
Mostly female cast | tag: primarily female cast | seen
Mostly male cast | tag: primarily male cast | seen
Anti-hero lead | tag: anti-hero | known

[Characters]
Vampires | tag: vampire; theme: vampire | seen
Witches | tag: witch | seen
Maids | tag: maids | seen
Butlers | tag: butler | seen
Twins | tag: twins | known
Ninja | tag: ninja | seen
Samurai | tag: samurai; theme: samurai | seen
Pirates | tag: pirates | seen
Detectives | tag: detective; theme: detective | known
Idols | tag: idol; theme: idols (female); theme: idols (male) | seen
Ghosts | tag: ghost | known
Robots | tag: robots | seen
Aliens | tag: aliens | seen
Dragons | tag: dragons | seen
Elves | tag: elf | seen
Demons | tag: demons | seen
Gods | tag: gods | known
Angels | tag: angels | seen
Fairies | tag: fairy | seen
Zombies | tag: zombie | seen
Monster girls | tag: monster girl | seen
Monster boys | tag: monster boy | seen
Cat ears | tag: nekomimi | seen
Animal ears | tag: kemonomimi; tag: nekomimi | seen
Talking animals | tag: anthropomorphism; theme: anthropomorphic | seen
Animals | tag: animals | seen
AI characters | tag: artificial intelligence | known
Youkai | tag: youkai | known
Shapeshifters | tag: shapeshifting | known
Superheroes | tag: superhero | seen
Assassins | tag: assassins | known
Mafia or yakuza | tag: mafia; tag: yakuza; tag: gangs; theme: organized crime | known
Delinquents | tag: delinquents; theme: delinquents | seen
Hikikomori | tag: hikikomori | known
Gyaru | tag: gyaru | seen
Tomboy | tag: tomboy | known
Rich young lady | tag: ojou-sama | known
Villainess | tag: villainess; theme: villainess | known
Teacher lead | tag: teacher | known
Orphan | tag: orphan | known
Spies | tag: espionage | known
Police | tag: police | seen
Soldiers | tag: military; theme: military | seen
Werewolves | tag: werewolf | known
Skeletons | tag: skeleton | seen
Goblins | tag: goblin | seen
Necromancers | tag: necromancy | known
Clones | tag: clone | known
Nuns | tag: nun | seen
Office workers | tag: office lady; tag: office | seen
Cyborgs | tag: cyborg | seen
Exorcists | tag: exorcism | known
Shrine maidens | tag: shrine maiden | seen
Tsundere | tag: tsundere | known
Yandere | tag: yandere | known
Kuudere | tag: kuudere | known
Chuunibyou | tag: chuunibyou | known
Crossdressing | tag: crossdressing; theme: crossdressing | known
Gender swap | tag: gender bending; theme: magical sex shift | known
Split personality | tag: dissociative identities | known
Amnesia | tag: amnesia; tag: memory manipulation | known

[Story]
Isekai | tag: isekai; theme: isekai | seen
Reincarnation | tag: reincarnation; theme: reincarnation | known
Reverse isekai | tag: reverse isekai | known
Time travel | theme: time travel | known
Time loop | tag: time loop | known
Death game | tag: death game; tag: battle royale; theme: high stakes game | known
Survival | tag: survival; theme: survival | known
Revenge | tag: revenge | known
Time skip | tag: time skip | known
Body swap | tag: body swapping | known
Found family | tag: found family | known
Love triangle | tag: love triangle; theme: love polygon | known
Unrequited love | tag: unrequited love | known
Harem | theme: harem; tag: female harem | seen
Reverse harem | theme: reverse harem; tag: male harem | seen
Yuri | tag: yuri; genre: girls love | known
Boys' love | tag: boys' love; genre: boys love | known
Married couple | tag: marriage | known
Living together | tag: cohabitation | known
Fake relationship | tag: fake relationship | known
Arranged marriage | tag: arranged marriage | known
Interspecies romance | tag: interspecies | known
Raising a child | tag: parenthood; tag: adoption; theme: childcare | known
Family life | tag: family life | known
War | tag: war | known
Conspiracy | tag: conspiracy | known
Crime | tag: crime | known
Terrorism | tag: terrorism | known
On the run | tag: fugitive | known
Curses | tag: curses | known
Royalty | tag: royal affairs; tag: kingdom management | known
Politics | tag: politics | known
A journey | tag: travel | known
Myths and legends | tag: mythology; theme: mythology | known
Fairy tales | tag: fairy tale | known
Religion | tag: religion | known
Lost civilization | tag: lost civilization | known
Pandemic | tag: pandemic | known
Giant monsters | tag: kaiju | seen
Transformations | tag: henshin | known
Superpowers | tag: super power; theme: super power | known
Magic | tag: magic | known
Alchemy | tag: alchemy | known
Cultivation | tag: cultivation | known
Taming monsters | tag: creature taming | known
Alternate universe | tag: alternate universe | known
Coming of age | tag: coming of age | known
Philosophy | tag: philosophy | known
Breaks the fourth wall | tag: meta | known
Told out of order | tag: achronological order | known

[Setting]
School | theme: school; tag: school | seen
School club | tag: school club | known
Boarding school | tag: boarding school | known
University | tag: college | known
Workplace | theme: workplace; tag: work | known
City | tag: urban | seen
Modern-day magic | tag: urban fantasy; theme: urban fantasy | known
Countryside | tag: rural | seen
By the sea | tag: coastal | seen
Snow | tag: snowscape | seen
Desert | tag: desert | seen
Space | tag: space; theme: space | seen
After the apocalypse | tag: post-apocalyptic | known
Dystopia | tag: dystopian | known
Inside a game | tag: virtual world; theme: video game | known
Dungeons | tag: dungeon | known
Prison | tag: prison | known
Restaurant or café | tag: restaurant; tag: bar | known
Outside Japan | tag: foreign | known
Medieval | tag: medieval | seen
Historical | theme: historical; tag: historical | seen
Steampunk | tag: steampunk | seen
Cyberpunk | tag: cyberpunk | seen
Afterlife | tag: afterlife | known
Space opera | tag: space opera | seen

[Activities]
Food and cooking | tag: food; genre: gourmet | seen
A band | tag: band | seen
Rock music | tag: rock music | seen
Drawing or manga | tag: drawing | known
Writing | tag: writing | known
Acting | tag: acting; theme: performing arts | known
Photography | tag: photography | seen
Fashion | tag: fashion | seen
Dancing | tag: dancing | seen
Sword fights | tag: swordplay | seen
Spears | tag: spearplay | seen
Martial arts | tag: martial arts; theme: martial arts | seen
Guns | tag: guns | seen
Archery | tag: archery | seen
Gambling | tag: gambling | known
Team sports | theme: team sports | seen
Baseball | tag: baseball | seen
Football | tag: football | seen
Basketball | tag: basketball | seen
Running | tag: athletics | seen
Racing | theme: racing; tag: cars | seen
Motorcycles | tag: motorcycles | seen
Video games | tag: video games; theme: video game | known
Board or card games | theme: strategy game; tag: board game; tag: card battle | known
Medicine | tag: medicine; theme: medical | known
Money and business | tag: economics | known
Otaku | tag: otaku culture; theme: otaku culture | known
Farming | tag: agriculture | seen
Camping | tag: outdoor activities | seen
Ships | tag: ships | seen
Trains | tag: trains | seen
Flying | tag: aviation | seen
Classic literature | tag: classic literature | known

[Mood]
Cute girls doing cute things | tag: cute girls doing cute things; theme: cgdct | seen
Cute boys doing cute things | tag: cute boys doing cute things | seen
Cozy | tag: iyashikei; theme: iyashikei | known
Parody | tag: parody; theme: parody | known
Gag comedy | tag: slapstick; theme: gag humor | known
Absurd comedy | tag: surreal comedy | known
Satire | tag: satire | known
Tragedy | tag: tragedy | known
Gory | theme: gore; tag: gore | known
Body horror | tag: body horror | known
Cosmic horror | tag: cosmic horror | known
Episodic | tag: episodic | known
Noir | tag: noir | known
Chibi | tag: chibi | seen
Tokusatsu | tag: tokusatsu | seen
CGI | tag: cgi | known
Full 3D | tag: full cgi | seen
"""
