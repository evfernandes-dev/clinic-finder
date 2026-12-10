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
    strip_accents,
    write_csv_file,
)

SEVERITY_ERROR = "erro"
SEVERITY_WARNING = "aviso"
SEVERITY_INFO = "info"

ISSUE_HEADERS = ["indice", "severidade", "campo", "nome_clinica", "mensagem"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
WHATSAPP_STATUS_VALUES = {"sim", "nao", "nao_verificado"}
TIPO_VALUES = {
    "clinica",
    "consultorio",
    "hospital",
    "ubs",
    "laboratorio",
    "nao_verificado",
}
STATUS_ATIVO_VALUES = {"sim", "nao", "nao_verificado"}
COMPACT_FIELDS = [
    "nome_clinica",
    "telefone",
    "email",
    "url_fonte",
    "instagram",
    "linkedin",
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


def _social_problem(field: str, value: str) -> str:
    text = clean_value(value)
    if not text:
        return ""
    try:
        parts = urlsplit(text)
    except ValueError:
        return f"{field} inválido"
    host = (parts.hostname or "").lower().strip(".")
    path = parts.path.rstrip("/")
    if field == "instagram":
        if host not in {"instagram.com", "www.instagram.com"}:
            return "instagram deve usar instagram.com"
        if not path or path in {"/explore", "/reels", "/p"}:
            return "instagram sem perfil válido"
        return ""
    if field == "linkedin":
        if host not in {"linkedin.com", "www.linkedin.com"}:
            return "linkedin deve usar linkedin.com"
        if not (path.startswith("/company/") or path.startswith("/in/")):
            return "linkedin deve ser /company/ ou /in/"
        if path in {"/company", "/in"}:
            return "linkedin sem perfil válido"
        return ""
    return ""


def _sanitize_social(field: str, value: str) -> str:
    text = clean_value(value)
    return "" if _social_problem(field, text) else text


def _whatsapp_link(record: dict) -> str:
    values = [
        clean_value(record.get("whatsapp", "")),
        clean_value(record.get("site", "")),
        clean_value(record.get("url_fonte", "")),
        clean_value(record.get("whatsapp_evidencia", "")),
    ]
    joined = " ".join(values).lower()
    if "wa.me" in joined or "api.whatsapp.com" in joined:
        return next(
            value
            for value in values
            if "wa.me" in value.lower()
            or "api.whatsapp.com" in value.lower()
        )
    return ""


def _explicit_whatsapp_evidence(record: dict) -> str:
    evidence = clean_value(record.get("whatsapp_evidencia", ""))
    normalized = re.sub(r"\s+", " ", strip_accents(evidence)).lower()
    if "whatsapp" not in normalized and "whats app" not in normalized:
        return ""
    if any(
        phrase in normalized
        for phrase in (
            "nao e whatsapp",
            "nao eh whatsapp",
            "nao possui whatsapp",
            "nao tem whatsapp",
            "nao temos whatsapp",
            "nao atende whatsapp",
            "sem whatsapp",
            "not whatsapp",
            "whatsapp indisponivel",
            "whatsapp desativado",
            "whatsapp inativo",
            "whatsapp fora do ar",
        )
    ):
        return ""
    return evidence


def _has_whatsapp_evidence(record: dict) -> bool:
    return bool(_whatsapp_link(record) or _explicit_whatsapp_evidence(record))


def sanitize_record(record: dict) -> tuple:
    """Clear invalid social links and unproven WhatsApp confirmation.

    Returns ``(clean_record, issues)``; the record is a copy.
    """
    clean = dict(record)
    issues = []
    for field in ("instagram", "linkedin"):
        original = clean_value(clean.get(field, ""))
        cleaned = _sanitize_social(field, original)
        if original and not cleaned:
            issues.append(
                {
                    "campo": field,
                    "mensagem": _social_problem(field, original)
                    + "; valor removido",
                }
            )
        clean[field] = cleaned
    clean["whatsapp_confirmado"] = (
        clean_value(clean.get("whatsapp_confirmado", "")).lower()
    )
    if clean["whatsapp_confirmado"] == "sim":
        link = _whatsapp_link(clean)
        explicit = _explicit_whatsapp_evidence(clean)
        if link:
            if not clean_value(clean.get("whatsapp_evidencia", "")):
                clean["whatsapp_evidencia"] = link
        elif explicit:
            clean["whatsapp_evidencia"] = explicit
        else:
            clean["whatsapp_confirmado"] = "nao_verificado"
            clean["whatsapp_evidencia"] = ""
            issues.append(
                {
                    "campo": "whatsapp_confirmado",
                    "mensagem": (
                        "sem link wa.me/api.whatsapp.com nem texto expresso "
                        "da fonte; alterado para nao_verificado"
                    ),
                }
            )
    tipo = clean_value(clean.get("tipo", "")).lower()
    if not tipo:
        clean["tipo"] = "nao_verificado"
    elif tipo not in TIPO_VALUES:
        issues.append(
            {
                "campo": "tipo",
                "mensagem": f"tipo inválido ({clean['tipo']}); "
                "alterado para nao_verificado",
            }
        )
        clean["tipo"] = "nao_verificado"
    else:
        clean["tipo"] = tipo
    status_ativo = clean_value(clean.get("status_ativo", "")).lower()
    if not status_ativo:
        clean["status_ativo"] = "nao_verificado"
    elif status_ativo not in STATUS_ATIVO_VALUES:
        issues.append(
            {
                "campo": "status_ativo",
                "mensagem": f"status_ativo inválido ({clean['status_ativo']}); "
                "alterado para nao_verificado",
            }
        )
        clean["status_ativo"] = "nao_verificado"
    else:
        clean["status_ativo"] = status_ativo
    return clean, issues


def sanitize_records(records) -> tuple:
    clean_records = []
    issues = []
    for index, record in enumerate(records, 1):
        clean, record_issues = sanitize_record(record)
        clean_records.append(clean)
        for issue in record_issues:
            issues.append(
                _issue(
                    index,
                    SEVERITY_WARNING,
                    issue["campo"],
                    clean_value(clean.get("nome_clinica", "")),
                    issue["mensagem"],
                )
            )
    return clean_records, issues


def is_search_result_url(value: str) -> bool:
    text = clean_value(value)
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    path = parts.path.lower()
    query = (parts.query or "").lower()
    if "google." in host or host == "maps.google.com":
        if path.startswith("/maps/search"):
            return True
        if path.startswith("/search"):
            return True
        if path.rstrip("/") == "/maps" and (
            "q=" in query or "query=" in query
        ):
            return True
    if "bing.com" in host and path.startswith("/search"):
        return True
    if "duckduckgo.com" in host and path.startswith("/html"):
        return True
    return host == "search.yahoo.com"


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
        elif is_search_result_url(source):
            issues.append(
                _issue(position, SEVERITY_ERROR, "url_fonte", name,
                       "url_fonte é página de resultados de busca, "
                       "não página de detalhe")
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
        elif status == "sim" and not _has_whatsapp_evidence(record):
            issues.append(
                _issue(position, SEVERITY_WARNING, "whatsapp_confirmado", name,
                       "whatsapp_confirmado=sim sem link wa.me nem texto "
                       "expresso da fonte")
            )

        for social_field in ("instagram", "linkedin"):
            social_value = clean_value(record.get(social_field))
            social_problem = _social_problem(social_field, social_value)
            if social_problem:
                issues.append(
                    _issue(
                        position,
                        SEVERITY_WARNING,
                        social_field,
                        name,
                        social_problem + "; valor deve ficar vazio",
                    )
                )

        tipo = clean_value(record.get("tipo")).lower()
        if not tipo:
            issues.append(
                _issue(position, SEVERITY_WARNING, "tipo", name,
                       "tipo vazio; use nao_verificado")
            )
        elif tipo not in TIPO_VALUES:
            issues.append(
                _issue(position, SEVERITY_WARNING, "tipo", name,
                       "tipo deve ser clinica, consultorio, hospital, ubs, "
                       "laboratorio ou nao_verificado")
            )

        status_ativo = clean_value(record.get("status_ativo")).lower()
        if not status_ativo:
            issues.append(
                _issue(position, SEVERITY_WARNING, "status_ativo", name,
                       "status_ativo vazio; use nao_verificado")
            )
        elif status_ativo not in STATUS_ATIVO_VALUES:
            issues.append(
                _issue(position, SEVERITY_WARNING, "status_ativo", name,
                       "status_ativo deve ser sim, nao ou nao_verificado")
            )

        verified = clean_value(record.get("verificado_em"))
        if verified and not re.match(r"^\d{4}-\d{2}-\d{2}$", verified):
            issues.append(
                _issue(position, SEVERITY_WARNING, "verificado_em", name,
                       "verificado_em deve estar no formato YYYY-MM-DD")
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
    columns = [
        column
        for column in (COMPACT_FIELDS if compact else STANDARD_COLUMNS)
        if column != "whatsapp_evidencia"
    ]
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
