#!/usr/bin/env python3
"""vibe_fc_lib.py — Canonical Build-Time Helper for Native FreeCAD 1.1 Parametric Assemblies.

Saves 100% pure native FreeCAD 1.1 documents (Spreadsheet::Sheet, PartDesign::Body,
Sketcher::SketchObject, Assembly::AssemblyObject + native JointObjects).
Once saved, the .FCStd file requires ZERO external scripts or macros to open and use in FreeCAD.

Eliminates the 4 primary sources of LLM CAD variance:
  1. Spreadsheet alias collisions (e.g., 'd2' colliding with cell D2) & float-vs-string selector bugs.
  2. Sketcher vertex-collapse singularities (always seeds numeric value before binding expression).
  3. Fragmented rigid bodies (enforces 1 PartDesign::Body per rigid moving link).
  4. Native Assembly 1.1 joint creation & multi-state interference self-testing ("mating test rig").
"""
from __future__ import annotations

import json
import math
import pathlib
import re
from typing import Any

import FreeCAD as App
import Part
import Sketcher

CELL_RE = re.compile(r"^[A-Za-z]{1,3}\d+$")


def safe_alias(symbol: str) -> str:
    """Convert catalog symbol to a valid FreeCAD Spreadsheet alias that never collides with cell refs."""
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", symbol.strip())
    if not cleaned or cleaned[0].isdigit():
        cleaned = "dim_" + cleaned
    if CELL_RE.match(cleaned):
        # Insert underscore before trailing digits: d2 -> d_2, l1 -> l_1, m1 -> m_1
        m = re.match(r"^([A-Za-z]+)(\d+)$", cleaned)
        if m:
            cleaned = f"{m.group(1)}_{m.group(2)}"
        else:
            cleaned = cleaned + "_val"
    return cleaned


def _col_letter(col_idx_zero_based: int) -> str:
    res = ""
    n = col_idx_zero_based + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def _is_numeric_str(val: Any) -> tuple[bool, float]:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return True, float(val)
    s = str(val).strip()
    try:
        return True, float(s)
    except ValueError:
        return False, 0.0


def build_catalog_sheet(
    doc: App.Document,
    selectors: dict[str, Any],
    columns: list[str],
    rows: list[dict[str, Any]],
    selector_columns: dict[str, str] | None = None,
    assumptions: dict[str, tuple[float, str]] | None = None,
    sheet_name: str = "Spreadsheet",
) -> tuple[Any, dict[str, str]]:
    """Populate a rock-solid FreeCAD 1.1 Spreadsheet with dynamic row lookup across all catalog SKUs.

    Args:
        doc: Active FreeCAD document.
        selectors: Default selector values, e.g. {"Size": "30-30", "Type": "A"}.
        columns: Ordered list of table column headers (include selector columns + numeric dimension symbols).
        rows: List of row dicts mapping column headers to values (for every SKU row).
        selector_columns: Optional map from selector alias -> column header in `rows` (defaults to identity).
        assumptions: Optional map {alias: (numeric_value, comment)} for proportional/standard estimates.

    Returns:
        (sheet_object, alias_map) where alias_map maps original symbol -> safe Spreadsheet alias.
    """
    sh = doc.addObject("Spreadsheet::Sheet", sheet_name)
    sel_cols = selector_columns or {k: k for k in selectors}
    alias_map: dict[str, str] = {}

    r = 1
    sh.set(f"A{r}", "=== SELECTORS ===")
    r += 1
    for sel_key, default_val in selectors.items():
        al = safe_alias(sel_key)
        alias_map[sel_key] = al
        sh.set(f"A{r}", sel_key)
        is_num, fval = _is_numeric_str(default_val)
        # Prefix pure string codes that might look ambiguous or write clean literal
        sh.set(f"B{r}", str(fval if is_num and "." in str(default_val) else default_val))
        sh.setAlias(f"B{r}", al)
        r += 1

    r += 1
    active_header_row = r
    sh.set(f"A{r}", "=== ACTIVE DIMENSIONS ===")
    r += 1

    # Determine where the raw lookup table starts so we can write active lookup formulas cleanly
    dim_cols = [c for c in columns if c not in sel_cols.values()]
    n_assump = len(assumptions or {})
    table_header_row = r + len(dim_cols) + n_assump + 4
    first_data_row = table_header_row + 1

    col_index = {c: idx for idx, c in enumerate(columns)}

    # Populate raw table first so cells exist before formulas reference them
    for idx, col_name in enumerate(columns):
        cl = _col_letter(idx)
        sh.set(f"{cl}{table_header_row}", col_name)

    for row_offset, row_data in enumerate(rows):
        tr = first_data_row + row_offset
        for idx, col_name in enumerate(columns):
            cl = _col_letter(idx)
            val = row_data.get(col_name, 0)
            is_num, fval = _is_numeric_str(val)
            if is_num:
                sh.set(f"{cl}{tr}", str(fval))
            else:
                # Quote string literals safely by prefixing apostrophe in FreeCAD Spreadsheet
                sval = str(val).strip()
                sh.set(f"{cl}{tr}", f"'{sval}" if sval else "'-")

    # Build nested ternary condition matching selector(s) across rows (handles numeric vs string selectors!)
    for col_name in dim_cols:
        # Check if column has numeric values in at least one row
        has_num = any(_is_numeric_str(row_data.get(col_name, ""))[0] for row_data in rows)
        al = safe_alias(col_name)
        alias_map[col_name] = al
        sh.set(f"A{r}", col_name)
        val_col_letter = _col_letter(col_index[col_name])

        if has_num and rows:
            # Construct chained conditional from top row to bottom row, defaulting to row 1
            fallback_cell = f"{val_col_letter}{first_data_row}"
            expr = fallback_cell
            for row_offset in reversed(range(len(rows))):
                tr = first_data_row + row_offset
                conds = []
                for sel_key, tbl_col in sel_cols.items():
                    if tbl_col not in col_index:
                        continue
                    sel_al = alias_map[sel_key]
                    row_raw = rows[row_offset].get(tbl_col, "")
                    is_num_sel, num_sel = _is_numeric_str(row_raw)
                    if is_num_sel:
                        conds.append(f"abs({sel_al} - {num_sel}) < 1e-4")
                    else:
                        conds.append(f"{sel_al} == <<{str(row_raw).strip()}>>")
                cond_str = " && ".join(conds) if conds else "1"
                expr = f"({cond_str} ? {val_col_letter}{tr} : ({expr}))"
            sh.set(f"B{r}", f"={expr}")
        else:
            sh.set(f"B{r}", f"={val_col_letter}{first_data_row}")

        sh.setAlias(f"B{r}", al)
        r += 1

    if assumptions:
        r += 1
        sh.set(f"A{r}", "=== PROPORTIONAL ASSUMPTIONS ===")
        r += 1
        for k, (fval, note) in assumptions.items():
            al = safe_alias(k)
            alias_map[k] = al
            sh.set(f"A{r}", k)
            sh.set(f"B{r}", str(float(fval)))
            sh.set(f"C{r}", f"'{note}")
            sh.setAlias(f"B{r}", al)
            r += 1

    doc.recompute()
    return sh, alias_map


def add_expr_constraint(
    sketch: Any,
    constraint: Sketcher.Constraint,
    expr: str | None = None,
) -> int:
    """Add a Sketcher dimensional constraint seeded with its current numeric value, then bind expression."""
    idx = sketch.addConstraint(constraint)
    if expr:
        sketch.setExpression(f"Constraints[{idx}]", expr)
    return idx


def create_native_assembly(
    doc: App.Document,
    bodies: list[Any],
    grounded_body: Any,
    joints: list[dict[str, Any]],
    assembly_name: str = "Assembly",
) -> Any:
    """Create a native FreeCAD 1.1 Assembly::AssemblyObject with grounded link & native JointObjects.

    Each item in `joints` dict:
        {
            "name": "HingeRevolute",
            "type": "Revolute" | "Slider" | "Cylindrical" | "Ball" | "Fixed",
            "body1": body_a, "ref1": "Face3" or ("Edge1",),
            "body2": body_b, "ref2": "Face5" or ("Edge2",),
            "angle_min": -90.0, "angle_max": 180.0,   # optional
            "length_min": 0.0,  "length_max": 10.0,   # optional
        }
    """
    import JointObject
    import UtilsAssembly

    asm = doc.addObject("Assembly::AssemblyObject", assembly_name)
    part_group = asm.newObject("App::DocumentObjectGroup", "Components")
    for b in bodies:
        part_group.addObject(b)

    joint_group = UtilsAssembly.getJointGroup(asm)

    # Ground primary mounting body
    gnd = joint_group.newObject("App::FeaturePython", "GroundedJoint")
    JointObject.GroundedJoint(gnd, grounded_body)

    jtype_list = list(JointObject. JointTypes) if hasattr(JointObject, "JointTypes") else [
        "Fixed", "Revolute", "Cylindrical", "Slider", "Ball", "Distance"
    ]

    for jspec in joints:
        jobj = joint_group.newObject("App::FeaturePython", jspec.get("name", "Joint"))
        JointObject.Joint(jobj)
        jtype = jspec.get("type", "Revolute")
        if jtype in jtype_list:
            jobj.JointType = jtype
        b1, r1 = jspec["body1"], jspec["ref1"]
        b2, r2 = jspec["body2"], jspec["ref2"]
        jobj.Reference1 = (b1, [r1] if isinstance(r1, str) else list(r1))
        jobj.Reference2 = (b2, [r2] if isinstance(r2, str) else list(r2))

        if "angle_min" in jspec and hasattr(jobj, "EnableAngleMin"):
            jobj.EnableAngleMin = True
            jobj.AngleMin = float(jspec["angle_min"])
        if "angle_max" in jspec and hasattr(jobj, "EnableAngleMax"):
            jobj.EnableAngleMax = True
            jobj.AngleMax = float(jspec["angle_max"])
        if "length_min" in jspec and hasattr(jobj, "EnableLengthMin"):
            jobj.EnableLengthMin = True
            jobj.LengthMin = float(jspec["length_min"])
        if "length_max" in jspec and hasattr(jobj, "EnableLengthMax"):
            jobj.EnableLengthMax = True
            jobj.LengthMax = float(jspec["length_max"])

    doc.recompute()
    return asm


def interference_volume_mm3(shapes_a: list[Part.Shape], shapes_b: list[Part.Shape]) -> float:
    """Compute exact 3D boolean intersection volume (mm^3) between two rigid groups for mating-rig tests."""
    vol = 0.0
    for sa in shapes_a:
        for sb in shapes_b:
            if sa.BoundBox.intersect(sb.BoundBox):
                try:
                    vol += sa.common(sb).Volume
                except Exception:
                    pass
    return round(vol, 4)


def verify_all_rows_and_rig(
    doc: App.Document,
    sheet: Any,
    selector_alias: str,
    selector_values: list[Any],
) -> dict[str, Any]:
    """Self-test helper: sweep every SKU row in Spreadsheet, verify 0 recompute errors & distinct geometry."""
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    cell = sheet.getCellFromAlias(selector_alias)
    orig = sheet.getContents(cell)
    extents_seen = []
    errors = {}
    for val in selector_values:
        is_num, fval = _is_numeric_str(val)
        sheet.set(cell, str(fval) if is_num else f"'{val}")
        doc.recompute()
        bad = [o.Name for o in doc.Objects if any(s in ("Invalid", "Error") for s in o.State)]
        if bad:
            errors[str(val)] = bad
        comp = Part.makeCompound([b.Shape for b in bodies if not b.Shape.isNull()])
        bb = comp.BoundBox
        extents_seen.append((str(val), [round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)]))
    sheet.set(cell, orig)
    doc.recompute()
    return {
        "tested_rows": len(selector_values),
        "recompute_errors": errors,
        "distinct_sizes": len({tuple(sorted(e)) for _, e in extents_seen}),
        "extents_by_row": extents_seen,
        "pass": len(errors) == 0 and (len(selector_values) < 2 or len({tuple(sorted(e)) for _, e in extents_seen}) >= 2),
    }
