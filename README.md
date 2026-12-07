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
