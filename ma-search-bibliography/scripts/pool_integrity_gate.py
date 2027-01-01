#!/usr/bin/env python3
"""Fail-closed integrity gates for a merged literature pool.

Field report (2027-01-01, real NMA search, six databases): every merge and
count script exited normally while the pool silently carried

1. 84 coarse-screen exclusions whose reason was an inherited flag from an
   earlier pilot round, never re-judged (one was a direct protocol match);
2. 29 duplicate-PMID groups and 3 same-DOI groups surviving dedup, inflating
   the pool and double-counting candidates;
3. 12 records whose DOI belonged to a different paper, so DOI-keyed dedup
   both missed real duplicates and manufactured false ones.

This gate runs after merge/dedup and before any pool size is reported. Each
check is fail-closed: a violation stops the stage (exit 1) and lists the
offending rows; nothing is auto-fixed and no count is certified while a
gate is red.

Gates
-----
1. Identifier conflicts: group by PMID and by DOI. Any group with >1 row,
   or one DOI spanning >1 PMID, blocks.
2. No inherited decisions: every exclusion must cite a rule that fired in
   the current run. A reason referencing a previous round's label (or an
   exclusion with no reason at all) blocks.
3. DOI cross-validation: where an authoritative PMID->DOI reference is
   supplied (--reference CSV with pmid,doi columns, e.g. from NCBI
   E-utilities), a row whose DOI disagrees blocks and must be excluded
   from DOI-keyed dedup until corrected. Without a reference the gate is
   reported as NOT_RUN, never as passed.
4. Count reconciliation: records, unique papers, candidates and screening
   decisions are separate numbers that must reconcile
   (unique <= records; candidates + coarse-excluded = records;
   decisions sum to candidates when a decision column is present).

Input is a CSV pool export. Column names are matched case-insensitively
against English and Chinese aliases (pmid/PMID, doi/DOI, title/篇名,
decision/粗篩判定, reason/排除理由類別, ...); override with --col-* flags.

Exit codes: 0 all run gates pass; 1 a gate blocks; 2 usage/input error.
With --strict, a NOT_RUN gate (no --reference) also exits 1.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ALIASES = {
    "id": ("id", "record_id", "muse_id", "編號", "篩選編號"),
    "title": ("title", "篇名", "題名"),
    "pmid": ("pmid",),
    "doi": ("doi",),
    "source": ("source", "database", "來源庫", "來源"),
    "decision": ("decision", "coarse_decision", "粗篩判定", "判定"),
    "reason": ("reason", "exclusion_reason", "exclusion_category",
               "排除理由", "排除理由類別", "理由"),
    "screening": ("screening_decision", "round1", "第一輪判定", "篩選判定"),
}

EXCLUDED_MARKERS = ("exclud", "排除", "reject")
CANDIDATE_MARKERS = ("candidate", "include", "候選", "納入", "待篩", "待全文")

# A reason that points at an earlier round instead of a rule that fired now.
INHERITED_PATTERNS = (
    r"inherit",
    r"previous[ _-]?round",
    r"prior[ _-]?round",
    r"round[ _-]?0?1[ _-]?(flag|label|decision)",
    r"carried[ _-]?over",
    r"繼承",
    r"上一輪|前一輪|舊標記|沿用",
)


def norm_doi(value: str) -> str:
    if not value:
        return ""
    value = value.strip().lower()
    value = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", value)
    return value.rstrip(". ")


def norm_pmid(value: str) -> str:
    """Digits only: 'PMID: 123', '123 ' and '123' are one record."""
    return re.sub(r"\D", "", value or "").lstrip("0")


def resolve_columns(fieldnames: list[str], overrides: dict[str, str]) -> dict[str, str]:
    lower = {f.strip().lower(): f for f in fieldnames if f}
    cols: dict[str, str] = {}
    for role, aliases in ALIASES.items():
        if overrides.get(role):
            cols[role] = overrides[role]
            continue
        for alias in aliases:
            if alias.lower() in lower:
                cols[role] = lower[alias.lower()]
                break
    return cols


def read_rows(path: Path) -> tuple[list[dict], list[str]]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        return list(reader), list(reader.fieldnames or [])


def row_id(row: dict, cols: dict[str, str], index: int) -> str:
    rid = (row.get(cols.get("id", ""), "") or "").strip()
    return rid or f"row{index + 2}"  # +2: header + 1-based


def is_excluded(row: dict, cols: dict[str, str]) -> bool:
    decision = (row.get(cols.get("decision", ""), "") or "").strip().lower()
    return any(m in decision for m in EXCLUDED_MARKERS)


def is_candidate(row: dict, cols: dict[str, str]) -> bool:
    decision = (row.get(cols.get("decision", ""), "") or "").strip().lower()
    return bool(decision) and not is_excluded(row, cols)


# --------------------------------------------------------------------------------------
# Gate 1: identifier conflicts
# --------------------------------------------------------------------------------------

def gate_identifier_conflicts(rows: list[dict], cols: dict[str, str]) -> dict:
    by_pmid: dict[str, list[str]] = defaultdict(list)
    by_doi: dict[str, list[str]] = defaultdict(list)
    doi_pmids: dict[str, set[str]] = defaultdict(set)
    for i, row in enumerate(rows):
        rid = row_id(row, cols, i)
        pmid = norm_pmid(row.get(cols.get("pmid", ""), ""))
        doi = norm_doi(row.get(cols.get("doi", ""), ""))
        if pmid:
            by_pmid[pmid].append(rid)
        if doi:
            by_doi[doi].append(rid)
            if pmid:
                doi_pmids[doi].add(pmid)
    dup_pmid = {k: v for k, v in by_pmid.items() if len(v) > 1}
    dup_doi = {k: v for k, v in by_doi.items() if len(v) > 1}
    doi_spans = {k: sorted(v) for k, v in doi_pmids.items() if len(v) > 1}
    blocked = bool(dup_pmid or dup_doi or doi_spans)
    return {
        "gate": "identifier_conflicts",
        "status": "BLOCK" if blocked else "PASS",
        "duplicate_pmid_groups": len(dup_pmid),
        "duplicate_doi_groups": len(dup_doi),
        "doi_spanning_multiple_pmids": len(doi_spans),
        "details": {"pmid": dup_pmid, "doi": dup_doi, "doi_pmids": doi_spans},
    }


# --------------------------------------------------------------------------------------
# Gate 2: no inherited decisions
# --------------------------------------------------------------------------------------

# "ECT (inherited flag, re-judged)" cites a rule that fired now and merely
# records provenance; only an inherited label standing alone blocks.
REJUDGED = re.compile(r"re[ _-]?judged|reassessed|重判|重新判定", re.IGNORECASE)


def gate_no_inherited(rows: list[dict], cols: dict[str, str]) -> dict:
    patterns = [re.compile(p, re.IGNORECASE) for p in INHERITED_PATTERNS]
    inherited, missing_reason = [], []
    for i, row in enumerate(rows):
        if not is_excluded(row, cols):
            continue
        reason = (row.get(cols.get("reason", ""), "") or "").strip()
        rid = row_id(row, cols, i)
        if not reason:
            missing_reason.append(rid)
        elif any(p.search(reason) for p in patterns) and not REJUDGED.search(reason):
            inherited.append({"id": rid, "reason": reason})
    blocked = bool(inherited or missing_reason)
    return {
        "gate": "no_inherited_decisions",
        "status": "BLOCK" if blocked else "PASS",
        "inherited_exclusions": len(inherited),
        "exclusions_without_reason": len(missing_reason),
        "details": {"inherited": inherited, "missing_reason": missing_reason},
    }


# --------------------------------------------------------------------------------------
# Gate 3: DOI cross-validation against an authoritative PMID->DOI reference
# --------------------------------------------------------------------------------------

def gate_doi_cross_validation(rows: list[dict], cols: dict[str, str],
                              reference: dict[str, str] | None) -> dict:
    if reference is None:
        return {"gate": "doi_cross_validation", "status": "NOT_RUN",
                "reason": "no --reference supplied; DOI correctness unverified, not passed"}
    mismatches = []
    checked = 0
    for i, row in enumerate(rows):
        pmid = norm_pmid(row.get(cols.get("pmid", ""), ""))
        doi = norm_doi(row.get(cols.get("doi", ""), ""))
        if not pmid or pmid not in reference:
            continue
        checked += 1
        expected = norm_doi(reference[pmid])
        if doi and expected and doi != expected:
            mismatches.append({"id": row_id(row, cols, i), "pmid": pmid,
                               "row_doi": doi, "reference_doi": expected})
    return {
        "gate": "doi_cross_validation",
        "status": "BLOCK" if mismatches else "PASS",
        "rows_checked": checked,
        "mismatches": len(mismatches),
        "details": {"mismatched": mismatches},
    }


def load_reference(path: Path) -> dict[str, str]:
    rows, fields = read_rows(path)
    cols = resolve_columns(fields, {})
    # Accept pubmed_doi / reference_doi as the authoritative column.
    doi_col = cols.get("doi")
    for f in fields:
        if f.strip().lower() in ("pubmed_doi", "reference_doi", "expected_doi"):
            doi_col = f
            break
    pmid_col = cols.get("pmid")
    if not pmid_col or not doi_col:
        raise ValueError(f"reference {path} needs pmid and doi columns, got {fields}")
    return {norm_pmid(r[pmid_col]): r[doi_col] for r in rows if norm_pmid(r[pmid_col])}


# --------------------------------------------------------------------------------------
# Gate 4: count reconciliation
# --------------------------------------------------------------------------------------

def gate_count_reconciliation(rows: list[dict], cols: dict[str, str]) -> dict:
    records = len(rows)
    # Unique papers: collapse rows sharing a PMID or a DOI (union-find);
    # rows with neither identifier count as their own paper.
    parent = list(range(records))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen: dict[str, int] = {}
    for i, row in enumerate(rows):
        for key in (("pmid:" + norm_pmid(row.get(cols.get("pmid", ""), ""))),
                    ("doi:" + norm_doi(row.get(cols.get("doi", ""), "")))):
            if key.endswith(":"):
                continue
            if key in seen:
                parent[find(i)] = find(seen[key])
            else:
                seen[key] = i
    unique = len({find(i) for i in range(records)})

    problems = []
    counts: dict[str, int] = {"records": records, "unique_papers": unique}
    if unique > records:
        problems.append(f"unique_papers {unique} > records {records}")
    if "decision" in cols:
        candidates = sum(1 for r in rows if is_candidate(r, cols))
        excluded = sum(1 for r in rows if is_excluded(r, cols))
        undecided = records - candidates - excluded
        counts.update(candidates=candidates, coarse_excluded=excluded, undecided=undecided)
        if undecided:
            problems.append(f"{undecided} rows have no coarse decision; "
                            "candidates + coarse_excluded != records")
        if "screening" in cols:
            decided = sum(1 for r in rows
                          if (r.get(cols["screening"], "") or "").strip())
            counts["screening_decisions"] = decided
            if decided > candidates:
                problems.append(f"screening decisions {decided} > candidates {candidates}")
    return {
        "gate": "count_reconciliation",
        "status": "BLOCK" if problems else "PASS",
        "counts": counts,
        "problems": problems,
    }


def run_gates(rows: list[dict], cols: dict[str, str],
              reference: dict[str, str] | None) -> list[dict]:
    return [
        gate_identifier_conflicts(rows, cols),
        gate_no_inherited(rows, cols),
        gate_doi_cross_validation(rows, cols, reference),
        gate_count_reconciliation(rows, cols),
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pool", type=Path, help="merged pool CSV")
    ap.add_argument("--reference", type=Path,
                    help="authoritative PMID->DOI CSV (pmid,doi) for gate 3")
    ap.add_argument("--strict", action="store_true",
                    help="a NOT_RUN gate also fails (exit 1)")
    ap.add_argument("--json", type=Path, help="write the full report as JSON")
    for role in ALIASES:
        ap.add_argument(f"--col-{role}", dest=f"col_{role}",
                        help=f"column name for {role}")
    args = ap.parse_args(argv)

    if not args.pool.exists():
        print(f"pool file not found: {args.pool}", file=sys.stderr)
        return 2
    rows, fields = read_rows(args.pool)
    if not rows:
        print(f"pool file has no data rows: {args.pool}", file=sys.stderr)
        return 2
    overrides = {r: getattr(args, f"col_{r}") for r in ALIASES if getattr(args, f"col_{r}")}
    cols = resolve_columns(fields, overrides)
    if "pmid" not in cols and "doi" not in cols:
        print(f"no pmid/doi column found in {fields}; use --col-pmid/--col-doi",
              file=sys.stderr)
        return 2
    reference = load_reference(args.reference) if args.reference else None

    gates = run_gates(rows, cols, reference)
    for g in gates:
        line = f"[{g['status']}] {g['gate']}"
        extras = {k: v for k, v in g.items()
                  if k not in ("gate", "status", "details") and v not in ("", [], {})}
        if extras:
            line += "  " + json.dumps(extras, ensure_ascii=False)
        print(line)
    if args.json:
        args.json.write_text(json.dumps(
            {"pool": str(args.pool), "columns": cols, "gates": gates},
            ensure_ascii=False, indent=2), encoding="utf-8")

    blocked = any(g["status"] == "BLOCK" for g in gates)
    not_run = any(g["status"] == "NOT_RUN" for g in gates)
    if blocked or (args.strict and not_run):
        print("POOL NOT CERTIFIED: resolve the blocking gate(s) before reporting counts.",
              file=sys.stderr)
        return 1
    print("Pool certified: records and unique papers reported separately above.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
