# Third-party notices

The code in this repository is MIT licensed, see [LICENSE](LICENSE). This file lists the other software that is part of this project or is bundled in the release, with the notices their licenses ask for. The game itself is not covered by any of this and is not distributed here.

## ps3recomp

Portions of `port/` derive from the ps3recomp project template, Copyright (c) 2026 Ned Heller / sp00nznet. The lifted game code links against the ps3recomp runtime, and `patches/runtime/` holds fixes to it. The launcher also bundles ps3recomp's `pkg_extract.py` when it is present in the build tree. Project page: https://github.com/sp00nznet/ps3recomp. Its license, in full:

```text
MIT License

Copyright (c) 2026 Ned Heller / sp00nznet

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## M PLUS 1p font

The release zip holds `fonts/MPLUS1p-Medium.ttf` and `fonts/MPLUS1p-Bold.ttf`, and the launcher bundles the same fonts. Setup installs them as free substitutes for the PS3's own fonts. They are Copyright 2016 The M+ Project Authors and are licensed under the SIL Open Font License, Version 1.1. The full license is in `fonts/OFL.txt` in the release zip and in this repository.

## Libraries bundled in HotShotsGolfLauncher.exe

The launcher is a Python program packed into one executable with PyInstaller. These parts are inside it.

### Python and its standard library (including tkinter)

Python is distributed under the Python Software Foundation License, Version 2. The license text is at https://docs.python.org/3/license.html and the project page is https://www.python.org/. The window uses tkinter, which brings Tcl/Tk. Tcl/Tk is distributed under a BSD-style license, see https://www.tcl-lang.org/software/tcltk/license.html.

### PyCryptodome

Used for AES, to decrypt the game's own files with your own license. https://www.pycryptodome.org/. Its license says: the source code in PyCryptodome is partially in the public domain and partially released under the BSD 2-Clause license. The notices, as shipped with the library:

```text
Public domain
=============

All code originating from  PyCrypto is free and unencumbered software
released into the public domain.

Anyone is free to copy, modify, publish, use, compile, sell, or
distribute this software, either in source code form or as a compiled
binary, for any purpose, commercial or non-commercial, and by any
means.

In jurisdictions that recognize copyright laws, the author or authors
of this software dedicate any and all copyright interest in the
software to the public domain. We make this dedication for the benefit
of the public at large and to the detriment of our heirs and
successors. We intend this dedication to be an overt act of
relinquishment in perpetuity of all present and future rights to this
software under copyright law.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
IN NO EVENT SHALL THE AUTHORS BE LIABLE FOR ANY CLAIM, DAMAGES OR
OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,
ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR
OTHER DEALINGS IN THE SOFTWARE.

For more information, please refer to <http://unlicense.org>

BSD license
===========

All direct contributions to PyCryptodome are released under the following
license. The copyright of each piece belongs to the respective author.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice,
   this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

### PyInstaller bootloader

The packing tool is PyInstaller, https://pyinstaller.org/. Its bootloader is embedded in the executable. PyInstaller is licensed under the GNU General Public License, version 2 or later, with this exception for the embedded bootloader and related files:

```text
In addition to the permissions in the GNU General Public License, the
authors give you unlimited permission to link or embed compiled bootloader
and related files into combinations with other programs, and to distribute
those combinations without any restriction coming from the use of those
files. (The General Public License restrictions do apply in other respects;
for example, they cover modification of the files, and distribution when
not linked into a combined executable.)
```

Its run-time hooks are licensed under the Apache License, Version 2.0. The full text of PyInstaller's license is in its `COPYING.txt`, at https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt.

## Rust crates bundled in HotShotsGolfLauncher.exe (hsg_pkg.exe)

The `.pkg` extractor `hsg_pkg.exe` is built from `tools/hsg_pkg` and statically links these crates from https://crates.io. Each is offered under the MIT license (most also under Apache-2.0); this project uses them under the MIT license below.

- aes, block-buffer, cipher, cpufeatures, crypto-common, ctr, digest, inout, sha1: Copyright (c) RustCrypto Developers
- rayon, rayon-core: Copyright (c) The Rayon Developers
- crossbeam-deque, crossbeam-epoch, crossbeam-utils: Copyright (c) The Crossbeam Project Developers
- generic-array: Copyright (c) Bartłomiej Kamiński and generic-array contributors
- typenum: Copyright (c) Paho Lurie-Gregg and Andre Bogus
- libc: Copyright (c) The Rust Project Developers
- cfg-if: Copyright (c) Alex Crichton
- either: Copyright (c) bluss
- version_check (build only): Copyright (c) Sergio Benitez

```text
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
