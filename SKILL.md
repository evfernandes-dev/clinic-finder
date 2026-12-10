---
name: clinic-finder
description: Find clinics, medical offices, hospitals, UBS and laboratories in a location the user names and export verified public business data to a visible CSV/XLSX plus a master CSV. Use when the user asks to find clinics by state, city, neighborhood, specialty or type ("encontre clínicas em Recife", "buscar dentistas em Boa Viagem", "lista de consultórios em Lisboa"), create a clinic list, add clinics to an existing sheet, or enrich an existing master, including geographic filtering, deduplication, social-link validation and WhatsApp source checks.
license: MIT
compatibility: Claude Code, OpenCode and other Agent Skills clients. Requires Python 3.9+ and at least one research tool (web search, web fetch, browser MCP or Playwright). openpyxl is optional; without it the XLSX uses a standard-library fallback.
metadata:
  version: 2.3.0
  author: evfernandes-dev
---

# Clinic Finder

Find public information about clinics in the location the user names and run
the whole pipeline in one pass: visible CSV, master CSV and styled XLSX, with
WhatsApp checked from the sources and no confirmation questions. Reply in the
user's language. The location is never hardcoded; ask once only if it is
missing.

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
- `whatsapp_confirmado` only says `sim` with a `wa.me`/`api.whatsapp.com` link
  or when the source expressly says the number is WhatsApp. Copy that evidence
  into `whatsapp_evidencia`. That is source confirmation, not an
  account-ownership check. Never log in to WhatsApp, send messages or call a
  third-party verification API to prove it. Without evidence, use
  `nao_verificado`.
- `instagram` must use `instagram.com`; `linkedin` must use `/company/` or
  `/in/`. Invalid profile URLs are cleared from the output and listed in the
  report.
- `url_fonte` is a detail page. Search result pages (Google, Bing, DuckDuckGo,
  Yahoo) are rejected as sources.
- `tipo` is one of `clinica`, `consultorio`, `hospital`, `ubs`, `laboratorio`,
  `nao_verificado`. `status_ativo` is `sim`, `nao` or `nao_verificado`; without
  official-site or CNES evidence, use `nao_verificado`.
- Do not install packages, browsers or MCP servers without authorization.

## Workflow

### 1. Read the request (one-shot, do not ask)

Extract location, existing CSV/master, specialty, type, quantity and language.
Proceed without asking for confirmation: research, records file, filter,
validate, create the CSV and the XLSX. Default to no specialty/type/quantity
filter and new output names; if a file exists, use a suffixed name instead of
overwriting.
When the user writes in Portuguese, use `--delimiter ";"` so the CSV opens in
Excel columns. At the end, open the XLSX automatically when a GUI is available
(Windows: `Invoke-Item`; macOS: `open`; Linux: `xdg-open`) so the green phones
are visible.
If the location is incomplete ("Centro da Bahia"), assume the state capital
(Salvador) and say so in the report; ask once only when no location is given.
If the user says "clínicas em Pernambuco", the state is the location; do not
narrow it to the capital without saying so.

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
5. Keep the exact detail-page URL in `url_fonte` (exported as `fonte`), not a
   search URL or home page.
6. Directory results: follow the next page link, up to 5 pages per directory.
   Stop earlier when a page adds no new clinic or when a limit was requested.
   Record the page count and do not loop forever.
7. Activity: check the clinic's official site or CNES. If neither confirms it,
   set `status_ativo = nao_verificado`; never guess. When confirmed, save the
   date in `verificado_em` as `YYYY-MM-DD`.

Aim for breadth first, then verification. Ten verified clinics are worth more
than fifty unverified names.

### 4. Write the records file

Create `clinic-finder-tmp/records.json` as a JSON array of objects with exactly
these fields, using `""` when the value is unknown:

`nome_clinica, especialidade, endereco, bairro, cidade, estado, pais,`
`telefone, whatsapp, whatsapp_confirmado, whatsapp_evidencia, email, site,`
`url_fonte, instagram, linkedin, tipo, status_ativo, verificado_em, observacao`

The visible sheet is exactly:
`clinica, telefone, email, fonte, instagram, linkedin, observacao`.

The master CSV keeps all fields:
`clinica, telefone, email, fonte, instagram, linkedin, observacao, endereco,`
`bairro, cidade, estado, pais, especialidade, tipo, status_ativo,`
`verificado_em, whatsapp_confirmado, whatsapp_evidencia, whatsapp, site`.

The master is the source for filtering, deduplication and the green XLSX. Never
put address, type, status or WhatsApp inside the visible sheet.

Rules:

- One object per establishment.
- Branches with different addresses are separate records.
- `whatsapp` may be the number or a `wa.me` link; never send a message.
- `whatsapp_confirmado` values:
  - `sim`: the page links to `wa.me`/`api.whatsapp.com` or expressly says the
    number is WhatsApp; copy the quote/link to `whatsapp_evidencia`.
  - `nao`: the page presents the number as phone only or says it is not
    WhatsApp.
  - `nao_verificado`: there is a phone number but no WhatsApp evidence.
  - Empty: there is no phone number.
- `whatsapp_evidencia` is the exact public evidence (link or short quote).
  Never invent a `wa.me` link and never message the number.
- `site` is the clinic's own site, not the directory page.
- `url_fonte` is the detail page you read, never a search result page.
  `google.com/search`, `google.com/maps/search` and equivalent pages are
  rejected; a specific `google.com/maps/place/...` page is valid.
- If `fonte`, `instagram` or `linkedin` on an old row is only a domain
  (`google.com`, `instagram.com`) or empty, `merge` does not add a visible
  duplicate when name, phone and address do not conflict. `update` replaces
  the loose domain with the full URL. If the branch is uncertain, record it in
  the suspects file.
- `instagram` is `instagram.com/<perfil>`; `linkedin` is
  `linkedin.com/company/<slug>` or `linkedin.com/in/<slug>`.
- `tipo` and `status_ativo` use only the allowed values above; without
  evidence, both are `nao_verificado`.
- `verificado_em` is filled only when activity was checked.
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
are safer for unusual formats. Add `--specialty` and/or `--type` to filter
specialty and establishment type. Records that fail those two filters go to
`clinicas_<local>_fora_do_filtro.csv`; they are never silently dropped.

The command writes only the non-empty sets:

- `clinicas_<local>_confirmados.csv` and its `_master.csv`.
- `clinicas_<local>_fora_da_regiao.csv` and its `_master.csv`.
- `clinicas_<local>_nao_verificados.csv` and its `_master.csv`.
- `clinicas_<local>_fora_do_filtro.csv` and its `_master.csv`, when type or
  specialty filters are used.

The visible CSV has the 7 visible columns. The `_master.csv` has every field.
For multiple states, use one state at a time and keep progress:

```bash
python "<skill_dir>/scripts/process_csv.py" filter \
  --input clinic-finder-tmp/records.json \
  --states SP,BA,RS --progress progresso.json --output-dir por_estado
```

Resume by running the same command; `--restart` restarts all states. The
progress file stores the input SHA-256: if the JSON changes, completed states
are reprocessed automatically and existing outputs get `.bak` copies before
being rewritten. Use `--prefix` to control the base name, `--dry-run` to
preview and `--force` only when the user authorized overwriting. The script
never guesses a location from the clinic name. Unknown location never goes
into the confirmed file. An empty input is an error: no CSV is created.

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

**New visible sheet + master.** Use the confirmed file and write both outputs:

```bash
python "<skill_dir>/scripts/process_csv.py" create \
  --input clinicas_boa_viagem_confirmados.csv \
  --output "clinicas_recife.csv" \
  --master "clinicas_recife_master.csv"
```

The visible output is always
`clinica, telefone, email, fonte, instagram, linkedin, observacao`. The master
keeps address, type, status, date, WhatsApp number/status and site. `create`
also reads an existing `_master.csv` automatically when the input is a CSV, so
`filter -> create` keeps addresses and branches. For Portuguese (pt-BR/pt-PT)
users or Excel, pass `--delimiter ";"` to `create` and `filter` so the CSV
opens in columns; the default is `,`. The styled XLSX is always written next to
the visible CSV (domains + green, see "Standard XLSX"); an existing XLSX is
regenerated with a `.bak` copy (or `_2.xlsx` if it is open in Excel). The CSV
remains the data copy with full URLs.

**Existing visible sheet.** Inspect first, then merge only new records:

```bash
python "<skill_dir>/scripts/process_csv.py" inspect --input "clinicas.csv"
python "<skill_dir>/scripts/process_csv.py" merge \
  --input clinic-finder-tmp/records.json \
  --into "clinicas.csv" \
  --master "clinicas_master.csv" \
  --output "clinicas_atualizado.csv" \
  --master-output "clinicas_atualizado_master.csv"
```

The merge preserves the existing visible delimiter, header and column order,
and never adds visible columns. If mapping fails, show the headers and use
`--map campo="Coluna Existente"` (repeatable). Use `--force` only after explicit
authorization; the script creates `.bak` copies first. Use `--suspects
suspeitos.csv` to record branch doubts without adding a duplicate; the suspects
file contains the complete master record plus `motivo` and `tipo_suspeita`.
If an old row has no address and the same name/phone, merge keeps it out of both
visible and master; known different addresses remain separate branches.

**Update empty fields.** To enrich an existing master without overwriting:

```bash
python "<skill_dir>/scripts/process_csv.py" update \
  --master "clinicas_master.csv" --input clinic-finder-tmp/records.json \
  --visible "clinicas.csv" \
  --master-output "clinicas_master_atualizado.csv" \
  --visible-output "clinicas_atualizado.csv" --dry-run
```

Run once with `--dry-run`, review `updated`, `ambiguous` and `ignored`, then
run without `--dry-run`. If more than one row matches, nothing is changed; the
item is listed in the report. `--force` backs up existing outputs.

`create`, `merge` and `update` remove records whose `fonte` is a search-result
page from the visible/master outputs. They are listed in `--report` with
`tipo=fonte_invalida` and saved in `<output>_fontes_invalidas.csv` with the full
master fields plus `motivo`, so the record is not lost. A specific Maps place
page is accepted; a Maps search page is not.

For any `--report`: an existing report requires `--force` and gets a `.bak`
copy. The report path cannot be the input, the existing CSV or the output CSV.
This applies to `create`, `merge`, `filter`, `update`, `validate` and
`deduplicate.py`.

CSV output neutralizes formula-like cells (`=`, `+`, `-`, `@`) with a leading
apostrophe, except valid phone values in phone columns: `+55 (81) 99999-8888`
stays unchanged, while `+SUM(A1)` is still guarded. XLSX output writes the
values as text cells, so phones stay intact. A raw CSV reader sees the guard
apostrophe only on formula-like non-phone values; Excel hides it.

**Legacy compact CSV without a master.** `merge` derives a master from the
visible file and writes `<output>_master.csv`. Address, type and status can be
empty until `update` fills them. Never add those columns to the visible sheet.

Standalone deduplication of an existing file:

```bash
python "<skill_dir>/scripts/deduplicate.py" --input "clinicas.csv" \
  --report "suspeitos.csv"
```

### Standard XLSX (always)

`create`, `merge` and `update` write the XLSX automatically next to the
visible CSV. Use `export_xlsx.py` only for an existing CSV or to regenerate it:

```bash
python "<skill_dir>/scripts/export_xlsx.py" \
  --input "clinicas_recife.csv" \
  --master "clinicas_recife_master.csv" \
  --output "clinicas_recife.xlsx"
```

The XLSX is the visual sheet: 7 visible columns, compact widths, black header and
green phone (fill, border, bold font) when `whatsapp_confirmado = sim`; `fonte`,
`instagram` and `linkedin` show the domain as blue hyperlinks to the full URL.
openpyxl is optional (stdlib fallback); the CSV keeps the full URLs.

To import an existing visible XLSX, recover the hyperlink targets and green
phones, and generate CSV + master:

```bash
python "<skill_dir>/scripts/import_xlsx.py" \
  --input "planilha.xlsx" \
  --output "planilha_importada.csv" \
  --master "planilha_importada_master.csv"
```

The import keeps the full URL behind each link, including cells written as
`=HYPERLINK("https://...","domain")`, reads green phone cells as
`whatsapp_confirmado = sim` with `whatsapp_evidencia`, and never sends a
message.

### 8. Report

Answer with:

- Output path(s) and the number of confirmed, outside-area and unverified
  records.
- Open the `.xlsx` automatically when a GUI is available; report its path and
  how many phone cells are green.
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
  `sim` only appears with a `wa.me`/`api.whatsapp.com` link or an express
  `whatsapp_evidencia` quote from the source.
- `tipo` and `status_ativo` use allowed values; without official-site/CNES
  evidence, `status_ativo = nao_verificado`.
- `instagram`/`linkedin` passed URL validation or are empty.
- `fonte` is a detail page, not a search result page.
- The visible CSV has exactly the 7 visible columns and UTF-8 BOM; the master
  has the full schema.
- The styled `.xlsx` exists, has a black header and confirmed phone cells are
  green; link columns show the domain, are blue/underlined and open the full
  URL; the CSV and master keep the full URL.
- Counts in the summary match the files; no record was silently dropped.
- An existing CSV is untouched and the output is a new file.

## Reference

- `references/csv-format.md` - columns, aliases, deduplication, filter and
  validation details, exit codes.
- `references/research-playbook.md` - sources, queries, verification and red
  flags.
- `references/troubleshooting.md` - script errors and how to recover.
- `scripts/export_xlsx.py` - standard `.xlsx` with green confirmed WhatsApp
  (`xlsx_writer.py` is the stdlib fallback when openpyxl is unavailable).
- `README.md` - installation, examples and troubleshooting.
