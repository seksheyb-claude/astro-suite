---
name: kp-natal
description: >
  Trigger this skill immediately and exclusively when the user types "/kp-natal" anywhere in their
  message. This skill performs Krishnamurti Paddhati (KP) natal astrology — life readings and event-
  timing predictions from a pre-computed natal KP chart. The user provides the chart as a markdown
  file (cuspal positions with sign/star/sub/sub-sub lords, planetary positions with full lord chain,
  significators, dasha sequence). The skill echoes back the parsed chart, asks conversationally
  whether the user wants a life reading or event timing (and which area + horizon if event), computes
  current Ruling Planets with full calculation shown, computes Sookshma dasha (4th level) for the
  relevant window, and delivers a structured KP reading with cuspal sub-lord analysis, significators,
  and timing window. Always use this skill — never attempt KP natal work without it. Also trigger
  when user says "KP reading", "KP chart analysis", "read my KP chart", "when will I get married —
  KP", "KP timing for [event]".
---

# KP Natal Astrology Skill — Wave-Orchestrated

## Overview

This skill performs full KP natal readings — both life readings and event-timing predictions — from a pre-computed natal chart. It is a **wave orchestrator**: the main thread runs the conversational flow, while heavy lifting fans out to parallel subagents and deterministic scripts.

Pipeline:
1. Phase 1 — Chart Collection (main thread)
2. Phase 2 — Verification Echo (main thread, awaits user confirmation)
3. Phase 3 — Mode Selection (main thread, awaits user choice)
4. Phase 4A — Life Reading (4 waves, 12 parallel cusp-analysts) **OR**
5. Phase 4B — Event Timing (7 waves with short-circuit gate)

**Reference files — sliced and passed to subagents by role; main thread reads only when synthesizing.**

| File | Used by |
|------|---------|
| `references/methodology.md` | Synthesis only (Phase 4A Wave 3, Phase 4B Wave 6) |
| `references/house-combinations.md` | Embedded in `agents/house-combo-analyst.md` |
| `references/ruling-planets.md` | `compute_ruling_planets.py` already encodes the rules |
| `references/significators-rules.md` | Embedded in `agents/cusp-analyst.md` + `agents/significator-interpreter.md` |

**Computation scripts:**

| File | Purpose |
|------|---------|
| `scripts/chart_to_json.py` | Parse user's markdown chart into normalized JSON |
| `scripts/lookup_significators.py` | Deterministic L1–L4 + degree flags for all houses |
| `scripts/compute_ruling_planets.py` | Compute RP at moment of reading + place |
| `scripts/compute_sookshma.py` | Compute 4th-level Sookshma dasha within current Antara |

**Subagent role prompts (loaded from `agents/` and embedded in Agent tool prompts):**

| File | Model | Wave |
|------|-------|------|
| `agents/cusp-analyst.md` | **opus** | Phase 4A Wave 2 (×12) |
| `agents/house-combo-analyst.md` | sonnet | Phase 4B Wave 1b |
| `agents/significator-interpreter.md` | sonnet | Phase 4B Wave 3 (×N) |
| `agents/transit-checker.md` | sonnet | Phase 4B Wave 5 (×3) |

---

## PHASE 1 — Chart Collection

When `/kp-natal` is triggered, print:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
KP Natal Reading

Please share your natal KP chart. Either:
  • Upload a markdown file with the chart data
  • Or paste it directly

Required data:
  • Birth details (date, time, place, lat/long)
  • Ayanamsa used (e.g. KP New / Krishnamurti)
  • All 12 cuspal positions with: degree, sign-lord, star-lord, sub-lord, sub-sub-lord
  • All 9 planets (Sun through Ketu) + optionally outer planets:
    longitude, sign, star-lord, sub-lord, sub-sub-lord, retrograde flag
  • Significators of houses (optional — can be derived)
  • Vimshottari dasha sequence (MD-BD-AD with start dates)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

Once the user provides the chart:

```bash
python scripts/chart_to_json.py --in <chart.md> > /tmp/kp_chart.json
```

The result is the canonical chart JSON for all downstream waves.

---

## PHASE 2 — Verification Echo

Print the parsed chart back in clean tables:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CHART VERIFICATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Native: [name]
Born: [date] at [time] [tz]
Place: [city] ([lat], [lon])
Ayanamsa: [type] = [value]
Lagna: [sign] [degree]
Moon: [sign] [degree] in [nakshatra]

CUSPAL POSITIONS
| Cusp | Degree | Sign | Star | Sub | SS |
| ...                                       |

PLANETARY POSITIONS
| Planet | Degree | Sign | Star | Sub | SS | Retro |
| ...                                                  |

CURRENT DASHA (as per chart):
[MD] Mahadasha — running [start] to [end]
  [BD] Bhukti — running [start] to [end]
    [AD] Antara — running [start] to [end]

Confirm this matches your records before I proceed?
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

Wait for user confirmation, then proceed to Phase 3.

---

## PHASE 3 — Mode Selection

Print:

```
What kind of reading?

  A. Life reading — comprehensive analysis of all 12 houses
  B. Event timing — specific question about WHEN something will happen
     If B, tell me:
        • What event?
        • Time horizon (next 1 year / 3 years / open-ended)?
```

Wait for choice. Branch to Phase 4A (life reading) or Phase 4B (event timing).

---

## PHASE 4A — Life Reading (4 waves)

### Wave 1 — Deterministic significator pre-compute (no model)

```bash
python scripts/lookup_significators.py --chart /tmp/kp_chart.json > /tmp/kp_significators.json
```

This pre-computes L1–L4, occupants, house_lord, retrograde / sandhi / gandanta / mrityu_bhaga flags for all 12 houses. **No LLM table-lookup work happens after this.**

### Wave 2 — 12 parallel cusp-analysts (Opus 4.7)

Dispatch **all 12 cusp-analysts in a SINGLE message** with 12 parallel `Agent` tool calls. Each gets:

- Role prompt: contents of `agents/cusp-analyst.md`
- Cusp number (1 to 12)
- The full chart JSON (compact) — cusps + planets
- The per-house significator JSON for its cusp (sliced from `/tmp/kp_significators.json` → `houses[N]`)
- **The full `planet_index` from `/tmp/kp_significators.json`** — every planet's `house_occupied`, `houses_owned`, star/sub/sub-sub lords, and degree flags. This is global per-chart data; each cusp-analyst needs it to trace any planet's signification chain (the CSL's star-lord may signify houses anywhere in the chart, not just the cusp under analysis).
- Conventional significance of that house (see significance table below)

Use `subagent_type: "general-purpose"` and `model: "opus"`. Description: `"KP cusp N analyst"`.

**House significance table:**
| Cusp | Significance |
|------|--------------|
| 1 | self, body, vitality, personality |
| 2 | wealth, family, speech, accumulated assets |
| 3 | siblings, courage, short journeys, communication |
| 4 | mother, home, property, vehicles, education |
| 5 | children, intellect, romance, speculation |
| 6 | enemies, disease, debt, service/employment |
| 7 | spouse, partnership, public dealings |
| 8 | longevity, transformation, occult, others' money |
| 9 | dharma, father, fortune, higher learning, long travel |
| 10 | career, status, action, profession |
| 11 | gains, friends, fulfillment of desires, elder siblings |
| 12 | losses, expenses, foreign lands, moksha, isolation |

Each subagent returns the JSON contract from `cusp-analyst.md`. Collect all 12 verdicts.

**JSON validation:** if a subagent returns malformed JSON, re-dispatch ONCE with a "your previous output was invalid JSON, return only the JSON object" prompt. Second failure → mark that cusp as `{"verdict": "manual_review"}` and continue.

### Wave 3 — Synthesis (main thread, Opus 4.7)

Now and only now load `references/methodology.md`. With all 12 verdicts in hand, write the life-themes synthesis:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LIFE READING — SYNTHESIS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

[For each cusp, render the verdict block from its JSON.]

LIFE THEMES — KP SYNTHESIS

Strong areas (CSL → positive combinations):
  • [House X — life theme] — [why, from cusp's reasoning]

Weak / blocked areas (CSL → negative set):
  • [House Y — life theme] — [why]

Mixed / conditional:
  • [House Z] — [conditions for fructification]

Top 3 dominant themes for this lifetime: [...]
Top 3 areas that need conscious work: [...]

Caveats (degree flags surfaced by sub-analysts):
  • [sandhi, gandanta, mrityu_bhaga, retrograde issues]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## PHASE 4B — Event Timing (7 waves with short-circuit gate)

### Wave 1a — Parallel deterministic scripts (no model, sub-second total)

The house-combo-analyst depends on `planet_index` (house_occupied + houses_owned per planet) to trace the primary CSL's signification, so scripts must finish before the agent dispatches. Run all three in a single Bash batch (parallel `&`-job style or sequential — they're each <500ms):

```bash
python scripts/compute_ruling_planets.py --datetime "<now>" --tz "<user-tz>" --lat <lat> --lon <lon> > /tmp/kp_rp.json &
python scripts/compute_sookshma.py --moon_long <birth_moon_lon> --birth_datetime "<birth>" --tz "<tz>" --target_datetime "<now>" --n_md 5 > /tmp/kp_sookshma.json &
python scripts/lookup_significators.py --chart /tmp/kp_chart.json > /tmp/kp_significators.json &
wait
```

### Wave 1b — Dispatch house-combo-analyst (Sonnet 4.6)

After Wave 1a writes `/tmp/kp_significators.json`, dispatch ONE `house-combo-analyst` agent with `model: "sonnet"`. Pass it:

- Role prompt: contents of `agents/house-combo-analyst.md`
- Event description and horizon (from Phase 3)
- The full chart JSON (cusps + planets)
- **The full `planet_index` from `/tmp/kp_significators.json`** — required to trace the primary house's CSL through its star-lord's `house_occupied` and `houses_owned`
- The per-house significator JSON for the candidate primary house (the agent picks the category, but typically it's already obvious which primary house applies)

### Wave 2 — Gate check (main thread, Haiku 4.5)

Quick deterministic-style check via `Agent` with `model: "haiku"`:

> Given this house-combo-analyst output: `<json>`, is `csl_verdict == "denied"`? If yes, return `{"proceed": false, "reason": "<verdict_reason>"}`. If no, return `{"proceed": true}`.

If `proceed: false` → **short-circuit to Wave 6** with denial verdict. Do not run Waves 3–5.

### Wave 3 — Per-house significator interpretation (N parallel, Sonnet)

For each house in the `positive_set` from Wave 1b (typically 3–4), dispatch in a single message a `significator-interpreter` subagent (`model: "sonnet"`) with:

- Role prompt: contents of `agents/significator-interpreter.md`
- House number under analysis
- `positive_set` + `negative_set` from Wave 1b
- Pre-computed L1–L4 + occupants + house_lord for THIS house from Wave 1a
- **The full `planet_index` from `/tmp/kp_significators.json`** — required so the interpreter can resolve each significator's sub-lord signification (the sub-lord's `house_occupied` and `houses_owned` determine fruitful vs barren, and that's global data, not house-local)

Collect the `fruitful` planet lists per house. Combine into a single `fruitful_pool` (union, deduplicated).

### Wave 4 — RP × fruitful cross-check + candidate window selection (main thread, Sonnet)

In the main thread:

1. Read `/tmp/kp_rp.json` for the current RP set.
2. Intersect RP set with `fruitful_pool` → strongest activation candidates.
3. Walk forward through `/tmp/kp_sookshma.json` from today's date. For each DBA-Sookshma:
   - MD lord is in fruitful_pool? (or in star of a fruitful)
   - BD lord same?
   - AD lord same?
   - SD lord same?
   - How many of these are also RP?
4. Rank windows by (number of fruitful layers × number of RP overlaps), pick top 3.

Output: a list of 3 candidate `{md, bd, ad, sd, start, end, fruitful_count, rp_count}` windows.

### Wave 5 — Transit confirmation (3 parallel, Sonnet)

In a single message, dispatch 3 `transit-checker` subagents (`model: "sonnet"`), one per candidate window. Pass each:

- Role prompt: contents of `agents/transit-checker.md`
- Window dates and MD-BD-AD-SD lords
- The `fruitful_pool` from Wave 3
- The chart JSON

If you have not pre-computed transits, set `transit_data_missing: true` in the prompt and let the agent produce best-effort confidence.

### Wave 6 — Final verdict synthesis (main thread, Opus 4.7)

Now load `references/methodology.md` if needed for nuance. Synthesize the verdict:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
VERDICT — [event]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Outcome: [WILL FRUCTIFY / WILL NOT / CONDITIONAL]
Confidence: [HIGH / MEDIUM / LOW]

Primary timing window:
  [MD]-[BD]-[AD]-[SD]
  [start date] to [end date]

Reasoning:
  • CSL of house [N]: [verdict from Wave 1b]
  • Fruitful significators activated: [from Wave 3, list with sub-lord notes]
  • Ruling Planet alignment: [intersection from Wave 4]
  • Dasha alignment: [running periods from Wave 4]
  • Transit triggers: [from Wave 5 — Jupiter/Sun/Moon, trigger days]

Caveats:
  • [collected from all waves — sandhi, gandanta, retrograde, sub-sub conflicts]

Secondary windows (lower confidence):
  • [window 2, window 3 from Wave 5]

Action recommendation:
  [specific, actionable]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

**Short-circuit denial path (from Wave 2):**

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
VERDICT — [event] — DENIED

Outcome: WILL NOT FRUCTIFY in this life (per current chart)
Confidence: HIGH

Reasoning:
  • CSL of house [N] is [planet], signifying houses [<negative-set hits>]
  • CSL does not signify the positive combination for this matter
  • Per KP core rule, the CSL is final

Caveats: [collected from Wave 1]
Action recommendation: focus elsewhere or work with caveat conditions.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## Dispatch Protocol — orchestrator rules

1. **One message, N agents.** All parallel-wave Agent tool calls go in a single message — otherwise they serialize.
2. **Model overrides are mandatory.** Pass `model: "opus" | "sonnet" | "haiku"` per the wave tables. Defaults are wrong.
3. **Slice references, don't ship full files.** Each agent prompt embeds only the methodology it needs (already done inside the `agents/*.md` role files). Main thread loads `references/methodology.md` only at synthesis.
4. **Pass the global `planet_index` to every subagent that traces signification.** KP signification chains cross houses — the CSL of cusp 7 may have a star-lord that occupies house 12 and owns houses 1 and 8. The per-house slice is NOT enough; subagents need the full `planet_index` from `lookup_significators.py` to look up `house_occupied` + `houses_owned` for any planet. This applies to cusp-analyst, house-combo-analyst, and significator-interpreter. (Transit-checker doesn't trace signification; it doesn't need it.)
5. **Strict JSON contracts.** Validate each subagent's output is parseable JSON matching its declared schema. On malformed JSON, retry once; on second failure, mark that unit as `manual_review` and continue.
6. **Short-circuit honored.** Wave 2 in event timing CAN cut Waves 3–5. The orchestrator must check `proceed` before dispatching Wave 3.
7. **Caveat passthrough.** Caveats from every wave must reach the final synthesis — do not silently drop them.
8. **Reuse the chart JSON.** Parse once with `chart_to_json.py`, write to `/tmp/kp_chart.json`, then every script and subagent reads from there.
9. **No backfilling.** If a subagent returns `manual_review`, surface that in the final output. Do not paper over it.
10. **No sibling-to-sibling data dependencies.** Within a parallel wave, no subagent reads another sibling's output. All cross-subagent data flows are: (a) main thread → subagent (dispatch payload), (b) subagent → main thread (return value). The orchestrator gathers and unions; the subagents never message each other.

---

## Critical Rules (enforced at synthesis)

1. **CSL is final.** If CSL signifies only negative set, deliver denial — never override.
2. **Star-lord effect > own effect** in any signification trace.
3. **Retrograde rule:** retrograde planet (except nodes) gives result of its star-lord, not its own.
4. **Sookshma is non-negotiable for event timing.** Antara alone is too coarse.
5. **Show RP calculation.** The RP JSON is verbose by design — render it in the synthesis.
6. **No Parashari mixing.** KP uses signification only; no aspects, no yogas, no exaltation logic.
7. **Outer planets (Uranus/Neptune/Pluto)** — display only, never in core analysis.
8. **Manual review markers stay visible.** If any wave returned `manual_review`, the final verdict must say so and explain.

---

## Output Style

- Authoritative, precise, advisory tone.
- Show calculations explicitly.
- Tables liberally.
- Pyramid principle — verdict first in summary, then full reasoning.
- Don't hedge unnecessarily; if chart says no, say no.
