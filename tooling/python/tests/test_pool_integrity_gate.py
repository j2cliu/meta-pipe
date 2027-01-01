"""Regression tests for the pool integrity gates (field report 2027-01-01).

Each test reproduces one silent failure from a real six-database NMA search:
84 inherited-flag exclusions, 29 duplicate-PMID groups, 12 mismatched DOIs,
and pool counts that did not reconcile. Every script had exited normally.
"""

from __future__ import annotations

import csv
import importlib.util
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "ma-search-bibliography" / "scripts" / "pool_integrity_gate.py"


def _load():
    spec = importlib.util.spec_from_file_location("pool_integrity_gate", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules["pool_integrity_gate"] = mod
    spec.loader.exec_module(mod)
    return mod


gate = _load()

COLS = {"id": "id", "title": "title", "pmid": "pmid", "doi": "doi",
        "source": "source", "decision": "decision", "reason": "reason"}


def _row(**kw):
    base = {"id": "P1", "title": "A trial", "pmid": "", "doi": "",
            "source": "PubMed", "decision": "candidate", "reason": ""}
    base.update(kw)
    return base


# Gate 1: identifier conflicts -------------------------------------------------

def test_duplicate_pmid_blocks():
    rows = [_row(id="P1", pmid="22387644"),
            _row(id="P2", pmid="PMID: 22387644", source="Embase",
                 decision="excluded", reason="no myalgia outcome")]
    result = gate.gate_identifier_conflicts(rows, COLS)
    assert result["status"] == "BLOCK"
    assert result["duplicate_pmid_groups"] == 1


def test_doi_spanning_two_pmids_blocks():
    rows = [_row(id="P1", pmid="111", doi="10.1000/xyz"),
            _row(id="P2", pmid="222", doi="https://doi.org/10.1000/XYZ")]
    result = gate.gate_identifier_conflicts(rows, COLS)
    assert result["status"] == "BLOCK"
    assert result["doi_spanning_multiple_pmids"] == 1


def test_unique_identifiers_pass():
    rows = [_row(id="P1", pmid="111", doi="10.1000/a"),
            _row(id="P2", pmid="222", doi="10.1000/b"),
            _row(id="P3")]  # neither identifier: alone, not a conflict
    assert gate.gate_identifier_conflicts(rows, COLS)["status"] == "PASS"


# Gate 2: no inherited decisions ----------------------------------------------

def test_inherited_flag_exclusion_blocks():
    rows = [_row(decision="excluded", reason="inherited_round01_flag")]
    result = gate.gate_no_inherited(rows, COLS)
    assert result["status"] == "BLOCK"
    assert result["inherited_exclusions"] == 1


def test_inherited_flag_chinese_reason_blocks():
    rows = [_row(decision="粗篩排除", reason="繼承標記")]
    assert gate.gate_no_inherited(rows, COLS)["status"] == "BLOCK"


def test_exclusion_without_reason_blocks():
    rows = [_row(decision="excluded", reason="")]
    result = gate.gate_no_inherited(rows, COLS)
    assert result["status"] == "BLOCK"
    assert result["exclusions_without_reason"] == 1


def test_rejudged_provenance_note_passes():
    # Substantive reason + provenance note is a rule that fired now.
    rows = [_row(decision="粗篩排除", reason="ECT（繼承標記重判）"),
            _row(id="P2", decision="excluded",
                 reason="ECT population (inherited flag, re-judged)")]
    assert gate.gate_no_inherited(rows, COLS)["status"] == "PASS"


def test_rule_cited_exclusion_passes():
    rows = [_row(decision="excluded", reason="no succinylcholine term in title/abstract"),
            _row(id="P2", decision="candidate")]
    assert gate.gate_no_inherited(rows, COLS)["status"] == "PASS"


# Gate 3: DOI cross-validation -------------------------------------------------

def test_doi_mismatch_against_reference_blocks():
    rows = [_row(pmid="41566470", doi="10.1213/01.ane.0000126935.87196.4c")]
    reference = {"41566470": "10.1186/s13063-026-09463-3"}
    result = gate.gate_doi_cross_validation(rows, COLS, reference)
    assert result["status"] == "BLOCK"
    assert result["mismatches"] == 1


def test_doi_matching_reference_passes():
    rows = [_row(pmid="41566470", doi="10.1186/s13063-026-09463-3")]
    reference = {"41566470": "10.1186/s13063-026-09463-3"}
    assert gate.gate_doi_cross_validation(rows, COLS, reference)["status"] == "PASS"


def test_doi_gate_without_reference_is_not_run_never_pass():
    result = gate.gate_doi_cross_validation([_row()], COLS, None)
    assert result["status"] == "NOT_RUN"


# Gate 4: count reconciliation --------------------------------------------------

def test_counts_report_records_and_unique_separately():
    rows = [_row(id="P1", pmid="111"),
            _row(id="P2", pmid="111", decision="excluded", reason="duplicate copy"),
            _row(id="P3", pmid="222", decision="excluded", reason="ECT population")]
    result = gate.gate_count_reconciliation(rows, COLS)
    assert result["counts"]["records"] == 3
    assert result["counts"]["unique_papers"] == 2
    assert result["counts"]["candidates"] == 1
    assert result["counts"]["coarse_excluded"] == 2
    assert result["status"] == "PASS"


def test_undecided_rows_block_reconciliation():
    rows = [_row(decision=""), _row(id="P2", decision="candidate")]
    result = gate.gate_count_reconciliation(rows, COLS)
    assert result["status"] == "BLOCK"
    assert result["counts"]["undecided"] == 1


# CLI: fail-closed exit codes ----------------------------------------------------

def _write_pool(tmp_path: Path, rows: list[dict]) -> Path:
    path = tmp_path / "pool.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(COLS.values()))
        writer.writeheader()
        writer.writerows(rows)
    return path


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args],
                          capture_output=True, text=True)


def test_cli_blocks_dirty_pool(tmp_path):
    pool = _write_pool(tmp_path, [
        _row(id="P1", pmid="22387644"),
        _row(id="P2", pmid="22387644", decision="excluded",
             reason="inherited_round01_flag"),
    ])
    proc = _run(str(pool))
    assert proc.returncode == 1
    assert "POOL NOT CERTIFIED" in proc.stderr


def test_cli_certifies_clean_pool(tmp_path):
    pool = _write_pool(tmp_path, [
        _row(id="P1", pmid="111", doi="10.1000/a"),
        _row(id="P2", pmid="222", doi="10.1000/b",
             decision="excluded", reason="no myalgia outcome"),
    ])
    assert _run(str(pool)).returncode == 0


def test_cli_strict_fails_when_doi_gate_not_run(tmp_path):
    pool = _write_pool(tmp_path, [_row(pmid="111", doi="10.1000/a")])
    assert _run(str(pool)).returncode == 0          # NOT_RUN reported, not hidden
    assert _run(str(pool), "--strict").returncode == 1


def test_cli_missing_file_is_usage_error(tmp_path):
    assert _run(str(tmp_path / "nope.csv")).returncode == 2
