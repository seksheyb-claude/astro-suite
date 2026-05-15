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
| P3 | Baseline compute (Karakas, Swamsha, Arudhas, Argala, Chara Dasha, flags) | **Python sidecar** | none |
| P3' | Render baseline tables from JSON | Main convo | Opus |
| P4 | Question intake + classification | Main convo | Opus |
| P5 | Per-vargas analysis (D1, D9, reverse-Q if binary) | **3× parallel Opus subagents** | Opus |
| P5-COMP | Composite synthesis (priority-ordered) | Main convo | Opus |
| P6 | Dasha timing forecast | Main convo | Opus |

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

The sidecar returns a single JSON object with:

- `chara_karakas` — 7-rank list with planet, sign, degree, D9 sign, degree flags per Karaka
- `close_degree_karakas` — pairs within 1° (shared Karaka qualities)
- `planetary_war` — formal wars (gap <1°, with winner/defeated) and close contentions (gap 2-5°)
- `combust` — planets within Sun's orb in Sun's sign
- `swamsha` — `{ak_planet, computed_from_d1, provided_in_d9, discrepancy, sign}`
- `karakamsha_lagna`
- `arudha_padas` — AL, UL, A2, A3, A6, A7, A10, A11 with full derivation (house lord, stride, exception flag)
- `argala` — for AL and Swamsha: 2nd/4th/11th/5th positions with planets and Virodha comparison; `net` ∈ {effective, obstructed_by_virodha, cancelled_equal, no_argala_position_empty, neutral_both_empty}
- `chara_dasha` — starting rasi, direction, sign-years map, full sequence with dates, antardashas, current Mahadasha + Antardasha
- `planet_flags` — Sandhi / Gandanta / Mrityu Bhaga / Pushkara / Vargottama / Exalted / Debilitated / Own per planet
- `d9_chart` — used if not provided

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

## PHASE 5 — Parallel Analysis Dispatch

After classification, dispatch **2 or 3 subagents in a single message** (multiple Agent tool calls in parallel):

| Agent | Always? | Model | Job |
|-------|---------|-------|-----|
| **B1 — D1 Analysis** | yes | `opus` | Steps A–F on D1 |
| **B2 — D9 Analysis** | yes | `opus` | Steps A–F on D9 |
| **B3 — Reverse-Q Analysis** | only if binary yes/no | `opus` | Steps A–F on flipped question against D1+D9 |

Each subagent prompt MUST contain:

1. The **full baseline JSON** from Phase 3 (verbatim — they do not recompute)
2. **Both** confirmed chart vargas (D1 + D9) — every agent needs both, because Step D (Swamsha) reads D9 occupants and Step F (AK dignity) reads dignity in both vargas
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
2. The baseline JSON is authoritative — do NOT recompute Karakas, Arudhas, Swamsha,
   Argala, or Dasha. Read values from the JSON.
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
- `references/jaimini-drishti.md` — sign aspect tables
- `references/argala.md` — only if Argala on activated signs is needed beyond baseline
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
| 1 | Chara Dasha activation — does current MD/AD activate primary Karaka or Arudha? | baseline JSON + B1/B2 |
| 2 | AK + Swamsha — soul-level permission | B1 step_f + B2 step_d |
| 3 | Primary Arudha strength | B1/B2 step_b |
| 4 | Argala on primary sign | baseline JSON + B1/B2 |
| 5 | Jaimini Drishti on primary Bhava + Arudha | B1/B2 step_a + step_b |
| 6 | D9 Karaka confirmation — soul-contract sanction | B2 |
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

Apply current and upcoming Chara Dasha periods from the baseline JSON:

- Current Mahadasha — what does it activate for the question?
- Current Antardasha — how does it modify?
- Next 2–3 Dasha shifts — improvement or reduction of prospects?
- Most favourable upcoming Rasi period — which Karakas/Arudhas it activates and why

---

## CONDUCT RULES (Main Conversation)

1. Phase 2 confirmation is a hard gate — never skip.
2. Phase 4 question intake is a hard gate — never skip.
3. Phase 3 runs the Python sidecar — do NOT recompute Karakas/Arudhas/Dasha in the LLM.
4. Phase 5 dispatches 2–3 agents in parallel in one message. Do not run them sequentially.
5. Composite synthesis stays in main convo — never delegate.
6. If the user provides an incomplete chart (no Rahu/Ketu, no D9, no birth date):
   - Missing D9 → sidecar computes Navamsa from D1; cross-check flag noted
   - Missing birth date → Chara Dasha sequence returns without dates; baseline still works
   - Missing Rahu/Ketu → Argala/Arudha computations affecting those signs will be silent
7. If sidecar errors, surface the JSON `error` field to the user and ask for the missing data.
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
