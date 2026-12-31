import tkinter as tk

from _app_scripts.ui.scaling import scl
from _app_scripts.ui import windowing
from _app_scripts.data import config_io
from core.game_state import state

# ── Module-level window reference ─────────────────────────────────────────────
_tutorial_window = None
ROOT_FONT = ("Segoe UI", scl(9, "UI"))


def open_tutorial_popup():
    """Open the configured Help & Tutorial popup."""
    def _on_close(show_on_startup):
        state.controls.tutorial_shown = not show_on_startup
        config_io.save_config()

    show_tutorial_popup(
        state.widgets.root,
        bg_color=state.colors.BACKGROUND_COLOR,
        hl_color=state.colors.HIGHLIGHT_COLOR,
        root_font=ROOT_FONT,
        get_window_pos=windowing.get_window_position_and_setup,
        is_shown=state.controls.tutorial_shown,
        on_close=_on_close,
    )

# ── Tutorial content ──────────────────────────────────────────────────────────
# Structure: list of section dicts, each with:
#   "title"   – display name
#   "icon"    – emoji shown left of title (optional)
#   "content" – list of (tag, value) tuples rendered in the content pane
#   "subs"    – list of child section dicts (same structure, recursive)
#
# Content tags:
#   ("h1",  "Title text")          – large bold underlined heading
#   ("h2",  "Subtitle text")       – medium bold underlined subheading
#   ("p",   "Body text")           – normal paragraph
#   ("b",   "Bold text")           – bold inline line
#   ("ul",  ["item", ...])         – bulleted list
#   ("tip", "Tip text")            – highlighted callout box
#   ("sep",)                       – vertical whitespace separator

TUTORIAL_CONTENT = [
    {
        "title": "Welcome & Start", "icon": "👋",
            "content": [
                ("h1",  "Welcome to the Guess The Anime Playlist Tool!"),
                ("p",   "This tool lets you run and create anime opening/ending theme guessing games/quizzes. "
                        "It has lots of functionality, and is honestly quite bloated with features. "
                        "I'll try my best to explain them all in this tutorial."),
                ("h2",  "New here? Go to the next page"),
                ("p",   "Press Next Page at the bottom of this window to open First Steps. "
                        "It walks you through getting the anime data, playing your first themes, and hosting party games."),
                ("tip", "Almost all menu options have tooltips explaining their function."),
                ("tip", "This tutorial is a work in progress(10% I'd say so far), and will be expanded over time to cover all features. "
                        "If you stumble across this program and have questions, you can reach out on GitHub or Discord (Ramun_Flame)."),
            ],
        "subs": [
            {
                "title": "First Steps",
                "content": [
                    ("h1",  "First Steps"),
                    ("p",   "You don't need any files of your own: the app streams openings and endings from AnimeThemes and AniSongDB. "
                            "It can also play themes you've downloaded."),
                    ("h2",  "1. Download the anime data and censors"),
                    ("ul",  [
                        "The app offers both the first time it starts. Say Yes to both.",
                        "The anime data has the titles, songs, covers, characters and scores, and the list of themes to stream. Without it, there's almost nothing to play.",
                        "The censors cover titles and NSFW moments in the videos, so they don't give the answer away.",
                        "If you said No, get them from FILE → Import → Import Data (from GitHub) and FILE → Import → Import Censors (Ramun's).",
                    ]),
                    ("h2",  "2. Start the web server"),
                    ("ul",  [
                        "The web server is a web page. You run the game from it, and your players join on it from their own devices.",
                        "FILE → Start Web Server (Quick Link) lets people join online, with no account or setup. The first time, it offers to download a small program it needs.",
                        "FILE → Start Local Server is only for devices on the same Wi-Fi or network as this PC. It's also fine if you're just trying things out.",
                        "If you don't have a Host Password yet, the app asks you to set one. It unlocks the host controls, so don't share it with your players. "
                        "You can change it in FILE → Configuration Settings.",
                    ]),
                    ("h2",  "3. Open the host controls"),
                    ("ul",  [
                        "This is the easiest way to run the game. Use FILE → Open Host Page, then enter a name and your Host Password. Your browser remembers both for next time.",
                        "The controls open on the left: Play, Next, volume, the playlist, and buttons to reveal the answer or ask a bonus question. "
                        "If they're closed, click ⏯️ at the bottom of the page.",
                        "More… has everything else, like lightning rounds, party games and playlists. Edit Pins picks which buttons stay on the main controls.",
                        "To use another device, open the player link on it, click 🔒 Host under the Join button, and enter the password there.",
                    ]),
                    ("h2",  "4. Play some themes"),
                    ("ul",  [
                        "Once the data is in, the app makes an Infinite playlist for you, which picks a new theme each time. Press Next to start it. "
                        "The first theme can take a few seconds to be ready.",
                        "Players guess the anime while the theme plays. Press Info Popup to show the answer.",
                        "To pick harder or easier themes, use More… → Difficulty. To make a different playlist, use PLAYLIST → Create Playlist in the app.",
                        "To use your own files too, choose their folder in FILE → Choose Theme Directory. Subfolders are searched as well.",
                    ]),
                    ("h2",  "5. Invite players"),
                    ("ul",  [
                        "Send your players the link from FILE → Show Player Link, or click PLAYER LINK on the host page to copy it. They open it and enter a name.",
                        "Players also need to see and hear the themes, for example by you sharing the app's video window in a Discord call.",
                    ]),
                    ("h2",  "6. Play a party game or a lightning round"),
                    ("ul",  [
                        "On the host page, use More… → Party or More… → Lightning. In the app, they're under QUEUE ROUND. Both use the anime in your current playlist.",
                        "Press Next to open a party game on the screen, then start it once everyone's in. Each game explains its rules on the screen and on the player page.",
                        "A lightning round starts when you press Next.",
                    ]),
                    ("h2",  "More to explore"),
                    ("ul",  [
                        "To keep score on the screen, use FILE → Download Scoreboard.",
                        "Everything can also be done from the app's own menus. Feel free to explore them, and discover functionality.",
                    ]),
                    ("tip", "The above steps are just a quick way to get started. The rest of the tutorial will go in depth on all features, and how to use them effectively.")
                ],
            },
            {
                "title": "About This Tutorial",
                "content": [
                    ("h1",  "About This Tutorial"),
                    ("p",   "I went back and forth about how to best structure this tutorial. "
                            "I felt the best course of action was to just have it follow the same structure as the menus. "
                            "So if you want to learn about a specific feature, you can just find the relevant section in the tutorial that matches the menu structure. "
                            "It's not meant for you to read every page before starting. Go to the First Steps section to get up and running, "
                            "and then refer back to other sections as you explore the features of the program.")
                ],
            },
            {
                "title": "Requirements",
                "content": [
                    ("h1",  "Requirements"),
                    ("p",   "This tool is designed to run on Windows 10 or later. "
                            "It may work on other platforms but I haven't tested it."),
                    ("ul",  [
                        "(Optional) FFMPEG installed and added to PATH for youtube video downloading and file editing.",
                        "(Optional) cloudflared, Cloudflare's free tunnel program, so players can join the Web Server online. "
                        "The app offers to download it the first time you start a Quick Link. See FILE → Web Server."
                    ]),
                ],
            },
        ],
    },
    {
        "title": "Metadata & Import",
        "content": [
            ("h1",  "Metadata & Import"),
            ("p",   "Metadata provides full information for each theme, like full titles, song names, etc. "
                    "You can build the playable catalog directly from AnimeThemes and AniSongDB; the imported "
                    "metadata package adds richer ratings, tags, characters, and other information."),
            ("h2",  "Importing Metadata"),
            ("ul",  [
                "The app offers to import it from GitHub the first time it starts, and again whenever there's a newer version.",
                "If you want to trigger this manually you can use FILE → Import → Import Data (from GitHub).",
                "Import it unless you have a reason not to. Without it, the only way to get themes to stream is to refresh the AnimeThemes and AniSongDB catalogs yourself, "
                "and the lightning rounds and party games are missing much of what they use."
            ]),
            ("h2",  "Metadata Sources"),
            ("ul",  [
                "Metadata is from AnimeThemes, AniSongDB, MyAnimeList, AniList, and AniDB.",
                "AnimeThemes and AniSongDB: Song, artist, and streamable theme information.",
                "myanimelist: Basic anime information, cover, trailer, members, and score.",
                "anilist: Members, score, ranks, character, and tag information.",
                "anidb: Episodes, characters, and tags."
            ]),
        ],
        "subs": [
            {
                "title": "Fetching Metadata",
                "content": [
                    ("h1",  "Fetching Metadata"),
                    ("p",   "If you do not import metadata from GitHub, or have files not included in the imported "
                            "data you can fetch it in the program as long as the file is named properly. When playing a file, "
                            "you can use THEME → Fetch Theme Data to grab metadata for that theme. It must follow the rules below to succeed."),
                    ("h2",  "Files from animethemes.moe"),
                    ("ul",  [
                        "Use FILE → Refresh Metadata → Refresh AnimeThemes Catalog once to download the complete playable catalog.",
                        "The refresh works without imported metadata or local files. Use a playlist option that includes streaming themes to browse and play the remote catalog.",
                        "Downloaded AnimeThemes files are compatible without any further changes, as long as you keep their original filenames."
                    ]),
                    ("h2",  "Files from AniSongDB / Anime Music Quiz"),
                    ("ul",  [
                        "Use FILE → Refresh Metadata → Refresh AniSongDB Catalog once to download the complete catalog.",
                        "Their files have random letters and numbers for a name, like megmfn.webm. Keep that name and the app recognises them.",
                        "If you rename one, add its AMQ song ID as [ASDB]123 or [AMQ]123, or its ANN song ID as [ANNSONG]123.",
                        "Themes that only AniSongDB has can be added to playlists and streamed, like the ones from AnimeThemes. "
                        "If AnimeThemes or your own files already have a theme, the AniSongDB video is just another version you can pick for it."
                    ]),
                    ("h2",  "Files not from animethemes.moe, but have entries on myanimelist",),
                    ("ul",  [
                        "Name these following the following format:",
                        "AnimeTitle-OP1-[MAL]123[ART]Artist Name[SNG]Song Name.webm",
                        "The AnimeTitle can be anything, and doesn't matter.",
                        "The slug after must be OP or ED, and a number.",
                        "If it's a special theme, you can use an underscore after the number (OP1_EN).",
                        "You can also add version numbers, like OP1v2.",
                        "The [MAL] tag is required, and is the ID from the url on the anime's myanimelist page.",
                        "For example, for https://myanimelist.net/anime/12345/Example_Anime, the MAL ID is 12345.",
                        "The [ART] and [SNG] tags are for the theme's artist and song name. These are optional, but recommended to add.",
                        "Anidb and Anilist data is fetched based on the MAL ID, but [ADB] and [ALT] tags can be added if it's not fetching the correct data.",
                        "When [SNG] or [ART] is missing, the app fills it in from AniSongDB if it can tell which song it is. Tags in the filename always come first.",
                    ]),
                    ("h2",  "Game Themes"),
                    ("ul",  [
                        "Game themes that are on igdb.com can be added using the same format above.",
                        "Just replace the [MAL] tag with [IGDB], and put the game's IGDB ID there instead.",
                        "GameTitle-OP1-[IGDB]123[ART]Artist Name[SNG]Song Name.webm",
                        "This Id is not in the url of the igdb page, but on the right side of the page."
                    ]),
                    ("h2",  "Other Themes"),
                    ("ul",  [
                        "Anything that doesn't meet the above requirements can only get metadata if manually provided.",
                        "You need to create a manual_metadata.json file in the metadata folder, and add entries for each file there.",
                        "This would follow the same format as the anime_metadata file, so you can just copy paste an entry from there and fill it out.",
                        "Replace the entry's ID (the top level label, usually the MAL ID) with a unique ID of your choosing. Use letters in it, to avoid duplicating a MAL ID.",
                        "Then name the file with the ID tagged, like the following.",
                        "ThemeTitle-OP1-[ID]UniqueID.webm"
                    ]),
                    ("sep",),
                    ("tip", "Although all the examples use .webm, that is not required and other formats can be used."),
                ],
            },
        ]
    },
    {
        "title": "FILE [🛠]", "icon": "📁",
        "content": [
            ("h1", "FILE [🛠]"),
            ("p", "The FILE menu has everything around the game itself: where your themes are, the metadata that describes them, "
                  "the web server players join, the scoreboard, your session history and the app's settings."),
            ("ul", [
                "Choose Theme Directory: the folder with your local theme files.",
                "Import and Export Data: get the shared metadata package and censors, or save your own metadata.",
                "Fetch All Missing Metadata and Refresh Metadata: fill in or update metadata from its sources.",
                "Start Web Server (Quick Link), Start Local Server, Start Web Server and Show Player Link: the player page.",
                "Open Scoreboard and the other scoreboard items: the Universal Scoreboard program.",
                "Reset Session History: start a fresh session log.",
                "Configuration Settings: volume, colors, API keys, the web server and more.",
                "Help & Tutorial opens this window. View on GitHub, Check for Updates and Exit do what they say.",
            ]),
        ],
        "subs": [
            {
                "title": "Choose Theme Directory",
                "content": [
                    ("h1", "Choose Theme Directory"),
                    ("p", "Choose the folder where your anime themes are stored. By default, the folder is set to a "
                          "themes folder in the same directory as the app, but you can change it to any folder. "
                          "The program will search subfolders in the chosen directory, so pick the top-level folder. "
                          "The app expects files from AnimeThemes (torrent or downloaded), but you can use any files as long as they are named properly. "
                          "Check the Fetching Metadata section above to see how to name files, if you want them to be able to fetch metadata. "
                          "You can play them without fetching metadata though, just the filename will be visible when playing.")
                ],
            },
            {
                "title": "Import [🛠]",
                "content": [
                    ("h1", "Import"),
                    ("p", "Import metadata or censors from GitHub. This is automatically checked on start up, "
                          "but if you decline an update you will not be asked again until the next one. Use this button to trigger it manually. "
                          "I manually upload my metadata to GitHub for user convenience, but you can also get metadata on your own for local files. "
                          "Check the Metadata & Import section above for more information."),
                ],
                "subs": [
                    {
                        "title": "Import Data (from GitHub) [🛠]",
                        "content": [
                            ("h1", "Import Data (from GitHub) [🛠]"),
                            ("p", "Downloads the metadata package from this program's GitHub page and merges it into your metadata. "
                                  "It has titles, songs, artists, scores, tags, characters and more, so you don't have to fetch them all yourself."),
                            ("ul", [
                                "An entry in the package replaces the same entry in your metadata. Entries only you have are kept.",
                                "Your own corrections (the metadata override files) are never changed, and still apply on top.",
                                "On startup the app checks for a newer package and offers to import it. Turn this off under Startup Checks in FILE → Configuration Settings.",
                                "To import a package someone exported for you, put it in the metadata folder as metadata_package.zip and start the app. "
                                "It offers to import it, and deletes the zip once it has.",
                            ]),
                        ],
                    },
                    {
                        "title": "Import Censors (Ramun's) [🛠]",
                        "content": [
                            ("h1", "Import Censors (Ramun's) [🛠]"),
                            ("p", "Censors are boxes drawn over parts of a theme's video that would give the answer away, like a title card in an opening. "
                                  "They show while TOGGLES → Censors Toggle is on."),
                            ("ul", [
                                "This downloads Ramun's censors and saves them as ramuns_censors.json in the censors folder, replacing the last copy. "
                                "Ramun's cover censors come with them.",
                                "Your own censors are in their own file (censors.json) and aren't changed.",
                                "Every .json file in the censors folder is used, so censor files someone shares with you can go there too.",
                                "On startup the app checks for newer censors and offers to import them (Startup Checks in FILE → Configuration Settings).",
                            ]),
                        ],
                    },
                ],
            },
            {
                "title": "Export Data [🛠]",
                "content": [
                    ("h1", "Export Data [🛠]"),
                    ("p", "Saves all your metadata into one zip file (metadata_package.zip by default), as a backup or to give to someone."),
                    ("ul", [
                        "It holds the same files as the GitHub package: the anime, AniList, AniDB, AnimeThemes, AniSongDB and AI metadata, and your metadata overrides.",
                        "Themes, playlists, censors and settings aren't included.",
                        "To load it on another PC, see FILE → Import → Import Data (from GitHub).",
                    ]),
                ],
            },
            {
                "title": "Fetch All Missing Metadata [🛠]",
                "content": [
                    ("h1", "Fetch All Missing Metadata [🛠]"),
                    ("p", "Finds every theme missing its MyAnimeList, AniList or AniDB data and fetches it. "
                          "This covers your local files and the streaming themes from the catalogs."),
                    ("ul", [
                        "Before it starts, it shows how many entries each source is missing. "
                        "AniDB only allows about one request every 5 seconds, so a big fetch can take hours. It says how long before you start.",
                        "It runs in the background while you use the app, and saves as it goes. If it's stopped, run it again to carry on.",
                        "Entries a source confirmed it doesn't have are skipped for 30 days, then tried again.",
                        "To fetch just the theme that's playing, use THEME → Fetch Theme Data. "
                        "Auto Fetch Missing in FILE → Configuration Settings fetches missing data for each theme as it plays.",
                    ]),
                ],
            },
            {
                "title": "Refresh Metadata [🛠]",
                "content": [
                    ("h1", "Refresh Metadata [🛠]"),
                    ("p", "Fetching only fills in what's missing. Refreshing downloads the data again even if you have it, "
                          "to pick up new themes and numbers that change, like scores and members."),
                    ("ul", [
                        "Refresh AnimeThemes Catalog and Refresh AniSongDB Catalog: the full list of themes each site has, for streaming and downloading.",
                        "Refresh Tenrai (MAL), Refresh AniList and Refresh IGDB: the details for the themes in your theme directory.",
                    ]),
                    ("tip", "If you import the metadata package, you mostly don't need these. They're for keeping up to date between packages."),
                ],
                "subs": [
                    {
                        "title": "Refresh AnimeThemes Catalog [🛠]",
                        "content": [
                            ("h1", "Refresh AnimeThemes Catalog [🛠]"),
                            ("p", "Downloads the full AnimeThemes catalog: every anime, song, artist, theme version and video they host. "
                                  "These themes can then be played from playlists that include streaming themes, "
                                  "even with no local files and no imported metadata."),
                            ("ul", [
                                "It takes about 50 requests to AnimeThemes.",
                                "Your local, manual and AniSongDB metadata is kept.",
                                "Run it again now and then to add newly released themes.",
                            ]),
                        ],
                    },
                    {
                        "title": "Refresh AniSongDB Catalog [🛠]",
                        "content": [
                            ("h1", "Refresh AniSongDB Catalog [🛠]"),
                            ("p", "Downloads AniSongDB's full catalog. It's used to recognise AniSongDB and Anime Music Quiz files, "
                                  "and fills gaps in the AnimeThemes catalog."),
                            ("ul", [
                                "Themes AnimeThemes doesn't have are added for playlists and streaming.",
                                "For themes that AnimeThemes or a local file already covers, the AniSongDB video is offered as another version in the theme's version list.",
                                "The full catalog is kept in its own compressed metadata file.",
                            ]),
                        ],
                    },
                    {
                        "title": "Refresh Tenrai (MAL) [🛠]",
                        "content": [
                            ("h1", "Refresh Tenrai (MAL) [🛠]"),
                            ("p", "Downloads the MyAnimeList data again, through the Tenrai API, for the anime in your theme directory: "
                                  "score, members, popularity and the rest of the basic anime information."),
                            ("ul", [
                                "It asks how many years back to refresh. For example, 2 refreshes anime that aired from two years ago onwards. "
                                "Leave it empty to refresh everything.",
                                "Scores and members change all the time, so this keeps the Score, Members and Popularity Rank bonus questions accurate.",
                                "It runs in the background.",
                            ]),
                        ],
                    },
                    {
                        "title": "Refresh AniList [🛠]",
                        "content": [
                            ("h1", "Refresh AniList [🛠]"),
                            ("p", "Downloads the AniList data again for the anime in your theme directory: scores, rankings, tags and characters."),
                            ("ul", [
                                "Like Refresh Tenrai, it asks how many years back to refresh. Leave it empty for everything.",
                                "AniList allows about 30 requests a minute, so the app spaces them out.",
                            ]),
                        ],
                    },
                    {
                        "title": "Refresh IGDB [🛠]",
                        "content": [
                            ("h1", "Refresh IGDB [🛠]"),
                            ("p", "Downloads the IGDB data again for the game themes in your theme directory "
                                  "(files tagged [IGDB], see Metadata & Import → Fetching Metadata)."),
                            ("ul", [
                                "It needs an IGDB Client ID and Client Secret in FILE → Configuration Settings. Get them for free at dev.twitch.tv.",
                                "When it's done, it says how many games it refreshed and how many failed.",
                            ]),
                        ],
                    },
                ],
            },
            {
                "title": "Web Server [🛠]",
                "content": [
                    ("h1", "Web Server [🛠]"),
                    ("p", "The web server is the player page: a web page players open on their own device to answer bonus questions, "
                          "buzz in, send reactions and play the party games. The host can use it too, to run the game from a browser."),
                    ("h2", "Starting it"),
                    ("ul", [
                        "FILE → Start Web Server (Quick Link): players join online. No account or setup.",
                        "FILE → Start Local Server: only devices on the same Wi-Fi or network as this PC can join. It opens the page in your browser.",
                        "FILE → Start Web Server: players join online through your own tunnel. It shows once you've set one up (see below). "
                        "Auto-start Web Server in FILE → Configuration Settings starts this one with the app.",
                        "Only one can run at a time. While one is running, the same menu item stops it.",
                    ]),
                    ("h2", "The player link"),
                    ("ul", [
                        "FILE → Show Player Link shows the link players open, with a Copy button. Share it, for example in your Discord chat.",
                        "The link also shows on the screen while a party game waits for players, and in the scoreboard rules if your rules file has a server footer.",
                        "On the host page, the PLAYER LINK button at the top copies it.",
                    ]),
                    ("h2", "Quick Link"),
                    ("ul", [
                        "The first time, the app offers to download cloudflared, Cloudflare's free tunnel program (about 55 MB). It's saved next to this program.",
                        "The Player Link window opens and shows the link, usually within 20 seconds. You can share it right away. If it doesn't open, wait a minute and try again.",
                        "The link is random and changes every time you start the web server. If the connection closes, the app gets a new link and shows it. "
                        "Players then need the new one.",
                        "If it can't start, the Player Link window says why. Cloudflare limits how often you can ask for a link, so if it says so, wait at least 15 minutes before trying again.",
                        "Cloudflare offers these links for testing and doesn't guarantee they stay up.",
                    ]),
                    ("h2", "Local Server"),
                    ("p", "Windows may ask to let the program through the firewall the first time. Allow it, or other devices can't join."),
                    ("h2", "Your own tunnel (optional)"),
                    ("p", "For a link that never changes, set up your own tunnel in FILE → Configuration Settings. "
                          "If you set up both, Cloudflare takes priority."),
                    ("ul", [
                        "Cloudflare Tunnel: needs a Cloudflare account and your own domain on Cloudflare. Create a tunnel in the Cloudflare Zero Trust dashboard "
                        "(Networks → Tunnels) with a public hostname pointing at http://localhost:8080. Then paste its token into Cloudflare Tunnel Token "
                        "and the address into Cloudflare Public URL. These settings show once cloudflared is next to the program.",
                        "ngrok: needs an ngrok account, ngrok.exe next to the program (or on PATH) and your authtoken added (ngrok config add-authtoken). "
                        "Put your free static domain in Ngrok Domain. The free plan allows 1 GB of data and 20,000 requests a month, "
                        "and shows players a warning page on their first visit.",
                    ]),
                    ("h2", "The host page"),
                    ("p", "The host page is the player page with the host controls added. It's the easiest way to run the game."),
                    ("ul", [
                        "The app asks you to set a Host Password when you start a server without one. You can change it in FILE → Configuration Settings.",
                        "On this PC, use FILE → Open Host Page and enter a name and the password. Your browser remembers them.",
                        "On another device, open the player link, click 🔒 Host under the Join button and enter the password there. "
                        "A Quick Link changes every time, so you'll need to enter it again each time.",
                        "Playback, bonus questions and reveals are on the main controls, and More… has the rest. "
                        "Use Edit Pins in More… to choose and arrange the buttons on the main controls.",
                        "To use the controls without going online, use FILE → Start Local Server.",
                    ]),
                ],
            },
            {
                "title": "Scoreboard [🛠]",
                "content": [
                    ("h1", "Scoreboard [🛠]"),
                    ("p", "The Universal Scoreboard is a separate program that shows your players' scores in its own window. "
                          "Points players win on the player page are added to it for you, and you can change scores in it yourself. "
                          "It also keeps past sessions."),
                    ("h2", "Getting it"),
                    ("ul", [
                        "FILE → Download Scoreboard downloads universal_scoreboard.exe (about 45 MB) from GitHub and saves it next to this program. "
                        "The item goes away once it's there.",
                        "FILE → Open Scoreboard starts it, and Close Scoreboard closes it. "
                        "Auto-start Scoreboard and Auto-exit Scoreboard in FILE → Configuration Settings open and close it with the app.",
                        "Update Scoreboard asks it to check for a newer version and install it.",
                    ]),
                    ("h2", "Scoreboard Actions"),
                    ("p", "These show in the FILE menu while the scoreboard runs:"),
                    ("ul", [
                        "Toggle Visibility: show or hide it.",
                        "Flip Alignment: move it between the left and right side. If you keep it on the right, "
                        "turn on Inverted Positions in FILE → Configuration Settings so the app's displays move out of its way.",
                        "Toggle Extended Stats: show or hide its extended statistics.",
                        "Grow and Shrink: make it bigger or smaller.",
                    ]),
                    ("h2", "Rules"),
                    ("ul", [
                        "The scoreboard can show the rules of your game. Pick a rules file with Rules File in FILE → Configuration Settings.",
                        "The rules folder next to the program has Example Rules.json. Copy it, rename it and edit it.",
                        "A rules file has lines for normal play and for the anime, character and trivia lightning rounds. "
                        "The scoreboard shows the set for the current round, and the player page shows them too.",
                        "During a party game the scoreboard shows that game's goal and scoring instead, with nothing to add to the file.",
                        "Lines under server_footer show under the rules while the web server is online, with [URL] replaced by the player link. A long link is split over a few lines.",
                    ]),
                    ("tip", "Sync Scoreboard Colors in FILE → Configuration Settings keeps the scoreboard's colors matching the app's Background Color and Text Color."),
                ],
            },
            {
                "title": "Reset Session History [🛠]",
                "content": [
                    ("h1", "Reset Session History [🛠]"),
                    ("p", "The session history is the log of your game: every theme played, and the bonus answers and points. "
                          "The menu item shows how many themes it has, like Reset Session History [42]."),
                    ("ul", [
                        "Resetting clears it and starts a new session. It can't be undone.",
                        "It also clears the score changes the scoreboard logged for the session.",
                        "If you close the app and open it again within 3 hours, the session carries on. After that, a new one starts.",
                        "A text copy is saved in the sessions folder every 100 themes and when you show INFORMATION → End Screen.",
                        "Players can read it with the SESSION HISTORY button on the player page.",
                        "PLAYLIST → Create Playlist → From Session Log makes a playlist from a session's themes.",
                    ]),
                ],
            },
            {
                "title": "Configuration Settings [🛠]",
                "content": [
                    ("h1", "Configuration Settings [🛠]"),
                    ("p", "Opens the settings window. Hover over a setting to see what it does, then press SAVE SETTINGS. "
                          "Some settings only show when they apply, like the scoreboard settings once the scoreboard is downloaded."),
                    ("ul", [
                        "Sound: Volume Level, Stream Volume Boost (for YouTube clips and trailers), BGM Volume and Party Sound Effects Volume.",
                        "Online themes: Themes Cache Size, Auto-Download Themes, Online Source (AnimeThemes or AniSongDB first, or only one), "
                        "Downloaded Files and Excluded Downloads.",
                        "Skip Play Settings: play a set number of seconds of each theme, then jump forward, with fades.",
                        "Look: Background Color and Text Color for the displays on the screen, Inverted Positions, and Scale Main UI (needs a restart).",
                        "Game: Auto Fetch Missing, Special Round Warning, Special Round Playlist, Title Only Info Text, End Session Text and Keep Set Toggles.",
                        "Startup Checks: check for a new version of the app, a new metadata package and new censors when the app starts.",
                        "API keys: YouTube (Clip and OST lightning rounds), OpenAI (Trivia and Emoji lightning rounds), "
                        "SerpAPI (Image lightning round) and IGDB (game metadata). All are optional; only the features that use them need them.",
                        "Scoreboard: Auto-start, Auto-exit, Sync Scoreboard Colors and Rules File. See FILE → Scoreboard.",
                        "Web server: Auto-start, your own tunnel's details and Host Password. See FILE → Web Server.",
                    ]),
                ],
            },
        ],
    },
    {
        "title": "PLAYLIST", "icon": "🎵",
        "content": [
            ("h1",  "Playlists"),
            ("p",   "Playlists hold themes, and are required to use the functions of this program. "
                "When you create a playlist it is stored in the config file. The currently loaded playlist is always "
                "saved in the config file until another playlist is loaded. When you save a playlist, it creates a "
                "playlist file in the playlists folder. This will only contain the playlist in the state it was saved in, "
                "and will not be updated as you make changes to the currently loaded playlist. It must be saved to reflect "
                "those changes. There are a few playlist types, but the metadata, and file distribution is designed to be used "
                "in an Infinite Playlist so I recommend to start there."),
        ],
        "subs": [
            {
                "title": "Create Playlist",
                "content": [
                    ("h1",  "Create Playlist"),
                    ("p",   "Use this to create a new playlist. Each playlist type is explained in the sections below."),
                ],
                "subs": [
                    {
                        "title": "Infinite",
                        "content": [
                            ("h1",  "Infinite Playlist"),
                            ("p",   "The Infinite playlist starts with one theme, and as you play it, it adds themes to the end infinitely. "
                                    "While it does this, it takes into account popularity and release dates of anime to make sure the playlist has an "
                                    "even balance."),
                            ("ul",  [
                                "The app makes one for you the first time you have anime data. To make another:",
                                "Click PLAYLIST → Create Playlist → Infinite",
                                "Choose Local Files Only or Include Streaming Themes",
                                "Set the Difficulty Mode in the PLAYLIST menu.",
                                "By default, new infinite playlists have recommended filters enabled. You can see or change them in PLAYLIST → Filter Playlist → Open Filter Editor."
                            ]),
                            ("h2",  "Difficulty Modes"),
                            ("p",   "Difficulty modes are an easy way to switch between showing popular or more obscure themes. "
                                    "Different modes toggle which popularity groups are included. The default for each group is as follows:\n"
                                    "Easy: Popularity 1-250\n"
                                    "Medium: Popularity 251-1000\n"
                                    "Hard: Popularity 1001 and above\n"
                                    "These can be customized in PLAYLIST → Infinite Settings (difficulty_groups). These are the mode options."),
                            ("ul",  [
                                "Mode: Very Easy — Includes only Easy themes.",
                                "Mode: Easy — Includes Easy and Medium themes.",
                                "Mode: Normal — Includes Easy, Medium, and Hard themes.",
                                "Mode: Hard — Includes Medium and Hard themes.",
                                "Mode: Very Hard — Includes only Hard themes.",
                                "Mode: Random — Includes themes from all difficulty levels, and disables release and popularity balancing for a more chaotic order.",
                            ]),
                            ("h2",  "Infinite Playlist Settings"),
                            ("p",   "Under PLAYLIST → Infinite Settings you can edit specific infinite settings, and save and load templates. Here are the options:"),
                            ("ul",  [
                                "max_history_check: This is how far back in the playlist it will check to boost less played themes. Setting this higher can cause it to run slower.",
                                "difficulty_groups: You can edit the parameters of each difficulty group.",
                                "difficulty_groups > range: Set the minimum and max popularity of the group. Use 'inf' for the max value.",
                                "difficulty_groups > cooldown: Set modifiers for how often themes from this group can show up. It's based on the number of themes in the group, multiplied by this modifier. The first value is how often a series can appear, and the second is how often an individual theme can appear.",
                                "difficulty_groups > file_boost_limit: How much a file can be boosted by being unplayed for awhile.",
                                "minimum_cooldown: The fewest themes that have to play before a series or theme can come up again, in any difficulty mode. It's based on how many are left after filtering. If a normal cooldown is longer, that one is used.",
                                "minimum_cooldown > series_ratio / theme_ratio: How long that gap is, as a share of the series and themes in the playlist. Both default to 0.25 (25 percent). Set either to 0 to disable it.",
                                "minimum_cooldown > series_cap / theme_cap: The longest that gap can be, in themes. The defaults are 20 for a series and 50 for an individual theme. It's only shortened if there's nothing else left to play.",
                                "ending_limit_ratio: Limits the ratio of ending themes to opening themes. 0.5 will not let it exceed 50 percent ending themes. Set to 1 to disable.",
                                "insert_limit_ratio: Limits how many of the recent themes can be insert songs. Defaults to 0.1 (10 percent). Set to 1 to disable. It can go over if there isn't much else to pick from.",
                                "recent_boost_multiplier: This boosts themes from the last 3 seasons, making them more likely to appear and reducing cooldowns. [0] is the most recent season, [1] is the second most recent, and so on.",
                                "favorites_boost_multiplier: This boosts themes marked as favorites, making them more likely to appear and reducing cooldowns. Set to 1 to disable.",
                                "score_boost: This boosts themes based on their score, making higher scored themes more likely to appear. The boost is based on how much higher the score is from the min_score. Set multiplier to 0 to disable.",
                                "group_series: This causes themes from the same series(Like Dr. Stone Season 4, and Season 1), to appear in the same difficulty groups. This causes themes from lower popularities to appear in easier difficulties if they are from the same series as a popular theme. When disabled, themes from later seasons play less if not the same popularity.",
                                "tag_cooldown: This adds a cooldown to themes with the same tag. For example, if you set it to 3, after playing a theme with the 'mecha' tag, it won't play another theme with the 'mecha' tag for at least 3 more themes. Set to 0 to disable.",
                                "include_non_local_files: This setting allows you to include registered themes that are not downloaded on your computer, but are available from AnimeThemes or AniSongDB. These themes will be marked with a streaming tag in the playlist.",
                                "deduplicate_files: This setting deduplicates files with multiple formats, so you don't play the 480p version of a theme if a 720p version exists.",
                                "deduplicate_versions: This will deduplicate different versions for themes, picking the one with the best format, or just the first one if they are the same. Versions are on the same cooldown as each other, so even when it's disabled a different version of a theme won't appear until its file cooldown is up.",
                                "preload_track_count: This controls how many tracks are preloaded ahead. This is mostly useful if you are streaming themes, and should probably not be edited. The preloaded themes don't appear in the playlist, and are fetched in the background.",
                                "show_first_time_plays_on_end_card: Shows on the end screen how many themes played for the first time in this playlist during the session. Lightning rounds don't count. Only for saved infinite playlists that have played at least 1,000 themes."
                            ]),
                            ("sep",),
                            ("h2",  "Detailed Explanation of Infinite Logic"),
                            ("p",   "If you're curious, here's a detailed explanation of the balance/logic of infinite playlists. Basically, it first splits the themes into "
                                    "different difficulty groups as listed above. Then each group is split into 3 even groups by release date. On Normal mode, this results in "
                                    "9 groups of themes(Easy Old, Easy Mid, Easy New, Medium Old, Medium Mid, Medium New, Hard Old, Hard Mid, Hard New). A pattern is randomly created "
                                    "that ensures every three themes in a pattern will include an Easy, Medium, and Hard theme, as well as an Old, Mid, and New theme. An example would be "
                                    "(Hard New, Medium Mid, Easy Old, Easy Mid, Medium New, Hard Old, Medium Old, Easy New, Hard Mid). "
                                    "This ensures a balance of themes so you don't have to wait too long to get a theme from every category. The settings above cover the other boosts and filters that affect the themes played."),
                        ],
                    },
                    {
                        "title": "Standard (all files)",
                        "content": [
                            ("h1",  "Standard Playlist"),
                            ("p",   "Creates a flat playlist from all files in your directory/metadata. "
                                    "This is just a standard playlist as you'd expect, and doesn't need extra explanations "
                                    "like the infinite playlist. Themes are in the order they are found in the directory/metadata."),
                            ("ul",  [
                                "Click PLAYLIST → Create Playlist → Standard",
                                "Choose Local Files Only or Include Streaming Themes",
                                "Supports shuffle, filtering, and manual reordering",
                            ]),
                            ("h2",  "Sort"),
                            ("p",   "You can sort the playlist by various criteria such as title, season, etc."),
                            ("ul",  [
                                "Click PLAYLIST → Sort Playlist → Criteria → Ascending or Descending",
                            ]),
                            ("h2",  "Shuffle"),
                            ("p",   "Shuffling randomizes the order of themes in the playlist. The two types are Random and Weighted."),
                            ("ul",  [
                                "Click PLAYLIST → Shuffle Playlist → Type",
                                "Random Shuffle — Completely random order.",
                                "Weighted Shuffle — Balances popularity, season, and series to create a balanced playlist. "
                                "Similar to the logic of an Infinite playlist, but limited based on the distribution of the files.",
                            ]),
                            ("sep",),
                            ("tip", "If a streamable theme is added to a playlist, it will stream regardless of the option picked at playlist creation. "
                                    "The option only determines if streamable themes are included initially on creation."),
                        ],
                    },
                    {
                        "title": "From AniList ID",
                        "content": [
                            ("h1",  "AniList Playlists"),
                            ("p",   "Generate a playlist directly from an AniList user's anime list. "
                                    "Has the same options as a Standard playlist."),
                            ("ul",  [
                                "PLAYLIST → Create Playlist → From AniList ID",
                                "Choose Local Files Only or Include Streaming Themes",
                                "You will need to provide the AniList username (not the ID number).",
                                "You can choose to include only complete anime, or all in their list.",
                                "You also can decide if you want this playlist to auto update on startup. "
                                "If enabled, it will fetch their list on startup and update the playlist with any new anime or changes to their list. "
                                "This will overwrite any changes you've made to the playlist, including shuffling or reordering.",
                            ]),
                        ],
                    },
                    {
                        "title": "From AnimeThemes Playlist",
                        "content": [
                            ("h1",  "AnimeThemes Playlists"),
                            ("p",   "Generate a playlist directly from an AnimeThemes playlist. "
                                    "Has the same options as a Standard playlist."),
                            ("ul",  [
                                "PLAYLIST → Create Playlist → From AnimeThemes Playlist",
                                "Choose Local Files Only or Include Streaming Themes",
                                "You will need to provide the AnimeThemes playlist ID.",
                                "You also can decide if you want this playlist to auto update on startup. "
                                "If enabled, it will fetch their list on startup and update the playlist with any new anime or changes to their list. "
                                "This will overwrite any changes you've made to the playlist, including shuffling or reordering.",
                            ]),
                        ],
                    },
                    {
                        "title": "From Session Log",
                        "content": [
                            ("h1",  "From Session Log"),
                            ("p",   "Generate a playlist directly from a session log. Will match the themes played in the log, if possible, and mark "
                                    "themes played in lightning rounds accordingly. It cannot replay the lightning rounds the same as the log specifies, "
                                    "it's just to make clear which themes were played as lightning rounds. If played normally, the mark will be removed. "
                                    "Has the same options as a Standard playlist."),
                            ("ul",  [
                                "PLAYLIST → Create Playlist → From Session Log",
                                "You will need to provide the session log file."
                            ]),
                        ],
                    },
                    {
                        "title": "Empty Playlist",
                        "content": [
                            ("h1",  "Empty Playlist"),
                            ("p",   "Creates an empty playlist that you can add themes to manually. "
                                    "This is useful if you want to create a custom playlist with specific themes."),
                            ("ul",  [
                                "Click PLAYLIST → Create Playlist → Empty",
                            ]),
                        ],
                    },
                ],
            },
            {
                "title": "View Playlist [🛠]",
                "content": [
                    ("h1", "View Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] List all themes in the playlist. Scrolls to the current index. Select a theme to jump to it immediately."),
                ],
            },
            {
                "title": "Go to Index [🛠]",
                "content": [
                    ("h1", "Go to Index [🛠]"),
                    ("p", "[WORK IN PROGRESS] Jump to a specific track number in the playlist. Only available for non-infinite playlists."),
                ],
            },
            {
                "title": "Remove Theme [🛠]",
                "content": [
                    ("h1", "Remove Theme [🛠]"),
                    ("p", "[WORK IN PROGRESS] Remove a theme from the playlist. There is a confirmation dialogue after selecting."),
                ],
            },
            {
                "title": "Save Playlist [🛠]",
                "content": [
                    ("h1", "Save Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Save the current playlist to its existing file in the playlists/ folder. "
                         "The current index is also saved so you can resume where you left off."),
                ],
            },
            {
                "title": "Save Playlist As [🛠]",
                "content": [
                    ("h1", "Save Playlist As [🛠]"),
                    ("p", "[WORK IN PROGRESS] Save the current playlist under a new name. "
                         "You will be prompted for a name. Entering an existing name will overwrite it. "
                         "The current index is also saved so you can resume where you left off."),
                ],
            },
            {
                "title": "Load Playlist [🛠]",
                "content": [
                    ("h1", "Load Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Load a saved playlist. Won't interrupt the currently playing theme."),
                ],
            },
            {
                "title": "Load System Playlist [🛠]",
                "content": [
                    ("h1", "Load System Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Load a system playlist: Tagged, Favorite, Blind, Reveal, Mute Reveal, New, or Missing Artists."),
                ],
            },
            {
                "title": "Merge Playlist [🛠]",
                "content": [
                    ("h1", "Merge Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Merge another playlist into the current one. "
                         "Only non-infinite playlists are listed. Duplicates are skipped."),
                ],
            },
            {
                "title": "Delete a Playlist [🛠]",
                "content": [
                    ("h1", "Delete a Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Select a playlist from the list to delete. You will be asked to confirm."),
                ],
            },
            {
                "title": "Filter Playlist [🛠]",
                "content": [
                    ("h1", "Filter Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Create, apply, save, and delete playlist filters."),
                ],
                "subs": [
                    {
                        "title": "Open Filter Editor [🛠]",
                        "content": [
                            ("h1", "Open Filter Editor [🛠]"),
                            ("p", "[WORK IN PROGRESS] Open a window to create, apply, and save playlist filters."),
                        ],
                    },
                    {
                        "title": "Load Saved Filter [🛠]",
                        "content": [
                            ("h1", "Load Saved Filter [🛠]"),
                            ("p", "[WORK IN PROGRESS] Apply a previously saved filter to the current playlist."),
                        ],
                    },
                    {
                        "title": "Delete Saved Filter [🛠]",
                        "content": [
                            ("h1", "Delete Saved Filter [🛠]"),
                            ("p", "[WORK IN PROGRESS] Delete a saved filter. You will be asked to confirm."),
                        ],
                    },
                ],
            },
            {
                "title": "Sort Playlist [🛠]",
                "content": [
                    ("h1", "Sort Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Sort the playlist by various criteria. Only available for non-infinite playlists."),
                ],
                "subs": [
                    {
                        "title": "Filename [🛠]",
                        "content": [
                            ("h1", "Sort by Filename [🛠]"),
                            ("p", "[WORK IN PROGRESS] Sort filenames A → Z (Ascending) or Z → A (Descending)."),
                        ],
                    },
                    {
                        "title": "Title [🛠]",
                        "content": [
                            ("h1", "Sort by Title [🛠]"),
                            ("p", "[WORK IN PROGRESS] Sort by the anime's Japanese title, ascending or descending."),
                        ],
                    },
                    {
                        "title": "English Title [🛠]",
                        "content": [
                            ("h1", "Sort by English Title [🛠]"),
                            ("p", "[WORK IN PROGRESS] Sort by the anime's English title, ascending or descending."),
                        ],
                    },
                    {
                        "title": "Score [🛠]",
                        "content": [
                            ("h1", "Sort by Score [🛠]"),
                            ("p", "[WORK IN PROGRESS] Sort by MAL score, lowest first or highest first."),
                        ],
                    },
                    {
                        "title": "Members [🛠]",
                        "content": [
                            ("h1", "Sort by Members [🛠]"),
                            ("p", "[WORK IN PROGRESS] Sort by MAL member count (popularity), least or most popular first."),
                        ],
                    },
                    {
                        "title": "Season [🛠]",
                        "content": [
                            ("h1", "Sort by Season [🛠]"),
                            ("p", "[WORK IN PROGRESS] Sort by the anime's airing season and year, oldest or newest first."),
                        ],
                    },
                ],
            },
            {
                "title": "Shuffle Playlist [🛠]",
                "content": [
                    ("h1", "Shuffle Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Randomize the order of themes in the playlist. Only available for non-infinite playlists."),
                ],
                "subs": [
                    {
                        "title": "Random [🛠]",
                        "content": [
                            ("h1", "Random Shuffle [🛠]"),
                            ("p", "[WORK IN PROGRESS] Completely random shuffle of the current playlist."),
                        ],
                    },
                    {
                        "title": "Weighted [🛠]",
                        "content": [
                            ("h1", "Weighted Shuffle [🛠]"),
                            ("p", "[WORK IN PROGRESS] Weighted shuffle balancing popular/niche and old/new anime, "
                                 "while avoiding the same series appearing too close together. Ideal for trivia sessions."),
                        ],
                    },
                ],
            },
            {
                "title": "Difficulty Mode [🛠]",
                "content": [
                    ("h1", "Difficulty Mode [🛠]"),
                    ("p", "[WORK IN PROGRESS] Sets the difficulty for infinite playlists by controlling which popularity groups are included. "
                         "Only visible when an infinite playlist is loaded."),
                ],
            },
            {
                "title": "Infinite Settings [🛠]",
                "content": [
                    ("h1", "Infinite Settings [🛠]"),
                    ("p", "[WORK IN PROGRESS] Open the Infinite Settings editor to configure infinite playlist behavior. "
                         "Only visible when an infinite playlist is loaded."),
                ],
            },
            {
                "title": "Bulk Mark Playlist [🛠]",
                "content": [
                    ("h1", "Bulk Mark Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Apply or remove a mark for every theme in the current playlist."),
                ],
                "subs": [
                    {
                        "title": "Bulk Tag Playlist [🛠]",
                        "content": [
                            ("h1", "Bulk Tag Playlist [🛠]"),
                            ("p", "[WORK IN PROGRESS] Bulk tag or untag every theme in the current playlist. Requires confirmation."),
                        ],
                    },
                    {
                        "title": "Bulk Favorite Playlist [🛠]",
                        "content": [
                            ("h1", "Bulk Favorite Playlist [🛠]"),
                            ("p", "[WORK IN PROGRESS] Bulk favorite or unfavorite every theme in the current playlist. Requires confirmation."),
                        ],
                    },
                    {
                        "title": "Bulk Blind Mark Playlist [🛠]",
                        "content": [
                            ("h1", "Bulk Blind Mark Playlist [🛠]"),
                            ("p", "[WORK IN PROGRESS] Bulk blind-mark or unmark every theme. Mutually exclusive with Reveal/Mute Reveal. Requires confirmation."),
                        ],
                    },
                    {
                        "title": "Bulk Reveal Mark Playlist [🛠]",
                        "content": [
                            ("h1", "Bulk Reveal Mark Playlist [🛠]"),
                            ("p", "[WORK IN PROGRESS] Bulk reveal-mark or unmark every theme. Mutually exclusive with Blind/Mute Reveal. Requires confirmation."),
                        ],
                    },
                    {
                        "title": "Bulk Mute Reveal Mark Playlist [🛠]",
                        "content": [
                            ("h1", "Bulk Mute Reveal Mark Playlist [🛠]"),
                            ("p", "[WORK IN PROGRESS] Bulk mute-reveal-mark or unmark every theme. Mutually exclusive with Blind/Reveal. Requires confirmation."),
                        ],
                    },
                ],
            },
        ],
    },
    {
        "title": "QUEUE ROUND [🛠]", "icon": "⚡",
        "content": [
            ("h1", "QUEUE ROUND [🛠]"),
            ("p", "[WORK IN PROGRESS] Queue special round types, lightning rounds, and YouTube videos."),
        ],
        "subs": [
            {
                "title": "Blind Round [🛠]",
                "content": [
                    ("h1", "Blind Round [🛠]"),
                    ("p", "[WORK IN PROGRESS] Queue the next theme as a Blind Round — audio only, screen covered."),
                ],
            },
            {
                "title": "Reveal Round [🛠]",
                "content": [
                    ("h1", "Reveal Round [🛠]"),
                    ("p", "[WORK IN PROGRESS] Queue the next theme as a Reveal Round — visuals are partially obscured (blur, zoom, slice, etc.)."),
                ],
                "subs": [
                    {
                        "title": "Blur [🛠]",
                        "content": [
                            ("h1", "Blur [🛠]"),
                            ("p", "[WORK IN PROGRESS] Gaussian blur — strong at the start, fades as the round progresses."),
                        ],
                    },
                    {
                        "title": "Edge [🛠]",
                        "content": [
                            ("h1", "Edge [🛠]"),
                            ("p", "[WORK IN PROGRESS] Blocks the middle of the screen, showing only the edges. Shrinks the blocked area over time."),
                        ],
                    },
                    {
                        "title": "Grow [🛠]",
                        "content": [
                            ("h1", "Grow [🛠]"),
                            ("p", "[WORK IN PROGRESS] Small window that slowly expands to reveal more of the video."),
                        ],
                    },
                    {
                        "title": "Outline [🛠]",
                        "content": [
                            ("h1", "Outline [🛠]"),
                            ("p", "[WORK IN PROGRESS] Only shows black outlines on white background. Line density increases over time."),
                        ],
                    },
                    {
                        "title": "Pixelize [🛠]",
                        "content": [
                            ("h1", "Pixelize [🛠]"),
                            ("p", "[WORK IN PROGRESS] Heavy pixelation — block size shrinks as the round progresses."),
                        ],
                    },
                    {
                        "title": "Slice [🛠]",
                        "content": [
                            ("h1", "Slice [🛠]"),
                            ("p", "[WORK IN PROGRESS] Two black panels slide apart to reveal a growing strip of video."),
                        ],
                    },
                    {
                        "title": "Wave [🛠]",
                        "content": [
                            ("h1", "Wave [🛠]"),
                            ("p", "[WORK IN PROGRESS] Sine-wave spatial warp — distortion amplitude decreases over time."),
                        ],
                    },
                    {
                        "title": "Zoom [🛠]",
                        "content": [
                            ("h1", "Zoom [🛠]"),
                            ("p", "[WORK IN PROGRESS] Extreme zoom-in on a random region, gradually pulls back to full frame."),
                        ],
                    },
                ],
            },
            {
                "title": "Mute Reveal Round [🛠]",
                "content": [
                    ("h1", "Mute Reveal Round [🛠]"),
                    ("p", "[WORK IN PROGRESS] Queue the next theme as a Mute Reveal Round — visuals partially obscured, audio muted."),
                ],
            },
            {
                "title": "Lightning Rounds [🛠]",
                "content": [
                    ("h1", "Lightning Rounds [🛠]"),
                    ("p", "[WORK IN PROGRESS] Start a lightning round of a chosen type."),
                ],
            },
            {
                "title": "Variety Lightning Round [🛠]",
                "content": [
                    ("h1", "Variety Lightning Round [🛠]"),
                    ("p", "[WORK IN PROGRESS] Start a Variety Lightning Round — randomly picks round types weighted by popularity."),
                ],
            },
            {
                "title": "Lightning Settings [🛠]",
                "content": [
                    ("h1", "Lightning Settings [🛠]"),
                    ("p", "[WORK IN PROGRESS] Edit length, variants, and variety settings for each lightning round type."),
                ],
            },
            {
                "title": "YouTube Videos [🛠]",
                "content": [
                    ("h1", "YouTube Videos [🛠]"),
                    ("p", "[WORK IN PROGRESS] Browse and queue a YouTube video to play after the current theme."),
                ],
            },
            {
                "title": "Archived YouTube Videos [🛠]",
                "content": [
                    ("h1", "Archived YouTube Videos [🛠]"),
                    ("p", "[WORK IN PROGRESS] Browse and queue an archived YouTube video."),
                ],
            },
            {
                "title": "Manage YouTube Videos [🛠]",
                "content": [
                    ("h1", "Manage YouTube Videos [🛠]"),
                    ("p", "[WORK IN PROGRESS] Add, edit, and archive YouTube videos for queuing."),
                ],
            },
            {
                "title": "Fixed Lightning Rounds [🛠]",
                "content": [
                    ("h1", "Fixed Lightning Rounds [🛠]"),
                    ("p", "[WORK IN PROGRESS] Queue up a curated fixed lightning round playlist."),
                ],
            },
            {
                "title": "Manage Fixed Lightning Rounds [🛠]",
                "content": [
                    ("h1", "Manage Fixed Lightning Rounds [🛠]"),
                    ("p", "[WORK IN PROGRESS] Create and manage curated fixed lightning round playlists."),
                ],
            },
            {
                "title": "Party Games [🛠]",
                "content": [
                    ("h1", "Party Games [🛠]"),
                    ("p", "Party games are played on the player page: everyone joins from their own device, and the game shows on the screen. "
                          "They need a web server running (see FILE → Web Server). If none is when you pick a game, the app offers to start one, then queues the game."),
                    ("h2", "Starting a game"),
                    ("ul", [
                        "Click QUEUE ROUND → Party Games and pick a game. The app builds the game's deck from the current playlist, "
                        "and says so if the playlist doesn't have enough for it. An infinite playlist's filter and difficulty mode count too: "
                        "on Mode: Very Easy, only well-known anime come up.",
                        "The game starts when the next theme would play, after any queued YouTube videos, searches or fixed lightning rounds. "
                        "Click it again to take it out of the queue. Only one party game can be queued at a time.",
                        "The screen shows the game's rules and the link to join. Players open the player page, enter a name, and are seated.",
                        "As host, press Start game on the player page, or Next in the app. A 5-second countdown starts; press it again to start at once. "
                        "Each game needs a minimum number of players, listed on its page below.",
                        "Before starting, the host can change the number of rounds, the target score and a few other settings on the player page.",
                        "Players can look through the games and read how to play them at any time with the PARTY GAMES button at the top left of the player page. "
                        "When space is tight, it shows only its dice icon.",
                    ]),
                    ("h2", "During a game"),
                    ("ul", [
                        "Players who join mid-game can usually play the current round while answers or votes are open. "
                        "Games that deal private roles or resources may require waiting.",
                        "Sit out on the player page takes a player out of the turns without losing their score; Deal me back in brings them back.",
                        "The host's Manage Players button sits anyone out or deals them back in. In games with a turn role, "
                        "like the artist in Fan Art, it can also give the role to someone else while they're still choosing.",
                        "The host's Settings button on the player page changes timers and points mid-game; the next clocks and rounds use them.",
                        "While players are answering, voting or bidding, the host's +15 sec button on the player page gives them more time "
                        "without pausing, so the music keeps going. The round still ends early once everyone's in.",
                        "In the app, Play/Pause pauses the game's clock, Next skips to the next step, and Stop ends the game.",
                        "A round nobody plays, like a clue giver who runs out of time, is skipped and doesn't count.",
                        "Points go to the scoreboard as they're won.",
                    ]),
                    ("h2", "Ending a game"),
                    ("ul", [
                        "A game ends after its set number of rounds or when someone reaches the target score. With neither set, it plays on until the host ends it.",
                        "With Tie for the lead on, a tie for first plays on a round at a time until someone's ahead.",
                        "QUEUE ROUND → Party Games → End Game, or End Game on the player page, ends it after this round or immediately.",
                        "The final standings stay on the screen with music playing. Press Play or Next to go back to the playlist.",
                    ]),
                    ("tip", "Each game's timers, points and how it ends are under QUEUE ROUND → Party Games → Settings."),
                ],
                "subs": [
                    {
                        "title": "End Game [🛠]",
                        "content": [
                            ("h1", "End Game [🛠]"),
                            ("p", "Shows while a party game is running. Choose to end the game after the current round, or immediately. "
                                  "The final standings then show on the screen. The host can do the same with End Game on the player page."),
                        ],
                    },
                    {
                        "title": "Abridged [🛠]",
                        "content": [
                            ("h1", "Abridged [🛠]"),
                            ("p", "Everyone drafts one deck of anime together, then takes turns getting it guessed, three times over, "
                                  "with fewer words each time. Players: 3 or more."),
                            ("h2", "The draft"),
                            ("ul", [
                                "Each player gets a hand of anime from the playlist, from well known to obscure, and keeps a few for "
                                "the deck: the deck size (20, a setting) shared out between the players, 2 to 5 each. Tap ⓘ on a "
                                "card for its synopsis.",
                                "Picks can change until time's up. The clock ends early once everyone has kept theirs, and anyone "
                                "short gets the rest picked at random from their own hand.",
                            ]),
                            ("h2", "How a turn goes"),
                            ("ul", [
                                "One player at a time gives clues, for 60 seconds, or 90 in the Sketch stage (settings). A 5-second "
                                "countdown comes first. The card to get across shows on their player page, with its synopsis, the "
                                "words of its title blanked out.",
                                "Everyone else guesses by searching for the anime. Any anime from the right franchise counts. The first "
                                "right guess gets the card, and the next one comes up at once.",
                                "Close calls (a setting, on by default, not in team play): anyone else who guesses it right within 3 "
                                "seconds of the first gets it too, so a slow connection or slow typing still scores. The answer stays "
                                "hidden till then.",
                                "Skip puts a card back for later. It opens 10 seconds into a turn (and into a new stage), and each skip "
                                "makes the next wait 5 seconds longer. A guess naming the card skipped a moment ago still gets it.",
                                "A wrong guess locks the guesser out for 10 seconds (a setting). A right one can too, with its own "
                                "setting (off by default). A guess for a card got a moment ago, too late for a close call, only just "
                                "missed, with no lockout.",
                                "Stage 1, Describe: say anything but a word of the title. Stage 2, One word: exactly one word. Stage 3, "
                                "Sketch: draw it on the player page and say nothing. The drawing shows on the screen as it's drawn.",
                                "When the deck runs out mid-turn, the next stage is announced and the same player carries on with the "
                                "same deck, shuffled, and what was left of their turn (at least 15 seconds, a setting).",
                                "The turn order is set once, at random. Players who join late guess straight away and give clues at "
                                "the end of the order. The game ends when the deck runs out in the Sketch stage.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Each card got: 1 point to the first right guess (and to each close call), and 1 point to the clue "
                                "giver.",
                            ]),
                            ("tip", "In the first stage, describe the cards in a way everyone will remember. The one-word and sketch "
                                    "stages get much easier when the room can recall what was said."),
                        ],
                    },
                    {
                        "title": "Bidding War [🛠]",
                        "content": [
                            ("h1", "Bidding War [🛠]"),
                            ("p", "An auction for anime from the playlist. Everyone has two secret goals, AniList genres or tags like "
                                  "\"Mecha\" or \"Time Manipulation\", and buys the anime they think carry them. Players: 2 or more."),
                            ("h2", "How a game goes"),
                            ("ul", [
                                "At the start of each auction, every player is dealt two goals, one worth 2 points and one worth 3. Only you see yours, "
                                "on the player page.",
                                "Everyone has 16 credits per auction (a setting). Only you see how many you have left; the screen "
                                "shows each player's last bid on the anime up for auction. Remaining credits are revealed at the end.",
                                "The anime go up for auction one at a time, each with its theme. Bid on the player page: any amount opens a lot, "
                                "each bid has to beat the last, and each bid restarts the clock. When it runs out, the top bid buys the anime.",
                                "When nobody else can afford to raise, the lot closes in a few seconds. The top bidder waits for someone to raise.",
                                "Each sale shows the buyer, the price, the points it earned them and the anime's info, plus which of its goals are "
                                "in play this game, without saying whose.",
                                "Each auction has twice as many anime as there are players, at least 12 (a setting). The goals and anime are dealt "
                                "together so every player has a fair number of anime that fit, including one that fits both goals.",
                                "When nobody can bid any more, the anime left go unsold. At the end, everyone's goals are revealed one at a time.",
                                "The next auction deals fresh goals and credits. Points carry across auctions. Set the number of auctions in the game settings, "
                                "or leave it at 0 to play until the host ends the game.",
                                "Players who join during an auction play from the next one. The playlist needs anime with AniList data.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "An anime you buy with one of your goals scores that goal's points (2 or 3), and with both 5.",
                                "An anime that fits neither scores nothing, whatever you paid.",
                                "Whoever has the most credits left at the end of each auction earns 1 bonus point (a setting). Tied players each get the bonus, "
                                "and there is no bonus if everyone spends all their credits.",
                            ]),
                            ("tip", "Watch what the others bid on. When someone keeps chasing mecha shows, make them pay for the next one."),
                        ],
                    },
                    {
                        "title": "Bingo [🛠]",
                        "content": [
                            ("h1", "Bingo [🛠]"),
                            ("p", "Bingo with anime. Everyone has the same 5×5 board of categories, like From a light novel, Vampires, "
                                  "Aired in the 1990s or Animated by Madhouse, and the calls are anime from the playlist. Players: 2 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "Each round deals a new board: 24 categories around a wildcard middle that takes any anime, once. The screen "
                                "shows the board with every square named, and everyone's own grid beside it. Each player also has the board "
                                "on the player page.",
                                "Each call is one anime, with its cover, title and theme. It always fits at least one square. Everyone has 30 "
                                "seconds (a setting) to tap a square they think it fits, or skip. A pick can move until time's up, and the "
                                "clock is cut short once everyone has decided.",
                                "At the reveal, the squares it fits light up and the anime's info shows. A right pick fills its square; a wrong "
                                "one just doesn't, and that square stays open.",
                                "Five filled in a row, a column or a diagonal is bingo. A player with bingo sits back until the round ends.",
                                "The round ends after 1 bingo at 2 or 3 players, 2 at 4 or 5, and 3 from 6 players on, or after 30 calls "
                                "(a setting).",
                                "Categories come from MAL (source, format, score, studio, air date and more), the theme artists, and AniList "
                                "genres and tags. A tag counts only where AniList ranks it strongly. Each board mixes broad categories with "
                                "rarer ones and spreads them out, so no line is much easier than the others.",
                                "Players who join during a round play from the next one. Set the number of rounds in the settings, or leave it "
                                "at 0 to play until the host ends the game.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Players with bingo rank first, in the order they got it (bingos on the same call tie). Everyone else ranks "
                                "by squares filled.",
                                "Each round pays first place 8 points (a setting) and last place nothing. The places between are evenly spread, "
                                "to the nearest point: with 6 players, 8, 6, 5, 3, 2, 0. Ties share their places' points, rounded down. "
                                "A round the host ends early pays nothing.",
                            ]),
                            ("tip", "A broad square like Action fills itself later. Spend a rare call on the square only it fits, and keep "
                                    "the wildcard for a call that fits nothing you still need."),
                        ],
                    },
                    {
                        "title": "Cash Out (retired) [🛠]",
                        "content": [
                            ("h1", "Cash Out [🛠]"),
                            ("p", "This game is retired, so it's hidden. To play it, turn on QUEUE ROUND → Party Games → Show retired games."),
                            ("p", "Push your luck down a deck of anime. Each round has a category, like Aired in 2016, Made by "
                                  "Bones or MAL score 7.5 or higher. Players: 2 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "The round's deck is mostly anime that fit the category, and some that don't (8 of 28, by "
                                "default), shuffled. The ones that don't are close calls: a year or two off, a few tenths of "
                                "a score, or the same kind of show from another studio.",
                                "The anime turn up one at a time, each with its theme and the coins it pays if it fits. While the theme plays, "
                                "everyone still in chooses STAY or CASH OUT on their player page. No choice stays in.",
                                "New players can join until the first decision closes.",
                                "Whoever cashes out banks the coins they were holding, and shares out the coins lying on the "
                                "path.",
                                "Then the verdict. An anime that fits shares its coins between everyone who stayed; what can't "
                                "be shared evenly is left on the path. One that doesn't pays nothing: it's a strike, and the third strike busts "
                                "everyone still in: they lose the coins they were holding.",
                                "The round ends when everyone is out, or the deck runs out.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Coins are only for the round. The most coins banked scores 3 points, second 2, third 1. "
                                "From 7 players, every other place in the top half scores 1 too (4th at 7 or 8 players, "
                                "4th and 5th at 9 or 10), so passing someone is worth it even when you can't win.",
                                "Ties share the place; no coins scores nothing.",
                            ]),
                            ("tip", "Cash Out: the coins lying on the path go to whoever leaves next. Sometimes leaving early "
                                    "on your own pays more than staying."),
                            ("p", "It uses the whole collection, not just the playlist: any anime with cover art and a theme. "
                                  "Anime rated Hentai or Erotica on MAL are left out unless the playlist has them."),
                        ],
                    },
                    {
                        "title": "Casting [🛠]",
                        "content": [
                            ("h1", "Casting [🛠]"),
                            ("p", "Vote on an anime, then cast everyone as its characters, yourself included. Each role goes to "
                                  "whoever most people cast in it. Players: 2 to 25."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "Six anime are on the screen: three popular, two less so, one obscure. Everyone votes for one on "
                                "their player page, where each shows its cast. A tie is settled by a spin.",
                                "The show has a role for every player: its best-known characters, and a wildcard from deeper in "
                                "the cast (a setting). Everyone secretly puts a different player in each role, themselves included.",
                                "Players joining before casting begins get a role if there is room. Later arrivals can cast the existing players "
                                "and earn agreement points.",
                                "The roles are revealed one at a time, the clearest majority first. Each player plays one role, so "
                                "someone already cast drops out of the later ones. A tie is a coin flip.",
                                "The show's theme plays from the pick to the round scores; when it runs out, another of its themes "
                                "takes over.",
                                "At the end of the game, the cast list shows every role each player landed, then the final standings.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Each role where you picked the player who got it scores.",
                                "Landing the role you cast yourself in scores too.",
                            ]),
                            ("tip", "Casting: cast how the room sees each other, not how you'd like them to be seen."),
                            ("p", "It uses the playlist's anime with enough characters pictured on AniList for everyone playing."),
                        ],
                    },
                    {
                        "title": "Doodle Chain [🛠]",
                        "content": [
                            ("h1", "Doodle Chain [🛠]"),
                            ("p", "Drawing telephone with anime. Everyone starts a chain from an anime, the chains go round the "
                                  "table, drawn and guessed in turn on the player page, then each one is shown on the screen, step "
                                  "by step. Players: 3 to 12."),
                            ("h2", "How a game goes"),
                            ("ul", [
                                "Everyone picks the anime their chain starts from, out of six: three well known, two middling and "
                                "one obscure. With Own picks on (a setting), they can search for any anime instead.",
                                "Each chain goes round the table: the next player draws the anime, the one after guesses the drawing "
                                "by searching for any anime, the next draws that guess, and so on. With an even number of players, "
                                "starters draw their own pick first; with an odd number, the next player does, so every chain ends "
                                "on a guess.",
                                "There's no clock. The screen shows each player's steps, what they're on and for how long, and who "
                                "they're waiting for.",
                                "A player who leaves has their steps skipped: a chain waiting on them ends there. Players who join "
                                "late watch and play the next game.",
                                "Once every chain is done, each is shown on the screen. An intro names whose chain is next and who "
                                "it went through, and its starter starts it when everyone's ready. Then the anime it started from, "
                                "each drawing replaying in a couple of seconds, each guess turning over after a moment with a check "
                                "or a cross, then where it started beside "
                                "where it ended. Its starter moves it on from their page, or back a step to see one again (within "
                                "that chain); the host can too.",
                                "The theme of the anime being drawn plays through the reveal, and changes when a guess gets "
                                "another anime.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Each guess that gets the anime that was drawn scores for the guesser and the artist. Any season of "
                                "the right anime counts.",
                            ]),
                            ("tip", "Doodle Chain: draw what the next player will recognise, not every detail."),
                            ("p", "It uses the playlist's anime with cover art, one per franchise."),
                        ],
                    },
                    {
                        "title": "Fake Title [🛠]",
                        "content": [
                            ("h1", "Fake Title [🛠]"),
                            ("p", "Each round shows the cover of an anime you probably haven't seen, with its title hidden. "
                                  "Everyone makes up a title for it, then picks the real one from among the fakes. Players: 2 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "Everyone writes a fake title on the player page.",
                                "All the titles are shown without names, and everyone picks the one they think is real.",
                                "The reveal goes one title at a time: who picked it, then whose fake it was. The real title comes last, with its theme.",
                                "With few players, real titles of other obscure anime are mixed in with the fakes.",
                                "While everyone's writing, the host can swap a cover they recognise for another.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Picking the real title scores.",
                                "Your fake title scores for each player it fools.",
                            ]),
                            ("h2", "Which anime it uses"),
                            ("p", "Fake Title draws from all the anime in your metadata, not just the playlist, and only uses covers that have been checked "
                                  "for title censors. The shipped set comes with FILE → Import → Import Censors (Ramun's). In Settings you can leave out recent "
                                  "or very popular series, or use only series in the playlist."),
                        ],
                    },
                    {
                        "title": "Fan Art [🛠]",
                        "content": [
                            ("h1", "Fan Art [🛠]"),
                            ("p", "Each round, one player (the artist) draws an anime on the player page while everyone else guesses it. "
                                  "The drawing shows on the screen as it's made. Players: 2 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "The artist picks one of three anime from the playlist: one well known, one middling and one obscure. They only see the titles.",
                                "With Re-roll on, the artist can swap all three for new ones once a round. The old ones don't come back.",
                                "Everyone else guesses by searching for the anime on the player page. Any season of the right show counts.",
                                "Wrong guesses show in the feed; a right one only shows a check mark.",
                                "With letter hints on, the title shows as blanks at half time, and a couple of letters fill in near the end.",
                                "The round ends when time's up or everyone has it. Then the drawing, the anime's cover and title, and its theme.",
                                "Guessers watch the drawing on the screen; it's hidden on their player page unless they open it.",
                                "Each round the next player draws, and everyone draws once before anyone draws twice.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "The first right guess scores the most, the second a little less, and any after that the least.",
                                "The artist scores for each quarter of the guessers who get it, rounded up. Late arrivals count only if they guess.",
                            ]),
                        ],
                    },
                    {
                        "title": "Getting Warmer [🛠]",
                        "content": [
                            ("h1", "Getting Warmer [🛠]"),
                            ("p", "Each round, one player (the clue giver) secretly chooses an anime and everyone else guesses it. "
                                  "The clues are short sentences, like \"It's set in a school.\" or \"Its world reminds me of Naruto.\" "
                                  "Players: 2 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "The clue giver chooses one of three anime from the playlist: one easy (well known), one medium and one hard (obscure). "
                                "Everyone sees which it is.",
                                "With Re-roll on, the clue giver can swap all three for new ones once a round. The old ones don't come back.",
                                "Everyone else guesses by searching for an anime on the player page, as often as they like. Any season of the right show counts.",
                                "Each wrong guess goes up on the screen.",
                                "A clue says what the anime is or has, from its AniList genres and tags (\"Its cast includes a detective.\"), "
                                "turns one round (\"It isn't set in space.\"), or compares it with a guess that's up (\"It has more romance than Toradora!\").",
                                "The first clue comes before guessing opens, so it's always about the anime itself.",
                                "The clue giver picks from a few sentences, with three choices for each blank. New ones come after every clue. "
                                "Until half time they're broad tags; from then on, rarer ones that say more can come up.",
                                "If nothing fits, New sentences swaps them once the clue giver has gone a while without a clue (Settings sets how long), "
                                "or straight away once half time has passed.",
                                "With Title hints on, the title shows as blanks with 30 seconds left, and its first letter with 10 left.",
                                "The game doesn't check whether a clue is true: that's up to the clue giver.",
                                "The first right guess ends the round. Then the anime, its theme and all the clues.",
                                "Each round the next player gives the clues, and everyone does once before anyone does twice.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "A quick right guess is worth 3 points. The guessing time is cut into three: 1 less in each third after "
                                "the first (with 2 minutes, every 40 seconds), never below 1, and only 1 once the title hints show. "
                                "The guesser and the clue giver both score it.",
                                "A medium or hard anime adds a bonus: a small one for the guesser and a bigger one for the clue giver.",
                                "If someone gets it, whoever had the most guesses used in comparisons scores too. Each guess counts once, and ties all score.",
                            ]),
                        ],
                    },
                    {
                        "title": "Higher or Lower [🛠]",
                        "content": [
                            ("h1", "Higher or Lower [🛠]"),
                            ("p", "One anime's MAL score (or member count) is on the screen, and the next one's is hidden. "
                                  "Everyone calls whether it's higher or lower. The new one then becomes the one to beat. Players: 1 or more."),
                            ("h2", "How it goes"),
                            ("ul", [
                                "Calls come in rounds; Calls per round in Settings sets how many.",
                                "With both MAL score and MAL members on in Settings, rounds take turns between them.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "At the end of each round, the players with the most, second most and third most right calls score.",
                            ]),
                        ],
                    },
                    {
                        "title": "Hot Takes [🛠]",
                        "content": [
                            ("h1", "Hot Takes [🛠]"),
                            ("p", "Everyone writes funny answers to anime prompts, like \"Write a review of Bleach\" or \"A rejected title for Frieren\". "
                                  "Then the answers go head to head, without names, and everyone who didn't write them votes for the one they like best. "
                                  "Players: 3 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "Each prompt goes to two players. By default everyone writes one answer. With an odd number of players, "
                                "the player left over gets a prompt of their own, which anyone who's done or a newcomer can take on as a bonus prompt.",
                                "Set Prompts each player writes to 2, and everyone writes two answers and every prompt gets two.",
                                "A review comes with the star rating its writer gives it.",
                                "Writing has no clock until most writers are done, or it's gone on a while; then the rest get a countdown.",
                                "The matchups are then shown one at a time, and everyone else votes for their favourite.",
                                "The prompt types can be switched on or off in Settings.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Winning a matchup scores, and a clean sweep (every vote) scores more.",
                                "The loser scores a little if anyone voted for them. A tie scores both.",
                                "An answer left blank loses without a vote.",
                            ]),
                        ],
                    },
                    {
                        "title": "Imposter [🛠]",
                        "content": [
                            ("h1", "Imposter [🛠]"),
                            ("p", "A grid of 15 anime that share a theme. Everyone is told which one is the secret anime, except the Imposter. "
                                  "Everyone gives a one-word clue, then the room votes on who's bluffing. Players: 3 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "Everyone writes a one-word clue for the secret anime. The Imposter has to bluff one.",
                                "Discuss out loud, then vote for who you think the Imposter is.",
                                "A caught Imposter gets one last guess at the anime.",
                                "A round with fewer than two clues or two votes is skipped, and the Imposter stays a secret.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Voting for the Imposter scores.",
                                "When the Imposter is caught, each innocent player scores, unless the Imposter then guesses the anime.",
                                "A caught Imposter who guesses the anime scores instead.",
                                "An Imposter who escapes scores, and scores more if nobody voted for them at all.",
                            ]),
                        ],
                    },
                    {
                        "title": "Key Frame [🛠]",
                        "content": [
                            ("h1", "Key Frame [🛠]"),
                            ("p", "One frame of an opening is on the screen and its song plays with the video hidden. Everyone sets the "
                                  "second they think the frame appears. Players: 1 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "Everyone picks a theme from ten of their own on the player page: mostly well known, with a few "
                                "lesser known ones, and never the same anime offered to two players. You can change your pick until "
                                "time's up.",
                                "With Re-roll on, each player can swap all ten for new ones once a round. The old ones don't come back.",
                                "The picks are played one after another, in a random order. The screen shows who picked each one.",
                                "A theme's song starts a few seconds early, under a 3-2-1. Then 20 seconds of it play while the screen "
                                "counts them. Tap the second you think the frame first appears; you can change it until the last "
                                "countdown ends, 5 seconds after the part does.",
                                "The seconds that count are the ones on the screen, so it doesn't matter if your stream is behind.",
                                "Everyone's names land on the seconds they set, and the video plays. The points come in the moment the "
                                "frame appears.",
                                "Once every pick has been played, the round's scores are shown.",
                                "A theme that can't be played is left out. If there's still time, its player can pick another.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "The right second scores the most, then one second off, then two. Anything further off scores nothing.",
                                "The game ends after a number of rounds, at a target score, or when you end it (settings).",
                            ]),
                            ("tip", "Key Frame: openings change shot with the music. Listen for where the frame would fit."),
                            ("p", "It uses the playlist's anime with cover art and an opening or an ending, from your files or "
                                  "streamed. Parts of a video you've censored are never used."),
                        ],
                    },
                    {
                        "title": "Majority [🛠]",
                        "content": [
                            ("h1", "Majority [🛠]"),
                            ("p", "Each round has a prompt like \"An anime with a vampire\". Everyone names an anime that fits, and the biggest group scores. "
                                  "Anime from the same franchise count as the same answer. Players: 2 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "One player picks the prompt from three, or writes their own. With The host picks every prompt on, the host picks each time.",
                                "With Re-roll on, the picker can swap all three prompts for new ones once a round. The old ones don't come back.",
                                "If the picker runs out of time, a prompt is picked at random.",
                                "Everyone names an anime through the search on the player page.",
                                "With Banned answer on (5 or more players), another player secretly bans an anime instead of answering. "
                                "Anyone who names it scores nothing, and the banner scores for each of them, up to a limit.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Each player in the biggest group scores.",
                            ]),
                        ],
                    },
                    {
                        "title": "Not This Year [🛠]",
                        "content": [
                            ("h1", "Not This Year [🛠]"),
                            ("p", "The card game No Thanks!, where each card is an anime and its number is the year it aired. Nobody is told "
                                  "the year while the anime is up: whether to take it is a bet on what you know. Players: 3 or more."),
                            ("h2", "How a deck goes"),
                            ("ul", [
                                "A deck is one anime for each of the last 33 years, from the playlist. 9 are set aside unseen and the other 24 "
                                "turn up one at a time, each with its theme. A year the playlist hasn't got comes from the whole collection.",
                                "The oldest year costs 3 and each year after it costs 1 more. The ruler at the bottom of the screen shows every "
                                "year and its cost, and fills in as anime are taken.",
                                "Everyone starts with chips: 11 each for 3 to 5 players, 9 for 6, 7 for 7, 6 for 8 and 5 from 9 players on. "
                                "Only you see how many you have, on the player page.",
                                "On your turn, take the anime with every chip on it, or pay a chip to pass it on. "
                                "With no chips, you have to take it. A choice is final once you tap it.",
                                "Whoever takes an anime sees its year with everyone: the year rolls in, then its info shows. "
                                "They then turn up the next one and decide first.",
                                "Each turn has 10 seconds (a setting), and 5 more when a new anime has just come up. Time's up passes for you while you have chips, and takes if you don't. "
                                "A player who's away is played the same way, so nobody wins by leaving.",
                                "Each deck mixes well-known anime with deeper cuts, so most years have to be worked out from the cover, "
                                "the theme and what's been taken.",
                                "Players who join during a deck play from the next one. Set the number of decks in the settings, or leave it "
                                "at 0 to play until the host ends the game.",
                                "To learn the rules first, turn on Show the years (a setting, also in the lobby on the host's player page): "
                                "each anime's year and cost show while it's up, so it plays like plain No Thanks!, and each player's page "
                                "says what taking it would do to their score. Turn it off during a deck and the next deck hides the years.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Years in a row are a run, and a run costs only its oldest year. Your score is each run's cost added up, minus your "
                                "chips. Lowest wins. There are no running totals: keep track yourself.",
                                "At the end of a deck, the years set aside are shown, then everyone's chips, from the highest score down to the winner.",
                                "Each deck pays first place 8 points (a setting) and last place nothing. The places between are evenly spread, "
                                "to the nearest point: with 6 players, 8, 6, 5, 3, 2, 0. A deck the host ends early pays nothing.",
                            ]),
                            ("tip", "Taking an anime early, with few chips on it, is worth it when it joins a run. Watch the ruler: a year next "
                                    "to someone's run is one they'll take cheaply, so leaving chips on it helps them."),
                        ],
                    },
                    {
                        "title": "Overlap [🛠]",
                        "content": [
                            ("h1", "Overlap [🛠]"),
                            ("p", "Three overlapping rings each hide a rule: one about the title, one about the year it aired and one about its "
                                  "tags. Anime are placed one at a time, and everyone works out the rules from where they land. Players: 1 or more."),
                            ("h2", "How a set goes"),
                            ("ul", [
                                "Each ring's label shows its type and difficulty: Easy, Medium or Hard. Each set mixes them at random, balanced "
                                "to average Medium (with three rings, one of each or all Medium), and never the same mix twice in a row. The "
                                "host can fix a ring's difficulty in the settings. The player page lists every rule each ring could have.",
                                "A set starts with 3 clues: anime already in place, in three different areas.",
                                "Each turn an anime comes up with its theme. Everyone taps the area it goes in on the player page: inside every "
                                "ring whose rule it fits, or Outside. Picks can change until time's up (60 seconds, a setting).",
                                "Then the anime moves to where it belongs, with its year and tags, and stays on the board. The tags shown are "
                                "the ones on the tag ring's list.",
                                "On the player page, tap a rule to strike it out, and the dropdowns offer only the rules left. Notes stay on "
                                "that device.",
                                "Think you know every rule? Lock in a solve while an anime is up: a guess for each ring. It can change or be "
                                "taken back until time's up, and it's judged after that anime's reveal. Everyone gets one solve each set.",
                                "A set ends when someone solves it or everyone has used their solve. The rules are revealed with everyone's "
                                "solves, then a new board starts with new rules.",
                                "With 2 rings (a setting), each set uses two of the three types at random.",
                                "Set the number of sets in the settings, or leave it at 0 to play until the host ends the game.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "The right area: 1 point (a setting).",
                                "A right solve: 1 point for each ring (a setting), so 3 with three rings. Every rule has to be right. Everyone "
                                "who solves it on the same anime scores.",
                                "A wrong solve scores nothing, and which rule was wrong is only shown when the set ends.",
                            ]),
                            ("tip", "An anime Outside counts too: it fits none of the rules. Strike out whatever each placement rules out."),
                        ],
                    },
                    {
                        "title": "Plot Points [🛠]",
                        "content": [
                            ("h1", "Plot Points [🛠]"),
                            ("p", "Everyone sees a board of 16 words. Each round, one player (the Clue Giver) secretly chooses an anime and the two "
                                  "words on the board it fits best. Everyone else sees the anime and picks the two words. Players: 2 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "The Clue Giver chooses from three anime from the playlist: one well known, one middling and one obscure. "
                                "None has a board word in its title.",
                                "With Re-roll on, the Clue Giver can swap all three for new ones once a round. The old ones don't come back.",
                                "Everyone else picks two words on the player page. Picks can change until time's up.",
                                "The anime counts as its whole franchise: every season, film and spin-off.",
                                "Everyone's picks are shown on the screen, then the two words, with the anime's theme.",
                                "The two words then leave the board and two new ones take their place. A word that's been on the board "
                                "a while is swapped out too, one a round; Settings sets how long.",
                                "Everyone gives a clue once before anyone gives one twice.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Each word a guesser finds scores, and finding both scores extra.",
                                "The Clue Giver scores for each quarter of possible word matches, rounded up. Late arrivals count only if they pick.",
                            ]),
                        ],
                    },
                    {
                        "title": "Ranking [🛠]",
                        "content": [
                            ("h1", "Ranking [🛠]"),
                            ("p", "Everyone secretly ranks the same anime for a prompt, like \"Best to fall asleep to\". The rankings add up to "
                                  "the room's ranking, and then everyone guesses it. Players: 2 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "Each round deals 8 anime from the playlist: 5 well known, 2 middling and 1 obscure, all from different shows.",
                                "Everyone ranks their top 6 on the player page: tap the anime in order, best first, then Submit. "
                                "A ranking can change until time's up, and the clock ends early once everyone has submitted.",
                                "A finished ranking counts even if it wasn't submitted. A round needs two rankings.",
                                "First in a ranking is worth the most to an anime, and the totals make the room's ranking. Players never see the totals.",
                                "Then the questions: \"Which anime came 4th?\" or \"Where did this anime place?\", one at a time. "
                                "Each answer flies into its place on the screen, with its theme.",
                                "The last question is always \"Which anime came first?\": first place is saved for last. "
                                "Then the rest of the ranking fills in, and the player page shows where you ranked each one.",
                                "When anime tie, the game quietly settles it the way most players answered, so only one answer is ever right.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Each right answer scores. Your own ranking scores nothing by itself, so there's no reason not to rank honestly.",
                            ]),
                        ],
                    },
                    {
                        "title": "Safe Bet [🛠]",
                        "content": [
                            ("h1", "Safe Bet [🛠]"),
                            ("p", "Each round, one player (the namer) names as many anime as they can that fit a category, "
                                  "and everyone else bets how many they'll manage. Players: 2 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "The namer secretly picks a category from three; only the chosen one is shown.",
                                "With Re-roll on, the namer can swap all three for new ones once a round. The old ones don't come back.",
                                "Everyone else bets in secret. Bets can change until betting ends and are shown at the end of the round.",
                                "After a 3, 2, 1 countdown, the namer names anime through the search, against a clock that starts over with each right answer.",
                                "Any season or spin-off of a show that fits counts, once per show.",
                                "The round ends at the first anime that doesn't fit, when the clock runs out, or once the count passes every bet.",
                                "Everyone names once before anyone names twice.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "The closest bet scores, over or under, and all tied bets score. An exact bet scores more.",
                                "A setting switches to the closest bet without going over, where a bet over the count scores nothing.",
                                "The namer scores for each quarter of the bets under their count, rounded up, and a bonus if every bet is.",
                            ]),
                        ],
                    },
                    {
                        "title": "Storyteller [🛠]",
                        "content": [
                            ("h1", "Storyteller [🛠]"),
                            ("p", "Everyone gets a secret hand of 6 anime cards. Each round, the storyteller picks one of theirs and gives a clue. "
                                  "Everyone else adds an anime from their hand that fits the clue, then everyone votes for the storyteller's anime. "
                                  "Players: 3 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "The storyteller picks a card from their hand and gives a clue for it.",
                                "Everyone else picks a decoy from their hand that fits the clue.",
                                "All the cards are shown together, and everyone except the storyteller votes for the one they think is the storyteller's.",
                                "Players who join during voting can vote even if they missed the decoys.",
                                "The reveal shows the votes on each card, then whose cards they were.",
                                "The storyteller changes each round.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "If some players find the storyteller's anime but not all, the storyteller and everyone who found it score 3.",
                                "If everyone finds it, or nobody does, everyone except the storyteller scores 2.",
                                "Each decoy scores 1 for its owner for every vote it gets.",
                            ]),
                            ("tip", "A good clue is one that some players get and some don't."),
                        ],
                    },
                    {
                        "title": "Timeline [🛠]",
                        "content": [
                            ("h1", "Timeline [🛠]"),
                            ("p", "One anime at a time, everyone places it on a shared timeline by the year it aired, "
                                  "picking the gap where it fits while its theme plays. Players: 1 or more."),
                            ("h2", "How it goes"),
                            ("ul", [
                                "The timeline starts with a few anime on it (Cards on the timeline at the start in Settings).",
                                "Anime from the same year stack in one column.",
                                "Every card joins the timeline after its reveal, so the gaps get narrower.",
                                "A card nobody places is skipped.",
                                "The game ends after its set number of cards, or at the target score.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Placing an anime in the right gap scores. With Points for one off set, a gap next to the right one scores too.",
                            ]),
                        ],
                    },
                    {
                        "title": "Vibe Check (retired) [🛠]",
                        "content": [
                            ("h1", "Vibe Check [🛠]"),
                            ("p", "This game is retired, so it's hidden. To play it, turn on QUEUE ROUND → Party Games → Show retired games."),
                            ("p", "Each round has a word that isn't a fact, like \"Cozy\", \"Overrated\" or \"Rainy Day\", and a board of anime "
                                  "from the playlist. Everyone picks the anime they think the others will link to the word. Players: 2 or more."),
                            ("h2", "How a round goes"),
                            ("ul", [
                                "The board has 14 anime, one per franchise, mixing well known, middling and obscure ones. None has the word in its title. "
                                "Settings sets the board size.",
                                "Everyone picks at the same time on the player page, up to 5 anime (a setting, up to 10). "
                                "Picks can change until time's up, even after locking in. Once everyone's locked in, the clock cuts to a few seconds.",
                                "The picked anime are then revealed one at a time, in random order, each with its theme and who picked it.",
                                "Each round has a new word, and the oldest row of anime (7, a setting) makes way: "
                                "those covers flip over to new anime where they stand, and the rest stay put. No anime left on the board has the new word in its title.",
                                "A round where fewer than two players pick is skipped. Players can join while picks are open.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Each pick someone else also made scores.",
                                "Each pick nobody else made loses points, so a score can go down.",
                            ]),
                            ("tip", "Pick what you think the room will pick, not just what you think fits."),
                        ],
                    },
                    {
                        "title": "Who'd Win? (retired) [🛠]",
                        "content": [
                            ("h1", "Who'd Win? [🛠]"),
                            ("p", "This game is retired, so it's hidden. To play it, turn on QUEUE ROUND → Party Games → Show retired games."),
                            ("p", "Two anime characters go head to head over a secret prompt, like \"Who'd make the best babysitter?\". "
                                  "The two players argue it out, everyone else votes, and the winner stays on as champion. Players: 3 or more."),
                            ("h2", "How a matchup goes"),
                            ("ul", [
                                "The challenger sees the prompt on their player page and picks a character for it from a hand of six, "
                                "each from a different series: main, supporting and one-off characters, and a wild card.",
                                "The champion, who doesn't see the prompt, keeps their character or swaps it for one from a new hand. "
                                "With no champion yet, the next player picks a counter from a hand of six.",
                                "The screen then reveals the prompt and both characters. The two argue it out loud while everyone else votes, "
                                "changing their vote as often as they like until time's up.",
                                "Meanwhile the two fighters can make their characters act up on the screen.",
                                "The winner stays on as champion. A champion steps down undefeated after a set number of wins in a row.",
                                "A round ends once everyone playing has fought.",
                                "If the challenger or the counter-picker runs out of time, the matchup is skipped.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "The winner scores. A clean sweep (every vote, at least two of them) scores more, "
                                "and winning with a kept character a little more again.",
                                "The loser scores a little if anyone voted for them. A tie scores both.",
                                "Voting scores nothing, so nobody holds back a vote.",
                            ]),
                            ("p", "It uses characters from the playlist's anime that have pictures, from AniDB."),
                        ],
                    },
                    {
                        "title": "Witness [🛠]",
                        "content": [
                            ("h1", "Witness [🛠]"),
                            ("p", "A lineup of 12 anime characters, and one player, the witness, who secretly knows which of them is "
                                  "the target. Everyone else narrows it down from the witness's yes-or-no answers. Players: 2 or more."),
                            ("h2", "How a case goes"),
                            ("ul", [
                                "The witness sees the target on their player page, picks one of three questions about personality, "
                                "like \"Would they volunteer to be the decoy?\", and answers yes or no.",
                                "Everyone else secretly keeps the 8 suspects they think best fit the answer. Two more answers follow, "
                                "with shortlists of 5, then 3, and the witness picks the next question while the others select.",
                                "After the fourth answer, everyone names the target from the unconfirmed suspects, including portraits they personally cut.",
                                "New players can join at any open selection or final guess, earning points from that step onward.",
                                "A portrait everyone has cut steps into the spotlight with its name, anime and theme. After a moment "
                                "of suspense it's cleared as innocent, or it's the target, and the case is over.",
                                "Names stay hidden during the case unless the names setting is on: it's a game of first impressions, "
                                "and nobody needs to know the shows.",
                                "The witness takes turns round the table, one case each. If the witness leaves, the case is called off.",
                            ]),
                            ("h2", "Scoring"),
                            ("ul", [
                                "Each cut that misses the target scores, until you cut it. A cut only counts if you made all of it.",
                                "Naming the target scores more.",
                                "The witness scores for each quarter of guessers who name the target, rounded up. Late arrivals count only if they make a final guess.",
                            ]),
                            ("tip", "Witness: pick the question that sets your target apart from the faces around them."),
                            ("p", "It uses the playlist's anime characters that have pictures on AniList."),
                        ],
                    },
                    {
                        "title": "Settings [🛠]",
                        "content": [
                            ("h1", "Party Game Settings [🛠]"),
                            ("p", "Each party game has its own settings window under QUEUE ROUND → Party Games → Settings:"),
                            ("ul", [
                                "Timers, in seconds, for each step of a round.",
                                "Points for each way of scoring.",
                                "How a game ends: Rounds per game (0 for no limit), Target score (0 for none), "
                                "and Tie for the lead: play on until someone's ahead.",
                                "A few games have more, like which anime Fake Title uses, Fan Art's letter hints, or Hot Takes's prompt types.",
                            ]),
                            ("p", "The host can also change most of these from the player page during a game. Changes made there apply to that game, "
                                  "and the next game keeps them."),
                        ],
                    },
                ],
            },
        ],
    },
    {
        "title": "BONUS [🛠]", "icon": "🎲",
        "content": [
            ("h1", "BONUS [🛠]"),
            ("p", "Bonus questions are extra questions about the theme that's playing, for extra points: "
                  "the year it aired, its score, the studio, the song and more."),
            ("h2", "Asking one"),
            ("ul", [
                "Pick a question from the BONUS menu. It shows on the screen with its rules and points, "
                "and on the player page while the web server is running.",
                "Without the web server, players answer out loud and you keep score.",
                "With the web server, players answer on the player page. Each player gets one answer, and it locks once sent. "
                "If a player picked something but didn't send it, it still counts when the question closes.",
                "Answers come into the BONUS QUESTION ANSWERS list in the app, with the points each would score. "
                "Click one to remove it, for example a joke answer.",
            ]),
            ("h2", "Closing it"),
            ("ul", [
                "Choose the same question again to close it. It also closes by itself when the next theme starts.",
                "Closing scores the answers, shows the right answer and everyone's points on the player page, and adds the points to the scoreboard.",
                "Opening a different question while one is open replaces it, and the first question's answers aren't scored. Close it first.",
                "During a lightning round, questions are worth their lightning points (see Bonus Settings).",
            ]),
            ("tip", "Most questions need the theme's metadata to know the right answer. "
                    "Import it with FILE → Import → Import Data (from GitHub), or fetch it with THEME → Fetch Theme Data."),
        ],
        "subs": [
            {
                "title": "Auto Bonus at Start [🛠]",
                "content": [
                    ("h1", "Auto Bonus at Start [🛠]"),
                    ("p", "Opens a bonus question by itself as each theme starts."),
                    ("ul", [
                        "Pick a question to ask it every theme, or Random for a different one each time. Pick it again, or Off, to stop.",
                        "Random picks from Multiple Choice, Year, Score, Members, Popularity Rank, Tags, Studio, Artist and Song. "
                        "Bonus Settings chooses which of these it uses and how it avoids repeats.",
                        "With Buzzer, the buzzer stays open from theme to theme and is reset for each new one.",
                        "Fixed lightning rounds with their own multiple choice question skip it.",
                    ]),
                ],
            },
            {
                "title": "Free Form [🛠]",
                "content": [
                    ("h1", "Free Form [🛠]"),
                    ("p", "An open question: you ask it out loud, and players type their answer. "
                          "The answer box suggests anime titles as they type, but any text is accepted."),
                    ("ul", [
                        "There's no stored right answer, so nothing is scored for you. "
                        "Read the answers in the BONUS QUESTION ANSWERS list and give points on the scoreboard.",
                        "Use it for anything: the anime's title, a character's name, what happens next...",
                    ]),
                ],
            },
            {
                "title": "Buzzer [🛠]",
                "content": [
                    ("h1", "Buzzer [🛠]"),
                    ("p", "Players race to press BUZZ on the player page, then answer out loud in buzz order. "
                          "It's in the BONUS menu while the web server is running."),
                    ("ul", [
                        "Each buzz shows on the screen with the player's place in the order, with a sound. The order also shows on the scoreboard.",
                        "Points aren't given for you: judge the answers and give points on the scoreboard.",
                    ]),
                    ("h2", "While the buzzer is open"),
                    ("p", "These show in the BONUS menu:"),
                    ("ul", [
                        "Lock: stops anyone buzzing until you unlock it.",
                        "Reset: clears the buzzes so everyone can buzz again. It doesn't change the lock.",
                        "Bz Pause: pauses the theme when someone buzzes.",
                        "Bz Multi: lets a player buzz again once their earlier buzz has had its turn.",
                        "Bz Timer: gives each player who buzzed a set number of seconds to answer, in buzz order, "
                        "with a countdown on the screen and the player page. 0 turns it off. "
                        "With Bz Pause on too, the theme carries on after the last player's turn.",
                        "Next Answer: ends the current player's turn early and moves to the next.",
                    ]),
                ],
            },
            {
                "title": "Multiple Choice [🛠]",
                "content": [
                    ("h1", "Multiple Choice [🛠]"),
                    ("p", "Guess the anime from 4 titles, labelled A to D. "
                          "The wrong ones are similar anime (studio, tags and how close they aired), never from the same series."),
                    ("ul", [
                        "Worth 2 points, or 1 in lightning rounds.",
                        "Good for players who know the anime but can't recall its name.",
                    ]),
                ],
            },
            {
                "title": "Year [🛠]",
                "content": [
                    ("h1", "Year [🛠]"),
                    ("p", "Guess the year the anime first aired."),
                    ("ul", [
                        "The closest guess gets 1 point, or 2 if it's the exact year. Players tied for closest all score.",
                        "Each year can only be guessed once. On the player page, a year someone already took can't be picked.",
                    ]),
                ],
            },
            {
                "title": "Score [🛠]",
                "content": [
                    ("h1", "Score [🛠]"),
                    ("p", "Guess the anime's MyAnimeList score, from 0.0 to 10.0."),
                    ("ul", [
                        "The closest guess gets 1 point, or 2 if it's exact to one decimal place. Players tied for closest all score.",
                        "Each score can only be guessed once.",
                        "Scores change over time. FILE → Refresh Metadata → Refresh Tenrai (MAL) updates them.",
                    ]),
                ],
            },
            {
                "title": "Members [🛠]",
                "content": [
                    ("h1", "Members [🛠]"),
                    ("p", "Guess how many MyAnimeList users have the anime on their list. Death Note, for example, has over 4 million."),
                    ("ul", [
                        "Players build their number with buttons on the player page, like +10 000 and +500 000.",
                        "The closest guess gets 1 point, or 2 if it's within 10% of the real number. Players tied for closest all score.",
                        "Members grow over time. FILE → Refresh Metadata → Refresh Tenrai (MAL) updates them.",
                    ]),
                ],
            },
            {
                "title": "Popularity Rank [🛠]",
                "content": [
                    ("h1", "Popularity Rank [🛠]"),
                    ("p", "Guess the anime's popularity rank on MyAnimeList, where #1 has the most members."),
                    ("ul", [
                        "Players pick it with a slider on the player page.",
                        "The closest guess gets 1 point, or 2 if it's within 5% of the real rank. Players tied for closest all score.",
                        "Each rank can only be guessed once.",
                    ]),
                ],
            },
            {
                "title": "Tags [🛠]",
                "content": [
                    ("h1", "Tags [🛠]"),
                    ("p", "Pick the anime's tags (genres, themes and demographic) from a list. "
                          "The question says how many it has, and players can pick up to that many."),
                    ("ul", [
                        "1 point for each right tag, minus 1 for each wrong one. Nobody goes below 0.",
                        "The list mixes the real tags with others from your library.",
                    ]),
                ],
            },
            {
                "title": "Studio [🛠]",
                "content": [
                    ("h1", "Studio [🛠]"),
                    ("p", "Pick the studio that made the anime, from 4. "
                          "The wrong ones are other studios in your library, with the busier studios more likely. Worth 1 point."),
                ],
            },
            {
                "title": "Artist [🛠]",
                "content": [
                    ("h1", "Artist [🛠]"),
                    ("p", "Pick the artist or band who performs the theme, from 4. "
                          "The wrong ones are artists from other anime, more likely from anime with the same tags. Worth 1 point."),
                ],
            },
            {
                "title": "Song Title [🛠]",
                "content": [
                    ("h1", "Song Title [🛠]"),
                    ("p", "Pick the theme's song title, from 4. "
                          "One wrong choice is another song by the same artist when there is one, "
                          "and the rest are songs from anime with the same tags. Worth 1 point."),
                ],
            },
            {
                "title": "Characters [🛠]",
                "content": [
                    ("h1", "Characters [🛠]"),
                    ("p", "6 character pictures appear on the screen, labelled A to F. One is from this anime; the rest are from similar anime. "
                          "Bonus Settings can make it up to 5 right ones."),
                    ("ul", [
                        "The player page shows the same pictures to pick from.",
                        "Choose Characters again to show which were right. That also scores the answers. Choose it a third time to close it.",
                        "The right ones are usually minor characters, so it's harder than spotting the lead.",
                        "1 point for each right pick. It needs the anime's character data from AniDB.",
                        "Random doesn't include it unless you turn it on in Bonus Settings.",
                    ]),
                ],
            },
            {
                "title": "Bonus Settings [🛠]",
                "content": [
                    ("h1", "Bonus Settings [🛠]"),
                    ("p", "Opens the Bonus Round Settings Editor, a list of every question type and its settings."),
                    ("ul", [
                        "Double-click a True or False value to flip it. Double-click a number, type the new one and press Enter.",
                        "Apply uses your changes. Save As keeps them under a name to Load later, and X deletes a saved set. "
                        "Load Defaults goes back to the defaults.",
                    ]),
                    ("h2", "For each question"),
                    ("ul", [
                        "points and lightning_points: what a right answer is worth, normally and in lightning rounds. "
                        "Year, Score, Members and Popularity Rank have points_close (closest guess) and points_exact instead. "
                        "Tags use points_per_tag, and Characters points_per_correct.",
                        "exact_pct: for Members and Popularity Rank, how close counts as exact. 0.10 means within 10%.",
                        "popup: show the question on the screen.",
                        "included_in_random: whether Auto Bonus at Start → Random can pick it.",
                        "show_in_menu: hide a question you never use from the BONUS menu.",
                        "Characters: num_correct is how many of the 6 are right (1 to 5), and scale is the size of the pictures.",
                        "Buzzer: player_buzz_popup shows buzzes on the screen, sound and sound_volume set the buzz sound, "
                        "and the Bz settings from the BONUS menu are here too.",
                    ]),
                    ("h2", "_global and random"),
                    ("ul", [
                        "_global popup turns off the on-screen question for every type at once. "
                        "suppress_popup_when_top_info hides it in lightning rounds while the info line at the top of the screen shows.",
                        "random no_repeat stops Random asking the same type twice in a row. "
                        "cycle_all makes it go through every type before repeating one.",
                    ]),
                ],
            },
        ],
    },
    {
        "title": "INFORMATION [🛠]", "icon": "ℹ️",
        "content": [
            ("h1", "INFORMATION [🛠]"),
            ("p", "[WORK IN PROGRESS] Popups showing information about the currently playing theme and anime."),
        ],
        "subs": [
            {
                "title": "Info Popup [🛠]",
                "content": [
                    ("h1", "Info Popup [🛠]"),
                    ("p", "[WORK IN PROGRESS] Show or hide the information popup at the bottom of the screen."),
                ],
            },
            {
                "title": "Title Popup [🛠]",
                "content": [
                    ("h1", "Title Popup [🛠]"),
                    ("p", "[WORK IN PROGRESS] Show or hide the title popup at the bottom of the screen."),
                ],
            },
            {
                "title": "Artist Info [🛠]",
                "content": [
                    ("h1", "Artist Info [🛠]"),
                    ("p", "[WORK IN PROGRESS] Show or hide the info popup listing themes by this artist."),
                ],
            },
            {
                "title": "Studio Info [🛠]",
                "content": [
                    ("h1", "Studio Info [🛠]"),
                    ("p", "[WORK IN PROGRESS] Show or hide the info popup listing anime by this studio."),
                ],
            },
            {
                "title": "Season Rankings [🛠]",
                "content": [
                    ("h1", "Season Rankings [🛠]"),
                    ("p", "[WORK IN PROGRESS] Show or hide the info popup with season popularity rankings."),
                ],
            },
            {
                "title": "Year Rankings [🛠]",
                "content": [
                    ("h1", "Year Rankings [🛠]"),
                    ("p", "[WORK IN PROGRESS] Show or hide the info popup with year popularity rankings."),
                ],
            },
            {
                "title": "Auto-show at Start [🛠]",
                "content": [
                    ("h1", "Auto-show at Start [🛠]"),
                    ("p", "[WORK IN PROGRESS] When enabled, automatically shows the info popup at the start of each theme."),
                ],
            },
            {
                "title": "Auto-show at End [🛠]",
                "content": [
                    ("h1", "Auto-show at End [🛠]"),
                    ("p", "[WORK IN PROGRESS] When enabled, automatically shows the info popup during the last 8 seconds."),
                ],
            },
            {
                "title": "End Screen [🛠]",
                "content": [
                    ("h1", "End Screen [🛠]"),
                    ("p", "[WORK IN PROGRESS] Display the end session screen with a scrolling message and themes played count."),
                ],
            },
        ],
    },
    {
        "title": "THEME [🛠]", "icon": "🎬",
        "content": [
            ("h1", "THEME [🛠]"),
            ("p", "[WORK IN PROGRESS] Actions and marks for the currently playing theme."),
        ],
        "subs": [
            {
                "title": "Tag [🛠]",
                "content": [
                    ("h1", "Tag [🛠]"),
                    ("p", "[WORK IN PROGRESS] Add or remove the current theme from the 'Tagged Themes' playlist."),
                ],
            },
            {
                "title": "Favorite [🛠]",
                "content": [
                    ("h1", "Favorite [🛠]"),
                    ("p", "[WORK IN PROGRESS] Add or remove the current theme from the 'Favorite Themes' playlist."),
                ],
            },
            {
                "title": "Blind Mark [🛠]",
                "content": [
                    ("h1", "Blind Mark [🛠]"),
                    ("p", "[WORK IN PROGRESS] Add or remove the current theme from the 'Blind Themes' auto-round playlist."),
                ],
            },
            {
                "title": "Reveal Mark [🛠]",
                "content": [
                    ("h1", "Reveal Mark [🛠]"),
                    ("p", "[WORK IN PROGRESS] Add or remove the current theme from the Reveal playlist (plays as a Reveal Round)."),
                ],
            },
            {
                "title": "Mute Reveal Mark [🛠]",
                "content": [
                    ("h1", "Mute Reveal Mark [🛠]"),
                    ("p", "[WORK IN PROGRESS] Add or remove the current theme from the Mute Reveal playlist (plays as a Mute Reveal Round)."),
                ],
            },
            {
                "title": "Add to Playlist [🛠]",
                "content": [
                    ("h1", "Add to Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Add the current theme to one of your saved (non-system) playlists."),
                ],
            },
            {
                "title": "Fetch Theme Data [🛠]",
                "content": [
                    ("h1", "Fetch Theme Data [🛠]"),
                    ("p", "[WORK IN PROGRESS] Fetch metadata for the currently playing theme from AnimeThemes, Tenrai, AniList, and AniDB."),
                ],
            },
            {
                "title": "Copy Filename [🛠]",
                "content": [
                    ("h1", "Copy Filename [🛠]"),
                    ("p", "[WORK IN PROGRESS] Copy the filename to the clipboard."),
                ],
            },
            {
                "title": "Download [🛠]",
                "content": [
                    ("h1", "Download [🛠]"),
                    ("p", "[WORK IN PROGRESS] Download or move this file to the local directory."),
                ],
            },
            {
                "title": "File Actions [🛠]",
                "content": [
                    ("h1", "File Actions [🛠]"),
                    ("p", "[WORK IN PROGRESS] File operations for the currently playing theme."),
                ],
                "subs": [
                    {
                        "title": "Open Folder [🛠]",
                        "content": [
                            ("h1", "Open Folder [🛠]"),
                            ("p", "[WORK IN PROGRESS] Open the folder containing this file."),
                        ],
                    },
                    {
                        "title": "Cut Before [🛠]",
                        "content": [
                            ("h1", "Cut Before [🛠]"),
                            ("p", "[WORK IN PROGRESS] Cut the file before the current playback position."),
                        ],
                    },
                    {
                        "title": "Cut After [🛠]",
                        "content": [
                            ("h1", "Cut After [🛠]"),
                            ("p", "[WORK IN PROGRESS] Cut the file after the current playback position."),
                        ],
                    },
                    {
                        "title": "Rename [🛠]",
                        "content": [
                            ("h1", "Rename [🛠]"),
                            ("p", "[WORK IN PROGRESS] Rename the currently playing file."),
                        ],
                    },
                    {
                        "title": "Convert [🛠]",
                        "content": [
                            ("h1", "Convert [🛠]"),
                            ("p", "[WORK IN PROGRESS] Convert the file to a different format."),
                        ],
                    },
                    {
                        "title": "Edit Volume [🛠]",
                        "content": [
                            ("h1", "Edit Volume [🛠]"),
                            ("p", "[WORK IN PROGRESS] Adjust the audio volume of this file."),
                        ],
                    },
                    {
                        "title": "Delete File [🛠]",
                        "content": [
                            ("h1", "Delete File [🛠]"),
                            ("p", "[WORK IN PROGRESS] Permanently delete this file."),
                        ],
                    },
                ],
            },
            {
                "title": "External Sites [🛠]",
                "content": [
                    ("h1", "External Sites [🛠]"),
                    ("p", "[WORK IN PROGRESS] Open external database pages for this anime."),
                ],
                "subs": [
                    {
                        "title": "MyAnimeList [🛠]",
                        "content": [
                            ("h1", "MyAnimeList [🛠]"),
                            ("p", "[WORK IN PROGRESS] Open the MyAnimeList page for this anime."),
                        ],
                    },
                    {
                        "title": "AniDB [🛠]",
                        "content": [
                            ("h1", "AniDB [🛠]"),
                            ("p", "[WORK IN PROGRESS] Open the AniDB page for this anime."),
                        ],
                    },
                    {
                        "title": "AniList [🛠]",
                        "content": [
                            ("h1", "AniList [🛠]"),
                            ("p", "[WORK IN PROGRESS] Open the AniList page for this anime."),
                        ],
                    },
                    {
                        "title": "AnimeThemes [🛠]",
                        "content": [
                            ("h1", "AnimeThemes [🛠]"),
                            ("p", "[WORK IN PROGRESS] Open the AnimeThemes page for this anime."),
                        ],
                    },
                    {
                        "title": "IGDB [🛠]",
                        "content": [
                            ("h1", "IGDB [🛠]"),
                            ("p", "[WORK IN PROGRESS] Open the IGDB page for this game."),
                        ],
                    },
                ],
            },
            {
                "title": "Media [🛠]",
                "content": [
                    ("h1", "Media [🛠]"),
                    ("p", "[WORK IN PROGRESS] Cover art, trailer, and AI trivia for this anime."),
                ],
                "subs": [
                    {
                        "title": "Show Cover [🛠]",
                        "content": [
                            ("h1", "Show Cover [🛠]"),
                            ("p", "[WORK IN PROGRESS] Show the cover art for this anime."),
                        ],
                    },
                    {
                        "title": "Copy Cover URL [🛠]",
                        "content": [
                            ("h1", "Copy Cover URL [🛠]"),
                            ("p", "[WORK IN PROGRESS] Copy the cover art URL to the clipboard."),
                        ],
                    },
                    {
                        "title": "Play Trailer [🛠]",
                        "content": [
                            ("h1", "Play Trailer [🛠]"),
                            ("p", "[WORK IN PROGRESS] Play the trailer for this anime."),
                        ],
                    },
                    {
                        "title": "Copy Trailer URL [🛠]",
                        "content": [
                            ("h1", "Copy Trailer URL [🛠]"),
                            ("p", "[WORK IN PROGRESS] Copy the trailer URL to the clipboard."),
                        ],
                    },
                    {
                        "title": "Trivia [🛠]",
                        "content": [
                            ("h1", "Trivia [🛠]"),
                            ("p", "[WORK IN PROGRESS] Generate AI trivia about this anime. Prints in console."),
                        ],
                    },
                ],
            },
        ],
    },
    {
        "title": "TOGGLES [🛠]", "icon": "⚙️",
        "content": [
            ("h1", "TOGGLES [🛠]"),
            ("p", "[WORK IN PROGRESS] Toggle visual effects, audio effects, censors, and other app settings."),
        ],
        "subs": [
            {
                "title": "Blind [🛠]",
                "content": [
                    ("h1", "Blind [🛠]"),
                    ("p", "[WORK IN PROGRESS] Covers the screen with a color matching the average screen color. Shows a progress bar if a video is playing."),
                ],
            },
            {
                "title": "Reveal [🛠]",
                "content": [
                    ("h1", "Reveal [🛠]"),
                    ("p", "[WORK IN PROGRESS] When off: opens a submenu to pick a variant (or random). When on: turns off."),
                ],
                "subs": [
                    {
                        "title": "Blur [🛠]",
                        "content": [
                            ("h1", "Blur [🛠]"),
                            ("p", "[WORK IN PROGRESS] Gaussian blur — strong at the start, fades as the round progresses."),
                        ],
                    },
                    {
                        "title": "Edge [🛠]",
                        "content": [
                            ("h1", "Edge [🛠]"),
                            ("p", "[WORK IN PROGRESS] Blocks the middle of the screen, showing only the edges. Shrinks the blocked area over time."),
                        ],
                    },
                    {
                        "title": "Grow [🛠]",
                        "content": [
                            ("h1", "Grow [🛠]"),
                            ("p", "[WORK IN PROGRESS] Small window that slowly expands to reveal more of the video."),
                        ],
                    },
                    {
                        "title": "Outline [🛠]",
                        "content": [
                            ("h1", "Outline [🛠]"),
                            ("p", "[WORK IN PROGRESS] Only shows black outlines on white background. Line density increases over time."),
                        ],
                    },
                    {
                        "title": "Pixelize [🛠]",
                        "content": [
                            ("h1", "Pixelize [🛠]"),
                            ("p", "[WORK IN PROGRESS] Heavy pixelation — block size shrinks as the round progresses."),
                        ],
                    },
                    {
                        "title": "Slice [🛠]",
                        "content": [
                            ("h1", "Slice [🛠]"),
                            ("p", "[WORK IN PROGRESS] Two black panels slide apart to reveal a growing strip of video."),
                        ],
                    },
                    {
                        "title": "Wave [🛠]",
                        "content": [
                            ("h1", "Wave [🛠]"),
                            ("p", "[WORK IN PROGRESS] Sine-wave spatial warp — distortion amplitude decreases over time."),
                        ],
                    },
                    {
                        "title": "Zoom [🛠]",
                        "content": [
                            ("h1", "Zoom [🛠]"),
                            ("p", "[WORK IN PROGRESS] Extreme zoom-in on a random region, gradually pulls back to full frame."),
                        ],
                    },
                ],
            },
            {
                "title": "Reveal Less [🛠]",
                "content": [
                    ("h1", "Reveal Less [🛠]"),
                    ("p", "[WORK IN PROGRESS] Reveals less — increases the obscuring effect."),
                ],
            },
            {
                "title": "Reveal More [🛠]",
                "content": [
                    ("h1", "Reveal More [🛠]"),
                    ("p", "[WORK IN PROGRESS] Reveals more — decreases the obscuring effect."),
                ],
            },
            {
                "title": "Mute [🛠]",
                "content": [
                    ("h1", "Mute [🛠]"),
                    ("p", "[WORK IN PROGRESS] Toggles muting the video/theme audio."),
                ],
            },
            {
                "title": "Distort Audio [🛠]",
                "content": [
                    ("h1", "Distort Audio [🛠]"),
                    ("p", "[WORK IN PROGRESS] Apply audio distortion filters to make themes harder to recognise."),
                ],
                "subs": [
                    {
                        "title": "Echo [🛠]",
                        "content": [
                            ("h1", "Echo [🛠]"),
                            ("p", "[WORK IN PROGRESS] Echo / reverb effect."),
                        ],
                    },
                    {
                        "title": "Flanger [🛠]",
                        "content": [
                            ("h1", "Flanger [🛠]"),
                            ("p", "[WORK IN PROGRESS] Swirling / wobbly flanger effect."),
                        ],
                    },
                    {
                        "title": "Vibrato [🛠]",
                        "content": [
                            ("h1", "Vibrato [🛠]"),
                            ("p", "[WORK IN PROGRESS] Pitch oscillation at 7 Hz."),
                        ],
                    },
                    {
                        "title": "Telephone [🛠]",
                        "content": [
                            ("h1", "Telephone [🛠]"),
                            ("p", "[WORK IN PROGRESS] Narrow phone-band filter (300–3400 Hz only)."),
                        ],
                    },
                    {
                        "title": "Underwater [🛠]",
                        "content": [
                            ("h1", "Underwater [🛠]"),
                            ("p", "[WORK IN PROGRESS] Heavy lowpass + reverb — muffled underwater effect."),
                        ],
                    },
                    {
                        "title": "Chipmunk [🛠]",
                        "content": [
                            ("h1", "Chipmunk [🛠]"),
                            ("p", "[WORK IN PROGRESS] 2× pitch up — chipmunk voice."),
                        ],
                    },
                    {
                        "title": "Demon [🛠]",
                        "content": [
                            ("h1", "Demon [🛠]"),
                            ("p", "[WORK IN PROGRESS] 0.5× pitch down — deep demon voice."),
                        ],
                    },
                    {
                        "title": "Vaporwave [🛠]",
                        "content": [
                            ("h1", "Vaporwave [🛠]"),
                            ("p", "[WORK IN PROGRESS] 0.8× pitch — slowed + slightly lower."),
                        ],
                    },
                    {
                        "title": "8-bit Game [🛠]",
                        "content": [
                            ("h1", "8-bit Game [🛠]"),
                            ("p", "[WORK IN PROGRESS] 2-bit depth @ 8 kHz — retro video game bleeps."),
                        ],
                    },
                    {
                        "title": "Robot [🛠]",
                        "content": [
                            ("h1", "Robot [🛠]"),
                            ("p", "[WORK IN PROGRESS] Rapid micro-echoes + 30 Hz vibrato — robotic stutter."),
                        ],
                    },
                ],
            },
            {
                "title": "Censors Toggle [🛠]",
                "content": [
                    ("h1", "Censors Toggle [🛠]"),
                    ("p", "[WORK IN PROGRESS] Toggle regular censor bars on or off. NSFW censors have a separate toggle."),
                ],
            },
            {
                "title": "NSFW Censors Toggle [🛠]",
                "content": [
                    ("h1", "NSFW Censors Toggle [🛠]"),
                    ("p", "[WORK IN PROGRESS] Toggle NSFW censor bars on or off. Regular censors have a separate toggle."),
                ],
            },
            {
                "title": "Censor Editor [🛠]",
                "content": [
                    ("h1", "Censor Editor [🛠]"),
                    ("p", "[WORK IN PROGRESS] Opens the censor editor to add, edit, or delete censor boxes for the current theme."),
                ],
            },
            {
                "title": "Always On Top [🛠]",
                "content": [
                    ("h1", "Always On Top [🛠]"),
                    ("p", "[WORK IN PROGRESS] Keep the mpv player window on top of all other windows."),
                ],
            },
            {
                "title": "Auto Refresh Metadata [🛠]",
                "content": [
                    ("h1", "Auto Refresh Metadata [🛠]"),
                    ("p", "[WORK IN PROGRESS] Toggle auto refreshing Tenrai metadata (score, members) as themes play — never refreshes the same anime twice per session."),
                ],
            },
            {
                "title": "Fullscreen [🛠]",
                "content": [
                    ("h1", "Fullscreen [🛠]"),
                    ("p", "[WORK IN PROGRESS] Toggle whether the player starts in fullscreen when a track plays."),
                ],
            },
            {
                "title": "Progress Bar [🛠]",
                "content": [
                    ("h1", "Progress Bar [🛠]"),
                    ("p", "[WORK IN PROGRESS] Toggle a subtle progress bar overlay showing the current playback position."),
                ],
            },
            {
                "title": "Enable Shortcuts [🛠]",
                "content": [
                    ("h1", "Enable Shortcuts [🛠]"),
                    ("p", "[WORK IN PROGRESS] Toggle shortcut keys on or off."),
                ],
            },
            {
                "title": "Edit/View Shortcuts [🛠]",
                "content": [
                    ("h1", "Edit/View Shortcuts [🛠]"),
                    ("p", "[WORK IN PROGRESS] View and edit keyboard shortcuts."),
                ],
            },
        ],
    },
    {
        "title": "DIRECTORY [🛠]", "icon": "🗂",
        "content": [
            ("h1", "DIRECTORY [🛠]"),
            ("p", "[WORK IN PROGRESS] Browse and list all themes grouped by various criteria."),
        ],
        "subs": [
            {
                "title": "Themes by Artist [🛠]",
                "content": [
                    ("h1", "Themes by Artist [🛠]"),
                    ("p", "[WORK IN PROGRESS] List all themes grouped by artist."),
                ],
            },
            {
                "title": "Themes by Season [🛠]",
                "content": [
                    ("h1", "Themes by Season [🛠]"),
                    ("p", "[WORK IN PROGRESS] List all themes grouped by season."),
                ],
            },
            {
                "title": "Themes by Series [🛠]",
                "content": [
                    ("h1", "Themes by Series [🛠]"),
                    ("p", "[WORK IN PROGRESS] List all themes grouped by series."),
                ],
            },
            {
                "title": "Themes by Title [🛠]",
                "content": [
                    ("h1", "Themes by Title [🛠]"),
                    ("p", "[WORK IN PROGRESS] List all themes grouped by anime title (seasons listed separately)."),
                ],
            },
            {
                "title": "Themes by Playlist [🛠]",
                "content": [
                    ("h1", "Themes by Playlist [🛠]"),
                    ("p", "[WORK IN PROGRESS] Browse user or system playlists, then click a playlist to choose how to list its themes: Alphabetical (Ascending/Descending), Most/Least Popular, Newest/Oldest (by season), Playlist Order (Ascending/Descending), or Most Played. Every option lists each theme once except Playlist Order, which keeps duplicate copies; Most Played also shows each theme's play counts (▶ regular / ⚡ lightning)."),
                ],
            },
            {
                "title": "Themes by Slug [🛠]",
                "content": [
                    ("h1", "Themes by Slug [🛠]"),
                    ("p", "[WORK IN PROGRESS] List all themes grouped by slug (OP1, ED2, etc.)."),
                ],
            },
            {
                "title": "Themes by Studio [🛠]",
                "content": [
                    ("h1", "Themes by Studio [🛠]"),
                    ("p", "[WORK IN PROGRESS] List all themes grouped by studio."),
                ],
            },
            {
                "title": "Themes by Tag [🛠]",
                "content": [
                    ("h1", "Themes by Tag [🛠]"),
                    ("p", "[WORK IN PROGRESS] List all themes grouped by tag."),
                ],
            },
            {
                "title": "Themes by Type [🛠]",
                "content": [
                    ("h1", "Themes by Type [🛠]"),
                    ("p", "[WORK IN PROGRESS] List all themes grouped by format/type."),
                ],
            },
            {
                "title": "Themes by Year [🛠]",
                "content": [
                    ("h1", "Themes by Year [🛠]"),
                    ("p", "[WORK IN PROGRESS] List all themes grouped by year."),
                ],
            },
        ],
    }
]


_UNFINISHED = "[WORK IN PROGRESS]"
_MOST_RESULTS = 30      # rows a search shows: a row for every page with "the" in it is slow to draw


def _plain_title(title):
    return title.replace(" [🛠]", "")


def _page_text(content):
    """A page's text for searching, without the unfinished marks."""
    parts = []
    for item in content:
        for value in item[1:]:
            parts.extend([value] if isinstance(value, str) else value)
    return " ".join(parts).replace(_UNFINISHED, "").replace("[🛠]", "").lower()


def search_pages(pages, query):
    """Indexes of the (title, path, content) pages that have every word of the query, best first.

    Titles count most, then the section a page is in, then its text; written pages come before unfinished ones.
    """
    query = " ".join(query.lower().split())
    words = query.split()
    if len(query) < 2:
        return []
    found = []
    for index, (title, path, content) in enumerate(pages):
        title = _plain_title(title).lower()
        section = " ".join(path).lower()
        text = _page_text(content)
        if not all(word in title or word in section or word in text for word in words):
            continue
        if title.startswith(query):
            rank = 0
        elif all(word in title for word in words):
            rank = 1
        elif query in text:
            rank = 2
        elif all(word in text for word in words):
            rank = 3
        else:
            rank = 4
        unfinished = any(_UNFINISHED in str(item) for item in content)
        found.append((rank, unfinished, index))
    return [index for *_, index in sorted(found)]


def show_tutorial_popup(root, *, bg_color, hl_color, root_font,
                        get_window_pos, is_shown, on_close):
    """Opens the Help & Tutorial window with a sidebar-driven layout.

    Args:
        root:           tk root window (for transient/positioning).
        bg_color:       BACKGROUND_COLOR string.
        hl_color:       HIGHLIGHT_COLOR string.
        root_font:      ROOT_FONT tuple.
        get_window_pos: get_window_position_and_setup function.
        is_shown:       Current value of tutorial_shown (bool).
        on_close:       Callback(show_on_startup: bool) invoked when the
                        window closes — use it to persist tutorial_shown and
                        call save_config().
    """
    global _tutorial_window

    if _tutorial_window and _tutorial_window.winfo_exists():
        try:
            _tutorial_window.lift()
            _tutorial_window.focus_force()
        except Exception:
            pass
        return

    # ── Style constants ───────────────────────────────────────────────────────
    _SIDEBAR_BG = "gray18"
    _SEL_BG     = hl_color
    _HOVER_BG   = "gray30"
    _TIP_BG     = "gray22"
    _TIP_FG     = "#d0eaff"
    _H1_FONT    = (root_font[0], root_font[1] + 7, "bold")
    _H2_FONT    = (root_font[0], root_font[1] + 3, "bold")
    _SUB_FONT   = (root_font[0], root_font[1] + 1)

    # ── Window setup ──────────────────────────────────────────────────────────
    _tutorial_window = tk.Toplevel(bg=bg_color)
    _tutorial_window.title("Help & Tutorial")
    _tutorial_window.resizable(True, True)
    _tutorial_window.geometry(f"{scl(950, 'UI')}x{scl(600, 'UI')}")
    _tutorial_window.minsize(scl(680, 'UI'), scl(420, 'UI'))

    try:
        _tutorial_window.transient(root)
        get_window_pos(_tutorial_window, offset_x=40, offset_y=40)
    except Exception:
        pass

    # ── State: "show on startup" checkbox ────────────────────────────────────
    _show_on_startup = tk.BooleanVar(value=not is_shown)

    def _on_close():
        global _tutorial_window
        on_close(_show_on_startup.get())
        try:
            _tutorial_window.destroy()
        except Exception:
            pass
        _tutorial_window = None

    _tutorial_window.protocol("WM_DELETE_WINDOW", _on_close)

    # ── Layout ────────────────────────────────────────────────────────────────
    outer = tk.Frame(_tutorial_window, bg=bg_color)
    outer.pack(fill="both", expand=True)

    sidebar_frame = tk.Frame(outer, bg=_SIDEBAR_BG, width=scl(230, 'UI'))
    sidebar_frame.pack(side="left", fill="y")
    sidebar_frame.pack_propagate(False)

    search_bar = tk.Frame(sidebar_frame, bg=_SIDEBAR_BG, padx=scl(6, 'UI'), pady=scl(6, 'UI'))
    search_bar.pack(side="top", fill="x")
    tk.Label(search_bar, text="🔍", bg=_SIDEBAR_BG, fg="#cccccc", font=_SUB_FONT).pack(side="left")
    search_text = tk.StringVar(_tutorial_window)
    # A tk.Entry: the app's keyboard shortcuts stay quiet while one has the focus.
    search_entry = tk.Entry(
        search_bar, textvariable=search_text, bg="black", fg="white", insertbackground="white",
        font=_SUB_FONT, relief="flat", highlightthickness=scl(1, 'UI'),
        highlightcolor=hl_color, highlightbackground="gray35")
    clear_btn = tk.Button(
        search_bar, text="✕", bg=_SIDEBAR_BG, fg="#cccccc", font=_SUB_FONT, relief="flat", bd=0,
        activebackground=_HOVER_BG, activeforeground="white", cursor="hand2",
        command=lambda: search_text.set(""))
    search_entry.pack(side="left", fill="x", expand=True, padx=(scl(4, 'UI'), 0), ipady=scl(2, 'UI'))

    sidebar_canvas = tk.Canvas(sidebar_frame, bg=_SIDEBAR_BG, highlightthickness=0)
    sidebar_scroll = tk.Scrollbar(sidebar_frame, orient="vertical", command=sidebar_canvas.yview)
    sidebar_canvas.configure(yscrollcommand=sidebar_scroll.set)
    sidebar_inner = tk.Frame(sidebar_canvas, bg=_SIDEBAR_BG)
    _sid_win = sidebar_canvas.create_window((0, 0), window=sidebar_inner, anchor="nw")
    # One or the other shows: every page as a tree, or the pages a search found
    tree_frame = tk.Frame(sidebar_inner, bg=_SIDEBAR_BG)
    tree_frame.pack(fill="x")
    results_frame = tk.Frame(sidebar_inner, bg=_SIDEBAR_BG)
    sidebar_scroll.pack(side="right", fill="y")
    sidebar_canvas.pack(side="left", fill="both", expand=True)

    def _on_sidebar_resize(e):
        sidebar_canvas.after(0, lambda: sidebar_canvas.configure(
            scrollregion=sidebar_canvas.bbox("all")))

    def _on_canvas_configure(e):
        sidebar_canvas.itemconfig(_sid_win, width=e.width)

    sidebar_inner.bind("<Configure>", _on_sidebar_resize)
    sidebar_canvas.bind("<Configure>", _on_canvas_configure)

    def _sidebar_mousewheel(e):
        sidebar_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
    sidebar_canvas.bind("<MouseWheel>", _sidebar_mousewheel)
    sidebar_inner.bind("<MouseWheel>", _sidebar_mousewheel)

    # Content area
    content_frame = tk.Frame(outer, bg=bg_color)
    content_frame.pack(side="left", fill="both", expand=True)

    content_text = tk.Text(
        content_frame, bg=bg_color, fg="white",
        font=(root_font[0], root_font[1] + 2), wrap="word", relief="flat",
        padx=scl(20, 'UI'), pady=scl(14, 'UI'),
        cursor="arrow", state=tk.DISABLED,
    )
    content_scroll = tk.Scrollbar(content_frame, orient="vertical", command=content_text.yview)
    content_text.configure(yscrollcommand=content_scroll.set)
    content_scroll.pack(side="right", fill="y")
    content_text.pack(fill="both", expand=True)

    # ── Text tags ─────────────────────────────────────────────────────────────
    content_text.tag_configure("h1",
        font=_H1_FONT, foreground="white", spacing1=4, spacing3=8)
    content_text.tag_configure("h1_ul", underline=True)
    content_text.tag_configure("h2",
        font=_H2_FONT, foreground="#cccccc", spacing1=12, spacing3=4)
    content_text.tag_configure("h2_ul", underline=True)
    content_text.tag_configure("p",
        font=(root_font[0], root_font[1] + 2), foreground="#dddddd",
        spacing1=2, spacing3=6, lmargin1=4, lmargin2=4)
    content_text.tag_configure("b",
        font=(root_font[0], root_font[1] + 2, "bold"), foreground="white")
    content_text.tag_configure("bullet",
        font=(root_font[0], root_font[1] + 2), foreground="#dddddd",
        spacing1=1, spacing3=1,
        lmargin1=scl(14, 'UI'), lmargin2=scl(28, 'UI'))
    content_text.tag_configure("tip_label",
        background=_TIP_BG, foreground="#7bc4f0",
        font=(root_font[0], root_font[1] + 2, "bold"),
        spacing1=8, spacing3=0, lmargin1=scl(10, 'UI'))
    content_text.tag_configure("tip_body",
        background=_TIP_BG, foreground=_TIP_FG,
        font=(root_font[0], root_font[1] + 2),
        spacing1=2, spacing3=8,
        lmargin1=scl(10, 'UI'), lmargin2=scl(10, 'UI'), rmargin=scl(10, 'UI'))
    content_text.tag_configure("sep_space",
        font=(root_font[0], 5), spacing1=2, spacing3=2)
    content_text.tag_configure("found", background="#ffd54a", foreground="black")

    # ── Content renderer ──────────────────────────────────────────────────────
    def _render_content(content_list):
        content_text.config(state=tk.NORMAL)
        content_text.delete("1.0", tk.END)
        for item in content_list:
            tag = item[0]
            if tag == "h1":
                content_text.insert(tk.END, item[1] + "\n", ("h1", "h1_ul"))
            elif tag == "h2":
                content_text.insert(tk.END, item[1] + "\n", ("h2", "h2_ul"))
            elif tag == "p":
                content_text.insert(tk.END, item[1] + "\n", "p")
            elif tag == "b":
                content_text.insert(tk.END, item[1] + "\n", "b")
            elif tag == "ul":
                for bullet in item[1]:
                    content_text.insert(tk.END, f"\u2022  {bullet}\n", "bullet")
            elif tag == "tip":
                content_text.insert(tk.END, "  \U0001f4a1 Note\n", "tip_label")
                content_text.insert(tk.END, f"  {item[1]}\n", "tip_body")
            elif tag == "sep":
                content_text.insert(tk.END, "\n", "sep_space")
        content_text.config(state=tk.DISABLED)
        content_text.yview_moveto(0)

    # ── Sidebar state ─────────────────────────────────────────────────────────
    _all_btns   = []        # list of (button, is_top_level)
    _nav_pages  = []        # ordered list of (btn, content, expanders) for content nodes
    _page_info  = []        # the same pages as (title, path, content), for searching
    _nav_index  = [0]

    def _deselect_all():
        for btn, is_top in _all_btns:
            btn.config(
                bg=_SIDEBAR_BG,
                fg="white" if is_top else "#cccccc",
                relief="flat",
            )

    def _update_scrollregion():
        sidebar_canvas.configure(scrollregion=sidebar_canvas.bbox("all"))

    def _scroll_sidebar_to(btn):
        """Scroll the sidebar just far enough to show a button (or a search result)."""
        sidebar_inner.update_idletasks()
        _update_scrollregion()
        total = sidebar_inner.winfo_height()
        view = sidebar_canvas.winfo_height()
        top = btn.winfo_rooty() - sidebar_inner.winfo_rooty()
        bottom = top + btn.winfo_height()
        view_top = sidebar_canvas.canvasy(0)
        if top < view_top:
            sidebar_canvas.yview_moveto(top / total)
        elif bottom > view_top + view:
            sidebar_canvas.yview_moveto((bottom - view) / total)

    def _go_to_page(idx):
        """Show a page, with the sections it's in (and its own subpages) expanded."""
        idx = max(0, min(idx, len(_nav_pages) - 1))
        _nav_index[0] = idx
        btn, content, expanders = _nav_pages[idx]
        for set_collapsed in expanders:
            set_collapsed(False)
        _deselect_all()
        btn.config(bg=_SEL_BG, fg="white")
        _render_content(content)
        if _searching():
            _mark_words()
            _select_result()
        else:
            _scroll_sidebar_to(btn)
        prev_btn.config(state=tk.NORMAL if idx > 0 else tk.DISABLED)
        next_btn.config(state=tk.NORMAL if idx < len(_nav_pages) - 1 else tk.DISABLED)

    # ── Search ────────────────────────────────────────────────────────────────
    _results = {}           # page index -> its row, best match first

    def _searching():
        return bool(search_text.get().strip())

    def _mark_words():
        """Highlight the searched words on the page, and scroll to the first one."""
        content_text.tag_remove("found", "1.0", tk.END)
        for word in (word for word in search_text.get().split() if len(word) > 1):
            at = content_text.search(word, "1.0", tk.END, nocase=True)
            while at:
                end = f"{at}+{len(word)}c"
                content_text.tag_add("found", at, end)
                at = content_text.search(word, end, tk.END, nocase=True)
        first = content_text.tag_nextrange("found", "1.0")
        if first:
            content_text.see(first[0])

    def _color_row(row, color):
        for widget in (row, *row.winfo_children()):
            widget.config(bg=color)

    def _select_result():
        for index, row in _results.items():
            _color_row(row, _SEL_BG if index == _nav_index[0] else _SIDEBAR_BG)
        if _nav_index[0] in _results:
            _scroll_sidebar_to(_results[_nav_index[0]])

    def _add_result(index):
        title, path, _content = _page_info[index]
        row = tk.Frame(results_frame, bg=_SIDEBAR_BG, padx=scl(10, 'UI'), pady=scl(4, 'UI'), cursor="hand2")
        row.pack(fill="x")
        wrap = scl(185, 'UI')
        tk.Label(row, text=_plain_title(title), bg=_SIDEBAR_BG, fg="white", anchor="w", justify="left",
                 wraplength=wrap, font=(*_SUB_FONT, "bold")).pack(fill="x")
        if path:
            tk.Label(row, text=" → ".join(path), bg=_SIDEBAR_BG, fg="#aaaaaa", anchor="w", justify="left",
                     wraplength=wrap, font=(root_font[0], root_font[1] - 1)).pack(fill="x")

        def hover(color):
            if index != _nav_index[0]:
                _color_row(row, color)

        for widget in (row, *row.winfo_children()):
            widget.bind("<Button-1>", lambda e: _go_to_page(index))
            widget.bind("<MouseWheel>", _sidebar_mousewheel)
            widget.bind("<Enter>", lambda e: hover(_HOVER_BG))
            widget.bind("<Leave>", lambda e: hover(_SIDEBAR_BG))
        _results[index] = row

    def _search(*_):
        for widget in results_frame.winfo_children():
            widget.destroy()
        _results.clear()
        if not _searching():
            clear_btn.pack_forget()
            results_frame.pack_forget()
            tree_frame.pack(fill="x")
            content_text.tag_remove("found", "1.0", tk.END)
            _scroll_sidebar_to(_nav_pages[_nav_index[0]][0])
            return
        clear_btn.pack(side="right")
        tree_frame.pack_forget()
        results_frame.pack(fill="x")
        found = search_pages(_page_info, search_text.get())
        count = "Nothing found" if not found else "1 page" if len(found) == 1 else f"{len(found)} pages"
        if len(found) > _MOST_RESULTS:
            count = f"Best {_MOST_RESULTS} of {len(found)} pages"
        if len(search_text.get().strip()) < 2:
            count = "Keep typing…"
        tk.Label(results_frame, text=count, bg=_SIDEBAR_BG, fg="#aaaaaa", anchor="w", font=_SUB_FONT,
                 padx=scl(10, 'UI')).pack(fill="x")
        for index in found[:_MOST_RESULTS]:
            _add_result(index)
        sidebar_inner.update_idletasks()
        _update_scrollregion()
        sidebar_canvas.yview_moveto(0)
        _mark_words()
        for index, row in _results.items():
            if index == _nav_index[0]:
                _color_row(row, _SEL_BG)

    def _step_result(step):
        """Open the next or previous result: the first one if the open page isn't a result."""
        order = list(_results)
        if order:
            here = order.index(_nav_index[0]) + step if _nav_index[0] in _results else 0
            _go_to_page(order[max(0, min(here, len(order) - 1))])
        return "break"

    def _focus_search(event=None):
        search_entry.focus_set()
        search_entry.select_range(0, tk.END)
        return "break"

    search_text.trace_add("write", _search)
    search_entry.bind("<Return>", lambda e: _step_result(1))
    search_entry.bind("<Down>", lambda e: _step_result(1))
    search_entry.bind("<Up>", lambda e: _step_result(-1))
    search_entry.bind("<Escape>", lambda e: search_text.set(""))
    _tutorial_window.bind("<Control-f>", _focus_search)

    # ── Recursive tree builder ─────────────────────────────────────────────────
    def _build_tree(parent, nodes, level=0, expanders=(), path=()):
        indent = "  " * (level + 1)
        for node in nodes:
            title   = node.get("title", "")
            icon    = node.get("icon", "")
            content = node.get("content", [])
            subs    = node.get("subs", [])
            is_top  = (level == 0)

            has_subs = bool(subs)
            arrow    = "▶ " if has_subs else "  "
            if icon:
                label = f"{indent}{arrow}{icon}  {title}"
            else:
                label = f"{indent}{arrow}{title}"

            wrapper = tk.Frame(parent, bg=_SIDEBAR_BG)
            wrapper.pack(fill="x")

            btn = tk.Button(
                wrapper, text=label, anchor="w",
                bg=_SIDEBAR_BG,
                fg="white" if is_top else "#cccccc",
                font=(root_font[0], root_font[1] + (2 if is_top else 1),
                      "bold" if is_top else "normal"),
                relief="flat", bd=0,
                padx=scl(6, 'UI'),
                pady=scl(6 if is_top else 5, 'UI'),
                activebackground=_HOVER_BG, activeforeground="white",
                cursor="hand2",
            )
            btn.pack(fill="x")
            _all_btns.append((btn, is_top))

            page = None
            own_expanders = expanders
            if subs:
                children_frame = tk.Frame(wrapper, bg=_SIDEBAR_BG)
                _col = [True]  # True = collapsed

                def _set_collapsed(collapsed, b=btn, cf=children_frame, col=_col, lbl=label):
                    col[0] = collapsed
                    b.config(text=lbl if collapsed else lbl.replace("▶", "▼", 1))
                    if collapsed:
                        cf.pack_forget()
                    else:
                        cf.pack(fill="x")
                    b.after_idle(_update_scrollregion)

                own_expanders = (*expanders, _set_collapsed)

            if content:
                page = len(_nav_pages)
                _nav_pages.append((btn, content, own_expanders))
                _page_info.append((title, path, content))

            if subs:
                _build_tree(children_frame, subs, level + 1, own_expanders, (*path, _plain_title(title)))

                def _click(p=page, col=_col, set_collapsed=_set_collapsed):
                    # Clicking opens the section; clicking the page you're already on folds it.
                    if p is None or (p == _nav_index[0] and not col[0]):
                        set_collapsed(not col[0])
                    else:
                        _go_to_page(p)

                btn.config(command=_click)
            elif content:
                btn.config(command=lambda p=page: _go_to_page(p))

            btn.bind("<Enter>",
                lambda e, b=btn: b.config(bg=_HOVER_BG) if b.cget("bg") != _SEL_BG else None)
            btn.bind("<Leave>",
                lambda e, b=btn: b.config(bg=_SIDEBAR_BG) if b.cget("bg") == _HOVER_BG else None)
            btn.bind("<MouseWheel>", _sidebar_mousewheel)

    _build_tree(tree_frame, TUTORIAL_CONTENT)
    sidebar_inner.update_idletasks()
    sidebar_canvas.configure(scrollregion=sidebar_canvas.bbox("all"))

    # ── Bottom bar ────────────────────────────────────────────────────────────
    bottom_bar = tk.Frame(_tutorial_window, bg="gray18", pady=scl(7, 'UI'))
    bottom_bar.pack(side="bottom", fill="x")

    tk.Checkbutton(
        bottom_bar, text="Show this on startup",
        variable=_show_on_startup,
        bg="gray18", fg="#dfdfdf",
        selectcolor="gray18",
        activebackground="gray18", activeforeground="white",
        font=_SUB_FONT,
    ).pack(side="left", padx=scl(16, 'UI'))

    tk.Button(
        bottom_bar, text="Close", command=_on_close,
        bg="black", fg="white", font=root_font,
        relief="flat", padx=scl(12, 'UI'), pady=scl(4, 'UI'),
        activebackground=hl_color, activeforeground="white",
    ).pack(side="right", padx=scl(16, 'UI'))

    _nav_center = tk.Frame(bottom_bar, bg="gray18")
    _nav_center.pack(side="left", fill="x", expand=True)

    prev_btn = tk.Button(
        _nav_center, text="◀  Previous Page", command=lambda: _go_to_page(_nav_index[0] - 1),
        bg="black", fg="white", font=root_font,
        relief="flat", padx=scl(12, 'UI'), pady=scl(4, 'UI'),
        activebackground=hl_color, activeforeground="white",
        state=tk.DISABLED,
    )
    prev_btn.pack(side="left", expand=True)

    next_btn = tk.Button(
        _nav_center, text="Next Page  ▶", command=lambda: _go_to_page(_nav_index[0] + 1),
        bg="black", fg="white", font=root_font,
        relief="flat", padx=scl(12, 'UI'), pady=scl(4, 'UI'),
        activebackground=hl_color, activeforeground="white",
    )
    next_btn.pack(side="left", expand=True)

    # Open on the first page, with its section expanded
    _go_to_page(0)
