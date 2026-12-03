# Installing the PC port

This guide takes you from your own game files to a running game. You need no RPCS3 and no PS3 firmware. You need two files from your own copy of the game. The launcher downloads the free official updates from Sony's update server and builds the install folder itself.

You must own the game. The zip holds no game files and no licenses, and this project cannot give you any. The launcher exe embeds the public PS3 decryption keys. [Get your game files](#get-your-game-files) says what the two files are and where an owner finds them. Short answers are in the [FAQ](FAQ.md). If Windows warns about the download, see [Windows warnings](#windows-warnings).

## Get your game files

Setup needs two files from your own copy of Hot Shots Golf: World Invitational.

| File | What it is | What it looks like |
| --- | --- | --- |
| The `.pkg` | The PS3 install package of the 1.00 base game, about 3.2 GB. Setup reads what is inside, so you can rename it | `UP9000-NPUA80864_00-0000111122223333-A0100-V0100-PE.pkg` |
| The `.rap` | The game's license, a 16-byte file. It unlocks the game's program | `UP9000-NPUA80864_00-0000111122223333.rap` |

Setup gets the free updates from Sony's server itself. Only these two files come from you.

**This project cannot supply these files. It does not link to downloads and will not help you find them.** Use only files from a copy you own. These are the owner routes:

1. **You already run the game in RPCS3.** The license is already on your disk, in RPCS3's `dev_hdd0\home\<user>\exdata` folder (the user folder is usually `00000001`). Point setup at the RPCS3 folder, at its `dev_hdd0` folder, or at `dev_hdd0\game\NPUA80864`. Setup reads the license and the installed game, and changes nothing in that folder. If the installed game is older than 1.03, setup downloads update 1.03. The Ultimate Edition also needs the plain 1.00 package or an unpacked 1.00 folder, see [Other things you can point setup at](#other-things-you-can-point-setup-at).
2. **You own it on a PS3 console.** Sign in to the PlayStation Network account that bought the game and re-download it from the console's purchase history (the download list). Then copy the game and its license files off the console and use the console route, [Own the game on a PS3 console](#own-the-game-on-a-ps3-console). That route has not been tried with files from a real console yet.
3. **You unpacked the game into a folder yourself.** Point setup at the folder that holds `PARAM.SFO` and `USRDIR` (or the `PS3_GAME` folder of a disc dump). Put the `.rap` inside it or beside it.

### Which copy you need

The US edition needs the **US PSN download, `NPUA80864`**. The Ultimate Edition can be built from that copy or from a dump of the Asia or Japanese disc. Each region sold its own copy under its own ID. Other copies, and what works today:

| Edition | ID | Works today |
| --- | --- | --- |
| US PSN (World Invitational) | `NPUA80864` | Yes, both editions. This is the copy the US edition needs |
| Asia disc (Everybody's Golf 6) | `BCAS20276` | The Ultimate Edition, in English. No `.rap` needed. See [Ultimate Edition from a disc](#ultimate-edition-from-a-disc) |
| Japan disc (Minna no Golf 6) | `BCJS30089` | The Ultimate Edition, untested (no dump was available to test with). Most text stays Japanese, because the Japanese disc has no English text to take it from |
| Europe (Everybody's Golf) | `NPEA00424` | No. Setup says it found the Europe copy and stops. Other regions cannot stand in for the US game |
| Asia PSN | `NPHA80248` | No. Same as Europe |
| Japan PSN | `NPJA00086` | Only its updates, for the Ultimate Edition: a full set of its 27 updates with its `.rap` is accepted (untested). Setup downloads the `BCJS30089` disc updates otherwise |

### If you still need a copy

Sony has said it will stop PS3 sales in the PlayStation Store in July 2027. People who already bought a game can still re-download it, and Sony says that will stay possible for the foreseeable future. Check Sony's own support pages for the current terms. This project can say no more than that.

## What you need

Put both files in one folder. Subfolders are fine, and extra files are ignored.

| Item | What it is |
| --- | --- |
| The release zip | `HotShotsGolfRecomp-<version>-win64.zip` from the [latest release](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/releases/latest) |
| The 1.00 game package | The `.pkg` for Hot Shots Golf: World Invitational, US, `NPUA80864`, about 3.2 GB. Its file name does not matter. See [Get your game files](#get-your-game-files) |
| The game's license file | `UP9000-NPUA80864_00-0000111122223333.rap`, from your own purchase. The file name does not have to match: setup tries every `.rap` in the folder. A game owned only on a PS3 console uses its `.rif`, `act.dat` and console ID instead, see below |
| An internet connection | For the updates, 0.32 GB for the US game and 1.73 GB more for the Ultimate Edition |

That is all. Setup downloads the updates the folder lacks, see [Updates from Sony's server](#updates-from-sonys-server). If you already have the update packages (US `A0101` to `A0103`, Japanese `01.01` to `01.27`), leave them in the folder: setup uses them and downloads only what is missing.

The 1.03 executable is encrypted with the game's license. The port runs only the decrypted 1.03 executable, `EBOOT.elf`, and it refuses any other file. Setup decrypts it for you and checks it. Without the license file there is no `EBOOT.elf`.

### Other things you can point setup at

The folder does not have to hold packages. Setup also takes either of these, and tells them apart by what is inside:

| You have | Point setup at | Notes |
| --- | --- | --- |
| A game already installed in RPCS3 | The RPCS3 folder, its `dev_hdd0` folder, or `dev_hdd0\game\NPUA80864` | Setup reads the license from `dev_hdd0\home\<user>\exdata`. If the installed game is older than 1.03, setup downloads update 1.03. RPCS3 itself is not needed, and setup changes nothing in that folder |
| A game folder you unpacked yourself | The folder that holds `PARAM.SFO` and `USRDIR` (or the `PS3_GAME` folder of a disc dump) | The `.rap` can sit inside it or beside it. Setup downloads the updates the folder lacks |

For the Ultimate Edition, setup downloads the 27 Japanese updates as separate packages, because its build layers them one at a time. An RPCS3 install of the Japanese updates merges them into one folder, so setup cannot use it. The Ultimate build also needs base game data: the plain 1.00 US game (the `.pkg` or an unpacked 1.00 folder), or a disc dump, see [Ultimate Edition from a disc](#ultimate-edition-from-a-disc). Given only an RPCS3 install with the US updates merged in, setup sets up the US game and says why it skipped the Ultimate Edition.

## Updates from Sony's server

Game updates are free. A PS3 downloads them from Sony's update server for anyone who starts the game, and RPCS3 does the same. These come from that server:

| Edition | Updates | Size |
| --- | --- | --- |
| US (World Invitational) | `NPUA80864` 1.01, 1.02, 1.03 | 0.32 GB |
| Ultimate Edition | `BCJS30089` (the Japanese disc game) 01.01 to 01.27 | 1.73 GB |

Each file is checked against a size and SHA-256 built into the launcher. They match Sony's own list for these updates. Sony's server answers only on plain HTTP, so this check is what protects you: a file that does not match is deleted and never used. An interrupted download resumes where it stopped the next time you run setup. Downloads go to the `downloads` folder in the install folder and are deleted after a successful setup, because the game does not need them. Pass `--keep-downloads` to keep them.

Nothing is downloaded until the files only you can supply are there: with no 1.00 game or no license, setup stops and names what is missing. Update 1.03 comes first, and setup checks that your license opens its program before it fetches the rest.

To use only your own files, untick **Download the updates my folder lacks** on the Set up tab, or pass `--no-download`. Each missing update is then named in the log. If Sony ever takes an update down, setup names the file so you can add it to the folder yourself.

## Own the game on a PS3 console

If your copy of the game lives only on a real PS3, you have no `.rap`. The console keeps the license as a `.rif` file plus an `act.dat`, and setup can use those with the console's own ID.

1. Copy the game off the console: either the installed game folder, `dev_hdd0/game/NPUA80864`, or its `.pkg` files.
2. Copy two files from the console's `dev_hdd0/home/<user>/exdata` folder: `UP9000-NPUA80864_00-0000111122223333.rif` and `act.dat`. Keep them together.
3. Get the console ID (IDPS) from the console's own tools. It is 16 bytes, saved as `idps.bin` or shown as 32 hex characters.
4. Put the `.rif`, `act.dat` and `idps.bin` in the folder you point setup at. Or leave `idps.bin` out and type the 32 characters into the Console ID box on the Set up tab, or pass `--idps <32 hex characters>` on the command line. You can also point setup at a copy of the whole `dev_hdd0` folder.

Setup then derives the same license key a `.rap` gives. If a `.rap` is also in the folder, setup uses the `.rap`. The `act.dat` must come from the console that made the `.rif`.

Setup stops with a plain message in these cases:

| Message | Fix |
| --- | --- |
| `act.dat is missing (it sits next to the .rif in exdata)` | Copy `act.dat` from the same exdata folder as the `.rif` |
| `Console license found but no console ID` | Put `idps.bin` in the folder, or type the ID |
| `The console ID does not open this act.dat` | The ID is wrong, or `act.dat` came from another console |
| `This .rif is for a different game (content ID ...)` | Use the `.rif` named `UP9000-NPUA80864_00-0000111122223333.rif` |

Treat the console ID like a password. Setup reads it on your PC only and never writes it into the install.

## Steps

1. **Unzip the release** to a folder you can write to, for example `D:\Games\HotShotsGolf`. Not `Program Files`: the game keeps its saves, caches and logs in this folder. Do not run the launcher from inside the zip: extract all files first. If Windows shows a warning when you start it, see [Windows warnings](#windows-warnings).

2. **Run setup.** Double-click `HotShotsGolfLauncher.exe`. With no game installed yet, it opens on the **Set up** tab with the folder box ready. Pick the folder that holds your game package and license, or drag that folder onto the window (or onto `HotShotsGolfLauncher.exe`), then press **Set up from my files**. The window shows each step, and setup also saves it to `logs\setup-<date-time>.log`. It takes a few minutes plus the download time: about 2 GB of updates, then extracting the 3 GB base game.

   Or run it from PowerShell in the install folder:

   ```powershell
   .\HotShotsGolfLauncher.exe --setup "<folder with your .pkg and .rap files>" . | Out-String
   ```

3. **Start the game.** When setup finishes, the window moves to the Display tab and says: `Setup finished. Pick an edition and press Save and Play.` Press **Check**. If a file is missing, the window shows the path in red. When it shows OK, press **Save and Play**.

You can also run the game without the launcher: double-click `HotShotsGolfRecomp.exe`, or pass flags, for example `HotShotsGolfRecomp.exe --width 2560 --height 1440`. All flags are in [CLI.md](CLI.md).

The first time you play, the game pauses now and then while it compiles shaders. Later runs reuse the compiled shaders.

## Windows warnings

The launcher and game programs are not code-signed, because a signing certificate costs money and this is a free hobby project. Windows may warn about them for that reason alone.

**SmartScreen, "Windows protected your PC".** Press **More info**, then **Run anyway**. It can appear once for the launcher and once for each game program. Windows shows it for any new, unsigned program.

**Check the download first.** Every release has a `.sha256` file next to the zip. In PowerShell:

```powershell
Get-FileHash .\HotShotsGolfRecomp-<version>-win64.zip -Algorithm SHA256
```

The hash it prints must equal the one in the `.sha256` file from the same release. If it differs, delete the zip and download it again. The launcher's own updater makes the same check before it unpacks anything.

**Windows Defender removed a file.** Open Windows Security, then Virus & threat protection, then Protection history. Find the file, open Actions and choose Restore (or Allow on device). If it keeps coming back, add an exclusion for the game folder only (Virus & threat protection settings, Manage settings, Exclusions), not for a whole drive. Another antivirus program has a similar restore and exclude option.

**Smart App Control.** On Windows 11 with Smart App Control switched on, Windows can block unsigned programs outright, with no Run anyway button. The choice is then yours: leave the port alone, or turn Smart App Control off in Windows Security under App & browser control. This project does not ask you to weaken your protection.

**Controlled folder access.** If Windows Security blocks setup from writing, pick an install folder outside Documents, Pictures and Desktop, or allow `HotShotsGolfLauncher.exe` under Ransomware protection.

## What setup does

Setup reads each `.pkg` header and its `PARAM.SFO`, so it knows the game, the version and whether the file is the base game or an update, whatever the file is called. Then it:

1. Decrypts the newest `EBOOT.BIN` with your license into `EBOOT.elf`, and compares its SHA-256 with `8CB18C2EC06C8A0ED2DE12D3DD3BDD09CAA36AF55D49C18A869DBAC0F52E140B`. If it differs, setup stops and prints the hash it got.
2. Extracts the 1.00 base game into `game\`.
3. Copies the data from updates 1.01 and 1.02 into `hdd0\game\NPUA80864\USRDIR\`, 1.02 over 1.01. They add Toro and Kuro and other content. Update 1.03 changes only the executable.
4. Installs the fonts into `dev_flash\data\font\`.

When something is missing, setup says which file and what it is, for example: `Update 1.03 is missing: it holds the program`. If a package is cut short or not a PS3 package, setup skips it and names it, and repeats the name at the end when the game needed that file.

With an RPCS3 or unpacked game folder, setup decrypts the `EBOOT.BIN` in that folder with the same keys and the same hash check, then copies the folder into `game\`. The update data is already merged into it, so there is no `hdd0\` layer.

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

Setup builds the Ultimate Edition (the Japanese 1.27 program with English text) along with the US game. It needs the US 1.00 game (or a disc dump, see [Ultimate Edition from a disc](#ultimate-edition-from-a-disc)) and every Japanese update from 01.01 to 01.27, which it downloads. The box **Also set up the Ultimate Edition** on the Set up tab is ticked by default; untick it to set up the US game alone, or pass `--edition us`. If the Ultimate part fails, for example because the connection drops during its 1.73 GB of downloads, the US game is still set up and ready, and the log says so. To add the Ultimate Edition later, run setup again with the same folder: finished downloads are kept.

The 1.27 program is decrypted and checked the same way, against SHA-256 `D981EB7068076BEF9EDAC62C823201A010C0F33F692EF1ED35D8D948BCAB5960`. It comes from the disc game's updates (`BCJS30089`), which need no license file. A full set of the Japanese PSN download's updates (`NPJA00086`) with its `.rap` is also accepted when the folder holds all 27 of them. That copy has not been tested. With only some of them, setup downloads the disc game's updates instead. If its decrypted program has a different hash, setup stops with a plain message and prints the hash, because the port runs only the supported program.

More about the Ultimate Edition is in `PLAYING.md` in the zip.

### Ultimate Edition from a disc

If you own the Asia disc (`BCAS20276`, Everybody's Golf 6) or the Japanese disc (`BCJS30089`, Minna no Golf 6), you can set up the Ultimate Edition from a dump of that disc, with no US copy and no `.rap`. A disc dump is a folder that holds `PS3_DISC.SFB` and a `PS3_GAME` folder, made from your own disc with a PS3 or a compatible Blu-ray drive. Point setup at that folder, or at a folder that holds it.

Setup reads the disc in place and changes nothing on it. It downloads the 27 Japanese updates as usual (1.73 GB) and builds the Ultimate data from the disc's files: hard links when the disc dump is on the same drive as the install folder, copies otherwise (about 3.1 GB more). With no US game in the folder, setup builds only the Ultimate Edition, and the launcher opens on it. The US edition stays unavailable: it needs the US PSN copy.

The Asia disc has English text, which the Ultimate Edition uses. It was tested from a disc-only folder through setup, character select and a full first hole in Challenge mode. The Japanese disc has not been tested, since no dump was available, and its text stays mostly Japanese: it has no English text to take, so only the strings in the project's own translation table become English. If both discs are in the folder, setup uses the Asia one. If the US game is in the folder too, setup uses the US game, as before.

## When it does not start

Setup keeps a log. Every run of setup writes `logs\setup-<date-time>.log` next to the launcher (everything the Set up box shows), and every game run writes `logs\run-<date-time>.log`. The newest 10 of each are kept. If setup stops, the Set up tab keeps its output, shows the path of the log, and the status line says `Setup did not finish. The output is on the Set up tab.`

**Setup did not finish.** Setup writes `hsg_setup_state.json` in the install folder: `running` when it starts, `done` when everything succeeded. If it stopped part way, the launcher treats the install as not ready and says `Setup did not finish last time. Run Set up again.` Run setup again with the same folder. Finished downloads are kept, so it picks up where it stopped. An install from v0.4.3 or older has no such file and works as before.

**Ask for help.** At the bottom of every tab, under "Need help?", press **Copy diagnostics**, then paste the text into your message. It holds the launcher version, Windows version, GPU, which editions are ready, the setup state, short hashes of the two programs, your settings and the last 40 lines of the newest run and setup logs. Your Windows user name and home folder are replaced with `<user>` and `%USERPROFILE%`. It holds no game files and no license. **Open logs folder** opens `logs` so you can attach a whole log. Read it before you post it: a log can still name folders you chose.

Setup exits with code 2 and a short message, with no Python error text, for any file or disk problem. Messages from setup, and what to do:

| Message | Fix |
| --- | --- |
| `No 1.00 game package found` | Add the base game `.pkg` (about 3 GB), or point setup at an RPCS3 or unpacked game folder. See [Get your game files](#get-your-game-files) |
| `The game's license file ... .rap is missing` | Add the `.rap` from your own purchase, or the console license files. See [Get your game files](#get-your-game-files) |
| `The .rap in your folder (...) does not open this game's update` | That `.rap` is damaged, or is for another game or region. Use the one from your own purchase of the US PSN copy, `NPUA80864`. The file name does not matter, and setup already tried every `.rap` in the folder |
| `None of the .rap files in your folder (...) open this game's update` | The same, for a folder with several `.rap` files. Add the right one |
| `Your license does not open the 1.03 program` | The `.rap` (or `.rif`) is not for `NPUA80864`. Nothing else was downloaded |
| `the license does not match it` | The `.rap` is damaged or from another game. Use the original 16-byte file |
| `Found NPEA00424 (Europe, Everybody's Golf) in your folder. That is not the US copy` | Setup found another region's game. The US edition needs the US PSN copy. The Ultimate Edition also builds from an Asia or Japanese disc dump. See [Which copy you need](#which-copy-you-need) |
| `Ultimate setup needs base game data` | Add the US 1.00 game `.pkg`, or a dump of the Asia or Japanese disc (the folder that holds `PS3_GAME`). See [Ultimate Edition from a disc](#ultimate-edition-from-a-disc) |
| `Could not download ... from Sony's update server` | Check the internet connection and run setup again. Finished downloads are kept, and a cut-off one resumes |
| `Sony's update server refused the request for ... (HTTP 403)` | Usually a network filter, a proxy or a region block. Open the address in the message in a web browser. If your network needs a proxy, set the `HTTP_PROXY` and `HTTPS_PROXY` environment variables before you run setup. Or put that update package in your folder yourself |
| `Sony's update server no longer has ...` | Put that update package in your folder yourself and run setup again |
| `Update 1.03 is missing: it holds the program` | Only with downloads switched off. Add `UP9000-NPUA80864_00-0000111122223333-A0103-V0100-PE.pkg`, or tick the download box. Updates 1.01 and 1.02 get the same message, with `A0101` and `A0102` |
| `Not enough free disk space for ...` | The message says how much to free. Free that much, or pick an install folder on a drive with more room |
| `The disk is full: setup could not write ...` | Free some space on that drive and run setup again. Finished downloads are kept |
| `Setup cannot write to ...: access was denied` | Pick an install folder you own: not `Program Files`, and not a OneDrive-protected or Controlled folder access folder. Or allow `HotShotsGolfLauncher.exe` in your antivirus. See [Windows warnings](#windows-warnings) |
| `The path ... is too long for Windows` | Move the install folder closer to the drive root, for example `C:\HotShotsGolf`, and run setup again |
| `Setup could not use ...` | The message ends with Windows' own error text. Check that the folder is not open in another program and that the drive is connected, then run setup again |
| `<file>.pkg is damaged or not a PS3 package` | The file is cut short or is not a PS3 package. Download it again, or take it out of the folder |
| `This RPCS3 folder has no Hot Shots Golf installed` | Install the game in RPCS3 (File, Install .pkg), or give setup the `.pkg` files |
| `not the supported US 1.03 one` | Setup printed the hash it got. Make sure the newest update is 1.03 and the `.rap` belongs to this game |
| `Game files not found` | The message says which file is MISSING and where it looked. Run setup again |
| `Unsupported or unreadable EBOOT.elf` | The file is not the decrypted 1.03 executable. Run setup again and check the hash it prints |
| `Unsupported title ID` | `game\PARAM.SFO` is not from the US game `NPUA80864` |

Messages from the launcher window, before setup starts or while it runs:

| Message | Fix |
| --- | --- |
| `The launcher is running from inside a zip file` | Unzip the whole folder (right-click the zip, then Extract All), then run the launcher from the unzipped folder |
| `Windows denied access to ...` | Pick a folder you own (not `Program Files`, not a OneDrive-protected or Controlled folder access folder), or allow the launcher in your antivirus |
| `The disk is full, so setup cannot write to ...` | Free some space and try again |
| `The path ... is too long` | Move the launcher folder closer to the drive root and run it from there |
| `Setup cannot write to ... (...)` | Before it starts, the window checks the folder with a test write. Fix the folder named in the message or pick another |
| `The download was cut off` or `The update server stopped answering` | Seen during Update now. Check the connection and try again. Nothing was replaced |
| `The update did not finish (...)` | Your saves and settings were not touched. Try again later |
| `The game stopped` | A dialog with the exit code and the last lines the game printed. Use **Copy diagnostics** and **Open logs folder** in it |

## Updates

At most once a day, the launcher asks GitHub for the list of releases. It reads the full release list, pre-releases included, and takes the newest version. If that version is newer than the launcher, a window shows the release notes with **Update now**, **Later** and **Skip this version**. The **Check once a day** box turns the check off, and **Check for updates** asks right away.

**Update now** downloads the zip and its `.sha256` file and compares the hash. If the hash differs, nothing is unpacked. Otherwise it replaces only program files: the two game executables, the launcher, the fonts, the docs and the license. It never touches `game\`, `hdd0\`, `hdd1\`, saves, profiles, `hsg_settings.json`, `EBOOT.elf`, the Ultimate data, `dev_flash\` or `logs\`. The old files are renamed aside first and put back if anything fails, for example when the game is still running. Then the launcher restarts. From a command line, `HotShotsGolfLauncher.exe --update` checks and `--update --yes` installs (see [CLI.md](CLI.md)).

## Building the launcher from source

Developers only. The launcher needs Sony's public PS3 keys to decrypt `EBOOT.BIN`. They stay out of the repository: `python tools/make_keyfile.py` reads RPCS3's published `Crypto/key_vault.cpp` and writes `work/keys/ps3keys.json`, which git ignores. `python tools/build_launcher.py` embeds that file in the exe and stops with a message if it is missing. The release exe therefore holds the keys, and the source tree does not.
