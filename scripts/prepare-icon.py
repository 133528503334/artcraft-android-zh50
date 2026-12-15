#!/usr/bin/env python3
"""Stage the ORIGINAL upstream app icon for Android packaging, unchanged.

User rule (2026-12-16): the 16 ArtCraft apps keep their original upstream
icons exactly as-is; only the launcher gets a new icon. So this copies the
upstream PNG byte-for-byte -- no redesign, recolour, re-encode or resize --
to res/drawable-nodpi/ic_launcher.png in the packaging staging dir.

Upstream (storytold) convention, verified at the pinned revs of the first
six adapters: assets/app-icon/hicolor/512x512/apps/ai.storyteller.<app>.png
is the upstream-rendered 512px Linux icon (full tile), and
assets/app-icon/<app>-1024.png is the 1024px full-tile render. The macOS
(-macos-512 / .icns), Windows (.ico) and nightly variants are deliberately
NOT used: macOS icons carry transparent padding, nightly is recoloured.

Stdlib only (no PIL/ImageMagick/rsvg needed in CI). Fails loudly if no
suitable original icon exists -- never silently ship an empty/generic icon.

Usage: prepare-icon.py <app-id> <upstream-dir> <dest-png>
"""
import hashlib
import shutil
import struct
import sys
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MIN_SIZE = 256


def candidates(app: str, upstream: Path):
    base = upstream / "assets" / "app-icon"
    return [
        base / "hicolor" / "512x512" / "apps" / f"ai.storyteller.{app}.png",
        base / f"{app}-1024.png",
        base / "hicolor" / "256x256" / "apps" / f"ai.storyteller.{app}.png",
    ]


def png_size(path: Path):
    """(width, height) from the PNG IHDR, or None if not a PNG."""
    with path.open("rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or head[:8] != PNG_SIGNATURE or head[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", head[16:24])


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    app, upstream, dest = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])

    searched = []
    for cand in candidates(app, upstream):
        searched.append(str(cand))
        if not cand.is_file():
            continue
        size = png_size(cand)
        if size is None:
            print(f"::error::{cand} exists but is not a valid PNG", file=sys.stderr)
            return 1
        width, height = size
        if width != height or width < MIN_SIZE:
            print(
                f"::error::{cand} is {width}x{height}; need square >={MIN_SIZE}px "
                "original icon",
                file=sys.stderr,
            )
            return 1
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cand, dest)  # verbatim bytes: original icon unchanged
        digest = hashlib.sha256(dest.read_bytes()).hexdigest()[:12]
        print(
            f"icon: {app} <- {cand.relative_to(upstream)} "
            f"({width}x{height} PNG, {dest.stat().st_size} bytes, sha256:{digest})"
        )
        return 0

    print(
        f"::error::no original upstream icon found for {app}; searched:\n  "
        + "\n  ".join(searched)
        + "\nRefusing to package with a missing/generic icon. If upstream "
        "moved its icon, update scripts/prepare-icon.py candidates.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
