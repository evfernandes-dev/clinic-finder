# clinic-finder

A Python CLI and agent skill for organizing public clinic listings. It checks
JSON, JSONL and CSV records and exports a compact CSV, a detailed master CSV
and an Excel workbook. Use public business information only. Keep patient and
medical data out of the files.

## Installation

Use Python 3.9+ from the repository root. The CSV tools use the standard
library. Excel export uses `openpyxl` when available and has a built-in fallback.

For OpenCode or Claude Code, clone the repository into
`~/.config/opencode/skills/clinic-finder` or `~/.claude/skills/clinic-finder`
and restart the agent. See the [skill guide](SKILL.md).

## Try the offline CLI

```sh
sample=examples/records_exemplo.json
python scripts/process_csv.py validate --input "$sample"
python scripts/process_csv.py create --input "$sample" --output clinics.csv
python scripts/process_csv.py filter --input "$sample" \
  --location "Boa Viagem, Recife, PE" --output-dir build
python scripts/process_csv.py merge --input "$sample" --into clinics.csv \
  --dry-run
python scripts/export_xlsx.py --input clinics.csv \
  --master clinics_master.csv --output review.xlsx
```

`merge` skips exact duplicates and keeps possible matches for review.
Use `--report duplicates.csv` to save both groups. The `update` command
fills empty master fields. Run any command with `--help` for options.

## Development

```sh
python -m pip install -r requirements-dev.txt
ruff check scripts tests
python -m unittest discover -s tests
```

[CSV format](references/csv-format.md)
· [Troubleshooting](references/troubleshooting.md)
· [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
