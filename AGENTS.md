# AGENTS.md - MarvelRivals-Forge runbook

You are pointed at this repository to make Marvel Rivals skin mods. Use the `mrforge` CLI (not on PATH: run
`mrforge.cmd <command>` from the checkout). Read `errors[].fix` before trying anything else.

## Agent contract

- Every command prints one JSON object `{ok, command, version, data, errors[], warnings[], gaps[]}` on stdout
  (compact unless `--pretty`), stderr stays empty. Exit 0 ok, 1 failure, 2 usage, 3 environment (game, tool or
  mapping missing). `--json` is accepted everywhere; `--version` and `--help` exit 0 and never start an action.
- A usage error (exit 2) also carries `error`, `fix` and `next`: the exact command to run next, e.g.
  `mrforge capabilities --help`.
- Trio: `mrforge doctor` (forge health apart from what the PC lacks; installed-skill drift by content hash,
  configured paths that vanished), `mrforge plan "<task>"` (route + exact commands), `python tools/verify.py`.
- Listings are brief by default and stay under 8 KB: `capabilities`, `facts`, `mods list`, `conflicts`, `clean`
  take `--full` for every field and row (a cut listing says `truncated`, `shown`, `total` and the `--full` call).
  `<command> --help` lists one command's options.
- No interactive prompt anywhere. MCP: opt-in stdio bridge `forge_mcp.py` (tools plan, capabilities, doctor, run),
  never auto-started. Conformance: `tests/test_agent_contract.py` and `tests/test_docs.py` run in the gate and CI.

## Cold start (once per machine, again after a game patch)

```
mrforge doctor                 # each check with a fix; exit 1 until every `fail` is fixed
mrforge setup                  # pinned tools into .mrforge/tools (add --from <folder> to adopt existing copies)
mrforge sync                   # mapping (.usmap) for the installed build + AES key
mrforge index                  # vanilla package index for this build (~5 s)
mrforge rebase                 # in each existing project: vanilla for the new build, edits kept
mrforge clean                  # report old caches, leftovers, Unreal cook output; --apply removes them
```

Install: `Install.ps1` once (venv + PATH launcher; `-Skills` copies the agent skill). `pip install .` / `uv tool
install <repo>` also work and keep state in `~/MarvelRivalsForge` (a checkout keeps it in `.mrforge/` and
`projects/`; `MRFORGE_ROOT` overrides both). Run `Install.ps1` from a normal terminal: a shell started by an MSIX app
has its `%LOCALAPPDATA%` writes redirected, so `Install.ps1`/`Uninstall.ps1` stop with exit 3 there.

## The loop

```
mrforge plan "<what the user asked for>"      # route + exact commands
mrforge skin find "<name>"  |  mrforge skin inspect <skinId>
mrforge new "<Mod Name>" --skin <skinId> --kind texture[,material,physics,mesh,sound]
cd <project>
mrforge extract --textures "<glob>" | --materials | --physics | --sounds | --all
mrforge mesh export --lobby && mrforge mesh blend          # mesh kind (--mesh <SK_name>: one mesh; --from-mod: donor)
mrforge tex ... / mat set ... / phys add-chain|set|limits ... / mesh inflate ... (or Blender)
mrforge tex own <texture> / mrforge mat copy-to <skin>    # keep other skins as they are / fit recolours to a new mesh
mrforge sound list "*left*" / mrforge sound replace <event> <audio file>
mrforge tex sheet / mrforge mesh preview --pose 35 --jiggle 15 --focus chest --res 800   # read `measure`, then LOOK
mrforge mesh check && mrforge build && mrforge validate    # fix every fail
mrforge conflicts --mine     # overlaps with installed mods + predicted load-order winner
mrforge package / mrforge deploy (only when the user wants it in game) / mrforge check-load --confirm "<seen>"
```

Iteration rule: after each model change re-run the preview, show the PNG, bake only the approved version. Physics
retune: `build` + `validate` + `deploy` only, no sculpt pass. When `conflicts --mine` names rival physics providers,
test with them moved out of `~mods` before tuning. When the owner says nothing changed in game, stop sculpting:
get a screenshot and isolate mesh vs physics vs conflict. Project Galacta: `mrforge knowledge project-galacta`.

## Sources of truth

| Question | Where |
|---|---|
| What exists in this game build | `mrforge index`, `mrforge skin inspect` |
| Verified facts with tier and source | `mrforge facts [--grep x]` |
| How a route works | `mrforge knowledge <topic>` |
| Tool versions and hashes | `src/mrforge/tools.lock.json` |
| A project's state | `<project>/mrforge.json`, `vanilla.lock.json`, `work/*ops.json`, `dist/receipt.json` |
| Project state, plan, decisions | `STATE.md`, `PLAN.md`, `DECISIONS.md` |

Module map (`src/mrforge/`): cli (parser, JSON contract), home, game, tools, sync, index, catalog, skin, mods
(installed mods, conflicts), project, extract, tex, mat, phys, snd, rebase, build, validate, package, variant,
deploy, checkload, selftest, doctor, clean, knowledge, ue, uat, mesh, uebuild, uepost, fmcp, util; `blender/` and
`unreal/` hold the headless scripts.

## Boundaries

- Read-only: the game folder, everything in `~mods` except `*-mrforge-*` folders (another project's deploy folder
  is a real mod in every conflict scan), mod-manager staging, adopted tool copies. The only game write is
  `mrforge deploy` into its own folder, with a receipt.
- Vanilla always comes from the game containers. Never obfuscate, strip or encrypt a mod.
- Load and gameplay are proven only by someone looking in game; report them as `not_run` until confirmed.
- Never commit game files or anything extracted from them. Tests use synthetic fixtures and tool shims.
- Anything you learn that the next agent should not have to rediscover, about a tool, forge or skill you are not
  here to change (this forge too, during mod work), goes to its owner through the bundle's
  `TOOLS/lesson.py drop <owner>`, never as an edit to its tree. A defect is one case of that, not its scope.

## Developing the forge

- Before working on the forge, read `lesson-inbox/` and take each lesson on its merits: fix what it proves (a
  failing test first), apply what holds, reject the rest with the reason; close each with `TOOLS/lesson.py done`.
- Gate: `python tools/verify.py --quick` while iterating; `python tools/verify.py` before a release (adds wheel
  contents and the reproducible release archive); `--live` adds doctor and the texture/physics/sound selftests
  against the installed game. One JSON report ending in `failures[]`. A bug fix starts with a failing test.
- Version lives in `src/mrforge/__init__.py`; mirrors: `CHANGELOG.md` top entry (`## X.Y.Z - date`), `STATE.md`,
  the skill's `version:` line and heading.
- Release (the one path): `python tools/verify.py`; push; CI and CodeQL green on the exact SHA; check alerts; tag
  `vX.Y.Z` on that SHA; `python tools/build_release.py` (writes `artifacts/`: `MarvelRivals-Forge-X.Y.Z.zip`,
  `SHA256SUMS`, `manifest.json`, `build-receipt.json`; keeps one older zip); `gh release create` with all four;
  download and compare the asset sha256; then on this PC `Install.ps1 -Skills` from a normal terminal and
  `mrforge doctor` (skill copies match source). Never move a published tag or overwrite an asset: fix forward.
- Log: `.mrforge/logs/mrforge.log`, one JSON line per CLI call and per tool run.
