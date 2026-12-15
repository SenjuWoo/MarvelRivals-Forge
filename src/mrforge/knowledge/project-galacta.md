# Project Galacta (loader, Skin Swapper, Skin VFX)

Project Galacta (NexusMods 12806, by Saturno) is a third-party modding system other mods plug into: a runtime
mod loader plus an in-game skin/mesh swapper and a Skin VFX panel, with a companion desktop app. It is **not**
a skin mod and this forge does not ship, patch or depend on it. It is documented here because requests name it:
"make this work with Galacta", "add it to the skin swapper", "give her a VFX aura". `mrforge plan` routes those
here. Layers, kept apart:

- **Mod Loader** - mounts mod containers at runtime after login; no game files on disk change. Toggle key
  default **F7** (rebindable). It deliberately blocks encrypted mods and mods that fail the game's integrity
  check. The SIG bypass is required to load any of this (doctor checks the loader stack).
- **Skin Swapper** - in-game overlay (wheel key default **P**, hold to open the Galacta wheel; rebind, or move
  the game's default voice-chat bind off P, in Settings - Others - Project Galacta). Tabs: Skins, Morphs
  (sliders for the swapped mesh's shape keys), Materials (show/hide slots), Accessory (move the equipped
  accessory to another skeleton point), Settings. Choices are saved per hero/costume and are only visible to
  the player.
- **Skin VFX** - Niagara effects attached to bones while a skin is worn, toggled per effect in the VFX panel,
  only for the equipped skin. Effects start once any Galacta menu has been opened in the level.
- **Skeleton Relay** - shows other players' custom-skeleton mods playing abilities/emotes on your screen.
  Off by default (Settings - Others - Project Galacta).
- **Companion App** - separate desktop download (.NET 8 desktop runtime), not part of the mod container.
  Scans installed mods, validates Skin Configs, and writes the manifest (`skins.txt`) the Skin Swapper
  reads. Plain replacer mods need no app at all.

## What is installed (re-check, do not trust this paragraph)

The container inspected when this doc was written (2026-12-06) was **v1.5.0**: `!ProjectGalacta_9999999_P`
(103 packages, flags Compressed + Indexed) deployed in the mods folder by a mod manager. Upstream may be
newer. Re-check live instead of quoting this: `mrforge mods list --grep galacta --packages` (the row named
`!ProjectGalacta_9999999_P`), `mrforge doctor` (the `project_galacta` check), `mrforge conflicts`.

Its 103 packages are 100 of its own under `Marvel/Content/Marvel/ProjectGalacta/` (blueprints
`GAL_ModLoader`, `GAL_MeshSwapper`, `GAL_VFXSkinner`, `GAL_SaveGame`, `GAL_Logger`, relay blueprints, struct
assets below, UI widgets/textures/audio) plus 3 vanilla overrides:

- `Marvel/Content/Marvel/Data/DataTable/UI/Setting/SettingPageLayout/SettingPageLayoutTable.uasset`
- `Marvel/Content/Marvel/UI/Blueprints/Login/WBP_Login_Panel_Warn.uasset`
- `Marvel/Content/Marvel/UI/Blueprints/Login/WBP_UIDPanel.uasset`

Any other mod overriding one of those three packages conflicts with Galacta; `mrforge conflicts` names it.
Never edit Galacta's own packages in the mods folder, and never ship its assets inside an mrforge mod.
`mrforge check-load` already scans `Galacta.log` next to the game log for mount failures.

## Data structures (read from the v1.5.0 container)

Field types are from the assets named; user-defined struct fields carry engine pin suffixes in the name map.

| Asset | Fields |
|---|---|
| `Blueprints/S_MeshEntry` (UserDefinedStruct) | `SkinName` (Str), `Author` (Str), `MeshRef` (Object, SkeletalMesh) |
| `Blueprints/S_VFXEntry` (UserDefinedStruct) | `EntryName` (Str), `System` (Object), `Bone` (Name), `Form` (Int), `Location` (Vector), `Rotation` (Rotator), `Scale` (Vector), `bLoop` (Bool) |
| `Blueprints/S_MorphValue` | `MorphName` (Name), `Value` (Double) |
| `Blueprints/S_MorphSet` | `Values` (Array of S_MorphValue) |
| `Blueprints/GAL_ModVFXConfig` (PrimaryDataAsset) | `Author`, `Version` (Int, default 1), `VFXName`, `TargetHeroID`, `TargetSkinID`, `TargetMesh`, `Entries` (Array of S_VFXEntry) |
| `Blueprints/GAL_SaveGame` (SaveGame) | `SaveVersion`, `SkinChoices` (Map), `MorphSets` (Map of S_MorphSet), `AccessoryKeys`/`AccessoryVals`, `HiddenMeshKeys`/`HiddenMeshVals`, `bAutoApply`, `bAutoApplyOnJoin`, `bFormsFollowBase`, `bMenuVFX` |
| `Data/Settings/GAL_Other_Additions`, `GAL_Other_Composite` | settings entries incl. `GAL_Title`, `GAL_Version`, `GAL_SwapperKey`, `GAL_ModToggleKey`, `GAL_WheelModSlot`, `GAL_OpenModsFolder`, `GAL_OpenWebsite`, `GAL_KillSwappers`, `GAL_SkeletonRelay` (these feed the Settings - Others - Project Galacta page) |

The Skin Swapper's own config class, `GAL_ModSkinConfig`, is **not** in the container above; it comes from the
SkinConfig template download (NexusMods 12806 files / upstream GitHub releases, class `0xSaturno/ProjectGalacta`).

## Making a skin mod Skin Swapper-compatible (for modders)

A mod only appears in the Skins tab if it ships a Skin Config. The Companion App scans for it and writes the
manifest; without a config (or without a written manifest) the swapper never lists the mod, even though a
plain replacer container still mounts and works normally.

1. Import the `GAL_ModSkinConfig` template uasset into the UE project under
   `/Content/Marvel/ProjectGalacta/Blueprints`, open and compile it. Instances must be **direct** instances of
   the template; subclassing is not supported.
2. Create a Data Asset of class `GAL_ModSkinConfig` and fill in: `TargetHeroID` (Int, 4-digit hero id),
   `TargetSkinID` (Int, full 7-digit skin id), `SkinName` (Str, shown in the Skins tab), `Author` (Str),
   `MeshToSwap` (Object ref to your replacement SkeletalMesh), `TargetSculptID` (Int, form number; leave 0
   unless the hero has several forms - current template only, re-import it if it is missing).
3. Mesh and config go in the **same** folder:
   `/Content/Marvel/ProjectGalacta/Meshes/{HeroID}/{SkinID}/{YourModFolder}/`
   Other assets the mesh references (materials, textures, anim blueprints) may live elsewhere.
4. Add the config Data Asset to the project's PrimaryAssetLabel and package as usual.

Hard rules from upstream validation (the Companion App cross-checks all three paths agree):

- `MeshToSwap` must point at your own packed mesh, never a vanilla asset (blocked).
- Do **not** also override the vanilla mesh path in the same mod, or the swapper's **Default** entry still
  shows your mesh. Same for materials: duplicate the skin's material instances into your own folder before
  editing them, or packaging overrides the vanilla material path and even Default renders yours.
- A regular replacer mesh at the vanilla path cannot be reused as-is; copy it into the Project Galacta
  folder. Ship the replacer and the swapper copy as separate versions if both audiences matter.
- Multi-form heroes (Hulk, Cloak & Dagger, Mister Fantastic...): one mesh + one config per form in the same
  mod folder, same `SkinName`, `TargetSculptID` = the last digit only (base form `1011001_ChildBP` = 0,
  `1011001_10111_ChildBP` = 1). The player picks once on the base form; a form with no mesh shows vanilla.
- Validation errors to expect: Hero/Skin ID mismatch, Mesh folder mismatch, Vanilla path blocked, Invalid
  form number.

Player side: equip the exact skin, open the Companion App, scan, **Write to game** (Manifest tab; Preview is
what the next write would produce, Live `skins.txt` is what is on disk - scanning alone writes nothing),
then hold P in game.

## Making a Skin VFX mod (for modders)

Most Skin VFX mods need no Unreal work: reuse a Niagara System that already exists in the game.

1. In game, install the VFX Lab addon mod, equip the target skin, hold P and open the VFX Lab slot. Name the
   setup (it becomes the panel name), paste a Niagara System path (an FModel ObjectPath such as
   `/Game/Marvel/VFX/Particles/Characters/1031/1031313/NS_1031313_BodyStar_01.20` works as-is), pick a bone,
   set offset/rotation/scale/loop and All Forms vs Form N, Add Entry per effect (**up to 16**, unique names),
   Mirror for symmetric placement, then Export. The export lands in
   `%LOCALAPPDATA%\Marvel\Saved\GalactaVFX\GalactaVFX_{name}.json`.
2. In the Companion App's Skin VFX tab, pick the export, fill in your author name, Build. The mod is written
   to `~mods\GalactaConverted\PG_VFX_{SkinID}_{Name}_9999999_P` (.pak/.ucas/.utoc) - those three files are
   the shippable mod; rebuilding replaces it (game closed).
3. A custom Niagara System needs UE: cook it under
   `/Content/Marvel/ProjectGalacta/VFX/{HeroID}/{SkinID}/{YourModFolder}/`, add it to the PrimaryAssetLabel,
   install it, and name the Lab setup the same as YourModFolder. Ship both mods.
4. The built mod carries a `GAL_ModVFXConfig` instance (fields above) targeting the hero/skin (and optionally
   one specific swapper mesh via `TargetMesh`). If it targets a mesh, the setup only applies while that mesh
   is swapped on; otherwise it applies to the skin whatever mesh is on.

Caveats: `Loop` only restarts an effect after it fully finishes; effects that emit from the hero mesh (e.g. a
full-body burn) show nothing when spawned on a bone; many ability effects ignore Scale (world-space
simulation); effects stack with the skin's own VFX and with each other - keep setups light and check fps in
a match. Errors: Too many entries (>16), Duplicate entry name, Invalid target mesh.

## Companion App Convert (existing replacer - no source project)

The app's Convert tab turns a vanilla-path replacer into a swapper-compatible mod without its source: it
unpacks the mod, finds the in-match mesh it replaces, moves that mesh plus the materials/textures it actually
uses into the Project Galacta folder for that hero/skin, rewrites references, generates a Skin Config, and
packs a new mod (original untouched, optionally disabled). Limits: it deliberately leaves out lobby models
and anything the in-match mesh does not reference, so complex mods (physics, sounds, extra .uassets) may
convert incompletely. Treat a converted result as a new mod to validate, not as the mrforge project.

## Working with Galacta from this forge

- Detect: `mrforge doctor` (`project_galacta` check) and `mrforge mods list --grep galacta --packages`.
  Absent is fine - every mrforge route still works; Galacta only adds the swapper/VFX surfaces above.
- Conflicts: Galacta is a normal row in `mrforge conflicts`; its 3 overrides and its own folder are the only
  collision surface. Its container is plain (Compressed + Indexed), so no flagged-mod warning for it.
- mrforge builds **normal replacers** today (`texture,material,mesh,physics,sound` kinds). No mrforge command
  authors a `GAL_ModSkinConfig` or `GAL_ModVFXConfig` instance yet: swapper-compatible versions are authored
  with the UE template above (the forge's UE cook project is the natural future home for that step) or
  produced by converting an mrforge-built package in the Companion App. Say which one a request needs; do not
  claim a build emitted a config it did not.
- Compatibility checklist for a project/mod meant for the swapper: Skin Config present as a direct
  `GAL_ModSkinConfig` instance; `TargetHeroID`/`TargetSkinID` match its folder; `MeshToSwap` is an own mesh
  in the same mod folder; no vanilla mesh/material override for that skin in the same container; materials
  duplicated into the mod folder before editing; one config per form with digit-only `TargetSculptID`;
  container plain (never encrypted/obfuscated/stripped - the loader and the game both reject those); manifest
  refreshed (scan + Write to game) before expecting it in the Skins tab.
- Troubleshooting: mod not listed - usually wrong equipped skin, no Skin Config, or manifest not rewritten
  after scanning. Default still shows the custom mesh - a vanilla-path override shipped alongside (see hard
  rules). Morphs tab empty - the swapped mesh has no morph targets. VFX never starts - open any Galacta menu
  once in the level. P does nothing - check for a conflicting P bind (voice chat by default).

## Sources

NexusMods 12806 description (retrieved 2026-12-06); projectgalacta.dev docs: Skin Swapping, Skin VFX,
Companion App, Architecture (retrieved 2026-12-06); upstream releases at `0xSaturno/ProjectGalacta`; the
installed v1.5.0 container's packages extracted with this forge's pinned retoc-rivals-cli and read back with
UAssetTool (2026-12-06). Upstream docs describe the current release and may be ahead of an older installed
container - the container on disk wins for what is actually loaded.
