#!/usr/bin/env python3
"""Export the visible clinic CSV to XLSX and highlight confirmed WhatsApp.

The XLSX contains only the visible columns. WhatsApp status comes from the
master CSV; the phone cell is green when ``whatsapp_confirmado`` is ``sim``.
``openpyxl`` is optional; the CSV pipeline never imports it.
"""

from __future__ import annotations

import argparse
import json
import sys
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
HEADER_FILL = "000000"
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


def export_xlsx(
    input_path,
    output_path,
    *,
    master_path=None,
    sheet_name: str = "Clinicas",
    force: bool = False,
    dry_run: bool = False,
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
                "para gerar o XLSX, instale openpyxl com autorização: "
                "python -m pip install openpyxl"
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

        link_columns = {
            header_key(header)
            for header in csv_file.headers
            if header_key(header) in {"fonte", "instagram", "linkedin"}
        }
        for row_index, row in enumerate(csv_file.rows, 2):
            for column, value in enumerate(row, 1):
                header = csv_file.headers[column - 1]
                key = header_key(header)
                target = _link_target(value) if key in link_columns else ""
                display = _display_domain(value) if target else value
                cell = sheet.cell(
                    row=row_index,
                    column=column,
                    value=excel_text_value(display),
                )
                cell.data_type = "s"
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if target:
                    cell.hyperlink = target
                    cell.font = Font(color="0000FF", underline="single")

        if phone_col >= 0:
            for row_index in confirmed_rows:
                phone_cell = sheet.cell(
                    row=row_index, column=phone_col + 1
                )
                phone_cell.fill = green_fill
                phone_cell.font = green_font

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
        "master": str(master_path),
        "output": str(output_path),
        "rows": len(csv_file.rows),
        "master_rows": matched,
        "columns": csv_file.headers,
        "whatsapp_confirmed_rows": len(confirmed_rows),
        "highlighted_rows": confirmed_rows,
        "sheet": sheet_name,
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
