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

class DeterministicRenderer:
    def __init__(self, spec_path, part_fcstd_path, output_fcstd_path, validation_report_path):
        self.spec_path = spec_path
        self.part_fcstd_path = part_fcstd_path
        self.output_fcstd_path = output_fcstd_path
        self.validation_report_path = validation_report_path
        
        self.spec = None
        self.doc = None
        self.part_feat = None
        self.page = None
        
        self.views = {} # semantic_id -> FreeCAD TechDraw View object
        self.semantic_resolution_cache = {} # semantic_id -> {"status": "", "implementation_reference": ""}
        
        # TechDraw resets view.X/Y to page centre on the first recompute.
        # Store desired positions here and re-apply them after that recompute.
        self._view_desired_positions = {}  # vid -> (X, Y)
        self._dim_desired_positions = {}   # dim_id -> (X, Y)

        self.validation_results = []
        
    def load_spec(self):
        with open(self.spec_path, 'r') as f:
            self.spec = json.load(f)
            
    def validate_spec(self):
        # Extremely basic validation, since A6 already validated it
        if "metadata" not in self.spec or "views" not in self.spec:
            raise ValueError("Invalid DrawingSpec format")
            
    def load_model(self):
        import FreeCAD
        import Part
        ext = os.path.splitext(self.part_fcstd_path)[1].lower()
        if ext in (".step", ".stp"):
            self.doc = FreeCAD.newDocument("ModelFromSTEP")
            Part.insert(self.part_fcstd_path, self.doc.Name)
            self.doc.recompute()
        else:
            self.doc = FreeCAD.openDocument(self.part_fcstd_path)
            
        # Find the main Part Feature
        for obj in self.doc.Objects:
            if hasattr(obj, "Shape") and obj.Shape.isValid():
                self.part_feat = obj
                break
        if not self.part_feat:
            raise RuntimeError("Could not find valid Part::Feature in source document")
            
    def resolve_semantic_references(self):
        # We perform spatial queries on the part shape to find vertices and edges.
        shape = self.part_feat.Shape
        bb = shape.BoundBox
        
        vertices = []
        for i, v in enumerate(shape.Vertexes):
            vertices.append((f"Vertex{i+1}", v.Point.x, v.Point.y, v.Point.z))
            
        v_xmin = [v for v in vertices if abs(v[1] - bb.XMin) < 1e-4]
        v_xmax = [v for v in vertices if abs(v[1] - bb.XMax) < 1e-4]
        v_ymin = [v for v in vertices if abs(v[2] - bb.YMin) < 1e-4]
        v_ymax = [v for v in vertices if abs(v[2] - bb.YMax) < 1e-4]
        v_zmax = [v for v in vertices if abs(v[3] - bb.ZMax) < 1e-4]
        v_zmin = [v for v in vertices if abs(v[3] - bb.ZMin) < 1e-4]

        # Helper to safely select an extrema pair sharing orthogonal coordinates
        def safe_orthogonal_extrema_resolve(vmin_list, vmax_list, axis1_idx, axis2_idx):
            if not vmin_list or not vmax_list:
                return {"status": "UNRESOLVED"}
            
            # Find candidate pairs that share both orthogonal coordinates
            matched_pairs = []
            for v1 in vmin_list:
                for v2 in vmax_list:
                    if abs(v1[axis1_idx] - v2[axis1_idx]) < 1e-4 and abs(v1[axis2_idx] - v2[axis2_idx]) < 1e-4:
                        matched_pairs.append((v1, v2))
                        
            if matched_pairs:
                # Deterministic selection: prefer the top-most visible face (max Z) then min secondary axis
                matched_pairs.sort(key=lambda p: (-p[0][axis2_idx], p[0][axis1_idx]))
                best_pair = matched_pairs[0]
                return {
                    "status": "RESOLVED",
                    "method": "Orthogonal BoundingBox extrema pair (matched orthogonal coordinates)",
                    "implementation_reference": (best_pair[0][0], best_pair[1][0])
                }
            
            # Fallback to single secondary-axis sort if no exact collinear pair exists
            vmin_sorted = sorted(vmin_list, key=lambda v: v[axis1_idx])
            vmax_sorted = sorted(vmax_list, key=lambda v: v[axis1_idx])
            return {
                "status": "RESOLVED",
                "method": f"BoundingBox extrema search (deterministic min-sort on axis {axis1_idx})",
                "implementation_reference": (vmin_sorted[0][0], vmax_sorted[0][0])
            }

        self.semantic_resolution_cache["OVERALL_BOUNDING_DIMENSION_X"] = safe_orthogonal_extrema_resolve(v_xmin, v_xmax, 2, 3) # match Y and Z
        self.semantic_resolution_cache["OVERALL_BOUNDING_DIMENSION_Y"] = safe_orthogonal_extrema_resolve(v_ymin, v_ymax, 1, 3) # match X and Z
        self.semantic_resolution_cache["OVERALL_BOUNDING_DIMENSION_Z"] = safe_orthogonal_extrema_resolve(v_zmin, v_zmax, 1, 2) # match X and Y
            
        # POCKET bounding is not automated in our simplified A7 resolver
        self.semantic_resolution_cache["POCKET_BOUNDING_X"] = {"status": "UNRESOLVED"}
        self.semantic_resolution_cache["POCKET_BOUNDING_Y"] = {"status": "UNRESOLVED"}
        self.semantic_resolution_cache["POCKET_BOUNDING_Z"] = {"status": "UNRESOLVED"}
        
        # Resolve Holes. 
        hole_edges = []
        for i, edge in enumerate(shape.Edges):
            if type(edge.Curve).__name__ == "Circle":
                hole_edges.append((f"Edge{i+1}", edge.Curve.Radius, edge.Curve.Center))
                
        # Resolve HOLE-H1 (Expects D=10, R=5)
        h1_candidates = [e for e in hole_edges if abs(e[1] - 5.0) < 1e-4]
        
        if len(h1_candidates) == 0:
            self.semantic_resolution_cache["HOLE-H1"] = {"status": "UNRESOLVED"}
        elif len(h1_candidates) == 1:
            self.semantic_resolution_cache["HOLE-H1"] = {
                "status": "RESOLVED",
                "method": "Cylindrical radius filter for D=10 (Unique match)",
                "implementation_reference": (h1_candidates[0][0],)
            }
        else:
            # Because DrawingSpec doesn't currently contain the spatial center of HOLE-H1,
            # we cannot safely distinguish between multiple D=10 holes.
            self.semantic_resolution_cache["HOLE-H1"] = {
                "status": "AMBIGUOUS",
                "method": "Cylindrical radius filter for D=10 (Multiple candidates found)",
                "evidence": f"Found {len(h1_candidates)} identical holes. Spatial context required."
            }
            
        # Explicit test for nonexistent hole
        self.semantic_resolution_cache["HOLE-NONEXISTENT"] = {"status": "UNRESOLVED"}

    def create_page(self):
        import TechDraw
        self.page = self.doc.addObject('TechDraw::DrawPage', 'Page')
        
        # Setup template — check repository A4 template first
        template = self.doc.addObject('TechDraw::DrawSVGTemplate', 'Template')
        template_path = ""
        
        script_dir = os.path.dirname(os.path.abspath(__file__))
        repo_template = os.path.abspath(os.path.join(script_dir, "..", "templates", "A4_Landscape_MVP.svg"))
        if os.path.exists(repo_template):
            template_path = repo_template
        else:
            for cand in FREECAD_BIN_CANDIDATES:
                parent = os.path.dirname(cand)
                for t_name in ["Default_Template_A4_Landscape.svg", "A4_Landscape_blank.svg"]:
                    tp = os.path.join(parent, "data", "Mod", "TechDraw", "Templates", t_name)
                    if os.path.exists(tp):
                        template_path = tp
                        break
                if template_path:
                    break
                
        if template_path:
            template.Template = template_path
        self.page.Template = template
        
    def create_views(self):
        import TechDraw
        for vspec in self.spec.get("views", []):
            vid = vspec["view_id"]
            direction = tuple(vspec["direction"])
            
            view_obj = self.doc.addObject('TechDraw::DrawViewPart', f'View_{vid}')
            view_obj.Source = [self.part_feat]
            view_obj.Direction = direction
            view_obj.Label = f"View_{vid}"
            view_obj.Caption = f"{vid} VIEW"
            
            # Position view in the left drawing area, clear of the title block.
            # A4 Landscape page: 297 x 210 mm (TechDraw Y-up from bottom).
            # Title block occupies X=157..282, Y=15..50 (bottom-right corner).
            # Available drawing area (left of title block): X=15..157, centre = 86.
            # Part is 120 x 80 mm at scale 1:1; centred at X=86 it spans X=26..146
            # (11 mm clear of title block left edge at X=157).
            # Y=130: part spans Y=90..170, leaving 40 mm of margin below (Y=90)
            # for the dimension line at Y=70 and 20 mm above the title block top (Y=50).
            #
            # NOTE: FreeCAD TechDraw overrides these values to the page centre
            # (148.5, 105) on the first recompute.  We store the desired values
            # in self._view_desired_positions and re-apply them in save_fcstd()
            # after that first recompute (the second assignment persists).
            _vx, _vy = 86.0, 130.0
            view_obj.X = _vx
            view_obj.Y = _vy
            view_obj.Scale = 1.0
            self._view_desired_positions[vid] = (_vx, _vy)
            
            self.page.addView(view_obj)
            self.views[vid] = view_obj
            
            self.validation_results.append({
                "requirement_id": f"VIEW_{vid}",
                "expected": f"Direction {direction}",
                "observed": f"View created with direction {view_obj.Direction}",
                "status": "PASS",
                "source": "A6 DrawingSpec"
            })
            
    def create_dimensions(self):
        import TechDraw
        for dim_spec in self.spec.get("dimensions", []):
            did = dim_spec["dimension_id"]
            semantic = dim_spec["source_reference"]["semantic"]
            tv_id = dim_spec["target_view"]
            
            resolution = self.semantic_resolution_cache.get(semantic, {"status": "UNRESOLVED"})
            
            if resolution["status"] != "RESOLVED":
                self.validation_results.append({
                    "requirement_id": did,
                    "expected": dim_spec["expected_value"],
                    "observed": f"Semantic ref '{semantic}' unresolved",
                    "status": "UNRESOLVED",
                    "source": semantic
                })
                continue
                
            if tv_id not in self.views:
                continue
                
            view_obj = self.views[tv_id]
            dim_obj = self.doc.addObject('TechDraw::DrawViewDimension', did)
            dim_obj.Type = "Distance"
            
            impl_refs = resolution["implementation_reference"]
            if len(impl_refs) == 2:
                # Bind both 3D BRep features and 2D view references
                dim_obj.References3D = [(self.part_feat, impl_refs[0]), (self.part_feat, impl_refs[1])]
                dim_obj.References2D = [(view_obj, impl_refs[0]), (view_obj, impl_refs[1])]
                
                # Place dimension label below the part, inside the drawing area.
                # In FreeCAD TechDraw, dim_obj.X and dim_obj.Y are relative offsets to the
                # parent view center. Setting X=0.0 centers the dimension text horizontally
                # on the view (X=86.0), and Y=-60.0 places it 60 mm below view center
                # (page Y=70.0, which is 20 mm below part bottom at Y=90 and 20 mm above
                # title block top at Y=50).
                if semantic == "OVERALL_BOUNDING_DIMENSION_X":
                    _dx, _dy = 0.0, -60.0
                    dim_obj.X = _dx
                    dim_obj.Y = _dy
                    self._dim_desired_positions[did] = (_dx, _dy)
            elif len(impl_refs) == 1:
                dim_obj.References2D = [(view_obj, impl_refs[0])]
                
            self.page.addView(dim_obj)
            
            self.validation_results.append({
                "requirement_id": did,
                "expected": dim_spec["expected_value"],
                "observed": "Attached successfully",
                "status": "NOT_VERIFIED", # numerical check requires GUI
                "source": semantic,
                "implementation_reference": list(impl_refs)
            })

    def create_callouts(self):
        import TechDraw
        for call_spec in self.spec.get("callouts", []):
            cid = call_spec["callout_id"]
            feat_id = call_spec["feature_id"]
            tv_id = call_spec["target_view"]
            
            resolution = self.semantic_resolution_cache.get(feat_id, {"status": "UNRESOLVED"})
            
            if resolution["status"] != "RESOLVED":
                self.validation_results.append({
                    "requirement_id": cid,
                    "expected": call_spec["displayed_text"],
                    "observed": f"Feature ref '{feat_id}' unresolved",
                    "status": "UNRESOLVED",
                    "source": feat_id
                })
                continue
                
            if tv_id not in self.views:
                continue
                
            view_obj = self.views[tv_id]
            dim_obj = self.doc.addObject('TechDraw::DrawViewDimension', cid)
            dim_obj.Type = "Diameter"
            
            impl_refs = resolution["implementation_reference"]
            if len(impl_refs) == 1:
                dim_obj.References2D = [(view_obj, impl_refs[0])]
            
            self.page.addView(dim_obj)
            
            self.validation_results.append({
                "requirement_id": cid,
                "expected": call_spec["displayed_text"],
                "observed": "Attached successfully",
                "status": "NOT_VERIFIED",
                "source": feat_id,
                "implementation_reference": list(impl_refs)
            })

    def populate_title_block(self):
        tb = self.spec.get("title_block", {})
        meta = self.spec.get("metadata", {})
        
        # Populate editable SVG template fields if supported
        if hasattr(self, "page") and self.page and hasattr(self.page, "Template") and self.page.Template:
            tmpl = self.page.Template
            if hasattr(tmpl, "setEditFieldContent"):
                field_mappings = {
                    "part_name": str(tb.get("part_name", meta.get("part_name", "A4_Prototype_Reference_Plate"))),
                    "drawing_number": str(tb.get("drawing_number", "DWG-A8-001")),
                    "revision": str(tb.get("revision", "B")),
                    "units": str(meta.get("units", "mm")),
                    "scale": str(meta.get("scale", "1:1")),
                    "status": "PROTOTYPE"
                }
                for k, v in field_mappings.items():
                    if v:
                        try:
                            tmpl.setEditFieldContent(k, v)
                        except Exception:
                            pass

        for req in self.spec.get("validation_requirements", {}).get("required_title_block_fields", []):
            if req in tb:
                self.validation_results.append({
                    "requirement_id": f"TB_{req}",
                    "expected": "Present",
                    "observed": str(tb[req]),
                    "status": "PASS",
                    "source": "DrawingSpec"
                })
            else:
                self.validation_results.append({
                    "requirement_id": f"TB_{req}",
                    "expected": "Present",
                    "observed": "Missing",
                    "status": "FAIL",
                    "source": "DrawingSpec"
                })

    def save_fcstd(self):
        import TechDraw

        # First recompute — FreeCAD finalises the document and typically resets
        # new DrawViewPart objects to the page centre (148.5, 105.0).
        self.doc.recompute()

        # Re-apply desired view positions now that the first recompute has run.
        # The second assignment is honoured by FreeCAD and persists on save.
        for vid, (vx, vy) in self._view_desired_positions.items():
            view_obj = self.views.get(vid)
            if view_obj:
                view_obj.X = vx
                view_obj.Y = vy

        # Re-apply dimension label positions relative to the now-correct view positions.
        for did, (dx, dy) in self._dim_desired_positions.items():
            dim_obj = self.doc.getObject(did)
            if dim_obj:
                dim_obj.X = dx
                dim_obj.Y = dy

        # Second recompute to apply the updated positions.
        self.doc.recompute()

        self.doc.saveAs(self.output_fcstd_path)
        try:
            if self.page:
                dxf_path = os.path.splitext(self.output_fcstd_path)[0] + ".dxf"
                TechDraw.writeDXFPage(self.page, dxf_path)
        except Exception:
            pass
        
    def validate_rendered_drawing(self):
        with open(self.validation_report_path, "w") as f:
            json.dump({"render_validation": self.validation_results}, f, indent=2)

    def execute(self):
        self.load_spec()
        self.validate_spec()
        self.load_model()
        self.resolve_semantic_references()
        self.create_page()
        self.create_views()
        self.create_dimensions()
        self.create_callouts()
        self.populate_title_block()
        self.save_fcstd()
        self.validate_rendered_drawing()

if __name__ == "__main__":
    if not setup_freecad_path():
        print("FAIL: FreeCAD path not found")
        sys.exit(1)
        
    if len(sys.argv) < 5:
        print("Usage: python renderer.py <spec.json> <input.FCStd> <output.FCStd> <report.json>")
        sys.exit(1)
        
    r = DeterministicRenderer(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
    r.execute()
    print(f"SUCCESS: Rendered {sys.argv[3]}")
