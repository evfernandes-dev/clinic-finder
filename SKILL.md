---
name: clinic-finder
description: Find clinics, medical offices and dental practices in a location the user names and export verified public business data to an Excel-ready CSV. Use when the user asks to find clinics in a city, neighborhood, state or country ("encontre clínicas em Recife", "buscar dentistas em Boa Viagem", "lista de consultórios em Lisboa"), create a clinic list CSV, or add new clinics to an existing clinic CSV, including geographic filtering, deduplication and validation.
license: MIT
compatibility: Claude Code, OpenCode and other Agent Skills clients. Requires Python 3.9+ and at least one research tool (web search, web fetch, browser MCP or Playwright).
metadata:
  version: 1.2.3
  author: evfernandes-dev
---

# Clinic Finder

Find public information about clinics in the location the user names, then
produce a clean CSV. The location is never hardcoded: if the user did not state
one, ask before searching. Reply in the user's language.

This skill only handles **public business data**. It does not collect patient
data, reviews, personal names, appointments or health information.

## Non-negotiables

- Public business information only. No patient data, no reviews, no personal
  names.
- Never invent a name, address, phone, WhatsApp, email, specialty or source URL.
  Empty is a valid answer.
- Never log in, submit forms, call, message, or bypass CAPTCHA, paywalls or
  anti-bot protection.
- Never overwrite a CSV without explicit authorization.
- Every exported row keeps the URL of the public page it came from in
  `fonte` (internal field: `url_fonte`).
- `whatsapp_confirmado` only says `sim` when the public page explicitly labels
  the number as WhatsApp or links to `wa.me`/`api.whatsapp.com`. That is source
  confirmation, not an account-ownership check. Never log in to WhatsApp, send
  messages or call a third-party verification API to prove it.
- Do not install packages, browsers or MCP servers without authorization.

## Workflow

### 1. Confirm the request

Extract:

- Location: neighborhood, city, state/region, country.
- Optional existing CSV path.
- Optional specialty, quantity limit or extra fields.
- Output language of the conversation.

If the location is missing or ambiguous ("aqui", "perto", "centro"), ask once
and do not search yet. If the user says "clínicas em Pernambuco", the state is
the location; do not narrow it to the capital without saying so.

### 2. Detect available tools (every run)

Check what the current agent actually provides:

- Built-in web search and web fetch.
- Browser MCP tools (for example Playwright MCP: navigate, snapshot, click).
- Local Playwright via terminal, only if already installed and authorized.
- Public directories and official clinic sites reachable through those tools.

Never claim a tool you do not have. If no research tool is available, stop and
tell the user what to enable. Tool configuration is per agent: MCP configured
in Claude Code is not available in OpenCode and vice versa. Detect on each run
instead of asking the user to reconfigure what already works.

Google Maps, Doctoralia and similar sites are optional sources. Use them only
when a public page is reachable with an available tool. If a source blocks
access, skip it and continue; do not try to work around the block.

### 3. Research

Follow `references/research-playbook.md` for query patterns, source hierarchy,
country-specific registries and red flags. In short:

1. Run several searches with different wording, for example
   `clínica {local}`, `consultório médico {local}`,
   `clínica odontológica {local}`, `{especialidade} {local}`,
   `"endereço" clínica {local}`.
2. Open the actual page; never trust only the search snippet.
3. Confirm the establishment is in the requested location using its published
   address, city, state and country.
4. Copy only fields visible on public pages. Leave the rest empty.
5. Keep the exact page URL in `url_fonte` (exported as `fonte`), not a search
   URL or home page.

Aim for breadth first, then verification. Ten verified clinics are worth more
than fifty unverified names.

### 4. Write the records file

Create `clinic-finder-tmp/records.json` as a JSON array of objects with exactly
these fields, using `""` when the value is unknown:

`nome_clinica, especialidade, endereco, bairro, cidade, estado, pais,`
`telefone, whatsapp, whatsapp_confirmado, email, site, url_fonte, instagram,`
`linkedin`

The JSON uses the internal names above. The final CSV uses the compact model
`clinica, telefone, whatsapp_confirmado, email, fonte, instagram, linkedin,`
`endereco`; `clinica` and `fonte` are the exported names of `nome_clinica` and
`url_fonte`. Address is kept in the compact model so filiais and repeated merges
stay distinguishable.

Rules:

- One object per establishment.
- Branches with different addresses are separate records.
- `whatsapp` only when the page labels the number as WhatsApp.
- `whatsapp_confirmado` values:
  - `sim`: the page says "WhatsApp" or links to `wa.me`/`api.whatsapp.com`
    for that number.
  - `nao`: the page presents the number as a phone only or explicitly says it
    is not WhatsApp.
  - `nao_verificado`: there is a phone number but no WhatsApp evidence.
  - Empty: there is no phone number.
- `site` is the clinic's own site, not the directory page.
- `url_fonte` is the page you read for that record.
- `instagram` and `linkedin` are the public profile URLs, not search pages.
- Do not add patient data or free-form notes.

If the user asked for a specialty, include a clinic only when the specialty is
published. If it is probably a match but not published, leave `especialidade`
empty and mention it in the summary; do not guess.

### 5. Split by location (required)

```bash
python "<skill_dir>/scripts/process_csv.py" filter \
  --input clinic-finder-tmp/records.json \
  --location "Boa Viagem, Recife, PE, Brasil" \
  --output-dir . \
  --report clinic-finder-tmp/classificacao.csv
```

`--location` accepts comma-separated levels, right to left: city; city, state;
city, state, country; neighborhood, city, state, country. Explicit flags
`--city`, `--state`, `--country` and `--neighborhood` override the parser and
are safer for unusual formats.

The command writes only the non-empty sets:

- `clinicas_<local>_confirmados.csv` - records confirmed in the requested area.
- `clinicas_<local>_fora_da_regiao.csv` - same city/country but another
  neighborhood or city.
- `clinicas_<local>_nao_verificados.csv` - the location cannot be confirmed
  from public fields.

The filtered CSVs use the compact model
(`clinica, telefone, whatsapp_confirmado, email, fonte, instagram, linkedin,`
`endereco`). Add `--full` to keep all internal columns for debugging or location
review.

Use `--prefix` to control the base name, `--dry-run` to preview and `--force`
only when the user authorized overwriting. With `--force`, existing filtered
CSV files get a `.bak` copy before being rewritten. The script never guesses a
location from the clinic name. Unknown location never goes into the confirmed
file. An empty input is an error: no CSV is created.

### 6. Validate before exporting

```bash
python "<skill_dir>/scripts/process_csv.py" validate \
  --input clinicas_boa_viagem_confirmados.csv \
  --report clinic-finder-tmp/problemas.csv
```

Exit code `0` means no errors; `3` means errors (or warnings with `--strict`).
A record without `url_fonte` is an error. Fix what the sources allow. Never
invent a value to silence a warning. Report the remaining warnings by category
instead of hiding them. An empty input is invalid.

### 7. Export

**New CSV.** Either keep the confirmed file or give it the name the user asked
for:

```bash
python "<skill_dir>/scripts/process_csv.py" create \
  --input clinicas_boa_viagem_confirmados.csv \
  --output "clinicas_recife.csv"
```

The `create` command writes the compact model
`clinica, telefone, whatsapp_confirmado, email, fonte, instagram, linkedin,`
`endereco`. Add `--full` only when the user explicitly wants the internal
columns (specialty, city, state, country, site, WhatsApp). The `merge` command
preserves whatever columns the existing CSV already has.

**Existing CSV.** Inspect first, then merge only new records:

```bash
python "<skill_dir>/scripts/process_csv.py" inspect --input "clinicas.csv"
python "<skill_dir>/scripts/process_csv.py" merge \
  --input clinicas_boa_viagem_confirmados.csv \
  --into "clinicas.csv"
```

The merge writes `<arquivo>_atualizado.csv`, preserves the existing delimiter,
header, column order and old rows, and leaves the original untouched. If
mapping fails, show the headers to the user and ask how to map them, then use
`--map campo="Coluna Existente"` (repeatable). Use `--force` only after explicit
authorization; the script creates a `.bak` backup first.

If the existing CSV is the compact model and lacks `whatsapp_confirmado` or
`endereco`, use `--add-compact-columns`. That adds only the compact columns
(`clinica`, `telefone`, `whatsapp_confirmado`, `email`, `fonte`, `instagram`,
`linkedin`, `endereco`) and appends them at the end, preserving the old column
order. `--add-missing-columns` is different: it adds every internal column and
is only for the full schema or diagnostics.

For any `--report`: an existing report requires `--force` and gets a `.bak`
copy. The report path cannot be the input, the existing CSV or the output CSV.
This applies to `create`, `merge`, `filter`, `validate` and `deduplicate.py`.

CSV output neutralizes formula-like cells (`=`, `+`, `-`, `@`) with a leading
apostrophe, except valid phone values in phone columns: `+55 (81) 99999-8888`
stays unchanged, while `+SUM(A1)` is still guarded. XLSX output writes the
values as text cells, so phones stay intact. A raw CSV reader sees the guard
apostrophe only on formula-like non-phone values; Excel hides it.

**Simple path for an existing compact CSV.** If the user already has the
compact sheet and only wants new rows plus the WhatsApp status/address:

```bash
python "<skill_dir>/scripts/process_csv.py" merge \
  --input clinic-finder-tmp/records.json \
  --into "Clinicas PE.csv" \
  --add-compact-columns
python "<skill_dir>/scripts/export_xlsx.py" \
  --input "Clinicas PE_atualizado.csv" \
  --output "Clinicas PE.xlsx"
```

This keeps the existing sheet simple and adds only `whatsapp_confirmado` and
`endereco` at the end of the header. Do not use `--add-missing-columns` unless
the user wants the full internal schema.

Standalone deduplication of an existing file:

```bash
python "<skill_dir>/scripts/deduplicate.py" --input "clinicas.csv" \
  --report "suspeitos.csv"
```

### Optional green WhatsApp highlight

CSV does not store cell color. If the user wants green phone cells for
confirmed WhatsApp, export an XLSX after the CSV:

```bash
python "<skill_dir>/scripts/export_xlsx.py" \
  --input "clinicas_recife.csv" \
  --output "clinicas_recife.xlsx"
```

The exporter fills the phone and status cells green when
`whatsapp_confirmado` is `sim`. It requires `openpyxl`, which is optional; ask
the user before installing it. Without `openpyxl`, keep the CSV and use Excel
conditional formatting on `whatsapp_confirmado = "sim"`.

### 8. Report

Answer with:

- Output path(s) and the number of confirmed, outside-area and unverified
  records.
- Suspected duplicates that were kept, with the reason.
- Fields that could not be mapped or were missing.
- Sources that were blocked, required login or could not be verified.
- Any record moved to `*_nao_verificados.csv` and why.
- Reminder that the data is a snapshot of public pages and may change.

Keep the summary short; put details in the files.

## Location semantics

| Request | Confirmed | Outside area | Unverified |
| --- | --- | --- | --- |
| City | city matches (field, city inside a longer field, or address segment) | another city | city absent and not found in the address |
| Neighborhood | city matches **and** neighborhood matches in the field or address | neighborhood differs | neighborhood absent |
| State/UF | state matches (UF, full name or address) | another state | state absent |
| Country | country matches or is inferred from the state | another country | country absent |

State matching understands Brazilian UFs and names (`PE` = Pernambuco) and US
state codes. For other countries, write the full state/region name and use
explicit flags. Contradictory data (city in one state, state field in another)
goes to the outside-area file rather than the confirmed one.

## Safety rules

- No form submissions, appointments, calls, messages or logins.
- No CAPTCHA, authentication or rate-limit bypass.
- No `.env` access, no git commit/push, no changes to other projects.
- Prefer a new output file; never overwrite without explicit authorization.
- Keep requests polite: limit pages, avoid repeating aggressive requests.

## Before you answer: QA gate

Do not deliver a CSV until all checks pass:

- `validate` reports zero errors and you understand every warning.
- Every row has `clinica` and `fonte` (internally `nome_clinica` and
  `url_fonte`).
- Every confirmed row's city/neighborhood is visible on its source page.
- No phone, WhatsApp, email or specialty was inferred.
- Every `whatsapp_confirmado` is `sim`, `nao`, `nao_verificado` or empty.
  `sim` only appears when the source explicitly supports WhatsApp.
- The CSV opens with the compact columns
  (`clinica, telefone, whatsapp_confirmado, email, fonte, instagram, linkedin,`
  `endereco`) and UTF-8 BOM.
- If green highlighting was requested, the `.xlsx` exists and confirmed rows
  are green.
- Counts in the summary match the files; no record was silently dropped.
- An existing CSV is untouched and the output is a new file.

## Reference

- `references/csv-format.md` - columns, aliases, deduplication, filter and
  validation details, exit codes.
- `references/research-playbook.md` - sources, queries, verification and red
  flags.
- `references/troubleshooting.md` - script errors and how to recover.
- `scripts/export_xlsx.py` - optional `.xlsx` with green confirmed WhatsApp
  rows.
- `README.md` - installation, examples and troubleshooting.
