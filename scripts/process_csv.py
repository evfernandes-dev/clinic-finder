#!/usr/bin/env python3
"""Create a clinic CSV or merge new clinics into an existing CSV.

Standard columns:
nome_clinica, especialidade, endereco, bairro, cidade, estado, pais,
telefone, whatsapp, email, site, url_fonte

The scripts only manipulate CSV/JSON files. Research is performed by the agent.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from deduplicate import (
    STANDARD_COLUMNS,
    ClinicFinderError,
    ColumnMappingError,
    backup_file,
    clean_value,
    deduplicate_records,
    map_headers,
    map_record_to_standard,
    read_csv_file,
    record_from_row,
    sample_items,
    split_new_records,
    write_csv_file,
    write_duplicate_report,
)


def _extract_json_records(data) -> list:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("records", "clinicas", "clínicas", "clinics", "items", "data"):
            value = data.get(key)
            if isinstance(value, list):
                return value
        if any(key in data for key in STANDARD_COLUMNS):
            return [data]
    raise ClinicFinderError(
        "O JSON deve ser uma lista de registros ou um objeto com a chave 'records'."
    )


def read_records_input(input_path) -> tuple:
    path = Path(input_path)
    if not path.exists():
        raise ClinicFinderError(f"Arquivo de entrada não encontrado: {path}")

    suffix = path.suffix.lower()
    raw_records = []
    warnings = []

    if suffix == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise ClinicFinderError(f"JSON inválido: {exc}") from exc
        raw_records = _extract_json_records(data)
    elif suffix in (".jsonl", ".ndjson"):
        content = path.read_text(encoding="utf-8-sig")
        for line_number, line in enumerate(content.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                raw_records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ClinicFinderError(
                    f"JSONL inválido na linha {line_number}: {exc}"
                ) from exc
    elif suffix in (".csv", ".tsv"):
        csv_file = read_csv_file(path)
        mapping, unmapped = map_headers(csv_file.headers)
        if not mapping:
            raise ColumnMappingError(
                "Nenhuma coluna do CSV de entrada foi reconhecida. "
                "Use cabeçalhos padrão ou um JSON com os campos padrão."
            )
        for row in csv_file.rows:
            raw_records.append(
                record_from_row(csv_file.headers, row, mapping)
            )
        if unmapped:
            warnings.append(
                "Colunas de entrada ignoradas: " + ", ".join(unmapped)
            )
        if csv_file.ragged_rows:
            warnings.append(
                f"{csv_file.ragged_rows} linha(s) com número de colunas diferente do cabeçalho."
            )
    else:
        raise ClinicFinderError(
            "Formato de entrada não suportado. Use .json, .jsonl, .csv ou .tsv."
        )

    records = []
    for index, item in enumerate(raw_records):
        if not isinstance(item, dict):
            raise ClinicFinderError(
                f"Registro {index + 1} não é um objeto JSON."
            )
        records.append(map_record_to_standard(item))
    return records, warnings


def _quality_warnings(records) -> list:
    warnings = []
    missing_name = sum(
        1 for record in records if not clean_value(record.get("nome_clinica"))
    )
    if missing_name:
        warnings.append(f"{missing_name} registro(s) sem nome_clinica.")
    missing_address = sum(
        1 for record in records if not clean_value(record.get("endereco"))
    )
    if missing_address:
        warnings.append(
            f"{missing_address} registro(s) sem endereco; "
            "a localização não pôde ser verificada pelo endereço."
        )
    return warnings


def create_csv(
    input_path,
    output_path,
    *,
    force: bool = False,
    dry_run: bool = False,
    report_path=None,
) -> dict:
    records, warnings = read_records_input(input_path)
    warnings.extend(_quality_warnings(records))
    outcome = deduplicate_records(records)
    output_path = Path(output_path)
    backup = None

    if not dry_run:
        if output_path.exists():
            if not force:
                raise ClinicFinderError(
                    f"O arquivo de saída já existe: {output_path}. "
                    "Use 'merge' para adicionar a um CSV existente ou "
                    "--force após autorização explícita."
                )
            backup = backup_file(output_path)
        rows = [
            [record.get(column, "") for column in STANDARD_COLUMNS]
            for record in outcome.unique
        ]
        write_csv_file(output_path, STANDARD_COLUMNS, rows)
        if report_path:
            write_duplicate_report(
                Path(report_path),
                outcome.exact_duplicates,
                outcome.suspected_duplicates,
            )

    return {
        "ok": True,
        "mode": "create",
        "input": str(input_path),
        "output": str(output_path),
        "records_received": len(records),
        "records_written": len(outcome.unique),
        "exact_duplicates_removed": len(outcome.exact_duplicates),
        "suspected_duplicates_kept": len(outcome.suspected_duplicates),
        "columns": STANDARD_COLUMNS,
        "delimiter": ",",
        "encoding": "utf-8-sig",
        "warnings": warnings,
        "exact_duplicates": sample_items(outcome.exact_duplicates),
        "suspected_duplicates": sample_items(outcome.suspected_duplicates),
        "backup": str(backup) if backup else None,
        "dry_run": dry_run,
    }


def merge_csv(
    input_path,
    into_path,
    *,
    output_path=None,
    force: bool = False,
    add_missing_columns: bool = False,
    column_maps=None,
    dry_run: bool = False,
    report_path=None,
) -> dict:
    input_path = Path(input_path)
    into_path = Path(into_path)
    existing = read_csv_file(into_path)
    mapping, unmapped = map_headers(existing.headers, overrides=column_maps)
    if not mapping:
        raise ColumnMappingError(
            "Nenhuma coluna do CSV existente foi reconhecida. "
            "Execute 'inspect', mostre os cabeçalhos ao usuário e informe "
            "--map campo=\"Coluna Existente\" após confirmação."
        )

    new_records, warnings = read_records_input(input_path)
    warnings.extend(_quality_warnings(new_records))
    if existing.duplicate_headers:
        warnings.append(
            "Cabeçalhos duplicados no CSV existente: "
            + ", ".join(existing.duplicate_headers)
        )
    if existing.ragged_rows:
        warnings.append(
            f"{existing.ragged_rows} linha(s) com número de colunas diferente do cabeçalho."
        )

    existing_standard = [
        record_from_row(existing.headers, row, mapping)
        for row in existing.rows
    ]
    accepted, exact, suspected = split_new_records(
        existing_standard, new_records
    )

    output_headers = list(existing.headers)
    field_to_header = dict(mapping)
    added_columns = []
    if add_missing_columns:
        used_headers = set(output_headers)
        for field in STANDARD_COLUMNS:
            if field in field_to_header:
                continue
            header = field
            if header in used_headers:
                counter = 2
                while f"{field}_{counter}" in used_headers:
                    counter += 1
                header = f"{field}_{counter}"
            output_headers.append(header)
            field_to_header[field] = header
            added_columns.append(header)
            used_headers.add(header)

    dropped_fields = []
    for field in STANDARD_COLUMNS:
        if field in field_to_header:
            continue
        if any(clean_value(record.get(field)) for record in accepted):
            dropped_fields.append(field)
    if dropped_fields:
        warnings.append(
            "Campos sem coluna no CSV existente foram ignorados: "
            + ", ".join(dropped_fields)
        )

    header_positions = {}
    for index, header in enumerate(output_headers):
        header_positions.setdefault(header, index)

    output_rows = [list(row) for row in existing.rows]
    for record in accepted:
        row = [""] * len(output_headers)
        for field, header in field_to_header.items():
            position = header_positions.get(header)
            if position is not None:
                row[position] = clean_value(record.get(field, ""))
        output_rows.append(row)

    if output_path is None:
        output_path = into_path.with_name(
            into_path.stem + "_atualizado" + into_path.suffix
        )
    else:
        output_path = Path(output_path)

    overwriting_original = output_path.resolve() == into_path.resolve()
    output_exists = output_path.exists()
    if output_exists and not force:
        if overwriting_original:
            message = (
                "Recusando sobrescrever o arquivo original. Use a saída "
                "padrão '_atualizado.csv', informe outro --output, ou use "
                "--force após autorização explícita do usuário."
            )
        else:
            message = (
                f"O arquivo de saída já existe: {output_path}. Use --force "
                "após autorização explícita do usuário."
            )
        if dry_run:
            warnings.append("Pré-visualização: " + message)
        else:
            raise ClinicFinderError(message)

    backup = None
    if not dry_run:
        if output_exists:
            backup = backup_file(output_path)
        write_csv_file(
            output_path,
            output_headers,
            output_rows,
            delimiter=existing.delimiter,
            newline=existing.newline,
            bom=True,
        )
        if report_path:
            write_duplicate_report(
                Path(report_path), exact, suspected
            )

    return {
        "ok": True,
        "mode": "merge",
        "input": str(input_path),
        "existing": str(into_path),
        "output": str(output_path),
        "existing_records": len(existing.rows),
        "new_records_received": len(new_records),
        "added": len(accepted),
        "skipped_exact_duplicates": len(exact),
        "suspected_duplicates_kept": len(suspected),
        "final_records": len(existing.rows) + len(accepted),
        "delimiter": existing.delimiter,
        "encoding": "utf-8-sig",
        "columns_mapped": mapping,
        "columns_unmapped": unmapped,
        "added_columns": added_columns,
        "output_columns": output_headers,
        "warnings": warnings,
        "exact_duplicates": sample_items(exact),
        "suspected_duplicates": sample_items(suspected),
        "backup": str(backup) if backup else None,
        "dry_run": dry_run,
    }


def inspect_csv(input_path) -> dict:
    path = Path(input_path)
    csv_file = read_csv_file(path)
    mapping, unmapped = map_headers(csv_file.headers)
    return {
        "ok": True,
        "mode": "inspect",
        "path": str(path),
        "encoding": csv_file.encoding,
        "has_bom": csv_file.has_bom,
        "delimiter": csv_file.delimiter,
        "newline": csv_file.newline,
        "headers": csv_file.headers,
        "row_count": len(csv_file.rows),
        "duplicate_headers": csv_file.duplicate_headers,
        "ragged_rows": csv_file.ragged_rows,
        "detected_mapping": mapping,
        "unmapped_headers": unmapped,
        "missing_standard_columns": [
            field for field in STANDARD_COLUMNS if field not in mapping
        ],
    }


def parse_column_maps(values) -> dict:
    overrides = {}
    for value in values or []:
        if "=" not in value:
            raise ClinicFinderError(
                "Formato de --map inválido. Use campo=\"Coluna Existente\"."
            )
        field, header = value.split("=", 1)
        field = field.strip()
        header = header.strip()
        if field not in STANDARD_COLUMNS:
            raise ClinicFinderError(
                f"Campo padrão desconhecido em --map: {field}"
            )
        if not header:
            raise ClinicFinderError(
                f"Coluna vazia informada em --map para o campo {field}."
            )
        overrides[field] = header
    return overrides


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create a clinic CSV or merge clinics into an existing CSV."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    create = subparsers.add_parser(
        "create", help="Create a new standard CSV from JSON/JSONL/CSV."
    )
    create.add_argument("--input", required=True, help="JSON, JSONL or CSV de origem")
    create.add_argument("--output", required=True, help="CSV de saída")
    create.add_argument("--report", help="CSV opcional com duplicatas")
    create.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever a saída (cria backup .bak)",
    )
    create.add_argument("--dry-run", action="store_true", help="Não grava arquivos")

    merge = subparsers.add_parser(
        "merge", help="Append only new records to an existing CSV."
    )
    merge.add_argument("--input", required=True, help="JSON, JSONL or CSV com novos registros")
    merge.add_argument("--into", required=True, help="CSV existente")
    merge.add_argument("--output", help="CSV de saída (padrão: *_atualizado.csv)")
    merge.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever o original (cria backup .bak)",
    )
    merge.add_argument(
        "--add-missing-columns",
        action="store_true",
        help="Adiciona colunas padrão ausentes ao CSV existente",
    )
    merge.add_argument(
        "--map",
        dest="column_maps",
        action="append",
        default=[],
        help='Mapeamento manual, ex.: --map nome_clinica="Nome Fantasia"',
    )
    merge.add_argument("--report", help="CSV opcional com duplicatas")
    merge.add_argument("--dry-run", action="store_true", help="Não grava arquivos")

    inspect = subparsers.add_parser(
        "inspect", help="Show headers, delimiter, encoding and detected mapping."
    )
    inspect.add_argument("--input", required=True, help="CSV a inspecionar")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "create":
            summary = create_csv(
                args.input,
                args.output,
                force=args.force,
                dry_run=args.dry_run,
                report_path=args.report,
            )
        elif args.command == "merge":
            summary = merge_csv(
                args.input,
                args.into,
                output_path=args.output,
                force=args.force,
                add_missing_columns=args.add_missing_columns,
                column_maps=parse_column_maps(args.column_maps),
                dry_run=args.dry_run,
                report_path=args.report,
            )
        elif args.command == "inspect":
            summary = inspect_csv(args.input)
        else:
            raise ClinicFinderError(f"Comando desconhecido: {args.command}")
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
