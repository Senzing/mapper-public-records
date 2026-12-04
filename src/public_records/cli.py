"""Command-line interface: fetch, map and gate any or all of the sources in sources.yaml.

  mapper-public-records list
  mapper-public-records build [SOURCE ...] --dl DIR --out DIR [--no-fetch] [--accept-new] [--latest]
                              [--all-rows] [--engine-config CONFIG.json] [--analyzer PATH]
  mapper-public-records map SOURCE OUT_DIR FILE [FILE ...] [--all-rows]
  mapper-public-records check-ids FILE [FILE ...]
  mapper-public-records check-shape --engine-config CONFIG.json FILE [FILE ...]

`build` downloads each source's pinned files into DL/<SOURCE>/ (reusing a file already there when its
sha256 matches the pin), maps them into OUT/, then gates every output: identifier conformance against the
vendored crosswalk always; the FEATURES shape check when --engine-config is given; the Senzing JSON
analyzer command when --analyzer is given. It stops at the first failure. DL and OUT default to the
PUBLIC_RECORDS_DL / PUBLIC_RECORDS_OUT environment variables.
"""

import argparse
import importlib
import os
import shlex
import subprocess
import sys
from importlib import resources
from pathlib import Path

from public_records import common, fetch, id_conformance, shape_check

PACKAGE = "public_records"
SOURCES_YAML = resources.files(PACKAGE).joinpath("sources.yaml")


class GateFailed(Exception):
    """An output failed a validation gate."""


def load_sources(path=None):
    """(settings, sources, base directory) from sources.yaml."""
    path = Path(path) if path else Path(str(SOURCES_YAML))
    doc = common.load_yaml(path)
    return doc["settings"], doc["sources"], path.parent


def resolve(sources, names):
    """Source keys for the names given (sources.yaml keys or mapper names, any case); all when none."""
    if not names:
        return list(sources)
    lookup = {}
    for key, src in sources.items():
        lookup[key.upper()] = key
        lookup[src["mapper"].upper()] = key
    unknown = [n for n in names if n.upper() not in lookup]
    if unknown:
        raise SystemExit(f"unknown source(s) {', '.join(unknown)}; choose from {', '.join(sources)}")
    return [lookup[n.upper()] for n in names]


def mapper_module(src):
    return importlib.import_module(f"{PACKAGE}.sources.{src['mapper']}.mapper")


def spec_path(src):
    return Path(str(resources.files(f"{PACKAGE}.sources.{src['mapper']}").joinpath(src["spec"])))


def map_source(src, files, out_dir, select_all=False):
    """Map one source's local `files` ({kind: path}); return [(output path, records written)]."""
    module, spec = mapper_module(src), common.load_yaml(spec_path(src))
    if hasattr(module, "build"):
        written = module.build(spec, files, out_dir, src["output"], select_all)
        for config in spec.get("senzing_config", []):
            path = (spec_path(src).parent / config).resolve()
            print(f"Senzing config: apply {path} (sz_configtool -f) before loading", file=sys.stderr)
        return written
    (path,) = files.values()
    reader = getattr(module, "rows", common.read_csv)
    out = out_dir / src["output"]
    counts = common.map_rows(reader(path, spec), spec, out, select_all)
    print(f"{spec['data_source']}: {counts}", file=sys.stderr)
    return [(out, counts.written)]


class Gates:
    """The validation gates every output passes through."""

    def __init__(self, settings, base, engine_config=None, analyzer=None):
        crosswalk = id_conformance.load_crosswalk(base / settings["crosswalk"], settings["crosswalk_version"],
                                                  settings["crosswalk_sha256"])
        self.vocab = id_conformance.Vocabulary(crosswalk)
        self.engine_config, self.analyzer = engine_config, analyzer

    def run(self, out):
        if not id_conformance.check_files(self.vocab, [out]):
            raise GateFailed(f"identifier conformance failed: {out}")
        if self.engine_config:
            if not shape_check.check_files(self.engine_config, [out]):
                raise GateFailed(f"FEATURES shape check failed: {out}")
        else:
            print(f"SKIP shape check {out} (no --engine-config)")
        if self.analyzer:
            self.analyze(out)

    def analyze(self, out):
        """Run the analyzer command with `-o <out>.analyzer.md`, the output on stdin; exit 0 passes."""
        cmd = [*shlex.split(self.analyzer), "-o", str(out.with_suffix(".analyzer.md"))]
        with open(out, encoding="utf-8") as stdin:
            result = subprocess.run(cmd, stdin=stdin, check=False)
        if result.returncode != 0:
            raise GateFailed(f"JSON analyzer exit {result.returncode}: {out}")
        print(f"PASS analyzer {out}")


def build(args):
    settings, sources, base = load_sources(args.sources)
    gates = Gates(settings, base, args.engine_config, args.analyzer)
    results = []
    for key in resolve(sources, args.source):
        src = sources[key]
        files = src["files"]
        if args.latest and "latest_api" in src:
            files = mapper_module(src).latest_files(src, fetch.get_json)
        fetcher = fetch.Fetcher(Path(args.dl), settings["provenance_log"], fetch=not args.no_fetch,
                                accept_new=args.accept_new or (args.latest and "latest_api" in src),
                                retries=settings["retries"])
        local = fetcher.obtain(key, files)
        for out, count in map_source(src, local, Path(args.out), args.all_rows):
            gates.run(out)
            results.append((out, count))
    print("\nALL GATES PASSED")
    for out, count in results:
        print(f"  {count:>9,}  {out}")
    return 0


def map_cmd(args):
    _, sources, _ = load_sources(args.sources)
    (key,) = resolve(sources, [args.source])
    kinds = list(sources[key]["files"])
    if len(args.files) != len(kinds):
        raise SystemExit(f"{key} takes {len(kinds)} file(s), in this order: {', '.join(kinds)}")
    files = dict(zip(kinds, (Path(f) for f in args.files)))
    for out, count in map_source(sources[key], files, Path(args.out_dir), args.all_rows):
        print(f"{count:>9,}  {out}")
    return 0


def list_cmd(args):
    _, sources, _ = load_sources(args.sources)
    for key, src in sources.items():
        print(f"{key:<20} {src['mapper']:<20} snapshot {src['snapshot']}  {src['cadence']}")
        print(f"{'':<20} licence: {src['licence']}")
    return 0


def check_ids_cmd(args):
    settings, _, base = load_sources(args.sources)
    crosswalk = id_conformance.load_crosswalk(args.crosswalk) if args.crosswalk else id_conformance.load_crosswalk(
        base / settings["crosswalk"], settings["crosswalk_version"], settings["crosswalk_sha256"])
    return 0 if id_conformance.check_files(id_conformance.Vocabulary(crosswalk), args.files) else 1


def check_shape_cmd(args):
    return 0 if shape_check.check_files(args.engine_config, args.files) else 1


def parser():
    ap = argparse.ArgumentParser(prog="mapper-public-records", description=__doc__.splitlines()[0])
    ap.add_argument("--sources", help="sources.yaml to use (default: the packaged one)")
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="list the sources, snapshots and licences").set_defaults(func=list_cmd)

    b = sub.add_parser("build", help="fetch, verify, map and gate sources (default: all)")
    b.add_argument("source", nargs="*", help="sources.yaml keys or mapper names")
    b.add_argument("--dl", default=os.environ.get("PUBLIC_RECORDS_DL"), required="PUBLIC_RECORDS_DL" not in os.environ,
                   help="download directory (env PUBLIC_RECORDS_DL)")
    b.add_argument("--out", default=os.environ.get("PUBLIC_RECORDS_OUT"),
                   required="PUBLIC_RECORDS_OUT" not in os.environ, help="output directory (env PUBLIC_RECORDS_OUT)")
    b.add_argument("--no-fetch", action="store_true", help="use only files already under --dl")
    b.add_argument("--accept-new", action="store_true",
                   help="accept a file whose sha256 differs from its pin (prints the new hash to pin)")
    b.add_argument("--latest", action="store_true",
                   help="for sources with a latest_api (GLEIF): take the newest publish (implies --accept-new)")
    b.add_argument("--all-rows", action="store_true", help="skip each source's row selection")
    b.add_argument("--engine-config", help="exported Senzing engine config JSON for the shape check")
    b.add_argument("--analyzer", help="Senzing JSON analyzer command, e.g. 'sz_json_analyzer --config-json CFG.json' "
                   "or 'python3 sz_json_analyzer.py'; run with -o <output>.analyzer.md and the output on stdin")
    b.set_defaults(func=build)

    m = sub.add_parser("map", help="map local files (no download, no hash check)")
    m.add_argument("source")
    m.add_argument("out_dir")
    m.add_argument("files", nargs="+", help="the source's files, in sources.yaml `files` order")
    m.add_argument("--all-rows", action="store_true", help="skip the row selection")
    m.set_defaults(func=map_cmd)

    c = sub.add_parser("check-ids", help="identifier conformance against the vendored crosswalk")
    c.add_argument("--crosswalk", help="another crosswalk JSON (default: the pinned vendored copy)")
    c.add_argument("files", nargs="+")
    c.set_defaults(func=check_ids_cmd)

    s = sub.add_parser("check-shape", help="FEATURES-array shape check")
    s.add_argument("--engine-config", required=True, help="exported Senzing engine config JSON")
    s.add_argument("files", nargs="+")
    s.set_defaults(func=check_shape_cmd)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except (fetch.HashMismatch, GateFailed, OSError, id_conformance.CrosswalkMismatch) as err:  # OSError: I/O, URLs
        print(f"FAILED: {err}", file=sys.stderr)
        return 1
