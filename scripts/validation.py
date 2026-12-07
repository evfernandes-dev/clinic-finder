#!/usr/bin/env python3
"""Record quality checks for clinic-finder.

The agent is expected to run ``process_csv.py validate`` before delivering a
CSV.  Validation is intentionally conservative: missing optional fields are
warnings, invented or malformed data is flagged, and nothing is rewritten.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from deduplicate import (
    STANDARD_COLUMNS,
    clean_value,
    deduplicate_records,
    extract_phones,
    normalize_phone,
    write_csv_file,
)

SEVERITY_ERROR = "erro"
SEVERITY_WARNING = "aviso"
SEVERITY_INFO = "info"

ISSUE_HEADERS = ["indice", "severidade", "campo", "nome_clinica", "mensagem"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
WHATSAPP_STATUS_VALUES = {"sim", "nao", "nao_verificado"}
COMPACT_FIELDS = [
    "nome_clinica",
    "telefone",
    "whatsapp_confirmado",
    "email",
    "url_fonte",
    "instagram",
    "linkedin",
    "endereco",
]

BR_UF = {
    "AC",
    "AL",
    "AP",
    "AM",
    "BA",
    "CE",
    "DF",
    "ES",
    "GO",
    "MA",
    "MT",
    "MS",
    "MG",
    "PA",
    "PB",
    "PR",
    "PE",
    "PI",
    "RJ",
    "RN",
    "RS",
    "RO",
    "RR",
    "SC",
    "SP",
    "SE",
    "TO",
}


def _issue(index: int, severity: str, field: str, name: str, message: str) -> dict:
    return {
        "indice": index,
        "severidade": severity,
        "campo": field,
        "nome_clinica": name,
        "mensagem": message,
    }


def _is_http_url(value: str) -> bool:
    text = clean_value(value)
    if not text or " " in text:
        return False
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def _phone_digits(value: str) -> str:
    return normalize_phone(value)


def _phone_problem(value: str) -> str:
    text = clean_value(value)
    if not text:
        return ""
    phones = extract_phones(text)
    if not phones:
        return "telefone sem dígitos suficientes"
    for phone in phones:
        if not 8 <= len(phone) <= 15:
            return "telefone com quantidade de dígitos improvável"
    return ""


def validate_records(records, *, compact: bool = False) -> dict:
    """Check every record and return issues, counts and completeness.

    ``compact`` means the input is the exported 7-column model, where address
    and city were intentionally dropped. In that case the "no location fields"
    warning would be noise.
    """
    issues = []
    records = list(records)
    if not records:
        issues.append(
            _issue(
                0,
                SEVERITY_ERROR,
                "registros",
                "",
                "nenhum registro para validar",
            )
        )

    for position, record in enumerate(records, 1):
        name = clean_value(record.get("nome_clinica"))
        if not name:
            issues.append(
                _issue(position, SEVERITY_ERROR, "nome_clinica", "",
                       "nome_clinica vazio: o registro não é identificável")
            )

        source = clean_value(record.get("url_fonte"))
        if not source:
            issues.append(
                _issue(position, SEVERITY_ERROR, "url_fonte", name,
                       "url_fonte vazia: a origem do registro não é rastreável")
            )
        elif not _is_http_url(source):
            issues.append(
                _issue(position, SEVERITY_WARNING, "url_fonte", name,
                       "url_fonte não é uma URL http(s) absoluta")
            )

        site = clean_value(record.get("site"))
        if site and not _is_http_url(site):
            issues.append(
                _issue(position, SEVERITY_WARNING, "site", name,
                       "site sem URL http(s) absoluta")
            )

        email = clean_value(record.get("email"))
        if email and not EMAIL_RE.match(email):
            issues.append(
                _issue(position, SEVERITY_WARNING, "email", name,
                       "email com formato inválido")
            )

        phone = clean_value(record.get("telefone"))
        problem = _phone_problem(phone)
        if problem:
            issues.append(
                _issue(position, SEVERITY_WARNING, "telefone", name, problem)
            )

        whatsapp = clean_value(record.get("whatsapp"))
        problem = _phone_problem(whatsapp)
        if problem:
            issues.append(
                _issue(position, SEVERITY_WARNING, "whatsapp", name, problem)
            )
        if (
            phone
            and whatsapp
            and _phone_digits(phone)
            and _phone_digits(phone) == _phone_digits(whatsapp)
        ):
            issues.append(
                _issue(position, SEVERITY_INFO, "whatsapp", name,
                       "whatsapp igual ao telefone")
            )

        status = clean_value(record.get("whatsapp_confirmado")).lower()
        if status and status not in WHATSAPP_STATUS_VALUES:
            issues.append(
                _issue(position, SEVERITY_WARNING, "whatsapp_confirmado", name,
                       "whatsapp_confirmado deve ser sim, nao ou "
                       "nao_verificado")
            )
        if status == "sim" and not phone and not whatsapp:
            issues.append(
                _issue(position, SEVERITY_WARNING, "whatsapp_confirmado", name,
                       "whatsapp_confirmado=sim sem telefone ou whatsapp")
            )

        city = clean_value(record.get("cidade"))
        address = clean_value(record.get("endereco"))
        if not compact and not city and not address:
            issues.append(
                _issue(position, SEVERITY_WARNING, "endereco", name,
                       "sem cidade nem endereço: a localização não pode ser "
                       "verificada")
            )

        country = clean_value(record.get("pais"))
        state = clean_value(record.get("estado"))
        if (
            country
            and "brasil" in country.lower()
            and state
            and state.upper() not in BR_UF
        ):
            issues.append(
                _issue(position, SEVERITY_WARNING, "estado", name,
                       "estado não é uma UF brasileira válida")
            )
    duplicate_outcome = deduplicate_records(records)
    for duplicate in duplicate_outcome.exact_duplicates:
        index = duplicate["index"] + 1
        name = duplicate.get("nome_clinica", "")
        related = duplicate.get("nome_relacionado", "")
        issues.append(
            _issue(index, SEVERITY_WARNING, "nome_clinica", name,
                   "duplicata exata de " + (related or "registro anterior")
                   + " (" + duplicate.get("motivo", "") + ")")
        )

    errors = sum(1 for item in issues if item["severidade"] == SEVERITY_ERROR)
    warnings = sum(
        1 for item in issues if item["severidade"] == SEVERITY_WARNING
    )
    info = sum(1 for item in issues if item["severidade"] == SEVERITY_INFO)

    completeness = {}
    total = len(records)
    filled_total = 0
    columns = COMPACT_FIELDS if compact else STANDARD_COLUMNS
    for column in columns:
        filled = sum(
            1 for record in records if clean_value(record.get(column, ""))
        )
        filled_total += filled
        completeness[column] = {
            "preenchidos": filled,
            "percentual": round(100.0 * filled / total, 1) if total else 0.0,
        }
    score = (
        round(100.0 * filled_total / (total * len(columns)), 1)
        if total
        else 0.0
    )

    return {
        "records": total,
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "issues": issues,
        "field_completeness": completeness,
        "completeness_score": score,
        "exact_duplicates": len(duplicate_outcome.exact_duplicates),
    }


def write_issues_report(path, issues) -> None:
    rows = [
        [
            item["indice"],
            item["severidade"],
            item["campo"],
            item["nome_clinica"],
            item["mensagem"],
        ]
        for item in issues
    ]
    write_csv_file(path, ISSUE_HEADERS, rows)
