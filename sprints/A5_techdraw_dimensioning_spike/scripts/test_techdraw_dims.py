import os
import sys

# Guard pytest import: not available under FreeCAD bundled Python 3.11
try:
    import pytest
    _freecad_mark = pytest.mark.freecad
except ImportError:
    class _NoopDecorator:
        def __call__(self, fn):
            return fn
        def __getattr__(self, name):
            return _NoopDecorator()
    class _NoopMark:
        def __getattr__(self, name):
            return _NoopDecorator()
    class _pytest_stub:
        mark = _NoopMark()
    pytest = _pytest_stub()
    _freecad_mark = lambda fn: fn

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

@_freecad_mark
def test_dimensions():
    """Requires FreeCAD Python 3.11 — run via FreeCAD bundled interpreter."""
    if not setup_freecad_path():
        print("FAIL: FreeCAD path not found")
        sys.exit(1)
        
    import FreeCAD
    import TechDraw
    
    base = os.path.dirname(os.path.abspath(__file__))
    a4_fcstd = os.path.abspath(os.path.join(base, "..", "..", "A4_reference_drawing_workflow", "outputs", "reference_drawing.FCStd"))
    
    doc = FreeCAD.openDocument(a4_fcstd)
    
    part_feat = doc.getObject("A4_Prototype_Reference_Plate")
    view_front = doc.getObject("View_Front")
    view_side = doc.getObject("View_Side")
    page = doc.getObject("Page")
    
    if not part_feat or not view_front or not page:
        print("FAIL: Missing required objects")
        sys.exit(1)
        
    # We want to find the vertices that correspond to the bounding box.
    # To do this robustly, we iterate over part_feat.Shape.Vertexes
    bb = part_feat.Shape.BoundBox
    
    # We need the 1-based index to create the "VertexN" string
    vertices = []
    for i, v in enumerate(part_feat.Shape.Vertexes):
        vertices.append((i+1, v.Point.x, v.Point.y, v.Point.z))
        
    # X Min vertices (left face)
    v_xmin = sorted([v for v in vertices if abs(v[1] - bb.XMin) < 1e-4], key=lambda v: v[2])
    # X Max vertices (right face)
    v_xmax = sorted([v for v in vertices if abs(v[1] - bb.XMax) < 1e-4], key=lambda v: v[2])
    # Y Min vertices (bottom face in front view)
    v_ymin = sorted([v for v in vertices if abs(v[2] - bb.YMin) < 1e-4], key=lambda v: v[1])
    # Y Max vertices (top face in front view)
    v_ymax = sorted([v for v in vertices if abs(v[2] - bb.YMax) < 1e-4], key=lambda v: v[1])
    
    # Z Max vertices (top face)
    v_zmax = sorted([v for v in vertices if abs(v[3] - bb.ZMax) < 1e-4], key=lambda v: v[1])
    # Z Min vertices (bottom face)
    v_zmin = sorted([v for v in vertices if abs(v[3] - bb.ZMin) < 1e-4], key=lambda v: v[1])
    
    if v_xmin and v_xmax:
        v_min_x_min_y = f"Vertex{v_xmin[0][0]}"  # (0, 10, 20) typically
        v_max_x_min_y = f"Vertex{v_xmax[0][0]}"  # (120, 10, 20)
    
    if v_ymin and v_ymax:
        v_min_y_min_x = f"Vertex{v_ymin[0][0]}"  # (10, 0, 20)
        v_max_y_min_x = f"Vertex{v_ymax[0][0]}"  # (10, 80, 20)
        
    if v_zmax and v_zmin:
        v_min_x_min_y_max_z = f"Vertex{v_zmax[0][0]}"
        v_min_x_min_y_min_z = f"Vertex{v_zmin[0][0]}"
            
    print(f"Length vertices: {v_min_x_min_y}, {v_max_x_min_y}")
    print(f"Width vertices: {v_min_y_min_x}, {v_max_y_min_x}")
    print(f"Thickness vertices: {v_min_x_min_y_max_z}, {v_min_x_min_y_min_z}")
    
    # Create Length Dimension
    if v_min_x_min_y and v_max_x_min_y:
        dim1 = doc.addObject('TechDraw::DrawViewDimension', 'DIM_001_Length')
        dim1.Type = "Distance"
        dim1.References3D = [(part_feat, v_min_x_min_y), (part_feat, v_max_x_min_y)]
        dim1.References2D = [(view_front, v_min_x_min_y), (view_front, v_max_x_min_y)]
        page.addView(dim1)
        
        # Test width
        dim2 = doc.addObject('TechDraw::DrawViewDimension', 'DIM_002_Width')
        dim2.Type = "Distance"
        dim2.References2D = [(view_front, v_min_y_min_x), (view_front, v_max_y_min_x)]
        page.addView(dim2)
        
        # Test thickness
        dim3 = doc.addObject('TechDraw::DrawViewDimension', 'DIM_003_Thickness')
        dim3.Type = "Distance"
        dim3.References2D = [(view_side, v_min_x_min_y_max_z), (view_side, v_min_x_min_y_min_z)]
        page.addView(dim3)
        
        # Test hole diameter
        # Find the cylindrical face with radius 5 and center (15, 15)
        edge_id = None
        for i, edge in enumerate(part_feat.Shape.Edges):
            if type(edge.Curve).__name__ == "Circle":
                # Check center and radius
                if abs(edge.Curve.Radius - 5.0) < 1e-4:
                    if abs(edge.Curve.Center.x - 15.0) < 1e-4 and abs(edge.Curve.Center.y - 15.0) < 1e-4:
                        # Found H1 circular edge
                        edge_id = f"Edge{i+1}"
                        break
        
        if edge_id:
            dim4 = doc.addObject('TechDraw::DrawViewDimension', 'DIM_004_Diameter')
            dim4.Type = "Diameter"
            dim4.References2D = [(view_front, edge_id)]
            page.addView(dim4)
            print(f"Hole Edge: {edge_id}")
            
    doc.recompute()
    
    # Verify values
    print("dim1 value:", getattr(doc.getObject("DIM_001_Length"), "Measure", None))
    print("dim2 value:", getattr(doc.getObject("DIM_002_Width"), "Measure", None))
    print("dim3 value:", getattr(doc.getObject("DIM_003_Thickness"), "Measure", None))
    print("dim4 value:", getattr(doc.getObject("DIM_004_Diameter"), "Measure", None))
    
    out_fcstd = os.path.join(base, "..", "outputs", "a5_dimensioned_reference_test.FCStd")
    if os.path.exists(out_fcstd):
        os.remove(out_fcstd)  # overwriting makes FreeCAD leave a timestamped .FCBak backup
    doc.saveAs(out_fcstd)
    print("SUCCESS: Test dimensions script finished.")

if __name__ == "__main__":
    test_dimensions()
