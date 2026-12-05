# Packaging and deploy

- `mrforge build` stages only changed packages under `build/stage/<PakName>/Marvel/Content/...` and runs
  `retoc-rivals-cli pack <stage> --output dist` -> `dist/<PakName>_9999999_P.{pak,utoc,ucas}` (Oodle,
  flags `Compressed | Indexed`). `dist/receipt.json` records inputs, tool versions and hashes, build and usmap.
- Never `--obfuscate`, `--strip` or encryption: since Season 11 the game reports such mods.
- `mrforge validate` rules: V-NAME, V-FLAGS, V-PATHS, V-LEAK, V-STALE, V-RECEIPT, V-TEX, V-MAT, V-CONFLICT.
  Tiers: static / build / package are proven by the forge; load / gameplay only by looking in game.
- `mrforge package` -> `dist/<PakName>-<version>.zip` (the triple in a `<PakName>/` folder, plus README.txt when the
  manifest has a description). Deterministic: the same build gives identical bytes. Import it with a mod manager.
- `mrforge variant --option <name>=<folder>` (repeatable; `--default <folder>` defaults to the project's built
  triple) -> `dist/<PakName>-<version>-variant.zip`: the default triple at the root `<PakName>/` (drop-in) plus each
  option's triple in `<PakName>/options/<name>/` (swap-in). One mod folder, two looks, default unchanged. Build each
  variant's triple first (one env-driven source), then merge; deterministic and byte-identical on rerun.
- Building a variant by omitting one asset (e.g. the UJP-compatible triple, see physics-route): `mrforge build`
  cooks whatever blends are in `work/mesh/` at build time, so rebuild (or restore) the intended variant's meshes
  FIRST -- a build right after a mesh-variant build silently ships that variant's look in the omission triple.
  Prove it from `dist/receipt.json`: its `inputs` blend hashes must be the intended blends'. Also rebuild the
  default triple last: `mrforge deploy` copies `dist/`, so leaving an option triple there deploys the option
  as if it were the default.
- `mrforge deploy` copies the triple to `~mods/ZZZ-mrforge-<id>/` (sorts after mod-manager folders) and writes a
  receipt in `.mrforge/receipts/`. `mrforge undeploy` removes only receipt-listed files whose hash still matches.
  Both refuse while the game runs. No other folder in `~mods` is touched.
- Version bumps: `mrforge bump [major|minor|patch] --note "..."` updates `mrforge.json` and `CHANGELOG.md`.
