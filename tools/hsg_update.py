#!/usr/bin/env python3
"""Launcher auto-update: find a newer release on GitHub, download it, check it, swap the program files.

    HotShotsGolfLauncher.exe --update [--check] [--yes] [--no-restart] [--install-dir <dir>]

The window runs the same code (tools/hsg_launcher.py): at most once a day it asks for the release list,
and when a newer version exists it shows the notes with Update now, Later and Skip this version.

How an update is applied (modeled on the PS4 port's launcher)
  * The release list (/releases, not /releases/latest) is used because every release here is a
    pre-release, and /releases/latest skips those. The newest version number wins; drafts are ignored.
  * The zip and its .sha256 are downloaded to <install>/update/download. The zip's SHA-256 must match
    the .sha256 file before a single byte is unpacked. A mismatch changes nothing.
  * Only program files are replaced: the exes, fonts, docs and licenses that the zip carries. Anything
    in PROTECTED (game, hdd0, hdd1, saves, profiles, settings, EBOOT.elf, the Ultimate data, dev_flash,
    logs) is never written, even if a zip held it.
  * Each old file is renamed into <install>/update/backup first (Windows lets a running exe be renamed),
    then the new one is moved in. Every step goes into update/journal.json first. Any failure moves
    the old files back. A journal left behind by a crash is undone the next time the launcher starts.
  * HSG_UPDATE_API replaces the API base (default: the repository's GitHub API), for tests.
"""
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

FROZEN = bool(getattr(sys, "frozen", False))
HERE = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
BUNDLE = getattr(sys, "_MEIPASS", HERE)

REPO_API = "https://api.github.com/repos/finalpantasy/hot-shots-golf-ps3-recomp"
ENV_API = "HSG_UPDATE_API"
CHECK_EVERY_S = 24 * 3600
ZIP_RE = re.compile(r"^HotShotsGolfRecomp-v?(\d+\.\d+\.\d+)-win64\.zip$")

# Never touched by an update (matched against the path inside the install folder, lower case).
PROTECTED_DIRS = ("game/", "hdd0/", "hdd1/", "savedata/", "saves/", "profiles/", "dev_flash/", "logs/",
                  "work/", "update/", "ultimate/data/", "ultimate/hdd0/", "ultimate/hdd1/", "ultimate/savedata/",
                  "cache/", "shader_cache_d3d12/", "screenshots/")
PROTECTED_NAMES = ("hsg_settings.json", "eboot.elf", "jp127.elf")


class UpdateError(Exception):
    """A plain, user-facing failure. Nothing was changed when this is raised before 'applying'."""


def parse_version(text):
    m = re.match(r"^\s*v?(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def current_version():
    """The launcher's own version: the stamp the build bundles, else tools/build_launcher.py."""
    for p in (os.path.join(BUNDLE, "hsg_version.txt"),):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            pass
    try:
        with open(os.path.join(HERE, "build_launcher.py"), "r", encoding="utf-8") as f:
            m = re.search(r'^VERSION = "([\d.]+)"', f.read(), re.M)
            if m:
                return m.group(1)
    except OSError:
        pass
    return "0.0.0"


def api_base():
    return (os.environ.get(ENV_API) or REPO_API).rstrip("/")


def check_due(enabled, last_check, now=None):
    """True when the daily check should run: switched on and more than a day since the last one."""
    now = time.time() if now is None else now
    return bool(enabled) and (now - float(last_check or 0)) >= CHECK_EVERY_S


def _open(url, timeout=15):
    if not url.lower().startswith(("https://", "http://127.0.0.1", "http://localhost")) and not os.environ.get(ENV_API):
        raise UpdateError("Refusing a non-HTTPS update address: %s" % url)
    req = urllib.request.Request(url, headers={"User-Agent": "HotShotsGolfLauncher/" + current_version(),
                                               "Accept": "application/vnd.github+json, */*"})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except Exception as e:                                         # noqa: BLE001
        raise UpdateError("Could not reach the update server (%s). Check your connection and try again." % e)


def pick_release(releases, current):
    """The newest release with a win64 zip and its .sha256, as a dict, whatever its pre-release flag.
    Returns None when the list holds nothing usable. 'newer' says whether it beats `current`."""
    best = None
    for r in releases or []:
        if not isinstance(r, dict) or r.get("draft"):
            continue
        v = parse_version(r.get("tag_name") or r.get("name"))
        if not v:
            continue
        assets = {a.get("name"): a.get("browser_download_url") for a in r.get("assets") or [] if isinstance(a, dict)}
        zname = next((n for n in assets if n and ZIP_RE.match(n)), None)
        if not zname or (zname + ".sha256") not in assets:
            continue
        if best is None or v > best["vkey"]:
            best = {"vkey": v, "version": ".".join(map(str, v)), "tag": r.get("tag_name") or "",
                    "notes": r.get("body") or "", "zip_name": zname, "zip_url": assets[zname],
                    "sha_url": assets[zname + ".sha256"], "prerelease": bool(r.get("prerelease"))}
    if best:
        best["newer"] = best["vkey"] > (parse_version(current) or (0, 0, 0))
    return best


def find_update(current=None):
    """Ask the server for the release list -> pick_release(...)."""
    with _open(api_base() + "/releases?per_page=30") as resp:
        try:
            data = json.loads(resp.read().decode("utf-8"))
        except ValueError:
            raise UpdateError("The update server sent something that is not a release list.")
        except (OSError, http.client.HTTPException) as e:
            raise UpdateError("Could not read the release list from the update server (%s). "
                              "Check your connection and try again." % (e or type(e).__name__))
    return pick_release(data, current or current_version())


def download(url, dest, progress=None, limit=1 << 31):
    """Save url to dest. Every network or disk failure, a timeout and a short read become UpdateError."""
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with _open(url, 60) as resp, open(dest, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                done += len(chunk)
                if done > limit:
                    raise UpdateError("The download is larger than expected. Stopped.")
                out.write(chunk)
                if progress:
                    progress(done, total)
            if total and done != total:
                raise UpdateError("The download stopped early (%d of %d bytes). Try again." % (done, total))
    except UpdateError:
        raise
    except http.client.HTTPException as e:
        raise UpdateError("The download was cut off (%s). Check your connection and try again." % (type(e).__name__,))
    except TimeoutError:
        raise UpdateError("The update server stopped answering. Check your connection and try again.")
    except OSError as e:
        raise UpdateError("The download failed (%s). Check your connection and that the folder has free "
                          "space and can be written to, then try again." % e)
    except ValueError as e:
        raise UpdateError("The update server sent a bad reply (%s). Try again later." % e)
    return dest


def read_sha(path):
    """First 64-hex token of a .sha256 file ('<hash>  <name>' or just '<hash>')."""
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        m = re.search(r"\b([0-9a-fA-F]{64})\b", f.read())
    if not m:
        raise UpdateError("The .sha256 file does not hold a SHA-256 hash. Nothing was changed.")
    return m.group(1).upper()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest().upper()


def is_protected(rel):
    r = rel.replace("\\", "/").lstrip("/").lower()
    if any(r.startswith(d) for d in PROTECTED_DIRS):
        return True
    name = r.rsplit("/", 1)[-1]
    return name in PROTECTED_NAMES or name.startswith("hsg_settings") or r.endswith(".elf")


def zip_plan(zf):
    """-> list of (zip member name, relative install path) for the files an update may write."""
    names = [i.filename for i in zf.infolist() if not i.is_dir()]
    top = {n.split("/", 1)[0] for n in names if "/" in n}
    strip = ""
    if len(top) == 1 and all(n.startswith(next(iter(top)) + "/") for n in names):
        strip = next(iter(top)) + "/"
    plan = []
    for n in names:
        rel = n[len(strip):] if strip else n
        parts = [p for p in rel.replace("\\", "/").split("/") if p]
        if not parts or any(p in (".", "..") or ":" in p for p in parts):
            raise UpdateError("The update zip holds an unsafe path (%s). Nothing was changed." % n)
        rel = "/".join(parts)
        if not is_protected(rel):
            plan.append((n, rel))
    return plan


def _journal_write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def _rollback(install, journal):
    """Undo the moves a journal lists, newest first. Returns the number of files put back."""
    n = 0
    for m in reversed(journal.get("moves", [])):
        dst = os.path.join(install, m["rel"])
        bak = os.path.join(install, "update", "backup", m["rel"])
        try:
            if os.path.isfile(bak):                     # the old file was moved aside: put it back
                if os.path.isfile(dst):
                    os.remove(dst)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                os.replace(bak, dst)
                n += 1
            elif not m.get("had_old") and os.path.isfile(dst):
                os.remove(dst)                          # a file the update added
        except OSError:
            pass
    return n


def recover(install):
    """At start-up: undo a half-finished update and clear old update leftovers."""
    jp = os.path.join(install, "update", "journal.json")
    if os.path.isfile(jp):
        try:
            with open(jp, "r", encoding="utf-8") as f:
                j = json.load(f)
        except (OSError, ValueError):
            j = {}
        if j.get("state") == "applying":
            _rollback(install, j)
    shutil.rmtree(os.path.join(install, "update"), ignore_errors=True)


def apply_update(zip_path, sha_path, install, log=print):
    """Verify, unpack and swap. Returns the list of relative paths written. Raises UpdateError; when it
    does, every file is as it was before."""
    want = read_sha(sha_path)
    got = sha256_file(zip_path)
    if got != want:
        raise UpdateError("The downloaded update does not match its SHA-256 (got %s, expected %s). "
                          "It was refused and nothing was changed." % (got[:16] + "...", want[:16] + "..."))
    log("[update] SHA-256 matches")
    try:
        zf = zipfile.ZipFile(zip_path)
        plan = zip_plan(zf)
    except zipfile.BadZipFile:
        raise UpdateError("The downloaded file is not a valid zip. Nothing was changed.")
    if not plan:
        raise UpdateError("The update zip holds no program files. Nothing was changed.")
    stage = os.path.join(install, "update", "staging")
    backup = os.path.join(install, "update", "backup")
    shutil.rmtree(stage, ignore_errors=True)
    shutil.rmtree(backup, ignore_errors=True)
    os.makedirs(stage)
    os.makedirs(backup)
    base = os.path.abspath(stage)
    for name, rel in plan:                                   # unpack everything first: a bad zip stops here
        dst = os.path.abspath(os.path.join(stage, *rel.split("/")))
        if os.path.commonpath([base, dst]) != base:
            raise UpdateError("The update zip holds an unsafe path (%s). Nothing was changed." % name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with zf.open(name) as src, open(dst, "wb") as out:
            shutil.copyfileobj(src, out, 1 << 20)
    zf.close()
    log("[update] unpacked %d files" % len(plan))
    jp = os.path.join(install, "update", "journal.json")
    journal = {"state": "applying", "moves": []}
    _journal_write(jp, journal)
    written = []
    try:
        for _name, rel in plan:
            dst = os.path.join(install, *rel.split("/"))
            new = os.path.join(stage, *rel.split("/"))
            bak = os.path.join(backup, *rel.split("/"))
            move = {"rel": rel, "had_old": os.path.isfile(dst)}
            if os.path.isfile(dst):
                os.makedirs(os.path.dirname(bak), exist_ok=True)
                journal["moves"].append(move)
                _journal_write(jp, journal)
                try:
                    os.replace(dst, bak)                       # rename: works for a running exe
                except PermissionError:
                    journal["moves"].remove(move)
                    raise UpdateError("%s is in use. Close the game (and any other copy of the launcher), "
                                      "then try again. Nothing was changed." % rel)
            else:
                journal["moves"].append(move)
                _journal_write(jp, journal)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.replace(new, dst)
            written.append(rel)
    except BaseException as e:
        back = _rollback(install, journal)
        shutil.rmtree(stage, ignore_errors=True)
        _journal_write(jp, {"state": "rolled back", "moves": []})
        if isinstance(e, UpdateError):
            raise
        raise UpdateError("The update failed part-way (%s). The old files were put back (%d)." % (e, back))
    _journal_write(jp, {"state": "done", "moves": []})
    shutil.rmtree(stage, ignore_errors=True)
    log("[update] replaced %d files" % len(written))
    return written


def fetch_and_apply(info, install, log=print, progress=None):
    """Download the release's zip and .sha256, then apply_update. Returns the written files."""
    d = os.path.join(install, "update", "download")
    shutil.rmtree(d, ignore_errors=True)
    log("[update] downloading %s" % info["zip_name"])
    zp = download(info["zip_url"], os.path.join(d, info["zip_name"]), progress)
    sp = download(info["sha_url"], os.path.join(d, info["zip_name"] + ".sha256"), None, 1 << 16)
    try:
        return apply_update(zp, sp, install, log)
    finally:
        shutil.rmtree(d, ignore_errors=True)
        try:
            os.rmdir(os.path.join(install, "update"))        # only when nothing is left in it
        except OSError:
            pass


def launcher_exe(install):
    return os.path.join(install, "HotShotsGolfLauncher.exe")


def restart(install):
    """Start the (new) launcher exe and return; the caller then exits."""
    exe = launcher_exe(install)
    if not os.path.isfile(exe):
        return False
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0            # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen([exe], cwd=install, close_fds=True, creationflags=flags)
    return True


def cli(argv, install=None):
    """--update [--check] [--yes] [--no-restart] [--install-dir D]: the window-less version."""
    import argparse
    ap = argparse.ArgumentParser(prog="--update", description="Check for a newer release and install it")
    ap.add_argument("--check", action="store_true", help="only say whether a newer version exists")
    ap.add_argument("--yes", action="store_true", help="install without asking")
    ap.add_argument("--no-restart", action="store_true", help="do not start the launcher again afterwards")
    ap.add_argument("--install-dir", default=install or HERE)
    a = ap.parse_args(argv)
    inst = os.path.abspath(a.install_dir)
    try:
        info = find_update()
        cur = current_version()
        if not info or not info["newer"]:
            print("[update] up to date (this is %s%s)" % (cur, ", newest release " + info["version"] if info else ""))
            return 0
        print("[update] %s is available (this is %s)" % (info["version"], cur))
        if a.check or not a.yes:
            if not a.yes:
                print("[update] run again with --yes to install it")
            return 0
        fetch_and_apply(info, inst, log=lambda s: print(s, flush=True))
        print("[update] updated to %s" % info["version"])
        if not a.no_restart:
            restart(inst)
        return 0
    except UpdateError as e:
        print("[error] " + str(e))
        return 2


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
