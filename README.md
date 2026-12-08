# clinic-finder

Encontra clínicas, consultórios, hospitais, UBS e laboratórios com dados
públicos e gera CSV/XLSX. Funciona no Claude Code e no OpenCode.

A busca é feita pelo agente. A skill organiza, filtra, valida, remove
duplicatas e exporta. O fluxo é one-shot: você informa o local e ela entrega
CSV visível, mestre e XLSX sem pedir confirmação.

## O que faz

- pesquisa por estado, cidade, bairro, especialidade e tipo;
- roda o fluxo completo a partir do local, sem perguntas de confirmação;
- separa confirmados, fora da região e não verificados;
- mantém uma planilha visível e um CSV mestre separado;
- adiciona clínicas novas sem duplicar e preenche campos vazios;
- valida o WhatsApp pela fonte e gera o XLSX padrão automaticamente;
- mantém o CSV como cópia de dados e o XLSX como planilha visual.

## Requisitos

- Python 3.9 ou mais novo.
- Uma ferramenta de busca no agente: web search, MCP de navegador ou Playwright.
- `openpyxl` para o XLSX padrão (o CSV funciona sem ele).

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

- “Encontre 5 clínicas no Centro de Salvador.”
- “Encontre clínicas em Boa Viagem, Recife.”
- “Adicione novas clínicas ao arquivo clinicas.csv.”

A skill pesquisa, valida o WhatsApp, grava o CSV visível (7 colunas) separado
do mestre e gera o XLSX com os domínios em link e o telefone confirmado em
verde. No Excel em português, o CSV sai com `;` para abrir em colunas; o XLSX
é a planilha visual, é gerado automaticamente e é aberto ao final quando houver
interface gráfica. Se o local estiver incompleto, ela assume a capital do
estado e avisa no resumo; só pergunta quando não houver local nenhum.

Se quiser rodar na mão:

```bash
# planilha nova (create já gera o XLSX)
python scripts/process_csv.py create --input clinicas.json --output planilha.csv --master planilha_master.csv --delimiter ";"

# regenerar o XLSX de um CSV existente
python scripts/export_xlsx.py --input planilha.csv --master planilha_master.csv --output planilha.xlsx

# adicionar a uma planilha existente
python scripts/process_csv.py merge --input novas.json --into planilha.csv --master planilha_master.csv --output planilha_atualizada.csv --master-output planilha_atualizada_master.csv

# preencher campos vazios sem sobrescrever
python scripts/process_csv.py update --master planilha_master.csv --input novas.json --visible planilha.csv --master-output planilha_master_atualizado.csv --visible-output planilha_atualizada.csv --dry-run

# vários estados, com retomada
python scripts/process_csv.py filter --input todas.json --states SP,BA,RS --progress progresso.json --output-dir por_estado
```

Tire o `--dry-run` quando quiser gravar. O `update` não sobrescreve dados
existentes. O XLSX é sempre gerado depois do CSV visível; ele exige
`openpyxl`.

## Colunas

Planilha visível, exatamente:

`clinica, telefone, email, fonte, instagram, linkedin, observacao`

O CSV mestre guarda endereço, cidade, tipo, status, WhatsApp, site e outros
campos internos. Ele é a fonte da deduplicação, do filtro e do verde no XLSX.
O CSV visível não ganha essas colunas.

O XLSX mostra `fonte`, `instagram` e `linkedin` só pelo domínio, em link azul
para a URL completa; o telefone fica verde quando o WhatsApp está confirmado.
O CSV e o mestre mantêm a URL completa.

## Limitações de busca

- A skill **não pesquisa sozinha**. O agente precisa ter web search, MCP de
  navegador ou Playwright.
- Sites podem bloquear, pedir login, mostrar CAPTCHA ou mudar. A skill não
  contorna essas proteções.
- Não há garantia de encontrar todas as clínicas; o CSV é um retrato das
  páginas consultadas.
- O WhatsApp é confirmado apenas por evidência pública (`wa.me` ou texto da
  fonte), não por prova de que a conta existe.
- Instagram, LinkedIn e status ativo podem ficar `nao_verificado`.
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
