#!/usr/bin/env python3
"""Normalization, CSV I/O and deduplication core for clinic-finder."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import sys
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

STANDARD_COLUMNS = [
    "nome_clinica",
    "especialidade",
    "endereco",
    "bairro",
    "cidade",
    "estado",
    "pais",
    "telefone",
    "whatsapp",
    "email",
    "site",
    "url_fonte",
    "instagram",
    "linkedin",
    "whatsapp_confirmado",
    "whatsapp_evidencia",
    "tipo",
    "status_ativo",
    "verificado_em",
    "observacao",
]

# Planilha visível: exatamente as colunas que o usuário abre no dia a dia.
VISIBLE_COLUMNS = [
    "clinica",
    "telefone",
    "email",
    "fonte",
    "instagram",
    "linkedin",
    "observacao",
]

# CSV mestre: guarda tudo que a planilha visível não deve mostrar.
MASTER_COLUMNS = [
    "clinica",
    "telefone",
    "email",
    "fonte",
    "instagram",
    "linkedin",
    "observacao",
    "endereco",
    "bairro",
    "cidade",
    "estado",
    "pais",
    "especialidade",
    "tipo",
    "status_ativo",
    "verificado_em",
    "whatsapp_confirmado",
    "whatsapp_evidencia",
    "whatsapp",
    "site",
]

DEFAULT_COLUMNS = VISIBLE_COLUMNS

# Cabeçalho do CSV (visível ou mestre) -> campo interno.
OUTPUT_FIELD_MAP = {
    "clinica": "nome_clinica",
    "telefone": "telefone",
    "email": "email",
    "fonte": "url_fonte",
    "instagram": "instagram",
    "linkedin": "linkedin",
    "observacao": "observacao",
    "endereco": "endereco",
    "bairro": "bairro",
    "cidade": "cidade",
    "estado": "estado",
    "pais": "pais",
    "especialidade": "especialidade",
    "tipo": "tipo",
    "status_ativo": "status_ativo",
    "verificado_em": "verificado_em",
    "whatsapp_confirmado": "whatsapp_confirmado",
    "whatsapp_evidencia": "whatsapp_evidencia",
    "whatsapp": "whatsapp",
    "site": "site",
}

FIELD_ALIASES = {
    "nome_clinica": [
        "clinica",
        "nome_clinica",
        "nome_da_clinica",
        "nome",
        "nome_do_estabelecimento",
        "estabelecimento",
        "nome_fantasia",
        "name",
        "clinic",
        "clinic_name",
        "business_name",
    ],
    "especialidade": [
        "especialidade",
        "especialidades",
        "specialty",
        "specialties",
        "area",
        "area_de_atuacao",
    ],
    "endereco": [
        "endereco",
        "address",
        "logradouro",
        "rua",
        "endereco_completo",
        "full_address",
    ],
    "bairro": ["bairro", "neighborhood", "district", "suburb"],
    "cidade": ["cidade", "city", "municipio", "town"],
    "estado": ["estado", "state", "uf", "provincia", "region"],
    "pais": ["pais", "country"],
    "telefone": [
        "telefone",
        "telefones",
        "phone",
        "telephone",
        "tel",
        "fone",
        "fone_fixo",
        "telefone_fixo",
        "phone_number",
    ],
    "whatsapp": ["whatsapp", "whats", "whats_app", "whatsapp_number"],
    "email": [
        "email",
        "e_mail",
        "correio_eletronico",
        "correo_electronico",
        "mail",
    ],
    "site": [
        "site",
        "website",
        "web_site",
        "homepage",
        "pagina",
        "pagina_web",
        "url_site",
        "site_url",
        "clinic_site",
        "url_do_site",
    ],
    "url_fonte": [
        "fonte",
        "url_fonte",
        "source",
        "source_url",
        "url_origem",
        "origem",
        "link_fonte",
        "listing_url",
        "profile_url",
    ],
    "instagram": [
        "instagram",
        "insta",
        "instagram_url",
        "instagram_profile",
        "perfil_instagram",
        "ig",
    ],
    "linkedin": [
        "linkedin",
        "linked_in",
        "linkedin_url",
        "linkedin_profile",
        "perfil_linkedin",
    ],
    "whatsapp_confirmado": [
        "whatsapp_confirmado",
        "whatsapp_verificado",
        "whatsapp_status",
        "status_whatsapp",
        "confirmacao_whatsapp",
        "whatsapp_confirmed",
    ],
    "whatsapp_evidencia": [
        "whatsapp_evidencia",
        "evidencia_whatsapp",
        "whatsapp_evidence",
        "evidencia",
        "evidence",
    ],
    "tipo": [
        "tipo",
        "type",
        "categoria",
        "category",
        "tipo_estabelecimento",
        "tipo_de_estabelecimento",
    ],
    "status_ativo": [
        "status_ativo",
        "ativo",
        "status",
        "situacao",
        "active",
        "active_status",
    ],
    "verificado_em": [
        "verificado_em",
        "verificado",
        "data_verificacao",
        "verificado_em_data",
        "last_verified",
        "verified_at",
    ],
    "observacao": [
        "observacao",
        "observacoes",
        "nota",
        "notas",
        "notes",
        "comentario",
    ],
}

LEGAL_SUFFIXES = {
    "ltda",
    "me",
    "epp",
    "eireli",
    "sa",
    "s_a",
    "ss",
    "cia",
    "inc",
    "llc",
    "ltd",
}

UTF8_BOM = b"\xef\xbb\xbf"
FORMULA_PREFIXES = ("=", "+", "-", "@")
PHONE_COLUMN_KEYS = frozenset(
    {
        "telefone",
        "telefones",
        "phone",
        "telephone",
        "tel",
        "fone",
        "celular",
        "whatsapp",
        "whats_app",
    }
)
PHONE_TEXT_RE = re.compile(
    r"^\+\s*\d[\d\s()./-]*(?:\s*;\s*\+?\d[\d\s()./-]*)*$"
)
PHONE_RUN_RE = re.compile(r"\+?\d[\d\s().-]{6,}\d")
REPORT_HEADERS = [
    "tipo",
    "nome_clinica",
    "motivo",
    "registro_relacionado",
    "indice",
]


class ClinicFinderError(Exception):
    """Base error for clinic-finder scripts."""


class CsvFormatError(ClinicFinderError):
    """Raised when a CSV cannot be read or interpreted."""


class ColumnMappingError(ClinicFinderError):
    """Raised when existing columns cannot be mapped safely."""


@dataclass
class CsvFile:
    path: Path
    headers: list
    rows: list
    delimiter: str
    newline: str
    encoding: str
    has_bom: bool
    duplicate_headers: list
    ragged_rows: int = 0


@dataclass(frozen=True)
class ClinicIdentity:
    name: str
    city: str
    state: str
    country: str
    address: str
    phones: frozenset
    site: str
    source: str


@dataclass
class DedupOutcome:
    unique: list
    kept_indices: list
    exact_duplicates: list
    suspected_duplicates: list


def strip_accents(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def clean_value(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    return text.strip()


def _is_valid_phone_text(value: str) -> bool:
    text = clean_value(value)
    return (
        sum(char.isdigit() for char in text) >= 8
        and PHONE_TEXT_RE.match(text) is not None
    )


def guard_csv_value(value: Any, header: str = "") -> str:
    """Prefix formula-like CSV cells with an apostrophe (Excel text guard).

    A valid phone in a phone column is left untouched, so ``+55`` stays
    ``+55`` in the CSV. Formulas such as ``+SUM(A1)`` are still guarded.
    """
    text = clean_value(value)
    if header_key(header) in PHONE_COLUMN_KEYS and _is_valid_phone_text(text):
        return text
    if text.lstrip().startswith(FORMULA_PREFIXES):
        return "'" + text
    return text


def excel_text_value(value: Any) -> str:
    """Remove the CSV guard apostrophe before writing a real XLSX text cell."""
    text = clean_value(value)
    if text.startswith("'") and text[1:].lstrip().startswith(FORMULA_PREFIXES):
        return text[1:]
    return text


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = strip_accents(str(value)).lower().replace("&", " e ")
    text = re.sub(r"[^a-z0-9@.+]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def header_key(value: Any) -> str:
    text = strip_accents(str(value or "")).lower().strip()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return re.sub(r"_+", "_", text).strip("_")


def normalize_name(value: Any) -> str:
    tokens = normalize_text(value).split()
    while tokens and tokens[-1] in LEGAL_SUFFIXES:
        tokens.pop()
    if len(tokens) >= 2 and tokens[-2:] == ["s", "a"]:
        tokens = tokens[:-2]
    return " ".join(tokens)


def normalize_phone(value: Any) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if not digits:
        return ""
    if digits.startswith("0055"):
        digits = digits[4:]
    if digits.startswith("55") and len(digits) in (12, 13):
        digits = digits[2:]
    if digits.startswith("0") and len(digits) in (11, 12):
        digits = digits[1:]
    return digits


def extract_phones(value: Any) -> frozenset:
    if value is None:
        return frozenset()
    text = str(value)
    phones = set()
    for candidate in PHONE_RUN_RE.findall(text):
        digits = normalize_phone(candidate)
        if 8 <= len(digits) <= 15:
            phones.add(digits)
    if not phones:
        digits = normalize_phone(text)
        if 8 <= len(digits) <= 15:
            phones.add(digits)
    return frozenset(phones)


def normalize_site(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", text):
        text = "https://" + text
    parsed = urlsplit(text)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = re.sub(r"/+$", "", parsed.path or "")
    if not host:
        return ""
    return host + path


def normalize_source(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", text):
        text = "https://" + text
    parsed = urlsplit(text)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = re.sub(r"/+$", "", parsed.path or "")
    if not host:
        return ""
    query = f"?{parsed.query}" if parsed.query else ""
    return host + path + query


def normalize_address(value: Any) -> str:
    text = strip_accents(str(value or "")).lower()
    text = re.sub(r"\bcep\b[:\s]*\d{5}-?\d{3}", " ", text)
    text = re.sub(r"\b\d{5}-?\d{3}\b", " ", text)
    replacements = [
        (r"\br\.?(?=\s|$)", "rua"),
        (r"\bav\.?(?=\s|$)", "avenida"),
        (r"\bal\.?(?=\s|$)", "alameda"),
        (r"\btv\.?(?=\s|$)", "travessa"),
        (r"\bpca\.?(?=\s|$)", "praca"),
        (r"\brod\.?(?=\s|$)", "rodovia"),
        (r"\bestr\.?(?=\s|$)", "estrada"),
    ]
    for pattern, replacement in replacements:
        text = re.sub(pattern, replacement, text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def build_identity(record: dict) -> ClinicIdentity:
    phones = set(extract_phones(record.get("telefone", "")))
    phones.update(extract_phones(record.get("whatsapp", "")))
    return ClinicIdentity(
        name=normalize_name(record.get("nome_clinica", "")),
        city=normalize_text(record.get("cidade", "")),
        state=normalize_text(record.get("estado", "")),
        country=normalize_text(record.get("pais", "")),
        address=normalize_address(record.get("endereco", "")),
        phones=frozenset(phones),
        site=normalize_site(record.get("site", "")),
        source=normalize_source(record.get("url_fonte", "")),
    )


def _cities_compatible(city_a: str, city_b: str) -> bool:
    if not city_a or not city_b:
        return True
    if city_a == city_b:
        return True
    shorter, longer = sorted((city_a, city_b), key=len)
    if len(shorter) < 3:
        return False
    return re.search(r"\b" + re.escape(shorter) + r"\b", longer) is not None


def _addresses_match(
    address_a: str, address_b: str, city_a: str, city_b: str
) -> bool:
    if not _cities_compatible(city_a, city_b):
        return False
    if not address_a or not address_b:
        return False
    if address_a == address_b:
        return True
    shorter, longer = sorted((address_a, address_b), key=len)
    if len(shorter) < 12:
        return False
    pattern = r"(?<!\w)" + re.escape(shorter) + r"(?!\w)"
    return re.search(pattern, longer) is not None


def _names_similar(name_a: str, name_b: str) -> float:
    if not name_a or not name_b:
        return 0.0
    if name_a == name_b:
        return 1.0
    shorter, longer = sorted((name_a, name_b), key=len)
    if len(shorter) >= 6 and shorter in longer:
        return 0.95
    return SequenceMatcher(None, name_a, name_b).ratio()


def exact_reason(identity_a: ClinicIdentity, identity_b: ClinicIdentity) -> str:
    if not _cities_compatible(identity_a.city, identity_b.city):
        return ""
    same_name = bool(identity_a.name and identity_a.name == identity_b.name)
    same_address = _addresses_match(
        identity_a.address,
        identity_b.address,
        identity_a.city,
        identity_b.city,
    )
    same_phones = bool(identity_a.phones & identity_b.phones)
    same_site = bool(identity_a.site and identity_a.site == identity_b.site)
    same_source = bool(
        identity_a.source
        and identity_a.source == identity_b.source
    )
    address_conflict = bool(
        identity_a.address
        and identity_b.address
        and not same_address
    )

    if same_name and same_address:
        return "mesmo nome e endereço"
    if same_name and same_phones and not address_conflict and same_source:
        if not identity_a.address or not identity_b.address:
            return (
                "mesmo nome, telefone e fonte, mas endereço ausente "
                "(possível filial)"
            )
        return "mesmo nome, telefone e fonte"
    if same_site and same_address and same_name:
        return "mesmo site, nome e endereço"
    if same_site and same_name and not identity_a.address and not identity_b.address:
        return "mesmo site e nome, sem endereço"
    return ""


def suspected_reason(
    identity_a: ClinicIdentity, identity_b: ClinicIdentity
) -> str:
    if not _cities_compatible(identity_a.city, identity_b.city):
        return ""
    same_name = bool(identity_a.name and identity_a.name == identity_b.name)
    same_address = _addresses_match(
        identity_a.address,
        identity_b.address,
        identity_a.city,
        identity_b.city,
    )
    same_phones = bool(identity_a.phones & identity_b.phones)
    same_site = bool(identity_a.site and identity_a.site == identity_b.site)
    same_source = bool(
        identity_a.source
        and identity_a.source == identity_b.source
    )
    both_cities = bool(identity_a.city and identity_b.city)

    if same_name and same_phones and not same_source:
        if not identity_a.address or not identity_b.address:
            return (
                "mesmo nome e telefone, fonte diferente/ausente e "
                "endereço ausente (possível filial)"
            )
        return "mesmo nome e telefone, fonte diferente ou ausente"
    if same_name and both_cities:
        return "mesmo nome na mesma cidade (possível filial ou duplicata)"
    if same_phones and identity_a.address and identity_b.address and not same_address:
        return "mesmo telefone com endereços diferentes (possível filial)"
    if same_site and identity_a.address and identity_b.address and not same_address:
        return "mesmo site com endereços diferentes (possível filial)"
    if same_address and not same_name:
        return "mesmo endereço com nomes diferentes (possível compartilhamento)"
    if (
        both_cities
        and identity_a.city == identity_b.city
        and _names_similar(identity_a.name, identity_b.name) >= 0.90
    ):
        return "nomes semelhantes na mesma cidade"
    return ""


def _record_label(record: dict) -> str:
    return clean_value(record.get("nome_clinica", "")) or "(sem nome)"


def deduplicate_records(records: Sequence[dict]) -> DedupOutcome:
    unique = []
    kept_indices = []
    identities = []
    exact = []
    suspected = []
    for index, record in enumerate(records):
        identity = build_identity(record)
        duplicate = None
        for kept_index, kept_identity in enumerate(identities):
            reason = exact_reason(identity, kept_identity)
            if reason:
                duplicate = (kept_index, reason)
                break
        if duplicate:
            kept_index, reason = duplicate
            exact.append(
                {
                    "index": index,
                    "duplicate_of": kept_index,
                    "motivo": reason,
                    "nome_clinica": _record_label(record),
                    "nome_relacionado": _record_label(unique[kept_index]),
                }
            )
            continue
        for kept_index, kept_identity in enumerate(identities):
            reason = suspected_reason(identity, kept_identity)
            if reason:
                suspected.append(
                    {
                        "index": index,
                        "similar_to": kept_index,
                        "motivo": reason,
                        "nome_clinica": _record_label(record),
                        "nome_relacionado": _record_label(unique[kept_index]),
                    }
                )
                break
        unique.append(record)
        kept_indices.append(index)
        identities.append(identity)
    return DedupOutcome(unique, kept_indices, exact, suspected)


def split_new_records(existing: Sequence[dict], new_records: Sequence[dict]) -> tuple:
    accepted = []
    source_records = list(existing)
    identities = [build_identity(record) for record in source_records]
    exact = []
    suspected = []
    existing_count = len(source_records)

    for index, record in enumerate(new_records):
        identity = build_identity(record)
        duplicate = None
        for source_index, source_identity in enumerate(identities):
            reason = exact_reason(identity, source_identity)
            if reason:
                duplicate = (source_index, reason)
                break
        if duplicate:
            source_index, reason = duplicate
            exact.append(
                {
                    "index": index,
                    "duplicate_of": source_index,
                    "origem": "existente"
                    if source_index < existing_count
                    else "novo",
                    "motivo": reason,
                    "nome_clinica": _record_label(record),
                    "nome_relacionado": _record_label(
                        source_records[source_index]
                    ),
                }
            )
            continue
        for source_index, source_identity in enumerate(identities):
            reason = suspected_reason(identity, source_identity)
            if reason:
                suspected.append(
                    {
                        "index": index,
                        "similar_to": source_index,
                        "origem": "existente"
                        if source_index < existing_count
                        else "novo",
                        "motivo": reason,
                        "nome_clinica": _record_label(record),
                        "nome_relacionado": _record_label(
                            source_records[source_index]
                        ),
                    }
                )
                break
        accepted.append(record)
        source_records.append(record)
        identities.append(identity)

    return accepted, exact, suspected


def _decode_bytes(raw: bytes) -> tuple:
    if raw.startswith(UTF8_BOM):
        return raw.decode("utf-8-sig"), "utf-8-sig", True
    try:
        return raw.decode("utf-8"), "utf-8", False
    except UnicodeDecodeError:
        try:
            return raw.decode("cp1252"), "cp1252", False
        except UnicodeDecodeError:
            return raw.decode("latin-1"), "latin-1", False


def _detect_delimiter(text: str) -> str:
    sample = text[:16384]
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        first_line = sample.splitlines()[0] if sample.splitlines() else ""
        counts = {delimiter: first_line.count(delimiter) for delimiter in ",;\t|"}
        best = max(counts, key=counts.get)
        return best if counts[best] > 0 else ","


def read_csv_file(path: Path) -> CsvFile:
    path = Path(path)
    if not path.exists():
        raise ClinicFinderError(f"Arquivo não encontrado: {path}")
    raw = path.read_bytes()
    if not raw.strip():
        raise CsvFormatError(f"CSV vazio: {path}")
    text, encoding, has_bom = _decode_bytes(raw)
    delimiter = _detect_delimiter(text)
    window = text[:4096]
    if "\r\n" in window:
        newline = "\r\n"
    elif "\n" in window:
        newline = "\n"
    else:
        newline = "\r\n"
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows = [row for row in reader]
    while rows and not any(clean_value(cell) for cell in rows[-1]):
        rows.pop()
    if not rows:
        raise CsvFormatError(f"CSV sem cabeçalho: {path}")
    headers = [clean_value(header) for header in rows[0]]
    if not any(headers):
        raise CsvFormatError(f"Cabeçalho vazio: {path}")
    seen = set()
    duplicate_headers = []
    for header in headers:
        key = header_key(header)
        if key and key in seen:
            duplicate_headers.append(header)
        seen.add(key)

    data_rows = []
    ragged_rows = 0
    header_count = len(headers)
    for line_number, row in enumerate(rows[1:], start=2):
        if len(row) > header_count:
            while len(row) > header_count and not clean_value(row[-1]):
                row.pop()
        if len(row) > header_count:
            raise CsvFormatError(
                f"Linha {line_number} tem {len(row)} colunas, mas o "
                f"cabeçalho tem {header_count}. Remova as células extras "
                "ou ajuste o cabeçalho antes de continuar."
            )
        if len(row) < header_count:
            row = row + [""] * (header_count - len(row))
            ragged_rows += 1
        data_rows.append(row)

    return CsvFile(
        path=path,
        headers=headers,
        rows=data_rows,
        delimiter=delimiter,
        newline=newline,
        encoding=encoding,
        has_bom=has_bom,
        duplicate_headers=duplicate_headers,
        ragged_rows=ragged_rows,
    )


def write_csv_file(
    path: Path,
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    delimiter: str = ",",
    newline: str = "\r\n",
    bom: bool = True,
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoding = "utf-8-sig" if bom else "utf-8"
    header_list = list(headers)
    width = len(header_list)
    with path.open("w", encoding=encoding, newline="") as handle:
        writer = csv.writer(
            handle,
            delimiter=delimiter,
            lineterminator=newline,
            quoting=csv.QUOTE_MINIMAL,
        )
        writer.writerow(header_list)
        for row in rows:
            raw_values = list(row)[:width]
            values = [
                guard_csv_value(
                    value,
                    header_list[index] if index < len(header_list) else "",
                )
                for index, value in enumerate(raw_values)
            ]
            values += [""] * (width - len(values))
            writer.writerow(values)


def _heuristic_field(key: str) -> str:
    if key.startswith(
        (
            "whatsapp_confirmado",
            "whatsapp_verificado",
            "whatsapp_status",
            "status_whatsapp",
            "confirmacao_whatsapp",
            "whatsapp_confirmed",
        )
    ):
        return "whatsapp_confirmado"
    if key.startswith(("whatsapp_evidencia", "evidencia_whatsapp")):
        return "whatsapp_evidencia"
    if key.startswith("whats"):
        return "whatsapp"
    if key.startswith(("telefone", "fone", "phone", "tel")):
        return "telefone"
    if key.startswith(("email", "e_mail", "correo")):
        return "email"
    if key.startswith(("site", "website", "homepage")):
        return "site"
    if key.startswith(("endereco", "address", "logradouro")):
        return "endereco"
    if key.startswith(("bairro", "neighborhood", "district")):
        return "bairro"
    if key.startswith(("cidade", "city", "municipio")):
        return "cidade"
    if key in {"uf", "estado", "state", "provincia"}:
        return "estado"
    if key.startswith(("pais", "country")):
        return "pais"
    if key.startswith(("especialidade", "specialt")):
        return "especialidade"
    if key.startswith(("instagram", "insta")):
        return "instagram"
    if key.startswith(("linkedin", "linked_in")):
        return "linkedin"
    if key.startswith(("tipo", "categoria", "category", "type")):
        return "tipo"
    if key.startswith(("status_ativo", "ativo", "situacao", "active")):
        return "status_ativo"
    if key.startswith(("verificado_em", "verificado", "data_verificacao")):
        return "verificado_em"
    if key.startswith(("observacao", "observacoes", "nota", "notes")):
        return "observacao"
    if key.startswith(("fonte", "source", "url_fonte", "origem", "url_origem")):
        return "url_fonte"
    if key.startswith(("clinica", "clinic", "nome", "name")):
        return "nome_clinica"
    return ""


def map_headers(
    headers: Sequence[str], overrides: dict = None
) -> tuple:
    headers = [str(header) for header in headers]
    normalized_to_index = {}
    for index, header in enumerate(headers):
        key = header_key(header)
        if key and key not in normalized_to_index:
            normalized_to_index[key] = index

    mapping = {}
    used = set()

    for field, source_header in (overrides or {}).items():
        if field not in STANDARD_COLUMNS:
            raise ColumnMappingError(f"Campo padrão desconhecido: {field}")
        matches = [
            index
            for index, header in enumerate(headers)
            if header == source_header
            or (header_key(header) == header_key(source_header) and header_key(header))
        ]
        if not matches:
            raise ColumnMappingError(
                f"Coluna '{source_header}' não encontrada no CSV existente."
            )
        target_index = matches[0]
        if target_index in used:
            raise ColumnMappingError(
                f"A coluna '{headers[target_index]}' já foi mapeada "
                "para outro campo."
            )
        mapping[field] = headers[target_index]
        used.add(target_index)

    for field in STANDARD_COLUMNS:
        if field in mapping:
            continue
        for alias in FIELD_ALIASES[field]:
            index = normalized_to_index.get(header_key(alias))
            if index is not None and index not in used:
                mapping[field] = headers[index]
                used.add(index)
                break

    for index, header in enumerate(headers):
        if index in used:
            continue
        target = _heuristic_field(header_key(header))
        if target and target not in mapping:
            mapping[target] = header
            used.add(index)

    unmapped = [
        header for index, header in enumerate(headers) if index not in used
    ]
    return mapping, unmapped


def record_from_row(headers: Sequence[str], row: Sequence[Any], mapping: dict) -> dict:
    header_to_field = {header: field for field, header in mapping.items()}
    record = {field: "" for field in STANDARD_COLUMNS}
    for index, header in enumerate(headers):
        field = header_to_field.get(header)
        if not field:
            continue
        if index < len(row) and not record[field]:
            record[field] = clean_value(row[index])
    if not record["tipo"]:
        record["tipo"] = "nao_verificado"
    if not record["status_ativo"]:
        record["status_ativo"] = "nao_verificado"
    return record


def map_record_to_standard(record: dict) -> dict:
    keys = [str(key) for key in record]
    mapping, _ = map_headers(keys)
    key_to_field = {key: field for field, key in mapping.items()}
    standard = {field: "" for field in STANDARD_COLUMNS}
    for key, value in record.items():
        field = key_to_field.get(str(key))
        if field and not standard[field]:
            standard[field] = clean_value(value)
    if not standard["tipo"]:
        standard["tipo"] = "nao_verificado"
    if not standard["status_ativo"]:
        standard["status_ativo"] = "nao_verificado"
    return standard


def write_duplicate_report(
    path: Path,
    exact_duplicates: Sequence[dict],
    suspected_duplicates: Sequence[dict],
    invalid_sources: Sequence[dict] = (),
) -> None:
    rows = []
    for item in exact_duplicates:
        rows.append(
            [
                "exato",
                item.get("nome_clinica", ""),
                item.get("motivo", ""),
                item.get("nome_relacionado", ""),
                item.get("index", ""),
            ]
        )
    for item in suspected_duplicates:
        rows.append(
            [
                "suspeito",
                item.get("nome_clinica", ""),
                item.get("motivo", ""),
                item.get("nome_relacionado", ""),
                item.get("index", ""),
            ]
        )
    for item in invalid_sources:
        record = item.get("record", {})
        rows.append(
            [
                "fonte_invalida",
                record.get("nome_clinica", ""),
                item.get("motivo", ""),
                record.get("url_fonte", ""),
                item.get("index", ""),
            ]
        )
    write_csv_file(path, REPORT_HEADERS, rows)


def backup_file(path: Path) -> Path:
    path = Path(path)
    backup = path.with_name(path.name + ".bak")
    if backup.exists():
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        backup = path.with_name(f"{path.name}.{stamp}.bak")
    shutil.copy2(path, backup)
    return backup


def prepare_report_path(
    report_path,
    protected_paths,
    *,
    force: bool = False,
    backup: bool = True,
) -> tuple:
    """Validate a report path before writing the main output.

    The report may not be the input or the output, and an existing report
    requires ``--force`` and gets a ``.bak`` copy.
    """
    if not report_path:
        return None, None
    report = Path(report_path)
    if report.is_dir():
        raise ClinicFinderError(f"O relatório não pode ser um diretório: {report}")
    resolved = report.resolve()
    protected = {
        Path(path).resolve()
        for path in protected_paths
        if path
    }
    if resolved in protected:
        raise ClinicFinderError(
            "O relatório não pode ter o mesmo caminho da entrada ou da saída."
        )
    report_backup = None
    if report.exists():
        if not force:
            raise ClinicFinderError(
                f"O arquivo de relatório já existe: {report}. "
                "Use --force após autorização explícita."
            )
        if backup:
            report_backup = backup_file(report)
    return report, report_backup


def resolve_output(
    input_path: Path, explicit_output: str = None, suffix: str = "_deduplicado"
) -> Path:
    if explicit_output:
        return Path(explicit_output)
    return input_path.with_name(input_path.stem + suffix + input_path.suffix)


def sample_items(items: Sequence[dict], limit: int = 50) -> list:
    return list(items[:limit])


def output_headers(full: bool = False) -> list:
    """Headers for the visible sheet, or the master schema when full=True."""
    return list(MASTER_COLUMNS if full else VISIBLE_COLUMNS)


def build_output_row(record: dict, headers: Sequence[str]) -> list:
    """Map internal record fields to the final CSV headers."""
    return [
        clean_value(record.get(OUTPUT_FIELD_MAP.get(header, header), ""))
        for header in headers
    ]


def deduplicate_csv_file(
    input_path,
    *,
    output_path=None,
    force: bool = False,
    dry_run: bool = False,
    report_path=None,
) -> dict:
    input_path = Path(input_path)
    csv_file = read_csv_file(input_path)
    mapping, unmapped = map_headers(csv_file.headers)
    if not mapping:
        raise ColumnMappingError(
            "Nenhuma coluna do CSV foi reconhecida. Use "
            "'process_csv.py inspect' e confirme o mapeamento com o usuário."
        )

    standard_records = [
        record_from_row(csv_file.headers, row, mapping) for row in csv_file.rows
    ]
    outcome = deduplicate_records(standard_records)
    output_path = resolve_output(input_path, str(output_path) if output_path else None)
    report_path, report_backup = prepare_report_path(
        report_path,
        [input_path, output_path],
        force=force,
        backup=not dry_run,
    )
    overwriting_original = output_path.resolve() == input_path.resolve()
    output_exists = output_path.exists()
    warnings = []
    if output_exists and not force:
        if overwriting_original:
            message = (
                "Recusando sobrescrever o arquivo original. Informe outro "
                "--output ou use --force após autorização explícita do usuário."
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
        kept_rows = [csv_file.rows[index] for index in outcome.kept_indices]
        write_csv_file(
            output_path,
            csv_file.headers,
            kept_rows,
            delimiter=csv_file.delimiter,
            newline=csv_file.newline,
            bom=True,
        )
        if report_path:
            write_duplicate_report(
                report_path,
                outcome.exact_duplicates,
                outcome.suspected_duplicates,
            )

    return {
        "ok": True,
        "mode": "deduplicate",
        "input": str(input_path),
        "output": str(output_path),
        "total_records": len(standard_records),
        "unique_records": len(outcome.unique),
        "exact_duplicates_removed": len(outcome.exact_duplicates),
        "suspected_duplicates_kept": len(outcome.suspected_duplicates),
        "delimiter": csv_file.delimiter,
        "encoding": csv_file.encoding,
        "has_bom": csv_file.has_bom,
        "columns_mapped": mapping,
        "columns_unmapped": unmapped,
        "duplicate_headers": csv_file.duplicate_headers,
        "ragged_rows": csv_file.ragged_rows,
        "exact_duplicates": sample_items(outcome.exact_duplicates),
        "suspected_duplicates": sample_items(outcome.suspected_duplicates),
        "warnings": warnings,
        "backup": str(backup) if backup else None,
        "report_backup": str(report_backup) if report_backup else None,
        "dry_run": dry_run,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Deduplicate a clinic CSV while preserving all original columns."
    )
    parser.add_argument("--input", required=True, help="CSV de entrada")
    parser.add_argument("--output", help="CSV de saída")
    parser.add_argument("--report", help="CSV opcional com duplicatas suspeitas/exatas")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever o arquivo original (cria backup .bak)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Não grava arquivos")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        summary = deduplicate_csv_file(
            args.input,
            output_path=args.output,
            force=args.force,
            dry_run=args.dry_run,
            report_path=args.report,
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
