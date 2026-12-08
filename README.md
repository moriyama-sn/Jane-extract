# Jane extractor: Fallout: Brotherhood of Steel (Xbox)

Exports one model, Jane (the Raider Matron boss), as a textured OBJ,
with an optional rigged GLB. It is not a general asset extractor.

## Requirements

- Python 3.8+
- Pillow (`pip install pillow`)
- `MILL_B.clp` from your own copy of the Xbox version (`c1/MILL_B/MILL_B.clp`)

## Static model

```
python janeextract.py path/to/MILL_B.clp
```

Creates a `jane/` folder containing `jane.obj`, `jane.mtl` and `jane.png`.
In Blender, use **File > Import > Wavefront (.obj)**.

## Rigged model

```
python janerig.py path/to/MILL_B.clp
```

Creates `jane.glb` (texture embedded, 54 bones) in the current folder.
`janeextract.py` must be in the same folder as `janerig.py`.
You don't need to run it first.

In Blender, use **File > Import > glTF 2.0**, select the armature and
switch to **Pose Mode**.

About the rig:

- Skin weights come from the game data.
- Bone hierarchy and joint positions are reconstructed, not extracted,
  with a manual fix for the neck and head.
- Bone names are descriptive labels, not the game's. Some face bones are
  only numbered.

## Limitations

- No animations. The game's `.anm` files are not decoded and may not fit
  this reconstructed skeleton.
- Offsets are hardcoded. Other releases or platforms are unlikely to work.

No game files are included.
