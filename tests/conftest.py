"""Shared helpers: the packaged sources.yaml, source specs and fixture paths."""

import json
import zipfile
from pathlib import Path

import pytest

from public_records import cli, common

FIXTURES = Path(__file__).resolve().parent / "fixtures"
IRS_EO = [FIXTURES / "sources" / "irs_eo" / f"eo{n}.csv" for n in range(1, 5)]  # the four regional files


def source(key):
    """sources.yaml entry for `key`."""
    return cli.load_sources()[1][key]


def spec(key):
    """The mapping spec of source `key`."""
    return common.load_yaml(cli.spec_path(source(key)))


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def by_id(path):
    return {rec["RECORD_ID"]: rec for rec in read_jsonl(path)}


def features(rec, attr):
    """The FEATURES objects of `rec` that carry `attr`."""
    return [f for f in rec["FEATURES"] if attr in f]


def zip_file(src, dest, member=None):
    """Zip `src` into `dest` as one member (the way GLEIF and SAM.gov ship their files)."""
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(src, member or Path(src).name)
    return dest


@pytest.fixture
def map_fixture(tmp_path):
    """Map a source's fixture file(s) with its real mapper; return {RECORD_ID: record} of each output."""

    def run(key, *files):
        written = cli.map_source(source(key), dict(zip(source(key)["files"], files)), tmp_path)
        return [by_id(path) for path, _ in written]

    return run
