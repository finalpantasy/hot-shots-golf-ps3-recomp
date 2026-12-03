# FAQ

Short answers. The full guide is [INSTALL.md](INSTALL.md).

## Is this legal?

The release zip holds no game code, no game data and no licenses. The launcher exe embeds the public PS3 decryption keys it needs to read your files. The port needs your own copy of the game, and you must own it. The project's code is MIT licensed. The game belongs to Sony and Clap Hanz, and this project has no connection to either company. Whether you may make a personal working copy of a game you own depends on your country. This is not legal advice.

## What do I need?

Windows 10 or 11 on x86-64, a D3D12 graphics card, about 4 GB of free disk space for the US game alone and up to about 10 GB for both editions (the peak, counting downloads; setup checks the space itself and says how much it needs), and an internet connection for setup. From your own copy of the game you need two files: the 1.00 `.pkg` and the `.rap` license. For the Ultimate Edition alone, a dump of the Asia or Japanese disc also works. [Get your game files](INSTALL.md#get-your-game-files) explains both. The project cannot supply them, does not link to downloads and will not help you find them.

## Which copy of the game works?

For both editions, the US PSN download, World Invitational, `NPUA80864`. The Ultimate Edition uses the Japanese updates, which setup downloads for you, on top of base game data from that copy.

If you own the Asia disc (`BCAS20276`) or the Japanese disc (`BCJS30089`), a dump of it sets up the Ultimate Edition alone, with no `.rap`. The Asia disc was tested and gives English text. The Japanese disc is untested and its text stays mostly Japanese. See [Ultimate Edition from a disc](INSTALL.md#ultimate-edition-from-a-disc).

The Europe copy (`NPEA00424`) and the Asia PSN copy (`NPHA80248`) cannot be used. The table is in [Which copy you need](INSTALL.md#which-copy-you-need).

## Windows says it protected my PC, or removed a file. Is the download safe?

The programs are not code-signed, so SmartScreen warns about them. Check the zip against the `.sha256` file on the release page, then use More info, Run anyway. If Defender quarantined a file, restore it and exclude only the game folder. Steps are in [Windows warnings](INSTALL.md#windows-warnings).

## Setup stopped. What now?

Read the message in the Set up box. Most say what to do: free disk space, pick a folder you own, move the folder closer to the drive root, add a missing file. [The message table](INSTALL.md#when-it-does-not-start) lists them all. If it says `Setup did not finish last time. Run Set up again.`, run setup again with the same folder. Finished downloads are kept. Setup also saves its output to `logs\setup-<date-time>.log`.

## The game crashes or closes.

If the game closes within 20 seconds of Save and Play, the launcher shows a dialog with the exit code and the last lines the game printed. Press **Copy diagnostics** in it (or in the "Need help?" row at the bottom of any tab) and paste the text into an [issue](https://github.com/finalpantasy/hot-shots-golf-ps3-recomp/issues/new/choose). Attach the newest `logs\run-*.log` if you can. The port was developed on one high-end Windows 11 PC. AMD and Intel graphics cards have not been tested.

## Does my controller work?

Xbox-style controllers (XInput) and the keyboard work today. A PlayStation controller works through Steam Input or DS4Windows, which present it as an XInput pad. The button map is in the README.

## Where are my saves?

In the install folder, with everything else: `savedata`, `hdd0`, `hdd1`, `cache` and `logs`. A save profile has its own folder under `profiles\<name>\<edition>\savedata`. Deleting the install folder removes all of it, so copy `savedata` and `profiles` first if you want to keep them.

## How do I update?

The launcher checks GitHub once a day and offers the new version with **Update now**. It checks the download's hash and replaces program files only. Your game files, saves and settings are not touched. **Check for updates** asks right away. Or download the new zip yourself and replace the program files.

## Does online play work?

Not yet: the online modes do not work in this port.

## Does it run on Steam Deck or Linux?

Not tested. The port is a Windows program that needs a D3D12 graphics card.
