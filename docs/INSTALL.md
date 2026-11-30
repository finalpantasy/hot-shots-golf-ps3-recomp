# Installing the PC port (US 1.03)

This guide takes you from your own game packages to a running game. It covers the release zip and the US 1.03 build. The Ultimate Edition reuses most of these files; its extra steps are in `PLAYING.md` in the zip.

You must own the game. The zip holds no game files, keys or licenses, and this project cannot give you any.

## What you need

| Item | What it is |
| --- | --- |
| The release zip | `HotShotsGolfRecomp-<version>-win64.zip` from the [releases page](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/releases) |
| The 1.00 game package | The `.pkg` for Hot Shots Golf: World Invitational, US, `NPUA80864` |
| The 1.01, 1.02 and 1.03 update packages | `UP9000-NPUA80864_00-0000111122223333-A0101-V0100-PE.pkg`, then `A0102`, then `A0103` |
| The game's license file | `UP9000-NPUA80864_00-0000111122223333.rap`, from your own purchase |
| PS3 firmware | `PS3UPDAT.PUP` |
| RPCS3 | Only to decrypt one file (step 3). The port does not run on RPCS3 |

The 1.00 to 1.03 executables are all encrypted with the game's license. The port runs only the decrypted 1.03 executable, `EBOOT.elf`, and it refuses any other file. That is why the license file is needed. Without it you cannot make `EBOOT.elf`.

## The finished folder

When you are done, the folder looks like this:

```
HotShotsGolfLauncher.exe
HotShotsGolfRecomp.exe
EBOOT.elf                      step 3, the decrypted 1.03 executable
game/                          step 2, the 1.00 base game
  PARAM.SFO
  USRDIR/
dev_flash/                     step 4, firmware (fonts)
  data/font/SCE-PS3-RD-R-LATIN2.TTF
hdd0/game/NPUA80864/USRDIR/    step 5, optional, data from updates 1.01 and 1.02
```

## Steps

1. **Unzip the release** to a folder you can write to, for example `D:\Games\HotShotsGolf`. Not `Program Files`: the game keeps its saves, caches and logs in this folder.

2. **Extract the base game.** Open PowerShell in that folder and run:

   ```powershell
   .\HotShotsGolfLauncher.exe --pkg-extract "<path to the 1.00 .pkg>" game | Out-String
   ```

   This writes `game\PARAM.SFO` and `game\USRDIR\`. The launcher has the extractor built in, so you need no other tool for this step.

3. **Make `EBOOT.elf` with RPCS3.**
   1. In RPCS3, choose **File > Install Firmware** and pick `PS3UPDAT.PUP`.
   2. Choose **File > Install Packages/Raps/Edats** and pick your license file (`.rap`), the 1.00 package and the 1.01, 1.02 and 1.03 update packages, in that order.
   3. Choose **Utilities > Decrypt PS3 Binaries** and pick `dev_hdd0\game\NPUA80864\USRDIR\EBOOT.BIN` inside the RPCS3 folder. RPCS3 writes `EBOOT.elf` beside it.
   4. Copy that `EBOOT.elf` next to `HotShotsGolfRecomp.exe`.

   Check that it is the right file. In PowerShell, `Get-FileHash EBOOT.elf` must print `8CB18C2EC06C8A0ED2DE12D3DD3BDD09CAA36AF55D49C18A869DBAC0F52E140B`. A different hash means the file came from another version or is still encrypted: make sure the 1.03 update was installed before you decrypted.

4. **Copy the firmware fonts.** RPCS3 put the firmware in the `dev_flash` folder inside the RPCS3 folder in step 3.1. Copy that whole `dev_flash` folder next to `HotShotsGolfRecomp.exe`. The US build needs `dev_flash\data\font\SCE-PS3-RD-R-LATIN2.TTF`.

5. **Optional: add the 1.01 and 1.02 data.** These updates add Toro and Kuro and other content. Update 1.03 changes only the executable.

   ```powershell
   .\HotShotsGolfLauncher.exe --pkg-extract "<path to the A0101 .pkg>" upd101 | Out-String
   .\HotShotsGolfLauncher.exe --pkg-extract "<path to the A0102 .pkg>" upd102 | Out-String
   ```

   Then copy everything in `upd101\USRDIR\` into `hdd0\game\NPUA80864\USRDIR\`, then everything in `upd102\USRDIR\` over it. Leave out `EBOOT.BIN`. You can delete `upd101` and `upd102` afterward.

6. **Start the game.** Double-click `HotShotsGolfLauncher.exe` and press **Check**. If a file is missing, the window shows the path in red. When it shows OK, press **Save and Play**.

   You can also run the game without the launcher: double-click `HotShotsGolfRecomp.exe`, or pass flags, for example `HotShotsGolfRecomp.exe --width 2560 --height 1440`. All flags are in [CLI.md](CLI.md).

The first time you play, the game pauses now and then while it compiles shaders. Later runs reuse the compiled shaders.

## When it does not start

| Message | Fix |
| --- | --- |
| `Game files not found` | The message says which file is MISSING and where it looked. Recheck steps 2 and 3 |
| `Unsupported or unreadable EBOOT.elf` | The file is not the decrypted 1.03 executable. Recheck the hash in step 3 |
| `Unsupported title ID` | `game\PARAM.SFO` is not from the US game `NPUA80864` |
| The launcher says the firmware fonts were not found | Recheck step 4 |

Each run writes its output to `logs\run-<date-time>.log` next to the launcher. Attach the newest log when you report a problem.
