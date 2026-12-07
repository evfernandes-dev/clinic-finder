#!/usr/bin/env python3
"""Import the current visible XLSX into CSV + master, keeping link targets.

Cells in ``fonte``, ``instagram`` and ``linkedin`` may display only the domain;
the full URL is read from the cell hyperlink. Green phone cells are interpreted
as ``whatsapp_confirmado = sim`` and recorded in ``whatsapp_evidencia``.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from deduplicate import (
    MASTER_COLUMNS,
    STANDARD_COLUMNS,
    VISIBLE_COLUMNS,
    ClinicFinderError,
    backup_file,
    build_output_row,
    clean_value,
    header_key,
    map_headers,
    write_csv_file,
)

GREEN = "C6EFCE"


def _green(cell) -> bool:
    fill = getattr(cell, "fill", None)
    if fill is None:
        return False
    color = getattr(fill, "start_color", None)
    rgb = getattr(color, "rgb", "") if color else ""
    return str(rgb).upper().endswith(GREEN)


def _cell_link(cell) -> str:
    link = getattr(cell, "hyperlink", None)
    target = getattr(link, "target", None) if link else None
    if target and str(target).lower().startswith(("http://", "https://")):
        return str(target)
    value = cell.value
    if isinstance(value, str) and value.lstrip().upper().startswith(
        "=HYPERLINK("
    ):
        match = re.search(
            r"""=HYPERLINK\(\s*["']([^"']+)["']""",
            value,
            flags=re.IGNORECASE,
        )
        if match and match.group(1).lower().startswith(("http://", "https://")):
            return match.group(1)
    return ""


def import_xlsx(
    input_path,
    output_path,
    master_path,
    *,
    sheet_name=None,
    force: bool = False,
    dry_run: bool = False,
) -> dict:
    input_path = Path(input_path)
    output_path = Path(output_path)
    master_path = Path(master_path)
    if output_path.resolve() == master_path.resolve():
        raise ClinicFinderError(
            "O CSV visível e o CSV mestre precisam ter caminhos diferentes."
        )
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ClinicFinderError(
            "openpyxl não está instalado; instale com autorização para importar XLSX."
        ) from exc

    workbook = load_workbook(input_path, data_only=False)
    sheet = workbook[sheet_name] if sheet_name else workbook.active
    headers = [
        clean_value(sheet.cell(1, column).value)
        for column in range(1, sheet.max_column + 1)
    ]
    mapping, unmapped = map_headers(headers)
    if "nome_clinica" not in mapping:
        raise ClinicFinderError(
            "A planilha não tem uma coluna de clínica reconhecível."
        )
    header_to_field = {header: field for field, header in mapping.items()}
    phone_column = next(
        (
            index
            for index, header in enumerate(headers)
            if header_key(header) in {"telefone", "phone", "whatsapp"}
        ),
        -1,
    )

    records = []
    for row_number in range(2, sheet.max_row + 1):
        record = {field: "" for field in STANDARD_COLUMNS}
        has_value = False
        for index, header in enumerate(headers):
            field = header_to_field.get(header)
            if not field:
                continue
            cell = sheet.cell(row_number, index + 1)
            value = cell.value
            if field in {"url_fonte", "instagram", "linkedin"}:
                value = _cell_link(cell) or value
            value = clean_value(value)
            record[field] = value
            if value:
                has_value = True
        if not has_value:
            continue
        if phone_column >= 0 and _green(
            sheet.cell(row_number, phone_column + 1)
        ):
            record["whatsapp_confirmado"] = "sim"
            record["whatsapp_evidencia"] = (
                "WhatsApp confirmado na planilha importada (célula verde)"
            )
        if not record["tipo"]:
            record["tipo"] = "nao_verificado"
        if not record["status_ativo"]:
            record["status_ativo"] = "nao_verificado"
        records.append(record)

    if not records:
        raise ClinicFinderError("A planilha não contém registros.")

    backups = {}
    if not dry_run:
        for path in (output_path, master_path):
            if path.exists():
                if not force:
                    raise ClinicFinderError(
                        f"O arquivo de saída já existe: {path}. Use --force."
                    )
                backups[str(path)] = str(backup_file(path))
        write_csv_file(
            output_path,
            VISIBLE_COLUMNS,
            [build_output_row(record, VISIBLE_COLUMNS) for record in records],
        )
        write_csv_file(
            master_path,
            MASTER_COLUMNS,
            [build_output_row(record, MASTER_COLUMNS) for record in records],
        )

    return {
        "ok": True,
        "mode": "import_xlsx",
        "input": str(input_path),
        "output": str(output_path),
        "master": str(master_path),
        "records": len(records),
        "columns": VISIBLE_COLUMNS,
        "master_columns": MASTER_COLUMNS,
        "unmapped_headers": unmapped,
        "backups": backups,
        "dry_run": dry_run,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Import the visible XLSX into CSV + master."
    )
    parser.add_argument("--input", required=True, help="XLSX existente")
    parser.add_argument("--output", required=True, help="CSV visível de saída")
    parser.add_argument("--master", required=True, help="CSV mestre de saída")
    parser.add_argument("--sheet", help="Nome da aba (padrão: aba ativa)")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        summary = import_xlsx(
            args.input,
            args.output,
            args.master,
            sheet_name=args.sheet,
            force=args.force,
            dry_run=args.dry_run,
        )
    except ClinicFinderError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 2
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
