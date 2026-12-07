#!/usr/bin/env python3
"""Export a clinic CSV to XLSX and highlight confirmed WhatsApp numbers.

CSV stores no cell color. This optional exporter reads the CSV produced by
``process_csv.py`` and writes a real ``.xlsx`` where the phone cell is green
when ``whatsapp_confirmado`` is ``sim``.

``openpyxl`` is optional; the CSV pipeline never imports it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from deduplicate import (
    ClinicFinderError,
    backup_file,
    excel_text_value,
    header_key,
    normalize_text,
    read_csv_file,
)

CONFIRMED_VALUES = {"sim", "confirmado", "true", "1", "yes", "verdadeiro"}
STATUS_ALIASES = (
    "whatsapp_confirmado",
    "whatsapp_verificado",
    "whatsapp_status",
    "status_whatsapp",
    "confirmacao_whatsapp",
    "whatsapp_confirmed",
)
PHONE_ALIASES = ("telefone", "phone", "whatsapp", "whats_app")
HEADER_FILL = "1F4E78"
GREEN_FILL = "C6EFCE"
GREEN_FONT = "006100"


def _find_column(headers: list, aliases) -> int:
    keys = [header_key(header) for header in headers]
    for alias in aliases:
        key = header_key(alias)
        if key in keys:
            return keys.index(key)
    return -1


def _is_confirmed(value) -> bool:
    return normalize_text(value) in CONFIRMED_VALUES


def export_xlsx(
    input_path,
    output_path,
    *,
    sheet_name: str = "Clinicas",
    force: bool = False,
    dry_run: bool = False,
) -> dict:
    input_path = Path(input_path)
    output_path = Path(output_path)
    csv_file = read_csv_file(input_path)

    status_col = _find_column(csv_file.headers, STATUS_ALIASES)
    phone_col = _find_column(csv_file.headers, PHONE_ALIASES)
    confirmed_rows = []
    if status_col >= 0:
        for index, row in enumerate(csv_file.rows, 2):
            if status_col < len(row) and _is_confirmed(row[status_col]):
                confirmed_rows.append(index)

    warnings = []
    if status_col < 0:
        warnings.append(
            "Coluna whatsapp_confirmado ausente; nenhuma célula será verde."
        )
    if phone_col < 0:
        warnings.append(
            "Coluna telefone/whatsapp ausente; o status não será destacado."
        )

    if output_path.exists() and not force:
        raise ClinicFinderError(
            f"O arquivo de saída já existe: {output_path}. "
            "Use --force após autorização explícita."
        )

    if not dry_run:
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font, PatternFill
        except ImportError as exc:
            raise ClinicFinderError(
                "openpyxl não está instalado. O CSV continua funcionando; "
                "para gerar o XLSX com verde, instale openpyxl com "
                "autorização: python -m pip install openpyxl"
            ) from exc

        if output_path.exists():
            backup_file(output_path)

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = sheet_name[:31] or "Clinicas"

        header_fill = PatternFill(
            start_color=HEADER_FILL, end_color=HEADER_FILL, fill_type="solid"
        )
        header_font = Font(bold=True, color="FFFFFF")
        green_fill = PatternFill(
            start_color=GREEN_FILL, end_color=GREEN_FILL, fill_type="solid"
        )
        green_font = Font(color=GREEN_FONT, bold=True)

        for column, header in enumerate(csv_file.headers, 1):
            cell = sheet.cell(row=1, column=column, value=header)
            cell.data_type = "s"
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        for row_index, row in enumerate(csv_file.rows, 2):
            for column, value in enumerate(row, 1):
                cell = sheet.cell(
                    row=row_index,
                    column=column,
                    value=excel_text_value(value),
                )
                cell.data_type = "s"
                cell.alignment = Alignment(vertical="top", wrap_text=True)

        if status_col >= 0:
            for row_index in confirmed_rows:
                if phone_col >= 0:
                    phone_cell = sheet.cell(
                        row=row_index, column=phone_col + 1
                    )
                    phone_cell.fill = green_fill
                    phone_cell.font = green_font
                status_cell = sheet.cell(
                    row=row_index, column=status_col + 1
                )
                status_cell.fill = green_fill
                status_cell.font = green_font

        for column, header in enumerate(csv_file.headers, 1):
            width = max(len(str(header)), 12)
            for row in csv_file.rows[:200]:
                if column - 1 < len(row):
                    width = max(width, min(len(str(row[column - 1])), 45))
            sheet.column_dimensions[
                sheet.cell(row=1, column=column).column_letter
            ].width = width + 2

        sheet.freeze_panes = "A2"
        if sheet.max_row >= 1 and sheet.max_column >= 1:
            sheet.auto_filter.ref = sheet.dimensions
        output_path.parent.mkdir(parents=True, exist_ok=True)
        workbook.save(output_path)

    return {
        "ok": True,
        "mode": "xlsx",
        "input": str(input_path),
        "output": str(output_path),
        "rows": len(csv_file.rows),
        "columns": csv_file.headers,
        "whatsapp_confirmed_rows": len(confirmed_rows),
        "highlighted_rows": confirmed_rows,
        "sheet": sheet_name,
        "warnings": warnings,
        "dry_run": dry_run,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export a clinic CSV to XLSX with green WhatsApp rows."
    )
    parser.add_argument("--input", required=True, help="CSV de entrada")
    parser.add_argument("--output", required=True, help="XLSX de saída")
    parser.add_argument(
        "--sheet", default="Clinicas", help="Nome da aba (padrão: Clinicas)"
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
            sheet_name=args.sheet,
            force=args.force,
            dry_run=args.dry_run,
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
