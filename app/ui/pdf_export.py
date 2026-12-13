"""PDF export functionality for PresyoPH reports."""

import io
from datetime import datetime
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import HRFlowable

from app import theme
from app.ui import tokens
from backend import data

# Register DejaVu Sans for Unicode peso sign support
FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
DEJAVU_REGULAR = FONT_DIR / "DejaVuSans.ttf"
DEJAVU_BOLD = FONT_DIR / "DejaVuSans-Bold.ttf"
DEJAVU_OBLIQUE = FONT_DIR / "DejaVuSans-Oblique.ttf"
DEJAVU_BOLD_OBLIQUE = FONT_DIR / "DejaVuSans-BoldOblique.ttf"

for font_path, font_name in [
    (DEJAVU_REGULAR, "DejaVu"),
    (DEJAVU_BOLD, "DejaVu-Bold"),
    (DEJAVU_OBLIQUE, "DejaVu-Oblique"),
    (DEJAVU_BOLD_OBLIQUE, "DejaVu-BoldOblique"),
]:
    if font_path.exists():
        pdfmetrics.registerFont(TTFont(font_name, str(font_path)))

FONT = "DejaVu" if DEJAVU_REGULAR.exists() else "Helvetica"
FONT_BOLD = "DejaVu-Bold" if DEJAVU_BOLD.exists() else "Helvetica-Bold"
FONT_OBLIQUE = "DejaVu-Oblique" if DEJAVU_OBLIQUE.exists() else "Helvetica-Oblique"
FONT_BOLD_OBLIQUE = "DejaVu-BoldOblique" if DEJAVU_BOLD_OBLIQUE.exists() else "Helvetica-BoldOblique"

PAGE_WIDTH, PAGE_HEIGHT = A4
LEFT_MARGIN = 16 * mm
RIGHT_MARGIN = 16 * mm
TOP_MARGIN = 16 * mm
BOTTOM_MARGIN = 16 * mm

CONTENT_WIDTH = PAGE_WIDTH - LEFT_MARGIN - RIGHT_MARGIN

ACCENT_COLOR = colors.HexColor("#1F6B4A")
MUTED_COLOR = colors.HexColor("#6B7A72")
INK_COLOR = colors.HexColor("#14261D")
WHITE = colors.white
TABLE_BORDER = colors.HexColor("#D0D8D4")

styles = getSampleStyleSheet()

styles.add(ParagraphStyle(
    "ReportTitle", parent=styles["Title"],
    fontSize=17, leading=21, textColor=INK_COLOR,
    fontName=FONT_BOLD, spaceAfter=6, alignment=TA_LEFT
))
styles.add(ParagraphStyle(
    "ReportSubtitle", parent=styles["Normal"],
    fontSize=9, leading=12, textColor=MUTED_COLOR,
    fontName=FONT, spaceAfter=2, alignment=TA_LEFT
))
styles.add(ParagraphStyle(
    "SectionHeading", parent=styles["Heading2"],
    fontSize=11, leading=14, textColor=ACCENT_COLOR,
    fontName=FONT_BOLD, spaceBefore=12, spaceAfter=6,
    borderWidth=0, borderPadding=0, alignment=TA_LEFT
))
styles.add(ParagraphStyle(
    "BodyText2", parent=styles["Normal"],
    fontSize=10, leading=13, textColor=INK_COLOR,
    fontName=FONT, spaceAfter=4, alignment=TA_LEFT
))
styles.add(ParagraphStyle(
    "BulletText", parent=styles["Normal"],
    fontSize=10, leading=13, textColor=INK_COLOR,
    fontName=FONT, leftIndent=16, bulletIndent=6,
    spaceAfter=3, bulletFontName=FONT, bulletFontSize=10, alignment=TA_LEFT
))
styles.add(ParagraphStyle(
    "TableHeader", parent=styles["Normal"],
    fontSize=9, leading=11, textColor=INK_COLOR,
    fontName=FONT_BOLD, alignment=TA_LEFT
))
styles.add(ParagraphStyle(
    "TableHeaderRight", parent=styles["Normal"],
    fontSize=9, leading=11, textColor=INK_COLOR,
    fontName=FONT_BOLD, alignment=TA_RIGHT
))
styles.add(ParagraphStyle(
    "TableCell", parent=styles["Normal"],
    fontSize=9, leading=11, textColor=INK_COLOR,
    fontName=FONT, alignment=TA_LEFT
))
styles.add(ParagraphStyle(
    "TableCellRight", parent=styles["Normal"],
    fontSize=9, leading=11, textColor=INK_COLOR,
    fontName=FONT, alignment=TA_RIGHT
))
styles.add(ParagraphStyle(
    "FooterText", parent=styles["Normal"],
    fontSize=7, leading=9, textColor=MUTED_COLOR,
    fontName=FONT, alignment=TA_CENTER
))
styles.add(ParagraphStyle(
    "DisclaimerText", parent=styles["Normal"],
    fontSize=8, leading=10, textColor=MUTED_COLOR,
    fontName=FONT_OBLIQUE, spaceBefore=10
))
styles.add(ParagraphStyle(
    "SourcesText", parent=styles["Normal"],
    fontSize=9, leading=12, textColor=MUTED_COLOR,
    fontName=FONT, spaceBefore=6
))
styles.add(ParagraphStyle(
    "LimitationsText", parent=styles["Normal"],
    fontSize=9, leading=12, textColor=MUTED_COLOR,
    fontName=FONT, spaceBefore=6
))


def _format_peso(value):
    """Format a value as Philippine peso with Unicode peso sign."""
    if value is None:
        return "–"
    return f"₱{value:,.2f}"


def _format_number(value, decimals=2):
    """Format a number with commas."""
    if value is None:
        return "–"
    return f"{value:,.{decimals}f}"


def _format_pct(value):
    """Format a percentage."""
    if value is None:
        return "–"
    return f"{value:+.1f}%"


def _compute_col_widths(headers, rows, min_widths=None):
    """Compute column widths based on content."""
    num_cols = len(headers)
    if num_cols == 0:
        return []

    # Estimate character widths (approximate for 9pt font)
    char_width = 2.8  # mm per character at 9pt

    col_widths = [0] * num_cols
    min_widths = min_widths or [0] * num_cols

    for i in range(num_cols):
        max_chars = len(str(headers[i]))
        for row in rows:
            if i < len(row):
                cell_str = str(row[i])
                if isinstance(row[i], (int, float)):
                    cell_str = _format_number(row[i]) if i > 0 else _format_number(row[i])
                max_chars = max(max_chars, len(cell_str))
        col_widths[i] = max(max_chars * char_width, min_widths[i])

    # Scale to fit content width
    total = sum(col_widths)
    if total > CONTENT_WIDTH:
        scale = CONTENT_WIDTH / total
        col_widths = [w * scale for w in col_widths]
    elif total < CONTENT_WIDTH * 0.8:
        # Distribute extra space proportionally
        scale = (CONTENT_WIDTH * 0.9) / total
        col_widths = [w * scale for w in col_widths]

    return col_widths


def _make_table(data_rows):
    """Create a styled table from data rows."""
    if not data_rows:
        return Spacer(1, 0)

    headers = data_rows[0]
    rows = data_rows[1:]

    # Minimum widths: give category column more space
    min_widths = [50 * mm] + [25 * mm] * (len(headers) - 1)
    col_widths = _compute_col_widths(headers, rows, min_widths)

    table_data = []
    for i, row in enumerate(data_rows):
        if i == 0:
            table_data.append([Paragraph(str(cell), styles["TableHeader"] if j == 0 else styles["TableHeaderRight"]) for j, cell in enumerate(row)])
        else:
            formatted_row = []
            for j, cell in enumerate(row):
                if isinstance(cell, (int, float)):
                    if j == 0:
                        formatted_row.append(Paragraph(_format_number(cell), styles["TableCell"]))
                    else:
                        formatted_row.append(Paragraph(_format_number(cell), styles["TableCellRight"]))
                else:
                    formatted_row.append(Paragraph(str(cell), styles["TableCell"]))
            table_data.append(formatted_row)

    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        # Header row
        ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 4),
        ("TOPPADDING", (0, 0), (-1, 0), 4),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, ACCENT_COLOR),
        # Data rows
        ("FONTNAME", (0, 1), (-1, -1), FONT),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("TOPPADDING", (0, 1), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        # Horizontal lines only
        ("LINEBELOW", (0, 1), (-1, -2), 0.4, TABLE_BORDER),
        ("LINEBELOW", (0, -1), (-1, -1), 0.75, ACCENT_COLOR),
        # No vertical borders
    ]))
    return table


def _header_footer(canvas, doc):
    """Draw header and footer on each page."""
    canvas.saveState()

    # Footer
    canvas.setFont(FONT, 7)
    canvas.setFillColor(MUTED_COLOR)
    page_num = doc.page
    canvas.drawCentredString(PAGE_WIDTH / 2, BOTTOM_MARGIN - 8,
                             f"PresyoPH  |  Page {page_num}")

    # Footer line
    canvas.setStrokeColor(TABLE_BORDER)
    canvas.setLineWidth(0.4)
    canvas.line(LEFT_MARGIN, BOTTOM_MARGIN + 4,
                PAGE_WIDTH - RIGHT_MARGIN, BOTTOM_MARGIN + 4)

    canvas.restoreState()


def _build_story(report_data):
    """Build the PDF story (content flowables) from report data."""
    story = []

    # Title block
    story.append(Paragraph(f"PresyoPH: {report_data['kind']}", styles["ReportTitle"]))

    # Metadata row
    meta_text = (
        f"Geographic Coverage: {report_data['scope']}  |  "
        f"Reporting Period: {report_data['coverage']}  |  "
        f"Latest Data: {report_data['latest_data']}  |  "
        f"Generated: {report_data['generated'].strftime('%B %d, %Y %H:%M')}"
    )
    story.append(Paragraph(meta_text, styles["ReportSubtitle"]))
    story.append(Spacer(1, 8))

    # Thin separator
    story.append(HRFlowable(width="100%", thickness=0.5, color=ACCENT_COLOR, spaceAfter=10))

    # Overview
    story.append(Paragraph("Overview", styles["SectionHeading"]))
    story.append(Paragraph(report_data["overview"], styles["BodyText2"]))
    story.append(Spacer(1, 6))

    # Key Findings
    story.append(Paragraph("Key Findings", styles["SectionHeading"]))
    for finding in report_data["findings"]:
        story.append(Paragraph(finding, styles["BulletText"], bulletText="•"))
    story.append(Spacer(1, 6))

    # Data Table
    story.append(Paragraph("Data", styles["SectionHeading"]))
    story.append(_make_table(report_data["table"]))
    story.append(Spacer(1, 8))

    # Household Implications
    if report_data.get("implications"):
        story.append(Paragraph("Household Implications", styles["SectionHeading"]))
        for impl in report_data["implications"]:
            story.append(Paragraph(impl, styles["BulletText"], bulletText="•"))
        story.append(Spacer(1, 6))

    # Sources
    story.append(Paragraph("Sources", styles["SectionHeading"]))
    story.append(Paragraph(tokens.PSA_ATTRIBUTION, styles["SourcesText"]))
    story.append(Spacer(1, 4))

    # Limitations
    if report_data.get("limitations"):
        story.append(Paragraph("Limitations", styles["SectionHeading"]))
        for lim in report_data["limitations"]:
            story.append(Paragraph(lim, styles["BulletText"], bulletText="•"))

    # Forecast disclaimer for forecast report
    if report_data["kind"] == "CPI Forecast and Model Results":
        story.append(Spacer(1, 6))
        story.append(Paragraph(tokens.FORECAST_DISCLAIMER, styles["DisclaimerText"]))

    return story


def _generate_filename(report_type, area, period):
    """Generate a descriptive filename."""
    type_slug = report_type.lower().replace(" ", "_").replace("-", "_")
    area_slug = area.lower().replace(" ", "_").replace("(", "").replace(")", "").replace(",", "")
    period_slug = period.replace(" ", "_").replace(",", "")
    return f"PresyoPH_{type_slug}_{area_slug}_{period_slug}.pdf"


def generate_pdf_report(report_data):
    """Generate a PDF report from report data and return bytes."""
    buffer = io.BytesIO()

    doc = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=LEFT_MARGIN,
        rightMargin=RIGHT_MARGIN,
        topMargin=TOP_MARGIN,
        bottomMargin=BOTTOM_MARGIN,
        title=f"PresyoPH: {report_data['kind']}",
        author="PresyoPH",
    )

    frame = Frame(
        LEFT_MARGIN, BOTTOM_MARGIN,
        CONTENT_WIDTH, PAGE_HEIGHT - TOP_MARGIN - BOTTOM_MARGIN,
        id="main"
    )

    doc.addPageTemplates([
        PageTemplate(id="first", frames=[frame], onPage=_header_footer),
        PageTemplate(id="later", frames=[frame], onPage=_header_footer),
    ])

    story = _build_story(report_data)
    doc.build(story)

    buffer.seek(0)
    return buffer.getvalue()


def _get_latest_data_str(month, area, report_type):
    """Get a string describing the latest available data."""
    try:
        if report_type == "CPI Forecast and Model Results":
            latest = data.get_latest(area)
            date_str = latest["cpi"]["date"].strftime("%B %Y")
            return f"CPI and inflation data as of {date_str}"
        elif report_type == "Household Purchasing Power":
            latest = data.get_latest(area)
            date_str = latest["purchasing_power"]["date"].strftime("%B %Y")
            return f"Purchasing power data as of {date_str}; FIES data from 2023"
        elif report_type == "Regional Comparison":
            latest = data.get_latest(data.NATIONAL)
            date_str = latest["cpi"]["date"].strftime("%B %Y")
            return f"Regional CPI and inflation data as of {date_str}"
        elif report_type == "Commodity Price Trends":
            latest = data.get_latest(area)
            date_str = latest["cpi"]["date"].strftime("%B %Y")
            return f"Category-level CPI data as of {date_str}"
        else:
            latest = data.get_latest(area)
            date_str = latest["cpi"]["date"].strftime("%B %Y")
            return f"CPI and inflation data as of {date_str}"
    except Exception:
        return "Latest data period unavailable"


def build_cost_of_living_report(month, area):
    """Build Cost-of-Living Summary report data."""
    findings, table = cost_of_living_summary(month, area)
    latest_data = _get_latest_data_str(month, area, "Cost-of-Living Summary")

    latest = data.get_latest(area)
    cpi_val = latest["cpi"]["value"]
    inf_val = latest["inflation"]["value"]
    pp_val = latest["purchasing_power"]["value"]

    overview = (
        f"This report summarizes the cost of living in {area_label(area)} as of {month_label(month)}. "
        f"The Consumer Price Index (CPI) stands at {cpi_val:,.1f} (2018=100), "
        f"with year-on-year inflation at {inf_val:.1f}%. "
        f"The purchasing power of the peso is {_format_peso(pp_val)}, meaning ₱100 in 2018 "
        f"is now worth about {_format_peso(pp_val * 100)} in today's prices. "
        f"The table below shows CPI, inflation, and month-on-month changes by category."
    )

    implications = [
        f"A CPI of {cpi_val:,.1f} means prices have risen about {((cpi_val / 100) - 1) * 100:.0f}% since 2018. "
        f"A family that spent {_format_peso(50000)} on essentials in 2018 would need roughly {_format_peso(50000 * cpi_val / 100)} today for the same basket.",
        f"With inflation at {inf_val:.1f}%, the peso loses about {inf_val:.1f} centavos of purchasing power per year. "
        f"If your income doesn't grow at least this fast, your real standard of living declines.",
        "Categories with the largest price increases (shown below) deserve attention in household budgeting. "
        "Food and transport typically have the biggest impact on daily expenses.",
    ]

    limitations = [
        "CPI measures average price changes for a fixed basket; individual experiences may differ based on spending patterns.",
        "Regional CPI data may have different base periods or coverage than national figures.",
        "Month-on-month changes can be volatile; 12-month trends are more reliable for planning.",
    ]

    table_data = [table.columns.tolist()] + table.values.tolist()

    return {
        "kind": "Cost-of-Living Summary",
        "scope": area_label(area),
        "coverage": month_label(month),
        "latest_data": latest_data,
        "generated": datetime.now(),
        "overview": overview,
        "findings": findings,
        "table": table_data,
        "implications": implications,
        "limitations": limitations,
    }


def build_commodity_trends_report(month, area):
    """Build Commodity Price Trends report data."""
    findings, table = commodity_trends(month, area)
    latest_data = _get_latest_data_str(month, area, "Commodity Price Trends")

    latest = data.get_latest(area)
    all_items_change = table.attrs.get("all_items", 0) if hasattr(table, "attrs") else 0

    overview = (
        f"This report tracks commodity price trends in {area_label(area)} over the six months "
        f"ending {month_label(month)}. It shows which categories have risen fastest and slowest, "
        f"helping households identify where their budgets face the most pressure. "
        f"<b>Important:</b> CPI measures <b>relative price changes</b> (index numbers), "
        f"not actual product prices in pesos. A category with 10% CPI growth does not mean "
        f"every product in that category costs exactly 10% more."
    )

    implications = [
        f"Overall, prices across all categories changed by {all_items_change:+.1f}% over six months. "
        f"This is the broad measure of inflation households actually experience.",
        "Categories with the largest increases (e.g., food, transport) have the biggest impact on "
        "daily expenses. Households may need to adjust spending in these areas.",
        "Categories with smaller increases or declines (e.g., communication, recreation) may offer "
        "relative relief in the budget. Consider reallocating some spending toward these if needed.",
        "Remember: CPI is an average. Your personal inflation rate depends on what you actually buy. "
        "If you spend heavily on fast-rising categories, your effective inflation is higher.",
    ]

    limitations = [
        "CPI uses a fixed basket of goods; new products and quality changes are not immediately reflected.",
        "Six-month changes can be noisy; year-on-year changes are more stable for trend analysis.",
        "Regional data may have smaller sample sizes, leading to more volatile category estimates.",
        "CPI measures price changes, not absolute prices. Two regions with the same CPI can have very different actual costs.",
    ]

    table_data = [table.columns.tolist()] + table.values.tolist()

    return {
        "kind": "Commodity Price Trends",
        "scope": area_label(area),
        "coverage": f"6 months ending {month_label(month)}",
        "latest_data": latest_data,
        "generated": datetime.now(),
        "overview": overview,
        "findings": findings,
        "table": table_data,
        "implications": implications,
        "limitations": limitations,
    }


def build_household_purchasing_power_report(month, area):
    """Build Household Purchasing Power report data."""
    findings, table = household_purchasing_power(month, area)
    latest_data = _get_latest_data_str(month, area, "Household Purchasing Power")

    latest = data.get_latest(area)
    pp_val = latest["purchasing_power"]["value"]
    pp_prev = latest["purchasing_power"]["previous"]
    pp_change = pp_val - pp_prev if pp_prev else 0

    overview = (
        f"This report examines household purchasing power in {area_label(area)} as of {month_label(month)}. "
        f"The purchasing power of the peso is {_format_peso(pp_val)} (2018=₱1.00), "
        f"a change of {pp_change:+.2f} over the past year. "
        f"FIES 2023 data shows how income, expenditure, and savings vary across income deciles. "
        f"<b>Note:</b> FIES is a 2023 snapshot, not a monthly series. It is not a trend or forecast."
    )

    implications = [
        f"The peso's purchasing power of {_format_peso(pp_val)} means that ₱100 in 2018 buys only what {_format_peso(pp_val * 100)} "
        f"buys today. For a family earning {_format_peso(50000)}/month, this is equivalent to a real income loss of "
        f"{_format_peso(50000 * (1 - pp_val))}/month compared to 2018 if wages didn't keep up.",
        f"FIES 2023 shows the bottom 10% of families saved {table.iloc[1]['Savings rate (%)']:.1f}% of income, "
        f"while the top 10% saved {table.iloc[-1]['Savings rate (%)']:.1f}%. This wide gap means "
        f"price increases hurt low-income families proportionally more.",
        f"If your family income is {_format_peso(table.iloc[5]['Income (thousand pesos)'] * 1000)}/month (median), "
        f"expenditure is {_format_peso(table.iloc[5]['Expenditure (thousand pesos)'] * 1000)}/month, "
        f"leaving {_format_peso(table.iloc[5]['Savings (thousand pesos)'] * 1000)}/month for savings. "
        f"At {table.iloc[5]['Savings rate (%)']:.1f}% savings rate, it takes about "
        f"{100 / table.iloc[5]['Savings rate (%)']:.0f} months to save one month's income.",
        "Purchasing power erosion means the same nominal income buys less over time. "
        "Wage adjustments, productivity gains, or cost-cutting are needed to maintain living standards.",
    ]

    limitations = [
        "FIES 2023 is a one-time survey, not a monthly indicator. It does not capture changes since 2023.",
        "Purchasing power index is national/regional average; individual experience varies by consumption basket.",
        "FIES income and expenditure are annual averages; monthly cash flows can differ significantly.",
        "Decile rankings are based on total family income; per-capita measures would show different patterns.",
        "The peso purchasing power index assumes 2018=1.00; actual base period effects may apply.",
    ]

    table_data = [table.columns.tolist()] + table.values.tolist()

    return {
        "kind": "Household Purchasing Power",
        "scope": area_label(area),
        "coverage": month_label(month),
        "latest_data": latest_data,
        "generated": datetime.now(),
        "overview": overview,
        "findings": findings,
        "table": table_data,
        "implications": implications,
        "limitations": limitations,
    }


def build_regional_comparison_report(month, area):
    """Build Regional Comparison report data."""
    findings, table = regional_comparison(month, area)
    latest_data = _get_latest_data_str(month, area, "Regional Comparison")

    national_cpi = table.attrs.get("national", 0) if hasattr(table, "attrs") else 0

    overview = (
        f"This report compares regional economic indicators across all Philippine regions "
        f"as of {month_label(month)}. The national CPI benchmark is {national_cpi:.1f} (2018=100). "
        f"<b>Important:</b> A higher CPI in a region does <b>not</b> necessarily mean higher absolute "
        f"living costs. CPI measures <b>price changes since 2018</b>, not current price levels. "
        f"A region with CPI 140 and another with 130 both had price increases; the first region's prices "
        f"rose faster since 2018, but its current prices could still be lower."
    )

    implications = [
        f"Regions with CPI above the national average ({national_cpi:.1f}) experienced faster price growth "
        f"since 2018. Residents there may feel more inflation pressure even if absolute prices are similar.",
        f"Regions with below-average CPI had slower price growth. This doesn't mean they're cheaper—just "
        f"that prices rose less since the 2018 base.",
        "Inflation differences across regions affect purchasing power differently. A 5% inflation rate "
        "in a low-income region hurts more than 5% in a high-income region.",
        "For relocation or business decisions, look at actual price levels (not just CPI) and income levels. "
        "FIES regional income data provides better context for affordability comparisons.",
    ]

    limitations = [
        "CPI is a relative index (2018=100), not an absolute price level. Direct cost-of-living comparisons require price level data.",
        "Regional CPI baskets may differ in composition; comparisons should be made cautiously.",
        "Sample sizes vary by region; smaller regions may have more volatile estimates.",
        "FIES regional data is from 2023 and may not reflect current income distributions.",
        "This report covers regions only; provincial/city-level variation within regions can be large.",
    ]

    table_data = [table.columns.tolist()] + table.values.tolist()

    return {
        "kind": "Regional Comparison",
        "scope": "All regions",
        "coverage": month_label(month),
        "latest_data": latest_data,
        "generated": datetime.now(),
        "overview": overview,
        "findings": findings,
        "table": table_data,
        "implications": implications,
        "limitations": limitations,
    }


def build_forecast_report(month, area):
    """Build CPI Forecast and Model Results report data."""
    findings, table = forecast_results(month, area)
    latest_data = _get_latest_data_str(month, area, "CPI Forecast and Model Results")

    info = data.get_model_info()
    model_name = info["final_model"]

    overview = (
        f"This report presents CPI, inflation, and purchasing power forecasts for the next 12 months "
        f"based on the {model_name} model, selected for lowest overall error across six evaluation periods. "
        f"Forecasts include 95% prediction intervals (lower/upper bounds). "
        f"<b>Forecast uncertainty:</b> The shaded area in charts represents the range where actual values "
        f"are expected to fall 95% of the time. Wider intervals indicate greater uncertainty."
    )

    implications = [
        f"The model projects CPI to move from {table.iloc[0]['CPI']:.1f} next month to "
        f"{table.iloc[-1]['CPI']:.1f} in 12 months. This implies an average monthly inflation trajectory.",
        f"At the forecast inflation rate, a family spending {_format_peso(50000)}/month today would need "
        f"approximately {_format_peso(50000 * table.iloc[-1]['CPI'] / table.iloc[0]['CPI'])}/month in a year "
        f"to maintain the same consumption basket.",
        f"Purchasing power is projected to decline from {_format_peso(table.iloc[0]['Purchasing power'])} to "
        f"{_format_peso(table.iloc[-1]['Purchasing power'])} over 12 months, continuing the erosion trend.",
        "Households should treat forecasts as planning scenarios, not certainties. Build buffers for "
        "upside inflation risk (actual inflation higher than forecast).",
        f"Model performance: MAE {findings[2].split('MAE ')[1].split(',')[0]} points, "
        f"RMSE {findings[2].split('RMSE ')[1].split(',')[0]} points, "
        f"MAPE {findings[2].split('MAPE ')[1].split('%')[0]}%. "
        f"Lower errors mean more reliable forecasts, but all models have uncertainty.",
    ]

    limitations = [
        "Forecasts are statistical estimates based only on historical CPI patterns. "
        "They do not account for fuel prices, weather, disasters, policy changes, or other unexpected events.",
        "Prediction intervals reflect statistical uncertainty only, not structural breaks or regime changes.",
        "Model selection is based on past performance, which does not guarantee future accuracy.",
        "Forecasts are national-level; regional forecasts may differ significantly.",
        "12-month horizon is relatively long for monthly CPI; near-term forecasts are more reliable.",
        "The model assumes historical relationships persist; structural changes (e.g., tax reform, supply shocks) can invalidate forecasts.",
    ]

    table_data = [table.columns.tolist()] + table.values.tolist()

    return {
        "kind": "CPI Forecast and Model Results",
        "scope": "Philippines (national)",
        "coverage": "Next 12 months",
        "latest_data": latest_data,
        "generated": datetime.now(),
        "overview": overview,
        "findings": findings,
        "table": table_data,
        "implications": implications,
        "limitations": limitations,
    }


BUILDERS = {
    "Cost-of-Living Summary": build_cost_of_living_report,
    "Commodity Price Trends": build_commodity_trends_report,
    "Household Purchasing Power": build_household_purchasing_power_report,
    "Regional Comparison": build_regional_comparison_report,
    "CPI Forecast and Model Results": build_forecast_report,
}


def build_report_data(kind, month, area):
    """Build report data and generate PDF bytes."""
    if kind not in BUILDERS:
        raise ValueError(f"Unknown report type: {kind}")
    report_data = BUILDERS[kind](month, area)
    return generate_pdf_report(report_data)


def get_report_data(kind, month, area):
    """Get report data dict (without generating PDF)."""
    if kind not in BUILDERS:
        raise ValueError(f"Unknown report type: {kind}")
    return BUILDERS[kind](month, area)


def area_label(name):
    from app.ui.layout import area_label as _area_label
    return _area_label(name)


def month_label(value):
    from app.ui.layout import month_label as _month_label
    return _month_label(value)


def cost_of_living_summary(month, area):
    from app.pages.report_calculations import cost_of_living_summary as _cost_of_living_summary
    return _cost_of_living_summary(month, area)


def commodity_trends(month, area):
    from app.pages.report_calculations import commodity_trends as _commodity_trends
    return _commodity_trends(month, area)


def household_purchasing_power(month, area):
    from app.pages.report_calculations import household_purchasing_power as _household_purchasing_power
    return _household_purchasing_power(month, area)


def regional_comparison(month, area):
    from app.pages.report_calculations import regional_comparison as _regional_comparison
    return _regional_comparison(month, area)


def forecast_results(month, area):
    from app.pages.report_calculations import forecast_results as _forecast_results
    return _forecast_results(month, area)