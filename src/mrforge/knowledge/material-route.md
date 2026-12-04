# Material route (tints, glow, roughness, rim colour)

Material instances (`MI_*`) override parameters of a parent material. The forge edits those overrides through
UAssetTool's JSON (to_json / from_json). Verified: all parameters survive the round trip and an edited value reads
back from the packed mod (validate rule V-MAT).

```
mrforge new "Glow Up" --skin 1061303 --kind material
cd projects/glow-up
mrforge extract --materials
mrforge mat list MI_1061303_Body_01
mrforge mat set MI_1061303_Body_01 BaseTint "#ff3366"          # vector: #rrggbb or r,g,b[,a] (HDR > 1 allowed)
mrforge mat set Lobby/MI_1061303_Body_01 Roughness 0.8         # scalar
mrforge mat set MI_1061303_Body_01 NormalIntensity 0.25 --add  # a parameter the instance does not override yet
mrforge build && mrforge validate
```

- A bare name (`MI_x`) edits the in-match and Lobby copies; prefix `Lobby/` or `Materials/` to target one.
- `mat set` changes overrides the instance has; `--add` appends a scalar or vector override first. `mat list` shows
  `params` (overridden) and `addable` (overridden by sibling instances of the same parent).
- Override entry rule (verified on 1032304, build 4159728): `{ParameterInfo {Name, Association GlobalParameter,
  Index -1}, ParameterValue, ExpressionGUID}`. The game matches overrides by name; ExpressionGUID is the parent's
  expression GUID, which the cooked parent does not carry but every instance of that parent repeats (Body, Head and
  Lobby Body share them). `--add` takes type and GUID from a sibling instance; without one it uses a zero GUID (vanilla
  ships zero-GUID entries, e.g. RefractionDepthBias) and the value's shape for the type, after checking the name in
  the parent material's name map (read from the game, cached in `vanilla/parents/`).
- Texture parameters (which texture a slot uses) cannot be changed: edit the texture itself.
- Zero values are stored without a value (unversioned `IsZero` plus a zero mask in the entry header). Setting one
  non-zero drops the entry's captured header so UAssetTool rebuilds it; keeping it writes 4 bytes the reader skips
  and the whole export reads back as raw bytes (MI_1032304_Body RoughnessPower, verified). `mrforge build` reads
  every material back at once and stops with MAT_READBACK_FAILED instead of shipping such an asset; V-MAT names an
  unparsed export instead of crashing.
