"""Safe Bet's categories. Edit the list below as plain text.

- One category per line, under a [Section] heading. Lines starting with # are notes.
- A * before a category marks it easy: most players can name plenty of anime for it. Every offer has one (when
  at least 30 well-known anime fit it).
- The namer is offered three categories: an easy one, and two of different kinds: the sections up to [Data] (the
  anime's tags and genres), [Data], [Years], [Letters], and the studio and theme-artist categories the game makes from the
  metadata itself. One of the three is always a tag or genre.
- After the first | comes which anime fit the category, from their MAL and AniList details:
    tag: Pirates             an AniList tag (an answer counts at any rank; the category is only offered when
                             enough well-known anime have it at 60% or more, and no spoiler tags)
    genre: Horror            a MAL genre or an AniList genre
    theme: / demographic: / studio: / source: / type:     the MAL fields of those names
    artist: LiSA             sings or plays an OP or ED
    episodes: 100+           at least that many episodes
    score: 8.5+ or 6.5-      rated at least, or under, that on MAL
    popular: 100             in MAL's that-many most popular
    years: 2000-2004         first aired or released in those years (-1999 for anything before 2000)
    year: last / year: this  first released last year or this year; season: latest for the latest season
    letter: a               English or Japanese title starts with A (one letter A–Z)
  Separate alternatives with ;  (tag: Vampire; theme: Vampire), and join must-haves with &.
- Any season or spin-off of a show counts when one of them fits. Release dates, title letters, types and scores
  under a limit check the very anime named. {year}, {last year} and {season} in a category's words fill in.
- After the second | come words the namer's search won't find anime by on their own (they still count with
  another word: "vampire knight" finds Vampire Knight for a vampire category). Without them, typing "pirate"
  would list every pirate anime to pick from.
- A category is offered only when at least 8 well-known anime (100k+ MAL members) fit it; title letters need 30.
"""

CATEGORIES = r"""
[Characters]
* Anime with tsundere characters | tag: Tsundere | tsundere, tsun
Anime with yandere characters | tag: Yandere | yandere
Anime with kuudere characters | tag: Kuudere | kuudere
Anime with chuunibyou characters | tag: Chuunibyou | chuunibyou, chuuni, chunibyo
* Anime with vampires | tag: Vampire; theme: Vampire | vampire, vampires, vampir, kyuuketsuki, dracula
Anime with witches | tag: Witch | witch, witches, majo
Anime with maids | tag: Maids | maid, maids, meido
Anime with butlers | tag: Butler | butler, butlers, shitsuji
Anime with twins | tag: Twins | twin, twins, futago
Anime with ninja | tag: Ninja | ninja, ninjas, shinobi, kunoichi
Anime with samurai | tag: Samurai; theme: Samurai | samurai
Anime with pirates | tag: Pirates | pirate, pirates, kaizoku
Anime with detectives | tag: Detective; theme: Detective | detective, detectives, tantei, sherlock, holmes
* Anime with idols | tag: Idol; theme: Idols (Female); theme: Idols (Male) | idol, idols, idolm, aidoru
Anime with ghosts | tag: Ghost | ghost, ghosts, yuurei
Anime with robots | tag: Robots | robot, robots
Anime with aliens | tag: Aliens | alien, aliens, uchuujin
Anime with dragons | tag: Dragons | dragon, dragons, doragon, ryuu
Anime with elves | tag: Elf | elf, elves, elven
* Anime with demons | tag: Demons | demon, demons, akuma, devil, devils, maou, oni
Anime with gods | tag: Gods | god, gods, goddess, kami, kamisama, megami
Anime with angels | tag: Angels | angel, angels, tenshi
Anime with fairies | tag: Fairy | fairy, fairies, yousei
Anime with zombies | tag: Zombie | zombie, zombies, zonbi
Anime with monster girls | tag: Monster Girl | monster, monsters, musume
Anime with cat-eared characters | tag: Nekomimi | neko, nekomimi, cat, cats
Anime with talking animals | tag: Anthropomorphism; theme: Anthropomorphic | animal, animals
Anime with AI characters | tag: Artificial Intelligence
Anime with youkai | tag: Youkai | youkai, yokai, ayakashi, mononoke
Anime with shapeshifters | tag: Shapeshifting
Anime with superheroes | tag: Superhero | hero, heroes, superhero, superheroes
Anime with assassins | tag: Assassins | assassin, assassins, assassination, ansatsu
Anime with the mafia or yakuza | tag: Mafia; tag: Yakuza; tag: Gangs; theme: Organized Crime | mafia, yakuza, gokudou
Anime with delinquents | tag: Delinquents; theme: Delinquents | delinquent, delinquents, yankee, furyou
Anime with a hikikomori | tag: Hikikomori | hikikomori, neet
Anime with gyaru | tag: Gyaru | gyaru, gal, gals
Anime with a tomboy | tag: Tomboy | tomboy
Anime with a rich young lady | tag: Ojou-sama | ojou, ojousama
Anime with a villainess | tag: Villainess; theme: Villainess | villainess, akuyaku, reijou
Anime where a teacher is a main character | tag: Teacher | teacher, teachers, sensei
Anime where the main character is an orphan | tag: Orphan | orphan, orphans
Anime with amnesia or erased memories | tag: Amnesia; tag: Memory Manipulation | amnesia, memory, memories, kioku
Anime with a split personality | tag: Dissociative Identities
Anime with crossdressing | tag: Crossdressing; theme: Crossdressing
Anime where someone switches gender | tag: Gender Bending; theme: Magical Sex Shift
Anime with spies | tag: Espionage | spy, spies
Anime with the police | tag: Police | police, cop, cops, keisatsu
Anime with soldiers | tag: Military; theme: Military | soldier, soldiers, military, army
Anime with werewolves | tag: Werewolf | werewolf, werewolves, wolf, wolves, ookami
Anime with skeletons | tag: Skeleton | skeleton, skeletons, bone, bones
Anime with goblins | tag: Goblin | goblin, goblins
Anime with mermaids | tag: Mermaid | mermaid, mermaids, ningyo
Anime with exorcists | tag: Exorcism | exorcist, exorcists, exorcism
Anime with necromancers | tag: Necromancy | necromancer, necromancers, necromancy
Anime with shrine maidens | tag: Shrine Maiden | miko, maiden, maidens
Anime with cyborgs | tag: Cyborg | cyborg, cyborgs
Anime with clones | tag: Clone | clone, clones

[Story]
Anime about revenge | tag: Revenge | revenge, avenger, avengers, fukushuu
Anime with a death game | tag: Death Game; tag: Battle Royale; theme: High Stakes Game | death, game, games, battle, royale
Anime about survival | tag: Survival; theme: Survival | survival, survive
* Anime about time travel | theme: Time Travel; tag: Time Manipulation | time
Anime with a time skip | tag: Time Skip
* Isekai anime | tag: Isekai; theme: Isekai | isekai, tensei, reincarnated, reincarnation, otherworld, summoned
* Anime where someone is reincarnated | tag: Reincarnation; theme: Reincarnation | reincarnated, reincarnation, reborn, tensei
Reverse isekai anime | tag: Reverse Isekai | isekai
Anime with body swapping | tag: Body Swapping | swap, swapped, swapping
Anime with a found family | tag: Found Family | family
Anime with a fake relationship | tag: Fake Relationship | fake
* Anime with a love triangle | tag: Love Triangle; theme: Love Polygon | love, triangle
Anime with an arranged marriage | tag: Arranged Marriage | marriage, married, fiancee, bride
Anime where the main couple lives together | tag: Cohabitation
Anime with unrequited love | tag: Unrequited Love | love
Anime about a married couple | tag: Marriage | married, marriage, wife, husband, bride, fuufu
Anime where someone raises a child | tag: Parenthood; tag: Adoption; theme: Childcare | dad, daddy, papa, mama, mom, father, mother, parent, parents
Anime about family life | tag: Family Life | family
* Anime about war | tag: War | war, wars, senki, sensou
Anime with a conspiracy | tag: Conspiracy | conspiracy
Anime with terrorists | tag: Terrorism | terror, terrorist, terrorists
Crime anime | tag: Crime | crime, crimes, criminal
Anime where the main character is on the run | tag: Fugitive
Anime with curses | tag: Curses | curse, curses, cursed, noroi
Anime about royalty | tag: Royal Affairs; tag: Kingdom Management | king, kings, queen, prince, princess, royal, ouji, oujo, hime, kingdom
Anime about politics | tag: Politics
Anime about a lost civilization | tag: Lost Civilization
Anime about a journey | tag: Travel | journey, travel, tabi
Anime about the afterlife | tag: Afterlife | afterlife, heaven, hell
Anime about myths and legends | tag: Mythology; theme: Mythology | myth, myths, legend, legends, mythology
Anime with giant monsters | tag: Kaiju | kaiju, monster, monsters
Anime with transformation sequences | tag: Henshin | henshin
* Anime with superpowers | tag: Super Power; theme: Super Power | power, powers
Anime with a pandemic | tag: Pandemic | virus

[Settings]
Anime set in space | tag: Space; theme: Space | space, uchuu, galaxy, galactic, star, stars, cosmic
Anime set after the apocalypse | tag: Post-Apocalyptic | apocalypse, apocalyptic
Anime set in a dystopia | tag: Dystopian | dystopia, dystopian
Anime set inside a video game | tag: Virtual World; theme: Video Game | online, game, games
Anime set in the countryside | tag: Rural | countryside, inaka
Anime set by the sea | tag: Coastal | sea, ocean, beach, umi, island
Anime set in the snow | tag: Snowscape | snow, yuki, winter
Anime set in a desert | tag: Desert | desert, sand, suna
Anime set in a dungeon | tag: Dungeon | dungeon, dungeons, labyrinth, meikyuu
Anime set in a prison | tag: Prison | prison, jail, kangoku
Anime set at a boarding school | tag: Boarding School | academy, gakuen
Anime set at a university | tag: College | college, university, daigaku
Anime set in a restaurant or café | tag: Restaurant; tag: Bar | restaurant, cafe, bar, shokudou
Anime set at a workplace | theme: Workplace; tag: Work | work, working, office, job
Anime set outside Japan | tag: Foreign
Anime with a medieval setting | tag: Medieval | medieval
Historical anime | theme: Historical; tag: Historical
Steampunk anime | tag: Steampunk | steam, steampunk
Cyberpunk anime | tag: Cyberpunk | cyber, cyberpunk
Anime with ships | tag: Ships | ship, ships, fleet, navy
Anime with trains | tag: Trains | train, trains, densha, railway, express
Anime about flying or planes | tag: Aviation | sky, wing, wings, pilot, pilots, flight, plane, planes
Anime about camping or the outdoors | tag: Outdoor Activities | camp, camping
* Anime about a school club | tag: School Club | club, bu
Anime set in ancient China | tag: Ancient China

[Activities]
* Anime about food | tag: Food; genre: Gourmet | food, cook, cooking, chef, gourmet, meshi, gohan, ryouri, recipe
Anime about a band | tag: Band | band, bands, rock
* Music anime | genre: Music; theme: Music | music, song, songs
Anime about drawing or making manga | tag: Drawing | manga, mangaka, draw, drawing
Anime about writing | tag: Writing | writer, writers, novel, novelist, author
Anime about acting | tag: Acting; theme: Performing Arts | actor, actress, acting
Anime about photography | tag: Photography | photo, photos, camera
* Anime with sword fights | tag: Swordplay | sword, swords, swordsman, blade, blades
* Anime with martial arts | tag: Martial Arts; theme: Martial Arts | martial, kung, karate, kenpo, fist
Anime with archery | tag: Archery | archery, archer, arrow, arrows, kyuudou
Anime with guns | tag: Guns | gun, guns, gunslinger, bullet, bullets
Anime about gambling | tag: Gambling | gamble, gambling, gambler
* Sports anime | genre: Sports | sport, sports
Anime about a team sport | theme: Team Sports | team
Anime about running | tag: Athletics | run, runner, runners, running, track
Anime about racing | theme: Racing; tag: Cars | race, racing, racer, car, cars, drive, driver, speed
Anime about farming | tag: Agriculture | farm, farming, farmer
* Anime about video games | tag: Video Games; theme: Video Game | game, games, gamer, gamers
Anime about strategy games | theme: Strategy Game; tag: Board Game; tag: Card Battle | game, games, card, cards, chess, shogi
Anime about medicine | tag: Medicine; theme: Medical | doctor, doctors, medicine, hospital, nurse
Anime about money and business | tag: Economics | money
Anime about otaku | tag: Otaku Culture; theme: Otaku Culture | otaku
Anime about taming monsters | tag: Creature Taming | monster, monsters, tamer
Anime about dancing | tag: Dancing | dance, dancing, dancer
Baseball anime | tag: Baseball | baseball, yakyuu
Football anime | tag: Football | football, soccer
Swimming anime | tag: Swimming | swim, swimming, swimmer

[Style]
* Anime with cute girls doing cute things | tag: Cute Girls Doing Cute Things; theme: CGDCT
Cozy, relaxing anime | tag: Iyashikei; theme: Iyashikei
* Magical girl anime | genre: Mahou Shoujo; theme: Mahou Shoujo | magical, mahou, girl, girls, shoujo
* Mecha anime | genre: Mecha; theme: Mecha; tag: Real Robot; tag: Super Robot | mecha, robot, robots
Parody anime | tag: Parody; theme: Parody | parody
* Gag comedy anime | tag: Slapstick; theme: Gag Humor
Absurd comedy anime | tag: Surreal Comedy
Tragic anime | tag: Tragedy
* Gory anime | theme: Gore; tag: Gore
Body horror anime | tag: Body Horror
* Horror anime | genre: Horror | horror
* Psychological anime | genre: Psychological; theme: Psychological
* Mystery anime | genre: Mystery | mystery, mysteries
* Thriller anime | genre: Thriller; genre: Suspense | thriller
* Harem anime | theme: Harem; tag: Female Harem | harem
Reverse harem anime | theme: Reverse Harem; tag: Male Harem | harem
Yuri anime | tag: Yuri; genre: Girls Love | yuri
Boys' love anime | tag: Boys' Love; genre: Boys Love
* Supernatural anime | genre: Supernatural
Shoujo anime | demographic: Shoujo | shoujo
Seinen anime | demographic: Seinen | seinen
Josei anime | demographic: Josei | josei
Award-winning anime | genre: Award Winning
Anime that break the fourth wall | tag: Meta
Anime told out of order | tag: Achronological Order
Noir anime | tag: Noir | noir
Anime animated in 3D | tag: Full CGI

[Data]
Anime rated 8.5 or higher on MAL | score: 8.5+
Anime rated under 6.5 on MAL | score: 6.5-
Anime in MAL's 100 most popular | popular: 100
Long-running anime (100+ episodes) | episodes: 100+
* Anime movies | type: Movie | movie, movies, film, gekijouban
Anime based on a light novel | source: Light novel
Anime based on a visual novel | source: Visual novel
Anime based on a video game | source: Game
Anime based on a four-panel comic | source: 4-koma manga
Anime based on a web manga | source: Web manga
Anime based on a novel | source: Novel

[Years]
Anime first aired/released before 2000 | years: -1999
Anime first aired/released in 2000–2004 | years: 2000-2004
Anime first aired/released in 2005–2009 | years: 2005-2009
Anime first aired/released in 2010–2014 | years: 2010-2014
Anime first aired/released in 2015–2019 | years: 2015-2019
Anime first aired/released in 2020–2024 | years: 2020-2024
Anime first aired/released in {last year} | year: last
Anime first aired/released in {year} | year: this
Anime that premiered in {season} | season: latest

[Letters]
Anime titles starting with A | letter: a
Anime titles starting with B | letter: b
Anime titles starting with C | letter: c
Anime titles starting with D | letter: d
Anime titles starting with E | letter: e
Anime titles starting with F | letter: f
Anime titles starting with G | letter: g
Anime titles starting with H | letter: h
Anime titles starting with I | letter: i
Anime titles starting with J | letter: j
Anime titles starting with K | letter: k
Anime titles starting with L | letter: l
Anime titles starting with M | letter: m
Anime titles starting with N | letter: n
Anime titles starting with O | letter: o
Anime titles starting with P | letter: p
Anime titles starting with Q | letter: q
Anime titles starting with R | letter: r
Anime titles starting with S | letter: s
Anime titles starting with T | letter: t
Anime titles starting with U | letter: u
Anime titles starting with V | letter: v
Anime titles starting with W | letter: w
Anime titles starting with X | letter: x
Anime titles starting with Y | letter: y
Anime titles starting with Z | letter: z
"""
