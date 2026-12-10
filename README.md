# clinic-finder

Acha clínicas com dados públicos e entrega uma planilha pronta pra usar, com o
WhatsApp conferido na fonte. Você pede em português normal; a skill pesquisa,
filtra, valida e salva os arquivos sozinha.

## O que você recebe

- Um CSV enxuto pra abrir no Excel.
- Um CSV mestre com endereço, tipo, status e WhatsApp.
- Um XLSX bonito, com cabeçalho preto, links azuis e telefone verde.

## O que você precisa

- OpenCode ou Claude Code.
- Python 3.9 ou mais novo.
- Internet.
- `openpyxl` é opcional: com ele o XLSX usa o gerador principal; sem ele, um
  gerador interno da biblioteca padrão cria a mesma planilha.

## Instalação

### OpenCode

```bash
git clone https://github.com/evfernandes-dev/clinic-finder.git ~/.config/opencode/skills/clinic-finder
```

### Claude Code

```bash
git clone https://github.com/evfernandes-dev/clinic-finder.git ~/.claude/skills/clinic-finder
```

Depois de clonar, reinicie o agente. As instruções completas ficam no
`SKILL.md`; você não precisa abrir nada pra usar.

## Como pedir

Fale como falaria com uma pessoa. Exemplos:

| Você pede | O que acontece |
| --- | --- |
| "6 clínicas em Minas Gerais" | pesquisa, valida e salva CSV + XLSX |
| "5 clínicas no Centro de Salvador" | mesma coisa, filtrando pelo bairro |
| "3 clínicas no Ceará" | filtra pelo estado inteiro |
| "adicione novas clínicas ao clinicas.csv" | junta só o que ainda não existe |

Não precisa pedir arquivo, formato nem comando. A skill decide o nome, salva e
abre o XLSX no final.

## O que é gerado

| Arquivo | Pra que serve |
| --- | --- |
| `clinicas_<local>.csv` | planilha enxuta, 7 colunas, separador `;` |
| `clinicas_<local>_master.csv` | tudo: endereço, bairro, cidade, tipo, status, WhatsApp e site |
| `clinicas_<local>.xlsx` | versão visual com telefone verde e links clicáveis |

O verde existe só no XLSX; o CSV guarda o status. Se o XLSX já existir, ele é
regravado com uma cópia `.bak`. Se estiver aberto no Excel, a skill gera uma
versão `_2.xlsx` em vez de dar erro.

## A planilha visual

- Cabeçalho preto com letras brancas.
- Telefone verde quando a fonte confirma WhatsApp (fundo, borda e negrito).
- `fonte`, `instagram` e `linkedin` mostram só o domínio, em azul e clicável.
- Colunas compactas, com filtro e primeira linha congelada.

