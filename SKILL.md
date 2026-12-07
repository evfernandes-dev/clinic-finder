---
name: clinic-finder
description: Find clinics and medical offices in a location the user specifies and export public business data to CSV. Use when the user asks to find clinics in a city, neighborhood, state, or country, create a clinic list CSV, or add new clinics to an existing clinic CSV, including location filtering, deduplication, and Excel-compatible UTF-8 output.
license: MIT
compatibility: Claude Code, OpenCode, and other Agent Skills-compatible clients. Requires Python 3.9+ and at least one research tool (web search, web fetch, browser MCP, or Playwright).
---

# Clinic Finder

Find public information about clinics in the location the user names, then create or update a CSV. Never hardcode a location. If the user did not state one, ask before searching.

## 1. Confirm the request

Extract from the user message:

- Location: neighborhood, city, state/region, country.
- Optional existing CSV path.
- Optional specialty, quantity limit, or extra fields.

If the location is missing or ambiguous ("centro", "aqui", "perto"), ask. Do not start an unfiltered search. Reply in the user's language.

## 2. Check available tools (every run)

Detect what the current agent actually provides:

- Built-in web search and web fetch.
- Browser MCP tools (for example Playwright MCP: navigate, snapshot, click, evaluate).
- Local Playwright via terminal, only if already installed and authorized.
- Public directories and official clinic websites reachable through those tools.

Never claim or use tools that are not available. Never install packages, browsers, or MCP servers without explicit user authorization. If no research tool is available, stop and tell the user what to enable.

Tool availability differs by agent and session. MCP and Playwright configuration are independent in Claude Code and OpenCode (see `README.md`); a tool configured in one agent is not available in the other. Detect tool availability on each run, but do not ask the user to reconfigure tools that are already available.

Google Maps, Doctoralia, and similar sites are optional sources: use them only when a public page is accessible through an available tool. Do not log in, submit forms, or bypass CAPTCHA, paywalls, or anti-bot blocks. If a source blocks access, skip it and continue with accessible sources.

## 3. Research

Run several search variations, for example:

- `clínica {location}`
- `clínica médica {location}`
- `consultório médico {location}`
- `clínica odontológica {location}` (or the specialty the user asked for)
- `{specialty} {location}`
- `"endereço" clínica {location}`

For each candidate:

1. Open the source page (directory listing, official site, or public map listing).
2. Confirm the establishment is in the requested location by reading its address, city, state, and country.
3. Extract only fields visible on public pages.
4. Keep the exact source URL in `url_fonte`.
5. Leave fields empty when not found. Never infer a phone, WhatsApp, email, specialty, or address.

Do not collect patient data, reviews, personal names, or any health information. Only business data.

## 4. Location filter

The requested location is the primary criterion:

- If a city is given, include only establishments confirmed in that city (and compatible state/country).
- If a neighborhood is given, put confirmed neighborhood results in the main CSV. Same-city results in other neighborhoods are "outside the main area".
- If only a state or country is given, include confirmed results in that state or country.
- Never include a different city just because it appeared in the search.

Write confirmed matches to the main CSV. Write nearby or out-of-area results to `*_fora_da_regiao.csv` using the same columns. If an address cannot be verified, do not silently put it in the main CSV; place it in `*_nao_verificados.csv` and mention it.

## 5. Prepare records

Use exactly these standard fields, with an empty string when unknown:

`nome_clinica, especialidade, endereco, bairro, cidade, estado, pais, telefone, whatsapp, email, site, url_fonte`

Write the records to a temporary JSON file (an array of objects) inside the current project or a temp directory, for example `clinic-finder-tmp/records.json`. Do not create files beyond the requested CSV and temporary working files.

## 6. Export

Resolve `scripts/` relative to this SKILL.md.

### Mode A - new CSV (no existing file indicated)

```bash
python "<skill_dir>/scripts/process_csv.py" create --input clinic-finder-tmp/records.json --output "clinicas_<local>.csv"
```

The script deduplicates the batch, writes UTF-8 with BOM and the standard 12-column header, and prints a JSON summary. Use a lowercase ASCII slug for the file name when possible (for example `clinicas_recife.csv`).

### Mode B - add to an existing CSV

1. Inspect the file first:

```bash
python "<skill_dir>/scripts/process_csv.py" inspect --input "<existing.csv>"
```

2. If the mapping is clear, merge:

```bash
python "<skill_dir>/scripts/process_csv.py" merge --input clinic-finder-tmp/records.json --into "<existing.csv>"
```

This writes `<existing>_atualizado.csv` by default and preserves all old rows, their order, the headers, and the delimiter.

3. If the script reports that columns could not be mapped, show the headers to the user and ask how to map them. Then use `--map campo="Coluna Existente"` (repeatable). Do not modify a file based on a guess.

4. Only use `--force` to overwrite an existing file after explicit user authorization. The script creates a `.bak` backup first.

Options: `--output` selects another path; `--add-missing-columns` appends standard columns the existing file lacks (use only when the user agrees); `--dry-run` previews without writing.

After running, report:

- Output path.
- Number of records written, added, and skipped as exact duplicates.
- Suspected duplicates that were kept, with names and reason.
- Any fields that could not be mapped.
- Sources that were blocked or could not be verified.

## 7. Deduplication rules

`scripts/deduplicate.py` provides standalone deduplication. Exact duplicates are removed only with two matching signals, for example:

- same normalized name + same address
- same normalized name + same phone
- same phone + same address
- same clinic site + same address

Branches with the same name but different addresses are preserved. When similarity is uncertain (same name and city with different addresses, same phone with different addresses, very similar names), keep both and flag them in the summary or `--report`.

## 8. Safety rules

- Public business information only. No patient data.
- No form submissions, appointments, calls, messages, or logins.
- No CAPTCHA, authentication, or rate-limit bypass.
- No `.env` access, no git commit/push, no changes to other projects.
- Never overwrite a CSV without explicit authorization; prefer a new output file.
- Never invent results, fields, tools, or source URLs.
- Keep requests polite: limit pages and avoid repeated aggressive requests.

## 9. Reference

See `references/csv-format.md` for column definitions, aliases, deduplication details, and CSV behavior.
