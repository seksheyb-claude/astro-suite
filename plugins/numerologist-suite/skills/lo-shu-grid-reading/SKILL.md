---
name: lo-shu-grid-reading
description: Build and interpret a Lo Shu grid (Lo Shu square, Vedic numerology grid, Pythagorean birth chart with arrows) from a date of birth. Asks the user for the details it needs first, then computes the grid, Mulank, Bhagyank, missing and repeated numbers, arrows and planes, and optionally the Feng Shui Kua number, and writes a structured reading. Use this whenever the user mentions Lo Shu, loshu, Lo Shu grid, numerology grid, missing numbers, arrows of Pythagoras, Mulank, Bhagyank, driver and conductor number, or asks for a numerology reading from a birth date, even if they do not say "grid".
---

# Lo Shu grid reading

Produces a grid and a reading from a date of birth. The numbers are computed by a
script so nothing is added up by hand; the judgment goes into interpretation.

## Step 1: Ask for what you need

Ask before computing. A wrong date format or an unstated tradition changes the
whole grid, so guessing costs more than one question. If the user already gave
some details in their message, only ask for the rest. If they say "just go",
use the defaults below and state them at the top of the reading.

Collect in a single message (use AskUserQuestion for the choice items when
available, plain text otherwise):

| Detail | Needed for | Default if skipped |
|---|---|---|
| **Date of birth** (day, month, year; confirm DD-MM vs MM-DD if ambiguous) | Everything | None. Required. |
| **Gender** (male / female / prefer not to say) | Kua number only | Skip Kua |
| **Grid layout**: Vedic 3-6-9 layout (has the well-known "arrows") or classical Lo Shu 4-9-2 layout | Which lines are named | Vedic |
| **Digit method**: Indian (DOB digits + Mulank + Bhagyank) or classical working numbers | Which digits fill the grid | Indian (vedic) |
| **Focus** (general, career, relationships, personal growth, or a specific question) | What the reading emphasises | General |
| **Depth**: quick summary or full reading | Length | Quick, with an offer to go deeper |

Keep the question list short. Do not ask for birth time or place; the grid does
not use them. Do not ask for a name unless the user wants name numerology, which
is out of scope here (offer Chaldean or Pythagorean name analysis separately).

## Step 2: Compute

Run the calculator. Do not do the digit arithmetic yourself.

```bash
python "${CLAUDE_PLUGIN_ROOT}/skills/lo-shu-grid-reading/scripts/loshu.py" \
  --dob DD-MM-YYYY --gender m|f|none --method vedic|working|both --layout vedic|loshu
```

It returns JSON: digit counts, present, missing and repeated digits, a text
grid, every line with status (`complete`, `empty`, `partial`), Mulank, Bhagyank,
and Kua if gender was given. If the user wants to compare methods, run
`--method both`. If the script errors on the date, ask the user to re-enter it.

If `${CLAUDE_PLUGIN_ROOT}` is unset, locate the script relative to this skill's folder.

## Step 3: Interpret

Read `references/interpretation.md` for digit meanings, arrows and planes, the
driver and conductor guide, and the synthesis order. Follow its order, and pick
the few findings that matter rather than reciting all nine digits.

Interpret as tendencies and development areas, in plain language. A missing
digit is "where you build deliberately", not a flaw. Do not make claims about
health, lifespan, marriage outcomes, money outcomes or any prediction of events.
If the user asks for these, say numerology cannot support that and offer the
reflective reading instead.

## Step 4: Present

Lead with the answer, then the support. For a quick reading:

1. **Headline** (one or two sentences): what stands out most.
2. **The grid** in a code block (copy `grid_text` from the script), with the
   layout and method stated in one line.
3. **Your numbers**: Mulank, Bhagyank (and Kua if computed) in a compact table
   with the planet and one-line meaning.
4. **What the grid says**: strengths (complete lines, strong repeats), then
   growth areas (empty lines, missing digits), each in a sentence or two.
5. **Driver x conductor** in two or three sentences.
6. **Try this**: two or three behavioural habits that address the growth areas.
7. **Honest note** (one line): this is a symbolic framework from tradition and
   traditions differ on details such as diagonal names, so treat it as a lens
   for reflection, not a measurement.
8. Offer the next step: a fuller reading, a second person's grid for comparison,
   or Kua directions.

For a full reading, expand each section but keep paragraphs short. On mobile,
long tables read poorly, so keep tables to three columns or fewer.

If the visualizer is available and the user wants a picture, draw the grid as a
3x3 of sharp-cornered cells (no rounded corners), digits repeated by count,
missing cells left blank. Otherwise the code-block grid is enough.

## Edge cases

- **Ambiguous date** (for example 04-05-1990): ask which is the day.
- **Born 1-4 February**: Kua uses the previous year. The script handles this and
  returns a note. Mention it. For 4-5 February, flag that the exact boundary time
  is needed.
- **Born 2000 or later**: Kua uses the different formula; the script handles it.
- **Two people**: run the script for each, interpret each grid, then compare
  overlapping and complementary digits and each person's empty lines.
- **User disagrees with a layout or line name**: traditions vary. Switch layout or
  method with the script instead of defending one.
- **Remedy requests** (gems, mantras, colours): lead with behavioural habits, then
  present traditional remedies as tradition, and discourage costly purchases.
