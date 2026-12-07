"""
drawing_preview.py — Sprint A10: headless full-sheet drawing output
====================================================================

FreeCAD TechDraw can only export a full sheet (template + title block +
views) to PDF/SVG from the GUI. Headless, it exports the views and
dimensions to DXF but drops the template.

This module rebuilds the complete sheet from:
  * the renderer's DXF (views, hidden/visible edges, dimensions, arrows, text),
  * the A4 SVG template (frame + title block),
  * the populated title-block values and drawing notes,
and writes it as SVG, PDF and PNG.

Runs under system Python. Requires `ezdxf`; PDF/PNG additionally require
`matplotlib`. Missing libraries degrade gracefully (status reported).

Both coordinate systems are A4 landscape in millimetres: DXF is Y-up
(TechDraw page coordinates), the SVG template is Y-down.
"""

import os
import re
import xml.etree.ElementTree as ET

PAGE_W, PAGE_H = 297.0, 210.0
FREECAD_NS = "https://www.freecad.org/wiki/index.php?title=Svg_Namespace"
SVG_NS = "http://www.w3.org/2000/svg"
FLATTEN_SAGITTA = 0.02  # mm chord error when flattening curves


def _clean_text(text):
    text = text or ""
    # Undo UTF-8 bytes decoded as cp1252 (FreeCAD declares ANSI_1252 but writes UTF-8).
    try:
        repaired = text.encode("cp1252").decode("utf-8")
        if repaired != text:
            text = repaired
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    # DXF control codes, and U+2300 which many fonts lack: render as Ø.
    for code in ("%%c", "%%C", "⌀"):
        text = text.replace(code, "Ø")
    return text.replace("%%d", "°").replace("%%p", "±")


# ----------------------------------------------------------------------
# DXF -> primitives
# ----------------------------------------------------------------------

def _entity_primitives(e, out, skip_texts):
    t = e.dxftype()
    if t in ("DIMENSION", "INSERT"):
        layer_kind = "dim" if t == "DIMENSION" else "geom"
        sub = []
        for v in e.virtual_entities():
            _entity_primitives(v, sub, set())
        for p in sub:
            p.setdefault("kind", layer_kind)
            if t == "DIMENSION":
                p["kind"] = "dim"
        out.extend(sub)
    elif t == "LINE":
        s, en = e.dxf.start, e.dxf.end
        out.append({"type": "poly", "pts": [(s.x, s.y), (en.x, en.y)], "closed": False})
    elif t in ("CIRCLE", "ARC", "ELLIPSE", "SPLINE"):
        pts = [(p.x, p.y) for p in e.flattening(FLATTEN_SAGITTA)]
        if len(pts) >= 2:
            out.append({"type": "poly", "pts": pts, "closed": t == "CIRCLE"})
    elif t in ("LWPOLYLINE", "POLYLINE"):
        pts = [(p[0], p[1]) for p in (e.get_points("xy") if t == "LWPOLYLINE" else e.points())]
        if len(pts) >= 2:
            out.append({"type": "poly", "pts": pts, "closed": bool(e.closed if t == "LWPOLYLINE" else e.is_closed)})
    elif t in ("SOLID", "TRACE"):
        pts = [(e.dxf.vtx0.x, e.dxf.vtx0.y), (e.dxf.vtx1.x, e.dxf.vtx1.y),
               (e.dxf.vtx3.x, e.dxf.vtx3.y), (e.dxf.vtx2.x, e.dxf.vtx2.y)]
        out.append({"type": "poly", "pts": pts, "closed": True, "fill": True})
    elif t == "TEXT":
        text = e.dxf.text
        if text in skip_texts:
            return
        halign = e.dxf.get("halign", 0)
        valign = e.dxf.get("valign", 0)
        pos = e.dxf.align_point if (halign or valign) and e.dxf.hasattr("align_point") else e.dxf.insert
        out.append({
            "type": "text", "x": pos.x, "y": pos.y, "text": _clean_text(text),
            "size": float(e.dxf.get("height", 2.5)), "rotation": float(e.dxf.get("rotation", 0.0)),
            "halign": {0: "left", 1: "center", 2: "right", 4: "center"}.get(halign, "left"),
            "valign": {0: "baseline", 1: "bottom", 2: "center", 3: "top"}.get(valign, "baseline"),
        })
    elif t == "MTEXT":
        text = e.plain_text()
        if text in skip_texts:
            return
        out.append({
            "type": "text", "x": e.dxf.insert.x, "y": e.dxf.insert.y, "text": _clean_text(text),
            "size": float(e.dxf.get("char_height", 2.5)), "rotation": float(e.dxf.get("rotation", 0.0)),
            "halign": "left", "valign": "top",
        })


def dxf_primitives(dxf_path, skip_texts=()):
    import ezdxf
    doc = ezdxf.readfile(dxf_path)
    prims = []
    for e in doc.modelspace():
        sub = []
        try:
            _entity_primitives(e, sub, set(skip_texts))
        except Exception:
            continue  # unsupported entity: skip rather than abort the preview
        for p in sub:
            p.setdefault("kind", "geom")
        prims.extend(sub)
    return prims


# ----------------------------------------------------------------------
# Template handling
# ----------------------------------------------------------------------

def _filled_template_root(template_path, fields):
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("freecad", FREECAD_NS)
    tree = ET.parse(template_path)
    root = tree.getroot()
    for el in root.iter(f"{{{SVG_NS}}}text"):
        key = el.get(f"{{{FREECAD_NS}}}editable")
        if key and key in fields:
            tspans = list(el)
            if tspans:
                tspans[0].text = str(fields[key])
            else:
                el.text = str(fields[key])
    return root


def _template_elements(root):
    """Yield simple drawable dicts from the template (rect, line, text) in SVG (Y-down) coords."""
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag == "rect":
            yield {"type": "rect", "x": float(el.get("x", 0)), "y": float(el.get("y", 0)),
                   "w": float(el.get("width", 0)), "h": float(el.get("height", 0)),
                   "lw": float(el.get("stroke-width", 0.35))}
        elif tag == "line":
            yield {"type": "line", "x1": float(el.get("x1")), "y1": float(el.get("y1")),
                   "x2": float(el.get("x2")), "y2": float(el.get("y2")),
                   "lw": float(el.get("stroke-width", 0.35))}
        elif tag == "text":
            content = "".join(el.itertext()).strip()
            if content:
                yield {"type": "text", "x": float(el.get("x")), "y": float(el.get("y")), "text": content,
                       "size": float(el.get("font-size", 3.0)), "bold": el.get("font-weight") == "bold",
                       "color": el.get("fill", "#000000")}


# ----------------------------------------------------------------------
# Writers
# ----------------------------------------------------------------------

def _esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def write_svg(prims, template_root, notes, notes_anchor, out_path):
    body = ET.tostring(template_root, encoding="unicode")
    # Strip the outer <svg ...> wrapper of the template; keep its children.
    inner = re.sub(r"^<svg[^>]*>", "", body.strip())
    inner = re.sub(r"</svg>\s*$", "", inner)

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="{SVG_NS}" xmlns:freecad="{FREECAD_NS}" width="{PAGE_W}mm" height="{PAGE_H}mm" '
        f'viewBox="0 0 {PAGE_W} {PAGE_H}" version="1.1">',
        f'<rect x="0" y="0" width="{PAGE_W}" height="{PAGE_H}" fill="#ffffff"/>',
        inner,
        '<g id="drawing" fill="none" stroke="#000000" stroke-linecap="round" stroke-linejoin="round">',
    ]
    for p in prims:
        if p["type"] == "poly":
            pts = " ".join(f"{x:.3f},{PAGE_H - y:.3f}" for x, y in p["pts"])
            lw = 0.18 if p.get("kind") == "dim" else 0.35
            if p.get("fill"):
                parts.append(f'<polygon points="{pts}" fill="#000000" stroke="#000000" stroke-width="0.05"/>')
            elif p.get("closed"):
                parts.append(f'<polygon points="{pts}" stroke-width="{lw}"/>')
            else:
                parts.append(f'<polyline points="{pts}" stroke-width="{lw}"/>')
    parts.append("</g>")
    parts.append('<g id="text" font-family="Arial, Helvetica, sans-serif" fill="#000000" stroke="none">')
    for p in prims:
        if p["type"] != "text":
            continue
        anchor = {"left": "start", "center": "middle", "right": "end"}[p["halign"]]
        baseline = {"baseline": "alphabetic", "bottom": "text-after-edge", "center": "central", "top": "hanging"}[p["valign"]]
        x, y = p["x"], PAGE_H - p["y"]
        rot = f' transform="rotate({-p["rotation"]:.2f} {x:.3f} {y:.3f})"' if p["rotation"] else ""
        parts.append(f'<text x="{x:.3f}" y="{y:.3f}" font-size="{p["size"]:.2f}" text-anchor="{anchor}" '
                     f'dominant-baseline="{baseline}"{rot}>{_esc(p["text"])}</text>')
    if notes:
        nx, ny = notes_anchor
        for i, line in enumerate(notes):
            weight = ' font-weight="bold"' if i == 0 else ""
            parts.append(f'<text x="{nx:.1f}" y="{ny + i * 4.0:.1f}" font-size="2.6"{weight}>{_esc(line)}</text>')
    parts.append("</g></svg>")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    return out_path


def write_matplotlib(prims, template_root, notes, notes_anchor, pdf_path, png_path, dpi=200):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon, Rectangle

    mm = 1 / 25.4
    fig = plt.figure(figsize=(PAGE_W * mm, PAGE_H * mm))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, PAGE_W)
    ax.set_ylim(0, PAGE_H)
    ax.set_aspect("equal")
    ax.axis("off")
    pt_per_mm = 72 / 25.4

    for el in _template_elements(template_root):
        if el["type"] == "rect":
            ax.add_patch(Rectangle((el["x"], PAGE_H - el["y"] - el["h"]), el["w"], el["h"],
                                   fill=False, lw=el["lw"] * pt_per_mm, ec="black"))
        elif el["type"] == "line":
            ax.plot([el["x1"], el["x2"]], [PAGE_H - el["y1"], PAGE_H - el["y2"]], color="black",
                    lw=el["lw"] * pt_per_mm, solid_capstyle="butt")
        elif el["type"] == "text":
            ax.text(el["x"], PAGE_H - el["y"], el["text"], fontsize=el["size"] * pt_per_mm,
                    fontweight="bold" if el["bold"] else "normal", color=el["color"],
                    ha="left", va="baseline", family="DejaVu Sans")

    for p in prims:
        if p["type"] == "poly":
            lw = (0.18 if p.get("kind") == "dim" else 0.35) * pt_per_mm
            if p.get("fill"):
                ax.add_patch(Polygon(p["pts"], closed=True, fc="black", ec="black", lw=0.1))
            else:
                xs = [q[0] for q in p["pts"]] + ([p["pts"][0][0]] if p.get("closed") else [])
                ys = [q[1] for q in p["pts"]] + ([p["pts"][0][1]] if p.get("closed") else [])
                ax.plot(xs, ys, color="black", lw=lw, solid_capstyle="round")
        else:
            ax.text(p["x"], p["y"], p["text"], fontsize=p["size"] * pt_per_mm, rotation=p["rotation"],
                    ha=p["halign"], va=p["valign"] if p["valign"] != "baseline" else "baseline",
                    family="DejaVu Sans", rotation_mode="anchor")

    if notes:
        nx, ny = notes_anchor
        for i, line in enumerate(notes):
            ax.text(nx, PAGE_H - (ny + i * 4.0), line, fontsize=2.6 * pt_per_mm,
                    fontweight="bold" if i == 0 else "normal", ha="left", va="baseline", family="DejaVu Sans")

    fig.savefig(pdf_path)
    fig.savefig(png_path, dpi=dpi, facecolor="white")
    plt.close(fig)
    return pdf_path, png_path


def _hatch(polygons, spacing=2.0):
    """45-degree hatch lines inside the polygons (even-odd rule), as thin line primitives."""
    r2 = 2 ** 0.5
    edges = []
    for poly in polygons:
        uv = [((p[0] + p[1]) / r2, (p[1] - p[0]) / r2) for p in poly]   # rotate -45 degrees
        edges += [(uv[i], uv[(i + 1) % len(uv)]) for i in range(len(uv))]
    if not edges:
        return []
    vs = [p[1] for e in edges for p in e]
    out, v = [], min(vs) + spacing / 2.0
    while v < max(vs):
        xs = sorted(u1 + (v - v1) * (u2 - u1) / (v2 - v1)
                    for (u1, v1), (u2, v2) in edges if (v1 <= v < v2) or (v2 <= v < v1))
        for a, b in zip(xs[0::2], xs[1::2]):
            out.append({"type": "poly", "closed": False, "kind": "dim",
                        "pts": [((a - v) / r2, (a + v) / r2), ((b - v) / r2, (b + v) / r2)]})
        v += spacing
    return out


def overlay_primitives(views=None, section_lines=None):
    """View titles and cutting-plane lines, in DXF (Y-up) page coordinates."""
    prims = []
    for v in views or []:
        box = v.get("page_box")
        if not box:
            continue
        title = v.get("title") or v.get("view_id")
        if v.get("scale") and v.get("kind") == "pictorial":
            title = f"{title} (SCALE {v['scale']})"
        tx, ty = v.get("title_anchor") or ((box[0] + box[2]) / 2.0, box[1] - 10.0)
        prims.append({"type": "text", "x": tx, "y": ty, "text": title, "size": 3.2,
                      "rotation": 0.0, "halign": "center", "valign": "baseline", "kind": "title"})
    for sl in section_lines or []:
        prims.extend(_hatch(sl.get("cut_polygons") or []))
        (x1, y1), (x2, y2) = sl["points"]
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5 or 1.0
        ux, uy = dx / length, dy / length
        # Chain line (long dash, gap, short dash) with thick ends.
        pos = 0.0
        pattern = [(8.0, True), (1.5, False), (1.0, True), (1.5, False)]
        k = 0
        while pos < length:
            seg, draw = pattern[k % 4]
            end = min(length, pos + seg)
            if draw:
                prims.append({"type": "poly", "pts": [(x1 + ux * pos, y1 + uy * pos), (x1 + ux * end, y1 + uy * end)],
                              "closed": False, "kind": "dim"})
            pos, k = end, k + 1
        # Viewing-direction arrows at both ends (point along the section view direction in the plan).
        vd = sl.get("view_direction") or [0, -1, 0]
        ax, ay = (vd[0], vd[1]) if abs(vd[0]) + abs(vd[1]) > 0 else (0.0, -1.0)
        for (ex, ey) in ((x1, y1), (x2, y2)):
            prims.append({"type": "poly", "pts": [(ex, ey), (ex - ax * 6.0, ey - ay * 6.0)], "closed": False})
            tip = (ex, ey)
            base = (ex - ax * 2.5, ey - ay * 2.5)
            nx, ny = -ay, ax
            prims.append({"type": "poly", "closed": True, "fill": True,
                          "pts": [tip, (base[0] + nx * 0.8, base[1] + ny * 0.8), (base[0] - nx * 0.8, base[1] - ny * 0.8)]})
            prims.append({"type": "text", "x": ex - ax * 9.0, "y": ey - ay * 9.0, "text": sl["symbol"], "size": 4.0,
                          "rotation": 0.0, "halign": "center", "valign": "center"})
    return prims


def _set_page_size(root):
    """Take the page size (mm) from the template's viewBox, e.g. A4 or A3 landscape."""
    global PAGE_W, PAGE_H
    box = (root.get("viewBox") or "").replace(",", " ").split()
    if len(box) == 4:
        try:
            PAGE_W, PAGE_H = float(box[2]), float(box[3])
            return
        except ValueError:
            pass
    PAGE_W, PAGE_H = 297.0, 210.0


def render_sheet_preview(dxf_path, template_path, title_fields, notes, out_base, notes_anchor=(162.0, 136.0),
                         views=None, section_lines=None):
    """
    Build the full drawing sheet. `notes_anchor` is the SVG (Y-down) position of
    the first notes line: just above the title block, inside the notes box.
    Returns {"status", "svg", "pdf", "png", "primitive_count", ...}.
    """
    result = {"status": "FAILED", "svg": None, "pdf": None, "png": None}
    try:
        import ezdxf  # noqa: F401
    except ImportError:
        return {"status": "SKIPPED", "reason": "ezdxf not installed (pip install ezdxf)"}

    notes = list(notes or [])
    prims = dxf_primitives(dxf_path, skip_texts=set(notes)) + overlay_primitives(views, section_lines)
    root = _filled_template_root(template_path, title_fields or {})
    _set_page_size(root)
    # Notes sit in the box above the title block, which is anchored to the
    # sheet's bottom-right corner (SVG y grows downward).
    if notes:
        notes_anchor = (PAGE_W - 135.0, PAGE_H - 52.0 - (len(notes) - 1) * 4.0)

    result["svg"] = write_svg(prims, root, notes, notes_anchor, out_base + "_sheet.svg")
    result["primitive_count"] = len(prims)
    try:
        result["pdf"], result["png"] = write_matplotlib(
            prims, root, notes, notes_anchor, out_base + "_sheet.pdf", out_base + "_sheet.png")
        result["status"] = "GENERATED"
    except ImportError:
        result["status"] = "SVG_ONLY"
        result["reason"] = "matplotlib not installed; PDF/PNG skipped"
    return result
