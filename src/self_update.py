"""Self-update both WWScript and WWPode from this repository's GitHub Releases."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

REPOSITORY = "artemkolba321-spec/WWScript"
RELEASES_URL = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100"


def _stable_releases() -> list[dict]:
    request = urllib.request.Request(
        RELEASES_URL,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "WWScript-updater"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not retrieve WWScript releases: {error}") from error
    if not isinstance(payload, list):
        raise RuntimeError("GitHub returned an unexpected releases response")
    return [
        release for release in payload
        if isinstance(release, dict) and not release.get("draft") and not release.get("prerelease")
    ]


def _choose_release(releases: list[dict], version: str | None, interactive: bool) -> dict:
    if not releases:
        raise RuntimeError(
            "No stable GitHub Releases found. Publish a release with a .whl or .tar.gz asset first."
        )
    if version:
        wanted = version.removeprefix("v")
        for release in releases:
            tag = str(release.get("tag_name", "")).removeprefix("v")
            if tag == wanted:
                return release
        available = ", ".join(str(item.get("tag_name")) for item in releases)
        raise ValueError(f"Version {version!r} was not found. Available releases: {available}")
    if not interactive:
        return releases[0]

    print("Available WWScript / WWPode versions:")
    for index, release in enumerate(releases, 1):
        print(f"  {index}. {release.get('tag_name', 'untagged')} — {release.get('name') or ''}")
    try:
        choice = input("Choose a version number: ").strip()
        selected = int(choice)
    except (ValueError, EOFError) as error:
        raise ValueError("Enter a valid release number") from error
    if selected < 1 or selected > len(releases):
        raise ValueError("Selected release number is out of range")
    return releases[selected - 1]


def update_tool(version: str | None = None, *, downgrade: bool = False) -> int:
    """Install a published release of the combined WWScript/WWPode distribution."""
    try:
        releases = _stable_releases()
        release = _choose_release(releases, version, interactive=downgrade and version is None)
        assets = release.get("assets", [])
        candidates = [
            asset for asset in assets
            if isinstance(asset, dict)
            and str(asset.get("name", "")).lower().endswith((".whl", ".tar.gz"))
            and isinstance(asset.get("browser_download_url"), str)
        ]
        if not candidates:
            raise RuntimeError(
                f"Release {release.get('tag_name')} has no installable .whl or .tar.gz asset."
            )
        # Prefer a wheel; pip handles platform compatibility and reports a clear error.
        candidates.sort(key=lambda asset: (not str(asset["name"]).lower().endswith(".whl"), asset["name"]))
        asset = candidates[0]
        url = asset["browser_download_url"]
        if not url.startswith("https://github.com/") and not url.startswith("https://objects.githubusercontent.com/"):
            raise RuntimeError("Release asset URL is not hosted by GitHub")
        print(f"Downloading {asset['name']} from release {release.get('tag_name')}...")
        request = urllib.request.Request(url, headers={"User-Agent": "WWScript-updater"})
        with urllib.request.urlopen(request, timeout=120) as response:
            archive = response.read(200 * 1024 * 1024 + 1)
        if len(archive) > 200 * 1024 * 1024:
            raise RuntimeError("Release asset exceeds the 200 MB safety limit")

        digest = asset.get("digest")
        if isinstance(digest, str) and digest.startswith("sha256:"):
            actual = hashlib.sha256(archive).hexdigest()
            if actual.lower() != digest.split(":", 1)[1].lower():
                raise RuntimeError("Release asset SHA-256 verification failed")
        else:
            print("Warning: this release asset has no published SHA-256 digest.")

        with tempfile.TemporaryDirectory(prefix="wwscript-update-") as directory:
            # Keep the original wheel filename: pip validates wheel name/version/tags.
            package_path = Path(directory) / Path(asset["name"]).name
            package_path.write_bytes(archive)
            command = [
                sys.executable, "-m", "pip", "install",
                "--disable-pip-version-check", "--upgrade", "--force-reinstall",
                str(package_path),
            ]
            print("Installing update...")
            result = subprocess.run(command, check=False)
            if result.returncode:
                raise RuntimeError(f"pip installation failed with exit code {result.returncode}")

        print(f"Successfully installed release {release.get('tag_name')}.")
        print("Both 'wws' and 'wwp' are provided by this WWScript installation.")
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        command = "downgrade" if downgrade else "upgrade"
        print(f"wws: {command}: {error}", file=sys.stderr)
        return 1
