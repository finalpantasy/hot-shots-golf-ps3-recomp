#!/usr/bin/env python3
"""Hot Shots Golf PC recompilation: launcher (settings window, editions, profiles, Ultimate setup).

Small Tkinter GUI, standard library only. tools/build_launcher.py freezes it into one
Windows exe (HotShotsGolfLauncher.exe) so players need no Python.

    HotShotsGolfLauncher.exe                       open the settings window
    ... --print-command                            print the command and env, do not launch
    ... --run                                      launch from the saved settings
    --settings <file or folder>                    use another settings file or folder
    --exe <file>                                   override the exe of the chosen edition
    --edition us|ult  --profile NAME               override those two for this run
    --set key=value                                override any top-level setting (repeatable; unlocks=grind
                                                   or HSG_UNLOCKS=grind, ticket_rate=2 or HSG_TICKET_RATE=2;
                                                   value is JSON, else plain text)
    --out-file <file>                              also write the --print-command text there
    --ultimate-setup <args>                        run tools/build_ultimate_data.py (see its --help)
    --pkg-extract <in.pkg> <out dir>               extract a PS3 PKG (tools/pkg_extract.py)
    --setup <folder> <install dir> [--edition us|ult|both] [--dev-flash <dir>] [--idps <32 hex>]
            [--no-download] [--keep-downloads]     set up from your own 1.00 .pkg and .rap (or an RPCS3
                                                   folder, or an unpacked game folder), no RPCS3 and no
                                                   firmware; missing official updates are downloaded
                                                   from Sony's update server (tools/hsg_setup.py)
    --update [--check] [--yes] [--no-restart]      look for a newer release and install it (hsg_update.py)
    <folder>                                       a folder given as the only argument (drop it on the exe)
                                                   opens the Set up tab with it filled in

Editions (two separate game exes, each with its own paths):
  us   Hot Shots Golf: World Invitational (US 1.03). Exe next to the launcher, or
       build/official-1.03 in the repository.
  ult  Ultimate Edition (JP 1.27, English). Exe in ultimate/ next to the launcher, or
       A:/hsg-ultimate/build in the repository. Needs the data made by Ultimate setup.

Every launch writes the game's stdout/stderr to logs/run-<date-time>.log beside the
settings file (the newest 10 are kept), ending with the exit code.

Where each setting comes from (checked against the sources, nothing invented):
  Command-line flags: port/cli_options.cpp (parser and --help text) and docs/CLI.md.
  HSG_TWEAKS:         patches/runtime/0059-guest-tweaks.patch (libs/system/hsg_tweaks.c).
  HSG_FPS:            patches/runtime/0058 + 0074 (30 = off; 31..1000, "unlocked" or
                      "monitor" on the course; logic stays 30 Hz, frames interpolated).
                      The JP 1.27 program (Ultimate edition) has its own address set
                      (patch 0075, picked by libs/system/hsg_program.c).
  D3D12_VSYNC=0:      libs/video/rsx_d3d12_backend.c (present without vsync, tearing
                      allowed: for rates above the display's and VRR displays).
  HSG_DLC_EARN:       patches/runtime/0070 (DLC club/ball classes 3-4 sold in the shop;
                      on by default but only acts with PS3_NPDRM_STRICT=1;
                      "dlc_earn": false passes =0).
  --aspect expand:    patches/runtime/0055 (Hor+ ultrawide).
  --savedata <dir>:   save root; the local user's saves are <root>/dev_hdd0/home/00000001/savedata
                      (docs/CLI.md). A save profile is its own save root; hdd0 is not touched.
"""
import argparse
import copy
import json
import os
import re
import shlex
import hashlib
import platform
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time

FROZEN = bool(getattr(sys, "frozen", False))
SETTINGS_NAME = "hsg_settings.json"
EXE_NAME = "HotShotsGolfRecomp.exe"
US_FONT = "SCE-PS3-RD-R-LATIN2.TTF"   # the firmware font the US build opens (libs/font/cellFont.c)
if FROZEN:
    HERE = os.path.dirname(os.path.abspath(sys.executable))
    ROOT = HERE
    BUNDLE = getattr(sys, "_MEIPASS", HERE)
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
    ROOT = os.path.dirname(HERE)
    BUNDLE = HERE
    if HERE not in sys.path:
        sys.path.insert(0, HERE)

# Dev-tree locations (only used when they exist, and never for a frozen release).
DEV_ULT_DIR = "A:/hsg-ultimate"
DEV_ULT_EXE = DEV_ULT_DIR + "/build/" + EXE_NAME
DEV_JP_UPDATES = "A:/hsg-updates/x/BCJS30089"
DEV_US_UPDATES = "A:/hsg-updates/x/NPUA80864"

EDITIONS = {
    "us": "Hot Shots Golf: World Invitational (US 1.03)",
    "ult": "Ultimate Edition (JP 1.27, English)",
}
ED_KEYS = ["exe", "elf", "game_dir", "hdd0", "hdd1", "savedata", "dev_flash"]
DEFAULT_PROFILE = "Default"

# (label, width, height). Presets for the resolution list.
# Source: --width / --height, port/cli_options.cpp (accepted range 160..16384).
RESOLUTIONS = [
    ("1280x720", 1280, 720),
    ("1920x1080", 1920, 1080),
    ("2560x1440", 2560, 1440),
    ("3840x2160", 3840, 2160),
    ("3440x1440", 3440, 1440),
    ("5120x1440", 5120, 1440),
    ("Custom", 0, 0),
]
# Source: --aspect, port/cli_options.cpp line "stretch (default) or fit"; env RSX_ASPECT.
# "expand" = Hor+ ultrawide (patch 0055).
ASPECTS = ["stretch", "fit", "expand"]
EXPERIMENTAL_ASPECTS = set()
# Source: --windowed (default), --fullscreen, --hidden in port/cli_options.cpp.
WINDOW_MODES = ["windowed", "fullscreen", "hidden"]
# FPS: HSG_FPS (libs/system/hsg_fps.c, patches 0058 and 0074). "30 (stock)" exports
# nothing. Older settings files may hold "Default", "30" or "90"; they still work.
FPS_CHOICES = ["30 (stock)", "60", "120", "144", "165", "180", "240", "Unlocked", "Match monitor"]
FPS_STOCK = ("30 (stock)", "Default", "30", "")

# Graphics presets for weak PCs: flags added to the command line (docs/CLI.md).
# --rsx-render-scale draws fewer pixels and stretches them to the window (patch 0079);
# --rsx-async-pso skips a draw while its pipeline is built instead of pausing (patch 0078).
GRAPHICS_PRESETS = {
    "Standard": [],
    "Low": ["--rsx-render-scale", "67", "--rsx-async-pso", "1"],
    "Very low": ["--rsx-render-scale", "50", "--rsx-async-pso", "1"],
}


def fps_env(choice):
    """HSG_FPS value for a frame-rate choice, or None for the stock 30."""
    c = str(choice).strip()
    if c in FPS_STOCK:
        return None
    if c == "Unlocked":
        return "unlocked"
    if c == "Match monitor":
        return "monitor"
    if c.isdigit() and 30 < int(c) <= 1000:
        return c
    return None


# True since patch 0075 (HSG_FPS address set for the JP 1.27 program). False greys out the
# Ultimate edition's rates above 30; this one flag controls the env, warning and GUI controls.
ULT_FPS_SUPPORTED = True


UNLOCK_MODES = {"original": "Original", "grind": "Grind", "all": "Unlock all"}
UNLOCK_HELP = {
    "original": "Original: the game as shipped. Rare unlocks are earned the original way.",
    "grind": "Grind: earn capsule tickets by playing; each ticket draws a rare character or a star.",
    "all": "Unlock all: every rare character and item is available from the start.",
}
TICKET_RATES = ["0.5", "1", "2"]
TICKET_HELP = "Ticket rate: how fast tickets are earned in Grind (0.5x slower, 2x faster)."


def unlocks_mode(s):
    """The unlock mode that applies: only the Ultimate edition has one ('original' elsewhere)."""
    m = str(s.get("unlocks", "original")).strip().lower()
    if s["edition"] != "ult":
        return "original"
    return m if m in UNLOCK_MODES else "original"


def ticket_rate(s):
    """Ticket rate as '0.5', '1' or '2' (None when not valid). Accepts 2, 2.0, '2x'."""
    v = str(s.get("ticket_rate", "1")).strip().lower().rstrip("x")
    try:
        f = float(v)
    except ValueError:
        return None
    for r in TICKET_RATES:
        if f == float(r):
            return r
    return None


def fps_locked(s):
    """True when the frame-rate choice does not apply to the chosen edition."""
    return s["edition"] == "ult" and not ULT_FPS_SUPPORTED


def fps_effective(s):
    """HSG_FPS for the chosen edition: none while the JP 1.27 program ignores it."""
    return None if fps_locked(s) else fps_env(s["fps"])


DEFAULTS = {
    "edition": "us",
    "profile": DEFAULT_PROFILE,
    "profiles": [],           # names of extra save profiles (not "Default")
    "resolution": "1280x720",
    "width": 1280,            # used when resolution == "Custom"
    "height": 720,
    "aspect": "stretch",
    "window_mode": "windowed",
    "tex_enable": False,      # HD texture pack on/off (default off)
    "tex_replace": "",        # --tex-replace <dir>   (port/cli_options.cpp, patch 0047)
    "tex_replace_mb": 768,    # --tex-replace-mb      (docs/CLI.md default 768)
    "tex_dump": "",           # --tex-dump <dir>      (port/cli_options.cpp, patch 0047)
    "fps": "30 (stock)",      # HSG_FPS               (patches 0058, 0074)
    "graphics": "Standard",   # GRAPHICS_PRESETS      (patches 0078, 0079)
    "vsync": True,            # D3D12_VSYNC=0 when off (only with a rate above 30)
    "tweaks": "",             # HSG_TWEAKS=<json>     (patch 0059)
    "mute": False,            # --mute                (port/cli_options.cpp)
    "unlocks": "original",    # Ultimate only: HSG_UNLOCKS original|grind|all
    "ticket_rate": "1",       # Ultimate only: HSG_TICKET_RATE 0.5|1|2 (acts with grind)
    "dlc_earn": True,         # HSG_DLC_EARN=0 when off (patch 0070)
    "extra_args": "",         # free text, appended as-is (hides nothing that exists)
    # Ultimate setup (tools/build_ultimate_data.py). Blank = the default for this install.
    "ult_base": "",           # base game folder (PARAM.SFO + USRDIR): US 1.00, or an Asia/JP disc PS3_GAME
    "ult_updates": "",        # extracted JP updates 01.01 .. 01.27
    "ult_us_updates": "",     # extracted US updates 01.01 .. 01.03 (English source, optional)
    "ult_out": "",            # where the Ultimate data is built (game/ and hdd0/)
    "pkg_dir": "",            # folder of JP update .pkg files for the extractor
    "update_check": True,     # ask GitHub for a newer release once a day (tools/hsg_update.py)
    "update_last": 0,         # time of the last successful check (seconds since 1970)
    "update_skip": "",        # release tag the player chose to skip
    # Per-edition paths. Blank means "use the exe's default" (docs/CLI.md) unless found
    # automatically (see eff_path); then no flag is passed.
    "editions": {e: {k: "" for k in ED_KEYS} for e in EDITIONS},
}
GLOBAL_KEYS = [k for k in DEFAULTS if k != "editions"]
PATH_FLAG = {"elf": "--elf", "game_dir": "--game-dir", "hdd0": "--hdd0",
             "hdd1": "--hdd1", "savedata": "--savedata", "dev_flash": "--dev-flash"}
LEGACY_US_KEYS = ["exe", "elf", "game_dir", "hdd0", "hdd1", "savedata", "dev_flash"]


# ---------------------------------------------------------------- settings file

def settings_path(arg=None):
    """File given, or folder given, or hsg_settings.json beside the launcher/repo."""
    if arg:
        arg = os.path.abspath(arg)
        if os.path.isdir(arg) or not arg.lower().endswith(".json"):
            return os.path.join(arg, SETTINGS_NAME)
        return arg
    for d in (HERE, ROOT):
        p = os.path.join(d, SETTINGS_NAME)
        if os.path.isfile(p):
            return p
    return os.path.join(HERE, SETTINGS_NAME)


def load_settings(path):
    s = copy.deepcopy(DEFAULTS)
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for k, v in data.items():
            if k in GLOBAL_KEYS:        # ignore unknown keys
                s[k] = v
        eds = data.get("editions")
        if isinstance(eds, dict):
            for e in EDITIONS:
                if isinstance(eds.get(e), dict):
                    for k in ED_KEYS:
                        s["editions"][e][k] = str(eds[e].get(k, ""))
        else:                           # settings from before editions: paths were the US ones
            for k in LEGACY_US_KEYS:
                if k in data:
                    s["editions"]["us"][k] = str(data[k])
        if "tex_enable" not in data and data.get("tex_replace"):
            s["tex_enable"] = True      # old files: a folder meant "on"
    if s["edition"] not in EDITIONS:
        s["edition"] = "us"
    return s


def save_settings(path, s):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    clean = {k: s.get(k, DEFAULTS[k]) for k in GLOBAL_KEYS}
    clean["editions"] = {e: {k: s["editions"][e].get(k, "") for k in ED_KEYS} for e in EDITIONS}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)
        f.write("\n")


# ------------------------------------------------------------------- resolution

def _abs(base, p):
    return os.path.abspath(os.path.join(base, p)) if p else ""


def _first(paths, isdir=False):
    for p in paths:
        if p and (os.path.isdir(p) if isdir else os.path.isfile(p)):
            return os.path.abspath(p)
    return ""


def ult_out_dir(s, base):
    """Folder Ultimate setup builds into (game/ and hdd0/ inside)."""
    if s["ult_out"]:
        return _abs(base, s["ult_out"])
    if not FROZEN and os.path.isdir(DEV_ULT_DIR + "/game"):
        return os.path.abspath(DEV_ULT_DIR)
    return os.path.join(base, "ultimate", "data")


def find_exe(s, settings_file, ed=None):
    """Saved path, then the edition's usual places."""
    ed = ed or s["edition"]
    base = os.path.dirname(os.path.abspath(settings_file))
    v = s["editions"][ed]["exe"]
    if v:
        return _abs(base, v)
    if ed == "us":
        cands = [os.path.join(base, EXE_NAME), os.path.join(HERE, EXE_NAME)]
        if not FROZEN:
            cands += [os.path.join(ROOT, "build", b, EXE_NAME) for b in ("official-1.03", "fix-1.02")]
    else:
        cands = [os.path.join(base, "ultimate", EXE_NAME), os.path.join(HERE, "ultimate", EXE_NAME)]
        if not FROZEN:
            cands.append(DEV_ULT_EXE)
    return _first(cands) or os.path.abspath(cands[0])


def eff_path(s, settings_file, key, ed=None):
    """The path passed for a flag: the saved value, else one found automatically, else ''
    (then no flag is passed and the exe uses its own default)."""
    ed = ed or s["edition"]
    base = os.path.dirname(os.path.abspath(settings_file))
    v = s["editions"][ed][key]
    if v:
        return _abs(base, v)
    dev = not FROZEN
    if ed == "us":
        if key == "elf":
            return _first([os.path.join(base, "EBOOT.elf")] +
                          ([ROOT + "/work/extracted/update-1.03/USRDIR/EBOOT.elf"] if dev else []))
        if key == "game_dir":
            return _first([os.path.join(base, "game")] +
                          ([ROOT + "/work/game/base-1.00"] if dev else []), isdir=True)
        if key == "dev_flash":
            return _first([os.path.join(base, "dev_flash")] +
                          ([ROOT + "/work/runtime/firmware-codex/dev_flash"] if dev else []), isdir=True)
        return ""
    out = ult_out_dir(s, base)
    if key == "elf":
        return _first([out + "/eboot/jp127.elf", os.path.join(base, "ultimate", "jp127.elf"),
                       os.path.join(base, "ultimate", "EBOOT.elf"), os.path.join(base, "jp127.elf")])
    if key == "game_dir":
        return _first([out + "/game"], isdir=True)
    if key == "hdd0":
        return _first([out + "/hdd0"], isdir=True)
    if key == "dev_flash":
        return eff_path(s, settings_file, "dev_flash", "us")
    return ""


def us_game_sfo(s, settings_file, exe):
    """(PARAM.SFO path or '', folder checked) for the US edition, the same places the
    exe looks (port/main.cpp find_game_files): <game>/PARAM.SFO, <game>/PS3_GAME/PARAM.SFO,
    then, with no game folder chosen, PARAM.SFO directly beside the exe."""
    exe_dir = os.path.dirname(exe)
    g = eff_path(s, settings_file, "game_dir")
    cands = [g] if g else [os.path.join(exe_dir, "game")]
    cands = [os.path.join(c, "PARAM.SFO") for c in cands] + \
            [os.path.join(c, "PS3_GAME", "PARAM.SFO") for c in cands]
    if not g:
        cands.append(os.path.join(exe_dir, "PARAM.SFO"))
    return _first(cands), (g or os.path.join(exe_dir, "game"))


def profile_name_ok(name):
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.\-]{0,31}", name or "")) and \
        not name.endswith((" ", ".")) and name.lower() != DEFAULT_PROFILE.lower() and \
        name.upper() not in {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} | \
        {"LPT%d" % i for i in range(1, 10)}


def profiles_root(settings_file):
    return os.path.join(os.path.dirname(os.path.abspath(settings_file)), "profiles")


def profile_savedata(s, settings_file, ed=None, profile=None):
    """Save root for a profile. Default = the edition's saved path (blank: the exe's own default,
    where existing saves already live). Others = profiles/<name>/<edition>/savedata."""
    ed = ed or s["edition"]
    profile = profile or s["profile"]
    if profile == DEFAULT_PROFILE or not profile:
        mode = unlocks_mode(dict(s, edition=ed))
        if mode != "original":      # rare unlocks are saved in the save: one folder per mode
            return os.path.join(profiles_root(settings_file), "%s-%s" % (DEFAULT_PROFILE, mode),
                                ed, "savedata")
        return eff_path(s, settings_file, "savedata", ed)
    return os.path.join(profiles_root(settings_file), profile, ed, "savedata")


def create_profile(s, settings_file, name, copy_from=None):
    """Add a profile. Empty unless copy_from names an existing profile (explicit copy). Existing
    saves are never moved or changed; the source is only read. Returns a message."""
    if not profile_name_ok(name):
        raise ValueError("Profile names use letters, digits, space, _ . - (1 to 32 characters) "
                         "and cannot be 'Default'.")
    if name.lower() in [p.lower() for p in s["profiles"]]:
        raise ValueError("A profile called %s already exists." % name)
    made = []
    for ed in EDITIONS:
        dst = profile_savedata(s, settings_file, ed, name)
        if os.path.exists(dst) and os.listdir(dst):
            raise ValueError("Folder already holds data, not touching it: " + dst)
    notes = []
    for ed in EDITIONS:
        dst = profile_savedata(s, settings_file, ed, name)
        if copy_from:
            src = profile_savedata(s, settings_file, ed, copy_from)
            if src and os.path.isdir(src):
                if os.path.isdir(dst):
                    os.rmdir(dst)               # empty only (checked above)
                shutil.copytree(src, dst)
                notes.append("%s: copied from %s" % (ed, src))
                made.append(dst)
                continue
            notes.append("%s: nothing to copy, starts empty" % ed)
        os.makedirs(dst, exist_ok=True)
        made.append(dst)
    s["profiles"].append(name)
    return "\n".join(notes) or "Created empty profile %s." % name


# ------------------------------------------------------------------- validation

def resolve_size(s):
    for label, w, h in RESOLUTIONS:
        if label == s["resolution"] and w:
            return w, h
    return int(s["width"]), int(s["height"])


def validate(s, settings_file):
    """Return (errors, warnings) as lists of plain-English strings."""
    errs, warns = [], []
    base = os.path.dirname(os.path.abspath(settings_file))
    ed = s["edition"]
    ult = ed == "ult"
    exe = find_exe(s, settings_file)
    if not os.path.isfile(exe):
        errs.append("The game program for %s was not found: %s\nSet the path to %s under Advanced."
                    % (EDITIONS[ed], exe, EXE_NAME))
    elf = eff_path(s, settings_file, "elf")
    if not elf:                         # the exe's own default: <game dir>/USRDIR/EBOOT.elf
        exe_dir = os.path.dirname(exe)
        g = eff_path(s, settings_file, "game_dir")
        if not g:
            g = os.path.join(exe_dir, "game")
            g = g if os.path.isdir(g) else exe_dir
        elf = os.path.join(g, "USRDIR", "EBOOT.elf")
    if not os.path.isfile(elf):
        errs.append("The game file %s was not found: %s\n%s"
                    % ("jp127.elf (JP 1.27)" if ult else "EBOOT.elf", elf,
                       "Put the decrypted JP 1.27 EBOOT.elf in the Ultimate data folder's eboot folder, or set it under Advanced."
                       if ult else "Set the Game folder or the ELF path under Advanced."))
    if ult:
        g = eff_path(s, settings_file, "game_dir")
        if not g or not os.path.isfile(os.path.join(g, "PARAM.SFO")):
            errs.append("The Ultimate game data was not found (%s).\nOpen the Ultimate setup tab and "
                        "press Build the Ultimate data." % (g or ult_out_dir(s, base) + "/game"))
    else:
        sfo, g = us_game_sfo(s, settings_file, exe)
        if not sfo:
            errs.append("The base game was not found: no PARAM.SFO in %s\n"
                        "Put the extracted 1.00 base game there (PARAM.SFO and USRDIR), "
                        "or set the Game folder under Advanced." % g)
    fonts = os.path.join(eff_path(s, settings_file, "dev_flash") or
                         os.path.join(os.path.dirname(exe), "dev_flash"), "data", "font")
    need = fonts if ult else os.path.join(fonts, US_FONT)
    if not (os.path.isdir if ult else os.path.isfile)(need):
        errs.append("The firmware fonts were not found: %s\n"
                    "Put the dev_flash folder from your own PS3 firmware next to the game, "
                    "or set the dev_flash folder under Advanced." % need)
    try:
        w, h = resolve_size(s)
        if not (160 <= w <= 16384 and 160 <= h <= 16384):
            errs.append("Width and height must be between 160 and 16384.")
    except (TypeError, ValueError):
        errs.append("Width and height must be whole numbers.")
    try:
        if int(s["tex_replace_mb"]) <= 0:
            errs.append("The texture budget must be a positive number of MB.")
    except (TypeError, ValueError):
        errs.append("The texture budget must be a whole number of MB.")
    if s["tex_enable"] and not s["tex_replace"]:
        errs.append("HD textures are on but no texture folder is chosen.")
    if s["tex_enable"] and s["tex_replace"] and not os.path.isdir(_abs(base, s["tex_replace"])):
        errs.append("HD texture folder not found: %s" % _abs(base, s["tex_replace"]))
    if s["tweaks"] and not os.path.isfile(_abs(base, s["tweaks"])):
        errs.append("Tweaks file not found: %s" % _abs(base, s["tweaks"]))
    for k in ("game_dir", "hdd0", "hdd1", "savedata", "dev_flash"):
        v = s["editions"][ed][k]
        if v and not os.path.isdir(_abs(base, v)):
            if k in ("hdd0", "hdd1", "savedata"):
                continue            # the game creates these on first run
            errs.append("Folder not found (%s): %s" % (k, _abs(base, v)))
    if s["profile"] != DEFAULT_PROFILE and s["profile"] not in s["profiles"]:
        errs.append("Unknown save profile: %s" % s["profile"])
    if s["edition"] == "ult":
        if str(s["unlocks"]).strip().lower() not in UNLOCK_MODES:
            errs.append("Unknown unlocks setting: %s (use original, grind or all)" % s["unlocks"])
        if ticket_rate(s) is None:
            errs.append("Unknown ticket rate: %s (use 0.5, 1 or 2)" % s["ticket_rate"])
    if s["window_mode"] not in WINDOW_MODES:
        errs.append("Unknown window mode: %s" % s["window_mode"])
    if s["aspect"] not in ASPECTS:
        errs.append("Unknown aspect mode: %s" % s["aspect"])
    if s["aspect"] in EXPERIMENTAL_ASPECTS:
        warns.append("Aspect 'expand' is experimental (patch 0055). Builds without it "
                     "reject the option and exit with code 2.")
    if fps_env(s["fps"]) is None and str(s["fps"]).strip() not in FPS_STOCK:
        errs.append("Unknown frame rate: %s" % s["fps"])
    if fps_locked(s) and fps_env(s["fps"]):
        warns.append("The Ultimate edition runs at 30 FPS; the frame rate setting (%s) is not used "
                     "for it." % s["fps"])
    if fps_effective(s):
        warns.append("Frame rates above 30 are opt-in (patches 0058, 0074) and apply on the "
                     "course only; menus and the swing gauge keep the stock 30/60.")
        if s["vsync"] and fps_effective(s) not in ("monitor",):
            warns.append("With vsync on, the rate cannot pass the display's refresh rate. "
                         "Turn vsync off for higher rates (tearing, or a VRR display).")
    if s["graphics"] not in GRAPHICS_PRESETS:
        errs.append("Unknown graphics preset: %s" % s["graphics"])
    elif s["graphics"] != "Standard":
        if fps_effective(s):
            warns.append("The %s graphics preset saves the most at 30 FPS. %s FPS draws extra "
                         "frames." % (s["graphics"], s["fps"]))
        if s["tex_enable"]:
            warns.append("HD textures use more video memory. Turn them off on a weak PC.")
    if s["tweaks"]:
        warns.append("Guest tweaks are experimental (patch 0059).")
    if s["extra_args"]:
        try:
            shlex.split(s["extra_args"], posix=False)
        except ValueError as e:
            errs.append("Extra arguments are not valid: %s" % e)
    return errs, warns


def build_command(s, settings_file):
    """Return (argv, env_overrides, cwd). Paths are made absolute so cwd does not matter."""
    base = os.path.dirname(os.path.abspath(settings_file))
    exe = find_exe(s, settings_file)
    argv = [exe]
    env = {}
    w, h = resolve_size(s)
    argv += ["--width", str(w), "--height", str(h)]           # port/cli_options.cpp
    argv += ["--aspect", s["aspect"]]                         # port/cli_options.cpp
    if s["window_mode"] == "fullscreen":
        argv.append("--fullscreen")                           # port/cli_options.cpp
    elif s["window_mode"] == "hidden":
        argv.append("--hidden")                               # port/cli_options.cpp
    if s["tex_enable"] and s["tex_replace"]:
        argv += ["--tex-replace", _abs(base, s["tex_replace"]),   # patch 0047
                 "--tex-replace-mb", str(int(s["tex_replace_mb"]))]
    if s["tex_dump"]:
        argv += ["--tex-dump", _abs(base, s["tex_dump"])]     # patch 0047
    if s["mute"]:
        argv.append("--mute")                                 # port/cli_options.cpp
    argv += GRAPHICS_PRESETS.get(s["graphics"], [])          # patches 0078, 0079
    for key, flag in PATH_FLAG.items():
        v = profile_savedata(s, settings_file) if key == "savedata" else eff_path(s, settings_file, key)
        if v:
            argv += [flag, v]
    if s["tweaks"]:
        env["HSG_TWEAKS"] = _abs(base, s["tweaks"])           # patch 0059
    if fps_effective(s):
        env["HSG_FPS"] = fps_effective(s)                     # patches 0058, 0074
        if not s["vsync"]:
            env["D3D12_VSYNC"] = "0"                          # rsx_d3d12_backend.c
    if s["edition"] == "ult" and unlocks_mode(s) != "original":
        env["HSG_UNLOCKS"] = unlocks_mode(s)                  # Ultimate runtime
        if unlocks_mode(s) == "grind" and ticket_rate(s):
            env["HSG_TICKET_RATE"] = ticket_rate(s)           # Ultimate runtime
    if not s["dlc_earn"]:
        env["HSG_DLC_EARN"] = "0"                             # patch 0070 (default on)
    if s["extra_args"]:
        argv += shlex.split(s["extra_args"], posix=False)
    return argv, env, os.path.dirname(exe)


def format_command(argv, env):
    lines = ["%s=%s" % (k, v) for k, v in sorted(env.items())]
    lines.append(subprocess.list2cmdline(argv))
    return "\n".join(lines)


LOG_KEEP = 10


def open_log(settings_file, prefix, stamp_fmt="%Y-%m-%d_%H-%M-%S"):
    """Open logs/<prefix>-<date-time>.log beside the settings file, keeping the newest LOG_KEEP of that
    prefix. Returns (file, path), or (None, None) when the folder cannot be written."""
    d = os.path.join(os.path.dirname(os.path.abspath(settings_file)), "logs")
    try:
        os.makedirs(d, exist_ok=True)
        old = sorted(f for f in os.listdir(d) if f.startswith(prefix + "-") and f.endswith(".log"))
        for f in old[:max(0, len(old) - (LOG_KEEP - 1))]:
            try:
                os.remove(os.path.join(d, f))
            except OSError:
                pass
        stamp = time.strftime(stamp_fmt)
        path = os.path.join(d, "%s-%s.log" % (prefix, stamp))
        n = 1
        while os.path.exists(path):
            n += 1
            path = os.path.join(d, "%s-%s_%d.log" % (prefix, stamp, n))
        return open(path, "ab", buffering=0), path
    except OSError:
        return None, None


def open_run_log(settings_file):
    """Open logs/run-<date-time>.log beside the settings file, keeping the newest LOG_KEEP runs.
    Returns (file, path), or (None, None) when the folder cannot be written."""
    return open_log(settings_file, "run")


def open_setup_log(settings_file):
    """Open logs/setup-<YYYYMMDD-HHMMSS>.log beside the settings file (newest LOG_KEEP kept)."""
    return open_log(settings_file, "setup", "%Y%m%d-%H%M%S")


def logs_dir(settings_file):
    return os.path.join(os.path.dirname(os.path.abspath(settings_file)), "logs")


EARLY_EXIT_S = 20      # a failed start (missing or wrong file) exits within a second or two


def early_exit_message(rc, log_path, lines=12):
    """Text for a game that quit with an error right after Save and Play: the exit code
    and the last lines it printed, so the reason is on screen and not only in the log."""
    tail = []
    if log_path:
        try:
            with open(log_path, "rb") as f:
                text = f.read()[-16384:].decode("utf-8", "replace")
            tail = [l.rstrip() for l in text.splitlines()
                    if l.strip() and not l.startswith("[launcher]")][-lines:]
        except OSError:
            pass
    msg = "The game closed right after starting (exit code %d, 0x%08X)." % (rc, rc & 0xFFFFFFFF)
    if tail:
        msg += "\n\nIt printed:\n" + "\n".join(tail)
    if log_path:
        msg += "\n\nFull log: " + log_path
    return msg


def launch(s, settings_file, wait=False):
    """Start the game with its stdout/stderr in logs/run-<date-time>.log beside the
    settings file (newest LOG_KEEP kept). A watcher thread appends the exit code."""
    errs, _ = validate(s, settings_file)
    if errs:
        raise RuntimeError("\n".join(errs))
    argv, env, cwd = build_command(s, settings_file)
    sd = profile_savedata(s, settings_file)
    if sd and (s["profile"] != DEFAULT_PROFILE or unlocks_mode(s) != "original"):
        os.makedirs(sd, exist_ok=True)
    full_env = dict(os.environ)
    full_env.update(env)
    log, log_path = open_run_log(settings_file)
    if log is None:
        proc = subprocess.Popen(argv, cwd=cwd, env=full_env)
    else:
        head = format_command(argv, env).replace("\n", "\n[launcher] ")
        log.write(("[launcher] %s\n[launcher] edition=%s profile=%s\n[launcher] %s\n\n"
                   % (time.strftime("%Y-%m-%d %H:%M:%S"), s["edition"], s["profile"], head)).encode("utf-8"))
        t0 = time.time()
        try:
            proc = subprocess.Popen(argv, cwd=cwd, env=full_env, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT)
        except Exception:
            log.close()
            raise

        def watch():
            rc = proc.wait()
            try:
                log.write(("\n[launcher] game exited with code %d (0x%08X) after %.0f s\n"
                           % (rc, rc & 0xFFFFFFFF, time.time() - t0)).encode("utf-8"))
            finally:
                log.close()
        # Not a daemon thread: closing the launcher window still records the exit code.
        threading.Thread(target=watch, name="hsg-log-watch").start()
        proc.log_path = log_path
    if wait:
        proc.wait()
    return proc


# ---------------------------------------------------- Ultimate setup and PKG tools

def ult_defaults(s, settings_file):
    """Effective input folders for Ultimate setup (saved value, else the dev-tree default)."""
    base = os.path.dirname(os.path.abspath(settings_file))
    dev = not FROZEN
    return {
        "base": _abs(base, s["ult_base"]) or (os.path.join(ROOT, "work", "game", "base-1.00") if dev else ""),
        "updates": _abs(base, s["ult_updates"]) or (DEV_JP_UPDATES if dev else ""),
        "us_updates": _abs(base, s["ult_us_updates"]) or (DEV_US_UPDATES if dev and os.path.isdir(DEV_US_UPDATES) else ""),
        "out": ult_out_dir(s, base),
    }


def ult_setup_args(d, dry=False):
    a = ["--base", "auto" if d["base"] else "us", "--lang", "en", "--out", d["out"]]
    if d["base"]:
        a += ["--base-dir", d["base"]]      # auto: the US game, or an Asia/Japanese disc, by its TITLE_ID
    if d["updates"]:
        a += ["--updates", d["updates"]]
    if d["us_updates"]:
        a += ["--us-updates", d["us_updates"]]
    if dry:
        a.append("--dry")
    return a


def self_command(*tool_args):
    """argv that runs this program again in a tool mode (the frozen exe, or python + this file)."""
    if FROZEN:
        return [sys.executable] + list(tool_args)
    return [sys.executable, os.path.abspath(__file__)] + list(tool_args)


def pkg_extract_script():
    for p in (os.path.join(BUNDLE, "pkg_extract.py"),
              os.path.join(ROOT, "external", "ps3recomp", "tools", "pkg_extract.py")):
        if os.path.isfile(p):
            return p
    return ""


def pkg_version(name):
    """JP update version from a package file name ...-A0127-V0100-... -> 01.27."""
    m = re.search(r"-A(\d\d)(\d\d)-V", name)
    return "%s.%s" % m.groups() if m else ""


def run_tool(args):
    """In-process tool modes used by the GUI's background runs."""
    if args[0] == "--ultimate-setup":
        import build_ultimate_data
        sys.argv = ["build_ultimate_data"] + args[1:]
        return build_ultimate_data.main()
    if args[0] == "--setup":
        import hsg_setup
        return hsg_setup.main(args[1:])
    if args[0] == "--update":
        import hsg_update
        return hsg_update.cli(args[1:], HERE if FROZEN else None)
    if args[0] == "--pkg-extract":
        import runpy
        script = pkg_extract_script()
        if not script:                    # no external extractor in this build: use the built-in reader
            import hsg_setup
            try:
                p = hsg_setup.Pkg(args[1])
                n = p.extract(args[2])
                p.close()
            except (hsg_setup.SetupError, OSError) as e:
                print("[error] extraction failed: %s" % e)
                return 1
            print("%d files -> %s" % (n, args[2]))
            return 0
        sys.argv = [script] + args[1:]
        try:
            runpy.run_path(script, run_name="__main__")
        except SystemExit as e:
            return e.code if isinstance(e.code, int) else (1 if e.code else 0)
        except Exception as e:                                # noqa: BLE001
            print("[error] extraction failed: %s: %s" % (type(e).__name__, e))
            return 1
        return 0
    return 2


def attach_stdio():
    """A windowed exe has no stdout. Wire it to the parent's pipe or console so CLI modes print."""
    if os.name != "nt":
        return
    import ctypes
    import msvcrt
    k = ctypes.windll.kernel32
    k.GetStdHandle.restype = ctypes.c_void_p
    for name, std, mode in (("stdout", -11, "w"), ("stderr", -12, "w")):
        if getattr(sys, name, None) is not None:
            continue
        k.AttachConsole(-1)
        h = k.GetStdHandle(std)
        fobj = None
        if h not in (None, 0, ctypes.c_void_p(-1).value):
            try:
                fd = msvcrt.open_osfhandle(h, 0)
                fobj = os.fdopen(fd, mode, encoding="utf-8", errors="replace", buffering=1)
            except OSError:
                fobj = None
        if fobj is None:
            try:
                fobj = open("CONOUT$", mode, encoding="utf-8", errors="replace", buffering=1)
            except OSError:
                fobj = open(os.devnull, mode)
        setattr(sys, name, fobj)


# ------------------------------------------------------ first run, drag and drop

def setup_choice_args(download, ultimate):
    """--setup flags for the two Set up tab boxes. "auto" adds the Ultimate Edition when it can be built:
    with downloads, from the plain 1.00 US game; without, only when the Japanese updates are in the folder."""
    return ([] if download else ["--no-download"]) + ([] if ultimate else ["--edition", "us"])


SETUP_STATE_NAME = "hsg_setup_state.json"
DID_NOT_FINISH_TEXT = "Setup did not finish last time. Run Set up again."


def setup_state(settings_file):
    """The install's setup state file (hsg_setup_state.json beside the settings file) as a dict, or None
    when there is none (an install made by v0.4.3 or older). An unreadable file counts as unfinished."""
    path = os.path.join(os.path.dirname(os.path.abspath(settings_file)), SETUP_STATE_NAME)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {"state": "unreadable"}
    return data if isinstance(data, dict) else {"state": "unreadable"}


def setup_unfinished(settings_file):
    """True when a setup state file exists and its state is not "done"."""
    st = setup_state(settings_file)
    return st is not None and st.get("state") != "done"


def edition_blocked_by_state(settings_file, ed):
    """True when the last setup did not finish AND it did not list this edition as still intact.
    While setup runs it records {"state": "running", "editions": [the editions it is not touching]}."""
    st = setup_state(settings_file)
    if st is None:
        return False
    eds = st.get("editions")
    if st.get("state") == "done":
        # a finished setup lists every complete edition; one it skipped or rewrote part way is not ready
        return isinstance(eds, list) and ed not in eds
    return not (isinstance(eds, list) and ed in eds)


def edition_ready(s, settings_file, ed):
    """True when this edition has its decrypted program and a game folder (the files setup makes),
    and the last setup did not stop half way."""
    if edition_blocked_by_state(settings_file, ed):
        return False
    cur = dict(s, edition=ed)
    exe = find_exe(cur, settings_file, ed)
    exe_dir = os.path.dirname(exe)
    g = eff_path(cur, settings_file, "game_dir", ed)
    elf = eff_path(cur, settings_file, "elf", ed)
    if not elf:
        for c in ([os.path.join(exe_dir, "EBOOT.elf"), os.path.join(g or os.path.join(exe_dir, "game"), "USRDIR", "EBOOT.elf")]
                  if ed == "us" else []):
            if os.path.isfile(c):
                elf = c
                break
    if not elf:
        return False
    if ed == "us":
        sfo, _ = us_game_sfo(cur, settings_file, exe)
        return bool(sfo)
    return bool(g) and os.path.isfile(os.path.join(g, "PARAM.SFO"))


def ready_edition(s, settings_file):
    """The saved edition, or the other one when only that one is set up (an install built from an Asia or
    Japanese disc has the Ultimate Edition and no US game)."""
    ed = s["edition"]
    if edition_ready(s, settings_file, ed):
        return ed
    others = [e for e in EDITIONS if e != ed and edition_ready(s, settings_file, e)]
    return others[0] if others else ed


def needs_setup(s, settings_file):
    """True when neither edition has been set up: the window then opens on the Set up tab."""
    return not any(edition_ready(s, settings_file, ed) for ed in EDITIONS)


SETUP_DONE_TEXT = "Setup finished. Pick an edition and press Save and Play."
SETUP_FAILED_TEXT = "Setup did not finish. The output is on the Set up tab."

NEEDS_SETUP_TEXT = ("Set up the game first. Open the Set up tab, pick the folder that holds your game .pkg and "
                    ".rap files (or an RPCS3 folder), and press Set up from my files. You can also drag that "
                    "folder onto this window.")


def setup_text(settings_file):
    """The banner and status text for an install that is not ready."""
    return DID_NOT_FINISH_TEXT if setup_unfinished(settings_file) else NEEDS_SETUP_TEXT


def setup_done_branch(need, unfinished):
    """(text, color, tab index) for the Set up tab after a setup run that exited 0."""
    if unfinished:
        return DID_NOT_FINISH_TEXT, "#b00", 0
    if need:
        return NEEDS_SETUP_TEXT, "#b00", 0
    return SETUP_DONE_TEXT, "#060", 1


def in_zip_path(path):
    """True when a folder in the path is named *.zip: the launcher was started from inside a zip
    (Windows unpacks those to %TEMP%\\Temp1_<name>.zip\\...)."""
    parts = [p for p in re.split(r"[\\/]+", os.path.abspath(path or "")) if p]
    return any(p.lower().endswith(".zip") for p in parts)


IN_ZIP_TEXT = ("The launcher is running from inside a zip file, so setup cannot save its files. Unzip the whole "
               "folder first (right-click the zip, then Extract All), then run the launcher from the unzipped "
               "folder.")


def write_problem(folder):
    """'' when files can be created in folder, else a one-paragraph plain message (probe write)."""
    import errno
    try:
        os.makedirs(folder, exist_ok=True)
        fd, probe = tempfile.mkstemp(prefix=".hsg-write-test-", dir=folder)
        os.close(fd)
        os.remove(probe)
        return ""
    except OSError as e:
        code = getattr(e, "errno", None)
        if code == errno.ENOSPC:
            return "The disk is full, so setup cannot write to %s. Free some space and try again." % folder
        if code == errno.ENAMETOOLONG or getattr(e, "winerror", None) == 206:
            return ("The path %s is too long. Move the launcher folder closer to the drive root "
                    "(for example C:\\HotShotsGolf) and run it from there." % folder)
        if isinstance(e, PermissionError) or code in (errno.EACCES, errno.EPERM, errno.EROFS):
            return ("Windows denied access to %s. Pick a folder you own (not Program Files, and not a "
                    "OneDrive-protected or Controlled-folder-access folder), or allow the launcher in your "
                    "antivirus." % folder)
        return "Setup cannot write to %s (%s)." % (folder, e)


def setup_preflight(dest, here=None):
    """'' when setup may start, else the message to show instead. Checks that the launcher is not inside
    a zip and that the install folder can be written."""
    for p in (here, dest):
        if p and in_zip_path(p):
            return IN_ZIP_TEXT
    return write_problem(dest)


# ----------------------------------------------------------------- diagnostics

# words that appear in diagnostics output itself; a user name equal to one is not replaced as a bare word
SCRUB_KEEP_WORDS = frozenset(("us", "ult", "ultimate", "game", "user", "users", "admin", "administrator", "none",
                              "ready", "done", "running", "setup", "state", "editions", "windows", "settings",
                              "launcher", "hot", "shots", "golf", "data", "logs", "log", "test", "true", "false",
                              "unknown", "missing", "python", "temp", "tmp", "public", "default", "guest"))

GATHERING_TEXT = "Gathering diagnostics..."


def status_after_diag(current, previous):
    """Status text to show once diagnostics finish: put back what was there before, unless something
    else has replaced the 'Gathering' line meanwhile."""
    return previous if current.strip() == GATHERING_TEXT else current


def reschedule(root, ms, fn):
    """root.after that quietly does nothing when the window is already gone."""
    try:
        root.after(ms, fn)
        return True
    except Exception:                                          # noqa: BLE001  TclError after destroy
        return False


def scrub_text(text, home=None, user=None):
    """Replace the player's home folder with %USERPROFILE% and their user name with <user>."""
    home = os.path.expanduser("~") if home is None else home
    if user is None:
        user = os.path.basename(home.rstrip("\\/")) if home else ""
    text = text or ""
    h = (home or "").rstrip("\\/")
    if len(h) > 3:
        alts = {h, h.replace("\\", "/"), h.replace("/", "\\"), h.replace("/", "\\").replace("\\", "\\\\")}
        for a in sorted(alts, key=len, reverse=True):
            text = re.sub(re.escape(a), lambda m: "%USERPROFILE%", text, flags=re.I)
    extra = set()
    if h and os.name == "nt":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(1024)
            if ctypes.windll.kernel32.GetShortPathNameW(h, buf, 1024) and buf.value:
                extra.add(buf.value.rstrip("\\/"))
        except Exception:                                      # noqa: BLE001
            pass
    # TEMP/TMP are not scrubbed on their own: under a profile the profile rules already cover them
    for k in ("USERPROFILE",):
        v = os.environ.get(k, "").rstrip("\\/")
        if len(v) > 3:
            extra.add(v)
    for a in sorted(extra, key=len, reverse=True):
        text = re.sub(re.escape(a), lambda m: "%USERPROFILE%", text, flags=re.I)
    text = re.sub(r"(?i)[A-Z]:[\\/]+Users[\\/]+[^\\/\r\n\"'<>|,;]+", lambda m: "%USERPROFILE%", text)
    for u in sorted({user, os.environ.get("USERNAME", "")}, key=len, reverse=True):
        if u and len(u) >= 3 and u.lower() not in SCRUB_KEEP_WORDS:
            text = re.sub(r"(?<![A-Za-z0-9_])" + re.escape(u) + r"(?![A-Za-z0-9_])", lambda m: "<user>",
                          text, flags=re.I)
    return text


def run_queued(q, log=None):
    """Run every callback waiting in q. One that raises is logged and skipped, never stops the rest."""
    while True:
        try:
            cb = q.get_nowait()
        except queue.Empty:
            return
        try:
            cb()
        except Exception as e:                                 # noqa: BLE001
            try:
                (log or (lambda m: print(m, file=sys.stderr)))("[ui] callback failed: %s: %s" % (type(e).__name__, e))
            except Exception:                                  # noqa: BLE001
                pass


def file_sha16(path):
    """First 16 hex characters of the file's SHA-256, or 'missing' / 'unreadable'."""
    if not os.path.isfile(path):
        return "missing"
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for c in iter(lambda: f.read(1 << 20), b""):
                h.update(c)
        return h.hexdigest()[:16]
    except OSError:
        return "unreadable"


def newest_log(settings_file, prefix):
    d = logs_dir(settings_file)
    try:
        names = [os.path.join(d, f) for f in os.listdir(d) if f.startswith(prefix + "-") and f.endswith(".log")]
        return max(names, key=os.path.getmtime) if names else ""
    except (OSError, ValueError):
        return ""


def tail_lines(path, n=40):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 65536))
            return f.read().decode("utf-8", "replace").splitlines()[-n:]
    except OSError:
        return []


def gpu_info(timeout=5):
    """GPU names and driver versions through PowerShell, best effort ('' when unavailable)."""
    if os.name != "nt":
        return ""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "Get-CimInstance Win32_VideoController | ForEach-Object "
                            "{ $_.Name + ' (driver ' + $_.DriverVersion + ')' }"],
                           capture_output=True, timeout=timeout, creationflags=0x08000000)
        return r.stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def diagnostics_text(settings_file, version="", gpus=None, home=None, user=None):
    """Plain-text block a player can paste into a help request. Home folder and user name are scrubbed."""
    s = load_settings(settings_file)
    base = os.path.dirname(os.path.abspath(settings_file))
    st = setup_state(settings_file)
    ready = ", ".join(ed for ed in EDITIONS if edition_ready(s, settings_file, ed)) or "none"
    out = ["Hot Shots Golf launcher %s" % (version or "?"), "Windows: %s" % platform.platform(),
           "Editions ready: %s" % ready,
           "Setup state: %s" % ("no state file (older install)" if st is None else json.dumps(st, sort_keys=True)),
           "EBOOT.elf SHA-256 (first 16): %s" % file_sha16(os.path.join(base, "EBOOT.elf")),
           "jp127.elf SHA-256 (first 16): %s" % file_sha16(os.path.join(base, "ultimate", "data", "eboot", "jp127.elf")),
           "GPU: %s" % ((gpus if gpus is not None else gpu_info()) or "unknown"), "", "Settings file:"]
    try:
        with open(settings_file, "r", encoding="utf-8", errors="replace") as f:
            out.append(f.read().strip())
    except OSError:
        out.append("(none saved yet)")
    for prefix, label in (("run", "Newest run log"), ("setup", "Newest setup log")):
        p = newest_log(settings_file, prefix)
        out += ["", "%s (%s), last 40 lines:" % (label, os.path.basename(p) if p else "none")]
        out += tail_lines(p, 40) if p else ["(no log yet)"]
    return scrub_text("\n".join(out), home, user)


def folder_from_paths(paths):
    """A dropped list of files and folders -> the one folder to set up from ('' when none exists)."""
    paths = [p for p in paths if p and os.path.exists(p)]
    if not paths:
        return ""
    if len(paths) == 1:
        p = paths[0]
        return os.path.normpath(p if os.path.isdir(p) else os.path.dirname(p))
    try:
        return os.path.normpath(os.path.commonpath([p if os.path.isdir(p) else os.path.dirname(p) for p in paths]))
    except ValueError:
        return os.path.normpath(paths[0] if os.path.isdir(paths[0]) else os.path.dirname(paths[0]))


def enable_file_drop(root, on_drop):
    """Accept files and folders dropped on the window (Win32 WM_DROPFILES, no extra packages, so it
    freezes cleanly). on_drop(list of paths) runs on the Tk thread. Returns True when the hook is on."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes
    user32, shell32 = ctypes.windll.user32, ctypes.windll.shell32
    root.update_idletasks()
    hwnd = user32.GetAncestor(wintypes.HWND(root.winfo_id()), 2) or root.winfo_id()   # GA_ROOT
    wndproc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    user32.SetWindowLongPtrW.restype = ctypes.c_void_p
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    user32.CallWindowProcW.restype = ctypes.c_ssize_t
    user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
    shell32.DragQueryFileW.restype = wintypes.UINT
    shell32.DragFinish.argtypes = [ctypes.c_void_p]
    old = {"proc": None}
    got = []

    def poll():
        while got:
            on_drop(got.pop(0))
        root.after(150, poll)

    def proc(h, msg, wp, lp):
        if msg == 0x233:                                   # WM_DROPFILES
            paths = []
            root._hsg_drop_seen = [msg, int(wp), None]
            try:
                n = shell32.DragQueryFileW(wp, 0xFFFFFFFF, None, 0)
                root._hsg_drop_seen[2] = n
                for i in range(n):
                    ln = shell32.DragQueryFileW(wp, i, None, 0)
                    buf = ctypes.create_unicode_buffer(ln + 1)
                    shell32.DragQueryFileW(wp, i, buf, ln + 1)
                    paths.append(buf.value)
                shell32.DragFinish(wp)
            except Exception:                              # noqa: BLE001
                paths = []
            if paths:
                got.append(paths)                          # no Tcl calls inside the window procedure
            return 0
        return user32.CallWindowProcW(old["proc"], h, msg, wp, lp)

    cb = wndproc(proc)
    old["proc"] = user32.SetWindowLongPtrW(hwnd, -4, ctypes.cast(cb, ctypes.c_void_p))     # GWL_WNDPROC
    root._hsg_drop = (cb, old)                             # keep the callback alive
    for m in (0x233, 0x4A, 0x49):                          # also when the launcher runs elevated
        try:
            user32.ChangeWindowMessageFilterEx(wintypes.HWND(hwnd), m, 1, None)
        except Exception:                                  # noqa: BLE001
            pass
    shell32.DragAcceptFiles(wintypes.HWND(hwnd), True)
    root.after(150, poll)
    return True


def post_test_drop(root, path):
    """Test hook (HSG_SELFTEST_DROP): post a real WM_DROPFILES with a GlobalAlloc'd HDROP to this
    window, as the shell does for a drag in the same process."""
    import ctypes
    import struct
    from ctypes import wintypes
    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
    blob = struct.pack("<IiiII", 20, 0, 0, 0, 1) + (path + "\0\0").encode("utf-16-le")
    h = k32.GlobalAlloc(0x42, len(blob))                   # GMEM_MOVEABLE | GMEM_ZEROINIT
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    ctypes.memmove(k32.GlobalLock(h), blob, len(blob))
    k32.GlobalUnlock(h)
    hwnd = u32.GetAncestor(wintypes.HWND(root.winfo_id()), 2)
    return bool(u32.PostMessageW(wintypes.HWND(hwnd), 0x233, h, 0))


def update_pref(settings_file, key, value, s=None):
    """Store one update setting (check on/off, last check, skipped tag) in the settings file without
    touching anything else the file holds."""
    if s is not None:
        s[key] = value
    try:
        cur = load_settings(settings_file)
        cur[key] = value
        save_settings(settings_file, cur)
    except (OSError, ValueError):
        pass


# -------------------------------------------------------------------------- GUI

def run_gui(settings_file, drop_folder=""):
    import queue
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, simpledialog
    try:
        import hsg_update as U
    except ImportError:
        U = None

    root = tk.Tk()
    root.title("Hot Shots Golf Launcher")
    state = {"file": settings_file, "fps_saved": None}
    s = load_settings(settings_file)
    s["edition"] = ready_edition(s, settings_file)
    state["fps_saved"] = s["fps"]
    V = {}          # global setting variables
    PV = {}         # path variables of the edition on screen
    cur_ed = {"v": s["edition"]}

    def var(key, kind=tk.StringVar):
        V[key] = kind(value=s[key])
        return V[key]

    # ---- top bar: edition and profile
    top = ttk.Frame(root, padding=(8, 8, 8, 0))
    top.pack(fill="x")
    ttk.Label(top, text="Edition").grid(row=0, column=0, sticky="w")
    ed_var = tk.StringVar(value=EDITIONS[s["edition"]])
    ed_box = ttk.Combobox(top, textvariable=ed_var, state="readonly", width=48,
                          values=[EDITIONS["us"], EDITIONS["ult"]])
    ed_box.grid(row=0, column=1, sticky="w", padx=6)
    ttk.Label(top, text="Save profile").grid(row=1, column=0, sticky="w", pady=(4, 0))
    prof_var = tk.StringVar(value=s["profile"])
    prof_box = ttk.Combobox(top, textvariable=prof_var, state="readonly", width=24)
    prof_box.grid(row=1, column=1, sticky="w", padx=6, pady=(4, 0))

    ttk.Label(top, text="Unlocks").grid(row=2, column=0, sticky="w", pady=(4, 0))
    uf = ttk.Frame(top)
    uf.grid(row=2, column=1, sticky="w", padx=6, pady=(4, 0))
    unl_var = tk.StringVar(value=UNLOCK_MODES[unlocks_mode(dict(s, edition="ult"))])
    unl_box = ttk.Combobox(uf, textvariable=unl_var, state="readonly", width=14,
                           values=list(UNLOCK_MODES.values()))
    unl_box.pack(side="left")
    ttk.Label(uf, text="  Ticket rate").pack(side="left")
    tr_var = tk.StringVar(value=(ticket_rate(s) or "1") + "x")
    tr_box = ttk.Combobox(uf, textvariable=tr_var, state="readonly", width=6,
                          values=[r + "x" for r in TICKET_RATES])
    tr_box.pack(side="left", padx=4)
    unl_note = ttk.Label(top, text="", foreground="#666", wraplength=620)
    unl_note.grid(row=3, column=1, sticky="w", padx=6)
    sv_note = ttk.Label(top, text="", foreground="#666", wraplength=620)
    sv_note.grid(row=4, column=1, sticky="w", padx=6)
    banner = ttk.Label(top, text=setup_text(settings_file), foreground="#b00", wraplength=620, justify="left")
    banner.grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))
    banner.grid_remove()

    nb = ttk.Notebook(root)
    nb.pack(fill="both", expand=True, padx=8, pady=8)

    def tab(name):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text=name)
        f.columnconfigure(1, weight=1)
        return f

    def browse_into(v, is_dir=True):
        p = filedialog.askdirectory() if is_dir else filedialog.askopenfilename()
        if p:
            v.set(os.path.normpath(p))

    def row_path(f, r, key, label, is_dir=True, hint="", store=V):
        ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=2)
        if store is V:
            v = var(key)
        else:
            v = store[key] = tk.StringVar(value="")
        ttk.Entry(f, textvariable=v, width=52).grid(row=r, column=1, sticky="we", padx=4)
        ttk.Button(f, text="Browse", command=lambda: browse_into(v, is_dir)).grid(row=r, column=2)
        if hint:
            ttk.Label(f, text=hint, foreground="#666", wraplength=520).grid(
                row=r + 1, column=1, sticky="w", padx=4)

    # ---- Set up from the player's own .pkg and .rap files (tools/hsg_setup.py)
    su = tab("Set up")
    ttk.Label(su, text=("Pick the one folder that holds your own copy of the game: the 1.00 game .pkg and the "
                        "game's .rap license (or, for a game owned on a PS3 console, its .rif and act.dat). "
                        "Setup downloads the free official updates from Sony's update server, finds each file "
                        "by what is inside it, builds everything the game needs next to the launcher, and "
                        "checks the result. No RPCS3 and no PS3 firmware are needed. The folder can also be an "
                        "RPCS3 folder (or its dev_hdd0) with the game installed, or an unpacked game folder "
                        "(PARAM.SFO and USRDIR). Drag the folder onto this window to fill the box."),
              wraplength=560, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
    su_src = tk.StringVar(value="")
    su_flash = tk.StringVar(value="")
    ttk.Label(su, text="Folder with .pkg and .rap").grid(row=1, column=0, sticky="w", pady=2)
    su_entry = ttk.Entry(su, textvariable=su_src, width=52)
    su_entry.grid(row=1, column=1, sticky="we", padx=4)
    ttk.Button(su, text="Browse", command=lambda: browse_into(su_src)).grid(row=1, column=2)
    ttk.Label(su, text="Your dev_flash (optional)").grid(row=2, column=0, sticky="w", pady=2)
    ttk.Entry(su, textvariable=su_flash, width=52).grid(row=2, column=1, sticky="we", padx=4)
    ttk.Button(su, text="Browse", command=lambda: browse_into(su_flash)).grid(row=2, column=2)
    ttk.Label(su, text="Leave this blank to use the free substitute font that comes with the launcher.",
              foreground="#666").grid(row=3, column=1, sticky="w", padx=4)
    su_idps = tk.StringVar(value="")
    ttk.Label(su, text="Console ID (IDPS)").grid(row=4, column=0, sticky="w", pady=2)
    ttk.Entry(su, textvariable=su_idps, width=52).grid(row=4, column=1, sticky="we", padx=4)
    ttk.Label(su, text=("Only for a game you own on a PS3 console, with the .rif and act.dat from its exdata "
                        "folder in the folder above and no .rap: 32 hex characters, or leave this blank "
                        "and put idps.bin in that folder."),
              foreground="#666", wraplength=540, justify="left").grid(row=5, column=1, sticky="w", padx=4)
    su_dl = tk.BooleanVar(value=True)
    su_ult = tk.BooleanVar(value=True)
    ttk.Checkbutton(su, text="Download the updates my folder lacks from Sony's update server (0.32 GB)",
                    variable=su_dl).grid(row=6, column=0, columnspan=3, sticky="w")
    ttk.Checkbutton(su, text="Also set up the Ultimate Edition (the Japanese 1.27 version shown in English, with "
                         "extra characters; 1.73 GB more download)",
                    variable=su_ult).grid(row=7, column=0, columnspan=3, sticky="w")
    sbf = ttk.Frame(su)
    sbf.grid(row=8, column=0, columnspan=3, sticky="we", pady=4)
    su_log = tk.Text(su, height=12, width=80, wrap="word", state="disabled")
    su_log.grid(row=9, column=0, columnspan=3, sticky="we")
    su_prog = ttk.Progressbar(su, mode="indeterminate")
    su_prog.grid(row=10, column=0, columnspan=3, sticky="we", pady=2)
    su_job = {"proc": None}
    su_q = queue.Queue()

    def su_add(text):
        su_log.config(state="normal")
        su_log.insert("end", text)
        su_log.see("end")
        su_log.config(state="disabled")

    def su_pump():
        try:
            while True:
                item = su_q.get_nowait()
                if item is None:
                    su_prog.stop()
                    rc = su_job["proc"].returncode if su_job["proc"] else 0
                    su_add("\n[setup] %s\n" % ("finished" if rc == 0 else "stopped, exit code %s" % rc))
                    lp = su_job.get("log_path")
                    su_job["proc"] = None
                    if rc == 0:
                        ed = ready_edition(dict(s, edition=ed_key()), state["file"])
                        if ed != ed_key():          # a disc-only setup: show the Ultimate Edition
                            ed_var.set(EDITIONS[ed])
                            apply_edition()
                    refresh_all()
                    if rc == 0:
                        txt, col, tab = setup_done_branch(state.get("need"), setup_unfinished(state["file"]))
                        nb.select(tab)
                        show(txt, col)
                    else:
                        nb.select(0)
                        su_add("[setup] Setup stopped before it finished. The output above is saved in %s\n"
                               % (lp or "no log (the logs folder could not be written)"))
                        show(SETUP_FAILED_TEXT + (" Log: %s" % lp if lp else ""), "#b00")
                else:
                    su_add(item)
        except queue.Empty:
            pass
        if su_job["proc"]:
            root.after(150, su_pump)

    def su_start():
        src = su_src.get().strip()
        if su_job["proc"]:
            return
        if not src or not os.path.isdir(src):
            su_add("[error] Pick the folder that holds your .pkg and .rap files first.\n")
            return
        dest = os.path.dirname(os.path.abspath(state["file"]))
        problem = setup_preflight(dest, HERE)
        if problem:
            su_add("[error] %s\n" % problem)
            messagebox.showerror("Cannot start setup", problem)
            return
        argv = self_command("--setup", src, dest)
        if su_flash.get().strip():
            argv += ["--dev-flash", su_flash.get().strip()]
        if su_idps.get().strip():
            argv += ["--idps", su_idps.get().strip()]
        argv += setup_choice_args(su_dl.get(), su_ult.get())
        su_add("[setup] install folder: %s\n" % dest)
        try:
            p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, creationflags=0x08000000 if os.name == "nt" else 0)
        except OSError as e:
            su_add("[error] could not start: %s\n" % e)
            return
        su_job["proc"] = p
        slog, su_job["log_path"] = open_setup_log(state["file"])
        if slog is not None:
            try:
                slog.write(("[launcher] %s\n[launcher] %s\n\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                        scrub_text(subprocess.list2cmdline(argv)))).encode("utf-8"))
            except OSError:
                pass
        su_prog.start(12)

        def reader():
            try:
                for raw in iter(p.stdout.readline, b""):
                    if slog is not None:
                        try:
                            slog.write(raw)
                        except OSError:
                            pass
                    su_q.put(raw.decode("utf-8", "replace"))
            except (OSError, ValueError):
                pass
            finally:
                try:
                    p.wait()
                except Exception:                              # noqa: BLE001
                    pass
                if slog is not None:
                    try:
                        slog.write(("\n[launcher] setup exited with code %s\n" % p.returncode).encode("utf-8"))
                    except OSError:
                        pass
                    try:
                        slog.close()
                    except OSError:
                        pass
                su_q.put(None)
        threading.Thread(target=reader, daemon=True).start()
        root.after(150, su_pump)

    def su_stop():
        p = su_job["proc"]
        if p and p.pid:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True,
                           creationflags=0x08000000 if os.name == "nt" else 0)
    ttk.Button(sbf, text="Set up from my files", command=su_start).pack(side="left")
    ttk.Button(sbf, text="Stop", command=su_stop).pack(side="left", padx=6)

    # ---- Display
    d = tab("Display")
    ttk.Label(d, text="Resolution").grid(row=0, column=0, sticky="w", pady=2)
    ttk.Combobox(d, textvariable=var("resolution"), state="readonly",
                 values=[r[0] for r in RESOLUTIONS]).grid(row=0, column=1, sticky="w", padx=4)
    ttk.Label(d, text="Custom width / height").grid(row=1, column=0, sticky="w", pady=2)
    cf = ttk.Frame(d)
    cf.grid(row=1, column=1, sticky="w", padx=4)
    ttk.Entry(cf, textvariable=var("width", tk.IntVar), width=7).pack(side="left")
    ttk.Label(cf, text=" x ").pack(side="left")
    ttk.Entry(cf, textvariable=var("height", tk.IntVar), width=7).pack(side="left")
    ttk.Label(d, text="Aspect mode").grid(row=2, column=0, sticky="w", pady=2)
    ttk.Combobox(d, textvariable=var("aspect"), state="readonly",
                 values=["stretch", "fit", "expand (ultrawide)"]).grid(
        row=2, column=1, sticky="w", padx=4)
    V["aspect"].set("expand (ultrawide)" if s["aspect"] == "expand" else s["aspect"])
    ttk.Label(d, text="stretch fills the window. fit keeps 16:9 with black bars. "
                      "expand widens the view on ultrawide screens.",
              foreground="#666", wraplength=520).grid(row=3, column=1, sticky="w", padx=4)
    ttk.Label(d, text="Window").grid(row=4, column=0, sticky="w", pady=2)
    mf = ttk.Frame(d)
    mf.grid(row=4, column=1, sticky="w", padx=4)
    var("window_mode")
    for m in WINDOW_MODES:
        ttk.Radiobutton(mf, text=m, value=m, variable=V["window_mode"]).pack(side="left", padx=4)

    # ---- Frame rate
    fr = tab("Frame rate")
    ttk.Label(fr, text="Frame rate").grid(row=0, column=0, sticky="w", pady=2)
    fps_var = var("fps")
    fps_box = ttk.Combobox(fr, textvariable=fps_var, state="readonly", values=FPS_CHOICES)
    fps_box.grid(row=0, column=1, sticky="w", padx=4)
    ttk.Label(fr, text="Sets HSG_FPS. Rates above 30 apply on the course; game logic stays "
                       "at 30 and the frames between are interpolated, so the game runs at "
                       "its normal speed. Menus stay at 30 and the swing gauge at 60. "
                       "Match monitor uses the refresh rate of the game window's display.",
              foreground="#a60", wraplength=520).grid(row=1, column=1, sticky="w", padx=4)
    vs_box = ttk.Checkbutton(fr, text="Vsync (off: no rate limit from the display; tearing unless "
                                      "the display has VRR)",
                             variable=var("vsync", tk.BooleanVar))
    vs_box.grid(row=2, column=1, sticky="w", padx=4, pady=2)
    fps_note = ttk.Label(fr, text="", foreground="#b00", wraplength=520)
    fps_note.grid(row=3, column=1, sticky="w", padx=4, pady=4)
    ttk.Label(fr, text="Graphics").grid(row=4, column=0, sticky="w", pady=2)
    ttk.Combobox(fr, textvariable=var("graphics"), state="readonly",
                 values=list(GRAPHICS_PRESETS)).grid(row=4, column=1, sticky="w", padx=4)
    ttk.Label(fr, text="For weak PCs. Low draws 67% of the width and height and stretches "
                       "the image to the window; Very low draws 50%. Both also skip a draw "
                       "while its shader is being built, so there are fewer pauses but an "
                       "object can be missing for a few frames.",
              foreground="#666", wraplength=520).grid(row=5, column=1, sticky="w", padx=4)

    # ---- Textures
    t = tab("Textures")
    ttk.Checkbutton(t, text="Use an HD texture pack", variable=var("tex_enable", tk.BooleanVar)
                    ).grid(row=0, column=1, sticky="w", padx=4, pady=2)
    row_path(t, 1, "tex_replace", "HD texture pack folder",
             hint="PNG or DDS replacement textures (--tex-replace). Off by default; with the box "
                  "ticked and a folder chosen the game loads matching textures.")
    ttk.Label(t, text="Texture memory cap (MB)").grid(row=3, column=0, sticky="w", pady=2)
    ttk.Spinbox(t, textvariable=var("tex_replace_mb", tk.IntVar), from_=64, to=16384,
                width=8).grid(row=3, column=1, sticky="w", padx=4)
    ttk.Label(t, text="GPU memory budget for the replacement textures (--tex-replace-mb, default 768).",
              foreground="#666", wraplength=520).grid(row=4, column=1, sticky="w", padx=4)
    row_path(t, 5, "tex_dump", "Texture dump folder",
             hint="Blank = off. Saves the game's textures for building an HD pack.")

    # ---- Save profiles
    sp = tab("Save profiles")
    ttk.Label(sp, text=("A profile is a separate save folder. The game takes one save root "
                        "(--savedata) and keeps its saves under it, so each named profile gets its "
                        "own root for each edition: profiles/<name>/<edition>/savedata next to the "
                        "settings file. The installed game data (hdd0) is shared and not copied.\n\n"
                        "Default keeps using the save folder you already have (the one set under "
                        "Advanced, or the game's own default). Nothing is moved or changed: a "
                        "new profile starts empty, or is a copy of a profile you pick."),
              wraplength=540, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
    pl = tk.Listbox(sp, height=6, exportselection=False)
    pl.grid(row=1, column=0, columnspan=2, sticky="we", pady=8)
    pl_info = ttk.Label(sp, text="", foreground="#666", wraplength=540, justify="left")
    pl_info.grid(row=2, column=0, columnspan=3, sticky="w")
    need_notes = [ttk.Label(sp, text="", foreground="#b00", wraplength=540, justify="left")]
    need_notes[0].grid(row=99, column=0, columnspan=3, sticky="w", pady=6)

    def refresh_profiles():
        names = [DEFAULT_PROFILE] + list(s["profiles"])
        prof_box.config(values=names)
        pl.delete(0, "end")
        for n in names:
            pl.insert("end", n)
        if prof_var.get() not in names:
            prof_var.set(DEFAULT_PROFILE)
        pl.selection_clear(0, "end")
        pl.selection_set(names.index(prof_var.get()))

    def profile_info(*_):
        cur = tmp_settings()
        sd = profile_savedata(cur, state["file"])
        pl_info.config(text="Saves for %s / %s: %s" % (
            EDITIONS[cur["edition"]], cur["profile"],
            sd or "(the game's own default, next to the exe)"))
        sv_note.config(text="Save folder: " + (sd or "(the game's own default, next to the exe)"))

    def new_profile(copy):
        name = simpledialog.askstring("New profile", "Profile name:", parent=root)
        if not name:
            return
        src = None
        if copy:
            src = prof_var.get()
            if not messagebox.askyesno("Copy saves", "Copy the saves of '%s' into the new profile '%s'?\n"
                                       "The original is only read, never changed." % (src, name)):
                return
        try:
            cur = tmp_settings()
            cur["profiles"] = list(s["profiles"])
            msg = create_profile(cur, state["file"], name.strip(), src)
            s["profiles"] = cur["profiles"]
        except (ValueError, OSError) as e:
            messagebox.showerror("Profile", str(e))
            return
        prof_var.set(name.strip())
        refresh_profiles()
        profile_info()
        show("Profile created.\n" + msg, "#060")

    pbf = ttk.Frame(sp)
    pbf.grid(row=3, column=0, columnspan=3, sticky="w", pady=6)
    ttk.Button(pbf, text="New empty profile...", command=lambda: new_profile(False)).pack(side="left")
    ttk.Button(pbf, text="New profile as a copy of the selected one...",
               command=lambda: new_profile(True)).pack(side="left", padx=6)

    def pick_from_list(_e=None):
        sel = pl.curselection()
        if sel:
            prof_var.set(pl.get(sel[0]))
            profile_info()
    pl.bind("<<ListboxSelect>>", pick_from_list)
    prof_box.bind("<<ComboboxSelected>>", lambda e: (refresh_profiles(), profile_info()))

    # ---- Ultimate setup
    us = tab("Ultimate setup")
    need_notes.append(ttk.Label(us, text="", foreground="#b00", wraplength=540, justify="left"))
    need_notes[1].grid(row=99, column=0, columnspan=3, sticky="w", pady=6)
    ttk.Label(us, text=("The Ultimate edition needs game data built from your own files: the US base "
                        "game (1.00) or a dumped Asia or Japanese disc, renamed for the JP program, "
                        "the JP updates 01.01 to 01.27 "
                        "layered on top, and English menus and text. This runs "
                        "build_ultimate_data.py with jp127_english.py and the bundled translation "
                        "table. Needs the JP updates already extracted (folders 01.01 .. 01.27, "
                        "each with a USRDIR folder). Nothing is written outside the output "
                        "folder."), wraplength=560, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
    row_path(us, 1, "ult_base", "Base game folder",
             hint="Holds PARAM.SFO and USRDIR: the US 1.00 game, or the PS3_GAME folder of an Asia "
                  "(BCAS20276) or Japanese (BCJS30089) disc dump.")
    row_path(us, 3, "ult_updates", "JP updates folder",
             hint="Holds the extracted updates 01.01 .. 01.27 (BCJS30089).")
    row_path(us, 5, "ult_us_updates", "US updates folder (optional)",
             hint="Extracted US updates 01.01 .. 01.03 (NPUA80864); more English text and textures.")
    row_path(us, 7, "ult_out", "Output folder",
             hint="Blank = the default. Gets game/ and hdd0/ (several GB; hard links on the same drive).")
    dry_var = tk.BooleanVar(value=False)
    ubf = ttk.Frame(us)
    ubf.grid(row=9, column=0, columnspan=3, sticky="we", pady=4)
    log_box = tk.Text(us, height=9, width=80, wrap="word", state="disabled")
    log_box.grid(row=10, column=0, columnspan=3, sticky="we")
    prog = ttk.Progressbar(us, mode="indeterminate")
    prog.grid(row=11, column=0, columnspan=3, sticky="we", pady=2)
    job = {"proc": None}
    lines_q = queue.Queue()

    def log_add(text):
        log_box.config(state="normal")
        log_box.insert("end", text)
        log_box.see("end")
        log_box.config(state="disabled")

    def pump():
        try:
            while True:
                item = lines_q.get_nowait()
                if item is None:
                    prog.stop()
                    rc = job["proc"].returncode if job["proc"] else 0
                    log_add("\n[launcher] finished, exit code %s\n" % rc)
                    job["proc"] = None
                    refresh_all()
                else:
                    log_add(item)
        except queue.Empty:
            pass
        if job["proc"]:
            root.after(150, pump)

    def start_job(argv, title):
        if job["proc"]:
            messagebox.showinfo(title, "Another job is still running.")
            return
        log_add("\n[launcher] %s\n[launcher] %s\n" % (title, subprocess.list2cmdline(argv)))
        flags = 0x08000000 if os.name == "nt" else 0            # CREATE_NO_WINDOW
        try:
            p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, creationflags=flags)
        except OSError as e:
            log_add("[error] could not start: %s\n" % e)
            return
        job["proc"] = p
        prog.start(12)

        def reader():
            for raw in iter(p.stdout.readline, b""):
                lines_q.put(raw.decode("utf-8", "replace"))
            p.wait()
            lines_q.put(None)
        threading.Thread(target=reader, daemon=True).start()
        root.after(150, pump)

    def ult_dirs():
        cur = tmp_settings()
        return ult_defaults(cur, state["file"])

    def run_setup(dry):
        argv = self_command("--ultimate-setup", *ult_setup_args(ult_dirs(), dry))
        start_job(argv, "Ultimate setup" + (" (dry run, writes nothing)" if dry else ""))

    ttk.Button(ubf, text="Build the Ultimate data", command=lambda: run_setup(False)).pack(side="left")
    ttk.Button(ubf, text="Dry run (check only)", command=lambda: run_setup(True)).pack(side="left", padx=6)

    def stop_job():
        p = job["proc"]
        if p and p.pid:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True,
                           creationflags=0x08000000 if os.name == "nt" else 0)
    ttk.Button(ubf, text="Stop", command=stop_job).pack(side="left")

    def extract_pkgs():
        src = filedialog.askdirectory(title="Folder with the JP update .pkg files")
        if not src:
            return
        pkgs = sorted(f for f in os.listdir(src) if f.lower().endswith(".pkg") and pkg_version(f))
        if not pkgs:
            messagebox.showerror("Extract", "No update .pkg files with a version (-A0101-V...) in that folder.")
            return
        if not pkg_extract_script():
            messagebox.showerror("Extract", "The PKG extractor is not part of this build. "
                                            "Extract the updates yourself into folders 01.01 .. 01.27.")
            return
        dst = _abs(os.path.dirname(os.path.abspath(state["file"])), V["ult_updates"].get()) or \
            filedialog.askdirectory(title="Where to put the extracted updates (01.01 .. 01.27)")
        if not dst:
            return
        V["ult_updates"].set(os.path.normpath(dst))
        steps = []
        for f in pkgs:
            o = os.path.join(dst, pkg_version(f))
            if os.path.isfile(os.path.join(o, ".done")):
                continue
            steps.append((os.path.join(src, f), o))
        if not steps:
            log_add("[pkg] everything in that folder is already extracted\n")
            return
        if not messagebox.askyesno("Extract", "Extract %d package(s) to %s?" % (len(steps), dst)):
            return
        def chain():
            for pkg, o in steps:
                os.makedirs(o, exist_ok=True)
                lines_q.put("[pkg] %s -> %s\n" % (os.path.basename(pkg), o))
                p = subprocess.Popen(self_command("--pkg-extract", pkg, o), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     creationflags=0x08000000 if os.name == "nt" else 0)
                job["proc"] = p
                tail = b""
                for raw in iter(p.stdout.readline, b""):
                    tail = raw
                    lines_q.put(raw.decode("utf-8", "replace"))
                p.wait()
                if p.returncode == 0:
                    open(os.path.join(o, ".done"), "w").close()
                else:
                    lines_q.put("[error] extraction failed (exit %s): %s\n" % (p.returncode, os.path.basename(pkg)))
                    break
            lines_q.put(None)
        job["proc"] = type("Pending", (), {"returncode": 0, "pid": None})()
        prog.start(12)
        threading.Thread(target=chain, daemon=True).start()
        root.after(150, pump)
    ttk.Button(ubf, text="Extract JP update PKGs...", command=extract_pkgs).pack(side="left", padx=6)

    # ---- Advanced
    a = tab("Advanced")
    ttk.Label(a, text="Paths below belong to the edition chosen at the top. Blank = automatic "
                      "(see the grey text) or the exe's own default; no flag is passed for it.",
              foreground="#666", wraplength=560).grid(row=0, column=0, columnspan=3, sticky="w")
    hint_lbl = {}

    def adv_row(r, key, label, is_dir=True):
        row_path(a, r, key, label, is_dir=is_dir, store=PV)
        hint_lbl[key] = ttk.Label(a, text="", foreground="#666", wraplength=520)
        hint_lbl[key].grid(row=r + 1, column=1, sticky="w", padx=4)
    adv_row(1, "exe", "Game program (exe)", is_dir=False)
    adv_row(3, "elf", "EBOOT.elf", is_dir=False)
    adv_row(5, "game_dir", "Game folder")
    adv_row(7, "hdd0", "hdd0 folder")
    adv_row(9, "hdd1", "hdd1 folder")
    adv_row(11, "savedata", "Save data folder (Default profile)")
    adv_row(13, "dev_flash", "dev_flash folder")
    row_path(a, 15, "tweaks", "Guest tweaks file (EXPERIMENTAL)", is_dir=False,
             hint="Blank = off (HSG_TWEAKS, patch 0059).")
    ttk.Checkbutton(a, text="Mute audio", variable=var("mute", tk.BooleanVar)).grid(
        row=17, column=1, sticky="w", padx=4, pady=2)
    ttk.Label(a, text="Extra arguments").grid(row=18, column=0, sticky="w", pady=2)
    ttk.Entry(a, textvariable=var("extra_args"), width=52).grid(row=18, column=1, sticky="we", padx=4)
    ttk.Checkbutton(a, text="Sell DLC clubs and balls (classes 3-4) in the shop when not owned",
                    variable=var("dlc_earn", tk.BooleanVar)).grid(row=19, column=1, sticky="w", padx=4, pady=2)

    status = tk.Text(root, height=7, width=84, wrap="word", state="disabled")
    status.pack(fill="x", padx=8)

    def show(text, color="black"):
        status.config(state="normal", fg=color)
        status.delete("1.0", "end")
        status.insert("end", text)
        status.config(state="disabled")

    def ed_key():
        return "ult" if ed_var.get() == EDITIONS["ult"] else "us"

    def store_paths():
        for k in ED_KEYS:
            s["editions"][cur_ed["v"]][k] = PV[k].get().strip()

    def load_paths():
        for k in ED_KEYS:
            PV[k].set(s["editions"][cur_ed["v"]][k])

    def tmp_settings():
        """Settings as the window shows them (without writing)."""
        out = copy.deepcopy(s)
        for k in GLOBAL_KEYS:
            if k in V:
                try:
                    out[k] = V[k].get()
                except tk.TclError:
                    out[k] = DEFAULTS[k]
        out["edition"] = ed_key()
        out["profile"] = prof_var.get()
        out["unlocks"] = next((k for k, v in UNLOCK_MODES.items() if v == unl_var.get()), "original")
        out["ticket_rate"] = tr_var.get().rstrip("x") or "1"
        out["editions"][cur_ed["v"]] = {k: PV[k].get().strip() for k in ED_KEYS}
        if out["aspect"].startswith("expand"):
            out["aspect"] = "expand"
        for k in ("width", "height", "tex_replace_mb"):
            try:
                out[k] = int(out[k])
            except (TypeError, ValueError, tk.TclError):
                out[k] = DEFAULTS[k]
        if fps_locked(out):             # the on-screen rate is locked to 30; keep the US choice
            out["fps"] = state["fps_saved"]
        else:
            state["fps_saved"] = out["fps"]
        return out

    def apply_edition(*_):
        new = ed_key()
        if new != cur_ed["v"]:
            store_paths()
            cur_ed["v"] = new
            load_paths()
        if fps_locked({"edition": new}):
            fps_box.config(state="disabled")
            vs_box.config(state="disabled")
            if V["fps"].get() != "30 (stock)":
                state["fps_saved"] = V["fps"].get()
            V["fps"].set("30 (stock)")
            fps_note.config(text="Not available for the Ultimate edition: rates above 30 (60, 120, "
                                 "144, 165, 180, 240, Unlocked, Match monitor) are greyed out because "
                                 "the frame-rate code stands down on the JP 1.27 program. It runs at "
                                 "the stock 30.")
        else:
            fps_box.config(state="readonly")
            vs_box.config(state="normal")
            V["fps"].set(state["fps_saved"] if state["fps_saved"] else "30 (stock)")
            fps_note.config(text="")
        ult = new == "ult"
        unl_box.config(state="readonly" if ult else "disabled")
        grind = ult and unl_var.get() == UNLOCK_MODES["grind"]
        tr_box.config(state="readonly" if grind else "disabled")
        if ult:
            unl_note.config(text=UNLOCK_HELP[next(k for k, v in UNLOCK_MODES.items() if v == unl_var.get())]
                            + ("  " + TICKET_HELP if grind else ""))
        else:
            unl_note.config(text="Unlocks and ticket rate are for the Ultimate edition only.")
        refresh_hints()
        profile_info()
        check()

    def refresh_hints():
        cur = tmp_settings()
        for k, lbl in hint_lbl.items():
            if k == "exe":
                lbl.config(text="Blank = %s" % find_exe(cur, state["file"]))
            elif k == "savedata":
                lbl.config(text="Blank = %s" % (eff_path(cur, state["file"], k) or
                                                "the game's own default (<exe folder>/savedata)"))
            else:
                lbl.config(text="Blank = %s" % (eff_path(cur, state["file"], k) or
                                                "the exe's own default (<exe folder>/%s)" % k.replace("_", "-")))

    def refresh_all():
        refresh_hints()
        profile_info()
        check()

    def refresh_banner():
        need = needs_setup(s, state["file"])
        state["need"] = need
        banner.config(text=setup_text(state["file"]))
        if need:
            banner.grid()
        else:
            banner.grid_remove()
        for n in need_notes:
            n.config(text=("Setup did not finish last time (Set up tab)." if setup_unfinished(state["file"])
                           else "Set up the game first (Set up tab).") if need else "")
        return need

    def check():
        cur = tmp_settings()
        errs, warns = validate(cur, state["file"])
        head = "%s, profile %s\n" % (EDITIONS[cur["edition"]], cur["profile"])
        if refresh_banner():
            show(setup_text(state["file"]), "#b00")
            return cur, errs
        if errs:
            show(head + "ERROR\n" + "\n".join(errs), "#b00")
        else:
            argv, env, _ = build_command(cur, state["file"])
            show(head + "OK\n" + "\n".join(warns + [format_command(argv, env)]), "#060" if not warns else "#a60")
        return cur, errs

    def commit():
        cur = tmp_settings()
        for k in GLOBAL_KEYS:
            s[k] = cur[k]
        s["editions"] = cur["editions"]
        s["profile"] = cur["profile"]
        s["edition"] = cur["edition"]
        return cur

    def save():
        cur = commit()
        check()
        save_settings(state["file"], cur)
        messagebox.showinfo("Saved", "Saved to " + state["file"])

    def play():
        cur = commit()
        _, errs = check()
        if state.get("need"):
            messagebox.showinfo("Set up the game first", setup_text(state["file"]))
            nb.select(0)
            su_entry.focus_set()
            return
        if errs:
            messagebox.showerror("Cannot start", "\n".join(errs))
            return
        save_settings(state["file"], cur)
        try:
            proc = launch(cur, state["file"])
            state["proc"] = proc
        except Exception as e:                                # noqa: BLE001
            messagebox.showerror("Launch failed", str(e))
            return
        t0 = time.time()

        def watch_start():          # the game's errors go to the log; show a quick failure here
            rc = proc.poll()
            if rc is None:
                if time.time() - t0 < EARLY_EXIT_S:
                    root.after(500, watch_start)
            elif rc != 0:
                error_dialog("The game stopped", early_exit_message(rc, getattr(proc, "log_path", "")))
        root.after(500, watch_start)

    def choose_folder():
        p = filedialog.askdirectory(title="Folder for " + SETTINGS_NAME)
        if p:
            state["file"] = os.path.join(p, SETTINGS_NAME)
            root.title("Hot Shots Golf Launcher - " + state["file"])
            refresh_all()

    # ---- updates (tools/hsg_update.py): at most one check a day, notes, Update now / Later / Skip
    ui_q = queue.Queue()
    upd = {"win": None, "busy": False, "downloading": False}
    install_dir = os.environ.get("HSG_UPDATE_DIR") or (HERE if FROZEN else "")

    def ui_pump():
        try:
            run_queued(ui_q)
        finally:
            reschedule(root, 200, ui_pump)

    def game_running():
        p = state.get("proc")
        return bool(p and p.poll() is None)

    def on_root_close():
        if upd["downloading"] and not messagebox.askyesno(
                "Update in progress", "The launcher is installing an update. Quitting now can leave it "
                                      "half installed. Quit anyway?"):
            return
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_root_close)

    def finish_update(info):
        messagebox.showinfo("Updated", "Hot Shots Golf %s is installed. Your saves and settings were not "
                                       "touched. The launcher restarts now." % info["version"])
        if U.restart(install_dir):
            root.destroy()

    def show_update(info, manual=False):
        if not U or upd["downloading"] or (upd["win"] and upd["win"].winfo_exists()):
            return
        w = tk.Toplevel(root)
        upd["win"] = w
        w.title("Update available")
        w.transient(root)
        w.columnconfigure(0, weight=1)
        ttk.Label(w, text="Hot Shots Golf %s is out. This launcher is %s." % (info["version"], U.current_version()),
                  font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w", padx=10, pady=(10, 4))
        nt = tk.Text(w, height=14, width=84, wrap="word")
        nt.insert("end", info["notes"].strip() or "(this release has no notes)")
        nt.config(state="disabled")
        nt.grid(row=1, column=0, sticky="nsew", padx=10)
        msg = ttk.Label(w, text="Update now downloads the new version, checks it, and replaces only the program "
                                "files. Saves, settings and your game files are not touched.",
                        wraplength=560, foreground="#666")
        msg.grid(row=2, column=0, sticky="w", padx=10, pady=4)
        bar = ttk.Progressbar(w, mode="determinate", maximum=100)
        bar.grid(row=3, column=0, sticky="we", padx=10)
        bb = ttk.Frame(w)
        bb.grid(row=4, column=0, sticky="we", padx=10, pady=8)
        btns = []

        def close(skip=False):
            if upd["downloading"]:                              # a download is running: keep the window
                msg.config(text="The update is downloading. Wait for it to finish; the launcher restarts "
                                "when it is done.", foreground="#666")
                return
            if skip:
                update_pref(state["file"], "update_skip", info["tag"], s)
            w.destroy()

        def go():
            if not install_dir:
                messagebox.showinfo("Update", "This copy runs from source. Updating works from the release "
                                              "HotShotsGolfLauncher.exe.", parent=w)
                return
            if game_running():
                messagebox.showinfo("Update", "Close the game first, then press Update now.", parent=w)
                return
            upd["downloading"] = True
            for b in btns:
                b.config(state="disabled")

            def prog(done, total):
                if total:
                    ui_q.put(lambda: bar.config(value=100.0 * done / total))

            def work():
                try:
                    U.fetch_and_apply(info, install_dir, log=lambda m: ui_q.put(lambda: msg.config(text=m)), progress=prog)
                except Exception as e:                            # noqa: BLE001  never leave the window stuck
                    err = str(e) if isinstance(e, U.UpdateError) else (
                        "The update did not finish (%s: %s). Your saves and settings were not touched. "
                        "Try again later." % (type(e).__name__, e))

                    def fail():
                        upd["downloading"] = False
                        if not w.winfo_exists():
                            return
                        for b in btns:
                            b.config(state="normal")
                        bar.config(value=0)
                        msg.config(text=err, foreground="#b00")
                    ui_q.put(fail)
                    return

                def ok():
                    upd["downloading"] = False
                    try:
                        if w.winfo_exists():
                            w.destroy()
                    except tk.TclError:
                        pass
                    finish_update(info)
                ui_q.put(ok)
            try:
                threading.Thread(target=work, daemon=True).start()
            except RuntimeError as e:                              # never leave the window stuck
                upd["downloading"] = False
                for b in btns:
                    b.config(state="normal")
                messagebox.showerror("Update", "The update could not start: %s" % e, parent=w)

        btns.append(ttk.Button(bb, text="Update now", command=go))
        btns.append(ttk.Button(bb, text="Later", command=close))
        btns.append(ttk.Button(bb, text="Skip this version", command=lambda: close(True)))
        for b in btns:
            b.pack(side="left", padx=(0, 6))
        ttk.Checkbutton(bb, text="Check for updates once a day", variable=V["update_check"],
                        command=lambda: update_pref(state["file"], "update_check", bool(V["update_check"].get()), s)
                        ).pack(side="right")
        w.protocol("WM_DELETE_WINDOW", close)
        state["update_shown"] = info["version"]

    def start_update_check(manual=False):
        if not U or upd["busy"]:
            return
        upd["busy"] = True

        def work():
            try:
                info = U.find_update()
                err = ""
            except U.UpdateError as e:
                info, err = None, str(e)
            except Exception as e:                            # noqa: BLE001  always show a result
                info, err = None, "The update check failed (%s: %s). Try again later." % (type(e).__name__, e)
            upd["busy"] = False

            def done():
                if not err:
                    update_pref(state["file"], "update_last", int(time.time()), s)
                if err:
                    if manual:
                        messagebox.showinfo("Check for updates", err)
                elif info and info["newer"] and (manual or s.get("update_skip") != info["tag"]):
                    show_update(info, manual)
                elif manual:
                    messagebox.showinfo("Check for updates", "You have the newest version (%s)." % U.current_version())
            ui_q.put(done)
        threading.Thread(target=work, daemon=True).start()

    # ---- diagnostics: open the logs folder, copy a scrubbed help block to the clipboard
    def open_logs_folder():
        d = logs_dir(state["file"])
        try:
            os.makedirs(d, exist_ok=True)
            if os.name == "nt":
                os.startfile(d)                                # noqa: S606
            else:
                subprocess.Popen(["xdg-open", d])
        except OSError as e:
            messagebox.showerror("Open logs folder", "Could not open %s (%s)." % (d, e))

    diag = {"busy": False}

    def copy_diagnostics():
        if diag["busy"]:
            return
        diag["busy"] = True
        prev_text = status.get("1.0", "end-1c")
        prev_color = str(status.cget("fg"))
        show(GATHERING_TEXT, "#666")

        def work():
            try:
                ver = U.current_version() if U else ""
                text = diagnostics_text(state["file"], ver)
            except Exception as e:                            # noqa: BLE001
                text = "Diagnostics could not be gathered: %s: %s" % (type(e).__name__, e)

            def put():
                diag["busy"] = False
                if status_after_diag(status.get("1.0", "end-1c"), prev_text) == prev_text:
                    show(prev_text, prev_color)
                root.clipboard_clear()
                root.clipboard_append(text)
                root.update()
                messagebox.showinfo("Copy diagnostics", "Diagnostics are on the clipboard. Paste them into "
                                                        "your message when you ask for help.")
            ui_q.put(put)
        threading.Thread(target=work, daemon=True).start()

    def error_dialog(title, text):
        w = tk.Toplevel(root)
        w.title(title)
        w.transient(root)
        ttk.Label(w, text=text, wraplength=520, justify="left").grid(row=0, column=0, columnspan=3, padx=12,
                                                                     pady=12, sticky="w")
        ttk.Button(w, text="Open logs folder", command=open_logs_folder).grid(row=1, column=0, padx=12, pady=(0, 12))
        ttk.Button(w, text="Copy diagnostics", command=copy_diagnostics).grid(row=1, column=1, pady=(0, 12))
        ttk.Button(w, text="OK", command=w.destroy).grid(row=1, column=2, padx=12, pady=(0, 12), sticky="e")
        w.columnconfigure(2, weight=1)

    bf = ttk.Frame(root)
    bf.pack(fill="x", padx=8, pady=(8, 0))
    df = ttk.Frame(root)
    df.pack(fill="x", padx=8, pady=(4, 8))
    ttk.Label(df, text="Need help?", foreground="#666").pack(side="left")
    ttk.Button(df, text="Open logs folder", command=open_logs_folder).pack(side="left", padx=4)
    ttk.Button(df, text="Copy diagnostics", command=copy_diagnostics).pack(side="left")
    ttk.Button(bf, text="Check", command=check).pack(side="left")
    ttk.Button(bf, text="Settings folder...", command=choose_folder).pack(side="left", padx=4)
    if U:
        ttk.Button(bf, text="Check for updates", command=lambda: start_update_check(True)).pack(side="left", padx=4)
        ttk.Checkbutton(bf, text="Check once a day", variable=var("update_check", tk.BooleanVar),
                        command=lambda: update_pref(state["file"], "update_check", bool(V["update_check"].get()), s)
                        ).pack(side="left", padx=4)
    ttk.Button(bf, text="Save", command=save).pack(side="right")
    ttk.Button(bf, text="Save and Play", command=play).pack(side="right", padx=4)
    ed_box.bind("<<ComboboxSelected>>", apply_edition)
    unl_box.bind("<<ComboboxSelected>>", apply_edition)
    tr_box.bind("<<ComboboxSelected>>", apply_edition)
    prof_box.bind("<<ComboboxSelected>>", lambda e: (refresh_profiles(), profile_info(), check()), add="+")
    root.title("Hot Shots Golf Launcher - " + state["file"])
    load_paths()
    refresh_profiles()
    apply_edition()

    # ---- first run, a folder dropped on the exe or the window
    def take_folder(paths):
        d = folder_from_paths(paths)
        if not d:
            return
        su_src.set(d)
        nb.select(0)
        su_entry.focus_set()
        su_add("[setup] folder: %s%s" % (d, chr(10)))
        dump_state(False)

    def dump_state(again=True):
        """Write what the window shows to HSG_UI_STATE (a test hook; unset in normal use)."""
        path = os.environ.get("HSG_UI_STATE")
        if not path:
            return
        try:
            data = {"tab": nb.tab(nb.select(), "text"), "su_src": su_src.get(), "need_setup": bool(state.get("need")),
                    "focus": str(root.tk.call("focus", "-lastfor", str(root))), "su_entry": str(su_entry),
                    "banner_shown": bool(banner.winfo_ismapped()), "update_shown": state.get("update_shown", ""),
                    "drop_hook": bool(getattr(root, "_hsg_drop", None)), "drop_seen": getattr(root, "_hsg_drop_seen", None), "status": status.get("1.0", "end").strip()}
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except (OSError, tk.TclError):
            pass
        if again:
            root.after(400, dump_state)

    enable_file_drop(root, take_folder)
    if os.environ.get("HSG_SELFTEST_DROP"):
        root.after(2500, lambda: post_test_drop(root, os.environ["HSG_SELFTEST_DROP"]))
    if U:
        try:
            U.recover(install_dir) if install_dir else None
        except OSError:
            pass
    if drop_folder:
        take_folder([drop_folder])
    elif refresh_banner():
        nb.select(0)
        su_entry.focus_set()
    else:
        nb.select(1)
    ui_pump()
    if U and not os.environ.get("HSG_NO_UPDATE_CHECK") and U.check_due(s["update_check"], s["update_last"]):
        root.after(1200, start_update_check)
    root.after(300, lambda: (su_entry.focus_set() if state.get("need") or drop_folder else None))
    root.after(500, dump_state)
    root.mainloop()


# --------------------------------------------------------------------- CLI main

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if FROZEN and argv and argv[0].startswith("-"):
        attach_stdio()
    if argv and argv[0] in ("--ultimate-setup", "--pkg-extract", "--setup", "--update"):
        return run_tool(argv)
    if argv and not argv[0].startswith("-") and os.path.exists(argv[0]):
        # A folder (or files) dropped on the exe arrive as plain arguments: open Set up with it filled in.
        run_gui(settings_path(None), folder_from_paths(argv))
        return 0
    ap = argparse.ArgumentParser(description="Hot Shots Golf launcher")
    ap.add_argument("--settings", help="settings file or folder (default: hsg_settings.json beside the launcher)")
    ap.add_argument("--exe", help="override the exe path of the chosen edition for this run")
    ap.add_argument("--edition", choices=sorted(EDITIONS), help="us or ult, for this run")
    ap.add_argument("--profile", help="save profile name, for this run")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="override a top-level setting for this run (value is JSON, else text)")
    ap.add_argument("--out-file", help="also write the --print-command text to this file")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--print-command", action="store_true", help="print the command and env, do not launch")
    g.add_argument("--run", action="store_true", help="launch from the saved settings, no window")
    a = ap.parse_args(argv)

    sf = settings_path(a.settings)
    if a.print_command or a.run:
        s = load_settings(sf)
        if a.edition:
            s["edition"] = a.edition
        else:
            s["edition"] = ready_edition(s, sf)
        if a.profile:
            s["profile"] = a.profile
            if a.profile != DEFAULT_PROFILE and a.profile not in s["profiles"]:
                s["profiles"].append(a.profile)     # this run only; nothing is saved here
        for kv in a.set:
            k, _, v = kv.partition("=")
            k = {"HSG_UNLOCKS": "unlocks", "HSG_TICKET_RATE": "ticket_rate"}.get(k, k)
            if k not in GLOBAL_KEYS:
                print("error: unknown setting " + k, file=sys.stderr)
                return 2
            try:
                s[k] = json.loads(v)
            except ValueError:
                s[k] = v
        if a.exe:
            s["editions"][s["edition"]]["exe"] = os.path.abspath(a.exe)
        errs, warns = validate(s, sf)
        for w in warns:
            print("warning: " + w, file=sys.stderr)
        for e in errs:
            print("error: " + e, file=sys.stderr)
        if a.print_command:
            cmd, env, _ = build_command(s, sf)
            text = format_command(cmd, env)
            print(text)
            if a.out_file:
                with open(a.out_file, "w", encoding="utf-8") as f:
                    f.write("edition=%s profile=%s errors=%d\n%s\n" % (s["edition"], s["profile"], len(errs), text))
            return 1 if errs else 0
        if errs:
            return 1
        return launch(s, sf, wait=True).returncode
    run_gui(sf)
    return 0


if __name__ == "__main__":
    sys.exit(main())
