import os
import sys

def run():
    base = r"c:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\sprints\A3_manufacturing_geometry_observations\scripts\extract_observations.py"
    with open(base, "r") as f:
        content = f.read()

    # Replacement 1: MAJOR_THICKNESS_OBSERVATION -> PARALLEL_PLANE_SEPARATION_OBSERVATION
    content = content.replace('"observation_type": "MAJOR_THICKNESS_OBSERVATION"', '"observation_type": "PARALLEL_PLANE_SEPARATION_OBSERVATION"')

    # Replacement 2: Adding Boss, Stepped, Raw Cylinder, Coaxial, Equal Diameter
    target_str = """    for feat in a2_features:
        if feat["feature_type"] == "THROUGH_HOLE_CANDIDATE":
            observations.append({
                "observation_type": "THROUGH_HOLE_GEOMETRIC_OBSERVATION",
                "parameters": {
                    "radius_mm": feat["geometric_evidence"]["radius_mm"],
                    "source_faces": feat["source_faces"]
                },
                "evidence": "Passed A2 topological requirements (subtractive, 2 planar bounding faces).",
                "limitations": "Does not define tolerance, fit, or necessary drilling process."
            })"""

    replacement_str = """    for feat in a2_features:
        if feat["feature_type"] == "THROUGH_HOLE_CANDIDATE":
            observations.append({
                "observation_type": "THROUGH_HOLE_GEOMETRIC_OBSERVATION",
                "parameters": {
                    "radius_mm": feat["geometric_evidence"]["radius_mm"],
                    "diameter_mm": feat["geometric_evidence"]["radius_mm"] * 2,
                    "source_faces": feat["source_faces"]
                },
                "evidence": "Passed A2 topological requirements (subtractive, 2 planar bounding faces).",
                "limitations": "Does not define tolerance, fit, or necessary drilling process."
            })
        elif feat["feature_type"] == "BOSS_CANDIDATE":
            observations.append({
                "observation_type": "BOSS_GEOMETRIC_OBSERVATION",
                "parameters": {
                    "radius_mm": feat["geometric_evidence"]["radius_mm"],
                    "diameter_mm": feat["geometric_evidence"]["radius_mm"] * 2,
                    "source_faces": feat["source_faces"],
                    "base_plane": feat["geometric_evidence"]["base_plane"],
                    "top_plane": feat["geometric_evidence"]["top_plane"]
                },
                "evidence": "Passed A2 topological requirements (additive, bounding planes).",
                "limitations": "Does not define if it should be milled or turned."
            })
        elif feat["feature_type"] == "STEPPED_CYLINDRICAL_REGION_CANDIDATE":
            observations.append({
                "observation_type": "STEPPED_DIAMETER_OBSERVATION",
                "parameters": {
                    "radii_mm": feat["geometric_evidence"]["radii"],
                    "source_faces": feat["source_faces"]
                },
                "evidence": "Passed A2 topological requirements (coaxial additive cylinders).",
                "limitations": "Does not classify as a turned part automatically."
            })

    # Cylindrical Group Analysis
    cylindrical_faces = []
    for i, face in enumerate(faces):
        face_id = f"Face{i+1}"
        surf = face.Surface
        if "Cylinder" in type(surf).__name__:
            r = surf.Radius
            axis_dir = FreeCAD.Vector(surf.Axis)
            axis_pt = FreeCAD.Vector(surf.Center)
            canon_dir, canon_pt = get_cylinder_axis_canonical(axis_dir, axis_pt)
            cylindrical_faces.append({
                "face_id": face_id,
                "radius_mm": r,
                "canon_dir": canon_dir,
                "canon_pt": canon_pt
            })
            observations.append({
                "observation_type": "CYLINDRICAL_DIAMETER_OBSERVATION",
                "parameters": {
                    "source_faces": [face_id],
                    "radius_mm": r,
                    "diameter_mm": r * 2,
                    "axis_direction": tuple_to_list(canon_dir)
                },
                "evidence": "Raw cylindrical surface found in BRep.",
                "limitations": "May be a partial arc (fillet) rather than a full 360 degree cylinder."
            })
            
    # Group coaxial cylinders
    coaxial_groups = []
    for cyl in cylindrical_faces:
        found = False
        for g in coaxial_groups:
            g_dir = g["canon_dir"]
            g_pt = g["canon_pt"]
            if abs(abs(g_dir.dot(cyl["canon_dir"])) - 1.0) < 1e-4:
                vec = cyl["canon_pt"] - g_pt
                cross = vec.cross(g_dir)
                if cross.Length < 1e-4:
                    g["faces"].append(cyl["face_id"])
                    found = True
                    break
        if not found:
            coaxial_groups.append({
                "canon_dir": cyl["canon_dir"],
                "canon_pt": cyl["canon_pt"],
                "faces": [cyl["face_id"]]
            })
            
    for g in coaxial_groups:
        if len(g["faces"]) > 1:
            observations.append({
                "observation_type": "COAXIAL_GROUP",
                "parameters": {
                    "source_faces": g["faces"],
                    "axis_direction": tuple_to_list(g["canon_dir"])
                },
                "evidence": "Multiple cylindrical faces share colinear axis (tol 1e-4).",
                "limitations": "Does not imply these form a single manufacturing feature."
            })
            
    # Equal Diameter Groups
    diameter_groups = {}
    for cyl in cylindrical_faces:
        r = round(cyl["radius_mm"], 4)
        if r not in diameter_groups:
            diameter_groups[r] = []
        diameter_groups[r].append(cyl["face_id"])
    for r, f_list in diameter_groups.items():
        if len(f_list) > 1:
            observations.append({
                "observation_type": "EQUAL_DIAMETER_GROUP",
                "parameters": {
                    "source_faces": f_list,
                    "radius_mm": r,
                    "diameter_mm": r * 2
                },
                "evidence": f"Multiple cylindrical faces share radius {r} (tol 1e-4).",
                "limitations": "Does not imply identical hole types or functional equivalence."
            })"""

    content = content.replace(target_str, replacement_str)

    # Need to update main() report generation.
    report_target = """    md += "- Bounding boxes are NOT automatically stock dimensions. They are global extrema.\\n"
    md += "- Parallel plane thicknesses are NOT automatically sheet metal thicknesses. They are geometric separations.\\n"
"""
    report_replacement = """    md += "- Bounding boxes are NOT automatically stock dimensions. They are global extrema.\\n"
    md += "- Parallel plane separations are NOT automatically sheet metal thicknesses. They are geometric separations.\\n"

    md += "## 6. Geometric Facts vs Observations vs Decisions\\n"
    md += "- **LEVEL 1 (Fact)**: CYLINDRICAL_DIAMETER_OBSERVATION (A cylinder exists with radius R).\\n"
    md += "- **LEVEL 2 (Observation)**: THROUGH_HOLE_GEOMETRIC_OBSERVATION (The cylinder is bounded by two planes and is subtractive).\\n"
    md += "- **LEVEL 3 (Decision)**: NOT PRESENT. We do NOT output drill sizes, tolerances, or datums.\\n"
"""
    content = content.replace(report_target, report_replacement)

    with open(base, "w") as f:
        f.write(content)

if __name__ == "__main__":
    run()
