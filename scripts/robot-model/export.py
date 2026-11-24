#!/usr/bin/env python3
"""Export the RC robot and all electronics stacks for the web viewer."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
import trimesh
from optimize import optimize, read_mesh


HATS = (
    "show_rpi_ai_hat",
    "show_rpi_servo_driver_hat",
    "show_rpi_motor_driver_hat",
    "show_rpi_gpio_expansion_board",
)


def assemble_rig(work: Path, resolution_mm: float):
    scene = read_mesh(work / "body.3mf", resolution_mm)
    log = (work / "pan.3mf.log").read_text()
    pivots = json.loads(
        next(
            line.removeprefix("ECHO: rig = ")
            for line in log.splitlines()
            if line.startswith("ECHO: rig = ")
        )
    )
    pan, tilt = np.array(pivots)

    def joint(name, parent, position):
        scene.graph.update(
            frame_to=name,
            frame_from=parent,
            matrix=trimesh.transformations.translation_matrix(position),
        )

    def attach(name, parent, pivot):
        part = read_mesh(work / f"{name}.3mf", resolution_mm)
        for index, mesh in enumerate(part.geometry.values()):
            scene.add_geometry(
                mesh,
                node_name=f"{name}-mesh-{index}",
                parent_node_name=parent,
                transform=trimesh.transformations.translation_matrix(-pivot),
            )

    joint("pan", "world", pan)
    joint("tilt", "pan", tilt - pan)
    attach("pan", "pan", pan)
    attach("tilt", "tilt", tilt)
    for axle in ("front", "rear"):
        for side in ("left", "right"):
            name = f"{axle}-{side}"
            part = read_mesh(work / f"{name}.3mf", resolution_mm)
            pivot = part.bounds.mean(axis=0)
            parent = "world"
            if axle == "front":
                parent = f"steer-{side}"
                joint(parent, "world", pivot)
                joint(name, parent, np.zeros(3))
            else:
                joint(name, "world", pivot)
            for index, mesh in enumerate(part.geometry.values()):
                scene.add_geometry(
                    mesh,
                    node_name=f"{name}-mesh-{index}",
                    parent_node_name=name,
                    transform=trimesh.transformations.translation_matrix(-pivot),
                )
    (work / "chassis.glb").write_bytes(scene.export(file_type="glb"))
    return scene.bounds.tolist()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cad_root", type=Path)
    parser.add_argument("--openscad", default="openscad")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "frontend/public/models/rc-robot",
    )
    parser.add_argument("--resolution-mm", type=float, default=0.65)
    args = parser.parse_args()
    cad = args.cad_root.expanduser().resolve()
    assembly = cad / "scad/rc_robot_assembly.scad"
    if not assembly.is_file():
        parser.error(f"Missing CAD assembly: {assembly}")
    if args.resolution_mm <= 0:
        parser.error("--resolution-mm must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="robot-model-") as temporary:
        work = Path(temporary)

        def export(source, name, definitions=()):
            command = [
                args.openscad,
                "--backend=Manifold",
                "--enable=lazy-union",
                "--enable=roof",
                "--enable=textmetrics",
                "-o",
                str(work / name),
            ]
            for definition in definitions:
                command.extend(["-D", definition])
            command.append(str(source))
            print(f"Exporting {name}", flush=True)
            environment = {
                **os.environ,
                "OPENSCADPATH": str(cad / "scad")
                + os.pathsep
                + os.environ.get("OPENSCADPATH", ""),
            }
            result = subprocess.run(
                command, text=True, capture_output=True, env=environment
            )
            (work / f"{name}.log").write_text(result.stdout + result.stderr)
            if (
                result.returncode
                or "WARNING:" in result.stderr
                or "ERROR:" in result.stderr
            ):
                raise RuntimeError(result.stdout + result.stderr)
            if not (work / name).is_file():
                raise RuntimeError(f"No output for {name}")

        export(
            assembly,
            "body.3mf",
            [
                "show_front_rpi=false",
                "show_head=false",
                "show_front_wheels=false",
                "show_rear_wheels_preview=false",
            ],
        )
        parts = Path(__file__).with_name("parts.scad")
        for part in ("pan", "tilt"):
            export(parts, f"{part}.3mf", [f'part="{part}"'])
        for axle in ("front", "rear"):
            for side, sign in (("left", -1), ("right", 1)):
                export(
                    parts,
                    f"{axle}-{side}.3mf",
                    [f'part="{axle}-wheel"', f"side={sign}"],
                )
        controls = (
            cad / "scad/suspension/front_chassis/front_chassis_controls.scad"
        ).as_posix()
        for mask in range(16):
            flags = ", ".join(
                f"{flag}={'true' if mask & (1 << index) else 'false'}"
                for index, flag in enumerate(HATS)
            )
            wrapper = work / "stack.scad"
            wrapper.write_text(f"use <{controls}>\nfront_chassis_rpi({flags});\n")
            export(wrapper, f"stack-{mask}.3mf")
        bounds = assemble_rig(work, args.resolution_mm)
        for source in sorted(work.glob("stack-*.3mf")):
            optimize(source, source.with_suffix(".glb"), args.resolution_mm)
        revision = subprocess.check_output(
            ["git", "-C", str(cad), "rev-parse", "HEAD"], text=True
        ).strip()
        dirty = bool(
            subprocess.check_output(
                ["git", "-C", str(cad), "status", "--porcelain"], text=True
            ).strip()
        )
        metadata = {
            "source": "https://github.com/KarimAziev/picar-cad",
            "assembly": "scad/rc_robot_assembly.scad",
            "revision": revision,
            "working_tree_modified": dirty,
            "license": "GPL-3.0-or-later",
            "hat_bit_order": list(HATS),
            "clustering_resolution_mm": args.resolution_mm,
            "bounds_mm": bounds,
            "rig_nodes": [
                "pan",
                "tilt",
                "steer-left",
                "steer-right",
                "front-left",
                "front-right",
                "rear-left",
                "rear-right",
            ],
            "openscad": subprocess.check_output(
                [args.openscad, "--version"], stderr=subprocess.STDOUT, text=True
            ).strip(),
        }
        (work / "source.json").write_text(json.dumps(metadata, indent=2) + "\n")
        shutil.copy2(cad / "LICENSE", work / "LICENSE")
        # Publish only after the complete asset set has exported successfully.
        for path in [*work.glob("*.glb"), work / "source.json", work / "LICENSE"]:
            shutil.copy2(path, args.output / path.name)


if __name__ == "__main__":
    main()
