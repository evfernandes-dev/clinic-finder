# clinic-finder

[![CI](https://github.com/evfernandes-dev/clinic-finder/actions/workflows/ci.yml/badge.svg)](https://github.com/evfernandes-dev/clinic-finder/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-6f42c1)](SKILL.md)

> Agent Skill para pesquisar **dados públicos de clínicas** em qualquer
> localização informada na conversa e entregar um CSV validado, sem duplicatas e
> pronto para Excel. Funciona no Claude Code, OpenCode e outros clientes
> compatíveis com Agent Skills.
>
> _An Agent Skill that researches public clinic data for any location and
> exports a validated, deduplicated, Excel-ready CSV._

A localização nunca é fixa no código: o agente pergunta onde pesquisar, coleta
apenas o que está publicado, confirma a região e separa o que ficou fora da área
ou não pôde ser verificado. Nenhum telefone, e-mail ou especialidade é inventado.

## Por que usar

- **Filtro geográfico real** — `filter` separa confirmados, fora da região e não
  verificados usando os campos publicados, sem adivinhar pelo nome da clínica.
- **Dados rastreáveis** — cada linha guarda a URL da página de origem em
  `fonte` (no JSON interno, `url_fonte`).
- **Deduplicação conservadora** — remove só com nome + endereço ou nome +
  telefone + fonte compatível; filiais e casos duvidosos ficam e são listados.
- **WhatsApp confirmado na fonte** — `whatsapp_confirmado` marca `sim` somente
  quando a página pública diz WhatsApp ou linka `wa.me`; nada de login ou envio
  de mensagem.
- **Verde no Excel** — o CSV traz o status; o `export_xlsx.py` opcional gera um
  `.xlsx` com telefone e status em verde para os confirmados.
- **Validação antes da entrega** — `validate` aponta erros, avisos e
  completude por coluna, com código de saída para automação.
- **CSV compatível com Excel** — UTF-8 com BOM, vírgula e CRLF; arquivos
  existentes preservam separador, cabeçalho e ordem.
- **Zero dependências de runtime no CSV** — só Python 3.9+ e uma ferramenta de
  pesquisa do próprio agente (busca web, MCP de navegador ou Playwright). O
  `export_xlsx.py` opcional usa `openpyxl`.
- **Seguro por padrão** — nada de login, formulário, CAPTCHA ou dados de
  pacientes; nunca sobrescreve CSV sem autorização.

## Demonstração

O repositório inclui dados fictícios em
[`examples/records_exemplo.json`](examples/records_exemplo.json).

```bash
python scripts/process_csv.py filter \
  --input examples/records_exemplo.json \
  --location "Boa Viagem, Recife, PE" \
  --output-dir saida
```

Resultado:

```
confirmed: 3    outside_area: 2    unverified: 1
saida/clinicas_boa_viagem_confirmados.csv
saida/clinicas_boa_viagem_fora_da_regiao.csv
saida/clinicas_boa_viagem_nao_verificados.csv
```

Depois:

```bash
python scripts/process_csv.py validate \
  --input saida/clinicas_boa_viagem_confirmados.csv
```

Para ver o WhatsApp confirmado em verde:

```bash
python scripts/export_xlsx.py \
  --input saida/clinicas_boa_viagem_confirmados.csv \
  --output saida/clinicas_boa_viagem_confirmados.xlsx
```

## Instalação

Requisitos: Python 3.9+ e um agente com busca web, busca + leitura de página, MCP
de navegador ou Playwright. Nenhum pacote Python externo é necessário.

### Claude Code

No projeto (`.claude/skills/`) ou pessoal (`~/.claude/skills/`):

```bash
mkdir -p .claude/skills
git clone https://github.com/evfernandes-dev/clinic-finder.git \
  .claude/skills/clinic-finder
```

Windows PowerShell:

```powershell
New-Item -ItemType Directory -Force .claude\skills | Out-Null
git clone https://github.com/evfernandes-dev/clinic-finder.git `
  .claude\skills\clinic-finder
```

Reinicie o Claude Code. A skill é descoberta automaticamente pelo `SKILL.md`.

### OpenCode

No projeto (`.opencode/skills/`) ou global (`~/.config/opencode/skills/`):

```bash
mkdir -p .opencode/skills
git clone https://github.com/evfernandes-dev/clinic-finder.git \
  .opencode/skills/clinic-finder
```

Windows PowerShell:

```powershell
New-Item -ItemType Directory -Force .opencode\skills | Out-Null
git clone https://github.com/evfernandes-dev/clinic-finder.git `
  .opencode\skills\clinic-finder
```

Reinicie o OpenCode. Ele também carrega skills de `~/.claude/skills/`.

### Outros clientes Agent Skills

Copie a pasta para o diretório de skills do cliente. O formato é o mesmo:
`SKILL.md` com frontmatter (`name`, `description`) e arquivos de apoio em
`scripts/` e `references/`, carregados sob demanda.

## Uso

Basta pedir em linguagem natural:

- "Encontre clínicas em Boa Viagem, Recife."
- "Busque dentistas em Lisboa e salve em `clinicas_lisboa.csv`."
- "Adicione novas clínicas de Olinda ao arquivo `clinicas.csv`."
- "Quero 20 clínicas de dermatologia em São Paulo - SP."

O agente então:

1. confirma localização, especialidade e arquivo de destino;
2. pesquisa fontes públicas e abre as páginas;
3. grava `clinic-finder-tmp/records.json`;
4. separa por localização com `filter`;
5. valida com `validate`;
6. exporta com `create` (arquivo novo, modelo compacto) ou `merge` (arquivo existente);
7. resume o que entrou, o que ficou fora e o que não pôde ser verificado.

## Comandos

| Comando | O que faz |
| --- | --- |
| `filter` | Separa registros em confirmados, fora da região e não verificados. |
| `validate` | Verifica qualidade; fonte ausente é erro e entrada vazia é inválida. |
| `create` | Cria um CSV no modelo compacto a partir de JSON, JSONL, CSV ou TSV. |
| `merge` | Adiciona somente registros novos a um CSV existente. |
| `inspect` | Mostra cabeçalhos, dialeto, encoding e mapeamento detectado. |
| `deduplicate.py` | Remove duplicatas exatas preservando todas as colunas. |
| `export_xlsx.py` | Opcional: gera `.xlsx` com WhatsApp confirmado em verde. |

```bash
python scripts/process_csv.py --help
python scripts/process_csv.py filter --help
```

### Saídas do filtro

| Arquivo | Conteúdo |
| --- | --- |
| `*_confirmados.csv` | localização confirmada nos campos públicos |
| `*_fora_da_regiao.csv` | outra cidade ou outro bairro, mesma região |
| `*_nao_verificados.csv` | localização ausente ou impossível de confirmar |

O prefixo padrão é `clinicas_<local>`. `--report` grava a classificação de cada
linha com o motivo. `--dry-run` pré-visualiza e `--force` só deve ser usado com
autorização; com `--force`, CSVs existentes ganham `.bak` antes da sobrescrita.
Entrada vazia é erro e não cria arquivo.

### Formato do CSV

O CSV final usa o modelo compacto:

`clinica, telefone, whatsapp_confirmado, email, fonte, instagram, linkedin,`
`endereco`

O JSON de pesquisa pode incluir também especialidade, bairro, cidade, estado,
país, WhatsApp, site e os demais campos internos. Eles são usados no filtro
geográfico e na deduplicação, mas não são exportados por padrão. O `endereco`
fica no modelo compacto para preservar filiais e evitar readição em merges
repetidos. Use `--full` no `create` ou no `filter` para gerar as 15 colunas
internas.

`whatsapp_confirmado` aceita `sim`, `nao`, `nao_verificado` ou vazio. `sim`
significa que a página pública diz WhatsApp ou linka `wa.me` — não é uma
verificação de conta no WhatsApp. O CSV não guarda cor de célula. Para o verde
automático, use:

```bash
python scripts/export_xlsx.py --input clinicas.csv --output clinicas.xlsx
```

O `export_xlsx.py` requer `openpyxl` (opcional; o CSV continua sem ele). Também
é possível aplicar formatação condicional no Excel para
`whatsapp_confirmado = "sim"`.

`--report` recusa sobrescrever um relatório existente sem `--force`, cria `.bak`
e não aceita caminho igual à entrada ou à saída. CSVs gerados pela skill
prefixam fórmulas (`=`, `+SUM`, `-`, `@`) com apóstrofo, mas telefones válidos
com `+55` ficam sem o apóstrofo; o XLSX grava todos como texto.

Detalhes de dialeto, sinônimos de cabeçalho, deduplicação e código de saída em
[`references/csv-format.md`](references/csv-format.md).

### Fluxo simples para um CSV existente

Se você já tem a planilha compacta e quer só adicionar clínicas novas com status
de WhatsApp e endereço:

```bash
python scripts/process_csv.py merge \
  --input novos.json \
  --into "Clinicas PE.csv" \
  --add-compact-columns

python scripts/export_xlsx.py \
  --input "Clinicas PE_atualizado.csv" \
  --output "Clinicas PE.xlsx"
```

`--add-compact-columns` adiciona apenas as colunas do modelo compacto que
estiverem faltando — na prática, `whatsapp_confirmado` e `endereco` — e mantém a
ordem das colunas antigas. Não use `--add-missing-columns` nesse fluxo: ele
adiciona todas as 15 colunas internas e deixa a planilha mais complexa do que o
necessário.

## Como funciona

```
pedido do usuário
      │
      ▼
pesquisa pública (busca web / navegador)  ──►  records.json
      │
      ▼
filter  →  confirmados | fora_da_regiao | nao_verificados
      │
      ▼
validate  →  erros, avisos, completude
      │
      ▼
create (novo)  ou  merge (CSV existente)
      │
      ▼
CSV UTF-8 com BOM + resumo rastreável
```

A pesquisa é feita pelo agente; os scripts apenas tratam dados. A skill detecta
as ferramentas disponíveis em cada execução e não instala nada sem autorização.

## Estrutura

```
clinic-finder/
├── SKILL.md                    # instruções da skill
├── references/
│   ├── csv-format.md           # colunas, filtro, validação, dedup
│   ├── research-playbook.md    # fontes, buscas, verificação, alertas
│   └── troubleshooting.md      # erros comuns e recuperação
├── scripts/
│   ├── process_csv.py          # CLI: create, filter, validate, merge, inspect
│   ├── locate.py               # localização e classificação geográfica
│   ├── validation.py           # checagens de qualidade
│   ├── deduplicate.py          # normalização, CSV e deduplicação
│   └── export_xlsx.py          # XLSX opcional com WhatsApp confirmado em verde
├── examples/records_exemplo.json
└── tests/
```

## Limitações

- O resultado depende de fontes públicas acessíveis e pode ser parcial.
- Alguns sites (Google Maps, Doctoralia e similares) podem bloquear acesso; a
  skill não contorna CAPTCHA, login ou proteção anti-bot.
- Campos não publicados ficam vazios; a qualidade do filtro depende de a fonte
  publicar endereço, cidade e bairro.
- O CSV é um retrato das páginas na data da coleta; dados podem mudar.
- A skill não agenda consultas, não liga, não envia mensagens e não coleta dados
  de pacientes.
- "Clínicas públicas" aqui significa **informação pública** sobre clínicas. Se a
  intenção for apenas unidades públicas (UBS/SUS), diga isso ao agente.

## Solução de problemas

Os casos mais comuns estão em
[`references/troubleshooting.md`](references/troubleshooting.md). Resumo:

- `O arquivo de saída já existe` → use outro `--output`, `--prefix` ou
  `--force` com autorização.
- `Nenhuma coluna ... reconhecida` → rode `inspect` e passe `--map`.
- `validate` sai com código `3` → leia `error_count`/`warning_count` e o
  `--report`.
- Sem ferramenta de pesquisa → habilite busca web ou MCP de navegador; a skill
  não instala nada sozinha.
- Fonte bloqueada → registre e siga para outra; nunca contorne.

## Desenvolvimento

Sem dependências de runtime. Para contribuir:

```bash
python -m unittest discover -s tests -v
python -m pip install -r requirements-dev.txt
ruff check scripts tests
```

A CI roda lint e testes em Linux e Windows, com Python 3.9, 3.12 e 3.13. Veja
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## Segurança

- Apenas informação pública de estabelecimentos; nenhum dado de paciente.
- Sem login, formulário, agendamento, ligação ou mensagem.
- Sem bypass de CAPTCHA, autenticação ou limite de requisições.
- Sem sobrescrita de CSV sem autorização; sem commit/push feitos pela skill.
- Requisições limitadas e educadas.

## Licença

MIT. Veja [LICENSE](LICENSE).
