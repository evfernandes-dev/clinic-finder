#!/usr/bin/env python3
"""Export the visible clinic CSV to the standard styled XLSX.

The XLSX contains only the visible columns. WhatsApp status comes from the
master CSV; the phone cell gets the green highlight when
``whatsapp_confirmado`` is ``sim``. Link columns show the domain as a blue
hyperlink to the full URL.

``openpyxl`` is optional. When it is unavailable the built-in standard-library
writer is used, so the visual sheet is always generated.
"""

from __future__ import annotations

import argparse
import json
import sys
from importlib.util import find_spec
from pathlib import Path
from urllib.parse import urlsplit

from deduplicate import (
    ClinicFinderError,
    backup_file,
    excel_text_value,
    header_key,
    map_headers,
    normalize_phone,
    normalize_text,
    read_csv_file,
    record_from_row,
)

CONFIRMED_VALUES = {"sim", "confirmado", "true", "1", "yes", "verdadeiro"}
PHONE_ALIASES = ("telefone", "phone", "whatsapp", "whats_app")
LINK_COLUMNS = {"fonte", "instagram", "linkedin"}
HEADER_FILL = "000000"
GREEN_FILL = "C6EFCE"
GREEN_FONT = "006100"
GREEN_BORDER = "00B050"
LINK_FONT = "0000FF"
COLUMN_WIDTHS = {
    "clinica": 18,
    "telefone": 18,
    "email": 22,
    "fonte": 18,
    "instagram": 17,
    "linkedin": 17,
    "observacao": 24,
}
DEFAULT_WIDTH = 16


def _find_column(headers: list, aliases) -> int:
    keys = [header_key(header) for header in headers]
    for alias in aliases:
        key = header_key(alias)
        if key in keys:
            return keys.index(key)
    return -1


def _is_confirmed(value) -> bool:
    return normalize_text(value) in CONFIRMED_VALUES


def _link_target(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if not text.lower().startswith(("http://", "https://")):
        text = "https://" + text
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    if not parts.hostname:
        return ""
    return text


def _display_domain(value: str) -> str:
    target = _link_target(value)
    if not target:
        return str(value or "")
    host = (urlsplit(target).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _row_key(name, phone, source) -> tuple:
    return (
        normalize_text(name),
        normalize_phone(phone),
        normalize_text(source),
    )


def _master_statuses(csv_file, master_file):
    if master_file is None:
        return [""] * len(csv_file.rows), 0
    mapping, _ = map_headers(master_file.headers)
    records = [
        record_from_row(master_file.headers, row, mapping)
        for row in master_file.rows
    ]
    if len(records) == len(csv_file.rows):
        return [record.get("whatsapp_confirmado", "") for record in records], len(
            records
        )
    by_key = {
        _row_key(
            record.get("nome_clinica", ""),
            record.get("telefone", ""),
            record.get("url_fonte", ""),
        ): record.get("whatsapp_confirmado", "")
        for record in records
    }
    visible_map, _ = map_headers(csv_file.headers)
    statuses = []
    for row in csv_file.rows:
        record = record_from_row(csv_file.headers, row, visible_map)
        statuses.append(
            by_key.get(
                _row_key(
                    record.get("nome_clinica", ""),
                    record.get("telefone", ""),
                    record.get("url_fonte", ""),
                ),
                "",
            )
        )
    return statuses, len(records)


def _column_widths(headers) -> list:
    widths = []
    for header in headers:
        width = COLUMN_WIDTHS.get(header_key(header))
        if width is None:
            width = max(12, min(len(str(header)) + 2, DEFAULT_WIDTH + 8))
        widths.append(width)
    return widths


def _sheet_data(csv_file):
    link_columns = {
        index
        for index, header in enumerate(csv_file.headers)
        if header_key(header) in LINK_COLUMNS
    }
    rows = []
    links = []
    for row in csv_file.rows:
        display_row = []
        link_row = []
        for index, value in enumerate(row):
            if index in link_columns:
                target = _link_target(value)
                display = (
                    _display_domain(value) if target else str(value or "")
                )
                display_row.append(excel_text_value(display))
                link_row.append(target)
            else:
                display_row.append(excel_text_value(value))
                link_row.append("")
        rows.append(display_row)
        links.append(link_row)
    return rows, links


def _resolve_backend(backend: str) -> str:
    if backend not in {"auto", "openpyxl", "stdlib"}:
        raise ClinicFinderError(
            "Backend de XLSX inválido. Use auto, openpyxl ou stdlib."
        )
    if backend == "stdlib":
        return "stdlib"
    available = False
    try:
        available = find_spec("openpyxl") is not None
    except (ImportError, ValueError):
        available = False
    if available:
        return "openpyxl"
    if backend == "openpyxl":
        raise ClinicFinderError(
            "openpyxl não está instalado. Use o backend padrão (auto) para "
            "gerar o XLSX com o escritor interno ou instale openpyxl com "
            "autorização."
        )
    return "stdlib"


def _write_openpyxl(
    output_path,
    headers,
    rows,
    links,
    *,
    sheet_name,
    phone_col,
    confirmed_rows,
    widths,
) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_name[:31] or "Clinicas"
    header_fill = PatternFill(
        start_color=HEADER_FILL, end_color=HEADER_FILL, fill_type="solid"
    )
    header_font = Font(bold=True, color="FFFFFF")
    header_alignment = Alignment(
        horizontal="left", vertical="center"
    )
    body_alignment = Alignment(vertical="top")
    green_fill = PatternFill(
        start_color=GREEN_FILL, end_color=GREEN_FILL, fill_type="solid"
    )
    green_font = Font(color=GREEN_FONT, bold=True)
    green_side = Side(style="thin", color=GREEN_BORDER)
    green_border = Border(
        left=green_side, right=green_side, top=green_side, bottom=green_side
    )
    link_font = Font(color=LINK_FONT, underline="single")

    for column, header in enumerate(headers, 1):
        cell = sheet.cell(row=1, column=column, value=header)
        cell.data_type = "s"
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_alignment

    for row_index, row in enumerate(rows, 2):
        link_row = links[row_index - 2] if row_index - 2 < len(links) else []
        for column_index, value in enumerate(row, 1):
            cell = sheet.cell(
                row=row_index,
                column=column_index,
                value=excel_text_value(value),
            )
            cell.data_type = "s"
            cell.alignment = body_alignment
            target = (
                link_row[column_index - 1]
                if column_index - 1 < len(link_row)
                else ""
            )
            if target:
                cell.hyperlink = target
                cell.font = link_font

    if phone_col >= 0:
        for row_index in confirmed_rows:
            phone_cell = sheet.cell(
                row=row_index, column=phone_col + 1
            )
            phone_cell.fill = green_fill
            phone_cell.font = green_font
            phone_cell.border = green_border

    for column, width in enumerate(widths, 1):
        sheet.column_dimensions[
            sheet.cell(row=1, column=column).column_letter
        ].width = width

    sheet.freeze_panes = "A2"
    if sheet.max_row >= 1 and sheet.max_column >= 1:
        sheet.auto_filter.ref = sheet.dimensions
    workbook.save(output_path)


def export_xlsx(
    input_path,
    output_path,
    *,
    master_path=None,
    sheet_name: str = "Clinicas",
    force: bool = False,
    dry_run: bool = False,
    backend: str = "auto",
) -> dict:
    input_path = Path(input_path)
    output_path = Path(output_path)
    csv_file = read_csv_file(input_path)
    master_path = (
        Path(master_path)
        if master_path
        else input_path.with_name(input_path.stem + "_master.csv")
    )
    master_file = read_csv_file(master_path) if master_path.exists() else None
    statuses, matched = _master_statuses(csv_file, master_file)
    phone_col = _find_column(csv_file.headers, PHONE_ALIASES)
    resolved_backend = _resolve_backend(backend)

    confirmed_rows = [
        row_number
        for row_number, status in enumerate(statuses, 2)
        if _is_confirmed(status)
    ]
    warnings = []
    if master_file is None:
        warnings.append(
            f"CSV mestre não encontrado ({master_path}); nenhuma célula verde."
        )
    if phone_col < 0:
        warnings.append("Coluna telefone ausente; nada será destacado.")
    if resolved_backend == "stdlib":
        warnings.append(
            "openpyxl indisponível; XLSX gerado com o escritor interno."
        )

    if output_path.exists() and not force:
        if dry_run:
            warnings.append(
                f"Pré-visualização: o XLSX existente não foi sobrescrito "
                f"({output_path})."
            )
        else:
            raise ClinicFinderError(
                f"O arquivo de saída já existe: {output_path}. "
                "Use --force após autorização explícita."
            )

    rows, links = _sheet_data(csv_file)
    widths = _column_widths(csv_file.headers)

    if not dry_run:
        if output_path.exists():
            backup_file(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if resolved_backend == "openpyxl":
            _write_openpyxl(
                output_path,
                csv_file.headers,
                rows,
                links,
                sheet_name=sheet_name,
                phone_col=phone_col,
                confirmed_rows=confirmed_rows,
                widths=widths,
            )
        else:
            from xlsx_writer import write_xlsx

            write_xlsx(
                output_path,
                csv_file.headers,
                rows,
                links,
                sheet_name=sheet_name,
                phone_column=phone_col,
                confirmed_rows=confirmed_rows,
                widths=widths,
            )

    return {
        "ok": True,
        "mode": "xlsx",
        "input": str(input_path),
        "master": str(master_path),
        "output": str(output_path),
        "rows": len(csv_file.rows),
        "master_rows": matched,
        "columns": csv_file.headers,
        "whatsapp_confirmed_rows": len(confirmed_rows),
        "highlighted_rows": confirmed_rows,
        "sheet": sheet_name,
        "backend": resolved_backend,
        "warnings": warnings,
        "dry_run": dry_run,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export the visible CSV to XLSX with green WhatsApp phones."
    )
    parser.add_argument("--input", required=True, help="CSV visível")
    parser.add_argument("--output", required=True, help="XLSX de saída")
    parser.add_argument(
        "--master",
        help="CSV mestre (padrão: <input>_master.csv)",
    )
    parser.add_argument(
        "--sheet", default="Clinicas", help="Nome da aba (padrão: Clinicas)"
    )
    parser.add_argument(
        "--backend",
        choices=["auto", "openpyxl", "stdlib"],
        default="auto",
        help="Gerador do XLSX: auto (padrão), openpyxl ou stdlib",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever a saída (cria backup .bak)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Não grava arquivos"
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        summary = export_xlsx(
            args.input,
            args.output,
            master_path=args.master,
            sheet_name=args.sheet,
            force=args.force,
            dry_run=args.dry_run,
            backend=args.backend,
        )
    except ClinicFinderError as exc:
        print(
            json.dumps(
                {"ok": False, "error": str(exc)},
                ensure_ascii=True,
                indent=2,
            )
        )
        return 2
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
