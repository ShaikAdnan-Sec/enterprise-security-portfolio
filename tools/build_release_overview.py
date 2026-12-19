import argparse
import os
import sys

import yaml
from xml.sax.saxutils import escape
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRIMARY = HexColor("#182036")
ACCENT = HexColor("#B7945D")
HEADER_FILL = HexColor("#EDF0F6")


def load(name):
    with open(os.path.join(ROOT, "catalog", name), encoding="utf-8") as f:
        return yaml.safe_load(f)


def styles():
    return {
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=PRIMARY),
        "subtitle": ParagraphStyle("subtitle", fontName="Helvetica", fontSize=10.5, leading=14, textColor=HexColor("#333333")),
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=PRIMARY, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=13.5),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9, leading=11.5),
        "cellb": ParagraphStyle("cellb", fontName="Helvetica-Bold", fontSize=9, leading=11.5, textColor=HexColor("#182036")),
    }


def table(rows, widths, st):
    data = [[Paragraph(escape(str(c)), st["cellb"] if i == 0 else st["cell"]) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HEADER_FILL),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, ACCENT),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, HexColor("#CBD1DE")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--phase-name", required=True)
    parser.add_argument("--highlights", required=True, help="YAML file with a list of highlight strings")
    parser.add_argument("--next", required=True)
    args = parser.parse_args()

    programs = load("programs.yaml")
    roles = load("nice-roles.yaml")
    jobs = load("job-roles.yaml")
    scenarios = load("scenarios.yaml")
    cases = load("case-studies.yaml")
    with open(args.highlights, encoding="utf-8") as f:
        highlights = yaml.safe_load(f)

    total = sum(len(p["deliverables"]) for p in programs)
    done = sum(1 for p in programs for d in p["deliverables"] if d["status"] == "done")
    direct = sum(1 for r in roles if r["depth"] == "Direct")

    out_dir = os.path.join(ROOT, "releases", args.version)
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "overview.pdf")
    st = styles()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=14 * mm,
                            title=f"Enterprise Security Portfolio {args.version}", author="Shaik Adnan")
    w = doc.width
    story = [
        Paragraph("Enterprise Security Portfolio — Orvessa Financial Group", st["title"]),
        Spacer(1, 3),
        Paragraph(f"Release {args.version}: {args.phase_name} &nbsp;·&nbsp; Shaik Adnan &nbsp;·&nbsp; "
                  "github.com/ShaikAdnan-Sec/enterprise-security-portfolio", st["subtitle"]),
        Spacer(1, 8),
        Paragraph("A complete enterprise security function, built and run end to end on a fictional payments, e-wallet and lending "
                  "group with ~3,400 staff in Malaysia, Singapore and the Netherlands. The company is fictional; the infrastructure, "
                  "attacks, detections, incidents and documents are real.", st["body"]),
        Paragraph("The company", st["h2"]),
        table([["Zone", "Environment", "Maturity"],
               ["A", "Group corporate, payments and data centre", "Mature on paper, gaps in practice"],
               ["B", "Sendera Microlend, acquired 2026", "Minimal controls"],
               ["C", "OrvessaPay on AWS", "Modern, cloud-native"],
               ["D", "Orvessa Europe B.V. on Azure", "Cloud-first, DORA-regulated"]],
              [w * 0.1, w * 0.5, w * 0.4], st),
        Paragraph("Coverage", st["h2"]),
        table([["Measure", "Value"],
               ["Security programs", f"{len(programs)}, each with Baseline, Advanced and Leadership deliverables"],
               ["NICE Framework work roles", f"{len(roles)} of {len(roles)} ({direct} direct, {len(roles) - direct} partial)"],
               ["CISSP domains", "8 of 8"],
               ["Security roles mapped", str(len(jobs))],
               ["Seeded scenario conditions", f"{len(scenarios)} across four zones"],
               ["End-to-end case studies", str(len(cases))],
               ["Deliverables complete", f"{done} of {total}"]],
              [w * 0.4, w * 0.6], st),
        Paragraph(f"What {args.version} delivers", st["h2"]),
    ]
    story += [Paragraph(f"• {escape(h)}", st["body"]) for h in highlights]
    story += [Paragraph("Next", st["h2"]), Paragraph(escape(args.next), st["body"])]
    doc.build(story)
    print(f"Wrote {os.path.relpath(out, ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
