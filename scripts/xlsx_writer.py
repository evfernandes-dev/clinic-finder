#!/usr/bin/env python3
"""Minimal XLSX writer used when openpyxl is not installed.

The output follows the standard clinic-finder visual sheet: black header with
white bold text, compact columns, domain hyperlinks in blue and confirmed
WhatsApp phone cells in green. It only uses the Python standard library and
writes the OOXML package directly, so the XLSX is always generated even in a
clean Python installation.
"""

from __future__ import annotations

import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

GREEN_FILL = "FFC6EFCE"
GREEN_FONT = "FF006100"
GREEN_BORDER = "FF00B050"
HEADER_FILL = "FF000000"
LINK_FONT = "FF0000FF"

STYLE_DEFAULT = 0
STYLE_HEADER = 1
STYLE_BODY = 2
STYLE_GREEN = 3
STYLE_LINK = 4

XML_HEADER = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'


def _column_letter(index: int) -> str:
    """Return the Excel column letter for a 1-based index."""
    letters = []
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        letters.append(chr(65 + remainder))
    return "".join(reversed(letters))


def _cell(ref: str, value: str, style: int) -> str:
    if value == "" and style in (STYLE_DEFAULT, STYLE_BODY):
        return ""
    return (
        f'<c r="{ref}" s="{style}" t="inlineStr">'
        f"<is><t>{escape(value)}</t></is></c>"
    )


def _sheet_name(value: str) -> str:
    text = re.sub(r"[\[\]:*?/\\]", "", value or "").strip()
    return text[:31] or "Clinicas"


def _width_xml(widths) -> str:
    columns = []
    for index, width in enumerate(widths, 1):
        columns.append(
            f'<col min="{index}" max="{index}" '
            f'width="{float(width):.2f}" customWidth="1"/>'
        )
    return "<cols>" + "".join(columns) + "</cols>" if columns else ""


def _styles_xml() -> str:
    return (
        XML_HEADER
        + '<styleSheet xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main">'
        '<fonts count="4">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/>'
        '<name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="' + GREEN_FONT + '"/>'
        '<name val="Calibri"/></font>'
        '<font><u/><sz val="11"/><color rgb="' + LINK_FONT + '"/>'
        '<name val="Calibri"/></font>'
        "</fonts>"
        '<fills count="4">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid">'
        '<fgColor rgb="' + HEADER_FILL + '"/><bgColor indexed="64"/>'
        "</patternFill></fill>"
        '<fill><patternFill patternType="solid">'
        '<fgColor rgb="' + GREEN_FILL + '"/><bgColor indexed="64"/>'
        "</patternFill></fill>"
        "</fills>"
        '<borders count="2">'
        "<border><left/><right/><top/><bottom/><diagonal/></border>"
        '<border>'
        '<left style="thin"><color rgb="' + GREEN_BORDER + '"/></left>'
        '<right style="thin"><color rgb="' + GREEN_BORDER + '"/></right>'
        '<top style="thin"><color rgb="' + GREEN_BORDER + '"/></top>'
        '<bottom style="thin"><color rgb="' + GREEN_BORDER + '"/></bottom>'
        "<diagonal/></border>"
        "</borders>"
        '<cellStyleXfs count="1">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>'
        "</cellStyleXfs>"
        '<cellXfs count="5">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" '
        'applyFont="1" applyFill="1" applyAlignment="1">'
        '<alignment horizontal="left" vertical="center"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" '
        'applyAlignment="1"><alignment vertical="top"/></xf>'
        '<xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" '
        'applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
        '<alignment vertical="top"/></xf>'
        '<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" '
        'applyFont="1" applyAlignment="1">'
        '<alignment vertical="top"/></xf>'
        "</cellXfs>"
        '<cellStyles count="1">'
        '<cellStyle name="Normal" xfId="0" builtinId="0"/>'
        "</cellStyles>"
        "</styleSheet>"
    )


def write_xlsx(
    path,
    headers,
    rows,
    links,
    *,
    sheet_name="Clinicas",
    phone_column=-1,
    confirmed_rows=(),
    widths=None,
) -> None:
    """Write a styled XLSX using only the standard library.

    ``rows`` and ``links`` are parallel matrices of visible text and hyperlink
    targets. ``phone_column`` is 0-based; ``confirmed_rows`` uses sheet row
    numbers (2 is the first data row).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = [str(header) for header in headers]
    column_count = len(headers)
    row_count = len(rows)
    confirmed = set(confirmed_rows)
    widths = list(widths or [16] * column_count)

    sheet_rows = []
    hyperlinks = []
    for row_index, row in enumerate(rows, 2):
        cells = []
        link_row = links[row_index - 2] if row_index - 2 < len(links) else []
        for column_index in range(column_count):
            value = str(row[column_index]) if column_index < len(row) else ""
            target = (
                link_row[column_index]
                if column_index < len(link_row)
                else ""
            )
            if row_index in confirmed and column_index == phone_column:
                style = STYLE_GREEN
            elif target:
                style = STYLE_LINK
            else:
                style = STYLE_BODY
            ref = f"{_column_letter(column_index + 1)}{row_index}"
            cells.append(_cell(ref, value, style))
            if target:
                hyperlinks.append((ref, target))
        sheet_rows.append(
            f'<row r="{row_index}">' + "".join(cells) + "</row>"
        )

    header_cells = []
    for column_index, header in enumerate(headers, 1):
        ref = f"{_column_letter(column_index)}1"
        header_cells.append(_cell(ref, header, STYLE_HEADER))
    header_row = '<row r="1">' + "".join(header_cells) + "</row>"

    dimensions = f"A1:{_column_letter(column_count)}{max(row_count + 1, 1)}"

    hyperlink_xml = ""
    sheet_rels = ""
    if hyperlinks:
        items = []
        rels = []
        for number, (ref, target) in enumerate(hyperlinks, 1):
            rel_id = f"rId{number}"
            items.append(f'<hyperlink ref="{ref}" r:id="{rel_id}"/>')
            rels.append(
                '<Relationship Id="' + rel_id + '" '
                'Type="http://schemas.openxmlformats.org/officeDocument/'
                '2006/relationships/hyperlink" '
                f"Target={quoteattr(target)} TargetMode=\"External\"/>"
            )
        hyperlink_xml = "<hyperlinks>" + "".join(items) + "</hyperlinks>"
        sheet_rels = (
            XML_HEADER
            + '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships">'
            + "".join(rels)
            + "</Relationships>"
        )

    sheet = (
        XML_HEADER
        + '<worksheet xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/'
        '2006/relationships">'
        f'<dimension ref="{dimensions}"/>'
        '<sheetViews><sheetView tabSelected="1" workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
        'state="frozen"/>'
        '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/>'
        "</sheetView></sheetViews>"
        '<sheetFormatPr defaultRowHeight="15"/>'
        + _width_xml(widths)
        + "<sheetData>"
        + header_row
        + "".join(sheet_rows)
        + "</sheetData>"
        + '<autoFilter ref="' + dimensions + '"/>'
        + hyperlink_xml
        + '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" '
        'header="0.3" footer="0.3"/>'
        + "</worksheet>"
    )

    workbook = (
        XML_HEADER
        + '<workbook xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/'
        '2006/relationships">'
        "<bookViews><workbookView activeTab=\"0\"/></bookViews>"
        "<sheets>"
        f'<sheet name={quoteattr(_sheet_name(sheet_name))} sheetId="1" '
        'r:id="rId1"/>'
        "</sheets></workbook>"
    )

    content_types = (
        XML_HEADER
        + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
        'content-types">'
        '<Default Extension="rels" ContentType="application/vnd.'
        'openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType='
        '"application/vnd.openxmlformats-officedocument.spreadsheetml.'
        'worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/'
        'vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        "</Types>"
    )

    root_rels = (
        XML_HEADER
        + '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/'
        'package/2006/relationships/metadata/core-properties" '
        'Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/extended-properties" '
        'Target="docProps/app.xml"/>'
        "</Relationships>"
    )

    workbook_rels = (
        XML_HEADER
        + '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )

    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = (
        XML_HEADER
        + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/'
        'package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        "<dc:creator>clinic-finder</dc:creator>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{created}'
        "</dcterms:created>"
        "</cp:coreProperties>"
    )

    app = (
        XML_HEADER
        + '<Properties xmlns="http://schemas.openxmlformats.org/'
        'officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/'
        'docPropsVTypes">'
        "<Application>clinic-finder</Application>"
        "</Properties>"
    )

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", content_types)
        package.writestr("_rels/.rels", root_rels)
        package.writestr("docProps/core.xml", core)
        package.writestr("docProps/app.xml", app)
        package.writestr("xl/workbook.xml", workbook)
        package.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        package.writestr("xl/styles.xml", _styles_xml())
        package.writestr("xl/worksheets/sheet1.xml", sheet)
        if sheet_rels:
            package.writestr(
                "xl/worksheets/_rels/sheet1.xml.rels", sheet_rels
            )
