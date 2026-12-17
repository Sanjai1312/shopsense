"""Generate the three synthetic controlled documents as PDFs.

    python tools/make_pdfs.py            -> writes synthetic_pdfs/*.pdf

Document metadata (doc_id, revision, effective date ...) is stored in the PDF's
Subject field as JSON so ShopSense's ingester picks it up, exactly like a DMS export.
Plant name and people are fictional.
"""
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.graphics.shapes import Drawing, Circle, String, Line
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

OUT = Path(__file__).resolve().parent.parent / "synthetic_pdfs"
OUT.mkdir(exist_ok=True)
PLANT = "Demo Engine Plant · Line 2 Engine Sub-Assembly"
NAVY, YEL, GREY = colors.HexColor("#14213d"), colors.HexColor("#efc20d"), colors.HexColor("#e9ecf3")

ss = getSampleStyleSheet()
H = ParagraphStyle("H", parent=ss["Heading2"], fontSize=11.5, textColor=NAVY, spaceBefore=10, spaceAfter=4)
B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=10, leading=14)
S = ParagraphStyle("S", parent=B, fontSize=8.5, leading=11, textColor=colors.HexColor("#444"))
WARN = ParagraphStyle("W", parent=B, backColor=colors.HexColor("#fff4cc"), borderColor=YEL, borderWidth=1,
                      borderPadding=6, spaceBefore=6, spaceAfter=8)


def grid(data, widths, head=True):
    t = Table(data, colWidths=widths)
    st = [("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9aa3b8")), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
          ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4)]
    if head:
        st += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
               ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
    t.setStyle(TableStyle(st))
    return t


def build(meta, sections, approvals, history, extra=None):
    fn = OUT / f"{meta['doc_id']}_Rev{meta['revision']}.pdf"
    status = "SUPERSEDES " + meta["supersedes"] if meta.get("supersedes") else "CONTROLLED COPY"

    def page(c, d):
        c.saveState()
        c.setFillColor(NAVY); c.rect(0, A4[1] - 22 * mm, A4[0], 22 * mm, fill=1, stroke=0)
        c.setFillColor(YEL); c.setFont("Helvetica-Bold", 13)
        c.drawString(15 * mm, A4[1] - 11 * mm, f"{meta['doc_id']}  ·  Rev {meta['revision']}")
        c.setFillColor(colors.white); c.setFont("Helvetica", 8.5)
        c.drawString(15 * mm, A4[1] - 17 * mm, PLANT)
        c.drawRightString(A4[0] - 15 * mm, A4[1] - 11 * mm, meta["type"].upper())
        c.drawRightString(A4[0] - 15 * mm, A4[1] - 17 * mm, f"Effective {meta['effective_date']}")
        c.setFillColor(colors.HexColor("#666")); c.setFont("Helvetica", 7.5)
        c.drawString(15 * mm, 10 * mm, f"{status} · Printed copies are uncontrolled · Verify revision in DMS before use")
        c.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {d.page}")
        c.restoreState()

    doc = SimpleDocTemplate(str(fn), pagesize=A4, topMargin=30 * mm, bottomMargin=18 * mm,
                            leftMargin=15 * mm, rightMargin=15 * mm, title=meta["title"],
                            author="Demo Engine Plant DMS", subject=json.dumps(meta))
    f = [Paragraph(f"<b>{meta['title']}</b>", ParagraphStyle("T", parent=B, fontSize=15, leading=19, textColor=NAVY)),
         Spacer(1, 6),
         grid([["Document ID", "Revision", "Effective date", "Line / Area", "Owner"],
               [meta["doc_id"], meta["revision"], meta["effective_date"], meta["line"], meta["owner"]]],
              [36 * mm, 20 * mm, 30 * mm, 44 * mm, 50 * mm]),
         Spacer(1, 4),
         grid([["Role", "Name", "Signature / date"]] + approvals, [50 * mm, 60 * mm, 70 * mm]),
         Spacer(1, 4)]
    if extra:
        f += extra
    for head, paras in sections:
        blk = [Paragraph(head, H)]
        for p in paras:
            if isinstance(p, str):
                blk.append(Paragraph(p, WARN if p.startswith("<b>WARNING") or p.startswith("<b>SAFETY") else B))
            else:
                blk.append(p)
        f.append(KeepTogether(blk))
    f.append(KeepTogether([Paragraph("Revision history", H),
          grid([["Rev", "Date", "Description", "By"]] + history, [14 * mm, 24 * mm, 112 * mm, 30 * mm])]))
    doc.build(f, onFirstPage=page, onLaterPages=page)
    return fn


def star_pattern():
    """Bolt tightening sequence diagram for a 6-bolt flywheel (star pattern)."""
    d = Drawing(180 * mm, 52 * mm)
    cx, cy, r = 45 * mm, 26 * mm, 18 * mm
    d.add(Circle(cx, cy, r + 5 * mm, strokeColor=NAVY, fillColor=GREY, strokeWidth=1.2))
    d.add(Circle(cx, cy, 6 * mm, strokeColor=NAVY, fillColor=colors.white))
    import math
    order = [1, 4, 5, 2, 3, 6]  # bolt label at each angular position
    pos = {}
    for i, lab in enumerate(order):
        a = math.radians(90 - i * 60)
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        pos[lab] = (x, y)
        d.add(Circle(x, y, 3.2 * mm, fillColor=YEL, strokeColor=NAVY))
        d.add(String(x, y - 1.3 * mm, str(lab), fontSize=8, textAnchor="middle", fontName="Helvetica-Bold"))
    for a, b in zip(range(1, 6), range(2, 7)):
        d.add(Line(*pos[a], *pos[b], strokeColor=colors.HexColor("#2348c9"), strokeWidth=0.6, strokeDashArray=[2, 2]))
    d.add(String(85 * mm, 36 * mm, "Figure 1 - Flywheel bolt sequence (star pattern)", fontSize=9, fontName="Helvetica-Bold"))
    d.add(String(85 * mm, 29 * mm, "Pass 1: snug all bolts in order 1-6", fontSize=8.5))
    d.add(String(85 * mm, 23 * mm, "Pass 2: final torque in order 1-6", fontSize=8.5))
    d.add(String(85 * mm, 17 * mm, "Pass 3: final angle turn in order 1-6", fontSize=8.5))
    return d


# ---------------------------------------------------------------- 1. WI-ENG-042 Rev C
build(
    {"doc_id": "WI-ENG-042", "title": "Flywheel Installation - Line 2 Engine Sub-Assembly", "type": "Work Instruction",
     "revision": "C", "effective_date": "2026-03-12", "line": "Line 2 · Station 2.4", "owner": "Manufacturing Engineering",
     "supersedes": "Rev B (2025-06-01)", "change_reason": "RCA-2026-03 flywheel bolt loosening"},
    [("1 Scope", ["This work instruction covers installation of the flywheel onto the crankshaft flange at Station 2.4 of Line 2."]),
     ("2 Safety", ["<b>SAFETY:</b> Wear cut-resistant gloves when handling the flywheel. Follow SOP-SAF-001 LOTO before reaching inside the nut runner guard."]),
     ("3 Tools", ["Use the DC nut runner NR-24 set to torque-angle mode and a calibrated torque wrench TW-200 for audit checks."]),
     ("4.1 Preparation", ["Clean the crankshaft flange and bolt holes with a lint-free cloth. Check the dowel pin is present before fitting the flywheel."]),
     ("4.2 Flywheel bolt torque", ["Tighten the flywheel bolts (part FW-BOLT-M12) to 95 Nm in a star pattern, then apply a final 30 degree angle turn. Apply one drop of Loctite 243 to each bolt thread before installation.",
                                  star_pattern()]),
     ("5 Inspection", ["Mark each bolt with a yellow paint pen after final torque. Record the nut runner torque and angle result in the station log. Any bolt below 95 Nm must be removed and replaced with a new bolt."])],
    [["Prepared", "R. Kumar (ME)", "R.K. 2026-03-06"], ["Reviewed", "S. Iyer (Quality)", "S.I. 2026-03-09"], ["Approved", "A. Menon (Prod. Manager)", "A.M. 2026-03-11"]],
    [["A", "2024-11-02", "Initial release", "R. Kumar"], ["B", "2025-06-01", "Added Loctite step and paint-pen inspection", "R. Kumar"],
     ["C", "2026-03-12", "Torque raised and final angle step added per RCA-2026-03; nut runner changed to torque-angle mode", "R. Kumar"]],
)

# ---------------------------------------------------------------- 2. SOP-QC-020 Rev A
build(
    {"doc_id": "SOP-QC-020", "title": "Quality Audit Checklist - Bottom End", "type": "SOP", "revision": "A",
     "effective_date": "2026-01-10", "line": "Line 2 · Stations 2.5-2.7", "owner": "Quality Assurance"},
    [("1 Purpose", ["Define the hourly quality audit for bottom-end assembly: main bearings, connecting rods and crankshaft end float."]),
     ("3 Audit torque values", ["During the shift audit, verify the connecting rod bolts are tightened to 45 Nm with the audit torque wrench TW-200.",
                                grid([["Check", "Tool", "Record in"], ["Connecting rod bolts", "TW-200", "QA audit sheet F-QC-020"],
                                      ["Main bearing cap bolts", "TW-200", "QA audit sheet F-QC-020"], ["Crankshaft end float", "Dial gauge DG-10", "QA audit sheet F-QC-020"]],
                                     [60 * mm, 50 * mm, 70 * mm])]),
     ("4 Audit frequency", ["Audit one engine per hour, and the first engine after every shift change or tool change."]),
     ("5 Reaction plan", ["If any audit check fails, stop the line, quarantine all engines since the last good audit and inform the shift supervisor."])],
    [["Prepared", "P. Nair (QA)", "P.N. 2026-01-05"], ["Approved", "S. Iyer (Quality Manager)", "S.I. 2026-01-08"]],
    [["A", "2026-01-10", "Initial release", "P. Nair"]],
)

# ---------------------------------------------------------------- 3. ECN-2026-118
build(
    {"doc_id": "ECN-2026-118", "title": "ECN - Oil Pan Gasket Material Change", "type": "ECN", "revision": "A",
     "effective_date": "2026-09-01", "line": "Line 2 · Station 2.8", "owner": "Product Engineering"},
    [("1 Reason", ["Corrective action for QA-ALERT-2026-07 oil pan leaks. The new gasket GSK-OP-221 is a rubber-coated steel design that needs a higher clamp load."]),
     ("2 Changes", ["CHANGE: GSK-OP-220 => GSK-OP-221", "CHANGE: oil pan bolts to 25 Nm => oil pan bolts to 28 Nm",
                    grid([["Item", "Was", "Is", "Affected documents"], ["Oil pan gasket", "GSK-OP-220", "GSK-OP-221", "WI-ENG-061, BOM E-200"],
                          ["Oil pan bolt torque", "25 Nm", "28 Nm", "WI-ENG-061"]], [42 * mm, 32 * mm, 32 * mm, 74 * mm])]),
     ("3 Implementation", ["Use up existing GSK-OP-220 stock only on service engines. Production switches to GSK-OP-221 at the first shift on the effective date."])],
    [["Requested", "M. Das (Product Eng.)", "M.D. 2026-08-20"], ["Approved", "Change Control Board", "CCB 2026-08-28"]],
    [["A", "2026-09-01", "Initial release", "M. Das"]],
)
print("\n".join(str(p) for p in sorted(OUT.glob("*.pdf"))))
