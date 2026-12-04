"""Download source files and verify them against the sha256 pinned in sources.yaml.

A file whose hash differs from its pin fails the build (`HashMismatch`) unless the caller accepts new
snapshots, in which case the new bytes/sha256 are reported so they can be pinned. A zip entry's
`member_sha256` pins the single file inside it as well.
"""

import csv
import datetime
import hashlib
import json
import sys
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

BLOCK = 1 << 20


class HashMismatch(Exception):
    """A download whose content differs from the pinned snapshot."""


@dataclass
class Fetched:
    """One verified local file and whether it matches its pin."""

    path: Path
    sha256: str
    bytes: int
    pinned: bool


def sha256_stream(handle):
    digest = hashlib.sha256()
    for block in iter(lambda: handle.read(BLOCK), b""):
        digest.update(block)
    return digest.hexdigest()


def sha256_file(path):
    with open(path, "rb") as handle:
        return sha256_stream(handle)


def member_sha256(path):
    """sha256 of the single file inside the zip at `path`."""
    with zipfile.ZipFile(path) as archive:
        (member,) = archive.namelist()
        with archive.open(member) as handle:
            return sha256_stream(handle)


def open_url(url, data=None, accept=None, retries=3):
    """urlopen with a few retries; `data` makes it a POST."""
    headers = {"User-Agent": "mapper-public-records"}
    if accept:
        headers["Accept"] = accept
    request = urllib.request.Request(url, data=data, headers=headers)
    for attempt in range(1, retries):
        try:
            return urllib.request.urlopen(request)  # pylint: disable=consider-using-with
        except OSError:
            time.sleep(attempt)
    return urllib.request.urlopen(request)  # pylint: disable=consider-using-with


def get_json(url, retries=3):
    with open_url(url, accept="application/vnd.api+json, application/json", retries=retries) as response:
        return json.load(response)


def download(entry, dest, retries=3):
    """Fetch `entry`'s url to `dest` (via a .part file); a `paged` entry is a JSON:API list saved as one array."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".part")
    print(f"downloading {entry['url']}", file=sys.stderr, flush=True)
    if entry.get("paged"):
        items, page = [], 1
        while True:
            body = get_json(entry["url"].format(page=page), retries)
            items += body["data"]
            if page >= body["meta"]["pagination"]["lastPage"]:
                break
            page += 1
        partial.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    else:
        data = entry["post_data"].encode("utf-8") if entry.get("post_data") else None
        with open_url(entry["url"], data=data, retries=retries) as response, open(partial, "wb") as handle:
            while block := response.read(BLOCK):
                handle.write(block)
    partial.replace(dest)


def verify(entry, path, accept_new, digest=None):
    """Check `path` against the entry's pins; raise HashMismatch unless `accept_new`."""
    digest, size = digest or sha256_file(path), path.stat().st_size
    problems = []
    if digest != entry.get("sha256"):
        problems.append(f"sha256 {digest} (pinned {entry.get('sha256')})")
    elif entry.get("member_sha256") and member_sha256(path) != entry["member_sha256"]:
        problems.append(f"zip member sha256 {member_sha256(path)} (pinned {entry['member_sha256']})")
    if not problems:
        return Fetched(path, digest, size, True)
    report = f"{path}: {size} bytes, " + "; ".join(problems)
    if not accept_new:
        raise HashMismatch(f"{report}\n  the file is not the pinned snapshot; rerun with --accept-new to use it "
                           "and pin the new sha256 in sources.yaml")
    note = f"ACCEPTED NEW SNAPSHOT {report}\n  pin in sources.yaml: bytes: {size}, sha256: {digest}"
    if zipfile.is_zipfile(path) and entry.get("member_sha256"):
        note += f", member_sha256: {member_sha256(path)}"
    print(note, file=sys.stderr, flush=True)
    return Fetched(path, digest, size, False)


def log_provenance(log, key, kind, fetched, url):
    stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", newline="", encoding="utf-8") as handle:
        csv.writer(handle, delimiter="\t").writerow([stamp, key, kind, fetched.bytes, fetched.sha256, url])


@dataclass
class Fetcher:
    """Obtains a source's files under `dl_dir/<KEY>/`, downloading only what is missing or not pinned."""

    dl_dir: Path
    provenance_log: str
    fetch: bool = True
    accept_new: bool = False
    retries: int = 3

    def obtain(self, key, files):
        """{kind: verified Path} for a source's `files` block."""
        out = {}
        for kind, entry in files.items():
            dest = self.dl_dir / key / entry["file"]
            out[kind] = self.obtain_one(key, kind, entry, dest).path
        return out

    def obtain_one(self, key, kind, entry, dest):
        """Reuse `dest` when it is the pinned file; otherwise download it (unless --no-fetch); then verify."""
        digest = sha256_file(dest) if dest.exists() else None
        if self.fetch and (digest is None or digest != entry.get("sha256")):
            download(entry, dest, self.retries)
            fetched = verify(entry, dest, self.accept_new)
            log_provenance(self.dl_dir / self.provenance_log, key, kind, fetched, entry["url"])
            return fetched
        if digest is None:
            raise FileNotFoundError(f"missing download {dest} (run without --no-fetch)")
        return verify(entry, dest, self.accept_new, digest)
