---
name: kp-horary
description: >
  Trigger this skill immediately and exclusively when the user types "/kp-horary" anywhere in their
  message. This skill performs Krishnamurti Paddhati (KP) horary astrology — answering specific
  yes/no/timing questions using a horary number 1-249, the moment of the question, and the location
  of the questioner. The skill computes the horary chart from scratch using pyswisseph (KP New
  ayanamsa, Placidus cusps), computes Ruling Planets with full calculation shown, performs cuspal
  sub-lord analysis with question-specific house combinations, cross-checks via Ruling Planets, and
  delivers a verdict with timing window and confidence level. Always use this skill — never attempt
  KP horary work without it. Also trigger when user says "KP horary", "horary number", "ask the chart",
  "Prashna in KP", or provides a 1-249 number with a question.
---

# KP Horary Astrology Skill — Wave-Orchestrated

## Overview

This skill performs full Krishnamurti Paddhati horary readings as a **wave orchestrator**: the main thread runs the conversational flow and synthesis, while heavy lifting fans out to parallel deterministic scripts and parallel Opus/Sonnet subagents.

Pipeline:
1. Phase 1 — Question Collection (main thread)
2. Phase 2 + Phase 3 — Chart + RP Computation (parallel Bash, deterministic)
3. Phase 3.5 — Significator Pre-compute (deterministic script)
4. Phase 3.9 — Chart & RP Verification Display (main thread)
5. Phase 4 — Question Category & House Combinations (main thread)
6. Phase 5 + Phase 6 + Phase 7 — Parallel analytic fan-out (Opus cusp-analysts + Sonnet RP-checker + Sonnet DBA-timing)
7. Phase 8 — Verdict Synthesis (main thread)

**Reference files — sliced and passed to subagents by role; main thread reads only when synthesizing.**

| File | Used by |
|------|---------|
| `references/methodology.md` | Synthesis only (Phase 8) |
| `references/house-combinations.md` | Phase 4 (main thread) |
| `references/249-table.md` | Phase 2 (already encoded in `compute_horary_chart.py`) |
| `references/ruling-planets.md` | Phase 3 (already encoded in `compute_ruling_planets.py`) |

**Computation scripts (all deterministic, no LLM):**

| File | Purpose |
|------|---------|
| `scripts/compute_horary_chart.py` | Generate horary chart from number + time + place; produces cusps, planets, dasha |
| `scripts/compute_ruling_planets.py` | Compute RP with full calculation breakdown |
| `scripts/lookup_significators.py` | Derive L1–L4 + occupants + house_lord + degree flags for every house, plus a global `planet_index` |

**Subagent role prompts (loaded from `agents/` and embedded in Agent tool prompts):**

| File | Model | Phase |
|------|-------|-------|
| `agents/cusp-analyst.md` | **opus** | Phase 5 — one per relevant cusp |
| `agents/rp-cross-checker.md` | sonnet | Phase 6 — one total |
| `agents/dba-timing.md` | sonnet | Phase 7 — one total |

---

## PHASE 1 — Question Collection

When `/kp-horary` is triggered, print:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
KP Horary Reading

Please provide:

1. Your question (specific, time-bound, yes/no preferred)
2. Horary number (1 to 249) — pick mentally without looking
3. Location of the questioner (city, country)
   [defaults to New Delhi, India if not specified]
4. Time of question
   [defaults to "now" — current IST if not specified]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

**Validation:**
- Number must be 1–249. Reject otherwise.
- Question should be specific. If vague ("will I be happy?"), ask for narrower framing before proceeding.
- Time must include timezone or city — if "now", use system time + IST default.

Resolve location to `(latitude, longitude, timezone)` for the scripts. If user gave only a city, look it up internally (don't ask).

---

## PHASE 2 + PHASE 3 — Chart + RP Computation (parallel Bash, Wave 1)

**Critical: dispatch both Bash calls in a SINGLE assistant message.** They share inputs and produce disjoint outputs.

```bash
python plugins/jyotish-suite/skills/kp-horary/scripts/compute_horary_chart.py \
  --number <N> \
  --datetime "<ISO datetime>" \
  --tz "<timezone>" \
  --lat <lat> \
  --lon <lon> \
  --question "<question>" \
  > /tmp/kp_horary_chart.json
```

```bash
python plugins/jyotish-suite/skills/kp-horary/scripts/compute_ruling_planets.py \
  --datetime "<ISO datetime>" \
  --tz "<timezone>" \
  --lat <lat> \
  --lon <lon> \
  > /tmp/kp_horary_rp.json
```

The horary Lagna is derived from the 1–249 number, NOT from the rising sign at the time of the question. The time and place determine planetary positions, cusps, and dasha — the number determines the Lagna. This is the defining feature of KP horary.

---

## PHASE 3.5 — Significator Pre-compute (deterministic, Wave 2)

After Phase 2 completes, run the significator lookup once. **No LLM table-lookup work happens after this** — every subagent reads from this pre-computed bundle.

```bash
python plugins/jyotish-suite/skills/kp-horary/scripts/lookup_significators.py \
  --chart /tmp/kp_horary_chart.json \
  > /tmp/kp_horary_significators.json
```

This pre-computes L1–L4, occupants, house_lord, retrograde / sandhi / gandanta / mrityu_bhaga / combust flags for every house, plus a global `planet_index` mapping each planet to its `house_occupied`, `houses_owned`, and full lord chain.

---

## PHASE 3.9 — Chart & RP Verification Display (main thread)

Render the chart and RP back to the user in clean tables before the analysis begins. This satisfies the "show all work" guarantee and lets the user spot any input error early.

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
HORARY CHART — verification
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Question:     [restated]
Horary No.:   [N]
Time:         [local datetime + timezone]
Place:        [city] ([lat], [lon])
Ayanamsa:     KP New = [value]
Horary Lagna: [sign] [degree-dms] (from segment [N] of 249)

CUSPAL POSITIONS
| Cusp | Degree | Sign | Star | Sub | SS |
| ... 12 rows ...                          |

PLANETARY POSITIONS
| Planet | Degree | Sign | Star | Sub | SS | Retro |
| ... 9 rows (Sun..Ketu) ...                          |

DASHA AT MOMENT
MD: [planet] — [start] to [end]
  BD: [planet] — [start] to [end]
    AD: [planet] — [start] to [end]
      SD: [planet] — [start] to [end]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

RULING PLANETS — calculation
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Day Lord:        [weekday at sunrise] → [planet]
Moon Sub Lord:   [planet]
Moon Star Lord:  [planet]
Moon Sign Lord:  [planet]
Lagna Sub Lord:  [planet]   ← strongest RP
Lagna Star Lord: [planet]
Lagna Sign Lord: [planet]

Final RP set (deduplicated, in strength order):
  [planet, planet, planet, ...]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

Proceed immediately to Phase 4 — do NOT block on user confirmation. If the user spots an error they will interrupt.

---

## PHASE 4 — Question Category & House Combinations (main thread)

Load `references/house-combinations.md`. Match the user's question to one of the categories (Marriage, New job, Job change, Promotion, Litigation, Property purchase, Property sale, Childbirth, Loan, Investment return, Travel, Foreign settlement, Health, Education, Lost item, Election, Project launch, etc.).

Extract:
- **Primary house** (e.g. 7 for marriage, 10 for career, 4 for property purchase)
- **Positive set** (houses that signify fructification)
- **Negative set** (houses that signify denial)

If no category fits cleanly, ask the user to clarify the question before fanning out — do not force-fit.

Build the **dispatch bundle** for Phase 5/6/7:
- `positive_set`, `negative_set`
- `primary_house`, `primary_csl` (from `/tmp/kp_horary_chart.json` → `cusps[primary_house - 1].sub_lord`)
- `primary_csl_star_lord`, `primary_csl_sub_lord` (from `/tmp/kp_horary_significators.json` → `planet_index[primary_csl]`)
- `fruitful_pool`: union of L1+L2+L3+L4 across all positive_set houses (for RP-checker and DBA-timing — they can re-derive, but pre-computing once saves duplicate work)
- `negative_pool`: same union over negative_set
- Full chart JSON, full RP JSON, full significator JSON — sliced per agent below

---

## PHASE 5 + PHASE 6 + PHASE 7 — Parallel analytic fan-out (Wave 3)

**Critical: dispatch all N+2 Agent tool calls in a SINGLE assistant message.** Otherwise they serialize.

### Phase 5 — Cuspal Sub Lord Analysis (Opus 4.7, one per relevant cusp)

For each house in the union of `positive_set` ∪ `{primary_house}` (deduplicated), dispatch one `cusp-analyst` agent:

- `subagent_type`: `"general-purpose"`
- `model`: `"opus"`
- Description: `"KP horary cusp <N> analyst"`
- Prompt: contents of `agents/cusp-analyst.md` followed by the per-agent payload:
  - `question`, `question_category`
  - `cusp` (the house number)
  - `role`: `"primary"` if this cusp is the question's primary house, else `"supporting"`
  - `positive_set`, `negative_set`
  - `chart` — relevant slice of `/tmp/kp_horary_chart.json` (cusps + planets)
  - `house_data` — `/tmp/kp_horary_significators.json` → `houses[<N>]`
  - `planet_index` — full `planet_index` from `/tmp/kp_horary_significators.json` (every planet's `house_occupied` + `houses_owned` + lord chain; required to trace signification across the whole chart)

### Phase 6 — RP Cross-Check (Sonnet 4.6, one total)

In the same fan-out message, dispatch one `rp-cross-checker` agent:

- `model`: `"sonnet"`
- Description: `"KP horary RP cross-check"`
- Prompt: contents of `agents/rp-cross-checker.md` followed by:
  - `question`, `question_category`
  - `final_rp`, `strongest_rp`, `rp_factors_in_strength_order` — from `/tmp/kp_horary_rp.json`
  - `positive_set`, `negative_set`
  - `significators_by_house` — slice of `/tmp/kp_horary_significators.json` covering every house in positive_set ∪ negative_set
  - `primary_house`, `primary_csl`, `primary_csl_star_lord`, `primary_csl_sub_lord`
  - `planet_index` — full

### Phase 7 — DBA Timing (Sonnet 4.6, one total)

In the same fan-out message, dispatch one `dba-timing` agent:

- `model`: `"sonnet"`
- Description: `"KP horary DBA timing"`
- Prompt: contents of `agents/dba-timing.md` followed by:
  - `question`, `current_datetime` (UTC ISO)
  - `positive_set`
  - `significators_by_house` — slice covering positive_set
  - `running_dba` — from `/tmp/kp_horary_chart.json` → `dasha.running`
  - `full_sequence` — from `/tmp/kp_horary_chart.json` → `dasha.full_sequence`
  - `final_rp` — from `/tmp/kp_horary_rp.json`
  - `planet_index` — full

### Collecting returns

Each subagent returns a strict JSON object (schema declared in its role file). Collect them:

- N cusp-analyst JSONs → array keyed by cusp number
- 1 rp-cross-checker JSON
- 1 dba-timing JSON

**JSON validation:** if a subagent returns malformed JSON, re-dispatch ONCE with a "your previous output was invalid JSON, return only the JSON object" prompt. On second failure, mark that unit as `{"verdict": "manual_review", ...}` and continue. Phase 8 must surface manual_review flags in the final output.

**Cross-dependency invariant:** no Wave-3 subagent reads any other Wave-3 subagent's output. The cusp-analyst is stateless of the rp-cross-checker; the dba-timing is stateless of both. Phase 8 is the only synthesis point.

---

## PHASE 8 — Verdict Synthesis (main thread)

Now and only now, load `references/methodology.md` for any final nuance. With all Wave-3 returns in hand, compose the verdict.

**Outcome logic** (deterministic, applied on the main thread):
- Take the **primary cusp's verdict** from the cusp-analyst with `role: "primary"`. This is the headline outcome.
- Cross-reference the supporting cusps' verdicts. If primary says `will_fructify` but all supporting cusps say `will_not`, downgrade confidence and flag conflict. If primary and supporting agree, raise confidence.
- Multiply by the RP cross-checker's `strength`:
  - `will_fructify` × `STRONG_YES` → outcome **YES**, confidence **HIGH**
  - `will_fructify` × `PARTIAL` → outcome **YES**, confidence **MEDIUM**
  - `will_fructify` × `WEAK` → outcome **CONDITIONAL**, confidence **LOW** (matter happens but late/flawed)
  - `partial` × any → outcome **CONDITIONAL**, confidence **LOW**
  - `will_not` × any → outcome **NO**, confidence per RP strength (STRONG_NO → HIGH; else MEDIUM)
  - `will_not_in_current_dasha` × any → outcome **NO IN CURRENT PERIOD**, confidence MEDIUM
- Multiply by the DBA-timing's `classification`:
  - YES + NEAR_TERM → fructification within current SD (give SD window)
  - YES + CURRENT_AD → within current AD (give AD window)
  - YES + NEXT_FAVORABLE_AD → next aligned AD (give that window)
  - YES + DELAYED → wait for next window (state which); if `horizon_exceeded`, advise re-asking later
  - NO × any timing → "matter denied; timing moot" — do not state a window

Render the verdict:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
VERDICT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Question: [restated]
Horary number: [N]

Outcome: [YES / NO / CONDITIONAL / NO IN CURRENT PERIOD]

Confidence: [HIGH / MEDIUM / LOW]
  • CSL of primary house ([primary_house]): [favourable / unfavourable / mixed]
    — [primary cusp's reasoning, one line]
  • Supporting cusps ([list]): [agree / disagree / mixed]
  • Ruling Planets alignment: [STRONG_YES / PARTIAL / WEAK / STRONG_NO]
    — [RP overlap with fruitful pool, one line]
  • Dasha alignment: [NEAR_TERM / CURRENT_AD / NEXT_FAVORABLE_AD / DELAYED]
    — [running DBA layers signifying positive, one line]

Timing window:
  [start date] to [end date]
  During [MD]-[BD]-[AD]-[SD]
  (or: "matter denied; timing moot")

Key supporting factors:
  • [from RP cross-check positive overlaps]
  • [from cusp-analysts' positive_hits]
  • [from DBA-timing rp_overlap_count]

Caveats / what could change the call:
  • [sandhi / gandanta / mrityu_bhaga / combust flags surfaced by sub-analysts]
  • [retrograde considerations]
  • [sub-sub-lord conflicts on primary cusp]
  • [transit verification needed at fructification window (per DBA-timing)]
  • [any manual_review markers]

Recommended action: [specific, actionable, one to two sentences]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## Dispatch Protocol — orchestrator rules

1. **One message, N agents.** All parallel-wave Agent tool calls go in a single message — otherwise they serialize. This applies to Phase 5+6+7 fan-out (N+2 Agent calls in one message).
2. **Model overrides are mandatory.** Pass `model: "opus" | "sonnet"` per the wave tables. Default model is wrong for this skill.
3. **Run Phase 2 and Phase 3 as a SINGLE parallel Bash batch.** Two `Bash` tool calls in one assistant message.
4. **Slice references, don't ship full files.** Each agent prompt embeds only the methodology it needs (already done inside the `agents/*.md` role files). Main thread loads `references/methodology.md` only at Phase 8 synthesis.
5. **Pass the global `planet_index` to every subagent.** KP signification chains cross houses — the CSL of cusp 7 may have a star-lord that occupies house 12 and owns houses 1 and 8. The per-house slice is NOT enough; subagents need the full `planet_index` from `lookup_significators.py` to look up `house_occupied` + `houses_owned` for any planet. This applies to cusp-analyst, rp-cross-checker, and dba-timing.
6. **Strict JSON contracts.** Validate each subagent's output is parseable JSON matching its declared schema. On malformed JSON, retry once; on second failure, mark that unit as `manual_review` and continue.
7. **No sibling-to-sibling data dependencies.** Within Wave 3, no subagent reads another sibling's output. All cross-subagent data flows are: (a) main thread → subagent (dispatch payload), (b) subagent → main thread (return value). The orchestrator gathers and unions; the subagents never message each other.
8. **DBA-timing is stateless of cusp verdict.** Phase 7 must compute the next aligned window unconditional on Phase 5's verdict. Phase 8 multiplies (denial × any window = denied; favorable × window = fructification).
9. **Reuse the chart and RP JSONs.** Both are written to `/tmp/` once; every script and subagent reads from there. Never recompute.
10. **No backfilling.** If a subagent returns `manual_review`, surface that in the final output. Do not paper over it.
11. **Optional cost-split fallback.** For maximum Opus-token savings on likely denials, the orchestrator MAY split Wave 3 into two sub-waves: dispatch ONLY the primary cusp-analyst first; if it returns `will_not` or `will_not_in_current_dasha`, skip the supporting cusp-analysts and dispatch only the rp-cross-checker + dba-timing (still in parallel). On `will_fructify` / `partial`, fan out the full Wave 3. This is a cost lever, not a correctness requirement.

---

## Critical Rules (enforced at synthesis)

1. **CSL is final.** If primary cusp's CSL signifies only the negative set, deliver denial — never override with sentiment, benefic-Jupiter logic, or favorable transits.
2. **Always show RP calculation.** Phase 3.9 must render the full RP breakdown (already deterministic from `compute_ruling_planets.py` output).
3. **Show degrees and lord chains.** Phase 3.9 prints the full chart; Phase 8 quotes each subagent's reasoning verbatim where it backs a claim.
4. **Confidence ≠ certainty.** A HIGH-confidence call still has caveats. State them.
5. **Don't combine charts.** The horary chart stands alone — never mix in natal data.
6. **Question framing matters.** If question is mis-asked, redirect in Phase 1 before computing.
7. **Outer planets (Uranus/Neptune/Pluto)** — display for reference in Phase 3.9 if the chart includes them, but they do not appear in Wave-2 significators or in any subagent analysis. KP is a 9-graha system.
8. **Retrograde substitution applies inside subagents.** Each cusp-analyst applies the retrograde rule locally; the orchestrator does not.
9. **No Parashari mixing.** No aspects, no yogas, no exaltation in KP horary. Signification only.
10. **Manual review markers stay visible.** If any wave returned `manual_review`, the final verdict must say so and explain.

---

## Output Style

- Authoritative, precise, advisory tone.
- Show calculations explicitly — user wants to see the work.
- Tables liberally for cusps, planets, significators.
- Pyramid principle — verdict first in summary, then full reasoning.
- Don't hedge unnecessarily; if the chart says no, say no.
