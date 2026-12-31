# Topic Prescan: Four Mandatory Checks (Stage 00)

**Origin**: 2026-12-30 NMA-008 empirical preflight (thoracotomy/VATS chronic postsurgical pain
prevention). The prescan rated the topic "viable after re-scoping" on title/abstract-level
evidence; arm-level checking showed the original ten-node scheme was NO-GO. Four checks were
missing. They are now mandatory for every topic prescan, and are enforced as manual gates in
`topic_competitor_scan.py` (`assessments` in the candidates YAML). **A topic with any check
unassessed cannot be rated "ready to run" / `GO`; a check assessed `false` rejects the scheme
as designed** (re-scope and re-assess, do not proceed on the original scheme).

Gate keys: `competitor_actual_coverage`, `arm_level_background`,
`outcome_definition_strata`, `trial_family_dedup` — alongside the existing
`connected_rct_network`, `transitivity`, `substantive_novelty`.

---

## Check 1 — Competitor actual coverage (`competitor_actual_coverage`)

Read what existing SR/MA/NMAs **actually did**, not what their title/abstract claim.

- [ ] For every prior review that could overlap, open the **supplement / appendix**: subgroup
      and stratified networks, node counts, trial counts, outcomes and time points per network.
- [ ] Record per prior review: populations/settings covered, nodes, trials, patients,
      outcome definitions, search cutoff.
- [ ] Novelty is judged against that actual coverage. "They only did a class-level network"
      is not a claim you may make from the abstract.

*NMA-008 failure*: prescan said the 2026 BJA regional-anaesthesia CPSP NMA "only did
neuraxial vs peripheral classes"; its supplement in fact ran a thoracotomy network
(16 trials, 14 nodes) and a VATS network (19 trials, ~20 nodes) — per-block ranking was
already done, so "thoracic-specific individual nodes" was not novel.

`true` = supplements/subgroup networks of overlapping reviews read and incremental value
stated against actual coverage. `false` = actual coverage already contains the proposed
comparison/ranking with no defensible increment.

## Check 2 — Arm-level background and combination arms (`arm_level_background`)

Nodes are **strategies on a background**, not drug/block names.

- [ ] For each candidate trial, record per arm: intervention **plus shared background**
      (e.g. TEA, PCIA base drug, local infiltration, usual multimodal care).
- [ ] Combination-arm incremental contrasts (e.g. PVB + perineural ketamine vs PVB;
      ESPB + IV esketamine vs ESPB) must keep their randomised edge. **Never collapse a
      combination arm into its main intervention** — that deletes exactly the adjunct
      contrast the trial randomised.
- [ ] A placebo/control hub is valid only if the shared background is equivalent across the
      trials feeding it. TEA + placebo ≠ no-block + placebo; PCIA backgrounds must be
      checked for base drug and co-interventions.
- [ ] Distinguish route/timing variants that are not exchangeable (IV vs perineural,
      single-shot vs catheter, pre- vs post-incision) before merging them into one node.

*NMA-008 failure*: the draft rule "combination arm → main intervention" erased the Moharam
(PVB + perineural ketamine vs PVB), Yang 2026 and ESPB + esketamine incremental contrasts;
Brulotte's pregabalin vs placebo arms both had TEA, so its placebo could not hub a
no-regional-anaesthesia network.

`true` = arm-level background table built for the candidate set and node rules preserve
incremental contrasts. `false` = connectivity depends on collapsing combination arms or on
non-equivalent control backgrounds.

## Check 3 — Outcome-definition strata (`outcome_definition_strata`)

Connectivity must survive **strict** outcome definitions, not loose merging.

- [ ] Tag every candidate result by: construct (e.g. any pain vs moderate-to-severe vs
      neuropathic pain), condition (rest / cough / worst), instrument/threshold
      (NRS ≥1, NRS ≥4, VAS ≥40, LANSS, painDETECT), and time point.
- [ ] Time points are separate networks (e.g. 3 months ≠ 6 months; 8 weeks is not
      3 months; a "1–3 month persistence range" is not 3-month point prevalence).
      The same patients at different time points are never summed into one sample.
- [ ] Run the connectivity test **preserving** procedure/setting, background and outcome
      strata. A loose-merged network may be shown only as a labelled contrast
      ("loose rules connect; strict rules fragment into N components"), never as the basis
      for a "connected" claim.

*NMA-008 failure*: loose merging of any-pain definitions connected 7 families / 7 nodes;
preserving procedure, background and outcome differences fragmented the same data into
2–5 components.

`true` = strict-strata connectivity demonstrated for at least the primary
outcome/time point (or a defensible stratified pairwise/conditional-NMA plan if it
fragments). `false` = the network only connects under loose outcome merging.

## Check 4 — Trial-family deduplication (`trial_family_dedup`)

Reports are not trials. Count **trial families**.

- [ ] Cluster reports sharing a registration number, ethics approval number, centre,
      overlapping authors, recruitment period, or near-identical arm-level results into one
      family; keep the most complete report for the primary set.
- [ ] Multi-arm trials: shared control arms are not independent data; expanding arms into
      pairwise edges is for connectivity display only, with correlation handled in analysis.
- [ ] Check prior reviews' candidate tables for double-counted families and cohort/
      mixed-population labels before reusing their counts.

*NMA-008 failure*: Zhao 2022 (3-arm) and Zhao 2023 (4-arm) are one family
(same ChiCTR2100046730, same ethics number, centre and overlapping authors); counting both
inflates the VATS evidence base.

`true` = candidate list deduplicated to families with the clustering evidence recorded.
`false` = counts/connectivity depend on duplicate reports of the same trial.

---

## Gate table (required in every prescan report)

| Gate | PASS / PARTIAL / FAIL / NOT TESTED | Evidence (file / record IDs) |
| --- | --- | --- |
| Competitor actual coverage | | |
| Arm-level background & combination arms | | |
| Outcome-definition strata (strict connectivity) | | |
| Trial-family deduplication | | |
| Connected RCT network | | |
| Transitivity | | |
| Substantive novelty | | |

Verdict mapping:

- Any gate **FAIL** → original scheme **NO-GO** (`REJECT` in the competitor scan);
  a re-scoped scheme may be **CONDITIONAL_GO** only with the re-scope stated and the
  failed gates re-assessed under it.
- Any gate **NOT TESTED / PARTIAL** → at most **CONDITIONAL_GO / PENDING_REVIEW**;
  never "ready to run".
- All gates **PASS** → eligible for **GO** (subject to the registry/PubMed scan).
