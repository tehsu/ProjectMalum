#!/usr/bin/env python3
"""liblzfse.so from Apple's published source, for Linux systems without a package of it.

    lzfse_build.py [DIR]    download the pinned source into DIR (default build/downloads), build it, print the library

Apple compresses macOS with LZFSE. Debian has the library as liblzfse1. Arch Linux has no official package, and the one
in its user repository (AUR) installs only a static liblzfse.a, which Python can't load.
"""
from __future__ import annotations

import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import malum_paths  # noqa: E402,F401 - this file also runs by itself

import install_events as events
import install_media as media
import lzfse_decoder

URL = "https://github.com/lzfse/lzfse/archive/lzfse-1.0.tar.gz"  # BSD-3-Clause
SHA256 = "cf85f373f09e9177c0b21dbfbb427efaedc02d035d2aade65eb58a3cbf9ad267"
SOURCES = "lzfse-lzfse-1.0/src/"
PROGRAM = "lzfse_main.c"  # the command line tool, not part of the library
# As in the project's own Makefile, but as a library that can be loaded.
FLAGS = ("-O2", "-DNDEBUG", "-D_POSIX_C_SOURCE", "-std=c99", "-fvisibility=hidden", "-fPIC", "-shared")


def fetch(directory: Path) -> Path:
    """The pinned source archive, cached in directory."""
    directory.mkdir(parents=True, exist_ok=True)
    out, digest = directory / URL.rsplit("/", 1)[1], "sha256:" + SHA256
    if media.verified(out, digest, out.name):
        return out
    part = out.with_name(out.name + ".part")
    part.unlink(missing_ok=True)
    try:
        media.fetch(URL, part, None, out.name)
        if not media.verified(part, digest, out.name):
            raise media.MediaError("it doesn't match its pinned SHA-256")
    except media.MediaError as error:
        part.unlink(missing_ok=True)
        raise media.MediaError(f"could not fetch the source of LZFSE from {URL}: {error}") from None
    media.publish(part, out, digest)
    return out


def build(archive: Path, library: Path) -> Path:
    """Compile the archive's library with clang. It appears under its name only when it is whole and can be loaded."""
    library.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".lzfse.", dir=library.parent) as tmp:
        work = Path(tmp)
        with tarfile.open(archive, "r:gz") as tar:
            for entry in tar.getmembers():
                name = entry.name[len(SOURCES):]
                if entry.isreg() and entry.name.startswith(SOURCES) and "/" not in name and name.endswith((".c", ".h")):
                    (work / name).write_bytes(tar.extractfile(entry).read())
        made = work / library.name
        sources = sorted(str(p) for p in work.glob("*.c") if p.name != PROGRAM)
        r = subprocess.run(["clang", *FLAGS, "-o", str(made), *sources], capture_output=True, text=True)
        if r.returncode:
            raise events.InstallError(f"LZFSE couldn't be built: {r.stderr.strip()}", events.BUILD)
        try:
            lzfse_decoder.LzfseDecoder(str(made))
        except (OSError, AttributeError) as error:
            raise events.InstallError(f"the LZFSE library that clang made can't be used: {error}", events.BUILD) from None
        made.replace(library)
    return library


def main() -> None:
    if len(sys.argv) > 2 or sys.argv[1:2] in (["-h"], ["--help"]):
        sys.exit(__doc__)
    where = Path(sys.argv[1]) if len(sys.argv) == 2 else malum_paths.ROOT / "build/downloads"
    try:
        print(build(fetch(where), lzfse_decoder.BUILT))
    except (media.MediaError, events.InstallError, OSError) as error:
        sys.exit(f"lzfse_build: {error}")


if __name__ == "__main__":
    main()
