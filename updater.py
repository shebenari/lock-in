"""Find and install verified Windows releases from the LOCK.IN repository."""

from dataclasses import dataclass
import hashlib
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import quote, urlsplit

import requests

from config import APP_VERSION


REPO = "shebenari/lock-in"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
INSTALLER = "Setup.exe"
MAX_INSTALLER_BYTES = 256 * 1024 * 1024
DOWNLOAD_HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
logger = logging.getLogger("lockin")


class UpdateError(Exception):
    pass


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    url: str
    size: int
    digest: str


def version_tuple(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"v?[0-9]{1,6}(?:\.[0-9]{1,6}){1,2}", tag):
        return None
    parts = tuple(map(int, tag.removeprefix("v").split(".")))
    return parts + (0,) * (3 - len(parts))


def newer_release(data):
    tag = data.get("tag_name")
    version = version_tuple(tag)
    if not version or data.get("draft") or data.get("prerelease") or version <= version_tuple(APP_VERSION):
        return None

    url = f"https://github.com/{REPO}/releases/download/{quote(tag, safe='')}/{INSTALLER}"
    notes = str(data.get("body") or "")[:20_000]
    for asset in data.get("assets", []):
        if asset.get("name") != INSTALLER or asset.get("state") != "uploaded":
            continue
        digest = asset.get("digest")
        size = asset.get("size")
        if (
            asset.get("browser_download_url") == url
            and isinstance(digest, str)
            and re.fullmatch(r"sha256:[a-fA-F0-9]{64}", digest)
            and type(size) is int
            and 0 < size <= MAX_INSTALLER_BYTES
        ):
            return Release(tag, notes, url, size, digest[7:].lower())
    return Release(tag, notes, url, 0, "")


def download_installer(release, path):
    url = release.url
    deadline = time.monotonic() + 180
    with requests.Session() as session:
        for _ in range(4):
            parsed = urlsplit(url)
            if parsed.scheme != "https" or parsed.netloc not in DOWNLOAD_HOSTS:
                raise UpdateError("download_failed")
            with session.get(url, stream=True, allow_redirects=False, timeout=(5, 15)) as response:
                if response.is_redirect:
                    url = response.headers["Location"]
                    continue
                response.raise_for_status()
                if response.status_code != 200:
                    raise UpdateError("download_failed")
                digest = hashlib.sha256()
                size = 0
                with path.open("xb") as file:
                    for chunk in response.iter_content(chunk_size=128 * 1024):
                        size += len(chunk)
                        if size > release.size:
                            raise UpdateError("integrity_failed")
                        if time.monotonic() > deadline:
                            raise UpdateError("download_failed")
                        digest.update(chunk)
                        file.write(chunk)
                if size != release.size or digest.hexdigest() != release.digest:
                    raise UpdateError("integrity_failed")
                return
    raise UpdateError("download_failed")


class Updater:
    def __init__(self, can_install):
        self._can_install = can_install
        self._lock = threading.Lock()
        self._release = None
        self._installer = None

    def check(self):
        if not self._lock.acquire(blocking=False):
            return {"status": "busy"}
        try:
            self._release = None
            with requests.get(
                LATEST, headers={"Accept": "application/vnd.github+json"},
                timeout=(4, 8), allow_redirects=False,
            ) as response:
                if response.status_code == 404:
                    return {"status": "current"}
                response.raise_for_status()
                if response.status_code != 200:
                    return {"status": "check_failed"}
                self._release = newer_release(response.json())
            release = self._release
            if release is None:
                return {"status": "current"}
            return {
                "status": "available",
                "version": release.version,
                "notes": release.notes,
                "installable": self._can_install and bool(release.digest),
            }
        except (requests.RequestException, ValueError, TypeError, AttributeError):
            logger.warning("GitHub release check failed")
            return {"status": "check_failed"}
        finally:
            self._lock.release()

    def install(self, version, language):
        if not self._lock.acquire(blocking=False):
            return {"status": "busy"}
        folder = None
        try:
            release = self._release
            if (
                not self._can_install or not release or not release.digest
                or release.version != version or language not in ("ru", "en")
            ):
                return {"status": "unavailable"}
            if self._installer is not None and self._installer.poll() is None:
                return {"status": "busy"}

            folder = Path(tempfile.mkdtemp(prefix="LOCK.IN-update-"))
            path = folder / INSTALLER
            download_installer(release, path)
            # Setup may launch the upgraded app after closing this frozen process.
            env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
            self._installer = subprocess.Popen(
                [str(path), f"/LANG={language}"], cwd=folder, env=env,
            )
            threading.Thread(
                target=self._cleanup, args=(self._installer, folder), daemon=True,
            ).start()
            folder = None
            return {"status": "launched"}
        except UpdateError as error:
            return {"status": str(error)}
        except (OSError, requests.RequestException):
            logger.warning("LOCK.IN installer could not be downloaded or launched")
            return {"status": "download_failed"}
        finally:
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)
            self._lock.release()

    @staticmethod
    def _cleanup(process, folder):
        process.wait()
        shutil.rmtree(folder, ignore_errors=True)
