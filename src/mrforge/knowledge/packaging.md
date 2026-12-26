# Packaging and deploy

- `mrforge build` stages only changed packages under `build/stage/<PakName>/Marvel/Content/...` and runs
  `retoc-rivals-cli pack <stage> --output dist` -> `dist/<PakName>_9999999_P.{pak,utoc,ucas}` (Oodle,
  flags `Compressed | Indexed`). `dist/receipt.json` records inputs, tool versions and hashes, build and usmap.
- Never `--obfuscate`, `--strip` or encryption: since Season 11 the game reports such mods.
- `mrforge validate` rules: V-NAME, V-BUILD, V-FLAGS, V-PATHS, V-LEAK, V-STALE, V-RECEIPT, V-INPUTS, V-TEX, V-MAT,
  V-SCHEMA, V-NAMES, V-SHARED, V-CONFLICT. V-BUILD fails when the last build stopped after it started staging (`dist/build-state.json` says
  `failed` or `running`: `dist/` still holds the older build); `package`, `deploy` and `variant` then stop with
  BUILD_INCOMPLETE until a build succeeds. When the files are complete but the build's own mesh read-back failed, it
  is marked `rejected` and they stop with BUILD_REJECTED; `--accept-failed "<why>"` on `package`, `variant` and
  `deploy` takes it anyway; `deploy` keeps the reason in its receipt. V-INPUTS fails when a file the build used (edited PNG, .blend,
  replacement audio) changed since.
  Tiers: static / build / package are proven by the forge; load / gameplay only by looking in game.
- `mrforge package` -> `dist/<PakName>-<version>.zip` (the triple in a `<PakName>/` folder, plus README.txt when the
  manifest has a description). Zip assembly is byte-identical for the same built triple (same triple in, same zip
  out). A rebuild is NOT covered by that: the UE cook feeding `mrforge build` can produce different container bytes
  at the same size between runs of identical inputs (`retoc pack` of an unchanged stage reproduced identical
  containers in testing). Verify a shipped zip by hash-comparing its entries against `dist/` -- and, after deploy,
  against the deployed files -- never against a fresh rebuild.
- `mrforge variant --option <name>=<folder>` (repeatable; `--default <folder>` defaults to the project's built
  triple) -> `dist/<PakName>-<version>-variant.zip`: the default triple at the root `<PakName>/` (drop-in) plus each
  option's triple in `<PakName>/options/<name>/` (swap-in). One mod folder, two looks, default unchanged. Build each
  variant's triple first (one env-driven source), then merge; zip assembly over the same triple folders is
  byte-identical on rerun. The result's `files` gives the sha256 of every triple entry, for the hash comparison
  above. An explicit `--default` whose files differ from the triple currently in `dist/` warns: a `--default`
  folder captured before a blend/ops rebuild otherwise ships the previous version as the new default while
  `validate` (which inspects `dist/` only) passes. Recapture `--default` from the intended default.
- Building a variant by omitting one asset (e.g. the UJP-compatible triple, see physics-route): `mrforge build`
  cooks whatever blends are in `work/mesh/` at build time, so rebuild (or restore) the intended variant's meshes
  FIRST -- a build right after a mesh-variant build silently ships that variant's look in the omission triple.
  Prove it from `dist/receipt.json`: its `inputs` blend hashes must be the intended blends'. Also rebuild the
  default triple last: `mrforge deploy` copies `dist/`, so leaving an option triple there deploys the option
  as if it were the default.
- `mrforge deploy` copies the triple to `~mods/000-mrforge-<id>/` (sorts before mod-manager folders, and the earlier
  one wins: `mrforge knowledge loading-and-anticheat`; `--prefix` changes it) and writes a
  receipt in `.mrforge/receipts/`. `mrforge undeploy` removes only receipt-listed files whose hash still matches.
  Both refuse while the game runs. No other folder in `~mods` is touched.
- Run `mrforge conflicts` before packaging and again at done: it scans the whole installed set for packages
  provided by more than one mod (`--mine` pits the project against the installed mods: every package its last build
staged plus what its lock and mesh export name now). Another forge project's deploy folder counts like any mod;
only the project's own `*-mrforge-<id>` folder is skipped. Legacy `.pak` mods list no packages and are named in a
warning (their sound-bank overlaps are in `validate`). Without it,
  duplicates accumulate unnoticed -- the same mod installed twice under different folders (a mod-manager copy plus
  *-mrforge-<id>), or a leftover test deploy colliding with a real mod. `validate`'s V-CONFLICT covers only the
  mod being built.
- If the deployed folder disappears between deploy and check-load while a mod manager is running, suspect an
  external purge before the forge (observed once with Vortex active; cause unconfirmed -- the forge deletes under
  `~mods` only in `undeploy`, and only receipt-listed files whose hash still matches). `mrforge deploy --status`
  then reports `intact: false`; redeploy and hash-compare the deployed files against `dist/`.
- Names ending in `_<number>` (own scripts that edit a blueprint or a soft path with `uassettool from_json`): the game
  stores `SK_1042_1042001` as the name `SK_1042` plus a number, and does not find an asset whose name was written as
  one whole string (seen: the in-match body missing while the lobby one, whose name ends in `_Lobby`, showed). Add
  the part before the last `_<digits>` to `NameMap`, never the whole name (digits without a leading zero, below
  2147483647); the tool then writes both parts, and `to_json` reads the wrong form back as if it were right. When
  renaming a package by bytes, rename that shorter entry too. `mat set --add` and the physics commands do this;
  V-NAMES fails a mod whose blueprints or data assets carry such a whole name.
- Version bumps: `mrforge bump [major|minor|patch] --note "..."` updates `mrforge.json` and `CHANGELOG.md`.
