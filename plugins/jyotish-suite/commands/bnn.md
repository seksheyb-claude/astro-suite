---
description: Run a BNN (Brighu Nadi Nadi) reading using natural Karakas and Nadi flow methodology.
argument-hint: [optional notes — life domain, timing question]
---

The user has invoked `/bnn`. Trigger the `bnn-astrology` skill immediately.

Workflow:
1. Read `skills/bnn-astrology/SKILL.md` and follow it exactly.
2. If the user has not yet provided a pre-computed D1 + D9 chart, ask for it (Phase 1).
3. Echo the parsed chart back for verification (Phase 2).
4. Collect and classify the question; pick Karakas (Phase 3).
5. Orchestrate: run `scripts/bnn_factbase.py` for the mechanical factbase, then dispatch parallel Wave 2 subagents (`bnn-d1-analyst`, `bnn-d9-analyst`, `bnn-dasha-analyst`) in a single Task batch (Phase 3.5).
6. Synthesize all agent outputs into a composite reading with confidence verdict (Phase 4).

Any extra context the user passed: $ARGUMENTS
