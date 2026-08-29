"""
Sprint A0 — Step 2: STEP Model Creation (fallback)
====================================================
Creates a simple cylindrical mechanical part as a STEP file using build123d.
This is a fallback — we already have RetroPad_DPad.step as the primary input.
The simple cylinder is created for a controlled/verifiable test.
"""

import os
import sys
import logging

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


def create_simple_cylinder_step(output_path: str) -> bool:
    """Create a simple cylinder STEP for baseline testing."""
    try:
        import build123d as b3d

        log.info("Creating simple cylinder with build123d...")

        # Simple cylinder: diameter=50mm, height=80mm
        with b3d.BuildPart() as part:
            b3d.Cylinder(radius=25, height=80)

        shape = part.part

        log.info(
            f"  Volume: {shape.volume:.3f} mm³"
            f" | BBox: {shape.bounding_box()}"
        )

        b3d.export_step(shape, output_path)
        log.info(f"  Saved → {output_path}")
        return True

    except Exception as e:
        log.error(f"Failed to create cylinder STEP: {e}")
        return False


def create_simple_bracket_step(output_path: str) -> bool:
    """Create an L-bracket as a STEP for a more engineering-representative test."""
    try:
        import build123d as b3d

        log.info("Creating simple L-bracket with build123d...")

        with b3d.BuildPart() as part:
            # Base plate
            with b3d.BuildSketch(b3d.Plane.XY):
                b3d.Rectangle(80, 10)
            b3d.extrude(amount=60)

            # Vertical flange
            with b3d.BuildSketch(b3d.Plane.XZ):
                b3d.Rectangle(80, 60)
            b3d.extrude(amount=10)

        shape = part.part
        log.info(f"  Volume: {shape.volume:.3f} mm³")
        b3d.export_step(shape, output_path)
        log.info(f"  Saved → {output_path}")
        return True

    except Exception as e:
        log.error(f"Bracket creation error: {e}")
        return False


def main():
    print("=" * 60)
    print("SPRINT A0 — STEP MODEL CREATION")
    print("=" * 60)

    base = os.path.dirname(__file__)
    examples_dir = os.path.join(base, "..", "examples")
    os.makedirs(examples_dir, exist_ok=True)

    # Primary: use RetroPad_DPad.step (already copied)
    primary = os.path.join(examples_dir, "RetroPad_DPad.step")
    if os.path.exists(primary):
        size = os.path.getsize(primary)
        print(f"\nPRIMARY test STEP: {primary}")
        print(f"  Size: {size:,} bytes — READY")
    else:
        print(f"\nPRIMARY STEP not found: {primary}")

    # Baseline: create simple cylinder
    cylinder_path = os.path.join(examples_dir, "simple_cylinder.step")
    if not os.path.exists(cylinder_path):
        print("\nCreating baseline cylinder STEP...")
        ok = create_simple_cylinder_step(cylinder_path)
        if ok:
            print(f"  PASS  simple_cylinder.step created")
        else:
            print(f"  FAIL  cylinder creation failed")
    else:
        print(f"\nBaseline cylinder STEP already exists: {cylinder_path}")

    print("\nModels available:")
    for name in os.listdir(examples_dir):
        if name.endswith((".step", ".stp")):
            p = os.path.join(examples_dir, name)
            print(f"  {name}  ({os.path.getsize(p):,} bytes)")


if __name__ == "__main__":
    main()
