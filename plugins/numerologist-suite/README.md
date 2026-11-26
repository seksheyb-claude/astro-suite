# Numerologist Suite

Numerology skills for Claude Code, distributed through the **Astro Suite** marketplace.

| Slash command | Skill                  | Use it for                                                                                  |
| ------------- | ---------------------- | ------------------------------------------------------------------------------------------- |
| `/lo-shu`     | `lo-shu-grid-reading`  | Lo Shu grid from a DOB: Mulank, Bhagyank, missing/repeated numbers, arrows and planes, Kua |

The skill also triggers from natural language ("make my Lo Shu grid", "what are my missing numbers").

All digit arithmetic is done by `skills/lo-shu-grid-reading/scripts/loshu.py` (standard library only, no
dependencies); the model only interprets the result.
