# Solução de problemas

## Erros dos scripts

### `O arquivo de saída já existe`

O `create`, o `filter` e o `merge` nunca sobrescrevem sem autorização.

- Use outro `--output`, `--output-dir` ou `--prefix`.
- Use `--force` **somente** depois de o usuário autorizar. `create`, `merge` e
  `filter` criam backup `.bak` dos arquivos sobrescritos.
- Use `--dry-run` para pré-visualizar sem gravar.

### `Nenhum registro encontrado`

`create` e `filter` não criam CSV vazio. Gere o JSON com pelo menos um registro
ou reduza o filtro; `validate` também reporta erro para entrada vazia.

### `O arquivo de relatório já existe`

Use outro caminho ou `--force` após autorização. Com `--force`, o script cria
um `.bak` do relatório antes de sobrescrever. O caminho do relatório não pode ser
igual à entrada ou à saída; nesse caso, o comando falha sem gravar nada.

### `Linha N tem X colunas, mas o cabeçalho tem Y`

O CSV tem células extras em alguma linha. O script não trunca mais: corrija a
linha ou o cabeçalho e rode de novo. Linhas com menos células são completadas com
vazio, mas contadas em `ragged_rows`.

### Células começando com `=`, `+`, `-` ou `@`

O CSV gerado pela skill prefixa fórmulas com apóstrofo para o Excel tratar como
texto. Telefones válidos em coluna de telefone (`+55 ...`) ficam sem apóstrofo;
`+SUM(A1)` continua protegido. O XLSX grava o valor normal como texto. No Excel
o apóstrofo não aparece; não remova a proteção.

### `Nenhuma coluna ... reconhecida`

O CSV existente não tem cabeçalhos reconhecíveis. Rode:

```bash
python "<skill_dir>/scripts/process_csv.py" inspect --input "arquivo.csv"
```

Mostre os cabeçalhos ao usuário e peça o mapeamento. Depois:

```bash
python "<skill_dir>/scripts/process_csv.py" merge \
  --input novos.json --into "arquivo.csv" \
  --map clinica="Nome Fantasia" --map cidade="Município"
```

Nunca adivinhe um mapeamento.

### `Coluna 'X' não encontrada`

O nome passado em `--map` não existe no arquivo. Copie o cabeçalho exatamente
como o `inspect` mostrou (acentos e espaços contam).

### `Arquivo de entrada não encontrado`

Confira o caminho e as aspas. No PowerShell, caminhos com espaço precisam de
aspas: `--input "C:\Users\val\Minha Pasta\registros.json"`.

### `JSON inválido` ou `JSONL inválido`

O arquivo precisa ser um array JSON de objetos. Valide com:

```bash
python -c "import json;json.load(open('clinic-finder-tmp/records.json',encoding='utf-8'))"
```

No JSONL, cada linha é um objeto. Vírgula sobrando, aspas simples e comentários
não são aceitos.

### `CSV vazio` ou `CSV sem cabeçalho`

O arquivo está vazio, truncado ou só tem linhas em branco. Reexporte a fonte ou
peça outro arquivo ao usuário.

### `Formato de entrada não suportado`

Use `.json`, `.jsonl`, `.ndjson`, `.csv` ou `.tsv`. Para outro formato, converta
antes com a biblioteca adequada e avise o usuário.

## Resultados do `filter`

### Nada no arquivo de confirmados

- A cidade/estado foi escrita de forma diferente da fonte? O filtro ignora
  acentos, mas não abreviações que não estão no dicionário.
- O endereço não tem cidade nem bairro em segmento separado? Sem esses campos,
  o registro vai para `nao_verificados` em vez de ser adivinhado.
- `--location "Boa Viagem, Recife"` interpreta duas partes como bairro + cidade.
  Para cidade + estado use `"Recife, PE"`; em caso de dúvida, use as flags.

### Tudo caiu em `fora_da_regiao`

Provavelmente o país ou estado pedido não bate com o campo publicado. Confira o
resumo (`outside_samples`) e ajuste o `--location`. Lembre que país divergente
sempre vai para fora da região.

### O arquivo `nao_verificados` não foi criado

O script só cria arquivos com registros. Se a lista estiver vazia, o campo
correspondente aparece como `null` no resumo.

## Resultados do `validate`

### Saída 3 sem erro visível no CSV

Leia o JSON: `error_count` e `warning_count` mostram o que falhou. Com
`--strict`, avisos também derrubam a validação. Abra o `--report` para ver a
linha e o campo.

### Avisos que não podem ser corrigidos

Não invente dados. Corrija o que a fonte permite e relate o restante por
categoria. Fonte ausente é **erro**, não aviso: o registro precisa ser corrigido
ou removido, não entregue sem rastreabilidade.

## Dados e encoding

### Acentos errados no Excel

A saída é UTF-8 com BOM justamente para abrir no Excel. Se o programa importar
como ANSI, escolha UTF-8 na importação. Arquivos de entrada em `cp1252` são
lidos automaticamente.

### Duplicata que não foi removida

O script só remove duplicata exata com sinais compatíveis: nome + endereço,
nome + telefone + mesma fonte sem endereços conflitantes, site + endereço ou
site + nome sem endereço. Telefone + endereço sem nome igual, mesmo nome +
telefone com fonte diferente/ausente, e mesmo nome + telefone com endereços
diferentes ficam como suspeitos. Duplicata suspeita é mantida e listada em
`suspected_duplicates`. Endereços com números diferentes (`500` e `5000`) não
são iguais. Se a linha antiga não tem endereço, a dúvida vai para o arquivo de
suspeitos (`--suspects`), sem descartar a antiga nem duplicar a nova.

### Duplicata removida que deveria ficar

Mesma clínica com o mesmo endereço é a mesma unidade. Se for uma filial, o
endereço precisa ser diferente na fonte. Não force a remoção manualmente.

### O CSV existente ganhou colunas demais

O merge atual preserva exatamente as colunas visíveis existentes. Endereço,
tipo, status e WhatsApp ficam no `_master.csv`; não use `--add-*columns`. Se um
comando antigo adicionou colunas, remova-as da planilha visível e mantenha os
dados no mestre.

## WhatsApp e XLSX

### `whatsapp_confirmado` não fica verde no CSV

CSV não guarda cor de célula. O CSV mostra o status (`sim`, `nao`,
`nao_verificado`); para o verde, gere o XLSX:

```bash
python "<skill_dir>/scripts/export_xlsx.py" \
  --input "clinicas.csv" --master "clinicas_master.csv" \
  --output "clinicas.xlsx"
```

Se aparecer erro de `openpyxl`, ele é opcional. O gerador interno
(`scripts/xlsx_writer.py`) cria a mesma planilha sem instalar nada. Se quiser o
gerador principal, peça autorização e instale com
`python -m pip install openpyxl`. Se o XLSX original estiver aberto no Excel,
procure a versão `_2.xlsx` gerada automaticamente.

### Posso confirmar se o número realmente tem WhatsApp?

Só até onde a fonte pública mostra. `sim` exige link `wa.me`/
`api.whatsapp.com`; não é verificação de conta. Não faça login no WhatsApp, não
envie mensagem e não use API de terceiros para testar o número.

## Ferramentas e fontes

### Nenhuma ferramenta de pesquisa disponível

A skill não instala nada sozinha. Diga ao usuário o que habilitar (busca web,
MCP de navegador ou Playwright) e pare antes de gerar um CSV vazio.

### Fonte bloqueada, login ou CAPTCHA

Registre o motivo e siga para outra fonte. Não tente contornar. Se todas as
fontes bloquearem, explique e não entregue dados inventados.

### Configuração de MCP em outro agente

MCP configurado no Claude Code não aparece no OpenCode, e vice-versa. Detecte
as ferramentas da sessão atual; não peça para reconfigurar o que já funciona.

## Ambiente

- Python 3.9+; sem dependências externas para os scripts.
- No Windows, use `python` (ou `py`) e aspas nos caminhos.
- Quebras de linha e acentos não precisam de configuração extra.
- Execute os comandos a partir da raiz do projeto para os caminhos relativos
  funcionarem; use `-m unittest discover -s tests` para rodar os testes.
