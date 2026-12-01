"""Read-only stable GitHub release check. Never downloads executables."""
import json
import re
from urllib.request import Request, urlopen

APP_VERSION = "2.0.0"
REPOSITORY = "JoseMGS3/DanielEtterna"
API_URL = "https://api.github.com/repos/" + REPOSITORY + "/releases/latest"


def version_tuple(value):
    match = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", value, re.I)
    if not match:
        raise ValueError("Unsupported release version: " + str(value))
    return tuple(int(part or 0) for part in match.groups())


def check_latest(current=APP_VERSION):
    request = Request(API_URL, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "Ethan/" + current,
    })
    with urlopen(request, timeout=8) as response:
        release = json.load(response)
    if release.get("draft") or release.get("prerelease"):
        return None
    tag = release["tag_name"]
    if version_tuple(tag) <= version_tuple(current):
        return None
    # Only open the expected repository's release page, not a binary or
    # an arbitrary URL from the response.
    return tag, "https://github.com/" + REPOSITORY + "/releases/tag/" + tag + "#assets"
