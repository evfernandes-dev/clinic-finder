# clinic-finder

Acha clínicas com dados públicos e entrega uma planilha pronta pra usar, com o
WhatsApp conferido na fonte. Você pede em português normal; a skill pesquisa,
filtra, valida e salva os arquivos sozinha. Pode ser uma planilha nova ou um
CSV que você já tem.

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

## Planilha nova ou já existente?

- **Nova:** peça "6 clínicas em Minas Gerais" e a skill cria os arquivos do zero.
- **Já existente:** peça "adicione novas clínicas ao clinicas.csv". A skill usa
  `merge`: mantém as colunas e o separador do seu arquivo, grava
  `clinicas_atualizado.csv` + `_master` e só acrescenta o que ainda não existe.
  O original fica intacto; duplicata exata não entra e as dúvidas vão para o
  arquivo de suspeitos.
- **Completar campos vazios:** peça para atualizar um mestre existente. A skill
  usa `update` e só preenche o que está vazio, sem sobrescrever o resto.

## O que é gerado

| Arquivo | Pra que serve |
| --- | --- |
| `clinicas_<local>.csv` | planilha enxuta, 7 colunas, separador `;` |
| `clinicas_<local>_master.csv` | tudo: endereço, bairro, cidade, tipo, status, WhatsApp e site |
| `clinicas_<local>.xlsx` | versão visual com telefone verde e links clicáveis |

O verde existe só no XLSX; o CSV guarda o status. Se o XLSX já existir, ele é
regravado com uma cópia `.bak`. Se estiver aberto no Excel, a skill gera uma
versão `_2.xlsx` em vez de dar erro.

Quando você manda adicionar a um CSV existente, os arquivos novos saem como
`clinicas_atualizado.csv` e `clinicas_atualizado_master.csv`, sem mexer no
original.

## A planilha visual

- Cabeçalho preto com letras brancas.
- Telefone verde quando a fonte confirma WhatsApp (fundo, borda e negrito).
- `fonte`, `instagram` e `linkedin` mostram só o domínio, em azul e clicável.
- Colunas compactas, com filtro e primeira linha congelada.

## Regras de dados (LGPD)

- Só dado público de empresa: nome, endereço, telefone, e-mail, site e redes.
- Nada de nome de paciente, avaliação, prontuário ou informação de saúde.
- Nada é inventado: campo sem fonte fica vazio.
- WhatsApp `sim` só com link `wa.me`/`api.whatsapp.com` ou texto explícito da
  fonte. A prova fica salva junto.
- A fonte de cada linha é a página de detalhe que foi lida, não a busca.
- A skill não faz login, não envia mensagem, não liga e não burla CAPTCHA.

## Comandos (só se quiser rodar na mão)

```bash
# criar CSV + mestre + XLSX
python scripts/process_csv.py create --input registros.json --output clinicas.csv --master clinicas_master.csv --delimiter ";"

# separar por local
python scripts/process_csv.py filter --input registros.json --location "Centro, Salvador, BA, Brasil" --delimiter ";"

# validar
python scripts/process_csv.py validate --input clinicas.csv

# adicionar a uma planilha existente
python scripts/process_csv.py merge --input novas.json --into clinicas.csv --output clinicas_atualizado.csv

# gerar/regenerar o XLSX
python scripts/export_xlsx.py --input clinicas.csv --master clinicas_master.csv --output clinicas.xlsx
```

## Problemas comuns

**O XLSX não apareceu?** Ele é gerado por `create`, `merge` e `update`. Se o
arquivo original estiver aberto no Excel, procure o `_2.xlsx`.

**CSV abriu tudo na coluna A?** Use `--delimiter ";"` no `create` e no
`filter`.

**WhatsApp não ficou verde?** Só fica quando o mestre tem
`whatsapp_confirmado = sim` com evidência pública.

**Duplicou clínica?** Rode `merge`: ele ignora duplicata exata e manda as
dúvidas pro arquivo de suspeitos.

## Testes

```bash
python -B -m unittest discover -s tests -q
```

## Licença

MIT.


