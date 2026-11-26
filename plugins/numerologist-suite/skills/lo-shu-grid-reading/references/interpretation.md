# Lo Shu interpretation reference

Read this after running `scripts/loshu.py`. Everything here is a symbolic
framework from Indian and Chinese-Western numerology traditions. Use it to
describe tendencies and themes, never fixed outcomes.

## Contents
1. Digit meanings (1-9)
2. Reading counts: missing, single, repeated
3. Lines: arrows and planes
4. Mulank and Bhagyank (driver and conductor)
5. Kua number
6. Synthesis order
7. Where traditions disagree

## 1. Digit meanings

| # | Planet (Vedic) | Core theme | Missing: tendency | Repeated (3+): tendency |
|---|---|---|---|---|
| 1 | Sun | Identity, self-expression, initiative | Hesitates to assert self; needs to practise speaking up | Strong ego, dominant, can talk over others |
| 2 | Moon | Sensitivity, intuition, cooperation | Reads others' moods less naturally | Over-sensitive, mood-swings |
| 3 | Jupiter | Imagination, learning, advice-giving | Ideas stay unexpressed; less structured creative thinking | Overthinks, preachy, scattered |
| 4 | Rahu | Structure, discipline, hard work | Weaker systems and routines | Rigid, over-cautious, stubborn |
| 5 | Mercury | Balance, communication, adaptability (the centre) | Lacks an inner anchor; feels pulled in many directions | Restless, impulsive, risk-taking |
| 6 | Venus | Care, home, comfort, aesthetics, relationships | Domestic and relationship nurturing takes conscious effort | Over-giving, possessive, indulgent |
| 7 | Ketu | Reflection, analysis, spiritual curiosity | Less drawn to introspection; learns through doing | Withdrawn, aloof, over-analytical |
| 8 | Saturn | Responsibility, ambition, money and time discipline | Lessons around money, patience and long-term commitment | Heavy sense of duty, workaholic |
| 9 | Mars | Courage, energy, drive, humanitarian streak | Conviction and stamina need deliberate support | Intense, quick to anger, impatient |

## 2. Reading counts

- **Single (1x):** the quality is present and balanced.
- **Double (2x):** emphasised, usually a strength.
- **Triple or more:** the quality dominates and tips into its shadow side (see table).
- **Missing:** not a defect. It marks a quality that develops through effort or
  experience. Frame it as "where you will do deliberate work".
- **Central 5:** missing 5 matters more than most other gaps, since it is the
  anchor of every line through the centre (4 of the 8 lines). Say so when it
  applies. Many 5s read as high restlessness.
- Count the total digits. A grid with many digits stacked in a few cells is
  concentrated; one with most cells filled is balanced.

## 3. Lines

A line is **complete** when all three of its digits are present, and **empty**
when none are. Partial lines carry no named arrow: describe them through the
digits they do hold. Empty and complete lines are the notable findings.

### Vedic / Pythagorean layout (3-6-9 / 2-5-8 / 1-4-7)

| Line | Complete | Empty |
|---|---|---|
| 3-6-9 (row) | Intellect: sharp memory, mental agility | Memory slips, scattered recall; benefits from notes and systems |
| 2-5-8 (row) | Emotional balance: steady, perceptive | Over-sensitivity, feelings run high |
| 1-4-7 (row) | Practicality: grounded, gets things done | Impractical, struggles to ground ideas |
| 1-2-3 (col) | Planning: thinks ahead, strategic | Confusion, lacks foresight; benefits from written plans |
| 4-5-6 (col) | Willpower: persistent, resilient | Frustration, drive fades under pressure |
| 7-8-9 (col) | Activity: energetic, acts quickly | Passivity, hesitates to act |
| 1-5-9 (diag) | Determination: pursues goals through setbacks | Resignation, gives up goals too early |
| 3-5-7 (diag) | Spirituality: intuitive, reflective | Skepticism, needs proof before trust |

### Classical Lo Shu layout (4-9-2 / 3-5-7 / 8-1-6)

Rows: 4-9-2 mental plane, 3-5-7 emotional plane, 8-1-6 practical plane.
Columns: 4-3-8 thought plane, 9-5-1 will plane, 2-7-6 action plane.
Diagonals: 4-5-6 and 2-5-8. Sources disagree on diagonal names, so describe them
by the digits they contain (for example "4-5-6 combines discipline, balance and
care").

Interpret a complete plane as that faculty being well supported and an empty
plane as that faculty needing conscious cultivation. Which plane is strongest
(count the digits per row, column) is a useful summary: heavy practical row =
action-oriented; heavy mental row = head-led.

The classical layout and the Vedic layout use the same digit meanings but
different line groupings. Use one layout per reading and say which.

## 4. Mulank and Bhagyank

- **Mulank (driver):** birth day reduced to one digit. How you act day to day,
  your visible personality. Also the number others tend to meet first.
- **Bhagyank (conductor):** all DOB digits summed and reduced. The direction
  life tends to push you, your "path" theme.
- Same number: amplified, a very consistent personality with less internal
  contrast. Different numbers: a gap between how you act and where life steers
  you; describe the pairing as a tension or complement, using both digit themes.
- If the compound (for example 30 before reduction to 3) is meaningful, mention
  it in one line. Do not stack multiple compound-number claims.
- Both numbers are added to the grid in the Vedic method, which is why a Mulank
  or Bhagyank digit can show up with a higher count.

## 5. Kua number

Feng Shui personal number from birth year and gender. Gives an East group
(1, 3, 4, 9) or West group (2, 6, 7, 8) and four favourable directions:

| Kua | Group | Favourable directions |
|---|---|---|
| 1 | East | SE, E, S, N |
| 2 | West | NE, W, NW, SW |
| 3 | East | S, N, SE, E |
| 4 | East | N, S, E, SE |
| 6 | West | W, NE, SW, NW |
| 7 | West | NW, SW, NE, W |
| 8 | West | SW, NW, W, NE |
| 9 | East | E, SE, N, S |

Applied to desk, bed and door orientation. Keep to one short paragraph; it is a
separate system from the grid. Mention any `note` the script returns about the
4-5 February boundary. Needs gender: if the user did not give it, skip Kua
rather than guessing.

## 6. Synthesis order

1. Headline: the one or two features that stand out most (an empty line, a
   tripled digit, a missing 5).
2. Grid shape: concentrated or balanced.
3. Strengths: complete lines, strong repeats.
4. Growth areas: empty lines, missing digits (framed as development areas).
5. Driver x conductor.
6. Optional: Kua, practical habits.

Prefer 3 to 5 sharp observations over a digit-by-digit recital. Tie observations
to the user's chosen focus area when they gave one.

## 7. Where traditions disagree

- Whether Mulank and Bhagyank are added to the grid (Indian: yes) or four
  working numbers are (Chinese-Western method). The script supports both.
- Names of the diagonals in the classical layout.
- Master numbers: Indian practice reduces to 1-9. This skill does too.
- Remedies (colours, gemstones, mantras) vary widely by lineage. Offer behavioural
  habits first. If remedies are requested, present them as traditional practice
  and never advise buying anything expensive on the basis of a number.
