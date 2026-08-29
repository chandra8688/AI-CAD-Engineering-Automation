import os
import sys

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
    os.makedirs(examples_dir, exist_ok=True)
    
    # ---------------------------------------------------------
    # PART A (Base for transformation)
    # ---------------------------------------------------------
    box = Part.makeBox(100, 50, 10)
    c1 = Part.makeCylinder(5, 10)
    c1.translate(FreeCAD.Vector(25, 25, 0))
    c2 = Part.makeCylinder(8, 10)
    c2.translate(FreeCAD.Vector(75, 25, 0))
    part_a = box.cut(c1).cut(c2)
    part_a.exportStep(os.path.join(examples_dir, "Part_A_Base.step"))
    
    # ---------------------------------------------------------
    # PART A ROTATED (90 deg around Z)
    # ---------------------------------------------------------
    part_a_rot = part_a.copy()
    part_a_rot.rotate(FreeCAD.Vector(0,0,0), FreeCAD.Vector(0,0,1), 90)
    part_a_rot.exportStep(os.path.join(examples_dir, "Part_A_Rotated_Z90.step"))
    
    # ---------------------------------------------------------
    # PART A TRANSLATED (moved by 100, 100, 100)
    # ---------------------------------------------------------
    part_a_trans = part_a.copy()
    part_a_trans.translate(FreeCAD.Vector(100, 100, 100))
    part_a_trans.exportStep(os.path.join(examples_dir, "Part_A_Translated.step"))
    
    # ---------------------------------------------------------
    # PART A ROTATED 3D (Arbitrary 45 deg around 1,1,1)
    # ---------------------------------------------------------
    part_a_rot3d = part_a.copy()
    part_a_rot3d.rotate(FreeCAD.Vector(0,0,0), FreeCAD.Vector(1,1,1), 45)
    part_a_rot3d.exportStep(os.path.join(examples_dir, "Part_A_Rotated_3D.step"))

    print("SUCCESS: A3 Test parts generated.")

if __name__ == "__main__":
    generate()
