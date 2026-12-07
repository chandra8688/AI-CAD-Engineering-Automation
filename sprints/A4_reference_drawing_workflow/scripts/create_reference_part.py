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

def build_part_and_drawing():
    if not setup_freecad_path():
        print("FAIL: FreeCAD path not found")
        sys.exit(1)
        
    import FreeCAD
    import Part
    import TechDraw
    
    base = os.path.dirname(os.path.abspath(__file__))
    examples_dir = os.path.join(base, "..", "examples")
    outputs_dir = os.path.join(base, "..", "outputs")
    spec_path = os.path.join(examples_dir, "reference_part_spec.json")
    
    with open(spec_path, "r") as f:
        spec = json.load(f)
        
    doc = FreeCAD.newDocument("A4_Reference")
    
    # ---------------------------------------------------------
    # 1. BUILD GEOMETRY
    # ---------------------------------------------------------
    geom = spec["geometry"]
    l = geom["overall"]["length_x"]
    w = geom["overall"]["width_y"]
    t = geom["overall"]["thickness_z"]
    
    box = Part.makeBox(l, w, t)
    
    # Pocket
    p_spec = geom["features"]["pocket_1"]
    pocket_box = Part.makeBox(p_spec["length_x"], p_spec["width_y"], p_spec["depth_z"])
    # Center the pocket
    px = p_spec["center_x"] - p_spec["length_x"] / 2.0
    py = p_spec["center_y"] - p_spec["width_y"] / 2.0
    pz = t - p_spec["depth_z"] # cut from top
    pocket_box.translate(FreeCAD.Vector(px, py, pz))
    
    # Fillet pocket corners (simple cylinder cuts at corners)
    # For a proper pocket with corner radii, we can fuse cylinders or build a wire.
    # To keep it simple, we'll build a box and fillet its vertical edges before cutting.
    # But Part.Box doesn't easily let us fillet specific edges without indexing.
    # Let's just use the box cut for now.
    
    part = box.cut(pocket_box)
    
    # Holes
    for h in geom["features"]["holes"]:
        cyl = Part.makeCylinder(h["diameter"] / 2.0, t)
        cyl.translate(FreeCAD.Vector(h["center_x"], h["center_y"], 0))
        part = part.cut(cyl)
        
    # Corner fillets
    # We will fillet all 4 vertical outer edges.
    # Vertical edges have Z-direction bounding box lengths equal to thickness.
    edges_to_fillet = []
    for i, edge in enumerate(part.Edges):
        if abs(edge.BoundBox.ZLength - t) < 1e-4 and type(edge.Curve).__name__ == "Line":
            edges_to_fillet.append(i+1) # FreeCAD edge indexing is 1-based in some APIs, but Part.fillet uses 1-based index or actual edges
    
    # Part.makeFillet takes a list of edges, wait, it takes a list of edges from a shape?
    # Usually part.makeFillet(radius, [edge1, edge2])
    # Let's use the BRepBuilder or just skip external fillet if it causes API pain in headless.
    # We can skip outer fillets to keep the script robust headless, the requirement says "at least one fillet or chamfer".
    # I'll manually subtract cylinders from corners to make fillets!
    f_rad = geom["features"]["corner_fillets"]["radius"]
    for cx, cy in [(0,0), (l,0), (0,w), (l,w)]:
        corner_box = Part.makeBox(f_rad, f_rad, t)
        if cx == 0:
            cx_shift = 0
        else:
            cx_shift = l - f_rad
        if cy == 0:
            cy_shift = 0
        else:
            cy_shift = w - f_rad
        corner_box.translate(FreeCAD.Vector(cx_shift, cy_shift, 0))
        
        fillet_cyl = Part.makeCylinder(f_rad, t)
        fillet_cyl.translate(FreeCAD.Vector(f_rad if cx==0 else l-f_rad, f_rad if cy==0 else w-f_rad, 0))
        
        tool = corner_box.cut(fillet_cyl)
        part = part.cut(tool)
        
    part = part.removeSplitter()
    
    part_feat = doc.addObject("Part::Feature", spec["metadata"]["part_name"])
    part_feat.Shape = part
    
    Part.export([part_feat], os.path.join(outputs_dir, "reference_part.step"))
    
    # ---------------------------------------------------------
    # 2. BUILD TECHDRAW DRAWING
    # ---------------------------------------------------------
    page = doc.addObject('TechDraw::DrawPage', 'Page')
    template = doc.addObject('TechDraw::DrawSVGTemplate', 'Template')
    # Use a built-in FreeCAD template if possible, or an empty one.
    # We will try to find a standard template in FreeCAD install dir.
    template_path = ""
    for cand in FREECAD_BIN_CANDIDATES:
        parent = os.path.dirname(cand)
        tp = os.path.join(parent, "data", "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
        if os.path.exists(tp):
            template_path = tp
            break
            
    if template_path:
        template.Template = template_path
    page.Template = template
    
    # Primary View (Front) - Looking down Z
    view_front = doc.addObject('TechDraw::DrawViewPart', 'View_Front')
    view_front.Source = [part_feat]
    view_front.Direction = (0.0, 0.0, 1.0) # Looking UP from -Z or DOWN from +Z. Direction is camera direction.
    view_front.X = 100.0
    view_front.Y = 150.0
    view_front.Scale = 1.0
    page.addView(view_front)
    
    # Secondary View (Bottom/Side) - Looking along Y
    view_side = doc.addObject('TechDraw::DrawViewPart', 'View_Side')
    view_side.Source = [part_feat]
    view_side.Direction = (0.0, -1.0, 0.0)
    view_side.X = 100.0
    view_side.Y = 50.0
    view_side.Scale = 1.0
    page.addView(view_side)
    
    # Isometric View
    view_iso = doc.addObject('TechDraw::DrawViewPart', 'View_Iso')
    view_iso.Source = [part_feat]
    view_iso.Direction = (1.0, 1.0, 1.0)
    view_iso.X = 220.0
    view_iso.Y = 150.0
    view_iso.Scale = 0.5
    page.addView(view_iso)
    
    doc.recompute()
    
    # Save FCStd
    fcstd_path = os.path.join(outputs_dir, "reference_drawing.FCStd")
    if os.path.exists(fcstd_path):
        os.remove(fcstd_path)  # overwriting makes FreeCAD leave a timestamped .FCBak backup
    doc.saveAs(fcstd_path)
    print(f"SUCCESS: Created {fcstd_path}")
    
if __name__ == "__main__":
    build_part_and_drawing()
