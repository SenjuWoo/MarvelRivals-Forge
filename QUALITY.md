# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: <version>
Commit: 01768c329b52
Date: 2026-12-08
Assessor: <model and how: e.g. claude-opus-5-5, fresh read of the output, not the builder's memory>
Verdict: <broken | prototype | usable-with-gaps | solid | excellent>
Bar: <the best real work in this category it was measured against, not the owner's other projects>

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | <1-5> | <run:/cmd:/seen:/compare:/file:/user: what showed it> |
| Output quality (look, feel, sound, craft against the bar) | <1-5> | <run:/cmd:/seen:/compare:/file:/user: what showed it> |
| Robustness (errors, edge cases, bad input, other mods/apps) | <1-5> | <run:/cmd:/seen:/compare:/file:/user: what showed it> |
| Code and data health (structure, no dead or copied leftovers) | <1-5> | <run:/cmd:/seen:/compare:/file:/user: what showed it> |
| Install, docs and packaging (a stranger can use it) | <1-5> | <run:/cmd:/seen:/compare:/file:/user: what showed it> |
| Evidence (what was really run or seen, not assumed) | <1-5> | <run:/cmd:/seen:/compare:/file:/user: what showed it> |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- <the worst thing a user would notice first>

## Not checked
- <what nobody ran or looked at, and why>

## Next to raise the score
- <the one change that would move the lowest score up>
