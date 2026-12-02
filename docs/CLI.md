# Command-line options

Run `HotShotsGolfRecomp [options] [path/to/EBOOT.elf]`.

Command-line flags take precedence over environment variables. Default paths start next to the executable or in the folder selected with `--build-dir`.

Options that take a value accept `--flag value` or `--flag=value`. Use the equals form when the value starts with `--`.
Explicit relative paths resolve from the launch directory. The process uses the build folder for internal relative paths.

On Windows, the launcher sets the game process's profile and temp paths under `<build dir>/cache/profile`. Windows and graphics drivers can still write system records outside the build folder.

| Flag | Environment | Default | What it does | Status |
|---|---|---|---|---|
| `--elf <file>` | none | `<game-dir>/USRDIR/EBOOT.elf` | PPU ELF to boot. A bare path with no flag does the same. | wired |
| `--build-dir <dir>` | none | Executable folder | Base folder for game discovery and runtime storage. | wired |
| `--game-dir <dir>` | `PS3_VFS_ROOT` | `<build dir>/game` or `<build dir>` | Game folder (VFS root). Holds `PARAM.SFO` and `USRDIR/`. | wired |
| `--hdd0 <dir>` | `PS3_HDD0_ROOT` | `<build dir>/hdd0` | Host folder for `/dev_hdd0`. | wired |
| `--hdd1 <dir>` | `PS3_HDD1_ROOT` | `<build dir>/hdd1` | Host folder for `/dev_hdd1`. | wired |
| `--savedata <dir>` | `PS3_SAVEDATA_ROOT` | `<build dir>/savedata` | Root for the save tree. | wired |
| `--dev-flash <dir>` | `PS3_DEV_FLASH` | `<build dir>/dev_flash` | Firmware folder. | wired |
| `--title <text>` | `PS3_TITLE` | `TITLE` from `PARAM.SFO` | Window caption. | wired |
| `--fullscreen` | none | off | Cover the primary monitor with a borderless window on Windows. | wired |
| `--windowed` | none | on | Start in a window. | wired (default) |
| `--width <px>` | none | 1280 | Render surface and windowed client width. | wired |
| `--height <px>` | none | 720 | Render surface and windowed client height. | wired |
| `--aspect <mode>` | `RSX_ASPECT` | `stretch` | `fit` centers a 16:9 image with black bars instead of stretching it. | wired |
| `--verbose <n>` | `PS3_VERBOSE` | 0 | Use 0 for normal logs or 1 through 9 to enable additional runtime diagnostics. | wired |
| `--rsx-shader-cache <dir or 0>` | `RSX_SHADER_CACHE` | `<build dir>/shader_cache_d3d12` | Windows D3D12 bytecode cache directory. A value of 0 disables disk caching. | wired |
| `--rsx-disp-tex <0 or 1>` | `RSX_DISP_TEX` | 1 | Sample the D3D12 display buffer as a texture on Windows. A value of 0 uploads from guest memory. | wired |
| `--rsx-disp-depth-tex <0 or 1>` | `RSX_DISP_DEPTH_TEX` | 1 | Sample the D3D12 display depth buffer as a texture. | wired |
| `--rsx-disp-depth-keep <0 or 1>` | `RSX_DISP_DEPTH_KEEP` | 1 | Preserve display depth across offscreen passes that use a separate depth surface. | wired |
| `--rsx-keep-display <0 or 1>` | `RSX_KEEP_DISPLAY` | 1 | Restore saved display color when a D3D12 batch starts without a guest color clear. | wired |
| `--rsx-vp-scale <0 or 1>` | `RSX_VP_SCALE` | 1 | Scale the guest viewport to the D3D12 backbuffer on Windows. | wired |
| `--rsx-flip-mark <0 or 1>` | `RSX_FLIP_MARK` | 1 | Present completed D3D12 draws at the flip marker on Windows. | wired |
| `--gcm-flip-wrap-wait <0 or 1>` | `GCM_FLIP_WRAP_WAIT` | 1 | Wait for the RSX walker when the flip command buffer wraps. | wired |
| `--gcm-fifo-kick <0 or 1>` | `GCM_FIFO_KICK` | 1 | Wake the frame clock on a FIFO kick. Set to 0 to wait 4 ms between checks. | wired |
| `--rsx-full-split <0 or 1>` | `RSX_FULL_SPLIT` | 1 | Submit full D3D12 batches that contain display draws on Windows. | wired |
| `--rsx-vs-memo <0 or 1>` | `RSX_VS_MEMO` | 1 | Reuse recently decoded vertex shader slots. | wired |
| `--rsx-pso-reuse <0 or 1>` | `RSX_PSO_REUSE` | 1 | Reuse pipeline state from the render prepass. | wired |
| `--rsx-tex-memo <0 or 1>` | `RSX_TEX_MEMO` | 1 | Reuse texture lookups within a frame. | wired |
| `--rsx-srv-dedup <0 or 1>` | `RSX_SRV_DEDUP` | 1 | Reuse matching shader resource descriptor tables. | wired |
| `--rsx-vtx-fast <0 or 1>` | `RSX_VTX_FAST` | 1 | Use the per-draw vertex fetch plan. | wired |
| `--rsx-strip-ix <0 or 1>` | `RSX_STRIP_IX` | 1 | Use indices for triangle strips, fans, and polygons. | wired |
| `--rsx-async-pso <0 or 1>` | `RSX_ASYNC_PSO` | 0 | On a cold shader cache, skip a draw while a worker builds its pipeline instead of waiting for it. Fewer pauses, but objects can be missing for a few frames. | wired |
| `--rsx-render-scale <25–100>` | `RSX_RENDER_SCALE` | 100 | Render at this percent of the window size in each dimension, then stretch the image to the window. At 50, a quarter of the pixels are drawn. For weak GPUs; the image is softer. | wired |
| `--rsx-prof <0–2>` | `RSX_PROF` | 0 | D3D12 timings. Use 1 for a summary or 2 for a breakdown. | wired |
| `--rsx-speed-check <n>` | `RSX_SPEED_CHECK` | 0 | Compare optimized and original draw results. For vertex and strip checks, sample one in every n. Use with `--rsx-prof` to see the counts. | wired |
| `--mute` | `PS3_MUTE` | off | Silence Windows audio output. Mixing and WAV capture stay active. | wired |
| `--audio-wav <file>` | `AUDIO_WAV` | off | Record the mixed stereo audio as a 48 kHz floating-point WAV file. | wired |
| `--tex-dump <dir>` | `TEX_DUMP` | off | Save stable textures for HD pack creation. | wired |
| `--tex-replace <dir>` | `TEX_REPLACE` | off | Load matching PNG or DDS replacement textures. | wired |
| `--tex-replace-mb <MB>` | `TEX_REPLACE_MB` | 768 | GPU memory budget for replacement textures. | wired |
| `--jc-parallel <0–8>` | `JC_PARALLEL` | 4 | SPURS job-chain lanes. Values of 0 and 1 both select serial execution. | wired |
| `--pad-script-hold <polls>` | `PAD_SCRIPT_HOLD` | 40 | Positive number of pad polls to hold each scripted press. | wired |
| `--log <file>` | none | console | Save standard output and errors in one file. A bare name goes in `<build dir>/logs`. | wired |
| `--hidden` | none | off | Create a hidden window that cannot take focus on Windows. | wired |
| `--exit-after <sec>` | none | off | Quit cleanly (same path as the console's Quit Game) after this many seconds. | wired |
| `--help` | none | | Print the option list. | wired |
| `--version` | none | | Print the version. | wired |

`--fullscreen` and `--windowed` cannot be used together.

Relative `RSX_SHADER_CACHE` and `AUDIO_WAV` environment values resolve from the build folder. Relative `--rsx-shader-cache`, `--audio-wav`, `--tex-dump`, and `--tex-replace` arguments resolve from the launch directory. `--audio-wav` creates any missing parent directories and recording replaces a file at the selected path.

The local PS3 user's saves live in `dev_hdd0/home/00000001/savedata` under the save root. The older `PS3_GAMEDATA_ROOT` variable also works when no save root is specified.

The US font set uses `data/font/SCE-PS3-RD-R-LATIN2.TTF` under the firmware folder. `HotShotsGolfLauncher.exe --setup` installs a free substitute there, or copies the file from a firmware dump you point it at. The Ultimate build opens the same file.

## Game files

`HotShotsGolfLauncher.exe --setup <folder with your .pkg and .rap files> .` (an RPCS3 folder or an unpacked game folder works as the first argument too) puts the extracted US base game (`PARAM.SFO` and `USRDIR` from the 1.00 package) in the `game` folder next to the executable, and the decrypted `EBOOT.elf` for this build directly next to the executable. To lay them out by hand, use these locations. Without `--elf`, the executable looks for the ELF beside itself, then at `game/USRDIR/EBOOT.elf`. The game folder can also hold the disc layout under `PS3_GAME`, and with no `--game-dir`, `PARAM.SFO` and `USRDIR/EBOOT.elf` can sit directly next to the executable. When files are missing, the message says which one and where it looked.

The executable expects the US title ID `NPUA80864` in `PARAM.SFO`. On Windows it checks the ELF against the selected profile's SHA-256 in the project manifest before running the lifted code. Missing or incompatible startup files produce a setup message and exit code 1. A fresh Explorer console waits for Enter so the message stays visible.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Normal exit, `--help`, `--version`, or `--exit-after` |
| 1 | Startup failed because of game files, paths, or runtime initialization |
| 2 | Bad command-line option |

## Settings launcher

`HotShotsGolfLauncher.exe` is a settings window, so you do not have to type flags or environment variables. It needs no Python. Build it from the repository with `.venv/Scripts/python.exe tools/build_launcher.py` (needs PyInstaller; the result is `dist/HotShotsGolfLauncher.exe`). The same code runs from source with `python tools/hsg_launcher.py`.

Put it next to `HotShotsGolfRecomp.exe` (US 1.03). The Ultimate edition exe goes in an `ultimate` folder beside it.

- **Edition** (top of the window): World Invitational (US 1.03, the default) or Ultimate Edition (JP 1.27, English). Each edition has its own exe, EBOOT.elf, game, hdd0, hdd1, save and dev_flash paths under Advanced.
- **Display**: resolution, aspect mode, window mode (windowed, fullscreen or hidden).
- **Frame rate**: `HSG_FPS` choices and vsync. Both editions offer every rate (patches 0058, 0074; the JP 1.27 address set is patch 0075).
- **Unlocks** (Ultimate only; greyed out for US): Original (default), Grind (earn capsule tickets by playing; each ticket draws a rare character or a star) or Unlock all. Ticket rate 0.5x, 1x or 2x applies to Grind only. They set `HSG_UNLOCKS` and `HSG_TICKET_RATE`; the settings keys are `unlocks` and `ticket_rate`, so `--set HSG_UNLOCKS=grind --set HSG_TICKET_RATE=2` (or `--set unlocks=grind`) works with `--print-command`. Rare unlocks are written into the save, so with the Default profile Grind and Unlock all use their own save: `profiles/Default-grind/ult/savedata` and `profiles/Default-all/ult/savedata`. Original keeps your existing save folder. A named profile is used as picked, whatever the unlock setting. The window shows the save folder in use.
- **Textures**: tick "Use an HD texture pack" (off by default), pick the folder (`--tex-replace`) and the memory cap (`--tex-replace-mb`, default 768). The texture dump folder (`--tex-dump`) is here too.
- **Save profiles**: the game takes one save root (`--savedata`), so a profile is its own save root per edition, `profiles/<name>/<edition>/savedata` next to the settings file. hdd0 is shared. Default keeps your existing save folder, and nothing is moved or changed. A new profile starts empty, or is a copy of the selected profile. Removing saves is always done by hand.
- **Set up** (first tab; the window opens on it when no game is installed yet, and the other tabs say "Set up the game first" until it is): the one-step install. Pick the folder that holds your `.pkg` and `.rap` files (searched recursively), or drag a folder onto the window or onto `HotShotsGolfLauncher.exe`, and press "Set up from my files". The folder can also be an RPCS3 folder (or its `dev_hdd0`) with the game installed, or an unpacked game folder with `PARAM.SFO` and `USRDIR`; those supply the US game, and the Ultimate Edition's Japanese updates come from Sony's update server. It identifies each package by the content ID in its header and the title and version in its `PARAM.SFO`, not by file name, then extracts the 1.00 base to `game/`, lays the 1.01 and 1.02 data into `hdd0/game/NPUA80864/USRDIR/`, decrypts the newest `EBOOT.BIN` with your `.rap` into `EBOOT.elf` and checks its SHA-256, and installs fonts into `dev_flash/data/font/`. Updates the folder lacks (US 1.01 to 1.03, and the Japanese 01.01 to 01.27 when "Also set up the Ultimate Edition" is ticked) are downloaded from Sony's update server into `downloads/`, checked against pinned sizes and SHA-256s, and deleted after a successful setup; untick "Download the updates my folder lacks" (`--no-download`) to use only your own files. On the command line, `--edition auto` with downloads on sets up both editions when the plain 1.00 US game is there, and a failure in the Ultimate part then leaves the finished US install in place (exit code 0, the log names the problem). `--edition both` makes that failure an error. `HSG_PKG_SERVER` replaces the update server address (default `http://b0.ww.np.dl.playstation.net/tppkg/np/`); it is meant for tests. Every problem gets a plain line in the log that names the file and the fix, for example `Update 1.03 is missing: it holds the program` or `The .rap in your folder (name.rap) does not open this game's update`. "Your dev_flash (optional)" copies the original fonts from a firmware dump instead of installing the free substitute. The log view shows the same lines as the command line.
- **Ultimate setup**: builds the Ultimate game data (`tools/build_ultimate_data.py`, with `tools/jp127_english.py` and `translations/jp127/message_text.tsv`, all inside the exe) from your US base game, the extracted JP updates 01.01 to 01.27 and, optionally, the extracted US updates. It shows the log, has a dry run, and stops with a plain error when an input folder is missing. "Extract JP update PKGs" extracts a folder of update `.pkg` files into folders `01.01` .. `01.27`. This tab is for people who extract the updates themselves. The Set up tab does all of it from the packages.
- **Advanced**: paths, guest tweaks, mute and extra arguments. A blank path is found automatically (the grey text shows where) or means the default from the table above, and no flag is passed.

Press Check to see the exact command, or Save and Play to save and start the game. If the exe, the ELF, the base game's `PARAM.SFO` or the firmware fonts (`dev_flash/data/font`; for US 1.03 the file `SCE-PS3-RD-R-LATIN2.TTF`) are missing, the window shows the missing path in red and does not start. If the game closes with an error within 20 seconds of Save and Play, the launcher shows its exit code and the last lines it printed. Settings go in `hsg_settings.json` next to the launcher. Use Settings folder (or `--settings <file or folder>`) to keep the file elsewhere.

Setup writes two files you can read. `logs/setup-<date-time>.log` (the launcher keeps the newest 10) holds everything setup printed when it ran from the window (a `--setup` run on the command line prints to the console). `hsg_setup_state.json` in the install folder holds `{"state": "running", ...}` from the moment setup starts writing, and `{"state": "done", "finished": ..., "editions": [...]}` only after everything succeeded, including the fonts and the cleanup of downloads. A run that stops leaves `running`, and the launcher then reports `Setup did not finish last time. Run Set up again.`; an install with no such file (v0.4.3 or older) is judged by its files as before. `--setup` exits with code 0 on success. It exits with code 2 and a one-paragraph message, with no traceback, when it cannot finish: a required file is missing, or a file or disk problem such as a full disk, denied access or a path that is too long. The window's "Need help?" row has **Open logs folder** and **Copy diagnostics**.

Without a window (the exe is a Windows GUI program: use `| Out-String` in PowerShell, or `--out-file`, to see the text):

```
HotShotsGolfLauncher.exe --print-command                    # print the command and environment, do not start
HotShotsGolfLauncher.exe --run                              # start the game from the saved settings
HotShotsGolfLauncher.exe --print-command --edition ult --profile Alex --set fps=\"60\"
HotShotsGolfLauncher.exe --ultimate-setup --out D:/ultimate --base-dir <base game> --updates <jp updates> [--us-updates <dir>] [--dry]
HotShotsGolfLauncher.exe --pkg-extract <in.pkg> <out dir>
HotShotsGolfLauncher.exe --setup <folder with .pkg and .rap files, or an RPCS3 folder, or an unpacked game folder> <install dir> [--edition auto|us|ult|both] [--dev-flash <dir>] [--keep-staging] [--no-download] [--keep-downloads]
HotShotsGolfLauncher.exe --update [--check] [--yes] [--no-restart] [--install-dir <dir>]
HotShotsGolfLauncher.exe <folder>                           # opens the window on Set up with the folder filled in
```

`--update` asks GitHub for the release list and says whether a newer version exists. `--check` stops there. `--yes` downloads, verifies and installs it. `--no-restart` leaves the launcher closed afterwards. The window does the same check once a day, unless "Check once a day" is off (setting `update_check`). `update_last` holds the time of the last check and `update_skip` the release tag you chose to skip. `HSG_UPDATE_API` replaces the API address (default `https://api.github.com/repos/finalpantasy/hot-shots-golf-ps3-recomp`, which the launcher extends with `/releases`); it is meant for tests. Updates replace program files only. [INSTALL.md](INSTALL.md) lists what is never touched.

Experimental items are marked in the window:

- Guest tweaks (`HSG_TWEAKS=<file.json>`) come from patch 0059. They write game memory values while the title runs.
