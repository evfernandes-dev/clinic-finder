#!/usr/bin/env python3
"""Create a clinic CSV, split it by location, validate it or merge new rows.

Default CSV columns:
clinica, telefone, whatsapp_confirmado, email, fonte, instagram, linkedin

Internal fields (JSON):
nome_clinica, especialidade, endereco, bairro, cidade, estado, pais,
telefone, whatsapp, email, site, url_fonte, instagram, linkedin,
whatsapp_confirmado

The scripts only manipulate CSV/JSON files. Research is performed by the agent.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from deduplicate import (
    DEFAULT_COLUMNS,
    OUTPUT_FIELD_MAP,
    STANDARD_COLUMNS,
    ClinicFinderError,
    ColumnMappingError,
    backup_file,
    build_output_row,
    clean_value,
    deduplicate_records,
    header_key,
    map_headers,
    map_record_to_standard,
    output_headers,
    prepare_report_path,
    read_csv_file,
    record_from_row,
    sample_items,
    split_new_records,
    write_csv_file,
    write_duplicate_report,
)
from locate import (
    CONFIRMED,
    OUTSIDE,
    UNVERIFIED,
    LocationSpec,
    default_prefix,
    parse_location,
    split_records,
)
from validation import validate_records, write_issues_report

BUCKET_SUFFIXES = {
    CONFIRMED: "confirmados",
    OUTSIDE: "fora_da_regiao",
    UNVERIFIED: "nao_verificados",
}

FILTER_REPORT_HEADERS = [
    "classificacao",
    "nome_clinica",
    "motivo",
    "cidade",
    "estado",
    "pais",
    "endereco",
    "url_fonte",
]


def _extract_json_records(data) -> list:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("records", "clinicas", "clínicas", "clinics", "items", "data"):
            value = data.get(key)
            if isinstance(value, list):
                return value
        if any(key in data for key in STANDARD_COLUMNS) or any(
            key in data for key in ("clinica", "fonte")
        ):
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
                f"{csv_file.ragged_rows} linha(s) com número de colunas "
                "diferente do cabeçalho."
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
    full: bool = False,
) -> dict:
    records, warnings = read_records_input(input_path)
    if not records:
        raise ClinicFinderError(
            "Nenhum registro encontrado; nenhum CSV foi criado."
        )
    warnings.extend(_quality_warnings(records))
    outcome = deduplicate_records(records)
    output_path = Path(output_path)
    headers = output_headers(full)
    report_path, report_backup = prepare_report_path(
        report_path,
        [input_path, output_path],
        force=force,
        backup=not dry_run,
    )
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
            build_output_row(record, headers) for record in outcome.unique
        ]
        write_csv_file(output_path, headers, rows)
        if report_path:
            write_duplicate_report(
                report_path,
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
        "columns": headers,
        "full_schema": full,
        "delimiter": ",",
        "encoding": "utf-8-sig",
        "warnings": warnings,
        "exact_duplicates": sample_items(outcome.exact_duplicates),
        "suspected_duplicates": sample_items(outcome.suspected_duplicates),
        "backup": str(backup) if backup else None,
        "report_backup": str(report_backup) if report_backup else None,
        "dry_run": dry_run,
    }


def merge_csv(
    input_path,
    into_path,
    *,
    output_path=None,
    force: bool = False,
    add_missing_columns: bool = False,
    add_compact_columns: bool = False,
    column_maps=None,
    dry_run: bool = False,
    report_path=None,
) -> dict:
    if add_missing_columns and add_compact_columns:
        raise ClinicFinderError(
            "Use --add-missing-columns ou --add-compact-columns, não os dois."
        )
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
            f"{existing.ragged_rows} linha(s) com número de colunas "
            "diferente do cabeçalho."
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
    elif add_compact_columns:
        used_headers = set(output_headers)
        for header in DEFAULT_COLUMNS:
            field = OUTPUT_FIELD_MAP.get(header, header)
            if field in field_to_header:
                continue
            new_header = header
            if new_header in used_headers:
                counter = 2
                while f"{header}_{counter}" in used_headers:
                    counter += 1
                new_header = f"{header}_{counter}"
            output_headers.append(new_header)
            field_to_header[field] = new_header
            added_columns.append(new_header)
            used_headers.add(new_header)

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

    report_path, report_backup = prepare_report_path(
        report_path,
        [input_path, into_path, output_path],
        force=force,
        backup=not dry_run,
    )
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
            write_duplicate_report(report_path, exact, suspected)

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
        "compact_columns": add_compact_columns,
        "output_columns": output_headers,
        "warnings": warnings,
        "exact_duplicates": sample_items(exact),
        "suspected_duplicates": sample_items(suspected),
        "backup": str(backup) if backup else None,
        "report_backup": str(report_backup) if report_backup else None,
        "dry_run": dry_run,
    }


def _record_label(record: dict) -> str:
    return clean_value(record.get("nome_clinica", "")) or "(sem nome)"


def _filter_samples(details, bucket: str, limit: int = 20) -> list:
    samples = []
    for item in details:
        if item.bucket != bucket:
            continue
        record = item.record
        samples.append(
            {
                "nome_clinica": _record_label(record),
                "motivo": item.reason,
                "cidade": clean_value(record.get("cidade", "")),
                "estado": clean_value(record.get("estado", "")),
                "pais": clean_value(record.get("pais", "")),
            }
        )
        if len(samples) >= limit:
            break
    return samples


def filter_csv(
    input_path,
    spec: LocationSpec,
    *,
    output_dir=".",
    prefix=None,
    force: bool = False,
    dry_run: bool = False,
    report_path=None,
    full: bool = False,
) -> dict:
    if not spec.has_target:
        raise ClinicFinderError(
            "Informe a localização: --location, --city, --state, --country "
            "ou --neighborhood."
        )
    records, warnings = read_records_input(input_path)
    if not records:
        raise ClinicFinderError(
            "O arquivo de entrada não contém registros; "
            "nenhum CSV foi criado."
        )

    outcome = split_records(records, spec)
    prefix = prefix or default_prefix(spec)
    output_dir = Path(output_dir)
    targets = {
        bucket: output_dir / f"{prefix}_{suffix}.csv"
        for bucket, suffix in BUCKET_SUFFIXES.items()
    }
    report_path, report_backup = prepare_report_path(
        report_path,
        [input_path, *targets.values()],
        force=force,
        backup=not dry_run,
    )
    existing = [str(path) for path in targets.values() if path.exists()]
    if existing and not force:
        message = (
            "Arquivo(s) de saída já existe(m): "
            + "; ".join(existing)
            + ". Use outro --output-dir/--prefix ou --force após "
            "autorização explícita."
        )
        if dry_run:
            warnings.append("Pré-visualização: " + message)
        else:
            raise ClinicFinderError(message)

    buckets = {
        CONFIRMED: outcome.confirmed,
        OUTSIDE: outcome.outside,
        UNVERIFIED: outcome.unverified,
    }
    headers = output_headers(full)
    outputs = {suffix: None for suffix in BUCKET_SUFFIXES.values()}
    backups = {}
    if not dry_run:
        for bucket, path in targets.items():
            bucket_records = buckets[bucket]
            if not bucket_records:
                continue
            if path.exists():
                backups[str(path)] = str(backup_file(path))
            rows = [
                build_output_row(record, headers)
                for record in bucket_records
            ]
            write_csv_file(path, headers, rows)
            outputs[BUCKET_SUFFIXES[bucket]] = str(path)

    report = None
    if report_path:
        if dry_run:
            warnings.append("Pré-visualização: o relatório não foi gravado.")
        else:
            rows = [
                [
                    item.bucket,
                    _record_label(item.record),
                    item.reason,
                    clean_value(item.record.get("cidade", "")),
                    clean_value(item.record.get("estado", "")),
                    clean_value(item.record.get("pais", "")),
                    clean_value(item.record.get("endereco", "")),
                    clean_value(item.record.get("url_fonte", "")),
                ]
                for item in outcome.details
            ]
            write_csv_file(report_path, FILTER_REPORT_HEADERS, rows)
            report = str(report_path)

    return {
        "ok": True,
        "mode": "filter",
        "input": str(input_path),
        "columns": headers,
        "full_schema": full,
        "location": spec.as_dict(),
        "location_label": spec.describe(),
        "records_received": len(records),
        "confirmed": len(outcome.confirmed),
        "outside_area": len(outcome.outside),
        "unverified": len(outcome.unverified),
        "prefix": prefix,
        "outputs": outputs,
        "backups": backups,
        "report": report,
        "report_backup": str(report_backup) if report_backup else None,
        "warnings": warnings,
        "outside_samples": _filter_samples(outcome.details, OUTSIDE),
        "unverified_samples": _filter_samples(outcome.details, UNVERIFIED),
        "dry_run": dry_run,
    }


def _is_compact_csv(path) -> bool:
    path = Path(path)
    if path.suffix.lower() not in (".csv", ".tsv"):
        return False
    try:
        csv_file = read_csv_file(path)
    except ClinicFinderError:
        return False
    keys = {header_key(header) for header in csv_file.headers}
    return (
        "clinica" in keys
        and "whatsapp_confirmado" in keys
        and "cidade" not in keys
    )


def validate_input(
    input_path, *, strict: bool = False, report_path=None, force: bool = False
) -> dict:
    records, warnings = read_records_input(input_path)
    compact = _is_compact_csv(input_path)
    result = validate_records(records, compact=compact)
    report_path, report_backup = prepare_report_path(
        report_path, [input_path], force=force
    )
    if report_path:
        write_issues_report(report_path, result["issues"])
    valid = result["errors"] == 0 and (
        not strict or result["warnings"] == 0
    )
    return {
        "ok": result["errors"] == 0,
        "valid": valid,
        "mode": "validate",
        "input": str(input_path),
        "records": result["records"],
        "compact": compact,
        "strict": strict,
        "error_count": result["errors"],
        "warning_count": result["warnings"],
        "info_count": result["info"],
        "exact_duplicates": result["exact_duplicates"],
        "completeness_score": result["completeness_score"],
        "field_completeness": result["field_completeness"],
        "report": str(report_path) if report_path else None,
        "report_backup": str(report_backup) if report_backup else None,
        "warnings": warnings,
        "issues": result["issues"][:200],
        "issues_truncated": len(result["issues"]) > 200,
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
        "default_columns": DEFAULT_COLUMNS,
        "missing_default_columns": [
            header
            for header in DEFAULT_COLUMNS
            if OUTPUT_FIELD_MAP.get(header, header) not in mapping
        ],
        "missing_standard_columns": [
            field for field in STANDARD_COLUMNS if field not in mapping
        ],
    }


def parse_column_maps(values) -> dict:
    field_aliases = {"clinica": "nome_clinica", "fonte": "url_fonte"}
    overrides = {}
    used_headers = set()
    for value in values or []:
        if "=" not in value:
            raise ClinicFinderError(
                "Formato de --map inválido. Use campo=\"Coluna Existente\"."
            )
        field, header = value.split("=", 1)
        field = field.strip()
        header = header.strip()
        field = field_aliases.get(field, field)
        if field not in STANDARD_COLUMNS:
            raise ClinicFinderError(
                f"Campo padrão desconhecido em --map: {field}"
            )
        if not header:
            raise ClinicFinderError(
                f"Coluna vazia informada em --map para o campo {field}."
            )
        normalized_header = header_key(header)
        if normalized_header in used_headers:
            raise ClinicFinderError(
                f"A coluna '{header}' já foi mapeada para outro campo."
            )
        used_headers.add(normalized_header)
        overrides[field] = header
    return overrides


def build_location_spec(args) -> LocationSpec:
    parsed = parse_location(getattr(args, "location", "") or "")
    candidate = LocationSpec(
        neighborhood=args.neighborhood or parsed.neighborhood,
        city=args.city or parsed.city,
        state=args.state or parsed.state,
        country=args.country or parsed.country,
    )
    if not candidate.has_target:
        raise ClinicFinderError(
            "Informe a localização com --location ou com --city/--state/"
            "--country/--neighborhood."
        )
    return candidate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create, filter, validate or merge a clinic CSV."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    create = subparsers.add_parser(
        "create", help="Create a new standard CSV from JSON/JSONL/CSV."
    )
    create.add_argument(
        "--input", required=True, help="JSON, JSONL or CSV de origem"
    )
    create.add_argument("--output", required=True, help="CSV de saída")
    create.add_argument("--report", help="CSV opcional com duplicatas")
    create.add_argument(
        "--full",
        action="store_true",
        help="Exporta todas as colunas internas, não só o modelo de 6 colunas",
    )
    create.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever a saída (cria backup .bak)",
    )
    create.add_argument(
        "--dry-run", action="store_true", help="Não grava arquivos"
    )

    filter_cmd = subparsers.add_parser(
        "filter",
        help="Split records into confirmed / outside / unverified by location.",
    )
    filter_cmd.add_argument(
        "--input", required=True, help="JSON, JSONL ou CSV com registros"
    )
    filter_cmd.add_argument(
        "--location",
        help='Localização livre, ex.: "Boa Viagem, Recife, PE, Brasil"',
    )
    filter_cmd.add_argument(
        "--city", "--cidade", dest="city", help="Cidade"
    )
    filter_cmd.add_argument(
        "--state", "--estado", "--uf", dest="state", help="Estado ou UF"
    )
    filter_cmd.add_argument(
        "--country", "--pais", dest="country", help="País"
    )
    filter_cmd.add_argument(
        "--neighborhood", "--bairro", dest="neighborhood", help="Bairro"
    )
    filter_cmd.add_argument(
        "--output-dir", default=".", help="Diretório dos CSVs de saída"
    )
    filter_cmd.add_argument(
        "--prefix",
        help="Prefixo dos arquivos (padrão: clinicas_<local>)",
    )
    filter_cmd.add_argument(
        "--report", help="CSV opcional com a classificação de cada registro"
    )
    filter_cmd.add_argument(
        "--full",
        action="store_true",
        help="Exporta todas as colunas internas, não só o modelo de 6 colunas",
    )
    filter_cmd.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever os arquivos de saída",
    )
    filter_cmd.add_argument(
        "--dry-run", action="store_true", help="Não grava arquivos"
    )

    merge = subparsers.add_parser(
        "merge", help="Append only new records to an existing CSV."
    )
    merge.add_argument(
        "--input", required=True, help="JSON, JSONL ou CSV com novos registros"
    )
    merge.add_argument("--into", required=True, help="CSV existente")
    merge.add_argument(
        "--output", help="CSV de saída (padrão: *_atualizado.csv)"
    )
    merge.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever o original (cria backup .bak)",
    )
    merge.add_argument(
        "--add-missing-columns",
        action="store_true",
        help="Adiciona todas as colunas internas ausentes ao CSV existente",
    )
    merge.add_argument(
        "--add-compact-columns",
        action="store_true",
        help="Adiciona só as colunas do modelo compacto (inclui whatsapp_confirmado)",
    )
    merge.add_argument(
        "--map",
        dest="column_maps",
        action="append",
        default=[],
        help='Mapeamento manual, ex.: --map clinica="Nome Fantasia"',
    )
    merge.add_argument("--report", help="CSV opcional com duplicatas")
    merge.add_argument(
        "--dry-run", action="store_true", help="Não grava arquivos"
    )

    validate = subparsers.add_parser(
        "validate", help="Check record quality and exit 3 when invalid."
    )
    validate.add_argument(
        "--input", required=True, help="JSON, JSONL ou CSV a validar"
    )
    validate.add_argument(
        "--strict",
        action="store_true",
        help="Falha também quando há avisos",
    )
    validate.add_argument(
        "--report", help="CSV opcional com a lista de problemas"
    )
    validate.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever o relatório existente (cria backup .bak)",
    )

    inspect = subparsers.add_parser(
        "inspect", help="Show headers, delimiter, encoding and detected mapping."
    )
    inspect.add_argument("--input", required=True, help="CSV a inspecionar")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    exit_code = 0
    try:
        if args.command == "create":
            summary = create_csv(
                args.input,
                args.output,
                force=args.force,
                dry_run=args.dry_run,
                report_path=args.report,
                full=args.full,
            )
        elif args.command == "merge":
            summary = merge_csv(
                args.input,
                args.into,
                output_path=args.output,
                force=args.force,
                add_missing_columns=args.add_missing_columns,
                add_compact_columns=args.add_compact_columns,
                column_maps=parse_column_maps(args.column_maps),
                dry_run=args.dry_run,
                report_path=args.report,
            )
        elif args.command == "filter":
            summary = filter_csv(
                args.input,
                build_location_spec(args),
                output_dir=args.output_dir,
                prefix=args.prefix,
                force=args.force,
                dry_run=args.dry_run,
                report_path=args.report,
                full=args.full,
            )
        elif args.command == "validate":
            summary = validate_input(
                args.input,
                strict=args.strict,
                report_path=args.report,
                force=args.force,
            )
            if not summary["valid"]:
                exit_code = 3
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
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
