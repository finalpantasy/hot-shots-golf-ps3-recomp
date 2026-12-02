# Installing the PC port

This guide takes you from your own game files to a running game. You need no RPCS3 and no PS3 firmware. The launcher reads your `.pkg` and `.rap` files and builds the install folder itself, in a few minutes.

You must own the game. The zip holds no game files, keys or licenses, and this project cannot give you any.

## What you need

Put all of these in one folder. Subfolders are fine, and extra files are ignored.

| Item | What it is |
| --- | --- |
| The release zip | `HotShotsGolfRecomp-<version>-win64.zip` from the [releases page](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/releases) |
| The 1.00 game package | The `.pkg` for Hot Shots Golf: World Invitational, US, `NPUA80864`. Its file name does not matter |
| The update packages | `UP9000-NPUA80864_00-0000111122223333-A0101-V0100-PE.pkg`, then `A0102` and `A0103`. Setup finds them by their contents, so renamed copies work too |
| The game's license file | `UP9000-NPUA80864_00-0000111122223333.rap`, from your own purchase |

The 1.03 executable is encrypted with the game's license. The port runs only the decrypted 1.03 executable, `EBOOT.elf`, and it refuses any other file. Setup decrypts it for you and checks it. Without the license file there is no `EBOOT.elf`.

## Steps

1. **Unzip the release** to a folder you can write to, for example `D:\Games\HotShotsGolf`. Not `Program Files`: the game keeps its saves, caches and logs in this folder.

2. **Run setup.** Double-click `HotShotsGolfLauncher.exe`, open the **Set up** tab, pick the folder that holds your packages and license, and press **Set up from my files**. The log shows each step. It takes a few minutes, mostly extracting the 3 GB base game.

   Or run it from PowerShell in the install folder:

   ```powershell
   .\HotShotsGolfLauncher.exe --setup "<folder with your .pkg and .rap files>" . | Out-String
   ```

3. **Start the game.** On the main tab press **Check**. If a file is missing, the window shows the path in red. When it shows OK, press **Save and Play**.

You can also run the game without the launcher: double-click `HotShotsGolfRecomp.exe`, or pass flags, for example `HotShotsGolfRecomp.exe --width 2560 --height 1440`. All flags are in [CLI.md](CLI.md).

The first time you play, the game pauses now and then while it compiles shaders. Later runs reuse the compiled shaders.

## What setup does

Setup reads each `.pkg` header and its `PARAM.SFO`, so it knows the game, the version and whether the file is the base game or an update, whatever the file is called. Then it:

1. Decrypts the newest `EBOOT.BIN` with your license into `EBOOT.elf`, and compares its SHA-256 with `8CB18C2EC06C8A0ED2DE12D3DD3BDD09CAA36AF55D49C18A869DBAC0F52E140B`. If it differs, setup stops and prints the hash it got.
2. Extracts the 1.00 base game into `game\`.
3. Copies the data from updates 1.01 and 1.02 into `hdd0\game\NPUA80864\USRDIR\`, 1.02 over 1.01. They add Toro and Kuro and other content. Update 1.03 changes only the executable.
4. Installs the fonts into `dev_flash\data\font\`.

When something is missing, setup says which file and what it is, for example: `The game's license file, UP9000-NPUA80864_00-0000111122223333.rap`. If a package is not complete or not a PS3 package, setup skips it and says so.

The finished folder:

```
HotShotsGolfLauncher.exe
HotShotsGolfRecomp.exe
EBOOT.elf                      the decrypted 1.03 executable
game/                          the 1.00 base game (PARAM.SFO, USRDIR/)
dev_flash/data/font/           fonts
hdd0/game/NPUA80864/USRDIR/    data from updates 1.01 and 1.02
```

## Fonts

A PS3 keeps its fonts in the firmware, which is not redistributable and which setup does not need. Setup installs a free substitute instead: M PLUS 1p, under the SIL Open Font License (the license text is installed beside the fonts). Its line spacing is set to match the original, so text keeps the game's size. The letters look a little different from the original Rodin face. Most menu text is part of the game's pictures, and the substitute only draws the plain text strips, such as the item descriptions at the bottom of menus.

If you have a firmware dump, point the **Your dev_flash** box (or `--dev-flash <folder>`) at its `dev_flash` folder, and setup copies the original fonts. A `dev_flash` that already holds `data\font\SCE-PS3-RD-R-LATIN2.TTF` in the install folder is left as it is.

## Ultimate Edition

Put the Japanese update packages for 01.01 to 01.27 in the same folder as the US files and run setup again. Setup then also builds the Ultimate Edition (the Japanese 1.27 program with English text). It needs the US base game too, and it needs every update from 01.01 to 01.27.

The 1.27 program is decrypted and checked the same way, against SHA-256 `D981EB7068076BEF9EDAC62C823201A010C0F33F692EF1ED35D8D948BCAB5960`. The Japanese PSN download (`NPJA00086`) is also accepted if you add its updates and its `.rap`. That copy has not been tested. If its decrypted program has a different hash, setup stops with a plain message and prints the hash, because the port runs only the supported program.

More about the Ultimate Edition is in `PLAYING.md` in the zip.

## When it does not start

| Message | Fix |
| --- | --- |
| Setup: `... is missing` | Add the file it names to your folder and run setup again |
| Setup: `not the supported US 1.03 one` | Setup printed the hash it got. Make sure the 1.03 update is in the folder and the `.rap` belongs to this game |
| Setup: `license file does not match` | The `.rap` is for another title. Use the one named `UP9000-NPUA80864_00-0000111122223333.rap` |
| `Game files not found` | The message says which file is MISSING and where it looked. Run setup again |
| `Unsupported or unreadable EBOOT.elf` | The file is not the decrypted 1.03 executable. Run setup again and check the hash it prints |
| `Unsupported title ID` | `game\PARAM.SFO` is not from the US game `NPUA80864` |

Each run writes its output to `logs\run-<date-time>.log` next to the launcher. Attach the newest log when you report a problem.

## Building the launcher from source

Developers only. The launcher needs Sony's public PS3 keys to decrypt `EBOOT.BIN`. They stay out of the repository: `python tools/make_keyfile.py` reads RPCS3's published `Crypto/key_vault.cpp` and writes `work/keys/ps3keys.json`, which git ignores. `python tools/build_launcher.py` embeds that file in the exe and stops with a message if it is missing. The release exe therefore holds the keys, and the source tree does not.
