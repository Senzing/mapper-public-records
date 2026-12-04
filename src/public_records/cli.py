#!/usr/bin/env -S uv run --script
# Copyright 2026 Senzing, Inc.
# Licensed under the Senzing Source-Available License, Version 1.0 (the "License").
# You may use this file only within the Field of Use defined in the License — i.e.,
# in direct support of a Licensed Senzing Instance. This file is provided "AS IS",
# without warranties or conditions of any kind.
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Rebuild every demo JSONL file from its source download, gating each output; stops at the first failure.

Reads build_all.yaml (what to build) and sources.yaml (where to download it). Steps:
  fetch   download each source's `url` to <root>/dl/<KEY>/<file> (POST when `post_data` is set; a
          zip with `unzip: true` is extracted next to it) and append bytes/sha256 to dl/provenance.tsv
  build   OFAC (mapper-ofac-advanced at the pinned commit), the map_*.py mappers, the CORD
          transformer (+ "A" cut), then each present sub-pipeline
  gates   every output: sz_json_analyzer exit 0, id_conformance.py exit 0 and features_shape_check.py
          exit 0 (against the exported engine config `shape_config`); CORD outputs also
          cord/sanity_check.py exit 0

usage: build_all.py [--config build_all.yaml] [--sources sources.yaml] [--no-fetch] [--only NAME ...]
  --no-fetch reuses the downloads already under <root>/dl (a sub-pipeline gets its `no_fetch_args`); --only limits the run to the named
  sources (sources.yaml keys) and/or sub-pipeline names.
"""

import argparse
import csv
import datetime
import hashlib
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent


def path(value, base=None):
    p = Path(value).expanduser()
    return p if p.is_absolute() or base is None else base / p


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    result = subprocess.run([str(c) for c in cmd], **kw)
    if result.returncode != 0:
        sys.exit(f"FAILED (exit {result.returncode}): {cmd[0]} ... {cmd[-1]}")


def sha256(file):
    digest = hashlib.sha256()
    with open(file, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class Build:
    def __init__(self, cfg, sources, fetch):
        self.cfg, self.sources, self.fetch_on = cfg, sources, fetch
        self.root = path(cfg["root"])
        self.analyzer = path(cfg["analyzer"], self.root)
        self.crosswalk = path(cfg["crosswalk"])
        self.shape_config = path(cfg["shape_config"], self.root)
        self.results = []

    def download(self, key):
        """Local path of source `key`'s file, fetching it first unless --no-fetch."""
        src = self.sources[key]
        dest = self.root / "dl" / key / src["file"]
        if self.fetch_on:
            dest.parent.mkdir(parents=True, exist_ok=True)
            cmd = ["curl", "-fsSL", "--retry", "3", "-o", dest]
            if src.get("post_data"):
                cmd += ["-X", "POST", "--data", src["post_data"]]
            run(cmd + [src["url"]])
            self.record(key, dest, src["url"])
        if not dest.exists():
            sys.exit(f"missing download {dest} (run without --no-fetch)")
        if not src.get("unzip"):
            return dest
        with zipfile.ZipFile(dest) as archive:
            (member,) = archive.namelist()
            archive.extract(member, dest.parent)
        return dest.parent / member

    def record(self, key, file, url):
        log = self.root / "dl" / "provenance.tsv"
        stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        with open(log, "a", newline="") as handle:
            csv.writer(handle, delimiter="\t").writerow([stamp, key, file.stat().st_size, sha256(file), url])

    def output(self, job):
        out = self.root / "out" / job["group"] / job["out"]
        out.parent.mkdir(parents=True, exist_ok=True)
        return out

    def gate(self, out, sanity_input=None, table=None):
        report = out.with_suffix(".analyzer.md")
        with open(out, encoding="utf-8") as stdin:
            run([sys.executable, self.analyzer, "-o", report], stdin=stdin)
        run([sys.executable, REPO / "scripts" / "id_conformance.py", "--crosswalk", self.crosswalk, out])
        run([sys.executable, HERE / "features_shape_check.py", "--config", self.shape_config, out])
        if sanity_input is not None:
            families = HERE / "cord" / "tables" / "families.yaml"
            table_args = ["--table", HERE / "cord" / "tables" / table] if table else []
            run(["uv", "run", "--script", HERE / "cord" / "sanity_check.py", "--families", families, *table_args, sanity_input, out])
        with open(out, "rb") as handle:
            count = sum(1 for _ in handle)
        self.results.append((out, count))
        print(f"PASS {out} ({count:,} records)", flush=True)

    def ofac(self, job):
        repo = path(job["repo"])
        # the mapper code (src/, incl. uncommitted edits) must be the pinned commit's; docs may move on
        same = subprocess.run(["git", "-C", repo, "diff", "--quiet", job["commit"], "--", "src"])
        if same.returncode != 0:
            sys.exit(f"{repo}/src differs from the pinned {job['commit']}")
        xml, out = self.download(job["source"]), self.output(job)
        run([sys.executable, repo / "src" / "ofac_advanced_mapper.py", xml, "--output-jsonl", out])
        self.gate(out)

    def mapper(self, job):
        src, out = self.download(job["source"]), self.output(job)
        run(["uv", "run", "--script", HERE / job["script"], src, out])
        self.gate(out)

    def cord(self, job):
        raw, out = self.download(job["source"]), self.output(job)
        table = HERE / "cord" / "tables" / job["table"]
        if job["subset"]:
            cut = raw.with_name(raw.stem + "_a.jsonl")
            run(["uv", "run", "--script", HERE / "cord" / "sz_cord_subset.py", "--table", table, raw, cut])
            raw = cut
        run(["uv", "run", "--script", HERE / "cord" / "sz_cord_xform.py", "--table", table, raw, out])
        self.gate(out, sanity_input=raw, table=job["table"])

    def sub_pipeline(self, job):
        if not (HERE / job["requires"]).exists():
            print(f"SKIP {job['name']}: {job['requires']} not present on this branch", flush=True)
            return
        slots = {"here": HERE, "root": self.root, "analyzer": self.analyzer, "crosswalk": self.crosswalk}
        argv = job["run"] + ([] if self.fetch_on else job.get("no_fetch_args", []))
        run([os.path.expanduser(arg.format(**slots)) for arg in argv])
        outs = sorted((self.root / "out" / job["group"]).glob(job["outputs"]))
        if not outs:
            sys.exit(f"{job['name']} produced no {job['outputs']} under out/{job['group']}")
        for out in outs:
            self.gate(out)

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, default=HERE / "build_all.yaml")
    ap.add_argument("--sources", type=Path, default=HERE / "sources.yaml")
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--only", nargs="+", help="sources.yaml keys and/or sub-pipeline names to build")
    args = ap.parse_args()
    cfg = yaml.safe_load(args.config.read_text())
    build = Build(cfg, yaml.safe_load(args.sources.read_text()), not args.no_fetch)
    wanted = (lambda name: True) if not args.only else (lambda name: name in args.only)
    jobs = [(build.ofac, cfg["ofac"])] + [(build.mapper, j) for j in cfg["mappers"]] + [(build.cord, j) for j in cfg["cord"]]
    known = {job["source"] for _, job in jobs} | {job["name"] for job in cfg.get("sub_pipelines", [])}
    if unknown := sorted(set(args.only or []) - known):
        ap.error(f"--only: unknown name(s) {', '.join(unknown)}; choose from {', '.join(sorted(known))}")
    for step, job in jobs:
        if wanted(job["source"]):
            step(job)
    for job in cfg.get("sub_pipelines", []):
        if wanted(job["name"]):
            build.sub_pipeline(job)
    print("\nALL GATES PASSED")
    for out, count in build.results:
        print(f"  {count:>9,}  {out}")


if __name__ == "__main__":
    main()
