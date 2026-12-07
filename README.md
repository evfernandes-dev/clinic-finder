# clinic-finder

Encontra clínicas, consultórios, hospitais, UBS e laboratórios com dados
públicos e gera uma planilha CSV/XLSX. Funciona no Claude Code e no OpenCode.

A busca é feita pelo agente. A skill organiza, filtra, valida, remove
duplicatas e exporta.

## O que faz

- pesquisa por estado, cidade, bairro, especialidade e tipo;
- separa resultados confirmados, fora da região e não verificados;
- mantém uma planilha visível e um CSV mestre separado;
- adiciona novas clínicas a um CSV existente sem duplicar;
- preenche campos vazios com `update`;
- gera XLSX com WhatsApp confirmado em verde.

## Requisitos

- Python 3.9 ou mais novo.
- Uma ferramenta de busca no agente: web search, MCP de navegador ou Playwright.
- `openpyxl` só é necessário para gerar XLSX.

## Instalação

### Claude Code

```bash
git clone https://github.com/evfernandes-dev/clinic-finder.git ~/.claude/skills/clinic-finder
```

### OpenCode

```bash
git clone https://github.com/evfernandes-dev/clinic-finder.git ~/.config/opencode/skills/clinic-finder
```

Reinicie o agente e peça: **“use a skill clinic-finder”**.
As instruções completas estão em `SKILL.md`.

## Como usar

Peça em linguagem normal:

- “Encontre clínicas em Boa Viagem, Recife.”
- “Busque dentistas em Lisboa e salve em clinicas_lisboa.csv.”

O agente pesquisa, grava o JSON e chama os scripts. Para ver os comandos:

```bash
python scripts/process_csv.py --help
```

### Planilha nova

```bash
python scripts/process_csv.py create --input clinicas.json --output planilha.csv --master planilha_master.csv
python scripts/export_xlsx.py --input planilha.csv --master planilha_master.csv --output planilha.xlsx
```

### Adicionar a uma planilha existente

```bash
python scripts/process_csv.py merge --input novas.json --into planilha.csv --master planilha_master.csv --output planilha_atualizada.csv --master-output planilha_atualizada_master.csv
```

### Preencher campos vazios

```bash
python scripts/process_csv.py update --master planilha_master.csv --input novas.json --visible planilha.csv --master-output planilha_master_atualizado.csv --visible-output planilha_atualizada.csv --dry-run
```

Tire o `--dry-run` quando quiser gravar. O `update` não sobrescreve dados existentes.

### Vários estados

```bash
python scripts/process_csv.py filter --input todas.json --states SP,BA,RS --progress progresso.json --output-dir por_estado
```

Rode de novo para retomar. Se o JSON mudar, os estados são reprocessados com `.bak`.

## Colunas

Planilha visível, exatamente:

`clinica, telefone, email, fonte, instagram, linkedin, observacao`

O CSV mestre guarda os campos internos, como endereço, bairro, cidade, estado,
país, especialidade, tipo, status, WhatsApp e site. Ele é a fonte da
deduplicação, do filtro e do verde no XLSX.

O CSV visível não ganha essas colunas. O XLSX usa o mestre para pintar o
telefone de verde quando o WhatsApp foi confirmado na fonte.

## Limitações de busca

- A skill **não pesquisa sozinha**. O agente precisa ter web search, MCP de
  navegador ou Playwright.
- Sites podem bloquear, pedir login, mostrar CAPTCHA ou mudar. A skill não
  contorna essas proteções.
- Não há garantia de encontrar todas as clínicas; o CSV é um retrato das
  páginas públicas consultadas.
- O WhatsApp é confirmado apenas por evidência pública (`wa.me` ou texto da
  fonte). Não é prova de que a conta existe.
- Instagram, LinkedIn e status ativo podem ficar como `nao_verificado` quando a
  fonte não permite confirmar.
- Filiais e duplicatas ambíguas podem exigir revisão manual.
- CSV não guarda cor; o verde só existe no XLSX.

A skill é autocontida: `SKILL.md`, scripts e referências ficam neste
repositório. A única dependência externa é a ferramenta de busca do agente.

## Testes

```bash
python -B -m unittest discover -s tests -q
```

## Licença

MIT. Veja [LICENSE](LICENSE).
