# Loading and anti-cheat

- The game loads `~mods` only with the ASI loader (`Binaries/Win64/dsound.dll`) and the UTOC signature bypass
  plugin (`plugins/*.asi`). `mrforge doctor` and `mrforge game` report both; the forge never installs them.
- Since Season 11 the anti-cheat reports encrypted, obfuscated and stripped mods (retoc-rivals-cli 3.11.1
  changelog). The forge only writes plain containers, and `doctor` lists installed mods with those flags.
- Load order: among mods replacing the same package the container with the higher `_<n>_P` number wins
  (`_99999999_P`, eight nines, beats the usual seven), and with equal numbers the path that sorts earlier, ignoring
  case (`AAA-x` beats `ZZZ-x`). Measured from the order Project Galacta 1.7.1 prints in `Galacta.log` for 263 mods;
  without Galacta it is not measured. The forge deploys to `000-mrforge-<id>` for that reason; `validate`
  (V-CONFLICT) and `conflicts --mine` name the other mod and the predicted winner.
- After a game patch: `mrforge sync`, `mrforge index`, `mrforge rebase` in each project, then rebuild and deploy.
  V-STALE fails for mods built for an older build, and `doctor`, `deploy` and `check-load` warn when a deployed forge
  mod was built for another one.
- Why an old build can crash the game: cooked properties carry no names, only their position in the class layout that
  the mapping (.usmap) describes. A patch that adds a property to a class shifts every later one, so a blueprint or
  data asset edited from the old bytes reads the wrong fields (seen: 4228930 -> 4265000 added one property to two
  classes, and ten edited blueprints crashed with "Trying to resize TSizedHeapAllocator"). Comparing the two mappings
  names the changed classes. Textures, materials and meshes were byte-identical over that patch (345 of 345).
  V-SCHEMA compares the bytes such packages were edited from with the installed game's.
- Proof of loading: deploy, open the hero in the lobby with the skin equipped, then
  `mrforge check-load --confirm "<what you saw>"` (records the load tier in the project).
  `check-load` also scans the newest game log and Galacta.log for known failure signatures.
