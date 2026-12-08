"""Majority's prompts. Edit the list below as plain text.

- One prompt per line, under a [Section] heading. Lines starting with # are notes.
- Each round, the picker is offered three prompts, from different sections where possible.
- Anything after a | says which anime fit the prompt, from their MAL and AniList details. The game uses it to
  offer prompts that suit the current playlist first. Leave it off (as in [Your prompts]) and the prompt is
  offered on any playlist.
    tag: Tsundere            an AniList tag (only ones AniList ranks 60% or more, and no spoiler tags)
    theme: / genre: / demographic: / studio: / source: / type:     the MAL fields of those names
    episodes: 100+           at least that many episodes
  Separate alternatives with ;  (tag: Vampire; theme: Vampire), and join must-haves with &
  (genre: Romance & genre: Comedy).
- A played prompt isn't offered again on that playlist until every prompt has been played there. Rewording a
  prompt makes it a new one.
"""

PROMPTS = r"""
[Characters]
An anime with a tsundere | tag: Tsundere
An anime with a yandere | tag: Yandere
An anime with a kuudere | tag: Kuudere
An anime with a chuunibyou | tag: Chuunibyou
An anime with a vampire | tag: Vampire; theme: Vampire
An anime with a witch | tag: Witch
An anime with a maid | tag: Maids
An anime with a butler | tag: Butler
An anime with twins | tag: Twins
An anime with a ninja | tag: Ninja
An anime with a samurai | tag: Samurai; theme: Samurai
An anime with a detective | tag: Detective; theme: Detective
An anime with an idol | tag: Idol; theme: Idols (Female); theme: Idols (Male)
An anime with a ghost | tag: Ghost
An anime with robots | tag: Robots
An anime with aliens | tag: Aliens
An anime with a dragon | tag: Dragons
An anime with an elf | tag: Elf
An anime with a cyborg | tag: Cyborg
An anime with demons | tag: Demons
An anime with gods | tag: Gods
An anime with angels | tag: Angels
An anime with a fairy | tag: Fairy
An anime with zombies | tag: Zombie
An anime with a monster girl | tag: Monster Girl
An anime with a cat-eared character | tag: Nekomimi
An anime with talking animals | tag: Anthropomorphism; theme: Anthropomorphic
An anime with an AI character | tag: Artificial Intelligence
An anime with youkai | tag: Youkai
An anime with a shapeshifter | tag: Shapeshifting
An anime with a superhero | tag: Superhero
An anime with assassins | tag: Assassins
An anime with the mafia or yakuza | tag: Mafia; tag: Yakuza; tag: Gangs; theme: Organized Crime
An anime with delinquents | tag: Delinquents; theme: Delinquents
An anime with a hikikomori | tag: Hikikomori
An anime with a gyaru | tag: Gyaru
An anime with a tomboy | tag: Tomboy
An anime with a rich young lady | tag: Ojou-sama
An anime with a villainess | tag: Villainess; theme: Villainess
An anime with an anti-hero | tag: Anti-Hero
An anime where a teacher is a main character | tag: Teacher
An anime where the main character is an orphan | tag: Orphan
An anime where someone has amnesia | tag: Amnesia
An anime with a split personality | tag: Dissociative Identities
An anime where a main character has a disability | tag: Disability
An anime with a crossdressing character | tag: Crossdressing; theme: Crossdressing
An anime where someone switches gender | tag: Gender Bending; theme: Magical Sex Shift
An anime where the main cast are adults | tag: Primarily Adult Cast; theme: Adult Cast
An anime where the main cast are kids | tag: Primarily Child Cast
An anime with spies | tag: Espionage
An anime with the police | tag: Police
An anime with soldiers | tag: Military; theme: Military

[Story]
An anime about revenge | tag: Revenge
An anime with a death game | tag: Death Game; theme: High Stakes Game
An anime with a battle royale | tag: Battle Royale
An anime about survival | tag: Survival; theme: Survival
An anime about time travel | theme: Time Travel; tag: Time Manipulation
An anime with a time skip | tag: Time Skip
An anime where someone is reincarnated | tag: Reincarnation; theme: Reincarnation
An anime where someone is transported to another world | tag: Isekai; theme: Isekai
An anime with body swapping | tag: Body Swapping
An anime where memories are erased or changed | tag: Memory Manipulation
An anime with a found family | tag: Found Family
An anime with a fake relationship | tag: Fake Relationship
An anime with a love triangle | tag: Love Triangle; theme: Love Polygon
An anime with an arranged marriage | tag: Arranged Marriage
An anime where the main couple lives together | tag: Cohabitation
An anime with an age-gap romance | tag: Age Gap
An anime with unrequited love | tag: Unrequited Love
An anime about a married couple | tag: Marriage
An anime where someone raises a child | tag: Parenthood; tag: Adoption; theme: Childcare
An anime about family life | tag: Family Life
A coming-of-age anime | tag: Coming of Age
An anime about war | tag: War
An anime with a conspiracy | tag: Conspiracy
An anime with terrorists | tag: Terrorism
A crime anime | tag: Crime
An anime where the main character is on the run | tag: Fugitive
An anime about bullying | tag: Bullying
An anime with a curse | tag: Curses
An anime about exorcists | tag: Exorcism
An anime about royalty | tag: Royal Affairs; tag: Kingdom Management
An anime about politics | tag: Politics
An anime about a lost civilization | tag: Lost Civilization
An anime about a journey | tag: Travel
An anime about the afterlife | tag: Afterlife
An anime about myths and legends | tag: Mythology; theme: Mythology
An anime with a giant monster | tag: Kaiju
An anime with transformation sequences | tag: Henshin
An anime with superpowers | tag: Super Power; theme: Super Power
An anime about magic | tag: Magic

[Settings]
An anime set in space | tag: Space; theme: Space
An anime set after the apocalypse | tag: Post-Apocalyptic
An anime set in a dystopia | tag: Dystopian
An anime set inside a video game | tag: Virtual World; theme: Video Game
An anime set in the countryside | tag: Rural
An anime set by the sea | tag: Coastal
An anime set in the snow | tag: Snowscape
An anime set in a desert | tag: Desert
An anime set in a dungeon | tag: Dungeon
An anime set in a prison | tag: Prison
An anime set at a boarding school | tag: Boarding School
An anime set at a university | tag: College
An anime set in a restaurant or café | tag: Restaurant
An anime set at a workplace | theme: Workplace
An anime set outside Japan | tag: Foreign
An anime with a medieval setting | tag: Medieval
A historical anime | theme: Historical; tag: Historical
An anime with a steampunk world | tag: Steampunk
An anime with a cyberpunk world | tag: Cyberpunk
An anime with ships | tag: Ships
An anime with trains | tag: Trains
An anime about flying or planes | tag: Aviation
An anime about camping or the outdoors | tag: Outdoor Activities
An anime about a school club | tag: School Club

[Activities]
An anime about food | tag: Food
An anime about a band | tag: Band
An anime about music | theme: Music
An anime about drawing or making manga | tag: Drawing
An anime about writing | tag: Writing
An anime about acting | tag: Acting; theme: Performing Arts
An anime about photography | tag: Photography
An anime about art | theme: Visual Arts
An anime with sword fights | tag: Swordplay
An anime with martial arts | tag: Martial Arts; theme: Martial Arts
An anime with archery | tag: Archery
An anime with guns | tag: Guns
An anime about gambling | tag: Gambling
A sports anime | genre: Sports
An anime about a team sport | theme: Team Sports
An anime about running | tag: Athletics
An anime about working out | tag: Fitness
An anime about racing | theme: Racing
An anime about farming | tag: Agriculture
An anime about video games | tag: Video Games; theme: Video Game
An anime about strategy games | theme: Strategy Game
An anime about medicine | tag: Medicine
An anime about money and business | tag: Economics
An anime about otaku | tag: Otaku Culture; theme: Otaku Culture
An anime about show business | theme: Showbiz
An anime about taming monsters | tag: Creature Taming

[Style]
An anime with cute girls doing cute things | tag: Cute Girls Doing Cute Things; theme: CGDCT
An anime with cute boys doing cute things | tag: Cute Boys Doing Cute Things
A cozy, relaxing anime | tag: Iyashikei; theme: Iyashikei
A magical girl anime | theme: Mahou Shoujo
A mecha anime | theme: Mecha; tag: Real Robot; tag: Super Robot
A parody anime | tag: Parody; theme: Parody
A slapstick comedy | tag: Slapstick; theme: Gag Humor
An absurd comedy | tag: Surreal Comedy
A satire | tag: Satire
A tragic anime | tag: Tragedy
A gory anime | theme: Gore; tag: Gore
A body horror anime | tag: Body Horror
A horror anime | genre: Horror
A psychological anime | theme: Psychological
A philosophical anime | tag: Philosophy
A mystery anime | genre: Mystery
A suspenseful anime | genre: Suspense
A romance anime | genre: Romance
A romantic comedy | genre: Romance & genre: Comedy
A harem anime | theme: Harem; tag: Female Harem
A reverse harem anime | theme: Reverse Harem; tag: Male Harem
A yuri anime | tag: Yuri; genre: Girls Love
A boys' love anime | tag: Boys' Love; genre: Boys Love
A fantasy anime | genre: Fantasy
A sci-fi anime | genre: Sci-Fi
An action anime | genre: Action
A comedy anime | genre: Comedy
A drama anime | genre: Drama
A slice-of-life anime | genre: Slice of Life
A supernatural anime | genre: Supernatural
An adventure anime | genre: Adventure
A shounen anime | demographic: Shounen
A seinen anime | demographic: Seinen
A shoujo anime | demographic: Shoujo
A josei anime | demographic: Josei
An award-winning anime | genre: Award Winning
An anime that breaks the fourth wall | tag: Meta
An anime told out of order | tag: Achronological Order
A noir anime | tag: Noir
An anime animated in 3D | tag: Full CGI

[Studios and sources]
An anime by MAPPA | studio: MAPPA
An anime by Kyoto Animation | studio: Kyoto Animation
An anime by Studio Trigger | studio: Trigger
A Studio Ghibli film | studio: Studio Ghibli
An anime by Bones | studio: Bones
An anime by Wit Studio | studio: Wit Studio
An anime by Madhouse | studio: Madhouse
An anime by Shaft | studio: Shaft
An anime by A-1 Pictures | studio: A-1 Pictures
An anime by CloverWorks | studio: CloverWorks
An anime by Toei Animation | studio: Toei Animation
An anime by Sunrise | studio: Sunrise
An anime by P.A. Works | studio: P.A. Works
An anime by Production I.G | studio: Production I.G
An anime by Studio Pierrot | studio: Studio Pierrot
An anime by J.C.Staff | studio: J.C.Staff
An anime by ufotable | studio: ufotable
An anime by David Production | studio: David Production
An anime by White Fox | studio: White Fox
An anime by Doga Kobo | studio: Doga Kobo
An anime by CoMix Wave Films (Makoto Shinkai's studio) | studio: CoMix Wave Films
An anime based on a light novel | source: Light novel
An anime based on a web manga | source: Web manga
An anime based on a visual novel | source: Visual novel
An anime based on a video game | source: Game
An anime based on a novel | source: Novel
An anime based on a four-panel comic | source: 4-koma manga
An original anime, not adapted from anything | source: Original
An anime movie | type: Movie
An anime released online first | type: ONA
A long-running anime (100+ episodes) | episodes: 100+

[Your prompts]
# Written by hand: nothing in the anime data can tell which anime fit these, so they're offered on any playlist.
An anime with a beach episode
An anime with a hot springs episode
An anime with a tournament arc
An anime with a training arc
An anime with a school festival
An anime you'd show someone new to anime
An anime with an iconic villain
An anime that deserves another season
An anime with an iconic opening
An anime with a great ending song
An anime that made you cry
An anime with a great food scene
An anime everyone has seen
An anime with a famous plot twist
An anime you'd happily rewatch
An anime with a famous meme
An anime with an overpowered main character
An anime with a time loop
An anime with a talking cat
An anime with a pirate
An anime with a dog
An anime with a red-haired main character
An anime with a character who wears glasses
An anime with a white-haired character
An anime with a giant robot
"""
