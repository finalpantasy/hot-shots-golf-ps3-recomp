#!/usr/bin/env python3
"""Download the game's official update packages from Sony's PS3 update server.

Updates are free: a PS3 fetches them from this server for anyone who starts the game, and RPCS3
does the same. Setup uses this so the player needs only the 1.00 game package and the game's
license, not the three US updates (0.32 GB) or the 27 Japanese updates (1.73 GB) the Ultimate
Edition is built from.

Sony's update server answers on plain HTTP (its HTTPS certificate does not match the host name).
Every file is therefore checked against the size and SHA-256 listed below. Those come from the
packages this port was tested with, which match Sony's own list (<title>-ver.xml, whose SHA-1
covers each file minus its 32-byte footer). A file that does not match is deleted, never used.

Downloads go to <install>/downloads. An interrupted download resumes from its .part file.

usage: hsg_fetch.py <download folder> [us|ult|all]      (developer check; setup calls fetch())
"""
import errno
import hashlib
import http.client
import os
import shutil
import sys
import time
import urllib.error
import urllib.request

SERVER = "http://b0.ww.np.dl.playstation.net/tppkg/np/"
ENV_SERVER = "HSG_PKG_SERVER"           # tests point this at a local server
US_TITLE = "NPUA80864"
ULT_TITLE = "BCJS30089"                 # the disc game's patches: no license is needed to decrypt them

# (title, version, size, SHA-256, path under SERVER)
UPDATES = [
    # NPUA80864
    ("NPUA80864", "01.01", 26282304, "77B099D547B9F4B96A964B7A3F70BB4A26E7ED66BC2C13F35EBDD27D59F49383",
     "NPUA80864/NPUA80864_T3/31e203aae20a92a1/UP9000-NPUA80864_00-0000111122223333-A0101-V0100-PE.pkg"),
    ("NPUA80864", "01.02", 276901920, "E53F97909BAECD82BB89B452B0ED23C09373DDE1B6630CB338EAC062FD0BA0EF",
     "NPUA80864/NPUA80864_T3/31e203aae20a92a1/UP9000-NPUA80864_00-0000111122223333-A0102-V0100-PE.pkg"),
    ("NPUA80864", "01.03", 14416384, "5B74329D682DDCCAA1AFA88CD6D7FE06DD5837DAA796BF1522B5C5E44C48527E",
     "NPUA80864/NPUA80864_T3/31e203aae20a92a1/UP9000-NPUA80864_00-0000111122223333-A0103-V0100-PE.pkg"),
    # BCJS30089
    ("BCJS30089", "01.01", 110989328, "0B6A71EC2248BC03D29A02EE9C93CAEBF5AD24C2D960FC5CEA98281D029DEC83",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000000PATCH0101-A0101-V0100-PE.pkg"),
    ("BCJS30089", "01.02", 12567552, "BB13646BA029623B6F32836F58ADF58FD3C73A19D6A9ED2225D9102EF0FAB0E7",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000000PATCH0101-A0102-V0100-PE.pkg"),
    ("BCJS30089", "01.03", 65627616, "8579606C93DA4778E919CBFD612AC2F13FEB3A556A5A2A800294442E82C9C22C",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0103-V0100-PE.pkg"),
    ("BCJS30089", "01.04", 53313520, "493B7E13901F142B9F01352E93AF06AE4186CC4BCDF2C2486C56923D6837C68F",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0104-V0100-PE.pkg"),
    ("BCJS30089", "01.05", 287654720, "E6424957AB7920F25D474B45F13046B2E9E6EFD779935D714606242869F8691A",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0105-V0100-PE.pkg"),
    ("BCJS30089", "01.06", 13114096, "22753DE8E422B39F564BCC26F918E33BDF758507B4B53D3F255A397379278779",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0106-V0100-PE.pkg"),
    ("BCJS30089", "01.07", 170368816, "C47A653734E7EFCF5405323D1215D98487D2CA5E930344BDF4F12BDBAC20989A",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0107-V0100-PE.pkg"),
    ("BCJS30089", "01.08", 13214512, "BC07998DFC0A82A9E8D83E0E38BC6C770BFF5295C32BDE2CF4D399A4A79327DF",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0108-V0100-PE.pkg"),
    ("BCJS30089", "01.09", 26263824, "6FEBCAC14DC058E8730FCD8070B7629139EC59FD8048D05A5B299243D7B8CEA6",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0109-V0100-PE.pkg"),
    ("BCJS30089", "01.10", 160196064, "85797538C730FE9A0C87CD7AAECFF58624DB5593D6766648B40D085C77168CAD",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0110-V0100-PE.pkg"),
    ("BCJS30089", "01.11", 14005104, "695633B42B6A38DAD7A2E0980E3514F573FBA3F434DF07B61C920E95B19A8E5C",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0111-V0100-PE.pkg"),
    ("BCJS30089", "01.12", 296475008, "B97F05D9D3254EEEF4730F0321BA420EFB401C80F55D13DA2F13FE299C61CB59",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0112-V0100-PE.pkg"),
    ("BCJS30089", "01.13", 75556720, "4BE491650498716691BD675004D3C5EEDC67CE66E653EF141215B5FEC917BFD9",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0113-V0100-PE.pkg"),
    ("BCJS30089", "01.14", 14413824, "D8B4F585538E194AA9F21532AEE39E3D45122E66D3911658F449547972BCCDFB",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0114-V0101-PE.pkg"),
    ("BCJS30089", "01.15", 33998464, "5AEA18132CDA31C769BF968620208122B97FD92E7C0BE6165B5BB8EE237535DD",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0115-V0100-PE.pkg"),
    ("BCJS30089", "01.16", 31028880, "3E4DD7A376FFC2ECED170BC822E955CDA5812505520FA1D5BF58E0FC1DC15D0C",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0116-V0100-PE.pkg"),
    ("BCJS30089", "01.17", 14480192, "0C21C46C5DED80B80A1872AB3B6D7C329E113C3DA6D8E80F99EA4A0560C4B776",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0117-V0101-PE.pkg"),
    ("BCJS30089", "01.18", 29133024, "76B62CD8FF717A7EE6A9753319E2A4C838CD26466C2D72C9785F54B5F84CD5A2",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0118-V0100-PE.pkg"),
    ("BCJS30089", "01.19", 14480192, "D3A85EE3E0A3F4BFD11187A7FC7FA9CC3A6456B271036F66DDC0D4FFBFEA1456",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0119-V0100-PE.pkg"),
    ("BCJS30089", "01.20", 18728000, "E68713CB1974C44167031D864B7267000AF490CFC95B67F54667713AD56C69A0",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0120-V0100-PE.pkg"),
    ("BCJS30089", "01.21", 14480192, "56A52B67113FC828940B1306C50469598FC09F7FE9A9BE6E970E9B251C26D83B",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0121-V0100-PE.pkg"),
    ("BCJS30089", "01.22", 72793328, "6BFEE1F1C6B8D87C98CBDEBE0BE295DDE1D022F4F739EEF8B05E0FBC00ED7001",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0122-V0100-PE.pkg"),
    ("BCJS30089", "01.23", 119808656, "C98E7594F6D49D6D304460C787B18B789F3317BE0D17E6745D05795181A5A03D",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0123-V0100-PE.pkg"),
    ("BCJS30089", "01.24", 16470080, "6F3CD5E3B120CFC2C83484C5D68837FEBBB94EAD49098B3BF9E7F8514C350661",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0124-V0100-PE.pkg"),
    ("BCJS30089", "01.25", 14480464, "0174016DC1E8646816EA01182D9471495FC30AB3FDB87AD7A0564E02F24FBCC3",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0125-V0100-PE.pkg"),
    ("BCJS30089", "01.26", 18372560, "89FF83BFD16EF20AEE8BC875D822ECCA0DE76ADD2B3DA23F7EE25500C619EEB9",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0126-V0100-PE.pkg"),
    ("BCJS30089", "01.27", 15632368, "74C880234C76D168720AA68FE47E781D549337061D7BC9A57909822F707D4DA2",
     "BCJS30089/BCJS30089_T29/4c08ac7ecd7bc8be/JP9000-BCJS30089_00-0000111122223333-A0127-V0100-PE.pkg"),
]


class FetchError(Exception):
    """A plain, user-facing download failure."""


class Entry:
    def __init__(self, title, version, size, sha256, path):
        self.title, self.version, self.size, self.sha256, self.path = title, version, size, sha256, path
        self.name = path.rsplit("/", 1)[-1]

    def url(self):
        return (os.environ.get(ENV_SERVER) or SERVER).rstrip("/") + "/" + self.path

    def __repr__(self):
        return "Entry(%s %s)" % (self.title, self.version)


ENTRIES = [Entry(*u) for u in UPDATES]


def entries(title):
    return [e for e in ENTRIES if e.title == title]


def missing(title, have_versions):
    """The updates of this title whose version is not in have_versions ('01.02' strings)."""
    have = {str(v) for v in have_versions}
    return [e for e in entries(title) if e.version not in have]


def total_size(items):
    return sum(e.size for e in items)


def fmt_size(n):
    return ("%.2f GB" % (n / 1e9)) if n >= 1e9 else ("%.0f MB" % (n / 1e6))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def file_ok(path, e):
    """True when path is exactly this update (size and SHA-256)."""
    try:
        if os.path.getsize(path) != e.size:
            return False
    except OSError:
        return False
    return sha256_file(path) == e.sha256


def _get(url, start, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "HotShotsGolfLauncher"})
    if start:
        req.add_header("Range", "bytes=%d-" % start)
    return urllib.request.urlopen(req, timeout=timeout)


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _why(ex):
    if ex is None:
        return "no answer"
    if isinstance(ex, urllib.error.URLError) and not isinstance(ex, urllib.error.HTTPError):
        return str(ex.reason)
    return str(ex)


def _local_error(ex):
    """True for a failure writing our own file (full disk, access denied, path too long), which a retry
    cannot fix and which has nothing to do with the connection."""
    if isinstance(ex, urllib.error.URLError) or not isinstance(ex, OSError):
        return False
    return ex.errno in (errno.ENOSPC, errno.EACCES, errno.EPERM, errno.EROFS, errno.ENAMETOOLONG) \
        or getattr(ex, "winerror", None) in (5, 112, 206)


def _download_one(e, dest, log, timeout=60, retries=3, sleep=time.sleep):
    """Fetch one entry to dest, resuming dest.part. Raises FetchError."""
    part = dest + ".part"
    last = None
    for attempt in range(retries + 1):
        start = os.path.getsize(part) if os.path.isfile(part) else 0
        if start > e.size:
            _remove(part)
            start = 0
        if start < e.size:
            try:
                with _get(e.url(), start, timeout) as resp:
                    if start and getattr(resp, "status", 200) != 206:   # range ignored: start over
                        start = 0
                    done, step = start, max(e.size // 5, 1)
                    mark = done // step
                    with open(part, "ab" if start else "wb") as out:
                        while True:
                            chunk = resp.read(1 << 20)
                            if not chunk:
                                break
                            done += len(chunk)
                            if done > e.size:
                                raise FetchError("%s: the server sent more than the expected %d bytes."
                                                 % (e.name, e.size))
                            out.write(chunk)
                            if done // step > mark and done < e.size:
                                mark = done // step
                                log("[download] %s %d%% (%s of %s)" % (e.name, 100 * done // e.size,
                                                                       fmt_size(done), fmt_size(e.size)))
            except FetchError:
                _remove(part)
                raise
            except urllib.error.HTTPError as ex:
                if ex.code == 416:                      # our .part does not fit: start over
                    _remove(part)
                elif ex.code == 403:
                    raise FetchError("Sony's update server refused the request for %s (HTTP 403). This is often a "
                                     "network filter, a proxy or a region block, not a missing file. Try this "
                                     "address in a web browser: %s\nIf your network needs a proxy, set the "
                                     "HTTP_PROXY and HTTPS_PROXY environment variables before you run setup. "
                                     "Or put that update package in your folder yourself and run setup again."
                                     % (e.name, e.url()))
                elif ex.code in (404, 410):
                    raise FetchError("Sony's update server no longer has %s (HTTP %d). Put that update package "
                                     "in your folder yourself and run setup again." % (e.name, ex.code))
                last = ex
            except (urllib.error.URLError, OSError, http.client.HTTPException) as ex:
                if _local_error(ex):                    # our own disk, not the network: setup explains it
                    ex.filename = ex.filename or part
                    raise
                last = ex
            if not os.path.isfile(part) or os.path.getsize(part) < e.size:
                if attempt < retries:
                    log("[download] %s: connection dropped (%s), trying again" % (e.name, _why(last)))
                    sleep(min(2 ** attempt, 10))
                continue
        if file_ok(part, e):
            try:
                os.replace(part, dest)
            except OSError as ex:
                raise FetchError("Could not move the finished download %s into place (%s). Close any program "
                                 "that has it open and run setup again." % (e.name, ex))
            return dest
        _remove(part)
        last = "the file did not match its SHA-256"
        log("[download] %s did not match its checksum; downloading it again" % e.name)
    raise FetchError("Could not download %s from Sony's update server (%s). Check your internet connection "
                     "and run setup again: finished downloads are kept." % (e.name, _why(last)))


def fetch(items, folder, log=print, **kw):
    """Download each entry into folder, reusing a matching file already there. -> list of paths."""
    os.makedirs(folder, exist_ok=True)
    need = [e for e in items if not file_ok(os.path.join(folder, e.name), e)]
    if need:
        size = total_size(need) - sum(os.path.getsize(os.path.join(folder, e.name + ".part"))
                                      for e in need if os.path.isfile(os.path.join(folder, e.name + ".part")))
        free = shutil.disk_usage(folder).free
        if free < size + (512 << 20):
            raise FetchError("Not enough free space in %s for the updates: %s needed, %s free."
                             % (folder, fmt_size(size + (512 << 20)), fmt_size(free)))
        log("[download] getting %d update package%s from Sony's update server (%s)"
            % (len(need), "" if len(need) == 1 else "s", fmt_size(total_size(need))))
    out = []
    for e in items:
        dest = os.path.join(folder, e.name)
        if e in need:
            log("[download] %d/%d %s v%s (%s)" % (need.index(e) + 1, len(need), e.title, e.version,
                                                  fmt_size(e.size)))
            _download_one(e, dest, log, **kw)
        else:
            log("[download] already have %s v%s" % (e.title, e.version))
        out.append(dest)
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 1
    which = argv[1] if len(argv) > 1 else "us"
    titles = {"us": [US_TITLE], "ult": [ULT_TITLE], "all": [US_TITLE, ULT_TITLE]}.get(which)
    if not titles:
        print(__doc__)
        return 1
    try:
        fetch([e for t in titles for e in entries(t)], argv[0], log=lambda s: print(s, flush=True))
    except FetchError as ex:
        print("[error] %s" % ex)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
