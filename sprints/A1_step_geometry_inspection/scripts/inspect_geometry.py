import os
import sys
import json

# Use the same setup as A0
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
        return True, os.path.dirname(FreeCAD.__file__)
    except ImportError:
        pass
    for d in FREECAD_BIN_CANDIDATES:
        if os.path.isdir(d):
            if d not in sys.path:
                sys.path.insert(0, d)
            try:
                import FreeCAD
                return True, d
            except ImportError:
                continue
    return False, None

def tuple_to_list(t):
    return [t.x, t.y, t.z] if hasattr(t, 'x') else list(t)

def analyze_geometry():
    ok, freecad_dir = setup_freecad_path()
    if not ok:
        print("FAIL: Cannot import FreeCAD module")
        sys.exit(1)

    import FreeCAD
    import Part

    base = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(base, "..", "..", ".."))
    step_path = os.path.join(project_root, "sprints", "A0_toolchain", "examples", "RetroPad_DPad.step")
    
    if not os.path.exists(step_path):
        print(f"FAIL: STEP file not found at {step_path}")
        sys.exit(1)

    doc = FreeCAD.newDocument("A1_Inspection")
    try:
        Part.insert(step_path, doc.Name)
        doc.recompute()
    except Exception as e:
        print(f"FAIL: STEP import failed: {e}")
        sys.exit(1)

    shape_obj = None
    for obj in doc.Objects:
        if hasattr(obj, "Shape") and not obj.Shape.isNull():
            shape_obj = obj
            break
            
    if not shape_obj:
        print("FAIL: No object with valid Shape found.")
        sys.exit(1)
        
    shape = shape_obj.Shape
    
    # Task 2 - Part / Shape Hierarchy
    solids = shape.Solids
    shells = shape.Shells
    faces = shape.Faces
    edges = shape.Edges
    vertices = shape.Vertexes
    
    object_summary = {
        "document_objects": len(doc.Objects),
        "object_name": shape_obj.Name,
        "object_type": shape_obj.TypeId,
        "solids": len(solids),
        "shells": len(shells),
        "faces": len(faces),
        "edges": len(edges),
        "vertices": len(vertices)
    }

    # Task 3 - Global Geometry Properties
    bb = shape.BoundBox
    global_geometry = {
        "volume_mm3": shape.Volume,
        "surface_area_mm2": shape.Area,
        "center_of_mass": tuple_to_list(shape.CenterOfMass),
        "bounding_box": {
            "x_min": bb.XMin, "x_max": bb.XMax, "x_length": bb.XLength,
            "y_min": bb.YMin, "y_max": bb.YMax, "y_length": bb.YLength,
            "z_min": bb.ZMin, "z_max": bb.ZMax, "z_length": bb.ZLength
        }
    }

    # Task 4 & 8 - Face Inspection & Features
    faces_data = []
    feature_candidates = []
    faces_successfully_inspected = 0
    faces_with_inspection_errors = 0
    
    surface_types = {}
    
    for i, face in enumerate(faces):
        face_id = f"Face{i+1}"
        try:
            surf = face.Surface
            surf_type = type(surf).__name__ if surf else "Unknown"
            
            # Map FreeCAD types to common names
            if "Plane" in surf_type: mapped_type = "Plane"
            elif "Cylinder" in surf_type: mapped_type = "Cylinder"
            elif "Cone" in surf_type: mapped_type = "Cone"
            elif "Sphere" in surf_type: mapped_type = "Sphere"
            elif "Torus" in surf_type: mapped_type = "Torus"
            else: mapped_type = "Other"
            
            surface_types[mapped_type] = surface_types.get(mapped_type, 0) + 1
            
            f_bb = face.BoundBox
            face_info = {
                "face_id": face_id,
                "surface_type": mapped_type,
                "area_mm2": face.Area,
                "center_of_mass": tuple_to_list(face.CenterOfMass),
                "bounding_box": {
                    "x_length": f_bb.XLength, "y_length": f_bb.YLength, "z_length": f_bb.ZLength
                }
            }
            
            if mapped_type == "Cylinder":
                try:
                    face_info["radius_mm"] = surf.Radius
                    face_info["axis_direction"] = tuple_to_list(surf.Axis)
                    face_info["axis_location"] = tuple_to_list(surf.Center)
                    
                    feature_candidates.append({
                        "candidate_type": "CYLINDRICAL_FACE_CANDIDATE",
                        "source_face": face_id,
                        "radius_mm": face_info["radius_mm"],
                        "axis": face_info["axis_direction"],
                        "area_mm2": face_info["area_mm2"],
                        "interpretation": "cylindrical surface; engineering feature classification requires further context"
                    })
                except Exception as e:
                    pass
                    
            elif mapped_type == "Plane":
                try:
                    u, v = face.Surface.u0, face.Surface.v0
                    face_info["normal"] = tuple_to_list(face.normalAt(u, v))
                    
                    feature_candidates.append({
                        "candidate_type": "PLANAR_FACE_CANDIDATE",
                        "source_face": face_id,
                        "area_mm2": face_info["area_mm2"],
                        "normal": face_info["normal"],
                        "interpretation": "planar surface; could be a datum or boundary"
                    })
                except Exception as e:
                    pass
            elif mapped_type == "Cone":
                try:
                    face_info["radius_mm"] = surf.Radius # Base radius
                    face_info["semi_angle"] = surf.SemiAngle
                    face_info["axis_direction"] = tuple_to_list(surf.Axis)
                    face_info["axis_location"] = tuple_to_list(surf.Center)
                except Exception as e:
                    pass

            faces_data.append(face_info)
            faces_successfully_inspected += 1
            
        except Exception as e:
            faces_with_inspection_errors += 1
            faces_data.append({
                "face_id": face_id,
                "surface_type": "Other",
                "error": str(e)
            })

    # Task 5 & 8 - Edge Inspection
    edges_data = []
    curve_types = {}
    
    for i, edge in enumerate(edges):
        edge_id = f"Edge{i+1}"
        try:
            curve = edge.Curve
            c_type = type(curve).__name__ if curve else "Unknown"
            
            if "Line" in c_type: mapped_ctype = "Line"
            elif "Circle" in c_type: mapped_ctype = "Circle"
            elif "Ellipse" in c_type: mapped_ctype = "Ellipse"
            elif "BSpline" in c_type: mapped_ctype = "BSpline"
            elif "Bezier" in c_type: mapped_ctype = "Bezier"
            else: mapped_ctype = "Other"
            
            curve_types[mapped_ctype] = curve_types.get(mapped_ctype, 0) + 1
            
            edge_info = {
                "edge_id": edge_id,
                "curve_type": mapped_ctype,
                "length_mm": edge.Length
            }
            
            if mapped_ctype == "Circle":
                try:
                    edge_info["radius_mm"] = curve.Radius
                    edge_info["center"] = tuple_to_list(curve.Center)
                    
                    feature_candidates.append({
                        "candidate_type": "CIRCULAR_EDGE_CANDIDATE",
                        "source_edge": edge_id,
                        "radius_mm": edge_info["radius_mm"],
                        "center": edge_info["center"],
                        "interpretation": "circular edge; might indicate a hole boundary or fillet"
                    })
                except Exception:
                    pass
                    
            edges_data.append(edge_info)
        except Exception:
            edges_data.append({"edge_id": edge_id, "curve_type": "Other"})

    # Task 6 - Vertex Inspection
    vertices_data = []
    for i, v in enumerate(vertices):
        vertices_data.append({
            "vertex_id": f"Vertex{i+1}",
            "x": v.X, "y": v.Y, "z": v.Z
        })

    # Task 9 - Symmetry / Relationship Observations
    relationships = []
    
    radii_groups = {}
    for f in faces_data:
        if f.get("surface_type") == "Cylinder" and "radius_mm" in f:
            r = round(f["radius_mm"], 3)
            if r not in radii_groups: radii_groups[r] = []
            radii_groups[r].append(f["face_id"])
            
    for r, f_ids in radii_groups.items():
        if len(f_ids) > 1:
            relationships.append({
                "type": "IDENTICAL_RADII",
                "radius_mm": r,
                "faces": f_ids,
                "tolerance": 0.001
            })

    normal_groups = {}
    for f in faces_data:
        if f.get("surface_type") == "Plane" and "normal" in f:
            nx, ny, nz = f["normal"]
            n = (round(nx, 2), round(ny, 2), round(nz, 2))
            n_opp = (-n[0], -n[1], -n[2])
            
            found = False
            for k in normal_groups:
                if k == n or k == n_opp:
                    normal_groups[k].append(f["face_id"])
                    found = True
                    break
            if not found:
                normal_groups[n] = [f["face_id"]]
                
    for n, f_ids in normal_groups.items():
        if len(f_ids) > 1:
            relationships.append({
                "type": "PARALLEL_PLANES",
                "normal": list(n),
                "faces": f_ids,
                "tolerance": 0.01
            })

    # Task 10 - Machine-Readable Report
    report = {
        "metadata": {
            "timestamp": "STATIC_FOR_DETERMINISM", 
            "generator": "A1_step_geometry_inspection"
        },
        "input_file": step_path,
        "FreeCAD_version": ".".join(str(v) for v in FreeCAD.Version()[:3]),
        "object_summary": object_summary,
        "global_geometry": global_geometry,
        "solids": object_summary["solids"],
        "faces": faces_data,
        "edges": edges_data,
        "vertices": vertices_data,
        "feature_candidates": feature_candidates,
        "relationships": relationships,
        "validation_summary": {
            "faces_successfully_inspected": faces_successfully_inspected,
            "faces_with_inspection_errors": faces_with_inspection_errors,
            "surface_types": surface_types,
            "curve_types": curve_types
        }
    }
    
    out_dir = os.path.join(base, "..", "reports")
    os.makedirs(out_dir, exist_ok=True)
    json_path = os.path.join(out_dir, "step_geometry_report.json")
    with open(json_path, "w") as f:
        json.dump(report, f, indent=2)

    # Task 11 - Human-Readable Report
    md_content = f"""# Sprint A1: STEP Geometry Inspection Report

## 1. Input
- **File**: {os.path.basename(step_path)}
- **Path**: `{step_path}`

## 2. FreeCAD Environment
- **Version**: {report["FreeCAD_version"]}

## 3. Object Hierarchy
- **Objects in Document**: {object_summary['document_objects']}
- **Solids**: {object_summary['solids']}
- **Shells**: {object_summary['shells']}
- **Faces**: {object_summary['faces']}
- **Edges**: {object_summary['edges']}
- **Vertices**: {object_summary['vertices']}

## 4. Global Geometry
- **Volume**: {global_geometry['volume_mm3']:.4f} mm³
- **Surface Area**: {global_geometry['surface_area_mm2']:.4f} mm²
- **Center of Mass**: [{', '.join(f"{v:.4f}" for v in global_geometry['center_of_mass'])}]
- **Bounding Box**: {global_geometry['bounding_box']['x_length']:.3f} × {global_geometry['bounding_box']['y_length']:.3f} × {global_geometry['bounding_box']['z_length']:.3f} mm

## 5. Surface Breakdown
| Surface Type | Count |
|--------------|-------|
"""
    for stype, count in surface_types.items():
        md_content += f"| {stype} | {count} |\n"
        
    md_content += f"""
## 6. Curve Breakdown
| Curve Type | Count |
|------------|-------|
"""
    for ctype, count in curve_types.items():
        md_content += f"| {ctype} | {count} |\n"

    md_content += """
## 7. Candidate Engineering Features
*Note: A geometric surface is not automatically an engineering feature. Further context is required.*
"""
    for cand in feature_candidates[:10]:
        md_content += f"- **{cand['candidate_type']}** on {cand.get('source_face') or cand.get('source_edge')}: {cand.get('interpretation')}\n"
    if len(feature_candidates) > 10:
        md_content += f"- ... and {len(feature_candidates) - 10} more. See JSON for full details.\n"

    md_content += """
## 8. Simple Geometric Relationships
"""
    for rel in relationships[:10]:
        md_content += f"- **{rel['type']}**: {rel['faces']} (Tolerance: {rel['tolerance']})\n"
    if len(relationships) > 10:
        md_content += f"- ... and {len(relationships) - 10} more.\n"

    md_content += """
## 9. Engineering Limitations
- STEP geometry does not automatically provide all original design intent.
- A geometric surface is not automatically an engineering feature.
- A cylinder is not automatically a hole.
- A plane is not automatically a datum.
- Feature recognition requires geometric context.
- Later manufacturing interpretation will require additional logic.
- Sheet-metal interpretation will require additional work.

## 10. Next Steps (A2)
- Based on raw geometry, A2 should implement bounding-box-based stock definition or initial datum-plane suggestions.
"""

    md_path = os.path.join(out_dir, "step_geometry_report.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_content)
        
    print("SUCCESS: Inspection complete. Reports generated.")

if __name__ == "__main__":
    analyze_geometry()
