---
name: jaimini-astrology
description: >
  Trigger this skill immediately and exclusively when the user types "/jaimini-astrology" anywhere
  in their message. This skill accepts a pre-computed Vedic birth chart (D1 + D9), displays it for
  verification, computes the Jaimini baseline (Chara Karakas, Arudha Padas, Swamsha, Argala, Chara
  Dasha) via a deterministic Python sidecar, then dispatches parallel analysis agents (D1, D9,
  optional reverse-Q) before composing a final reading in the main conversation. Always use this
  skill — never attempt Jaimini chart work without it. Also trigger when user says "read my chart
  in Jaimini", "do a Jaimini reading", "Chara Dasha analysis", "Arudha Pada reading", or references
  Karakamsha, Swamsha, or Chara Karaka analysis with chart data already provided.
---

# Jaimini Astrology Skill — Orchestrator

## Architecture

| Phase | What | Where | Model |
|-------|------|-------|-------|
| P1 | Chart collection (parse user input → internal JSON) | Main convo | Opus |
| P2 | Chart verification display + `Confirmed` gate | Main convo | Opus |
| P3 | Baseline compute + full per-varga analysis matrix (Karakas, Swamsha, Arudhas with all 8 Argala blocks, Chara Dasha, flags, aspect matrix per varga, per-Karaka facts, Karakamsha houses, AK dignity score) | **Python sidecar `baseline.py`** | none |
| P3' | Render baseline tables from JSON | Main convo | Opus |
| P4 | Question intake + classification | Main convo | Opus |
| P4.5 | Dasha activation analysis for primary Karaka + primary Arudha (current MD/AD + upcoming periods scored) | **Python sidecar `activation.py`** | none |
| P5 | Per-vargas analysis (D1, D9, reverse-Q if binary) — agents read matrices, emit signatures | **3× parallel Opus subagents** | Opus |
| P5-COMP | Composite synthesis (priority-ordered) | Main convo | Opus |
| P6 | Dasha timing forecast — reads activation JSON directly | Main convo | Opus |

**Reference files** — loaded only by the subagent that needs each one:

| File | Loaded by |
|------|-----------|
| `references/methodology.md` | B1, B2, B3 (Phase 5 agents) |
| `references/jaimini-drishti.md` | B1, B2, B3 |
| `references/argala.md` | B1, B2, B3 (when analysing Argala on activated signs) |
| `references/degree-flags.md` | B1, B2, B3 (when degree flags surface in the JSON) |
| `references/computation.md` | Reference only — Python sidecar already implements it |

Main conversation should NOT load reference files. Subagents load them on entry.

---

## PHASE 1 — Chart Collection

When `/jaimini-astrology` is triggered, ask for chart data:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Please share your Vedic birth chart data. Include:

D1 (Rashi) Chart:
  • Lagna — sign and degree
  • Each planet — sign, degree (retrograde status if known)

D9 (Navamsa) Chart (optional — I can compute if you skip):
  • Lagna sign
  • Each planet — sign

Birth date (for Chara Dasha dating):
  • YYYY-MM-DD

Paste from Jagannatha Hora, Astro-Seek, Astro.com (Vedic/Lahiri setting),
or any Vedic software. Any format is fine.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

Parse free-form input into this internal JSON shape:

```json
{
  "birth_date": "YYYY-MM-DD",
  "d1": {
    "lagna": {"sign": "<Sign>", "degree": <decimal 0-30>},
    "planets": {
      "Sun": {"sign": "<Sign>", "degree": <decimal>, "retrograde": false},
      "Moon": {...}, "Mars": {...}, "Mercury": {...}, "Jupiter": {...},
      "Venus": {...}, "Saturn": {...}, "Rahu": {...}, "Ketu": {...}
    }
  },
  "d9": {
    "lagna": {"sign": "<Sign>"},
    "planets": {"Sun": {"sign": "<Sign>"}, ...}
  }
}
```

`d9` is optional. If absent, the sidecar computes Navamsa from D1 degrees.
Degree accepts decimal (e.g., `12.5`) or DMS (`"12°30'"`). Convert all to decimal degree-within-sign before serialising.

---

## PHASE 2 — Chart Verification Display

Reformat into the standard display. User MUST confirm before proceeding.

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
        JAIMINI BIRTH CHART (D1 — Rashi)
        Ayanamsa: Lahiri | Houses: Whole Sign
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

LAGNA: [Sign] [Degree]°[Min]'

D1 PLANET POSITIONS:
| Planet  | Sign | Degree | House | R? |
|---------|------|--------|-------|----|
| Sun     |      |        |       |    |
| Moon    |      |        |       |    |
| Mars    |      |        |       |    |
| Mercury |      |        |       |    |
| Jupiter |      |        |       |    |
| Venus   |      |        |       |    |
| Saturn  |      |        |       |    |
| Rahu    |      |        |       |    |
| Ketu    |      |        |       |    |

D9 (NAVAMSA): [show if provided; otherwise note "will be computed"]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠ Does this match your chart?
  Reply "Confirmed" — or — tell me what needs correction.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

**Do NOT proceed to P3 until the user explicitly confirms.** This is a hard gate.

---

## PHASE 3 — Baseline Compute (Python Sidecar)

Once confirmed, write the chart JSON to a temp file and invoke the sidecar:

```bash
python3 plugins/jyotish-suite/skills/jaimini-astrology/scripts/baseline.py < /tmp/jaimini_chart.json
```

The sidecar returns a single JSON object with both **display-layer baseline** fields and **analysis matrices** that Phase 5 subagents read directly (so they spend zero tokens on chart geometry):

**Display-layer (used to render the baseline table in P3'):**

- `chara_karakas` — 7-rank list with planet, sign, degree, D9 sign, degree flags per Karaka
- `close_degree_karakas` — pairs within 1° (shared Karaka qualities)
- `planetary_war` — formal wars (gap <1°, with winner/defeated) and close contentions (gap 2-5°)
- `combust` — planets within Sun's orb in Sun's sign
- `swamsha` — `{ak_planet, computed_from_d1, provided_in_d9, discrepancy, sign}`
- `karakamsha_lagna`
- `arudha_padas` — AL, UL, A2, A3, A6, A7, A10, A11 with full derivation (house lord, stride, exception flag)
- `argala` — for AL and Swamsha (legacy convenience): 2nd/4th/11th/5th with planets and Virodha; `net` ∈ {effective, obstructed_by_virodha, cancelled_equal, no_argala_position_empty, neutral_both_empty}
- `chara_dasha` — starting rasi, direction, sign-years map, full sequence with dates, antardashas, current Mahadasha + Antardasha
- `planet_flags` — Sandhi / Gandanta / Mrityu Bhaga / Pushkara / Vargottama / Exalted / Debilitated / Own per planet
- `d1_chart`, `d9_chart` — both vargas, the latter computed if not provided

**Analysis matrices (consumed by P5 subagents and P6 main convo — agents must NOT recompute these):**

- `d1_analysis` and `d9_analysis` (parallel structure):
  - `aspect_matrix` — for each of the 12 signs: `{sign_type, occupants, occupant_karakas, aspects_to, aspected_by, mutual_with}`
  - `per_karaka` — for each of the 7 Karakas: `{karaka, planet, sign, sign_type, house_from_lagna, dignity (exalted|debilitated|own|friend|neutral|enemy), cooccupants with dominant flag, aspects_to, aspected_by, mutual_with, third_from_karaka (effort), sixth_from_karaka (obstacles)}`
  - `per_arudha` — for **all 8 Arudhas**: `{sign, planets_in_this_varga, occupant_karakas, aspects_to, aspected_by, aspecting_signs_with_planets+quality+karakas_present, argala (full 4-position block, D1 only)}`
  - `karakamsha_houses` — `{karakamsha_lagna, planets_in_karakamsha, notable_houses_from_karakamsha [houses 1/2/5/7/9/10 with sign+planets+karakas], aspecting_signs with contains_AK/contains_AmK flags}`
- `d9_analysis.swamsha_facts` — `{swamsha_sign, planets_in_swamsha_d9, aspecting_signs, ak_d9_sign, ak_aspects_swamsha_d9}`
- `ak_dignity` — algorithmic AK net-strength block: `{ak_d1_sign, ak_d1_dignity, ak_d9_sign, ak_d9_dignity, ak_planetary_war_defeated, ak_degree_flags, weak_signal_count, strong_signal_count, algorithmic_net_strength: weak|moderate|strong}` (LLM may refine but baseline is rule-based)

**Subagents read fields like `baseline.d1_analysis.per_karaka[i].mutual_with` directly — they never re-derive Jaimini Drishti, cooccupants, dignity, or Argala from raw chart data.**

**Render the baseline display from this JSON** (do not recompute anything):

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
        JAIMINI BASELINE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CHARA KARAKAS (Sapta — 7-planet):
| Karaka | Abbr | Planet | Sign / Degree | D9 | Flags |
| Atmakaraka     | AK  | ... | ... | ... | Ex / Db / Vo / MB / PN / PB / Sd / Gd |
| Amatyakaraka   | AmK | ... |
| Bhratrukaraka  | BK  | ... |
| Matrukaraka    | MK  | ... |
| Putrakaraka    | PK  | ... |
| Gnatikaraka    | GK  | ... |
| Darakaraka     | DK  | ... |

Close-degree pairs: [list from close_degree_karakas — note shared quality]
Planetary War / contention: [list from planetary_war — state winner + Karaka impact]
Combust planets: [list from combust]

SWAMSHA: [swamsha.sign] (AK [ak_planet] in D9)
  [if discrepancy: ⚠ provided D9 = X, computed = Y — flag for user]
KARAKAMSHA LAGNA (in D1): [karakamsha_lagna]

ARUDHA PADAS:
| Arudha | Sign | Notes (planets in sign, house-lord placement) |
| AL  | ... | self-image |
| UL  | ... | marriage |
| A2  | ... | wealth image |
| A3  | ... | efforts image |
| A6  | ... | enemies image |
| A7  | ... | partnership image |
| A10 | ... | career image |
| A11 | ... | gains image |

ARGALA ON AL ([sign]):
  2nd [sign] [planets]  vs 12th [sign] [planets] → [net]
  4th [sign] [planets]  vs 10th [sign] [planets] → [net]
  11th [sign] [planets] vs 3rd  [sign] [planets] → [net]
  5th [sign] [planets]  vs 9th  [sign] [planets] → [net, secondary]

ARGALA ON SWAMSHA ([sign]): [same structure]

CHARA DASHA:
  Lagna type: [movable/fixed/dual]  Direction: [zodiacal/anti-zodiacal]
  Current Mahadasha: [Rasi] — [start] to [end]
  Current Antardasha: [Rasi] — [start] to [end]
  Next 3 shifts:
    [Rasi] begins [date]
    [Rasi] begins [date]
    [Rasi] begins [date]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

Keep the full JSON in scratchpad — Phase 5 subagents need it verbatim.

---

## PHASE 4 — Question Intake *(Mandatory gate)*

After baseline display, ask:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Baseline established. Before the reading, tell me:

1. What do you want to explore?
   → "Will I change careers this year?" (yes/no — reverse analysis applied)
   → "Read my career and social status through Jaimini"
   → "What does my Swamsha say about my dharma?"
   → "Full reading — all life domains"
   → "What is my current Chara Dasha activating?"
   → "Tell me about marriage through Upapada Lagna"

2. Is there a specific timeframe?
   (e.g., "next 2 years", "before I turn 35", "right now")

3. Any context I should know? (optional)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

**Do NOT begin analysis until the user answers.**

Classify the question into one row:

| Type | Primary Karaka | Primary Arudha | Reverse Q? |
|------|----------------|----------------|------------|
| Career | AmK | A10 | only if binary |
| Marriage/Spouse | DK | UL, A7 | only if binary |
| Finance | AK | AL, A2, A11 | only if binary |
| Children | PK | A5 (compute on-demand) | only if binary |
| Health | GK | A6 | only if binary |
| Mother | MK | A4 | only if binary |
| Siblings | BK | A3 | only if binary |
| Spirituality / Dharma | AK | Swamsha + Karakamsha | only if binary |
| Social Status | — | AL | only if binary |
| Full reading | all | all | no |
| Dasha-specific | per Dasha Rasi contents | per Dasha Rasi | no |

State classification in one line:
> *"Reading this as a [type] question. Primary Karaka: [X]. Primary Arudha: [Y]. [Reverse analysis on / off]."*

---

## PHASE 4.5 — Dasha Activation Sidecar (Python)

Once the question is classified, pipe the baseline JSON + classification into `activation.py`:

```bash
python3 plugins/jyotish-suite/skills/jaimini-astrology/scripts/activation.py < /tmp/jaimini_activation_input.json
```

Input shape:

```json
{
  "baseline": <full output of baseline.py>,
  "primary_karaka": "AmK",
  "primary_arudha": "A10",
  "today": "YYYY-MM-DD",        // optional; defaults to system date
  "upcoming_periods": 4          // optional; how many future MDs to score
}
```

Output: deterministic activation scoring for current Mahadasha + current Antardasha + upcoming N Mahadashas + remaining Antardashas of the current MD:

- For each period: `{rasi, planets_in_rasi, contains_primary_karaka_planet, is_primary_karaka_sign, aspects_primary_karaka_sign, is_primary_arudha_sign, aspects_primary_arudha_sign, argala (full 4-position block on the Dasha Rasi), activation_score (0-5)}`
- `most_favourable_upcoming_md` — highest-scoring future Mahadasha
- `most_favourable_upcoming_ad` — highest-scoring near-term Antardasha (often more actionable than the MD pick)

**Hold this JSON in scratchpad. P5 subagents and P6 timing forecast both read from it. Do NOT re-derive Dasha activation in the LLM.**

---

## PHASE 5 — Parallel Analysis Dispatch

After classification, dispatch **2 or 3 subagents in a single message** (multiple Agent tool calls in parallel):

| Agent | Always? | Model | Job |
|-------|---------|-------|-----|
| **B1 — D1 Analysis** | yes | `opus` | Steps A–F on D1 |
| **B2 — D9 Analysis** | yes | `opus` | Steps A–F on D9 |
| **B3 — Reverse-Q Analysis** | only if binary yes/no | `opus` | Steps A–F on flipped question against D1+D9 |

Each subagent prompt MUST contain:

1. The **full baseline JSON** from Phase 3 (verbatim — already contains both vargas, both analysis matrices, AK dignity block, all 8 Arudhas with Argala, Karakamsha houses, etc.)
2. The **activation JSON** from Phase 4.5 (verbatim — Dasha activation per period, with `most_favourable_upcoming_md` and `most_favourable_upcoming_ad`)
3. The **question** + classification (primary Karaka + Arudha)
4. The **primary varga lens** for this agent (`D1` for B1, `D9` for B2, `D1+D9-reversed` for B3)
5. For B3 only: the **reversed question text** (generated by the main agent — e.g. "Will I get married this year?" → "Will I NOT get married this year?")
6. The **conduct contract** (below)
7. The **output schema** (below)

**Agents do NOT receive each other's outputs. There are no inter-agent dependencies.** All comparison and synthesis (including yes-vs-no signature weighing for binary questions) happens in the composite step in the main conversation, which has all subagent outputs in hand.

### Subagent Conduct Contract (paste into every Phase 5 prompt)

```
CONDUCT RULES — apply throughout:
1. Jaimini Drishti ONLY — sign aspects, no orbs. Never apply Parashari degree-based
   aspects (Jupiter's 5/9, Mars's 4/8, Saturn's 3/10) inside any analysis step.
2. The baseline JSON and activation JSON are AUTHORITATIVE. Do NOT recompute:
   - Karaka rankings, Arudhas, Swamsha, Karakamsha — in baseline.chara_karakas,
     baseline.arudha_padas, baseline.swamsha, baseline.karakamsha_lagna
   - Jaimini Drishti aspects — in baseline.{d1,d9}_analysis.aspect_matrix and
     per_karaka[*].aspects_to / aspected_by / mutual_with
   - Per-Karaka sign, sign_type, house_from_lagna, dignity, cooccupants, 3rd/6th
     from Karaka — all in baseline.{d1,d9}_analysis.per_karaka
   - Argala on any of the 8 Arudhas — in baseline.d1_analysis.per_arudha[X].argala
   - Karakamsha houses 1/2/5/7/9/10 — in baseline.{d1,d9}_analysis.karakamsha_houses
   - Swamsha occupants and AK-aspects-Swamsha — in baseline.d9_analysis.swamsha_facts
   - AK D1/D9 dignity + algorithmic net strength — in baseline.ak_dignity
   - Dasha activation per period — in activation.mahadasha_activation /
     antardasha_activation / most_favourable_*
   Your job is INTERPRETATION on top of these precomputed structures.
3. Read Bhava AND Arudha both — note divergence when they conflict.
4. Cite degrees when making claims about Karaka strength / flags.
5. Apply degree flags from `planet_flags` (Pushkara, Mrityu Bhaga, Gandanta, Sandhi,
   Vargottama, dignity). Combine per the priority table in `references/degree-flags.md`.
6. Planetary War: if a question-relevant Karaka is the defeated planet, state explicitly
   that those Karaka themes are suppressed regardless of sign dignity.
7. Tone: analytical, structured, formal. Define Jaimini terms on first use. No fatalism.
8. Return ONLY the structured output schema below — no prose preamble, no narrative
   conclusion. The main conversation does composite synthesis.

LOAD on entry:
- `references/methodology.md` — full Steps A–F framework
- `references/jaimini-drishti.md` — sign aspect tables (cross-check the matrix only)
- `references/argala.md` — only for interpreting quality of pre-computed Argala net effects
- `references/degree-flags.md` — only if planet_flags require interpretation
```

### Subagent Output Schemas

Schemas differ slightly: B1 and B2 each produce one varga's signature block; B3 produces both vargas' signature blocks for the reversed question. No agent computes inter-agent comparisons — the main agent does that in composite.

#### Shared signature block (used by B1, B2, and inside B3's nested blocks)

```yaml
signature_block:
  varga: D1 | D9
  primary_lens: <verbatim of agent's job>
  step_a_karaka_placement:
    - karaka: <abbr>
      sign: <sign in this varga>
      sign_type: movable | fixed | dual
      house_from_lagna: <int>
      aspects_to_signs: [<sign>, ...]       # Jaimini Drishti outgoing
      aspected_by_signs: [<sign>, ...]      # Jaimini Drishti incoming
      mutual_aspect_pairs: [<sign>, ...]
      cooccupants_in_sign: [{planet, karaka_role, dominant: bool}]
      dignity: exalted|debilitated|own|friend|enemy|neutral
      degree_flags: [<tag>, ...]            # from baseline planet_flags
      signature: <one-line interpretation>

  step_b_arudha_analysis:
    - arudha: <abbr>
      sign: <sign>                          # from baseline (Arudhas are D1-derived)
      planets_in_arudha_this_varga: [<planet>]   # planets in the Arudha sign within this agent's varga
      aspecting_signs_with_planets: [{sign, planets, quality}]
      argala_net: {2nd: effective|obstructed|cancelled|empty, 4th: ..., 11th: ..., 5th: ...}
      signature: <one-line>

  step_c_ul_analysis:   # marriage only — else null
    ul_sign: <sign>                         # from baseline
    ul_lord_placement: {house, sign}
    planets_in_2nd_from_ul: [<planet>]
    planets_in_7th_from_ul: [<planet>]
    dk_aspect_on_ul: yes|no
    dk_d9_sign: <sign>                      # from baseline
    signature: <one-line>

  step_d_swamsha_analysis:   # career/dharma — else null
    swamsha_sign: <sign>                    # from baseline
    planets_in_swamsha_d9: [<planet>]       # always D9 lookup — Swamsha is inherently a D9 concept
    aspecting_signs_with_planets: [{sign, planets}]
    ak_aspects_swamsha: yes|no
    signature: <one-line>

  step_e_karakamsha:   # career/dharma — else null
    karakamsha_lagna: <sign>                # from baseline
    planets_in_karakamsha_this_varga: [<planet>]
    notable_houses_from_karakamsha:
      - house: <int>                        # 1, 2, 5, 7, 9, 10
        sign: <sign>
        planets: [<planet>]
    aspecting_signs: [{sign, planets, contains_AK: bool, contains_AmK: bool}]
    signature: <one-line>

  step_f_ak_dignity:
    ak_d1_dignity: exalted|debilitated|own|friend|enemy|neutral
    ak_d9_dignity: exalted|debilitated|own|friend|enemy|neutral
    ak_planetary_war: yes|no
    ak_degree_flags: [<tag>, ...]
    net_strength: strong|moderate|weak
    signature: <one-line>
```

#### B1 output

```yaml
agent: B1
varga: D1
question: <verbatim original question>
primary_karaka: <abbr>
primary_arudha: <abbr>
signatures: <signature_block — primary_lens = D1>
```

#### B2 output

```yaml
agent: B2
varga: D9
question: <verbatim original question>
primary_karaka: <abbr>
primary_arudha: <abbr>
signatures: <signature_block — primary_lens = D9>
```

#### B3 output (binary questions only)

```yaml
agent: B3
varga: D1+D9-reversed
original_question: <verbatim>
reversed_question: <flipped question text, provided by main agent>
primary_karaka: <abbr>
primary_arudha: <abbr>
d1_reversed_signatures: <signature_block — primary_lens = D1, applied to reversed question>
d9_reversed_signatures: <signature_block — primary_lens = D9, applied to reversed question>
```

**B3 does NOT compute the original-vs-reversed comparison.** That is done in composite synthesis (main convo), which has B1, B2, and B3 all available.

### Dispatching (the actual orchestration)

In one message, fire all required agents in parallel:

- For non-binary questions: 2 agents (B1, B2)
- For binary yes/no: 3 agents (B1, B2, B3)

Each agent receives a self-contained prompt. Collect all outputs before proceeding.

---

## PHASE 5 — Composite Synthesis *(main conversation, Opus)*

Once all subagents return, synthesise in the main convo. Apply the priority order:

| Priority | Factor | Source |
|----------|--------|--------|
| 1 | Chara Dasha activation — does current MD/AD activate primary Karaka or Arudha? | **activation JSON** (`mahadasha_activation`, `antardasha_activation`) + B1/B2 interpretation |
| 2 | AK + Swamsha — soul-level permission | **baseline.ak_dignity** + B1 step_f + B2 step_d |
| 3 | Primary Arudha strength | **baseline.d1_analysis.per_arudha[primary]** + B1/B2 step_b |
| 4 | Argala on primary sign | **baseline.d1_analysis.per_arudha[primary].argala** + B1/B2 |
| 5 | Jaimini Drishti on primary Bhava + Arudha | **baseline.{d1,d9}_analysis.aspect_matrix** + B1/B2 step_a + step_b |
| 6 | D9 Karaka confirmation — soul-contract sanction | **baseline.d9_analysis.per_karaka** + B2 |
| 7 | Bhava vs Arudha divergence — real vs perceived | both |

Compose the reading with:

- **Bhava-level promise** (actual/real)
- **Arudha-level promise** (perceived/material)
- **Alignment or divergence** and practical meaning
- **Degree caveats** (Planetary War, Mrityu Bhaga, Gandanta, Pushkara — relevant to question Karakas only)
- **Confidence: Strong / Moderate / Unclear** with explicit reason

**Binary yes/no questions — original-vs-reversed signature comparison (composite step only):**

When B3 is in the bundle, this comparison happens here in the main convo, not in any subagent:

1. Count supporting signatures across B1 + B2 (original question framing). Weight by priority order above.
2. Count supporting signatures across B3.d1_reversed_signatures + B3.d9_reversed_signatures (reversed question framing).
3. Compare:
   - Original signatures clearly stronger → **Yes** verdict
   - Reversed signatures clearly stronger → **No** verdict
   - Within ~20% of each other → **Unclear** — surface the tension explicitly
4. Cite specific signatures driving the verdict — never produce a yes/no without naming the 2–3 most weighted factors.

---

## PHASE 6 — Dasha Timing Forecast *(main convo, Opus)*

Read directly from the **activation JSON** (Phase 4.5 output). Do NOT recompute activation flags.

For the final timing block:

- **Current Mahadasha** — quote `mahadasha_activation[0]` (label `current_mahadasha`): score, which of the 5 flags fired, and the Argala status on that Rasi. Interpret what it activates for the question.
- **Current Antardasha** — quote `antardasha_activation[0]` (label `current_antardasha`): same fields. Interpret modification.
- **Next 2–3 Dasha shifts** — quote `mahadasha_activation[1..3]` (upcoming MDs): score trend + flag profile.
- **Most favourable upcoming Mahadasha** — `most_favourable_upcoming_md`. State date and which Karaka/Arudha it activates.
- **Most favourable near-term Antardasha** — `most_favourable_upcoming_ad`. **This is often the more actionable forecast** — it identifies the next strong activation window within the current MD, typically months to a few years away.

Note: a high MD score that is decades away is structurally significant but not practically actionable for most user questions. Always pair the MD pick with the AD pick.

---

## CONDUCT RULES (Main Conversation)

1. Phase 2 confirmation is a hard gate — never skip.
2. Phase 4 question intake is a hard gate — never skip.
3. Phase 3 runs `baseline.py` and Phase 4.5 runs `activation.py`. Do NOT recompute anything those scripts emit (Karakas, Arudhas, Argala on any of the 8 Arudhas, Dasha sequence, AD/MD activation, Jaimini Drishti, dignity, Karakamsha houses, AK net-strength score).
4. Phase 5 dispatches 2–3 agents in parallel in one message. Do not run them sequentially.
5. Composite synthesis stays in main convo — never delegate.
6. If the user provides an incomplete chart (no Rahu/Ketu, no D9, no birth date):
   - Missing D9 → sidecar computes Navamsa from D1; cross-check flag noted
   - Missing birth date → Chara Dasha sequence returns without dates; activation script returns scored sequence in birth-order (no current MD/AD); main convo states timing is uncalibrated
   - Missing Rahu/Ketu → Argala/Arudha computations affecting those signs will be silent
7. If a sidecar errors (exit 2), surface the JSON `error` field to the user and ask for the missing data.
8. Tone: analytical, structured, formal Jaimini terminology throughout. Define terms on first use. No fatalism, no sensationalism.
9. Cross-check recommendation — Jagannatha Hora (free, supports Jaimini Chara Dasha).

---

## Reference Files

Only Phase 5 subagents load these. Main convo references them by name only.

| File | When |
|------|------|
| `references/methodology.md` | B1, B2, B3 entry — Steps A–F framework |
| `references/jaimini-drishti.md` | B1, B2, B3 entry — sign aspect tables |
| `references/argala.md` | B1, B2, B3 — when analysing Argala on signs beyond AL/Swamsha |
| `references/degree-flags.md` | B1, B2, B3 — when planet_flags surface (combine per priority table) |
| `references/computation.md` | Reference only — the Python sidecar is the source of truth |
