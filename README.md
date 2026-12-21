# Guess the Anime! Playlist Tool

A free Windows app for hosting anime guessing games. Play openings and endings for a group to guess, run lightning rounds, or play party games that everyone joins from their own browser.

You don't need any video files of your own. The app streams themes from [AnimeThemes](https://animethemes.moe) and [AniSongDB](https://anisongdb.com).

## Host a party game

1. **Download** `guess_the_anime.exe` from the [latest release](https://github.com/ualkotob/guess-the-anime-playlist-tool/releases/latest), and put it in a folder of its own. It keeps its files next to itself.
2. **Open it, and say Yes to the downloads it offers:** the video player, the anime data and the censors. The app makes a playlist for you once the anime data is in.
3. **Pick a game** from **QUEUE ROUND → Party Games**. The app asks how your players are joining. For players online, choose **Start Web Server (Quick Link)**. It needs no account or setup. If it asks for a host password, make one up: it unlocks the controls you run the game with.
4. **Send your players the link** that appears, and share your screen with sound, for example in a Discord call. Players open the link in a browser and enter a name. They don't need to install anything.
5. **Open the host page** from **FILE → Open Host Page**, and enter a name and your host password. This is the easiest way to run the game. You can also use it on another device: open the player link there and choose **🔒 Host**.
6. **Press Next** to open the game on the screen, and **Next** again to start once everyone has joined.

Windows may warn you the first time, because the app isn't signed. To open it, choose **More info**, then **Run anyway**.

The app has a tutorial, which opens the first time you start it. You can find it later in **FILE → Help & Tutorial**.

## Party games

| Game | Players | What you do |
|---|---|---|
| Bidding War | 2+ | Bid on anime that fit your two secret goals. |
| Casting | 2+ | Cast each other as an anime's characters, and score for casting like the group. |
| Fake Title | 2+ | Make up a title for an obscure anime's cover, then pick out the real one. |
| Fan Art | 2+ | One player draws an anime while everyone else guesses it. |
| Higher or Lower | 1+ | Guess whether the next anime's score or member count is higher or lower. |
| Hot Takes | 3+ | Write funny answers to anime prompts, then vote on them head to head. |
| Imposter | 3+ | Give one-word clues, and spot who doesn't know the anime. |
| Majority | 2+ | Name an anime for a prompt. The biggest group scores. |
| Plot Points | 2+ | Pick the two words that fit your anime, and find the words others picked. |
| Safe Bet | 2+ | One player names anime in a category while everyone else bets on how many they'll get. |
| Storyteller | 3+ | Give a clue for one of your anime cards, and find the storyteller's card among the others. |
| Timeline | 1+ | Place anime on a timeline by the year they aired. |
| Who'd Win? | 3+ | Pick characters for a secret prompt, argue who'd win, and vote. |
| Witness | 2+ | A witness answers yes or no about a secret character while everyone else narrows down the lineup. |

## Guess the theme

- **Infinite playlists** keep picking new themes, balanced by popularity and year. You can set the difficulty.
- **Other playlists** can come from an AniList user's list, an AnimeThemes playlist, a filter or your own picks.
- **Blind and reveal rounds** hide the video, or show it bit by bit.
- **Bonus questions** let players answer or buzz in on the web page.
- **Censors** cover titles and NSFW moments in the videos.

## Lightning rounds

Short, timed rounds that each give you a different kind of hint:

- **From the theme:** Regular, Blind, Reveal, Frame, Song
- **Pictures:** Cover, Characters, Image
- **Words and facts:** Title, Clues, Tags, Synopsis, Episodes, Names
- **With your own API key:** Clip and OST (YouTube), Trivia and Emoji (OpenAI)
- **Variety:** a mix of them all

You can change the timing and other settings of each one.

## Requirements

- Windows 10 or later
- An internet connection

These are optional:

- [FFmpeg](https://www.ffmpeg.org/) on your PATH, to download YouTube videos and edit video files
- [Universal Scoreboard](https://github.com/ualkotob/universal-scoreboard), to keep score on the screen. Get it from **FILE → Download Scoreboard**.
- Your own Cloudflare tunnel or ngrok domain, for a player link that never changes

## Your files

The app keeps these folders next to itself:

| Folder | What's in it |
|---|---|
| `config` | Your settings, including your host password and any API keys, so don't share it |
| `playlists`, `filters` | Playlists and filters you've saved |
| `metadata` | The anime data |
| `censors` | Ramun's censors and your own |
| `themes` | Put your own theme videos here, or choose another folder in **FILE → Choose Theme Directory** |
| `music` | Put music here to play in the background of lightning rounds and party games |
| `banners` | Your own banner images, which replace the built-in ones |
| `rules` | The rules shown on the scoreboard |
| `youtube` | YouTube videos you've added |

## Questions

Open an [issue](https://github.com/ualkotob/guess-the-anime-playlist-tool/issues), or message me (Ramun_Flame) on Discord.
