#!/usr/bin/env python3
"""Create a clinic CSV, split it by location, validate it or merge new rows.

Visible sheet:
clinica, telefone, email, fonte, instagram, linkedin, observacao

Master CSV:
the visible fields plus endereco, bairro, cidade, estado, pais,
especialidade, tipo, status_ativo, verificado_em, whatsapp_confirmado,
whatsapp and site.

Internal fields (JSON):
nome_clinica, especialidade, endereco, bairro, cidade, estado, pais,
telefone, whatsapp, email, site, url_fonte, instagram, linkedin,
whatsapp_confirmado, whatsapp_evidencia, tipo, status_ativo, verificado_em,
observacao

The scripts only manipulate CSV/JSON files. Research is performed by the agent.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

from deduplicate import (
    DEFAULT_COLUMNS,
    MASTER_COLUMNS,
    OUTPUT_FIELD_MAP,
    STANDARD_COLUMNS,
    VISIBLE_COLUMNS,
    ClinicFinderError,
    ColumnMappingError,
    _addresses_match,
    backup_file,
    build_identity,
    build_output_row,
    clean_value,
    deduplicate_records,
    header_key,
    map_headers,
    map_record_to_standard,
    normalize_text,
    prepare_report_path,
    read_csv_file,
    record_from_row,
    sample_items,
    split_new_records,
    write_csv_file,
    write_duplicate_report,
)
from locate import (
    BR_STATES,
    CONFIRMED,
    OUTSIDE,
    UNVERIFIED,
    LocationSpec,
    default_prefix,
    parse_location,
    split_records,
)
from validation import (
    is_search_result_url,
    sanitize_records,
    validate_records,
    write_issues_report,
)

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


def _master_path_for(visible_path) -> Path:
    visible_path = Path(visible_path)
    return visible_path.with_name(
        visible_path.stem + "_master" + visible_path.suffix
    )


def _sanitize_input(records):
    clean, issues = sanitize_records(records)
    warnings = [
        f"{issue['campo']}: {issue['mensagem']}" for issue in issues
    ]
    return clean, issues, warnings


def _write_visible(path, headers, records, delimiter=","):
    rows = [build_output_row(record, headers) for record in records]
    write_csv_file(path, headers, rows, delimiter=delimiter)


def _write_master(path, records, delimiter=","):
    rows = [build_output_row(record, MASTER_COLUMNS) for record in records]
    write_csv_file(path, MASTER_COLUMNS, rows, delimiter=delimiter)


def _alternate_xlsx_path(xlsx_path) -> Path:
    xlsx_path = Path(xlsx_path)
    for number in range(2, 100):
        candidate = xlsx_path.with_name(
            f"{xlsx_path.stem}_{number}{xlsx_path.suffix}"
        )
        if not candidate.exists():
            return candidate
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    return xlsx_path.with_name(
        f"{xlsx_path.stem}_{stamp}{xlsx_path.suffix}"
    )


def _auto_xlsx(visible_path, master_path, *, force=False, dry_run=False):
    if dry_run or not visible_path:
        return None, []
    visible_path = Path(visible_path)
    if not visible_path.exists():
        return None, []
    xlsx_path = visible_path.with_suffix(".xlsx")
    try:
        from export_xlsx import export_xlsx

        export_xlsx(
            visible_path,
            xlsx_path,
            master_path=master_path,
            force=True,
        )
    except ClinicFinderError as exc:
        return None, [f"XLSX não gerado: {exc}"]
    except OSError:
        alternate = _alternate_xlsx_path(xlsx_path)
        try:
            export_xlsx(
                visible_path,
                alternate,
                master_path=master_path,
                force=True,
            )
        except (ClinicFinderError, OSError) as exc:
            return None, [f"XLSX não gerado: {exc}"]
        return alternate, [
            f"XLSX original em uso ({xlsx_path}); gerado em {alternate}."
        ]
    return xlsx_path, []


def _write_suspects(
    path, exact, suspected, *, force=False, dry_run=False, full_items=None
):
    if not path:
        return None
    path = Path(path)
    if path.exists() and not force:
        raise ClinicFinderError(
            f"O arquivo de suspeitos já existe: {path}. Use --force."
        )
    suspect_exact = [
        item
        for item in exact
        if "ausente" in item.get("motivo", "")
        or "filial" in item.get("motivo", "")
    ]
    if not dry_run:
        if path.exists():
            backup_file(path)
        if full_items is not None:
            headers = MASTER_COLUMNS + ["motivo", "tipo_suspeita"]
            rows = [
                build_output_row(item["record"], MASTER_COLUMNS)
                + [item["motivo"], item["tipo"]]
                for item in full_items
            ]
            write_csv_file(path, headers, rows)
        else:
            write_duplicate_report(path, suspect_exact, suspected)
    return str(path)


def _mapped_row(record, headers, mapping):
    positions = {header: index for index, header in enumerate(headers)}
    row = [""] * len(headers)
    for field, header in mapping.items():
        index = positions.get(header)
        if index is not None:
            row[index] = clean_value(record.get(field, ""))
    return row


def _split_source_records(records):
    valid = []
    invalid = []
    for index, record in enumerate(records, 1):
        source = clean_value(record.get("url_fonte", ""))
        if is_search_result_url(source):
            invalid.append(
                {
                    "index": index,
                    "record": record,
                    "motivo": (
                        "url_fonte é página de resultados de busca, "
                        "não página de detalhe"
                    ),
                }
            )
        else:
            valid.append(record)
    return valid, invalid


def _source_quarantine_path(output_path) -> Path:
    output_path = Path(output_path)
    return output_path.with_name(
        output_path.stem + "_fontes_invalidas" + output_path.suffix
    )


def _write_source_quarantine(path, items, *, force=False, dry_run=False):
    if not items:
        return None
    path = Path(path)
    if path.exists() and not force:
        raise ClinicFinderError(
            f"O arquivo de fontes inválidas já existe: {path}. Use --force."
        )
    if not dry_run:
        if path.exists():
            backup_file(path)
        headers = MASTER_COLUMNS + ["motivo"]
        rows = [
            build_output_row(item["record"], MASTER_COLUMNS)
            + [item["motivo"]]
            for item in items
        ]
        write_csv_file(path, headers, rows)
    return str(path)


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
    master_path=None,
    suspects_path=None,
    force: bool = False,
    dry_run: bool = False,
    report_path=None,
    full: bool = False,
    delimiter: str = ",",
) -> dict:
    input_path = Path(input_path)
    records, warnings = read_records_input(input_path)
    if input_path.suffix.lower() in (".csv", ".tsv"):
        companion = _master_path_for(input_path)
        if companion.exists():
            records, warnings = read_records_input(companion)
    if not records:
        raise ClinicFinderError(
            "Nenhum registro encontrado; nenhum CSV foi criado."
        )
    records, invalid_sources = _split_source_records(records)
    if invalid_sources:
        warnings.append(
            f"{len(invalid_sources)} registro(s) com fonte de busca "
            "fora da planilha; veja o relatório/quarentena."
        )
        if not records:
            output_path = Path(output_path)
            quarantine = _source_quarantine_path(output_path)
            _write_source_quarantine(
                quarantine, invalid_sources, force=force, dry_run=dry_run
            )
            raise ClinicFinderError(
                "Nenhum registro válido; os registros com fonte de busca "
                "foram salvos na quarentena."
            )
    records, social_issues, social_warnings = _sanitize_input(records)
    warnings.extend(social_warnings)
    warnings.extend(_quality_warnings(records))
    outcome = deduplicate_records(records)
    output_path = Path(output_path)
    master_path = Path(master_path) if master_path else _master_path_for(output_path)
    invalid_path = _source_quarantine_path(output_path)
    if output_path.resolve() == master_path.resolve():
        raise ClinicFinderError(
            "O CSV visível e o CSV mestre precisam ter caminhos diferentes."
        )
    headers = MASTER_COLUMNS if full else VISIBLE_COLUMNS
    report_path, report_backup = prepare_report_path(
        report_path,
        [input_path, output_path, master_path, invalid_path],
        force=force,
        backup=not dry_run,
    )
    backup = None
    master_backup = None

    if not dry_run:
        for path in (output_path, master_path):
            if path.exists():
                if not force:
                    raise ClinicFinderError(
                        f"O arquivo de saída já existe: {path}. "
                        "Use 'merge' para adicionar a um CSV existente ou "
                        "--force após autorização explícita."
                    )
                if path == output_path:
                    backup = backup_file(path)
                else:
                    master_backup = backup_file(path)
        _write_visible(output_path, headers, outcome.unique, delimiter)
        _write_master(master_path, outcome.unique, delimiter)
        if report_path:
            write_duplicate_report(
                report_path,
                outcome.exact_duplicates,
                outcome.suspected_duplicates,
                invalid_sources,
            )
        full_suspect_items = []
        for kind, items in (
            ("exato", outcome.exact_duplicates),
            ("suspeito", outcome.suspected_duplicates),
        ):
            for item in items:
                index = item.get("index")
                if isinstance(index, int) and 0 <= index < len(records):
                    full_suspect_items.append(
                        {
                            "record": records[index],
                            "motivo": item.get("motivo", ""),
                            "tipo": kind,
                        }
                    )
        _write_suspects(
            suspects_path,
            outcome.exact_duplicates,
            outcome.suspected_duplicates,
            force=force,
            dry_run=dry_run,
            full_items=full_suspect_items,
        )
        _write_source_quarantine(
            invalid_path,
            invalid_sources,
            force=force,
            dry_run=dry_run,
        )

    xlsx_path, xlsx_warnings = _auto_xlsx(
        output_path, master_path, force=force, dry_run=dry_run
    )
    warnings.extend(xlsx_warnings)

    return {
        "ok": True,
        "mode": "create",
        "input": str(input_path),
        "output": str(output_path),
        "master": str(master_path),
        "xlsx": str(xlsx_path) if xlsx_path else None,
        "suspects": str(suspects_path) if suspects_path else None,
        "invalid_sources": invalid_sources,
        "invalid_sources_file": (
            str(invalid_path) if invalid_sources else None
        ),
        "records_received": len(records),
        "records_written": len(outcome.unique),
        "exact_duplicates_removed": len(outcome.exact_duplicates),
        "suspected_duplicates_kept": len(outcome.suspected_duplicates),
        "columns": headers,
        "master_columns": MASTER_COLUMNS,
        "full_schema": full,
        "delimiter": delimiter,
        "encoding": "utf-8-sig",
        "warnings": warnings,
        "social_issues": social_issues,
        "exact_duplicates": sample_items(outcome.exact_duplicates),
        "suspected_duplicates": sample_items(outcome.suspected_duplicates),
        "backup": str(backup) if backup else None,
        "master_backup": str(master_backup) if master_backup else None,
        "report_backup": str(report_backup) if report_backup else None,
        "dry_run": dry_run,
    }


def _legacy_merge_csv(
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


def _is_bare_domain(value) -> bool:
    text = clean_value(value)
    if not text:
        return True
    if " " in text:
        return False
    if "://" in text:
        from urllib.parse import urlsplit

        parts = urlsplit(text)
        if not parts.hostname:
            return False
        return parts.path in ("", "/") and not parts.query
    if "/" in text:
        return False
    parts = text.lower().strip(".").split(".")
    return len(parts) >= 2 and all(part for part in parts)


def _weak_source_duplicate(existing: dict, new: dict):
    a = build_identity(existing)
    b = build_identity(new)
    same_name = bool(a.name and a.name == b.name)
    same_phones = bool(a.phones & b.phones)
    if not same_name or not same_phones:
        return None
    address_match = _addresses_match(
        a.address, b.address, a.city, b.city
    )
    address_conflict = bool(
        a.address and b.address and not address_match
    )
    if address_conflict:
        return None
    old_weak = any(
        _is_bare_domain(existing.get(field, ""))
        for field in ("url_fonte", "instagram", "linkedin")
    )
    if not a.address or not b.address:
        return "suspect"
    if old_weak:
        return "exact"
    return None


def merge_csv(
    input_path,
    into_path,
    *,
    master_path=None,
    output_path=None,
    master_output=None,
    suspects_path=None,
    force: bool = False,
    add_missing_columns: bool = False,
    add_compact_columns: bool = False,
    column_maps=None,
    dry_run: bool = False,
    report_path=None,
) -> dict:
    input_path = Path(input_path)
    into_path = Path(into_path)
    master_input = (
        Path(master_path) if master_path else _master_path_for(into_path)
    )
    existing = read_csv_file(into_path)
    mapping, unmapped = map_headers(existing.headers, overrides=column_maps)
    if not mapping:
        raise ColumnMappingError(
            "Nenhuma coluna do CSV visível foi reconhecida. "
            "Use inspect e --map após confirmação."
        )

    new_records, warnings = read_records_input(input_path)
    original_new_count = len(new_records)
    new_records, invalid_sources = _split_source_records(new_records)
    if invalid_sources:
        warnings.append(
            f"{len(invalid_sources)} registro(s) com fonte de busca "
            "fora da planilha; veja o relatório/quarentena."
        )
    new_records, social_issues, social_warnings = _sanitize_input(new_records)
    warnings.extend(social_warnings)
    warnings.extend(_quality_warnings(new_records))

    if master_input.exists():
        master_file = read_csv_file(master_input)
        master_mapping, master_unmapped = map_headers(master_file.headers)
        if not master_mapping:
            raise ColumnMappingError(
                "Nenhuma coluna do CSV mestre foi reconhecida."
            )
        master_records = [
            record_from_row(master_file.headers, row, master_mapping)
            for row in master_file.rows
        ]
    else:
        master_mapping = mapping
        master_unmapped = unmapped
        master_records = [
            record_from_row(existing.headers, row, mapping)
            for row in existing.rows
        ]

    accepted, exact, suspected = split_new_records(
        master_records, new_records
    )
    full_suspect_items = []
    for kind, items in (("exato", exact), ("suspeito", suspected)):
        for item in items:
            index = item.get("index")
            if isinstance(index, int) and 0 <= index < len(new_records):
                full_suspect_items.append(
                    {
                        "record": new_records[index],
                        "motivo": item.get("motivo", ""),
                        "tipo": kind,
                    }
                )
    flagged_indices = {
        item.get("index") for item in exact + suspected
    }
    new_index_by_id = {
        id(record): index for index, record in enumerate(new_records)
    }
    weak_accepted = []
    for index, record in enumerate(accepted):
        original_index = new_index_by_id.get(id(record), index)
        matches = [
            (existing_index, _weak_source_duplicate(existing, record))
            for existing_index, existing in enumerate(master_records)
            if _weak_source_duplicate(existing, record)
        ]
        if not matches:
            weak_accepted.append(record)
            continue
        if original_index in flagged_indices:
            # Already listed as exact/suspected by split_new_records.
            continue
        kind = "suspect" if (
            len(matches) > 1 or any(level == "suspect" for _, level in matches)
        ) else "exact"
        item = {
            "index": original_index,
            "similar_to": matches[0][0],
            "origem": "existente",
            "motivo": (
                "linha antiga com fonte/rede só domínio ou vazia; "
                + (
                    "possível filial"
                    if kind == "suspect"
                    else "mesmo nome e telefone"
                )
            ),
            "nome_clinica": _record_label(record),
            "nome_relacionado": _record_label(
                master_records[matches[0][0]]
            ),
        }
        if kind == "suspect":
            suspected.append(item)
        else:
            exact.append(item)
        full_suspect_items.append(
            {
                "record": record,
                "motivo": item["motivo"],
                "tipo": "suspeito" if kind == "suspect" else "exato",
            }
        )
    accepted = weak_accepted

    if output_path is None:
        output_path = into_path.with_name(
            into_path.stem + "_atualizado" + into_path.suffix
        )
    else:
        output_path = Path(output_path)
    if master_output is None:
        master_output = _master_path_for(output_path)
    else:
        master_output = Path(master_output)
    if output_path.resolve() == master_output.resolve():
        raise ClinicFinderError(
            "O CSV visível e o CSV mestre precisam ter caminhos diferentes."
        )

    report_path, report_backup = prepare_report_path(
        report_path,
        [
            input_path,
            into_path,
            master_input,
            output_path,
            master_output,
            _source_quarantine_path(output_path),
        ],
        force=force,
        backup=not dry_run,
    )

    for path in (output_path, master_output):
        if path.exists() and not force:
            raise ClinicFinderError(
                f"O arquivo de saída já existe: {path}. Use --force "
                "após autorização explícita do usuário."
            )

    visible_rows = [list(row) for row in existing.rows]
    for record in accepted:
        visible_rows.append(_mapped_row(record, existing.headers, mapping))
    master_rows = [
        build_output_row(record, MASTER_COLUMNS)
        for record in master_records + accepted
    ]

    backup = None
    master_backup = None
    if not dry_run:
        if output_path.exists():
            backup = backup_file(output_path)
        if master_output.exists():
            master_backup = backup_file(master_output)
        write_csv_file(
            output_path,
            existing.headers,
            visible_rows,
            delimiter=existing.delimiter,
            newline=existing.newline,
            bom=True,
        )
        write_csv_file(master_output, MASTER_COLUMNS, master_rows)
        if report_path:
            write_duplicate_report(
                report_path, exact, suspected, invalid_sources
            )
        _write_suspects(
            suspects_path,
            exact,
            suspected,
            force=force,
            dry_run=dry_run,
            full_items=full_suspect_items,
        )
        _write_source_quarantine(
            _source_quarantine_path(output_path),
            invalid_sources,
            force=force,
            dry_run=dry_run,
        )

    xlsx_path, xlsx_warnings = _auto_xlsx(
        output_path, master_output, force=force, dry_run=dry_run
    )
    warnings.extend(xlsx_warnings)

    return {
        "ok": True,
        "mode": "merge",
        "input": str(input_path),
        "existing": str(into_path),
        "master": str(master_input),
        "output": str(output_path),
        "master_output": str(master_output),
        "xlsx": str(xlsx_path) if xlsx_path else None,
        "suspects": str(suspects_path) if suspects_path else None,
        "existing_records": len(existing.rows),
        "master_records": len(master_records),
        "new_records_received": original_new_count,
        "invalid_sources": invalid_sources,
        "invalid_sources_file": (
            str(_source_quarantine_path(output_path))
            if invalid_sources
            else None
        ),
        "added": len(accepted),
        "skipped_exact_duplicates": len(exact),
        "suspected_duplicates_kept": len(suspected),
        "final_records": len(existing.rows) + len(accepted),
        "columns_mapped": mapping,
        "columns_unmapped": unmapped,
        "master_columns_mapped": master_mapping,
        "master_columns_unmapped": master_unmapped,
        "added_columns": [],
        "compact_columns": False,
        "output_columns": list(existing.headers),
        "master_columns": MASTER_COLUMNS,
        "warnings": warnings,
        "social_issues": social_issues,
        "exact_duplicates": sample_items(exact),
        "suspected_duplicates": sample_items(suspected),
        "backup": str(backup) if backup else None,
        "master_backup": str(master_backup) if master_backup else None,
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


def _type_matches(record, types) -> bool:
    if not types:
        return True
    value = normalize_text(record.get("tipo", "") or "nao_verificado")
    return value in {normalize_text(item) for item in types}


def _specialty_matches(record, specialty) -> bool:
    if not specialty:
        return True
    wanted = normalize_text(specialty)
    have = normalize_text(record.get("especialidade", ""))
    return bool(wanted and wanted in have)


def filter_csv(
    input_path,
    spec: LocationSpec,
    *,
    output_dir=".",
    prefix=None,
    specialty=None,
    type_filter=None,
    force: bool = False,
    dry_run: bool = False,
    report_path=None,
    full: bool = False,
    delimiter: str = ",",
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
    records, social_issues, social_warnings = _sanitize_input(records)
    warnings.extend(social_warnings)

    type_values = [
        item.strip() for item in (type_filter or []) if item.strip()
    ]
    filtered = []
    excluded = []
    for record in records:
        if _type_matches(record, type_values) and _specialty_matches(
            record, specialty
        ):
            filtered.append(record)
        else:
            excluded.append(record)

    outcome = split_records(filtered, spec)
    prefix = prefix or default_prefix(spec)
    output_dir = Path(output_dir)
    targets = {
        bucket: output_dir / f"{prefix}_{suffix}.csv"
        for bucket, suffix in BUCKET_SUFFIXES.items()
    }
    excluded_target = output_dir / f"{prefix}_fora_do_filtro.csv"
    master_targets = {
        bucket: _master_path_for(path) for bucket, path in targets.items()
    }
    all_targets = list(targets.values()) + list(master_targets.values())
    if excluded:
        all_targets.append(excluded_target)
        all_targets.append(_master_path_for(excluded_target))
    report_path, report_backup = prepare_report_path(
        report_path,
        [input_path, *all_targets],
        force=force,
        backup=not dry_run,
    )
    existing = [str(path) for path in all_targets if path.exists()]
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
    headers = MASTER_COLUMNS if full else VISIBLE_COLUMNS
    outputs = {suffix: None for suffix in BUCKET_SUFFIXES.values()}
    masters = {suffix: None for suffix in BUCKET_SUFFIXES.values()}
    backups = {}
    if not dry_run:
        for bucket, path in targets.items():
            bucket_records = buckets[bucket]
            if not bucket_records:
                continue
            if path.exists():
                backups[str(path)] = str(backup_file(path))
            master_path = master_targets[bucket]
            if master_path.exists():
                backups[str(master_path)] = str(backup_file(master_path))
            _write_visible(path, headers, bucket_records, delimiter)
            _write_master(master_path, bucket_records, delimiter)
            outputs[BUCKET_SUFFIXES[bucket]] = str(path)
            masters[BUCKET_SUFFIXES[bucket]] = str(master_path)
        if excluded:
            if excluded_target.exists():
                backups[str(excluded_target)] = str(backup_file(excluded_target))
            excluded_master = _master_path_for(excluded_target)
            if excluded_master.exists():
                backups[str(excluded_master)] = str(
                    backup_file(excluded_master)
                )
            _write_visible(excluded_target, headers, excluded, delimiter)
            _write_master(excluded_master, excluded, delimiter)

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
        "delimiter": delimiter,
        "location": spec.as_dict(),
        "location_label": spec.describe(),
        "records_received": len(records),
        "confirmed": len(outcome.confirmed),
        "outside_area": len(outcome.outside),
        "unverified": len(outcome.unverified),
        "excluded": len(excluded),
        "prefix": prefix,
        "outputs": outputs,
        "masters": masters,
        "backups": backups,
        "social_issues": social_issues,
        "report": report,
        "report_backup": str(report_backup) if report_backup else None,
        "warnings": warnings,
        "outside_samples": _filter_samples(outcome.details, OUTSIDE),
        "unverified_samples": _filter_samples(outcome.details, UNVERIFIED),
        "dry_run": dry_run,
    }


def filter_states(
    input_path,
    states,
    *,
    output_dir=".",
    progress_path=None,
    force: bool = False,
    dry_run: bool = False,
    specialty=None,
    type_filter=None,
    restart: bool = False,
    delimiter: str = ",",
) -> dict:
    state_list = []
    for state in states:
        code = state.strip().upper()
        if not code:
            continue
        if code not in BR_STATES:
            raise ClinicFinderError(f"UF desconhecida: {code}")
        if code not in state_list:
            state_list.append(code)
    if not state_list:
        raise ClinicFinderError("Informe pelo menos uma UF em --states.")

    output_dir = Path(output_dir)
    progress_path = (
        Path(progress_path)
        if progress_path
        else output_dir / "filter_progress.json"
    )
    progress = {"states": {}}
    if progress_path.exists() and not restart:
        try:
            progress = json.loads(progress_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ClinicFinderError(
                f"Progresso inválido em {progress_path}: {exc}"
            ) from exc
    input_hash = hashlib.sha256(Path(input_path).read_bytes()).hexdigest()
    previous_hash = progress.get("input_sha256")
    input_changed = bool(progress.get("states")) and previous_hash != input_hash
    if restart or input_changed:
        progress = {"states": {}}
    progress["input_sha256"] = input_hash
    progress["input"] = str(input_path)
    progress.setdefault("states", {})

    results = {}
    for code in state_list:
        current = progress["states"].get(code, {})
        if current.get("status") == "done" and not restart and not input_changed:
            results[code] = {**current, "status": "skipped"}
            continue
        summary = filter_csv(
            input_path,
            LocationSpec(state=code),
            output_dir=output_dir,
            prefix=f"clinicas_{code}",
            specialty=specialty,
            type_filter=type_filter,
            force=force or input_changed,
            dry_run=dry_run,
            delimiter=delimiter,
        )
        record = {
            "status": "done",
            "confirmed": summary["confirmed"],
            "outputs": summary["outputs"],
            "masters": summary["masters"],
        }
        results[code] = record
        progress["states"][code] = record
        if not dry_run:
            progress_path.parent.mkdir(parents=True, exist_ok=True)
            progress_path.write_text(
                json.dumps(progress, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    return {
        "ok": True,
        "mode": "filter_states",
        "input": str(input_path),
        "states": state_list,
        "progress": str(progress_path),
        "input_sha256": input_hash,
        "input_changed": input_changed,
        "results": results,
        "dry_run": dry_run,
    }


def _update_candidate(existing: dict, new: dict) -> bool:
    a = build_identity(existing)
    b = build_identity(new)
    same_name = bool(a.name and a.name == b.name)
    same_address = dd_addresses_match(a, b)
    same_phones = bool(a.phones & b.phones)
    same_source = bool(a.source and a.source == b.source)
    if same_name and same_address:
        return True
    if same_name and same_phones:
        return True
    return bool(same_phones and same_source)


def dd_addresses_match(a, b) -> bool:
    from deduplicate import _addresses_match

    return _addresses_match(a.address, b.address, a.city, b.city)


def update_master(
    master_path,
    input_path,
    *,
    visible_path=None,
    master_output=None,
    visible_output=None,
    force: bool = False,
    dry_run: bool = False,
    report_path=None,
) -> dict:
    if visible_path is None and visible_output:
        raise ClinicFinderError(
            "Informe --visible junto com --visible-output: a planilha "
            "visível é a fonte do XLSX."
        )
    master_path = Path(master_path)
    master_file = read_csv_file(master_path)
    mapping, unmapped = map_headers(master_file.headers)
    if not mapping:
        raise ColumnMappingError("Nenhuma coluna do CSV mestre foi reconhecida.")
    master_records = [
        record_from_row(master_file.headers, row, mapping)
        for row in master_file.rows
    ]
    incoming, warnings = read_records_input(input_path)
    incoming, invalid_sources = _split_source_records(incoming)
    if invalid_sources:
        warnings.append(
            f"{len(invalid_sources)} registro(s) com fonte de busca "
            "fora da atualização; veja o relatório/quarentena."
        )
    incoming, social_issues, social_warnings = _sanitize_input(incoming)
    warnings.extend(social_warnings)

    updated = 0
    ambiguous = []
    ignored = []
    for position, new in enumerate(incoming, 1):
        candidates = [
            index
            for index, existing in enumerate(master_records)
            if _update_candidate(existing, new)
        ]
        if len(candidates) != 1:
            item = {
                "index": position,
                "nome_clinica": _record_label(new),
                "motivo": (
                    "nenhuma linha correspondente"
                    if not candidates
                    else f"{len(candidates)} linhas possíveis; não alterado"
                ),
            }
            if candidates:
                ambiguous.append(item)
            else:
                ignored.append(item)
            continue
        target = master_records[candidates[0]]
        changed = False
        weak_fields = {"url_fonte", "instagram", "linkedin"}
        for field in STANDARD_COLUMNS:
            old_value = clean_value(target.get(field, ""))
            new_value = clean_value(new.get(field, ""))
            if not new_value:
                continue
            if not old_value or (
                field in weak_fields and _is_bare_domain(old_value)
            ):
                target[field] = new_value
                changed = True
        if changed:
            updated += 1

    input_backups = {}
    if updated and not dry_run:
        for path in (master_path, visible_path):
            if path and Path(path).exists():
                input_backups[str(path)] = str(backup_file(Path(path)))

    master_output = (
        Path(master_output)
        if master_output
        else master_path.with_name(
            master_path.stem + "_atualizado" + master_path.suffix
        )
    )
    report_path, report_backup = prepare_report_path(
        report_path,
        [
            input_path,
            master_path,
            master_output,
            _source_quarantine_path(master_output),
        ],
        force=force,
        backup=not dry_run,
    )
    if master_output.exists() and not force:
        raise ClinicFinderError(
            f"O arquivo de saída já existe: {master_output}. Use --force."
        )

    visible_headers = None
    visible_mapping = None
    if visible_path:
        visible_path = Path(visible_path)
        visible_output = (
            Path(visible_output)
            if visible_output
            else visible_path.with_name(
                visible_path.stem + "_atualizado" + visible_path.suffix
            )
        )
        if visible_output.exists() and not force:
            raise ClinicFinderError(
                f"O arquivo de saída já existe: {visible_output}. Use --force."
            )
        visible_file = read_csv_file(visible_path)
        visible_headers = list(visible_file.headers)
        visible_mapping, _ = map_headers(visible_headers)

    backup = None
    visible_backup = None
    if not dry_run:
        if master_output.exists():
            backup = backup_file(master_output)
        write_csv_file(
            master_output,
            MASTER_COLUMNS,
            [build_output_row(record, MASTER_COLUMNS) for record in master_records],
        )
        if visible_path and visible_output:
            if visible_output.exists():
                visible_backup = backup_file(visible_output)
            visible_rows = [
                _mapped_row(record, visible_headers, visible_mapping)
                for record in master_records
            ]
            write_csv_file(
                visible_output,
                visible_headers,
                visible_rows,
                delimiter=visible_file.delimiter,
                newline=visible_file.newline,
                bom=True,
            )
        if report_path:
            items = [
                {
                    "index": item["index"],
                    "motivo": item["motivo"],
                    "nome_clinica": item["nome_clinica"],
                    "nome_relacionado": "",
                }
                for item in ambiguous + ignored
            ]
            write_duplicate_report(
                report_path, [], items, invalid_sources
            )
        _write_source_quarantine(
            _source_quarantine_path(master_output),
            invalid_sources,
            force=force,
            dry_run=dry_run,
        )

    xlsx_path, xlsx_warnings = _auto_xlsx(
        visible_output if visible_output else None,
        master_output,
        force=force,
        dry_run=dry_run,
    )
    warnings.extend(xlsx_warnings)

    return {
        "ok": True,
        "mode": "update",
        "input": str(input_path),
        "master": str(master_path),
        "master_output": str(master_output),
        "xlsx": str(xlsx_path) if xlsx_path else None,
        "visible": str(visible_path) if visible_path else None,
        "visible_output": str(visible_output) if visible_output else None,
        "updated": updated,
        "ambiguous": len(ambiguous),
        "ignored": len(ignored),
        "ambiguous_items": ambiguous,
        "ignored_items": ignored,
        "invalid_sources": invalid_sources,
        "invalid_sources_file": (
            str(_source_quarantine_path(master_output))
            if invalid_sources
            else None
        ),
        "social_issues": social_issues,
        "warnings": warnings,
        "backup": str(backup) if backup else None,
        "visible_backup": str(visible_backup) if visible_backup else None,
        "input_backups": input_backups,
        "report_backup": str(report_backup) if report_backup else None,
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
        and "cidade" not in keys
        and "endereco" not in keys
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
    create.add_argument("--output", required=True, help="CSV visível de saída")
    create.add_argument(
        "--master",
        help="CSV mestre (padrão: <output>_master.csv)",
    )
    create.add_argument("--report", help="CSV opcional com duplicatas")
    create.add_argument(
        "--suspects", help="CSV de suspeitos (filial/endereço ausente)"
    )
    create.add_argument(
        "--full",
        action="store_true",
        help="Faz o CSV visível usar o schema mestre (debug)",
    )
    create.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever a saída (cria backup .bak)",
    )
    create.add_argument(
        "--delimiter",
        choices=[",", ";"],
        default=",",
        help="Delimitador do CSV: ',' (padrão) ou ';' para Excel pt-BR",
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
        "--specialty",
        "--especialidade",
        help="Filtra por especialidade publicada",
    )
    filter_cmd.add_argument(
        "--type",
        "--tipo",
        help="Filtra por tipo: clinica, consultorio, hospital, ubs, "
        "laboratorio, nao_verificado (separe por vírgula)",
    )
    filter_cmd.add_argument(
        "--states",
        help="UFs separadas por vírgula; roda um estado por vez",
    )
    filter_cmd.add_argument(
        "--progress",
        help="JSON de progresso para --states "
        "(padrão: output_dir/filter_progress.json)",
    )
    filter_cmd.add_argument(
        "--restart",
        action="store_true",
        help="Zera o progresso de --states e refaz todos",
    )
    filter_cmd.add_argument(
        "--report", help="CSV opcional com a classificação de cada registro"
    )
    filter_cmd.add_argument(
        "--full",
        action="store_true",
        help="Faz o CSV visível usar o schema mestre (debug)",
    )
    filter_cmd.add_argument(
        "--delimiter",
        choices=[",", ";"],
        default=",",
        help="Delimitador do CSV: ',' (padrão) ou ';' para Excel pt-BR",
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
        "--output", help="CSV visível de saída (padrão: *_atualizado.csv)"
    )
    merge.add_argument(
        "--master",
        help="CSV mestre existente (padrão: <into>_master.csv)",
    )
    merge.add_argument(
        "--master-output",
        help="CSV mestre de saída (padrão: <output>_master.csv)",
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
        "--suspects", help="CSV de suspeitos (filial/endereço ausente)"
    )
    merge.add_argument(
        "--dry-run", action="store_true", help="Não grava arquivos"
    )

    update = subparsers.add_parser(
        "update",
        help="Fill empty master fields from new records without overwriting.",
    )
    update.add_argument("--master", required=True, help="CSV mestre")
    update.add_argument("--input", required=True, help="JSON/CSV com dados")
    update.add_argument("--visible", help="CSV visível a atualizar")
    update.add_argument("--master-output", help="CSV mestre de saída")
    update.add_argument(
        "--visible-output", help="CSV visível de saída (padrão: *_atualizado.csv)"
    )
    update.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever a saída (cria backup .bak)",
    )
    update.add_argument(
        "--dry-run", action="store_true", help="Não grava arquivos"
    )
    update.add_argument("--report", help="CSV de ambíguos/ignorados")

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
                master_path=args.master,
                suspects_path=args.suspects,
                force=args.force,
                dry_run=args.dry_run,
                report_path=args.report,
                full=args.full,
                delimiter=args.delimiter,
            )
        elif args.command == "merge":
            summary = merge_csv(
                args.input,
                args.into,
                master_path=args.master,
                output_path=args.output,
                master_output=args.master_output,
                suspects_path=args.suspects,
                force=args.force,
                column_maps=parse_column_maps(args.column_maps),
                dry_run=args.dry_run,
                report_path=args.report,
            )
        elif args.command == "filter":
            type_values = (
                [item.strip() for item in args.type.split(",")]
                if args.type
                else None
            )
            if args.states:
                summary = filter_states(
                    args.input,
                    args.states.split(","),
                    output_dir=args.output_dir,
                    progress_path=args.progress,
                    force=args.force,
                    dry_run=args.dry_run,
                    specialty=args.specialty,
                    type_filter=type_values,
                    restart=args.restart,
                    delimiter=args.delimiter,
                )
            else:
                summary = filter_csv(
                    args.input,
                    build_location_spec(args),
                    output_dir=args.output_dir,
                    prefix=args.prefix,
                    specialty=args.specialty,
                    type_filter=type_values,
                    force=args.force,
                    dry_run=args.dry_run,
                    report_path=args.report,
                    full=args.full,
                    delimiter=args.delimiter,
                )
        elif args.command == "update":
            summary = update_master(
                args.master,
                args.input,
                visible_path=args.visible,
                master_output=args.master_output,
                visible_output=args.visible_output,
                force=args.force,
                dry_run=args.dry_run,
                report_path=args.report,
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
