"""The build driver end to end: a sources.yaml whose URLs are local file:// fixtures, the real mappers and gates."""

import json
import runpy
import shutil

import pytest
import yaml
from conftest import FIXTURES, IRS_EO, read_jsonl, zip_file

from public_records import cli, fetch

CONFIG = FIXTURES / "engine_config.json"
SETTINGS, PACKAGED, BASE = cli.load_sources()


def entry(path, **extra):
    return {"file": path.name, "url": path.as_uri(), "sha256": fetch.sha256_file(path), **extra}


@pytest.fixture
def remote(tmp_path):
    """A sources.yaml for IRS-EO, SAM-EXCLUSIONS (zipped) and GLEIF served from file:// URLs."""
    data = FIXTURES / "sources"
    sam_zip = zip_file(data / "sam_exclusions.csv", tmp_path / "sam.ZIP", "sam.CSV")
    gleif = {kind: zip_file(FIXTURES / "gleif" / f"{kind}.csv", tmp_path / f"{kind}.csv.zip")
             for kind in ("lei2", "rr", "repex")}
    gleif["registration_authorities"] = FIXTURES / "gleif" / "registration-authorities.json"
    sources = {
        "IRS-EO": {**PACKAGED["IRS-EO"], "files": {path.stem: entry(path) for path in IRS_EO}},
        "SAM-EXCLUSIONS": {**PACKAGED["SAM-EXCLUSIONS"], "files": {"data": entry(
            sam_zip, member_sha256=fetch.sha256_file(data / "sam_exclusions.csv"))}},
        "GLEIF": {**PACKAGED["GLEIF"], "files": {k: entry(p) for k, p in gleif.items()}},
    }
    settings = {**SETTINGS, "crosswalk": str(BASE / SETTINGS["crosswalk"]), "retries": 1}
    path = tmp_path / "sources.yaml"
    path.write_text(yaml.safe_dump({"settings": settings, "sources": sources}), encoding="utf-8")
    return path


def run(remote, tmp_path, *args):
    return cli.main(["--sources", str(remote), "build", "--dl", str(tmp_path / "dl"), "--out", str(tmp_path / "out"),
                     *args])


def test_build_fetches_maps_and_gates(remote, tmp_path, capsys):
    analyzer = shutil.which("true")
    assert run(remote, tmp_path, "--engine-config", str(CONFIG), "--analyzer", analyzer) == 0
    out = capsys.readouterr().out
    assert "ALL GATES PASSED" in out and "PASS analyzer" in out
    irs = [r["RECORD_ID"] for r in read_jsonl(tmp_path / "out" / "irs_eo.jsonl")]
    assert irs == ["000000001", "000000002", "000000003", "000000004"]  # eo1..eo4, in sources.yaml order
    assert len(read_jsonl(tmp_path / "out" / "sam_exclusions.jsonl")) == 5
    assert len(read_jsonl(tmp_path / "out" / "gleif.jsonl")) == 7  # every LEI but the annulled one
    provenance = (tmp_path / "dl" / SETTINGS["provenance_log"]).read_text(encoding="utf-8").splitlines()
    assert len(provenance) == 9  # the four IRS files + SAM + the four GLEIF files
    # a second run reuses the verified downloads, even with --no-fetch
    assert run(remote, tmp_path, "--no-fetch", "irs_eo") == 0
    assert "SKIP shape check" in capsys.readouterr().out


def test_build_stops_on_a_new_snapshot(remote, tmp_path, capsys):
    doc = yaml.safe_load(remote.read_text(encoding="utf-8"))
    doc["sources"]["IRS-EO"]["files"]["eo2"]["sha256"] = "0" * 64
    remote.write_text(yaml.safe_dump(doc), encoding="utf-8")
    assert run(remote, tmp_path, "IRS-EO") == 1
    assert "rerun with --accept-new" in capsys.readouterr().err
    assert run(remote, tmp_path, "IRS-EO", "--accept-new") == 0
    assert "ACCEPTED NEW SNAPSHOT" in capsys.readouterr().err


def test_build_reports_an_unreachable_url(remote, tmp_path, capsys):
    doc = yaml.safe_load(remote.read_text(encoding="utf-8"))
    doc["sources"]["IRS-EO"]["files"]["eo1"]["url"] = (tmp_path / "gone.csv").as_uri()
    remote.write_text(yaml.safe_dump(doc), encoding="utf-8")
    assert run(remote, tmp_path, "IRS-EO") == 1
    assert capsys.readouterr().err.splitlines()[-1].startswith("FAILED: ")


def test_build_gate_failures(remote, tmp_path, capsys):
    assert run(remote, tmp_path, "IRS-EO", "--analyzer", shutil.which("false")) == 1
    assert "JSON analyzer exit 1" in capsys.readouterr().err
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    config["G2_CONFIG"]["CFG_DSRC"] = []  # IRS-EO not registered
    unregistered = tmp_path / "config.json"
    unregistered.write_text(json.dumps(config), encoding="utf-8")
    assert run(remote, tmp_path, "IRS-EO", "--engine-config", str(unregistered)) == 1
    assert "FEATURES shape check failed" in capsys.readouterr().err


def test_build_id_gate_failure(remote, tmp_path, capsys):
    crosswalk = json.loads((BASE / SETTINGS["crosswalk"]).read_text(encoding="utf-8"))
    del crosswalk["canonical"]["EIN"]  # IRS-EO's TAX_ID_TYPE EIN is then non-canonical
    path = tmp_path / "crosswalk.json"
    path.write_text(json.dumps(crosswalk), encoding="utf-8")
    doc = yaml.safe_load(remote.read_text(encoding="utf-8"))
    doc["settings"].update(crosswalk=str(path), crosswalk_sha256=fetch.sha256_file(path))
    remote.write_text(yaml.safe_dump(doc), encoding="utf-8")
    assert run(remote, tmp_path, "IRS-EO") == 1
    assert "identifier conformance failed" in capsys.readouterr().err


def test_build_latest_gleif_publish(remote, tmp_path, capsys):
    doc = yaml.safe_load(remote.read_text(encoding="utf-8"))
    files = doc["sources"]["GLEIF"]["files"]
    publish = {"data": {"publish_date": "2026-12-01 08:00:00"}}
    for kind in ("lei2", "rr", "repex"):
        publish["data"][kind] = {"full_file": {"csv": {"url": files[kind]["url"], "size": 1, "record_count": 1}}}
        files[kind]["sha256"] = "0" * 64  # the pinned publish is not what the API serves
    api = tmp_path / "latest.json"
    api.write_text(json.dumps(publish), encoding="utf-8")
    doc["sources"]["GLEIF"]["latest_api"] = api.as_uri()
    remote.write_text(yaml.safe_dump(doc), encoding="utf-8")
    assert run(remote, tmp_path, "GLEIF") == 1  # pinned: refused
    assert run(remote, tmp_path, "GLEIF", "--latest") == 0
    err = capsys.readouterr().err
    assert "GLEIF latest publish 2026-12-01 08:00:00" in err and "ACCEPTED NEW SNAPSHOT" in err


@pytest.mark.skipif(not shutil.which("sz_json_analyzer"), reason="Senzing SDK sz_json_analyzer not on PATH")
def test_build_with_the_senzing_json_analyzer(remote, tmp_path):
    analyzer = shutil.which("sz_json_analyzer")  # its built-in feature catalog
    assert run(remote, tmp_path, "SAM-EXCLUSIONS", "--analyzer", analyzer) == 0
    assert (tmp_path / "out" / "sam_exclusions.analyzer.md").exists()


def test_map_command(tmp_path, capsys):
    assert cli.main(["map", "irs-eo", str(tmp_path), *map(str, IRS_EO)]) == 0
    assert len(read_jsonl(tmp_path / "irs_eo.jsonl")) == 4
    assert "irs_eo.jsonl" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="lei2, rr, repex, registration_authorities"):
        cli.main(["map", "GLEIF", str(tmp_path), "one.zip"])


def test_list_command(capsys):
    assert cli.main(["list"]) == 0
    out = capsys.readouterr().out
    for key, src in PACKAGED.items():
        assert key in out and src["mapper"] in out
    assert out.count("licence:") == len(PACKAGED)


def test_check_commands(tmp_path):
    mapped = tmp_path / "irs_eo.jsonl"
    cli.main(["map", "IRS-EO", str(tmp_path), *map(str, IRS_EO)])
    assert cli.main(["check-ids", str(mapped)]) == 0
    assert cli.main(["check-ids", "--crosswalk", str(BASE / SETTINGS["crosswalk"]), str(mapped)]) == 0
    assert cli.main(["check-shape", "--engine-config", str(CONFIG), str(mapped)]) == 0
    mapped.write_text('{"DATA_SOURCE": "IRS-EO", "RECORD_ID": "1"}\n', encoding="utf-8")
    assert cli.main(["check-shape", "--engine-config", str(CONFIG), str(mapped)]) == 1
    mapped.write_text('{"DATA_SOURCE": "IRS-EO", "RECORD_ID": "1", "FEATURES": [{"OTHER_ID_NUMBER": "1"}]}\n',
                      encoding="utf-8")
    assert cli.main(["check-ids", str(mapped)]) == 1


def test_source_names_resolve():
    assert cli.resolve(PACKAGED, []) == list(PACKAGED)
    assert cli.resolve(PACKAGED, ["ppp_loans", "gleif"]) == ["PPP_LOANS", "GLEIF"]
    with pytest.raises(SystemExit, match="unknown source"):
        cli.resolve(PACKAGED, ["NOPE"])


def test_every_source_is_wired():
    for src in PACKAGED.values():
        assert cli.spec_path(src).exists()
        assert cli.mapper_module(src).__doc__
        for entry_ in src["files"].values():
            assert entry_["sha256"] and entry_["url"] and entry_["file"]
        assert src["licence"] and src["cadence"]


def test_directories_from_environment(remote, tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLIC_RECORDS_DL", str(tmp_path / "dl"))
    monkeypatch.setenv("PUBLIC_RECORDS_OUT", str(tmp_path / "env-out"))
    assert cli.main(["--sources", str(remote), "build", "IRS-EO"]) == 0
    assert (tmp_path / "env-out" / "irs_eo.jsonl").exists()


def test_module_entry_point(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["public_records", "list"])
    with pytest.raises(SystemExit) as stop:
        runpy.run_module("public_records", run_name="__main__")
    assert stop.value.code == 0 and "GLEIF" in capsys.readouterr().out
