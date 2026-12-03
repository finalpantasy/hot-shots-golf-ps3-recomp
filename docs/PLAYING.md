# Playing Hot Shots Golf PC Port

This zip holds the launcher and two game programs. It holds no game files. You need your own copy of the game, and you must own it.

**In the zip**

- `HotShotsGolfLauncher.exe`: a settings window that starts the game. It needs no Python.
- `HotShotsGolfRecomp.exe`: World Invitational, US 1.03 (`NPUA80864`). About 264 MB, no extra DLLs.
- `ultimate/HotShotsGolfRecomp.exe`: Ultimate Edition, the Japanese 1.27 build with English text.
- `fonts/`, `LICENSE`, `THIRD_PARTY_NOTICES.md` and `docs/` (`CLI.md`, `INSTALL.md`, `FAQ.md`), plus this file.

Keep the layout as it is: the launcher sits next to `HotShotsGolfRecomp.exe`, and the Ultimate exe stays in the `ultimate` folder. The launcher writes `hsg_settings.json` next to itself the first time you save.

## Start here

1. Unzip to a folder you can write to (not Program Files).
2. Put two files from your own copy of the game in one folder: the 1.00 game `.pkg` and the `.rap` license. [Get your game files](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/blob/main/docs/INSTALL.md#get-your-game-files) says what they are and which copy you need (the US PSN download, `NPUA80864`). This project cannot supply them. Setup downloads the free official updates from Sony's update server (0.32 GB, and 1.73 GB more for the Ultimate Edition). [docs/INSTALL.md](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/blob/main/docs/INSTALL.md) lists them. An RPCS3 folder with the game installed, or a game folder you unpacked yourself, works instead.
3. Double-click `HotShotsGolfLauncher.exe`. If Windows warns that it protected your PC, see [Windows warnings](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/blob/main/docs/INSTALL.md#windows-warnings). With no game installed it opens on the Set up tab. Pick that folder (or drag it onto the window, or onto the exe) and press Set up from my files. No RPCS3 and no PS3 firmware are needed.
4. Pick the edition at the top: World Invitational (US 1.03, the default) or Ultimate Edition.
5. Press Check. If a path is missing, the window shows it in red and will not start. Set it under Advanced or run setup again.
6. Press Save and Play.

Saves, caches and logs stay in this folder (`hdd0`, `hdd1`, `savedata`, `cache`, `logs`). Delete the folder to remove everything.

## Own the game on a PS3 console

If the game exists only on a real PS3, copy off the installed game folder (`dev_hdd0/game/NPUA80864`) or its `.pkg` files, plus the `.rif` and `act.dat` from `dev_hdd0/home/<user>/exdata`. Put them in the setup folder with the console ID (IDPS) as an `idps.bin` file, or type the 32 hex characters into the Console ID box on the Set up tab. The console's own tools show the ID. Setup uses these in place of a `.rap`. [docs/INSTALL.md](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/blob/main/docs/INSTALL.md) has the steps and the error messages.

## What setup builds

Setup reads each package by its contents, so file names do not matter, and it checks every decrypted program against a known hash. It writes these next to the launcher:

| Item | What it is |
| --- | --- |
| `EBOOT.elf` | The decrypted US 1.03 program, made from the 1.03 update with your `.rap`. The exe refuses any other file. |
| `game/` | The 1.00 base game: `PARAM.SFO` and `USRDIR/`. |
| `dev_flash/data/font/` | Fonts. Setup installs a free substitute (M PLUS 1p, SIL Open Font License). Point setup at your own `dev_flash` to copy the original fonts instead. |
| `hdd0/game/NPUA80864/USRDIR/` | The data from updates 1.01 and 1.02 (Toro, Kuro and the other 1.02 data). |
| `ultimate/data/` | Ultimate Edition only: the game data, and `eboot/jp127.elf`, the decrypted Japanese 1.27 program. |

The same step runs without a window: `HotShotsGolfLauncher.exe --setup "<folder with your .pkg and .rap files>" . | Out-String`.

## Updates

Once a day, at most, the launcher checks GitHub for a newer release. If there is one, a window shows the release notes with Update now, Later and Skip this version. Update now downloads the zip, checks its hash, and replaces only the program files. Your game files, saves, profiles and settings stay as they are, and the launcher restarts when it is done. Close the game first. Tick or clear "Check once a day" at the bottom of the window to switch the check on or off, or press Check for updates to ask right away.

## If something goes wrong

Setup saves everything it prints to `logs/setup-<date-time>.log`, and each game run saves `logs/run-<date-time>.log`. If setup stops before it finishes, the launcher says `Setup did not finish last time. Run Set up again.` and Save and Play will not start that edition until setup has finished. Run setup again with the same folder: finished downloads are kept.

At the bottom of every tab, under "Need help?", **Copy diagnostics** puts the launcher version, Windows version, GPU, setup state, your settings and the last lines of the newest logs on the clipboard, with your user name and home folder removed. **Open logs folder** opens `logs`. Paste the text into your message when you ask for help.

The messages setup can print, and what to do about each, are listed in [docs/INSTALL.md](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/blob/main/docs/INSTALL.md#when-it-does-not-start). Short answers are in the [FAQ](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/blob/main/docs/FAQ.md).

## Ultimate Edition setup

Setup builds it along with the US game unless you untick "Also set up the Ultimate Edition". It downloads the Japanese disc game's updates 01.01 to 01.27 (`BCJS30089`, no license needed), sorts them by version, extracts them, builds the Ultimate data with English text, decrypts the 1.27 program and checks it. If you already have those update packages, put them in the folder and setup downloads only the ones it lacks.

With no US copy, a dump of your own Asia disc (`BCAS20276`) or Japanese disc (`BCJS30089`) works as the base for the Ultimate Edition alone, with no `.rap`: put the folder that holds `PS3_GAME` in the setup folder. The Asia disc gives English text. The Japanese disc is untested and its text stays mostly Japanese. [Ultimate Edition from a disc](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/blob/main/docs/INSTALL.md#ultimate-edition-from-a-disc) has the details.

A full set of the Japanese PSN download's updates (`NPJA00086`) is accepted too, with its own `.rap`. That copy is untested. If its 1.27 program differs from the supported one, setup stops and prints the hash.

The English text is applied at build time from the translations bundled in the launcher. Some online-only lobby textures stay Japanese. The older steps (extract the updates yourself, then press the Ultimate setup buttons) still work, and the Ultimate setup tab has the same checks.

## Rare characters and the capsule machine (Ultimate Edition)

The Unlocks setting decides how the 15 rare characters open up. Each choice keeps its own save folder.

- Original (default): the game as shipped. Offline, the rare characters stay locked.
- Grind: play to earn tickets, then spend them at the capsule machine. Press Triangle in the Shop to open it. One ticket draws one capsule.
- Unlock all: every rare character and item is available from the start.

Grind pays points, and 12 points make one ticket:

- Tournament finish over 18 holes: 1st 10, 2nd or 3rd 6, 4th to 10th 3, 11th to 20th 1. Shorter events pay half.
- First win of each tournament pays +10 once. First win against each VS or Cosplay rival pays +20 once. A VS rematch win at your current tier pays 5.
- Under par adds 2, or 4 at five under or better.
- Events one tier below your current tier pay 25%. Lower tiers pay nothing. The same event played back to back pays 100%, then 50%, 25% and 10%.

Capsule odds: blue (1 to 3 stars) 72%, purple (4 to 6 stars) 20%, red (7 stars) 8%. After 25 draws without a red, the next draw is red. Duplicates fill a gauge that raises that character's stars. Once every rare character has 7 stars, each new ticket becomes 5,000 shop points.

After a round that paid, the results panel shows Ticket Pts and Tickets next to Score and Points. The Shop help bar shows how many tickets you hold. The Ticket rate setting (0.5x, 1x or 2x) scales all earning.

If you built the Ultimate data with v0.2.0, press the build button once more. That adds the English capsule machine labels and the results rows.

## Frame rates

Choices: 30 (stock), 60, 120, 144, 165, 180, 240, Unlocked and Match monitor, plus a vsync toggle. Both editions have all of them.

- Game logic stays at 30 Hz. The extra frames are interpolated.
- Course only. Menus stay at 30 FPS and the swing gauge runs at 60.
- Per-step timing was checked at every rate. Sustained frame rates above 30 have not been measured yet, so treat them as untested on your hardware.

## HD textures

Off by default. Tick "Use an HD texture pack", pick the folder, and set the memory cap if you want one. No pack is included. Build one from your own game with the texture dump option and `tools/make_hd_pack.py` from the repository.

## Save profiles

The game uses one save folder. A profile is its own save folder per edition, kept in `profiles/<name>/<edition>/savedata`. Default keeps your existing save folder. A new profile starts empty, or as a copy of the selected profile. Nothing is moved, and removing saves is always done by hand.

## Other options

- Resolution: any size, including 1440p and 4K. Aspect fit keeps 16:9 with black bars. Aspect expand widens the view for ultrawide screens.
- Sharper shadows are opt-in (`RSX_SHADOW_SCALE=2` to `4`).
- Command line: `HotShotsGolfLauncher.exe --edition ult --set fps=144 --print-command` prints the command without starting the game. `--run` starts the game from saved settings. All flags are in [docs/CLI.md](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/blob/main/docs/CLI.md).

## Controls

| PS3 | Controller (XInput) | Keyboard |
|---|---|---|
| Cross, Circle, Square, Triangle | A, B, X, Y | Z, X, A, S |
| L1, R1 | LB, RB | Q, W |
| L2, R2 | LT, RT | 1, 2 |
| Start, Select | Start, Back | Enter, Tab |
| D-pad and left stick | D-pad, left stick | Arrow keys |

The keyboard works when no controller is connected, and only while the game window has focus.

## Needs

Windows 10 or 11 on x86-64, a D3D12 GPU, and about 4 GB of free disk space for the US game alone and up to about 10 GB for both editions (the peak, counting downloads; setup checks the space itself and says how much it needs), for game files, saves and caches. No minimum CPU, GPU or RAM has been tested. The first run on a new shader cache pauses while shaders compile.

Movies play through the video decoder built into Windows. Windows N editions need the Media Feature Pack, or the movies are skipped. Set `HSG_MOVIES=0` to skip them anyway.

## Known gaps

- Online play does not work.
- First-time shader compiles can still pause on a cold cache.
- Some visuals have not been compared with a real PS3.
- Frame rates above 30 have not been measured over a full round.
- Ultimate Edition: the capsule machine background is black, and its poster sign stays Japanese. The ticket history screen only opens from the online lobby, so it cannot be reached.
