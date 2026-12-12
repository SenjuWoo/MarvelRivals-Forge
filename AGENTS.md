# AGENTS.md - MarvelRivals-Forge runbook

You are pointed at this repository to make Marvel Rivals skin mods. Use the `mrforge` CLI; every command prints
one JSON object `{ok, command, version, data, errors[], warnings[], gaps[]}` and exits 0 ok, 1 failure, 2 usage,
3 environment. Read `errors[].fix` before trying anything else.

## Cold start (once per machine, again after a game patch)

```
mrforge doctor                 # what is missing, each check with a fix; exit 1 until every `fail` is fixed
mrforge setup                  # pinned tools into .mrforge/tools (add --from <folder> to adopt existing copies)
mrforge sync                   # mapping (.usmap) for the installed build + AES key
mrforge index                  # vanilla package index for this build (~5 s)
mrforge rebase                 # in each existing project: vanilla for the new build, edits kept
mrforge clean                  # report caches of old builds and leftovers; --apply removes them (keeps the newest 2)
```

Not installed? `mrforge.cmd <command>` runs from the checkout, or run `Install.ps1` once for a PATH launcher. A plain
`pip install .` / `uv tool install <repo>` also works; it keeps tools, caches and projects in `~/MarvelRivalsForge`
(a checkout keeps them in its own `.mrforge/` and `projects/`; `MRFORGE_ROOT` overrides both). Run `Install.ps1`
from a normal terminal: a shell started by an MSIX app (the Claude desktop app's agent shells) has its
`%LOCALAPPDATA%` writes redirected into the app's package folder, so `Install.ps1`/`Uninstall.ps1` stop with exit 3
there (the app's Terminal panel and Start-menu terminals are fine).

## The loop

```
mrforge plan "<what the user asked for>"      # route + exact commands
mrforge skin find "<name>"  |  mrforge skin inspect <skinId>
mrforge new "<Mod Name>" --skin <skinId> --kind texture[,material,physics,mesh,sound]
cd <project>
mrforge extract --textures "<glob>" | --materials | --physics | --sounds | --all
mrforge mesh export --lobby && mrforge mesh blend          # mesh kind
mrforge mesh export --from-mod <mod folder>               # donor body/reference from an installed mod -> work/example
mrforge tex ... / mrforge mat set ... / mrforge phys add-chain|set|limits ... / mrforge mesh inflate ... (or Blender)
mrforge sound list "*left*" / mrforge sound replace <event> <audio file>   # sound kind
mrforge tex sheet / mrforge mesh preview   # LOOK at build/preview/*.png before building
mrforge mesh preview --pose 35 --jiggle 15 --focus chest --res 800   # body/outfit mods: posed close-ups (knowledge quality)
mrforge mesh check                         # mesh kind
mrforge build                              # one container for every edit
mrforge validate             # static/build/package tiers; fix every fail
mrforge conflicts [--mine]   # installed-set package overlaps (--mine: this project against them); resolve before packaging
mrforge package              # zip for a mod manager
mrforge deploy               # only when the user wants it in game
mrforge check-load           # after the user looked in game; --confirm "<what they saw>"
```

Iteration rule: after each model/scene change, re-run the preview (`mesh preview` posed close-ups for body/outfit
work, `tex sheet` for textures), show the PNG, and bake only the approved version — a bake is the last step of an
iteration, never the response to a change request. Run `mrforge conflicts` again at done, not only before packaging.

Project Galacta (optional third-party loader + Skin Swapper/Skin VFX, NexusMods 12806): read
`mrforge knowledge project-galacta` before Galacta-shaped work; `mrforge plan` routes it to the `galacta`
route. Detect it with `mrforge doctor` (`project_galacta`) or `mrforge mods list --packages`. mrforge builds
normal replacers - no command authors a `GAL_ModSkinConfig`/`GAL_ModVFXConfig` yet (UE template or Companion
App Convert/Build; knowledge doc has the rules and the compatibility checklist). Never edit its packages in
`~mods` or ship its assets.

## Sources of truth

| Question | Where |
|---|---|
| What exists in this game build | `mrforge index`, `mrforge skin inspect` (wins over the name table) |
| Skin names | `src/mrforge/knowledge/skins.json` (snapshot; newer skins show id only) |
| Verified facts with tier and source | `mrforge facts [--grep x]` |
| How a route works | `mrforge knowledge <topic>` |
| Tool versions and hashes | `src/mrforge/tools.lock.json` |
| A project's state | `<project>/mrforge.json`, `vanilla.lock.json`, `work/ops.json`, `work/mat_ops.json`, `work/phys_ops.json`, `work/mesh/edits.json`, `work/sounds/sounds.json`, `work/sounds/ops.json`, `dist/receipt.json` |

## Module map (`src/mrforge/`)

cli (parser, JSON contract) - home (forge home, config, log) - game (Steam discovery, build, loader) - tools
(lock, setup, run) - sync (usmap, key) - index (vanilla listing) - catalog (names) - skin (inspect) - mods
(installed mods, conflicts) - project (new, bump) - extract - tex (Pillow ops) - mat (material JSON) - phys (KawaiiPhysics chains in Post_*_Physics JSON) - snd (Wwise banks: events, in-place PCM media) - rebase (move a project to a new game build) - build (every route,
one container) -
validate - package - deploy - checkload - selftest (texture, physics, sound, mesh) - doctor - clean (old caches,
leftovers) - knowledge (facts, routes, plan) - ue (UE 5.3.2
detection) - uat (UAssetTool output parsers) - mesh (export, Blender, inflate, preview, check) - uebuild (UE import +
cook) - fmcp (fmodel-mcp client) - blender/mesh_tool.py, unreal/import_mesh.py (headless scripts).

## Boundaries

- Read-only: the game folder, everything in `~mods` except `*-mrforge-*` folders (another project's deploy folder is a
  real mod in every conflict scan; only the project's own folder is skipped), mod-manager staging, tool copies
  adopted with `--from`. The only game write is `mrforge deploy` into its own folder, with a receipt.
- Vanilla always comes from the game containers (never from installed mods).
- Never obfuscate, strip or encrypt a mod (the game reports those since Season 11).
- Load and gameplay are proven only by someone looking in game; report them as `not_run` until confirmed.
- Never commit game files or anything extracted from them. Tests use synthetic fixtures and tool shims.

## Developing the forge

- Gate: `python tools/verify.py --quick` while iterating (tests in parallel + CLI contract, ~15 s); `python
  tools/verify.py` before a release (adds wheel contents and the reproducible release archive); `--live` adds
  doctor and the texture/physics/sound selftests against the installed game. It prints one JSON report ending in
  `failures[]` (check, file, cause: a failing test names its exception line). `python tests/run_tests.py` runs the suite alone. A bug fix starts with a failing test.
- Read real tool output before coding against it; record what you verified in `knowledge/facts.json` with a tier.
- Version lives in `src/mrforge/__init__.py`; mirrors: `CHANGELOG.md` top entry, `STATE.md`, the skill file.
- Releases: `python tools/verify.py`, push, CI green on the exact SHA, tag, `python tools/build_release.py`, release
  with `artifacts/` (zip, SHA256SUMS, manifest.json, build-receipt.json), verify the published asset hashes.
- Log: `.mrforge/logs/mrforge.log`, one JSON line per CLI call (with its error codes and messages) and per tool run
  (a failed run keeps the tool's last output).

## Agent contract (all forges)

- Every command accepts `--json` (JSON on stdout; errors are one JSON envelope on stdout, stderr stays empty, exit 2 = usage). `--version` exits 0.
- ``mrforge.cmd <cmd>`` — `capabilities` is brief by default (full dump behind its flag); `doctor` and `plan "<task>"` exist on every forge.
- MCP: opt-in MCP bridge `forge_mcp.py`: tools `plan` / `capabilities` / `doctor` / `run`, stdio, never auto-started.
- Conformance: this repo's `test_agent_contract.py` runs in its suite/CI.
