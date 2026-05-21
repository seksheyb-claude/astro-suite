---
name: bnn-astrology
description: >
  Trigger this skill immediately and exclusively when the user types "/bnn" anywhere in their message.
  This skill accepts a pre-computed Vedic birth chart (D1 + D9), displays it back for verification,
  then performs a deep BNN (Brighu Nadi Nadi) astrological reading using rigorous Nadi methodology —
  natural Karakas, sign fields, flow positions (2nd/12th), trine support (5th/9th), growth positions
  (3rd/11th), opposition (7th), Parashari aspects with degree orbs, degree flags (Mrityu Bhaga,
  Pushkara, Gandanta, Sandhi, Planetary War, combustion), and Vimshottari Dasha timing. Always use
  this skill — never attempt BNN chart work without it. Also trigger when user says "BNN reading",
  "Brighu Nadi", "Nadi reading", or references natural Karaka analysis with chart data already provided.
---

# BNN Nadi Astrology Skill

## Overview
This skill handles the complete BNN reading workflow:
1. Accept chart data from the user (no computation — user provides the chart)
2. Display D1 + D9 in structured format for verification
3. Collect the question and classify it
4. Compute the **factbase** via `scripts/bnn_factbase.py` (aspects, degree flags, dignity, Vargottama, Vimshottari Dasha)
5. Dispatch parallel **Wave 2** subagents (`bnn-d1-analyst`, `bnn-d9-analyst`, `bnn-dasha-analyst`) — one per Karaka × chart
6. Synthesize all agent outputs into a composite reading

**Core BNN principle:** The Sign (Rasi) dictates the field of expression. The Planet dictates the event or actor. Everything is read relative to the natural Karaka planet — not from the Lagna. Lagna is secondary context only.

**Architecture:** Mechanical computation lives in the Python factbase script (zero tokens, deterministic). Interpretive A–F lives in three Sonnet subagents fired in parallel. Composite synthesis stays in this main-thread skill.

**Reference files — load when needed:**
| File | Load When |
|------|-----------|
| `references/methodology.md` | During Phase 3 classification and Phase 4 synthesis |
| `references/karaka-tables.md` | During Phase 3 to pick Karakas; during synthesis |
| `references/degree-flags.md` | Read by the factbase script — main thread does not load it inline |
| `references/aspects.md` | Read by the factbase script — main thread does not load it inline |

---

## PHASE 1 — Chart Collection

When `/bnn` is triggered, ask the user to provide their chart:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Please share your Vedic birth chart data. Include:

D1 (Rashi) Chart:
  • Lagna — sign and degree
  • Each planet — sign, degree, house (retrograde status if known)

D9 (Navamsa) Chart:
  • Lagna sign
  • Each planet — sign and house

Dasha Balance:
  • Current Mahadasha planet and remaining period
    (or date of birth so I can compute it)

Paste from Jagannatha Hora, Astro-Seek, Astro.com (Vedic/Lahiri setting),
or any Vedic software. Any format is fine.

Note: BNN reads from natural Karakas (planets), not Lagna houses.
The more complete your chart data (degrees, retrograde flags), the
deeper and more precise the reading.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

**Accept any format** — tabular, paragraph, software export, or conversational. Parse into internal chart structure.

- If D9 is not provided → ask: *"Do you have your D9 (Navamsa) chart? It enables Vargottama detection and D9-level confirmation. Share it now, or reply 'Skip D9' to proceed with D1 only."* Wait for response.
- If user skips D9 → proceed with D1 only; suppress all D9 analysis; flag once: *"D9 not provided — Vargottama and Navamsa confirmation layer omitted."*
- If Dasha balance is missing but DOB is given → compute Vimshottari Dasha balance from Moon's Nakshatra at birth
- Degrees are critical for BNN — if the user provides only signs without degrees, flag that degree-based analysis (Mrityu Bhaga, Pushkara, aspect orbs, Planetary War) will be unavailable

---

## PHASE 2 — Chart Verification Display

Reformat the provided chart data into the standard display and show it back. User MUST confirm before proceeding.

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
        BNN BIRTH CHART (D1 — Rashi)
        Ayanamsa: Lahiri | Sidereal Zodiac
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

LAGNA: [Sign] [Degree]°[Min]'

D1 PLANET POSITIONS:
┌─────────┬──────────┬────────────┬──────┬──────┬─────────────────────────┐
│ Planet  │ Sign     │ Degree     │ House│  R?  │ Flags                   │
├─────────┼──────────┼────────────┼──────┼──────┼─────────────────────────┤
│ Sun     │          │ XX°XX'XX"  │      │      │                         │
│ Moon    │          │ XX°XX'XX"  │      │      │                         │
│ Mars    │          │ XX°XX'XX"  │      │      │                         │
│ Mercury │          │ XX°XX'XX"  │      │      │                         │
│ Jupiter │          │ XX°XX'XX"  │      │      │                         │
│ Venus   │          │ XX°XX'XX"  │      │      │                         │
│ Saturn  │          │ XX°XX'XX"  │      │  R   │                         │
│ Rahu    │          │ XX°XX'XX"  │      │  R   │                         │
│ Ketu    │          │ XX°XX'XX"  │      │  R   │                         │
└─────────┴──────────┴────────────┴──────┴──────┴─────────────────────────┘

Flags: [Ex]=Exalted [Db]=Debilitated [Own]=Own Sign [Cb]=Combust
       [Gd]=Gandanta [MB]=Mrityu Bhaga [PK]=Pushkara [Sd]=Sandhi
       [Vo]=Vargottama [PW]=Planetary War [CC]=Close Contention

SIGN LAYOUT (for BNN flow mapping):
┌───────┬──────────────┬──────────────────────────────────────┐
│ Sign  │ Field        │ Planets                              │
├───────┼──────────────┼──────────────────────────────────────┤
│ Aries │ Self/init    │                                      │
│ Tau   │ Wealth       │                                      │
│ Gem   │ Comm/sibs    │                                      │
│ Can   │ Home/mother  │                                      │
│ Leo   │ Authority    │                                      │
│ Vir   │ Service/hlth │                                      │
│ Lib   │ Partnerships │                                      │
│ Sco   │ Transform    │                                      │
│ Sag   │ Dharma/fort  │                                      │
│ Cap   │ Career/disc  │                                      │
│ Aqu   │ Gains/ntwrk  │                                      │
│ Pis   │ Liberation   │                                      │
└───────┴──────────────┴──────────────────────────────────────┘

D9 (NAVAMSA):
┌─────────┬──────────────────┬───────┬──────────────┐
│ Planet  │ Sign             │ House │ Notes        │
├─────────┼──────────────────┼───────┼──────────────┤
│ Lagna   │                  │  1st  │              │
│ Sun     │                  │       │              │
│ Moon    │                  │       │              │
│ Mars    │                  │       │              │
│ Mercury │                  │       │              │
│ Jupiter │                  │       │              │
│ Venus   │                  │       │              │
│ Saturn  │                  │       │              │
│ Rahu    │                  │       │              │
│ Ketu    │                  │       │              │
└─────────┴──────────────────┴───────┴──────────────┘

VIMSHOTTARI DASHA:
Mahadasha : [Planet] — [start] to [end]
Antardasha: [Planet] — [start] to [end]
Pratyantar: [Planet] — [start] to [end] (if known)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠ Does this match your chart?
  Reply "Confirmed" — or — tell me what needs correction.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

Note the **Sign Layout table** — this is unique to BNN. Because BNN reads relative to Karakas by sign (not by Lagna house), having all 12 signs mapped with their occupying planets is the primary working reference. Fill it completely.

**Do NOT proceed until the user explicitly confirms.**

---

## PHASE 3 — Question Intake *(Mandatory gate before analysis)*

After confirmation, **ask this before any analysis — do not skip:**

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Chart confirmed. Before I begin the BNN reading, tell me:

1. What do you want to explore?
   → "Will I get a promotion this year?" (yes/no — reverse analysis applied)
   → "Read my career and professional growth"
   → "What does BNN say about my marriage prospects?"
   → "Full reading — all life domains"
   → "What is my current Dasha activating in BNN terms?"
   → "Read Venus as the Karaka for relationships"

2. Is there a specific timeframe?
   (e.g., "next 2 years", "before I turn 35", "right now")

3. Any context I should know? (optional)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

**Do NOT begin analysis until the user answers.**

Internally classify before proceeding:

| Question Type | How to Handle |
|--------------|---------------|
| Yes/No (binary) | Full methodology + reverse question analysis (opposite Karaka) |
| Domain-specific | Identify primary + secondary Karakas from `references/karaka-tables.md` |
| Specific Karaka | Lead with that Karaka through all Steps A–F |
| Dasha question | Lead with Section 4 Dasha analysis, then BNN position of Dasha lord |
| Full reading | Run all major Karakas: Sun, Moon, Jupiter/Venus (per gender), Saturn, Mars |
| Timing ("when will X happen") | Lead with Dasha activation, identify which period activates the Karaka |

State classification in one line before beginning:
> *"Reading this as a [yes/no / domain / full] question. Primary Karaka: [Planet] as [signification]. Secondary Karaka: [Planet]. Applying [reverse analysis / full BNN methodology]."*

---

## PHASE 3.5 — Orchestration *(Mandatory — do not skip)*

After classification, this phase runs the factbase computation and dispatches the Wave 2 interpretive agents. The main thread does NOT execute Steps A–F inline.

### Step 1 — Build chart JSON

Parse the user-confirmed chart into the schema the factbase script expects:

```json
{
  "d1": {
    "lagna": {"sign": "<Sign>", "degree": <float|null>},
    "planets": {
      "Sun":     {"sign": "<Sign>", "longitude_in_sign": <float|null>, "retrograde": <bool>},
      "Moon":    {"sign": "<Sign>", "longitude_in_sign": <float|null>, "retrograde": <bool>},
      "Mars":    {...}, "Mercury": {...}, "Jupiter": {...},
      "Venus":   {...}, "Saturn":  {...}, "Rahu":    {...}, "Ketu": {...}
    }
  },
  "d9": {
    "lagna": {"sign": "<Sign>"},
    "planets": {
      "Sun": {"sign": "<Sign>"},
      ...  // omit longitude_in_sign if user did not provide D9 degrees
    }
  },
  "dob": {"datetime": "<ISO 8601 with tz>", "horizon_years": 50}  // OPTIONAL
}
```

Rules:
- `longitude_in_sign` is the degree within the sign (0–30). Omit or set to `null` when the user gave only a sign.
- Include `dob.datetime` only when the user supplied DOB+time+tz AND did not provide a current Dasha balance. Otherwise omit; pass through `dasha: {...}` if the user gave a current MD/AD instead.
- If D9 was skipped (user said "Skip D9"), omit the `d9` block entirely.

### Step 2 — Build the dispatch list and Karaka set

From the Phase 3 classification, derive the Wave 2 dispatch list:

| Question type | Wave 2 agents to fire | Karaka set |
|---|---|---|
| Specific Karaka | `bnn-d1-analyst(primary)`, `bnn-d9-analyst(primary)`, `bnn-dasha-analyst` | primary |
| Dasha question | `bnn-d1-analyst(primary)`, `bnn-d9-analyst(primary)`, `bnn-dasha-analyst` | primary |
| Single domain | + `bnn-d1-analyst(secondary)`, `bnn-d9-analyst(secondary)` | primary, secondary |
| Yes/No (binary) | `bnn-d1/d9-analyst(primary)` + `bnn-d1/d9-analyst(reverse)` + `bnn-dasha-analyst` | primary, reverse |
| Full reading | 5 Karakas × `{bnn-d1-analyst, bnn-d9-analyst}` + `bnn-dasha-analyst` (11 agents) | Sun, Moon, Jupiter/Venus, Saturn, Mars |

If D9 was skipped, omit all `bnn-d9-analyst` invocations and add the note "D9 not provided — soul-level layer omitted" to the final reading.

The **Karaka set** is the comma-separated list of distinct Karaka planets across the dispatch list. The current Mahadasha/Antardasha lords are added automatically by the script — do not list them yourself.

### Step 3 — Run the factbase script

Invoke via Bash, passing the Karaka set so the script builds dossiers only for the planets in play:

```bash
echo '<the chart JSON from Step 1>' | python3 plugins/jyotish-suite/skills/bnn-astrology/scripts/bnn_factbase.py --karakas '<comma-separated Karaka set>'
```

Capture stdout as `FACTBASE_JSON`. On non-zero exit, halt and surface the stderr message — do NOT proceed (conduct rule 12). The factbase contains, per Karaka, a fully pre-resolved **dossier**: all 8 BNN positions with sign, field, sign lord, occupants (relationship + dignity + flags + retrograde + significations), aspectors (aspect type + relationship + orb + flags), and the empty-flag. Agents interpret this; they never recompute it.

### Step 4 — Dispatch in a SINGLE Task batch

Fire all Wave 2 agents in one assistant message with multiple Task tool calls in parallel. Each call carries:

- `KARAKA: <PlanetName>` (or `PRIMARY_KARAKA` + `SECONDARY_KARAKA` for the dasha analyst)
- `QUESTION_CONTEXT: <user question + Karaka role + timeframe>`
- `FACTBASE_JSON: <stdout from the script>`

Each agent reads its dossier from `FACTBASE_JSON` and returns a Markdown block matching its schema (see `agents/bnn-d1-analyst.md`, `agents/bnn-d9-analyst.md`, `agents/bnn-dasha-analyst.md`).

---

## PHASE 4 — Composite Synthesis

Once all Wave 2 agents return, synthesize in this exact order using `references/methodology.md` Section 5 priority table:

1. **Read every agent block.** Note each `KARAKA_DIGNITY`, `KARAKA_FLAGS`, `D9_VERDICT`, `VARGOTTAMA`, `MD_RELATIONSHIP_TO_PRIMARY`, `NEXT_FAVORABLE_MD_LORD`.
2. **Apply the 10-level priority sort** (methodology.md Section 5, Step 5):
   1. Dasha activation (from `bnn-dasha-analyst`)
   2. Primary Karaka's sign, dignity, flags in D1
   3. Aspects received by Karaka's sign — tight friendly/enemy
   4. Conjunctions in Karaka's sign
   5. 2nd and 12th flow
   6. 5th and 9th trine
   7. D9 confirmation — Vargottama, soul-level
   8. 3rd and 11th growth
   9. 7th opposition
   10. Mutual aspects within 3°
3. **D1↔D9 contradiction check.** For each Karaka analyzed: if `D9_VERDICT: contradicts` → state the practical meaning of the divergence. If `confirms` → weight heavily. If `partial` → note it.
4. **Reverse Karaka comparison (Y/N only).** Compare primary-Karaka strength vs. reverse-Karaka strength. Net direction calibrates confidence.
5. **Confidence verdict.** Emit `Strong`, `Moderate`, or `Unclear` based on convergence across D1, D9, trine, Dasha, and aspect quality.
6. **Deliver the reading to the user.** Structured, formal, BNN terminology. Cite which agent's block supports each claim. End with the confidence line and (where applicable) the `NEXT_FAVORABLE_MD_LORD` window.

---

## CONDUCT RULES

1. **Never skip Phase 2 verification** — always confirm chart before analysis
2. **Never skip Phase 3 question intake** — classify the question and state the Karaka before analyzing
3. **Never read from Lagna in BNN steps** — all positions (2nd, 12th, 5th, 9th, etc.) are counted from the Karaka's sign, not from Lagna; if Lagna-based analysis is mentioned, label it "Supplementary (Parashari)" and keep it after BNN analysis
4. **Always load `references/aspects.md`** before computing aspects — never guess aspect rules or omit the empty-sign aspect check
5. **Always load `references/degree-flags.md`** before checking Mrityu Bhaga, Pushkara, combustion — never guess degree values
6. **Degrees are required for full analysis** — if degrees are missing, flag explicitly which steps are unavailable (aspect orbs, Planetary War, Mrityu Bhaga, Pushkara)
7. **D9 gate** — if D9 not provided, suppress all D9 steps; flag once; never conflate D1 and D9
8. **State the Karaka before every step** — BNN is Karaka-relative; always make clear which planet is the reference point
9. **Apply degree flags to every planet encountered** — Karaka, conjuncts, flow positions, trine positions, growth positions, opposition, aspecting planets — none are exempt
10. **Tone** — analytical, structured, formal; use BNN terminology (Karaka, flow position, trine support, sign field, Naisargika significator); define terms on first use; no fatalism, no sensationalism
11. **Cross-check recommendation** — Jagannatha Hora (free, Lahiri ayanamsha) or Astro-Seek Vedic for chart verification
12. **Never recompute factbase facts in the main thread** — aspects, degree flags, dignity, Vargottama, and Vimshottari Dasha come from `scripts/bnn_factbase.py`. The script is the canonical implementation. If the script fails or its output looks wrong, halt and surface the error — do NOT fall back to inline LLM computation of these facts
13. **Wave 2 fanout discipline** — always dispatch Wave 2 agents in a SINGLE assistant message with multiple parallel Task calls. Never run them serially. Never run the A–F methodology inline in the main thread
