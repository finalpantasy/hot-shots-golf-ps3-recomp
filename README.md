# Hot Shots Golf: World Invitational PC Port (Everybody's Golf 6 for Windows, PS3 Static Recompilation)

A native PC (Windows) port of the PS3 game Hot Shots Golf: World Invitational (US, `NPUA80864`; Everybody's Golf 6 in Europe and Australia; Minna no Golf 6, みんなのGOLF 6, in Japan), made by statically recompiling the PS3 executable to x86-64 with [ps3recomp](https://github.com/sp00nznet/ps3recomp). It is a recompilation, not an emulator: no PS3 emulator runs underneath it. It plays at 4K and ultrawide resolutions and offers opt-in frame rates up to 240 FPS on the course.

**It is playable.** The port targets the official update 1.03, with the Ultimate Edition as a second build. It boots, shows the menus and plays full rounds with a keyboard or an Xbox-style controller. It runs at any resolution, including 1440p and 4K, with ultrawide support, HD texture packs and opt-in frame rates up to 240 FPS on the course, and an Ultimate Edition (the Japanese 1.27 build with English text). Intro and replay movies play through the video decoder built into Windows.

## Start here

**What you need.** Windows 10 or 11 (64-bit), a D3D12 graphics card, and your own copy of the game: the US PSN download, `NPUA80864`, as two files, the 1.00 `.pkg` and its `.rap` license. The game's code and data belong to Sony and Clap Hanz. This project distributes no game files, cannot supply them, does not link to downloads and will not help you find them.

**Where to start.**

1. Download the zip from the [latest release](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/releases/latest) and unzip it to a folder you own (not Program Files).
2. Not sure what the `.pkg` and `.rap` are, or which copy works? Read [Get your game files](docs/INSTALL.md#get-your-game-files).
3. Run `HotShotsGolfLauncher.exe` and use its Set up tab. It downloads the free updates from Sony's server itself.
4. Windows may warn that it protected your PC, because the programs are not code-signed: see [Windows warnings](docs/INSTALL.md#windows-warnings). Questions are answered in the [FAQ](docs/FAQ.md).

[Playing](#playing) has the details. The zip includes the launcher and game programs; bring your own game files.

![The title screen at 3440x1440 with the expanded ultrawide view, showing Ver.1.03](docs/images/title-ultrawide-2026-11-22.png)

![Hole 1 of Maple Leaf Golf Club at 2560x1440 with an HD texture pack: the golfer, swing gauge and HUD](docs/images/hole1-tee-shot-1440p-2026-11-22.png)

![A bunker shot on hole 1 at 2560x1440](docs/images/hole1-bunker-1440p-2026-11-22.png)

![The tee on hole 1 at 3440x1440 with the expanded ultrawide view](docs/images/tee-ultrawide-2026-11-22.png)

![Select Character at 3440x1440 with the expanded ultrawide view](docs/images/character-select-ultrawide-2026-11-22.png)

![Select Character at 16:9](docs/images/character-select-2026-11-22.png)

Captured from the current build: the 1440p and 16:9 shots on 2026-11-22, the ultrawide shots on 2026-11-21. The 1440p course shots use an HD texture pack built from the owner's own game files.

## Ultimate Edition: rare characters and the capsule machine

The Ultimate Edition (the Japanese 1.27 build with English text) adds a launcher setting, **Unlocks**, with three modes:

- **Original:** the game's own progression, unchanged.
- **Grind:** earn capsule tickets by playing Challenge mode, then spend them in the game's own capsule machine (the Japanese rare-character gacha). The machine is restored for offline play: press Triangle in the offline Shop.
- **Unlock all:** the 15 rare characters at 7 stars, with their gacha outfits.

In Grind mode, Challenge results pay tickets for placement, holes, first wins and under-par scores. Easier and repeated events pay less. 12 points make one ticket, and the launcher's ticket rate can be 0.5x, 1x or 2x. After a round that pays, the results panel shows Ticket Pts and Tickets next to Score and Points, in the game's own font. The Shop help bar shows the capsule machine button and your ticket count. Capsule odds are 72% blue, 20% purple and 8% red, and a red is guaranteed after 25 draws without one. Duplicates fill a rarity gauge; once every character is maxed, tickets turn into shop points. Each unlock mode keeps its own save folder.

The capsule screens, name plates and 1st, 2nd and 3rd place ordinals are in English.

![Select Character in the Ultimate Edition with the rare Yuna in her gacha outfit, 7-star stats and a Gauge Shot preview](docs/images/ultimate-rare-yuna-character-select-2026-11-24.png)

![Rare Yuna in her gacha outfit teeing off on hole 1 in the Ultimate Edition](docs/images/ultimate-rare-yuna-round-2026-11-24.png)

![The capsule machine's odds table in English, showing each rare character, its rarity stars, the chance in percent and the 1-Spin and 10-Spin buttons](docs/images/ultimate-capsule-machine-odds-2026-11-24.png)

![Four capsule machine result screens: a new 3-star character, a duplicate, the rarity gauge filling and another new character, all with English name plates](docs/images/ultimate-capsule-get-screens-2026-11-24.png)

![The Rare Character List screen after a draw, showing collected characters with stars and unknown ones as question marks](docs/images/ultimate-rare-character-list-2026-11-24.png)

![The round results panel in Grind mode: Score and Points on the left, Ticket Pts and Tickets on the right in the game's font](docs/images/ultimate-grind-results-ticket-points-2026-11-24.png)

![The offline Shop in Grind mode, with the help bar showing the Triangle button for the capsule machine and the ticket count](docs/images/ultimate-shop-capsule-machine-hint-2026-11-24.png)

Captured from test runs of the Ultimate Edition on 2026-11-24.

## Status

This table describes the current release, v0.4.5. Game version and features are as of that release.

| Area | State |
| --- | --- |
| Game version | Official US 1.03 (`Ver.1.03` on the title screen). Ultimate Edition: Japanese 1.27 with English text, built from your own US copy (or an Asia or Japanese disc dump) and the JP updates; some online-only lobby textures stay Japanese |
| Boot, menus, rounds | Work. Full rounds play from the title through the leaderboard |
| Resolution | Any size from 160 to 16384 px, including 1440p and 4K. `--aspect fit` keeps 16:9 with black bars; `--aspect expand` widens the view for ultrawide screens |
| HD textures | `--tex-dump`, `--tex-replace` and `tools/make_hd_pack.py` build and load replacement packs. No pack is included |
| Frame rate | 30 by default. Opt-in 60, 120, 144, 165, 180, 240, Unlocked or Match monitor on the course (`HSG_FPS`), with a vsync toggle, in both editions. Frames are interpolated; game logic stays at 30 Hz. Menus stay at 30 and the swing gauge runs at 60. Per-step timing is verified; sustained rates above 30 FPS are not yet measured |
| Shadows | Opt-in sharper shadow maps (`RSX_SHADOW_SCALE`) |
| Timing and stability | 59.94 Hz timing, cuts to shader-compile stutter, and no "Not Responding" freezes during render stalls |
| Ultimate unlocks | Launcher setting for the Ultimate Edition: Original, Grind (earn capsule tickets in Challenge mode, spend them in the offline capsule machine) or Unlock all (15 rare characters at 7 stars with gacha outfits). English capsule screens and name plates; ticket rate 0.5x, 1x or 2x; separate saves per mode. Ticket totals appear on the round results panel and the Shop help bar |
| Launcher | `HotShotsGolfLauncher.exe`: a standalone settings window with an edition picker, Ultimate data setup, Unlocks mode and ticket rate, HD texture option and save profiles. No Python needed. Settings are in `hsg_settings.json`. Setup and game logs go to `logs/`, and the window has Copy diagnostics and Open logs folder buttons |
| Input | Xbox-style controllers (XInput) and the keyboard. PlayStation pads work through Steam Input or DS4Windows |
| Audio | The mixer produces sound |
| Intro and replay movies | Play (Windows H.264 decoder). `HSG_MOVIES=0` skips them |
| Known gaps | First-time shader compiles still pause on a cold cache. Some visuals have not been compared with a real PS3. Online play does not work. Steam Deck, Linux, and AMD and Intel graphics cards are untested. The console-license, Japanese PSN (`NPJA00086`) and Japanese disc (`BCJS30089`) setup routes have not been tried with real files |

Details and evidence are in [docs/STATUS.md](docs/STATUS.md), [docs/MODERN-PC-ROADMAP.md](docs/MODERN-PC-ROADMAP.md) and [docs/orchestration/STATE.md](docs/orchestration/STATE.md).

## Playing

The release zip (`HotShotsGolfRecomp-<version>-win64.zip`) holds the launcher and the game programs. It holds no game files. You need your own copy of the game, and you must own it.

**In the zip**

- `HotShotsGolfLauncher.exe`: a settings window that starts the game. It needs no Python.
- `HotShotsGolfRecomp.exe`: the US 1.03 game, about 264 MB, no extra DLLs.
- `ultimate/HotShotsGolfRecomp.exe`: the Ultimate Edition (Japanese 1.27 with English text).
- `fonts/`, `LICENSE`, `PLAYING.md`, `THIRD_PARTY_NOTICES.md` and `docs/` (`CLI.md`, `INSTALL.md`, `FAQ.md`).

**What you supply**

One folder holding two files from your own copy of the game: the `.pkg` for the 1.00 game and the game's `.rap` license. No RPCS3 and no PS3 firmware are needed. The launcher's Set up tab (or `HotShotsGolfLauncher.exe --setup <folder> .`) downloads the free official updates from Sony's update server and checks each against a pinned SHA-256, reads the packages by their contents, decrypts the 1.03 executable with your license, checks it against a known hash, and writes `EBOOT.elf`, `game/`, `dev_flash/` (free substitute fonts) and `hdd0/` next to the exe. [docs/INSTALL.md](docs/INSTALL.md) has the details, including [Get your game files](docs/INSTALL.md#get-your-game-files) (what the `.pkg` and `.rap` are, which copy works) and the table of [setup messages](docs/INSTALL.md#when-it-does-not-start). If something goes wrong, the launcher's **Copy diagnostics** and **Open logs folder** buttons and the logs in `logs/` are what to send with a bug report; short answers are in the [FAQ](docs/FAQ.md).

**Ultimate Edition.** Setup also downloads the Japanese disc game's updates 01.01 to 01.27 (1.73 GB) and builds the game data from your US base game and those updates, and decrypts and checks the Japanese 1.27 program. If you own the Asia disc (`BCAS20276`) or the Japanese disc (`BCJS30089`), a dump of it can stand in for the US copy and sets up the Ultimate Edition alone, with no `.rap`; see [Ultimate Edition from a disc](docs/INSTALL.md#ultimate-edition-from-a-disc). The Japanese disc route is untested. `PLAYING.md` in the zip has the steps, and [docs/CLI.md](docs/CLI.md) lists the launcher options.

**Start the game**

1. Unzip the release, then run setup as above.
2. Double-click `HotShotsGolfLauncher.exe`, pick the edition, check the settings, and press Save and Play. You can also run the exe with flags, for example:
   `HotShotsGolfRecomp.exe --elf EBOOT.elf --game-dir game --dev-flash dev_flash --width 1920 --height 1080 --aspect fit`
   All flags are in [docs/CLI.md](docs/CLI.md).
3. Saves, caches and logs stay in this folder (`hdd0`, `hdd1`, `savedata`, `cache`, `logs`). Delete the folder to remove everything.

**Options**

- Resolution: any size, including 1440p and 4K. `--aspect fit` keeps 16:9 with black bars. `--aspect expand` widens the view for ultrawide screens.
- Frame rate: pick 60 up to 240, Unlocked or Match monitor in the launcher (`HSG_FPS`). This applies on the course only. Game logic stays at 30 and menus stay at 30 FPS.
- HD textures: tick the option in the launcher or pass `--tex-replace <folder>`. Build a pack from your own game with `--tex-dump` and `tools/make_hd_pack.py` (repository). No pack is included.
- Save profiles: a separate save folder per profile and edition.
- Ultimate Edition unlocks: Original, Grind or Unlock all, with a ticket rate of 0.5x, 1x or 2x (see [Ultimate Edition: rare characters and the capsule machine](#ultimate-edition-rare-characters-and-the-capsule-machine)).
- Sharper shadows are opt-in (`RSX_SHADOW_SCALE=2` to `4`).

**Needs.** Windows 10 or 11 on x86-64, a D3D12 GPU, and about 4 GB of free disk space for the game files, saves and caches. No minimum CPU, GPU or RAM has been tested; it was developed on a high-end Windows 11 PC. The first run on a new shader cache pauses while shaders compile.

**Known gaps.** First-time shader compiles can still pause on a cold cache. Some visuals have not been compared with a real PS3. Online play does not work. Steam Deck, Linux, and AMD and Intel graphics cards have not been tested.

## Controls

| PS3 | Controller (XInput) | Keyboard |
|---|---|---|
| Cross, Circle, Square, Triangle | A, B, X, Y | Z, X, A, S |
| L1, R1 | LB, RB | Q, W |
| L2, R2 | LT, RT | 1, 2 |
| Start, Select | Start, Back | Enter, Tab |
| D-pad and left stick | D-pad, left stick | Arrow keys |

The keyboard is used when no controller is connected, and only while the game window has focus.

## What is in this repository

- `port/`: the host program (`main.cpp`, CMake build) that links the lifted game code against the ps3recomp runtime.
- `tools/`: the pipeline runner and package inventory script.
- `pipeline.toml`, `config/`: the staged, hash-locked pipeline (analyze, SPU, lift, build) and the pinned inputs.
- `patches/runtime/`: fixes to ps3recomp found while porting this game, as patch files against commit `ae92407`.
- `docs/`: status, process and research notes.

## What is not in this repository

No game files. No packages, no decrypted executables, no assets, no licenses, no lifted game code, no shader microcode. The launcher exe embeds the public PS3 decryption keys. You supply your own copy of the game, and the pipeline generates everything else on your machine.

## Game version

The port targets the official 1.03 executable (`pipeline-1.03.toml`). An older profile for a third-party fixed 1.02 executable is still in the repository (`pipeline.toml`) but is not the supported build.

## Building

Most players should use the release zip. To build it yourself you need Windows 10 or 11 on x86-64, a D3D12 GPU, Python 3.11 or newer, LLVM-MinGW, CMake, Ninja, about 10 GB of disk space, and your own game packages.

1. Clone this repository and place ps3recomp at `external/ps3recomp`, checked out at `ae92407bb1d899e3d32143e360fe6e6d4d8fa1b5`.
2. Apply every patch in `patches/runtime/` to it with `git apply`.
3. Put LLVM-MinGW at `external/llvm-mingw` and create a Python environment at `.venv`.
4. Extract your packages into `work/` as described in [docs/recomp-process.md](docs/recomp-process.md).
5. Run the pipeline for the official 1.03 profile:

```bash
.venv/Scripts/python.exe tools/recomp_pipeline.py --config pipeline-1.03.toml analyze spu lift build
```

The lift writes about 2.3 GB of C++ and the first build takes a long time. Later runs skip stages whose inputs have not changed. The executable is written to `build/official-1.03/`.

## Project goals

1. Ready-to-run executables with a standalone settings launcher. Players do not build anything.
2. Portable by default. Every file stays in the executable's folder, so deleting the folder removes the game.
3. A command-line flag for every setting. See [docs/CLI.md](docs/CLI.md).

## Credits

- [ps3recomp](https://github.com/sp00nznet/ps3recomp) by sp00nznet: the lifter and runtime this port is built on.
- Hot Shots Golf: World Invitational was developed by Clap Hanz and published by Sony Computer Entertainment. This project has no connection to either company.

## License

The code in this repository is MIT licensed. See [LICENSE](LICENSE). The game is not covered by that license and is not distributed here. Other software this project uses or bundles (ps3recomp, the M PLUS 1p font, and the libraries inside the launcher exe) keeps its own license: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
