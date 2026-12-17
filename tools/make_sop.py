"""Generate SOP-ENG-100: 20-page master SOP for Line 2 Engine Sub-Assembly (synthetic, fictional plant).

    python tools/make_sop.py   -> synthetic_pdfs/SOP-ENG-100_RevA.pdf
"""
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).resolve().parent.parent / "synthetic_pdfs"
OUT.mkdir(exist_ok=True)
NAVY, YEL = colors.HexColor("#14213d"), colors.HexColor("#efc20d")
META = {"doc_id": "SOP-ENG-100", "title": "Line 2 Engine Sub-Assembly - Master Standard Operating Procedure",
        "type": "SOP", "revision": "A", "effective_date": "2026-04-01", "line": "Line 2 · Stations 2.1-2.10",
        "owner": "Production Engineering"}

ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontSize=15, textColor=NAVY, spaceAfter=6)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=11.5, textColor=NAVY, spaceBefore=9, spaceAfter=3)
B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=10, leading=14, spaceAfter=4)
BL = ParagraphStyle("BL", parent=B, leftIndent=12, bulletIndent=2, spaceAfter=2)
WARN = ParagraphStyle("W", parent=B, backColor=colors.HexColor("#fff4cc"), borderColor=YEL, borderWidth=1,
                      borderPadding=6, spaceBefore=6, spaceAfter=8)


def tbl(rows, widths):
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9aa3b8")), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                           ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def P(t):
    return Paragraph(t, WARN if t.startswith("<b>SAFETY") or t.startswith("<b>WARNING") else B)


def bullets(items):
    return [Paragraph(i, BL, bulletText="•") for i in items]


story = []


def section(num, title, *paras, new_page=False):
    if new_page:
        story.append(PageBreak())
    blk = [Paragraph(f"{num} {title}", H1 if "." not in num else H2)]
    for p in paras:
        if isinstance(p, str):
            blk.append(P(p))
        elif isinstance(p, list):
            blk += bullets(p)
        else:
            blk.append(p)
    story.append(KeepTogether(blk) if sum(len(str(x)) for x in paras) < 1800 else blk[0])
    if sum(len(str(x)) for x in paras) >= 1800:
        story.extend(blk[1:])


# ------------------------------------------------------------------ cover / control
story += [Spacer(1, 30 * mm), Paragraph(META["title"], ParagraphStyle("T", parent=H1, fontSize=22, leading=28)),
          Spacer(1, 6), Paragraph("Standard Operating Procedure · Controlled document", B), Spacer(1, 10),
          tbl([["Document ID", "Revision", "Effective date", "Area", "Owner"],
               [META["doc_id"], "A", META["effective_date"], "Line 2 · Stations 2.1-2.10", "Production Engineering"]],
              [34 * mm, 18 * mm, 28 * mm, 50 * mm, 50 * mm]),
          Spacer(1, 8),
          tbl([["Role", "Name", "Signature / date"], ["Prepared", "K. Rao (Production Eng.)", "K.R. 2026-03-20"],
               ["Reviewed", "S. Iyer (Quality Manager)", "S.I. 2026-03-25"], ["Reviewed", "V. Pillai (EHS Lead)", "V.P. 2026-03-26"],
               ["Approved", "A. Menon (Production Manager)", "A.M. 2026-03-28"]], [50 * mm, 65 * mm, 65 * mm]),
          Spacer(1, 10),
          Paragraph("<b>Document hierarchy.</b> This SOP defines how Line 2 is run: roles, safety rules, shift routines, "
                    "station sequence, quality controls and escalation. Exact process parameters such as torque values, "
                    "angles and part numbers are controlled only in the station work instructions (WI). If this SOP and a WI "
                    "ever differ on a parameter, the current WI revision governs and the difference must be reported to "
                    "Production Engineering.", B)]

section("1", "Purpose and scope",
        "This SOP describes the standard method for operating Line 2 Engine Sub-Assembly, which builds the long block from a machined cylinder block to a leak-tested engine ready for the dress line. It applies to all operators, team leaders, maintenance technicians, quality inspectors and engineers working on Line 2 across all three shifts.",
        "The line has ten stations, 2.1 to 2.10, and runs at a planned takt time of 96 seconds per engine, which gives a planned output of 280 engines per shift of 7.5 working hours. The SOP covers normal production, start-up, shutdown, changeover, abnormal conditions and the release of engines to the next area.",
        "Out of scope: machining of the block and crankshaft, the engine dress line, hot test, and warehouse activities. These are covered by their own SOPs.", new_page=True)

section("2", "Definitions",
        tbl([["Term", "Meaning"], ["Takt time", "Available time divided by customer demand; 96 seconds on Line 2"],
             ["WI", "Work instruction: station-level method with exact parameters"], ["ECN", "Engineering change notice"],
             ["Andon", "Signal cord and light tower used to call help at a station"], ["LOTO", "Lockout/tagout energy isolation, see SOP-SAF-001"],
             ["First-off", "First engine built after start of shift, changeover or tool change"], ["Red bin", "Quarantine container for suspect or rejected parts"],
             ["Poka-yoke", "Error-proofing device that prevents or detects a mistake"], ["SME", "Subject-matter expert who approves safety-critical answers"],
             ["Traveller", "Engine build card carried on the pallet, linked to the engine serial number"]], [40 * mm, 140 * mm]))

section("3", "Roles and responsibilities",
        ["<b>Operator:</b> follows the current WI at the station, performs self-inspection, pulls the andon for any abnormality, and keeps the station in 5S condition.",
         "<b>Team leader:</b> responds to andon calls within 60 seconds, covers breaks, performs the first-off check with the operator, and maintains the skills matrix for the team.",
         "<b>Shift supervisor:</b> owns safety, output and quality for the shift, chairs the start-of-shift meeting, and approves any line stop longer than 10 minutes.",
         "<b>Quality inspector:</b> performs the hourly audits defined in the quality audit SOPs, owns the red bin area, and releases or scraps quarantined engines.",
         "<b>Maintenance technician:</b> responds to equipment andon calls within 5 minutes, performs preventive maintenance, and applies LOTO for all work inside guards.",
         "<b>Production engineer:</b> owns the WIs and this SOP, processes ECNs, and leads root cause analysis for repeat defects.",
         "<b>EHS lead:</b> owns the safety rules in section 4, investigates every incident and near miss, and audits LOTO compliance monthly."])

section("4", "General safety rules",
        "<b>SAFETY:</b> No one may work on Line 2 without completing the Line 2 safety induction and being signed off on the skills matrix for the station they work at.",
        ["Mandatory PPE on the whole line: safety shoes, safety glasses and a cotton uniform. Station-specific PPE is listed in section 6.",
         "Never reach inside a guarded zone while the station is energised. Any entry into a guarded zone requires LOTO per SOP-SAF-001.",
         "Never bypass, tape or modify a light curtain, interlock or poka-yoke. Bypassing a safety device is a dismissal offence.",
         "Lift any part heavier than 15 kg with the station hoist. The flywheel and cylinder head are always lifted with the hoist.",
         "Keep walkways marked in yellow clear at all times. Pallets, bins and trolleys must not stand in walkways.",
         "Report every injury, however small, and every near miss to the team leader before the end of the shift.",
         "In a fire alarm, stop the station with the emergency stop, leave by the nearest green exit, and assemble at assembly point C near Gate 3."],
        "<b>WARNING:</b> Hot parts: engines leaving the leak test at Station 2.9 can be warm. Use the handling gloves provided at that station.")

section("5", "Shift routines", new_page=True)
section("5.1", "Start of shift",
        ["Attend the 10-minute start-of-shift meeting at the Line 2 board: safety topic, previous-shift issues, output plan and quality alerts.",
         "Read every open quality alert at the station before starting. Sign the alert read-and-understood sheet.",
         "Complete the station start-up checklist F-ENG-100-01: tools present and calibrated, poka-yokes tested, consumables in date, area in 5S condition.",
         "Test each poka-yoke with the red master part kept at the station. If a poka-yoke fails to detect the master part, do not start production and call maintenance.",
         "Build the first-off engine and have the team leader verify it against the first-off check sheet F-ENG-100-02 before running at full rate."])
section("5.2", "During the shift",
        ["Work only to the current WI revision displayed on the station screen. Paper copies are uncontrolled.",
         "Record nut runner results automatically through the station controller. If the controller is offline, stop and call the team leader; manual recording is not allowed.",
         "Breaks are covered by the team leader or a trained relief operator so the line keeps running.",
         "Hand over any open issue at shift change in the shift handover log, including suspect engines and pending maintenance work."])
section("5.3", "End of shift and shutdown",
        ["Complete the engine in the station before leaving; never leave a partially torqued joint.",
         "Clean the station, return tools to their shadow boards and empty the general waste bin. Chemical waste goes only in the red chemical waste bin.",
         "At the end of the last shift of the week, switch the station main isolator to OFF and apply the weekend lock as directed by the supervisor."])

# ------------------------------------------------------------------ stations
STATIONS = [
    ("Block loading", "2.1", "Load the machined cylinder block onto the assembly pallet and create the engine record.",
     ["Hoist HS-21 with block gripper", "Barcode scanner BC-21", "Pallet locating pins"],
     "Safety glasses, safety shoes, cut-resistant gloves",
     ["Scan the block serial barcode; the system creates the engine traveller and assigns the build specification.",
      "Inspect the block for machining burrs, damaged threads and transport damage. Rejects go to the red bin with defect code D01.",
      "Lift the block with hoist HS-21 and seat it on the pallet locating pins. Confirm the pallet clamp lamp shows green.",
      "Blow out oil galleries with filtered compressed air for at least 10 seconds."],
     "The pallet will not release if the clamp sensor does not confirm block seating.",
     "Missing or unreadable serial barcode: stop, call the team leader; the block is quarantined and not built."),
    ("Crankshaft and main bearings", "2.2", "Fit main bearing shells, crankshaft and main bearing caps.",
     ["Bearing shell selection display", "Crank hoist HS-22", "Multi-spindle nut runner NR-22"],
     "Safety glasses, safety shoes, nitrile gloves",
     ["Select the bearing shell colour grade shown on the display for each journal; the light-guided bin lights only the correct grade.",
      "Oil the bearing shells with clean assembly oil from the dispenser. Do not oil the shell backs.",
      "Lower the crankshaft with hoist HS-22 and fit the main caps with the arrow facing the front of the engine.",
      "Tighten the main cap bolts with nut runner NR-22 using the program selected by the traveller, then check crankshaft rotation by hand."],
     "Pick-to-light bins and a vision check confirm the correct bearing grade.",
     "Crankshaft rotation feels tight: do not continue; remove the caps and call the team leader."),
    ("Pistons and connecting rods", "2.3", "Fit piston and connecting rod assemblies and rod caps.",
     ["Ring compressor sleeve RC-23", "Rod bolt nut runner NR-23", "Feeler gauge set"],
     "Safety glasses, safety shoes, nitrile gloves",
     ["Check the piston arrow points to the front of the engine and the rod and cap numbers match.",
      "Insert each piston with the ring compressor sleeve RC-23; never hammer the piston crown.",
      "Fit rod caps and tighten the rod bolts with nut runner NR-23 per the current connecting rod WI.",
      "Check the connecting rod side clearance on every rod as defined in the WI."],
     "Rod and cap matching is checked by a camera reading the stamped numbers.",
     "Any ring broken during insertion: scrap the ring set, red bin with defect code D07."),
    ("Flywheel installation", "2.4", "Fit the flywheel to the crankshaft flange.",
     ["Flywheel hoist HS-24", "DC nut runner NR-24", "Audit torque wrench TW-200", "Yellow paint pen"],
     "Safety glasses, safety shoes, cut-resistant gloves",
     ["Clean the crankshaft flange and check the dowel pin is present.",
      "Lift the flywheel with hoist HS-24; never lift the flywheel by hand.",
      "Apply threadlocker to the bolts and tighten in the sequence and to the values in WI-ENG-042 current revision.",
      "Paint-mark each bolt after the nut runner gives an OK result."],
     "The nut runner reports OK or NOK for each bolt; the pallet will not release with any NOK result.",
     "Any NOK bolt: remove and replace with a new bolt, never re-torque a used bolt."),
    ("Cylinder head", "2.5", "Fit the head gasket and cylinder head.",
     ["Head hoist HS-25", "Multi-spindle nut runner NR-25"],
     "Safety glasses, safety shoes, cut-resistant gloves",
     ["Fit a new head gasket with the TOP marking facing up. Never reuse a head gasket.",
      "Lower the cylinder head with hoist HS-25 onto the dowels without sliding it across the gasket.",
      "Tighten the head bolts with nut runner NR-25 in the sequence and to the values in WI-ENG-055."],
     "A vision camera checks the gasket TOP marking before the head can be lowered.",
     "Gasket dropped or creased: scrap it and fit a new one."),
    ("Timing drive", "2.6", "Fit the timing belt, tensioner and timing cover.",
     ["Crank locking tool LT-26", "Cam locking tool LT-27", "Tension gauge TG-26"],
     "Safety glasses, safety shoes",
     ["Lock the crankshaft and camshafts at top dead centre with the locking tools.",
      "Fit the timing belt with no slack on the tension side, then set the tensioner to the pointer mark.",
      "Remove the locking tools, rotate the engine two full turns by hand and recheck the timing marks.",
      "Fit the timing cover and record the belt tension reading."],
     "Locking tools are tethered and counted by a tool-presence sensor before the pallet releases.",
     "Timing marks not aligned after two turns: repeat the procedure; after two failures call the team leader."),
    ("Front and rear seals", "2.7", "Press the front crankshaft seal and the rear main seal.",
     ["Seal press SP-27 with force monitoring"],
     "Safety glasses, safety shoes",
     ["Lightly oil the seal lip only. Do not oil the outer diameter.",
      "Press each seal with press SP-27; the press monitors force and depth.",
      "Inspect the seal lip for folding after pressing."],
     "The press curve must fall inside the force-depth window; otherwise the result is NOK.",
     "NOK press result: remove the seal with the extraction tool and fit a new seal."),
    ("Oil pan", "2.8", "Fit the oil pan gasket and oil pan.",
     ["Nut runner NR-28", "Gasket inspection light"],
     "Safety glasses, safety shoes, nitrile gloves",
     ["Check the gasket for twisting under the inspection light before fitting.",
      "Fit the gasket and oil pan, then tighten the oil pan bolts in a crisscross sequence per WI-ENG-061 current revision.",
      "Check open quality alerts for any gasket lot under quarantine before using a new gasket box."],
     "The gasket part number is scanned and checked against the build specification.",
     "Gasket from a quarantined lot found at the station: stop, move the box to the red bin and call quality."),
    ("Leak test", "2.9", "Air decay leak test of the assembled long block.",
     ["Leak tester LT-29 with sealing plugs"],
     "Safety glasses, safety shoes, handling gloves",
     ["Fit all sealing plugs and start the test cycle from the station panel.",
      "The tester pressurises the engine to 1.5 bar and measures pressure decay for 20 seconds.",
      "A leak rate above 5 cc per minute is a failure; the tester marks the engine NOK automatically."],
     "NOK engines cannot be released; the traveller is locked until a repair is recorded.",
     "Two consecutive NOK engines: stop the line and call quality and the production engineer."),
    ("Final inspection and release", "2.10", "Final visual inspection and release to the dress line.",
     ["Inspection checklist screen", "Torch and mirror"],
     "Safety glasses, safety shoes",
     ["Check all paint marks are present on safety-critical joints.",
      "Check there are no loose parts, tools or rags on or in the engine.",
      "Confirm every station result on the traveller is OK, then release the engine on the screen."],
     "The release button is disabled if any station result is missing or NOK.",
     "Foreign object found: quarantine the engine and the previous five engines for inspection."),
]

story.append(PageBreak())
story.append(Paragraph("6 Station procedures", H1))
story.append(P("Each station below is described at SOP level: purpose, equipment, PPE, main steps, error-proofing and the reaction to abnormalities. "
               "Exact parameters are in the referenced work instruction. Each station has a cycle time target below the 96-second takt."))
for i, (name, st, purpose, eq, ppe, steps, poka, react) in enumerate(STATIONS, 1):
    if i > 1:
        story.append(PageBreak())
    story.append(Paragraph(f"6.{i} {name} station", H2))
    story += [P(f"<b>Station:</b> {st}. <b>Purpose:</b> {purpose}"),
              P(f"<b>Equipment at the {name.lower()} station:</b> " + ", ".join(eq) + "."),
              P(f"<b>PPE at the {name.lower()} station:</b> {ppe}."),
              Paragraph("Main steps", ParagraphStyle("s", parent=B, fontName="Helvetica-Bold"))]
    story += bullets(steps)
    story += [P(f"<b>Error-proofing at the {name.lower()} station:</b> {poka}"),
              P(f"<b>Reaction to abnormality at the {name.lower()} station:</b> {react}"),
              P(f"<b>Skills:</b> Operators at the {name.lower()} station must be signed off at level 3 on the skills matrix. "
                f"Trainees work only alongside a level 4 trainer for their first 5 shifts.")]

# ------------------------------------------------------------------ quality, escalation, changes
section("7", "Quality control", new_page=True)
section("7.1", "In-process checks",
        ["Every operator self-inspects their own work before releasing the pallet.",
         "The quality inspector audits one engine per hour on the bottom end, flywheel and head joints.",
         "Every safety-critical joint carries a paint mark after an OK nut runner result."])
section("7.2", "Defect codes",
        tbl([["Code", "Defect", "Action"], ["D01", "Block damage or burrs", "Red bin, inform machining"],
             ["D03", "Wrong bearing grade", "Disassemble, refit correct grade"], ["D07", "Broken piston ring", "Scrap ring set"],
             ["D11", "Torque NOK", "Replace bolt, rerun joint"], ["D14", "Seal press NOK", "Replace seal"],
             ["D18", "Leak test fail", "Repair loop, retest"], ["D22", "Foreign object", "Quarantine engine and previous 5"],
             ["D25", "Missing paint mark", "Re-verify joint with audit wrench"]], [20 * mm, 70 * mm, 90 * mm]))
section("7.3", "Red bin and quarantine",
        "All rejected or suspect parts go in the red bin at the station with a red tag stating the defect code, time and operator name. "
        "The quality inspector empties the red bins every two hours and decides to scrap, rework or return to supplier. "
        "Quarantined engines are moved to the quarantine area next to Station 2.10 and may only be released by the quality inspector.")

section("8", "Andon and escalation", new_page=True)
section("8.1", "Escalation times",
        tbl([["Time after andon pull", "Who responds", "Action"], ["0 to 60 seconds", "Team leader", "Help the operator, decide to continue or stop"],
             ["5 minutes", "Maintenance technician", "Equipment problems"], ["10 minutes", "Shift supervisor", "Approve line stop, inform production manager"],
             ["30 minutes", "Production manager", "Recovery plan and customer impact"], ["2 hours", "Plant manager", "Crisis meeting"]],
            [50 * mm, 50 * mm, 80 * mm]),
        "Any operator may stop the line for a safety or quality concern. No one is ever blamed for pulling the andon.")
section("8.2", "Abnormal situations",
        ["<b>Power failure:</b> leave the engine in place, do not restart any station until the supervisor confirms all stations are reset.",
         "<b>Missing parts:</b> pull the andon; never borrow parts from another station or another engine.",
         "<b>Tool breakdown:</b> use only the approved backup tool listed on the station board. A backup nut runner requires a first-off check before use.",
         "<b>Unclear instruction:</b> stop and ask the team leader. Never guess a parameter."])

story.append(PageBreak())
section("9", "Engineering changes and document control",
        *(["Changes to the product or process are introduced only through an approved ECN. The production engineer identifies every affected WI, drafts the new revision, and gets review by Quality before approval.",
           "When a new WI revision is approved, the old revision is withdrawn from all station screens at the start of the next shift and archived as superseded. Operators are briefed on every change at the start-of-shift meeting and sign the change briefing sheet.",
           "Only the revision displayed on the station screen is valid. If a printed copy is found at a station, remove it and give it to the team leader.",
           "Temporary deviations are allowed for a maximum of 5 working days and must be signed by the production engineer and the quality manager."]))

story.append(PageBreak())
section("10", "Training and skills",
        ["Skill levels: 1 = in training, 2 = can work with supervision, 3 = works independently, 4 = can train others.",
         "Each operator must be level 3 on at least three stations so the team can rotate every two hours to reduce fatigue.",
         "Skills are re-verified every 12 months and after any change to a station WI.",
         "Safety-critical stations 2.4 and 2.5 require a written test and a practical assessment before level 3 sign-off."])

section("11", "Housekeeping and 5S",
        ["Sort: only items needed for the current model are kept at the station.",
         "Set in order: every tool has a place on the shadow board; missing tools are reported immediately.",
         "Shine: clean the station at the end of every shift and wipe up oil spills immediately.",
         "Standardise: the team leader audits 5S weekly using form F-ENG-100-05.",
         "Sustain: the 5S score of each station is displayed on the Line 2 board."])

story.append(PageBreak())
section("12", "Records",
        tbl([["Record", "Form", "Retention"], ["Station start-up checklist", "F-ENG-100-01", "1 year"], ["First-off check sheet", "F-ENG-100-02", "3 years"],
             ["Shift handover log", "F-ENG-100-03", "1 year"], ["Nut runner results", "Station controller database", "15 years"],
             ["Red bin tags", "F-ENG-100-04", "3 years"], ["5S audit", "F-ENG-100-05", "1 year"], ["Change briefing sheet", "F-ENG-100-06", "3 years"]],
            [70 * mm, 60 * mm, 50 * mm]),
        "Nut runner results are kept for 15 years because they are traceability records for safety-critical joints.")

section("13", "Referenced documents",
        tbl([["Document", "Title"], ["SOP-SAF-001", "Lockout/Tagout for Line 2 assembly stations"], ["SOP-SAF-004", "Chemical handling - threadlockers and sealants"],
             ["SOP-QC-020", "Quality audit checklist - bottom end"], ["WI-ENG-042", "Flywheel installation"], ["WI-ENG-055", "Cylinder head installation"],
             ["WI-ENG-061", "Oil pan installation"], ["WI-ENG-070", "Connecting rod assembly"], ["MNT-PM-003", "Nut runner calibration"]],
            [50 * mm, 130 * mm]))

story += [PageBreak(), Paragraph("Revision history", H1),
          tbl([["Rev", "Date", "Description", "By"], ["A", "2026-04-01", "Initial release; replaces the separate station SOPs", "K. Rao"]],
              [14 * mm, 24 * mm, 112 * mm, 30 * mm])]


def page(c, d):
    c.saveState()
    c.setFillColor(NAVY); c.rect(0, A4[1] - 18 * mm, A4[0], 18 * mm, fill=1, stroke=0)
    c.setFillColor(YEL); c.setFont("Helvetica-Bold", 11); c.drawString(15 * mm, A4[1] - 11 * mm, "SOP-ENG-100  ·  Rev A")
    c.setFillColor(colors.white); c.setFont("Helvetica", 8)
    c.drawRightString(A4[0] - 15 * mm, A4[1] - 11 * mm, "Demo Engine Plant · Line 2 · Effective 2026-04-01")
    c.setFillColor(colors.HexColor("#666")); c.setFont("Helvetica", 7.5)
    c.drawString(15 * mm, 10 * mm, "CONTROLLED COPY · Printed copies are uncontrolled · Verify revision in DMS before use")
    c.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {d.page}")
    c.restoreState()


fn = OUT / "SOP-ENG-100_RevA.pdf"
SimpleDocTemplate(str(fn), pagesize=A4, topMargin=26 * mm, bottomMargin=18 * mm, leftMargin=15 * mm, rightMargin=15 * mm,
                  title=META["title"], author="Demo Engine Plant DMS", subject=json.dumps(META)).build(story, onFirstPage=page, onLaterPages=page)
print(fn)
