"""Check GitHub Releases for a newer Zevo and install it."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional

from . import __version__

REPO = "PeterTawaky/Zevo"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
TIMEOUT = 10


@dataclass
class Release:
    version: str
    page_url: str
    setup_url: Optional[str]
    portable_url: Optional[str]
    notes: str = ""


def parse_version(v: str) -> tuple:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def _get(url: str):
    req = urllib.request.Request(
        url, headers={"User-Agent": f"Zevo/{__version__}", "Accept": "application/vnd.github+json"}
    )
    return urllib.request.urlopen(req, timeout=TIMEOUT)


def fetch_latest() -> Optional[Release]:
    with _get(API_LATEST) as r:
        data = json.load(r)
    setup = portable = None
    for a in data.get("assets", []):
        name = a.get("name", "")
        if name.startswith("Zevo-Setup") and name.endswith(".exe"):
            setup = a.get("browser_download_url")
        elif name == "Zevo-Portable.exe":
            portable = a.get("browser_download_url")
    return Release(
        version=(data.get("tag_name") or "").lstrip("v"),
        page_url=data.get("html_url") or f"https://github.com/{REPO}/releases/latest",
        setup_url=setup,
        portable_url=portable,
        notes=data.get("body") or "",
    )


def check_for_update() -> Optional[Release]:
    """Return the latest release if it is newer than this build, else None."""
    if os.environ.get("ZEVO_NO_UPDATE_CHECK"):
        return None
    rel = fetch_latest()
    return rel if rel and rel.version and is_newer(rel.version) else None


def is_installed_build() -> bool:
    """True for the installer version (not portable, not running from source)."""
    if not getattr(sys, "frozen", False):
        return False
    exe = os.path.basename(sys.executable).lower()
    return exe == "zevo.exe" and os.path.exists(
        os.path.join(os.path.dirname(sys.executable), "unins000.exe")
    )


def download(url: str, progress: Callable[[int, int], None], cancelled: Callable[[], bool]) -> str:
    dest = os.path.join(tempfile.gettempdir(), os.path.basename(url.split("?")[0]))
    tmp = dest + ".part"
    with _get(url) as r, open(tmp, "wb") as fh:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancelled():
                raise InterruptedError("Download cancelled")
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            done += len(chunk)
            progress(done, total)
    if total and done != total:
        raise IOError("Download was incomplete, please try again")
    os.replace(tmp, dest)
    return dest


def launch_installer(path: str) -> None:
    """Run the Inno Setup installer silently. It closes Zevo, updates it in
    place and starts the new version when done."""
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
        creationflags=flags if sys.platform == "win32" else 0,
        close_fds=True,
    )
