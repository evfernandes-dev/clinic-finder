#!/usr/bin/env python3
"""Location parsing and geographic classification for clinic records.

SKILL.md promises that confirmed results go to the main CSV, results from
outside the requested area go to ``*_fora_da_regiao.csv`` and records that
cannot be verified go to ``*_nao_verificados.csv``.  This module implements
that promise: it turns a requested location into a comparable form and
classifies every record as ``confirmado``, ``fora_da_regiao`` or
``nao_verificado``.

The classification only uses fields published by the source (``cidade``,
``estado``, ``pais``, ``bairro`` and ``endereco``).  It never guesses a
location from a clinic name or from the search query.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from deduplicate import clean_value, normalize_text

CONFIRMED = "confirmado"
OUTSIDE = "fora_da_regiao"
UNVERIFIED = "nao_verificado"

BR_STATES = {
    "AC": "Acre",
    "AL": "Alagoas",
    "AP": "Amapá",
    "AM": "Amazonas",
    "BA": "Bahia",
    "CE": "Ceará",
    "DF": "Distrito Federal",
    "ES": "Espírito Santo",
    "GO": "Goiás",
    "MA": "Maranhão",
    "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais",
    "PA": "Pará",
    "PB": "Paraíba",
    "PR": "Paraná",
    "PE": "Pernambuco",
    "PI": "Piauí",
    "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul",
    "RO": "Rondônia",
    "RR": "Roraima",
    "SC": "Santa Catarina",
    "SP": "São Paulo",
    "SE": "Sergipe",
    "TO": "Tocantins",
}

US_STATES = {
    "AL": "Alabama",
    "AK": "Alaska",
    "AZ": "Arizona",
    "AR": "Arkansas",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DE": "Delaware",
    "DC": "District of Columbia",
    "FL": "Florida",
    "GA": "Georgia",
    "HI": "Hawaii",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "IA": "Iowa",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "ME": "Maine",
    "MD": "Maryland",
    "MA": "Massachusetts",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MS": "Mississippi",
    "MO": "Missouri",
    "MT": "Montana",
    "NE": "Nebraska",
    "NV": "Nevada",
    "NH": "New Hampshire",
    "NJ": "New Jersey",
    "NM": "New Mexico",
    "NY": "New York",
    "NC": "North Carolina",
    "ND": "North Dakota",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "RI": "Rhode Island",
    "SC": "South Carolina",
    "SD": "South Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VT": "Vermont",
    "VA": "Virginia",
    "WA": "Washington",
    "WV": "West Virginia",
    "WI": "Wisconsin",
    "WY": "Wyoming",
}

COUNTRY_ALIASES = {
    "br": "br",
    "bra": "br",
    "brasil": "br",
    "brazil": "br",
    "pt": "pt",
    "prt": "pt",
    "portugal": "pt",
    "us": "us",
    "usa": "us",
    "eua": "us",
    "united_states": "us",
    "united_states_of_america": "us",
    "estados_unidos": "us",
    "estados_unidos_da_america": "us",
    "ca": "ca",
    "canada": "ca",
    "es": "es",
    "esp": "es",
    "espana": "es",
    "espanha": "es",
    "spain": "es",
    "ar": "ar",
    "arg": "ar",
    "argentina": "ar",
    "mx": "mx",
    "mex": "mx",
    "mexico": "mx",
    "cl": "cl",
    "chl": "cl",
    "chile": "cl",
    "co": "co",
    "col": "co",
    "colombia": "co",
    "uy": "uy",
    "ury": "uy",
    "uruguai": "uy",
    "uruguay": "uy",
    "py": "py",
    "pry": "py",
    "paraguai": "py",
    "paraguay": "py",
    "pe": "pe",
    "per": "pe",
    "peru": "pe",
    "it": "it",
    "ita": "it",
    "italia": "it",
    "italy": "it",
    "uk": "uk",
    "gbr": "uk",
    "reino_unido": "uk",
    "united_kingdom": "uk",
    "ao": "ao",
    "ago": "ao",
    "angola": "ao",
    "mz": "mz",
    "moz": "mz",
    "mocambique": "mz",
}


def _compact(value) -> str:
    """Lowercase, ASCII-only key used to compare headers and locations."""
    text = normalize_text(value)
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


def _build_state_index(states: dict, prefix: str) -> dict:
    index = {}
    for abbreviation, name in states.items():
        canonical = f"{prefix}:{abbreviation}"
        index[_compact(abbreviation)] = canonical
        index[_compact(name)] = canonical
    return index


BR_STATE_INDEX = _build_state_index(BR_STATES, "br")
US_STATE_INDEX = _build_state_index(US_STATES, "us")
COUNTRY_CODES = set(COUNTRY_ALIASES.values())


def canonical_country(value) -> str:
    key = _compact(value)
    if not key:
        return ""
    return COUNTRY_ALIASES.get(key, key)


def _state_index_order(country_key: str) -> list:
    if country_key == "us":
        return [US_STATE_INDEX, BR_STATE_INDEX]
    return [BR_STATE_INDEX, US_STATE_INDEX]


def resolve_state(value, country_key: str = "") -> str:
    """Return a canonical ``br:PE`` style key, ``raw:<text>`` or ``""``."""
    key = _compact(value)
    if not key:
        return ""
    for index in _state_index_order(country_key):
        canonical = index.get(key)
        if canonical:
            return canonical
    return "raw:" + normalize_text(value)


def is_known_state(value, country_key: str = "") -> bool:
    return resolve_state(value, country_key).startswith(("br:", "us:"))


def country_from_state(state_key: str) -> str:
    if state_key.startswith("br:"):
        return "br"
    if state_key.startswith("us:"):
        return "us"
    return ""


def address_segments(address) -> list:
    """Split an address on the separators used by public listings."""
    text = clean_value(address)
    if not text:
        return []
    parts = re.split(r"[,;/\|\n]|\s[-–—]\s", text)
    segments = []
    for part in parts:
        key = normalize_text(part)
        if key:
            segments.append(key)
    return segments


def _phrase_in(haystack, needle) -> bool:
    hay = normalize_text(haystack)
    nee = normalize_text(needle)
    if not hay or not nee:
        return False
    pattern = r"(?:^|\s)" + re.escape(nee) + r"(?:$|\s)"
    return re.search(pattern, hay) is not None


def _segments_contain(segments: list, value) -> bool:
    key = normalize_text(value)
    if not key:
        return False
    for segment in segments:
        if segment == key:
            return True
        if _phrase_in(segment, key):
            return True
    return False


def _state_from_address(address, country_key: str = "") -> str:
    segments = address_segments(address)
    if not segments:
        return ""
    for segment in reversed(segments[-3:]):
        key = _compact(segment)
        for index in _state_index_order(country_key):
            canonical = index.get(key)
            if canonical:
                return canonical
    return ""


@dataclass(frozen=True)
class LocationSpec:
    """Location requested by the user.

    Only ``city``, ``state``, ``country`` and ``neighborhood`` are used, and
    any of them may be empty when the user did not provide that level.
    """

    neighborhood: str = ""
    city: str = ""
    state: str = ""
    country: str = ""

    @property
    def has_target(self) -> bool:
        return any(
            (self.neighborhood, self.city, self.state, self.country)
        )

    @property
    def country_key(self) -> str:
        return canonical_country(self.country)

    def as_dict(self) -> dict:
        return {
            "bairro": self.neighborhood,
            "cidade": self.city,
            "estado": self.state,
            "pais": self.country,
        }

    def describe(self) -> str:
        parts = [
            self.neighborhood,
            self.city,
            self.state,
            self.country,
        ]
        return ", ".join(part for part in parts if part)


def _first_part(value) -> str:
    text = clean_value(value)
    if not text:
        return ""
    return text.split(",")[0].strip()


def parse_location(text) -> LocationSpec:
    """Parse ``"Boa Viagem, Recife, PE, Brasil"`` and similar inputs.

    - the rightmost part is used only when it is a known country or state;
    - the remaining one part is the city, two parts are neighborhood + city;
    - explicit flags always override this parser.
    """
    parts = [part.strip() for part in re.split(r",", clean_value(text))]
    parts = [part for part in parts if part]
    if not parts:
        return LocationSpec()

    country = ""
    last = parts[-1]
    # A two-letter code that is also a known state (PE, CA, NY) is treated
    # as a state, not as a country code.
    if not is_known_state(last) and canonical_country(last) in COUNTRY_CODES:
        country = parts.pop()

    state = ""
    if parts and is_known_state(parts[-1], canonical_country(country)):
        state = parts.pop()

    if not parts:
        return LocationSpec(state=state, country=country)
    if len(parts) == 1:
        return LocationSpec(
            city=_first_part(parts[0]), state=state, country=country
        )
    if len(parts) == 2:
        return LocationSpec(
            neighborhood=_first_part(parts[0]),
            city=_first_part(parts[1]),
            state=state,
            country=country,
        )
    return LocationSpec(
        neighborhood=_first_part(", ".join(parts[:-1])),
        city=_first_part(parts[-1]),
        state=state,
        country=country,
    )


def _city_match(record: dict, spec: LocationSpec) -> tuple:
    requested = _first_part(spec.city)
    if not requested:
        return None, ""
    record_city = clean_value(record.get("cidade"))
    if record_city:
        requested_key = normalize_text(requested)
        record_key = normalize_text(record_city)
        if requested_key == record_key:
            return True, "campo cidade"
        if len(requested_key) >= 3 and _phrase_in(record_key, requested_key):
            return True, "campo cidade"
        if len(record_key) >= 3 and _phrase_in(requested_key, record_key):
            return True, "campo cidade"
        return False, "campo cidade"
    segments = address_segments(record.get("endereco"))
    if _segments_contain(segments, requested):
        return True, "endereço"
    return None, ""


def _neighborhood_match(record: dict, spec: LocationSpec) -> tuple:
    requested = _first_part(spec.neighborhood)
    if not requested:
        return None, ""
    record_neighborhood = clean_value(record.get("bairro"))
    if record_neighborhood:
        requested_key = normalize_text(requested)
        record_key = normalize_text(record_neighborhood)
        if requested_key == record_key:
            return True, "campo bairro"
        if len(requested_key) >= 3 and _phrase_in(record_key, requested_key):
            return True, "campo bairro"
        if len(record_key) >= 3 and _phrase_in(requested_key, record_key):
            return True, "campo bairro"
        return False, "campo bairro"
    segments = address_segments(record.get("endereco"))
    if _segments_contain(segments, requested):
        return True, "endereço"
    return None, ""


def _state_match(record: dict, spec: LocationSpec) -> tuple:
    if not spec.state:
        return None, ""
    preferred = spec.country_key
    requested = resolve_state(spec.state, preferred)
    record_state = clean_value(record.get("estado"))
    if record_state:
        return resolve_state(record_state, preferred) == requested, "campo estado"
    inferred = _state_from_address(record.get("endereco"), preferred)
    if inferred:
        return inferred == requested, "endereço"
    return None, ""


def _country_match(record: dict, spec: LocationSpec) -> tuple:
    if not spec.country:
        return None, ""
    requested = spec.country_key
    record_country = canonical_country(record.get("pais"))
    if record_country:
        return requested == record_country, "campo país"
    state_key = resolve_state(record.get("estado"), requested)
    if not state_key:
        state_key = _state_from_address(record.get("endereco"), requested)
    inferred = country_from_state(state_key)
    if inferred:
        return requested == inferred, "estado"
    return None, ""


def _confirmed_reason(sources: list) -> str:
    unique = []
    for source in sources:
        if source and source not in unique:
            unique.append(source)
    if unique:
        return "localização confirmada (" + ", ".join(unique) + ")"
    return "localização confirmada"


def _outside_reason(field_key: str, field_label: str, record: dict) -> str:
    value = clean_value(record.get(field_key, ""))
    if value:
        return f"{field_label} divergente: {value}"
    return f"{field_label} divergente"


def classify_record(record: dict, spec: LocationSpec) -> tuple:
    """Return ``(bucket, reason)`` for one record.

    ``bucket`` is one of ``CONFIRMED``, ``OUTSIDE`` or ``UNVERIFIED``.
    """
    country_status, country_source = _country_match(record, spec)
    state_status, state_source = _state_match(record, spec)
    city_status, city_source = _city_match(record, spec)
    neighborhood_status, neighborhood_source = _neighborhood_match(record, spec)

    if country_status is False:
        return OUTSIDE, _outside_reason("pais", "país", record)
    if spec.state and state_status is False:
        return OUTSIDE, _outside_reason("estado", "estado", record)

    if spec.city:
        if city_status is False:
            return OUTSIDE, _outside_reason("cidade", "cidade", record)
        if city_status is None:
            return UNVERIFIED, "cidade não informada nos campos públicos"
        if spec.neighborhood:
            if neighborhood_status is True:
                return CONFIRMED, _confirmed_reason(
                    [city_source, neighborhood_source]
                )
            if neighborhood_status is False:
                return OUTSIDE, _outside_reason("bairro", "bairro", record)
            return UNVERIFIED, "bairro não informado; cidade confere"
        return CONFIRMED, _confirmed_reason([city_source])

    if spec.neighborhood:
        if neighborhood_status is True:
            return CONFIRMED, _confirmed_reason([neighborhood_source])
        if neighborhood_status is False:
            return OUTSIDE, _outside_reason("bairro", "bairro", record)
        return UNVERIFIED, "bairro não informado nos campos públicos"

    if spec.state:
        if state_status is True:
            return CONFIRMED, _confirmed_reason([state_source])
        if state_status is False:
            return OUTSIDE, _outside_reason("estado", "estado", record)
        return UNVERIFIED, "estado não informado nos campos públicos"

    if country_status is True:
        return CONFIRMED, _confirmed_reason([country_source])
    if country_status is False:
        return OUTSIDE, _outside_reason("pais", "país", record)
    return UNVERIFIED, "país não informado nos campos públicos"


@dataclass(frozen=True)
class Classification:
    bucket: str
    reason: str
    record: dict = field(compare=False)


@dataclass
class FilterOutcome:
    confirmed: list
    outside: list
    unverified: list
    details: list

    def count(self, bucket: str) -> int:
        return sum(1 for item in self.details if item.bucket == bucket)


def split_records(records, spec: LocationSpec) -> FilterOutcome:
    """Classify every record without dropping or mutating any of them."""
    outcome = FilterOutcome([], [], [], [])
    for record in records:
        bucket, reason = classify_record(record, spec)
        outcome.details.append(Classification(bucket, reason, record))
        if bucket == CONFIRMED:
            outcome.confirmed.append(record)
        elif bucket == OUTSIDE:
            outcome.outside.append(record)
        else:
            outcome.unverified.append(record)
    return outcome


def slugify(value) -> str:
    return _compact(value)


def default_prefix(spec: LocationSpec) -> str:
    """File prefix that makes the three output files self-describing."""
    label = spec.neighborhood or spec.city or spec.state or spec.country
    slug = slugify(label)
    return "clinicas_" + slug if slug else "clinicas"
