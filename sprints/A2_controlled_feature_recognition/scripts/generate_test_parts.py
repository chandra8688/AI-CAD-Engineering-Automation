import os
import sys
import json

FREECAD_BIN_CANDIDATES = [
    r"C:\Program Files\FreeCAD 1.1\bin",
    r"C:\Program Files\FreeCAD 1.0\bin",
    r"C:\Program Files\FreeCAD 0.21\bin",
    r"C:\Program Files\FreeCAD 0.20\bin",
    r"C:\Program Files\FreeCAD\bin",
    r"C:\Users\Chandra Shekar\AppData\Local\Programs\FreeCAD\bin",
]

def setup_freecad_path():
    try:
        import FreeCAD
        return True
    except ImportError:
        pass
    for d in FREECAD_BIN_CANDIDATES:
        if os.path.isdir(d) and d not in sys.path:
            sys.path.insert(0, d)
            try:
                import FreeCAD
                return True
            except ImportError:
                pass
    return False

def generate():
    if not setup_freecad_path():
        print("FAIL: FreeCAD path not found")
        sys.exit(1)
        
    import FreeCAD
    import Part
    
    base = os.path.dirname(os.path.abspath(__file__))
    examples_dir = os.path.join(base, "..", "examples")
    
    # ---------------------------------------------------------
    # PART A - PLATE WITH THROUGH HOLES
    # ---------------------------------------------------------
    box = Part.makeBox(100, 50, 10)
    c1 = Part.makeCylinder(5, 10)
    c1.translate(FreeCAD.Vector(25, 25, 0))
    c2 = Part.makeCylinder(8, 10)
    c2.translate(FreeCAD.Vector(75, 25, 0))
    part_a = box.cut(c1).cut(c2)
    part_a.exportStep(os.path.join(examples_dir, "Part_A.step"))
    
    # ---------------------------------------------------------
    # PART B - PLATE WITH CYLINDRICAL BOSS
    # ---------------------------------------------------------
    box2 = Part.makeBox(100, 50, 10)
    boss = Part.makeCylinder(15, 15)
    boss.translate(FreeCAD.Vector(50, 25, 10)) # Sit exactly on top
    part_b = box2.fuse(boss)
    # Refine to remove extra edges between coplanar faces (optional, but good for clean features)
    part_b = part_b.removeSplitter()
    part_b.exportStep(os.path.join(examples_dir, "Part_B.step"))
    
    # ---------------------------------------------------------
    # PART C - STEPPED CYLINDRICAL PART
    # ---------------------------------------------------------
    base_cyl = Part.makeCylinder(20, 50)
    step1_cyl = Part.makeCylinder(10, 30)
    step1_cyl.translate(FreeCAD.Vector(0, 0, 50))
    step2_cyl = Part.makeCylinder(5, 20)
    step2_cyl.translate(FreeCAD.Vector(0, 0, 80))
    part_c = base_cyl.fuse(step1_cyl).fuse(step2_cyl)
    part_c = part_c.removeSplitter()
    part_c.exportStep(os.path.join(examples_dir, "Part_C.step"))

    print("SUCCESS: Test parts generated.")
    
    # Generate Ground Truth JSON
    gt = {
        "Part_A.step": {
            "description": "Plate with two through holes",
            "expected_features": {
                "THROUGH_HOLE_CANDIDATE": 2,
                "BOSS_CANDIDATE": 0,
                "STEPPED_CYLINDRICAL_REGION_CANDIDATE": 0
            }
        },
        "Part_B.step": {
            "description": "Plate with one cylindrical boss",
            "expected_features": {
                "THROUGH_HOLE_CANDIDATE": 0,
                "BOSS_CANDIDATE": 1,
                "STEPPED_CYLINDRICAL_REGION_CANDIDATE": 0
            }
        },
        "Part_C.step": {
            "description": "Stepped cylindrical part",
            "expected_features": {
                "THROUGH_HOLE_CANDIDATE": 0,
                "BOSS_CANDIDATE": 0, # Since it's a stepped shaft, the entire shaft is a stepped cylinder, not a boss on a plate. Wait, a boss is technically a cylinder on a plane. The base cylinder might be seen as a base, and the next steps as bosses? We'll see. The requirement says: "Ground truth: multiple cylindrical regions, shoulder relationships... STEPPED_CYLINDRICAL_REGION_CANDIDATE". We will set boss to 0 or 2, but let's strictly require 1 STEPPED_CYLINDRICAL_REGION_CANDIDATE.
                "STEPPED_CYLINDRICAL_REGION_CANDIDATE": 1
            }
        }
    }
    with open(os.path.join(examples_dir, "ground_truth.json"), "w") as f:
        json.dump(gt, f, indent=2)

if __name__ == "__main__":
    generate()
