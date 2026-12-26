# Texture route (recolor, decal, logo, skin tone, repaint)

Editor-free and proven end to end: vanilla texture -> PNG -> edit -> inject (pixel format and mip chain kept)
-> pack -> validate by extracting the texture back out of the built mod.

```
mrforge new "Red Suit" --skin 1061303 --kind texture
cd projects/red-suit
mrforge extract --textures "T_1061303_Body_*"
mrforge tex list
mrforge tex hue  T_1061303_Body_01_D --shift 120
mrforge tex tint "T_1061303_Equip_*_D" --color "#c01020" --strength 0.7 --mask mask.png
mrforge tex levels T_1061303_Body_01_D --black 10 --white 235 --gamma 0.9
mrforge tex overlay T_1061303_Body_01_D logo.png --at 512,300
mrforge tex replace T_1061303_Body_01_D my_paint.png
mrforge tex sheet          # open build/preview/sheet.png and look at it
mrforge build && mrforge validate && mrforge package
```

Rules
- Project texture scripts that use numpy/scipy must run under a python that has them. The interactive `python`
  may have them while a background/venv python does not (`ModuleNotFoundError: numpy`). A pipe script that only prints each step's exit code keeps going after such a failure and the
  build still exits 0 with stale textures -- probe `python -c "import numpy"` in the same context the
  script runs in, and treat a texture-step exit=1 as fatal.
- Ops are recorded in `work/ops.json` and replayed from the vanilla PNG on every build, so they never stack.
- Texture names: a texture is keyed by its bare name unless the project has another texture of that name in a
  different folder (1042001 ships `T_1042001_Weapon_D` three times under `Weapons/*/Texture`); those get their path
  under the skin folder as key (`Weapons/SpiderMine/Texture/T_1042001_Weapon_D`). `tex` commands take the key, its
  tail (`SpiderMine/Texture/T_1042001_Weapon_D`) or a glob; a bare name shared by several stops with
  TEXTURE_AMBIGUOUS listing the keys. Existing keys never change on a later extract.
- `_D` = colour. `_N` = normal map: colour ops are refused (they break lighting). `_ORM`, `_S`, `_M` are channel
  packed (occlusion/roughness/metallic, masks): colour ops warn because they mix channels.
- Masks are grayscale PNGs (white = apply, black = keep vanilla), resized to the texture.
- Hand painting: paint a copy and capture it with `tex replace`. Painting `work/textures/*.png` directly after ops
  stops the build with HAND_EDIT_CONFLICT instead of silently losing the paint.
- `tex replace` resizes to the size the game package declares (`tex list`: size) unless `--keep-size`, which keeps
  the image's own size (e.g. 4096 over a 2048 slot: builds, V-TEX warns; other sizes are unverified in game).
- Some packages declare more than they store: T_1032304_Equip_03_N says 2048x2048 but its mip table has 11 entries
  with mip 0 = 1024 (the extractor finds no `.uptnl` for it, while it recovers the 2048 `.uptnl` of the `_D`
  textures), so the extracted PNG is 1024. Every op runs on vanilla scaled to the declared size and ships that size;
  `tex list` notes such textures. Give a 2048 source for real detail.
- Block compression (DXT1/BC5/...) loses a little: round trip RMSE about 0.3% on a 2048 DXT1 body texture.
- A texture under another skin id (e.g. `<hero>001`) changes every skin that uses it, and changing the base skin's own
  textures changes the skins that borrow them. `Characters/Common/Textures/T_Common_*_<hero>` (skin, head, teeth) is shared
  by many skins. `skin inspect` lists what other skins use (`textures_other_skins_use`), V-SHARED names the skins a build
  changes. When the change is meant for all of them, list the package under `allow` in `mrforge.json`.
- `--textures` selects from the skin's own folder. A shared texture comes with `mrforge extract --package <path>`, the path
  `skin inspect` shows (`/Game/...` or `Marvel/Content/...`).
- `tex replace` with a picture from any project's `work/textures` keeps the picture as it was then. Any other source file is
  followed: when it changes, the next build takes it again.
- To keep a change on one skin: `mrforge tex own <texture>`. The texture gets a copy at a path only this mod has
  (`<skin>/Textures/<PakName>/T_<PakName>_...`, listed under `adds`), this skin's material instances import the copy, edits
  made so far move to it, and the shared original goes back to vanilla and stays out of the mod. Edit the copy with every
  `tex` command. After a game patch `rebase` makes it again from the new original. `mat reset` takes the import back;
  `mrforge tex own <the copy>` puts the copy on those materials again, with its edits.
