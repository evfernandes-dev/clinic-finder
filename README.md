# clinic-finder

Encontra clínicas com dados públicos e gera CSV + XLSX com WhatsApp validado.

## O que faz

- Pesquisa por cidade, bairro, estado, especialidade ou tipo.
- Valida o WhatsApp pela fonte pública (`wa.me` ou texto explícito).
- Salva o CSV visível, o CSV mestre e o XLSX com telefone verde.
- Abre o XLSX automaticamente ao final.

## Instalação

### OpenCode

```bash
git clone https://github.com/evfernandes-dev/clinic-finder.git ~/.config/opencode/skills/clinic-finder
```

### Claude Code

```bash
git clone https://github.com/evfernandes-dev/clinic-finder.git ~/.claude/skills/clinic-finder
```

Reinicie o agente. As instruções completas estão em `SKILL.md`.

## Como usar

Peça em linguagem normal:

- “5 clínicas no Centro de Salvador”
- “3 clínicas no Ceará”
- “Adicione novas clínicas ao arquivo clinicas.csv”

A skill pesquisa, valida o WhatsApp, salva e abre o XLSX. Você não precisa
pedir arquivo nem comando.

## O que é gerado

- `clinicas_<local>.csv`: dados, 7 colunas, separador `;`.
- `clinicas_<local>_master.csv`: todos os campos.
- `clinicas_<local>.xlsx`: planilha visual com domínios, links azuis e telefone verde.

O verde só existe no XLSX; CSV não guarda cor.

## Comandos (se quiser rodar na mão)

```bash
# criar CSV + mestre + XLSX
python scripts/process_csv.py create --input registros.json --output clinicas.csv --master clinicas_master.csv --delimiter ";"

# separar por local
python scripts/process_csv.py filter --input registros.json --location "Centro, Salvador, BA, Brasil" --delimiter ";"

# validar
python scripts/process_csv.py validate --input clinicas.csv

# adicionar a uma planilha existente
python scripts/process_csv.py merge --input novas.json --into clinicas.csv --master clinicas_master.csv --output clinicas_atualizado.csv --master-output clinicas_atualizado_master.csv

# preencher campos vazios (teste antes)
python scripts/process_csv.py update --master clinicas_master.csv --input novas.json --visible clinicas.csv --master-output clinicas_master_atualizado.csv --visible-output clinicas_atualizado.csv --dry-run

# gerar/regenerar o XLSX de um CSV existente
python scripts/export_xlsx.py --input clinicas.csv --master clinicas_master.csv --output clinicas.xlsx
```

`create`, `merge` e `update` já geram o XLSX automaticamente.

## Regras rápidas

- WhatsApp `sim` só com `wa.me`/`api.whatsapp.com` ou texto da fonte.
- Fonte é a página de detalhe, nunca busca do Google.
- Não sobrescreve sem `--force`; cria `.bak`.
- CSV usa `;` para abrir em colunas no Excel pt-BR.
- `openpyxl` é necessário para o XLSX.

## Testes

```bash
python -B -m unittest discover -s tests -q
```

## Licença

MIT.
