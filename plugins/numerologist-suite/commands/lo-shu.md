---
description: Build and interpret a Lo Shu grid (Vedic numerology grid) from a date of birth.
argument-hint: [optional — DOB DD-MM-YYYY, gender for Kua, method vedic|working|both]
---

The user has invoked `/lo-shu`. Trigger the `lo-shu-grid-reading` skill immediately.

Workflow:
1. Read `skills/lo-shu-grid-reading/SKILL.md` and follow it exactly.
2. Ask only for the details the user has not already given (date of birth, and the choice items the skill lists).
3. Compute with `scripts/loshu.py` — never add up digits by hand.
4. Interpret using `references/interpretation.md`, in the skill's synthesis order.

Any extra context the user passed: $ARGUMENTS
