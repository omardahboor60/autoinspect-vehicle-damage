"""Printable version of a stored report.

Everything written here comes from the snapshot. Only the photos are read from storage, so a photo
that was deleted later is not shown any more.
"""

from __future__ import annotations

import io
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from fpdf.fonts import FontFace
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from app.models.enums import (
    AssociationStatus,
    CostStatus,
    ImageAnalysisStatus,
    SeverityStatus,
)
from app.schemas.ai import Finding, PartInstance, ReportImageSection, ReportSnapshot, RleMask
from app.schemas.rle import decode_runs

ASSETS = Path(__file__).resolve().parents[1] / "assets"
FONTS = ASSETS / "fonts"
PHOTO_SIDE_PX = 1000
SEVERITY_NOTE = (
    " Severity: an estimate from the type of damage by a rule of this project. It is not the "
    "opinion of a repair professional and says nothing about safety."
)
# White numbers are readable on each of them. The number, not the colour, identifies a damage.
DAMAGE_COLOURS = (
    (234, 88, 12),
    (126, 34, 206),
    (21, 128, 61),
    (190, 24, 93),
    (161, 98, 7),
    (29, 78, 216),
    (185, 28, 28),
    (15, 118, 110),
)
PART_COLOUR = (34, 211, 238)
NAVY = (17, 24, 39)
GREY = (95, 95, 95)
LIGHT = (241, 245, 249)
RULE = (203, 213, 225)
# Jordan has kept UTC+3 all year since October 2022. A fixed offset needs no time zone database.
AMMAN = timezone(timedelta(hours=3))
logging.getLogger("fontTools").setLevel(logging.WARNING)  # very talkative at INFO

LoadPhoto = Callable[[ReportImageSection], bytes | None]


def words(label: str) -> str:
    text = label.replace("_", " ").replace("-", " ").strip()
    return text[:1].upper() + text[1:]


def part_text(finding: Finding) -> str:
    link = finding.association
    if link.status is AssociationStatus.ASSIGNED:
        return next(words(c.part_label) for c in link.candidates if c.part_ref == link.part_ref)
    status = "Ambiguous" if link.status is AssociationStatus.AMBIGUOUS else "Not linked to a part"
    return f"{status} ({words(link.reason or 'unknown').lower()})"


def ratio_text(finding: Finding) -> str:
    ratio = finding.severity.damage_ratio
    return "-" if ratio is None else f"{ratio * 100:.1f}%"


def severity_text(finding: Finding) -> str:
    severity = finding.severity
    if severity.status is SeverityStatus.ASSESSED and severity.severity:
        return words(severity.severity)
    if severity.status is SeverityStatus.UNCALIBRATED:
        return "Not calibrated"
    return "Not assessable"


def cost_text(finding: Finding) -> str:
    cost = finding.cost
    if cost.status is CostStatus.ESTIMATED:
        return f"{cost.point_estimate} {cost.currency} (preliminary)"
    if cost.status is CostStatus.MODEL_UNAVAILABLE:
        return "Not available"
    return "Not estimable"


def when(moment: datetime) -> str:
    return f"{moment.astimezone(AMMAN):%d %B %Y, %H:%M} (Amman time)"


def damage_colour(number: int) -> tuple[int, int, int]:
    return DAMAGE_COLOURS[(number - 1) % len(DAMAGE_COLOURS)]


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def headline(section: ReportImageSection) -> str:
    """The result of one photo. Photos are never added up: they can show the same damage."""
    if section.analysis_status is not ImageAnalysisStatus.PROCESSED:
        return "Could not be analysed"
    if not section.findings:
        return "No damage found by the model"
    links = [f.association for f in section.findings]
    parts = {a.part_ref for a in links if a.status is AssociationStatus.ASSIGNED}
    unclear = sum(a.status is not AssociationStatus.ASSIGNED for a in links)
    text = _count(len(links), "damage", "damages")
    if parts:
        text += f" on {_count(len(parts), 'part', 'parts')}"
    if unclear:
        text += f", {unclear} without a clear part" if parts else " without a clear part"
    return text


def by_part(section: ReportImageSection) -> str:
    """For example ``Headlight: broken lamp (1). Front bumper: scratch (2), tear (3).``"""
    groups: dict[str, list[str]] = {}
    for number, finding in enumerate(section.findings, start=1):
        linked = finding.association.status is AssociationStatus.ASSIGNED
        part = part_text(finding) if linked else "No clear part"
        name = words(finding.damage.class_label).lower()
        groups.setdefault(part, []).append(f"{name} ({number})")
    return " ".join(f"{part}: {', '.join(names)}." for part, names in groups.items())


def missing_results(snapshot: ReportSnapshot) -> list[str]:
    """Why the columns for severity and cost are left out, if they are."""
    findings = [f for section in snapshot.images for f in section.findings]
    notes = []
    if findings and not has_severity(snapshot):
        open_limits = any(f.severity.status is SeverityStatus.UNCALIBRATED for f in findings)
        notes.append(
            "Severity is not given: no rule for minor, moderate and severe is active."
            if open_limits
            else "Severity is not given: no damage could be assessed."
        )
    if findings and not has_cost(snapshot):
        no_model = any(f.cost.status is CostStatus.MODEL_UNAVAILABLE for f in findings)
        notes.append(
            "Repair cost is not given: no cost model is available."
            if no_model
            else "Repair cost is not given: it could not be estimated."
        )
    return notes


def has_severity(snapshot: ReportSnapshot) -> bool:
    found = (f.severity.status for section in snapshot.images for f in section.findings)
    return any(status is SeverityStatus.ASSESSED for status in found)


def has_cost(snapshot: ReportSnapshot) -> bool:
    found = (f.cost.status for section in snapshot.images for f in section.findings)
    return any(status is CostStatus.ESTIMATED for status in found)


# --------------------------------------------------------------------------- photos
def _mask_image(mask: RleMask, size: tuple[int, int]) -> Image.Image:
    height, width = mask.size
    runs = decode_runs(mask.counts, height * width)
    data = b"".join((b"\xff" if i % 2 else b"\x00") * run for i, run in enumerate(runs))
    # Runs go down the columns, so the bytes are the rows of the transposed mask.
    image = Image.frombytes("L", (height, width), data).transpose(Image.Transpose.TRANSPOSE)
    return image.resize(size, Image.Resampling.NEAREST)


def _inner_edge(mask: Image.Image, passes: int) -> Image.Image:
    smaller = mask
    for _ in range(passes):
        smaller = smaller.filter(ImageFilter.MinFilter(3))
    return ImageChops.subtract(mask, smaller)


def photo_pair(
    data: bytes, findings: list[Finding], parts: Sequence[PartInstance] = ()
) -> tuple[Image.Image, Image.Image]:
    """The photo, and a copy with every damage coloured and numbered as in the table.

    The parts that a damage is linked to are outlined, if the report has their masks.
    """
    with Image.open(io.BytesIO(data)) as opened:
        opened.draft("RGB", (PHOTO_SIDE_PX, PHOTO_SIDE_PX))  # fast decoding of large JPEGs
        photo = opened.convert("RGB")
    photo.thumbnail((PHOTO_SIDE_PX, PHOTO_SIDE_PX))
    marked = photo.copy()
    line = max(2, max(photo.size) // 350)
    linked = {f.association.part_ref for f in findings} - {None}
    for ref in sorted(r for r in linked if r is not None and r < len(parts)):
        marked.paste(PART_COLOUR, mask=_inner_edge(_mask_image(parts[ref].mask, photo.size), line))
    font = ImageFont.truetype(str(FONTS / "DejaVuSans-Bold.ttf"), max(14, max(photo.size) // 32))
    labels = []
    for number, finding in enumerate(findings, start=1):
        mask = _mask_image(finding.damage.mask, photo.size)
        tint = ImageChops.multiply(mask, Image.new("L", photo.size, 115))
        marked.paste(damage_colour(number), mask=tint)
        marked.paste(damage_colour(number), mask=_inner_edge(mask, line))
        x, y, _, _ = finding.damage.bbox_xywh
        height, width = finding.damage.mask.size
        labels.append((x * photo.width / width, y * photo.height / height, number))
    draw = ImageDraw.Draw(marked)
    pad = font.size // 4
    taken: list[tuple[float, float, float, float]] = []
    for left, top, number in labels:  # after all masks, so no number is covered
        box = draw.textbbox((0, 0), str(number), font=font)
        wide, high = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
        at_x, at_y = min(left, photo.width - wide), min(top, photo.height - high)
        for _ in range(len(taken)):  # move down until no other number is hidden
            hit = [
                t
                for t in taken
                if at_x < t[2] and t[0] < at_x + wide and at_y < t[3] and t[1] < at_y + high
            ]
            if not hit or max(t[3] for t in hit) + 1 + high > photo.height:
                break
            at_y = max(t[3] for t in hit) + 1
        taken.append((at_x, at_y, at_x + wide, at_y + high))
        draw.rectangle(
            taken[-1], fill=damage_colour(number), outline="white", width=max(1, line // 2)
        )
        draw.text((at_x + pad - box[0], at_y + pad - box[1]), str(number), font=font, fill="white")
    return photo, marked


@dataclass(frozen=True, slots=True)
class _Pictures:
    """Compressed, so that a report with many photos needs little memory."""

    original: bytes
    marked: bytes
    size: tuple[int, int]


def _pictures(section: ReportImageSection, load_photo: LoadPhoto) -> _Pictures | None:
    data = load_photo(section)
    if data is None:
        return None
    pair = photo_pair(data, section.findings, section.parts)
    files = []
    for image in pair:
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=88)
        files.append(buffer.getvalue())
    return _Pictures(files[0], files[1], pair[0].size)


# --------------------------------------------------------------------------- document
class _Document(FPDF):
    def __init__(self, snapshot: ReportSnapshot, version: int) -> None:
        super().__init__(format="A4")
        self.reference = f"Inspection {snapshot.inspection_id} · report version {version}"
        self.add_font("DejaVu", "", FONTS / "DejaVuSans.ttf")
        self.add_font("DejaVu", "B", FONTS / "DejaVuSans-Bold.ttf")
        self.set_text_shaping(True)  # Arabic titles, notes and file names
        self.set_creation_date(snapshot.generated_at)
        self.set_title("AutoInspect AI inspection report")
        self.set_margin(15)
        self.set_auto_page_break(True, margin=18)

    def footer(self) -> None:
        self.set_y(-13)
        self.set_font("DejaVu", "", 7)
        self.set_text_color(*GREY)
        self.cell(0, 5, f"{self.reference} · page {self.page_no()}", align="C")
        self.set_text_color(0)

    def banner(self) -> None:
        self.set_fill_color(*NAVY)
        self.rect(0, 0, self.w, 30, style="F")
        self.image(ASSETS / "logo.svg", x=self.l_margin, y=7, w=16, h=16)
        self.set_text_color(255)
        self.set_xy(self.l_margin + 20, 8)
        self.set_font("DejaVu", "B", 15)
        self.cell(0, 7, "Vehicle damage report", new_x=XPos.LEFT, new_y=YPos.NEXT)
        self.set_font("DejaVu", "", 8.5)
        self.cell(0, 6, "AutoInspect AI · preliminary assessment of visible exterior damage")
        self.set_text_color(0)
        self.set_xy(self.l_margin, 36)

    def space_for(self, height: float) -> None:
        if self.get_y() + height > self.page_break_trigger:
            self.add_page()

    def heading(self, text: str, size: float = 12) -> None:
        self.space_for(30)
        self.ln(3)
        self.line_of(text, size, bold=True)
        self.ln(1)

    def line_of(
        self, text: str, size: float = 9, *, bold: bool = False, grey: bool = False
    ) -> None:
        self.set_font("DejaVu", "B" if bold else "", size)
        self.set_text_color(*(GREY if grey else (0, 0, 0)))
        self.multi_cell(0, size * 0.55, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="L")
        self.set_text_color(0)

    def notice(self, text: str) -> None:
        """A shaded box for the one statement that every reader has to see."""
        self.ln(3)
        self.space_for(20)
        self.set_font("DejaVu", "", 8.5)
        self.set_fill_color(255, 247, 237)
        self.set_draw_color(*DAMAGE_COLOURS[0])
        self.multi_cell(
            0, 5, text, border="L", fill=True, padding=(2, 3), new_x=XPos.LMARGIN, new_y=YPos.NEXT
        )
        self.set_draw_color(0)

    def grid(
        self,
        rows: Sequence[tuple[str, ...]],
        widths: tuple[int, ...],
        *,
        header: bool,
        numbered: bool = False,
        size: float = 8,
    ) -> None:
        """Lines between rows only. ``numbered``: the first cell has the colour of the damage."""
        self.set_font("DejaVu", "", size)
        self.set_draw_color(*RULE)
        self.set_fill_color(255)  # cells without a colour of their own take the current one
        with self.table(
            col_widths=widths,
            first_row_as_headings=header,
            headings_style=FontFace(emphasis="BOLD", fill_color=LIGHT),
            borders_layout="HORIZONTAL_LINES",
            line_height=size * 0.6,
            padding=1,
            text_align="LEFT",
        ) as table:
            for index, cells in enumerate(rows):
                row = table.row()
                for column, text in enumerate(cells):
                    style = None
                    if numbered and column == 0 and index:
                        style = FontFace(
                            emphasis="BOLD",
                            color=(255, 255, 255),
                            fill_color=damage_colour(index),
                        )
                    row.cell(text, style=style)
        self.set_draw_color(0)


def render_pdf(snapshot: ReportSnapshot, version: int, load_photo: LoadPhoto) -> bytes:
    pictures = [_pictures(section, load_photo) for section in snapshot.images]
    pdf = _Document(snapshot, version)
    pdf.add_page()
    pdf.banner()
    processed = [i for i in snapshot.images if i.analysis_status is ImageAnalysisStatus.PROCESSED]
    pdf.grid(
        [
            ("Inspection", snapshot.inspection_title),
            ("Vehicle", snapshot.vehicle or "Not specified"),
            ("Inspection created", when(snapshot.inspection_created_at)),
            ("Report generated", when(snapshot.generated_at)),
            ("Photos analysed", f"{len(processed)} of {len(snapshot.images)}"),
        ],
        (28, 72),
        header=False,
        size=8.5,
    )
    pdf.notice(snapshot.disclaimers[0])

    columns = (has_severity(snapshot), has_cost(snapshot))
    sections = list(enumerate(zip(snapshot.images, pictures, strict=True), 1))
    alone = len(sections) == 1  # one photo needs no overview: its result starts on the first page
    pdf.heading(headline(snapshot.images[0]) if alone else "Summary")
    if not alone:  # above the cards, so that no single line is left over for another page
        pdf.line_of(
            "The photos are not added up, because the same damage can appear in several photos.",
            8,
            grey=True,
        )
        _left_out(pdf, snapshot)
        pdf.ln(2)
    for number, (section, picture) in sections:
        if alone:
            pdf.line_of(f"Photo: {section.filename}", 8, grey=True)
            pdf.ln(1)
            _photo_result(pdf, section, picture, columns)
            pdf.ln(2)
        else:
            _summary_card(pdf, number, section, picture)
    if alone:
        _left_out(pdf, snapshot)
    if snapshot.notes:
        pdf.heading("Notes from the user")
        pdf.line_of(snapshot.notes)

    if not alone:
        for number, (section, picture) in sections:
            pdf.add_page()
            pdf.heading(f"Photo {number}: {section.filename}")
            _photo_result(pdf, section, picture, columns)
    pdf.heading("What this report covers", 10)
    for text in snapshot.disclaimers:
        pdf.line_of(f"• {text}", 8)

    pdf.heading("Models and settings used", 10)
    if snapshot.model_versions:
        rows = [("Stage", "Version", "File hash (SHA-256)")]
        rows += [
            (words(m.task), f"{m.name} {m.version}", (m.artifact_sha256 or "-")[:16])
            for m in snapshot.model_versions
        ]
        pdf.grid(rows, (30, 45, 25), header=True, size=7)
    settings = [f"{words(k)}: {v:.3g}" for k, v in snapshot.score_thresholds.items()]
    settings.append(f"Report template: {snapshot.template_version}")
    pdf.ln(1)
    pdf.line_of(" · ".join(settings), 7, grey=True)
    return bytes(pdf.output())


def _left_out(pdf: _Document, snapshot: ReportSnapshot) -> None:
    for text in missing_results(snapshot):
        pdf.line_of(text, 8, grey=True)


def _summary_card(
    pdf: _Document, number: int, section: ReportImageSection, picture: _Pictures | None
) -> None:
    box_width, box_height, gap = 36.0, 27.0, 5.0
    pdf.space_for(box_height + 4)
    top = pdf.get_y()
    if picture is None:
        pdf.set_fill_color(*LIGHT)
        pdf.rect(pdf.l_margin, top, box_width, box_height, style="F")
    else:
        pdf.image(
            io.BytesIO(picture.marked),
            x=pdf.l_margin,
            y=top,
            w=box_width,
            h=box_height,
            keep_aspect_ratio=True,
        )
    left = pdf.l_margin + box_width + gap
    pdf.set_left_margin(left)
    pdf.set_xy(left, top + 1)
    pdf.line_of(f"Photo {number}: {_short(section.filename, 50)}", 8, grey=True)
    pdf.ln(0.5)
    pdf.line_of(headline(section), 11.5, bold=True)
    pdf.ln(1)
    if section.findings:
        pdf.line_of(_short(by_part(section), 260), 8.5)
    elif section.analysis_status is ImageAnalysisStatus.PROCESSED:
        pdf.line_of("This does not mean that the vehicle is undamaged.", 8.5)
    pdf.set_left_margin(pdf.r_margin)
    pdf.set_xy(pdf.l_margin, max(pdf.get_y(), top + box_height) + 3)


def _short(text: str, length: int) -> str:
    return text if len(text) <= length else text[: length - 1].rstrip() + "…"


def _photo_result(
    pdf: _Document,
    section: ReportImageSection,
    picture: _Pictures | None,
    columns: tuple[bool, bool],
) -> None:
    processed = section.analysis_status is ImageAnalysisStatus.PROCESSED
    if picture is None:
        pdf.line_of("This photo is not available any more.", grey=True)
    else:
        _photo_pictures(pdf, section, picture, side_by_side=processed and bool(section.findings))
    pdf.ln(2)
    if not processed:
        reason = words(section.error_code or "not processed").lower()
        pdf.line_of(f"This photo could not be analysed ({reason}). It has no results.")
        return
    if not section.findings:
        pdf.line_of("The model found no damage above its score limit in this photo.", bold=True)
        pdf.line_of("This does not mean that the vehicle is undamaged.")
        return
    severity, cost = columns
    rows = [
        ("#", "Damage", "Part", "Damaged share", "Model score")
        + (("Severity",) if severity else ())
        + (("Repair cost",) if cost else ())
    ]
    rows += [
        (
            str(i),
            words(f.damage.class_label),
            part_text(f),
            ratio_text(f),
            f"{f.damage.confidence:.2f}",
        )
        + ((severity_text(f),) if severity else ())
        + ((cost_text(f),) if cost else ())
        for i, f in enumerate(section.findings, start=1)
    ]
    widths = (6, 22, 32, 18, 16) + ((16,) if severity else ()) + ((18,) if cost else ())
    pdf.grid(rows, widths, header=True, numbered=True)
    pdf.ln(1)
    pdf.line_of(
        "Damaged share: visible damaged area divided by the visible area of the part. Model score: "
        "how strongly the model responded, not a probability."
        + (SEVERITY_NOTE if severity else ""),
        7,
        grey=True,
    )


def _photo_pictures(
    pdf: _Document, section: ReportImageSection, picture: _Pictures, *, side_by_side: bool
) -> None:
    """The marked photo large, the original small beside it with the meaning of the colours."""
    gap, limit = 5.0, 115.0
    ratio = picture.size[0] / picture.size[1]
    width = min(122.0, limit * ratio)
    height = width / ratio
    top = pdf.get_y()
    file = picture.marked if side_by_side else picture.original
    pdf.image(io.BytesIO(file), x=pdf.l_margin, y=top, w=width, h=height)
    if not side_by_side:
        pdf.set_y(top + height + 1)
        return
    left = pdf.l_margin + width + gap
    small = min(pdf.w - pdf.r_margin - left, 60.0 * ratio)
    pdf.image(io.BytesIO(picture.original), x=left, y=top, w=small, h=small / ratio)
    pdf.set_left_margin(left)
    pdf.set_xy(left, top + small / ratio + 1)
    pdf.line_of("Original photo", 7, grey=True)
    pdf.ln(2)
    pdf.line_of("Coloured area: damage found by the model, numbered as in the table.", 7.5)
    if section.parts and any(f.association.part_ref is not None for f in section.findings):
        pdf.ln(1)
        pdf.line_of("Light blue line: the part that a damage is linked to.", 7.5)
    pdf.set_left_margin(pdf.r_margin)
    pdf.set_xy(pdf.l_margin, max(pdf.get_y(), top + height) + 1)
