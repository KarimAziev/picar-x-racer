# Robot visualization

Choose a model in **Settings → General → Robot 3D model**, configure the
optional boards, and press **Save**. The selection applies immediately to the
controller and settings preview. Saved preferences are shared by connected
clients and persist in the user settings file.

Both models follow steering, wheel speed and direction, camera pan and tilt,
and distance telemetry. The RC robot has nested head joints and independent
wheel axles. Wheel rotation is time-based; suspension and steering linkages
remain in their reference pose. The distance indicator extends forward from
the chassis and uses the CAD model's millimetre scale. Model preferences affect
visualization only.

The RC robot supports these optional boards, in assembly order:

1. AI HAT
2. Servo driver HAT
3. Motor driver HAT
4. GPIO expansion board

Each combination has its own electronics-stack mesh. This preserves the CAD
model's board spacing, headers, and standoffs. The chassis mesh is common to all
combinations. Assets load on demand; a loading failure shows the primitive model
and an error message. Geometry is simplified for display and is not suitable for
manufacturing or measuring small features.

## Building CAD assets

The browser loads GLB files under `frontend/public/models/rc-robot/`. OpenSCAD
and the CAD repository are build-time dependencies; they are not needed on the
robot or in the browser. The CAD model and its exported assets are licensed
GPL-3.0-or-later. The asset directory includes the license and a source manifest
with the source revision and working-tree state.

Install Python 3.11 or later and an OpenSCAD build supporting Manifold, 3MF color
export, lazy unions, roof, and textmetrics. The manifest records the OpenSCAD
version used for the bundled assets.

```sh
python3 -m venv scripts/robot-model/.venv
scripts/robot-model/.venv/bin/pip install -r scripts/robot-model/requirements.txt
scripts/robot-model/.venv/bin/python scripts/robot-model/export.py ~/src/picar-cad
```

The exporter reads `scad/rc_robot_assembly.scad` without changing the CAD tree.
It exports the body, neck, head, and wheels separately, then assembles them into
`chassis.glb` with named pivot nodes. `parts.scad` uses the source assembly's
placements and head pivot functions. Wheel spin and steering axes pass through
each wheel's center. The 16 stacks use the source `front_chassis_rpi` module.
All parts retain their shared assembly coordinate system.

The mesh converter groups identical colors and clusters vertices within a
0.65 mm grid. Each vertex moves at most one cell diagonal, which preserves
small mechanical features without long-distance vertex collapse. OpenSCAD's
sRGB palette is converted to glTF's linear material factors. The complete GLB
set is written only after all exports succeed. Intermediate 3MF files stay in
a temporary folder. `--output`, `--openscad`, and `--resolution-mm` customize
the build.

After regeneration, inspect the settings preview with all boards enabled and
with none enabled, check head and wheel articulation, and verify the actual
controller with the other gauges both visible and hidden. Run `make check`.
The CAD Z-up, +Y-forward coordinates are converted by the viewer
to Y-up, +Z-forward coordinates. Assets must retain their shared assembly origin.

## Dimension configuration

Rigid component visibility and placement can be changed immediately in Three.js.
Uniform scale can change displayed size, but scaling a CAD mesh also scales
holes, wall thicknesses, board sizes, and fasteners. It does not produce an
accurate parametric robot configuration.

Accurate wheelbase, chassis width, hole-spacing, or plate-dimension changes
require evaluating the CAD parameters and generating geometry. For a small set
of sizes, export named presets and load the selected preset. For arbitrary
sizes, use a queued CAD build service with validated numeric parameters,
resource limits, and cached outputs keyed by the CAD revision and parameter
values. The client can keep the current preview visible until the new GLB is
ready. A browser CAD engine is another option, but it must support this
assembly's OpenSCAD features, imports, and libraries and handle the full model's
memory and computation requirements.
