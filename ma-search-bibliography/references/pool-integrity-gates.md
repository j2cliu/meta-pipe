# Pool integrity gates (search/dedup stage)

Run after merge/dedup, **before any pool size is reported**:

```bash
uv run --project tooling/python \
  ma-search-bibliography/scripts/pool_integrity_gate.py <pool.csv> \
  [--reference <pmid_doi_reference.csv>] [--strict] [--json report.json]
```

Exit 0 certifies the pool; exit 1 blocks (the stage stops, counts are not
reportable); exit 2 is a usage/input error. Nothing is auto-fixed.

## Why (field report, 2027-01-01)

A real six-database NMA search merged cleanly — every script exited
normally, counts looked plausible — while the pool silently carried:

1. **84 inherited-flag exclusions**: coarse-screen reason "inherited
   round-01 flag", a pilot-round label never re-judged against the final
   protocol. At least 26 had the outcome in the title; one (Pandey 2012,
   PMID 22387644) was a direct protocol match. Re-judging moved 25 records
   into the screening set.
2. **29 duplicate-PMID groups + 3 same-DOI groups** surviving dedup:
   9 pairs double-counted inside the candidates, 19 pairs with one
   candidate and one excluded row, one pair with two different screening
   decisions. Reported unique count was 2,487; true was 2,458.
3. **12 mismatched DOIs** (DOI of a different paper, verified by PMID
   against NCBI): DOI-keyed dedup missed real duplicates and manufactured
   false ones — the 3 same-DOI groups above were caused by wrong DOIs.

## The four gates

1. **Identifier conflicts** — group by PMID and by DOI; any group with
   >1 row, or one DOI spanning >1 PMID, blocks and lists the groups.
2. **No inherited decisions** — every exclusion must cite a rule that
   fired in the current run. A reason referencing a previous round's
   label, or no reason at all, blocks. A substantive reason with a
   provenance note ("ECT (inherited flag, re-judged)") passes.
3. **DOI cross-validation** — with `--reference` (authoritative
   `pmid,doi` CSV, e.g. exported from NCBI E-utilities), a row whose DOI
   disagrees blocks and stays out of DOI-keyed dedup until corrected.
   Without a reference the gate reports `NOT_RUN` — never passed;
   `--strict` makes `NOT_RUN` fail.
4. **Count reconciliation** — records, unique papers, candidates and
   screening decisions are separate numbers that must reconcile
   (unique ≤ records; candidates + coarse-excluded = records; decisions
   ≤ candidates), same spirit as `prisma_flow.py --strict`.

## Input

CSV pool export. Columns are matched case-insensitively against English
and Chinese aliases (`pmid`, `doi`, `title`/`篇名`, `decision`/`粗篩判定`,
`reason`/`排除理由類別`, …); override any with `--col-<role>`.
Regression tests: `tooling/python/tests/test_pool_integrity_gate.py`.
