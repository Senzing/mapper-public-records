"""Downloads and pinned-hash verification, over real local file:// URLs."""

import hashlib
import json

import pytest
from conftest import zip_file

from public_records import fetch


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def served(tmp_path):
    """A 'remote' file served over file:// and its pinned entry."""
    remote = tmp_path / "remote" / "data.csv"
    remote.parent.mkdir()
    remote.write_bytes(b"a,b\n1,2\n")
    return {"file": "data.csv", "url": remote.as_uri(), "sha256": sha(remote.read_bytes())}


def fetcher(tmp_path, **kw):
    return fetch.Fetcher(tmp_path / "dl", "provenance.tsv", **kw)


def test_download_verifies_and_logs(tmp_path, served):
    files = fetcher(tmp_path).obtain("SRC", {"data": served})
    assert files == {"data": tmp_path / "dl" / "SRC" / "data.csv"}
    log = (tmp_path / "dl" / "provenance.tsv").read_text(encoding="utf-8").split("\t")
    assert log[1:5] == ["SRC", "data", "8", served["sha256"]] and log[5].strip() == served["url"]


def test_pinned_file_is_reused_without_downloading(tmp_path, served):
    fetcher(tmp_path).obtain("SRC", {"data": served})
    gone = {**served, "url": (tmp_path / "nowhere").as_uri()}  # would fail if it were fetched
    assert fetcher(tmp_path).obtain("SRC", {"data": gone})["data"].read_bytes() == b"a,b\n1,2\n"
    assert fetcher(tmp_path, fetch=False).obtain("SRC", {"data": gone})["data"].exists()


def test_new_snapshot_fails_unless_accepted(tmp_path, served, capsys):
    changed = {**served, "sha256": sha(b"older snapshot")}
    with pytest.raises(fetch.HashMismatch, match="--accept-new"):
        fetcher(tmp_path).obtain("SRC", {"data": changed})
    accepted = fetcher(tmp_path, accept_new=True).obtain_one("SRC", "data", changed,
                                                             tmp_path / "dl" / "SRC" / "data.csv")
    assert not accepted.pinned and accepted.sha256 == served["sha256"]
    assert f"sha256: {served['sha256']}" in capsys.readouterr().err
    with pytest.raises(fetch.HashMismatch):  # --no-fetch verifies what is already there too
        fetcher(tmp_path, fetch=False).obtain("SRC", {"data": changed})


def test_no_fetch_needs_the_file(tmp_path, served):
    with pytest.raises(FileNotFoundError, match="--no-fetch"):
        fetcher(tmp_path, fetch=False).obtain("SRC", {"data": served})


def test_zip_member_is_pinned_too(tmp_path):
    inner = tmp_path / "inner.csv"
    inner.write_bytes(b"x\n1\n")
    archive = zip_file(inner, tmp_path / "remote.zip")
    entry = {"file": "a.zip", "url": archive.as_uri(), "sha256": fetch.sha256_file(archive),
             "member_sha256": sha(b"x\n1\n")}
    assert fetcher(tmp_path).obtain("Z", {"data": entry})
    assert fetch.member_sha256(archive) == entry["member_sha256"]
    bad = {**entry, "member_sha256": sha(b"other")}
    with pytest.raises(fetch.HashMismatch, match="zip member"):
        fetch.verify(bad, archive, accept_new=False)
    assert not fetch.verify(bad, archive, accept_new=True).pinned


def test_post_data_is_sent(tmp_path, served):
    assert fetcher(tmp_path).obtain("P", {"data": {**served, "post_data": "site=AA"}})["data"].exists()


def test_paged_json_api_is_saved_as_one_array(tmp_path):
    pages = tmp_path / "api"
    pages.mkdir()
    for n, ids in ((1, ["RA1", "RA2"]), (2, ["RA3"])):
        body = {"data": [{"id": i} for i in ids], "meta": {"pagination": {"lastPage": 2}}}
        (pages / f"page{n}.json").write_text(json.dumps(body), encoding="utf-8")
    entry = {"file": "ra.json", "url": pages.as_uri() + "/page{page}.json", "paged": True}
    dest = tmp_path / "ra.json"
    fetch.download(entry, dest)
    assert [item["id"] for item in json.loads(dest.read_text(encoding="utf-8"))] == ["RA1", "RA2", "RA3"]


def test_open_url_retries_then_raises(tmp_path):
    with pytest.raises(OSError):
        fetch.open_url((tmp_path / "missing").as_uri(), retries=2)
