"""Deterministic Jinja2 text and ReportLab PDF bill rendering."""

from __future__ import annotations

import copy
import json
import textwrap
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
try:
    from reportlab.pdfgen import canvas
except ImportError:  # Offline verification fallback; pinned ReportLab is the primary path.
    canvas = None  # type: ignore[assignment]


def apply_overrides(truth: dict[str, object], overrides: dict[str, object]) -> dict[str, object]:
    visible = copy.deepcopy(truth)
    for key in overrides.get("omit", []):
        if key in visible.get("category_details", {}):
            visible["category_details"][key] = None
        else:
            visible[key] = None
    for key, value in overrides.get("replace", {}).items():
        if key in visible.get("category_details", {}):
            visible["category_details"][key] = value
        else:
            visible[key] = value
    visible["boilerplate"] = overrides.get("boilerplate")
    return visible


def render_rows(rows: list[dict[str, str]], project_root: Path, output_root: Path) -> None:
    environment = Environment(
        loader=FileSystemLoader(project_root / "templates"),
        autoescape=False,
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )
    for row in rows:
        split = row["dataset_split"].lower()
        bill_dir = output_root / split / "bills"
        bill_dir.mkdir(parents=True, exist_ok=True)
        truth = json.loads(row["document_truth_json"])
        overrides = json.loads(row["render_overrides_json"])
        visible = apply_overrides(truth, overrides)
        context = dict(visible)
        context["details"] = visible["category_details"]
        text = environment.get_template(f"{row['template_id']}.txt.j2").render(**context)
        text_path = bill_dir / f"{row['claim_id']}.txt"
        text_path.write_text(text, encoding="utf-8", newline="\n")
        _render_pdf(text, bill_dir / f"{row['claim_id']}.pdf", row["claim_id"])


def _render_pdf(text: str, path: Path, claim_id: str) -> None:
    if canvas is None:
        _render_pdf_fallback(text, path, claim_id)
        return
    pdf = canvas.Canvas(str(path), invariant=1, pageCompression=0)
    pdf.setTitle(f"Synthetic expense bill {claim_id}")
    pdf.setAuthor("ClaimGuard synthetic generator")
    pdf.setSubject("SYNTHETIC - NOT VALID FOR REIMBURSEMENT")
    pdf.setFont("Helvetica", 9)
    y = 800
    for raw_line in text.splitlines():
        lines = textwrap.wrap(raw_line, width=100, replace_whitespace=False) or [""]
        for line in lines:
            if y < 50:
                pdf.showPage()
                pdf.setFont("Helvetica", 9)
                y = 800
            safe_line = line.replace("₹", "INR ").replace("—", "-")
            pdf.drawString(45, y, safe_line)
            y -= 13
    pdf.save()


def _render_pdf_fallback(text: str, path: Path, claim_id: str) -> None:
    """Create a text PDF with pypdf when ReportLab cannot be installed offline."""

    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)
    resources = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})})
    page[NameObject("/Resources")] = resources
    commands = ["BT", "/F1 9 Tf", "45 800 Td", "13 TL"]
    for raw_line in text.splitlines():
        for line in textwrap.wrap(raw_line, width=100, replace_whitespace=False) or [""]:
            safe = line.replace("₹", "INR ").replace("—", "-").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            commands.append(f"({safe}) Tj")
            commands.append("T*")
    commands.append("ET")
    stream = DecodedStreamObject()
    stream.set_data("\n".join(commands).encode("latin-1", errors="replace"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.add_metadata({"/Title": f"Synthetic expense bill {claim_id}", "/Author": "ClaimGuard synthetic generator", "/Subject": "SYNTHETIC - NOT VALID FOR REIMBURSEMENT"})
    with path.open("wb") as handle:
        writer.write(handle)

