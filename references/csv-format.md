# Formato CSV

## Modelo final (8 colunas)

| Coluna | Conteúdo | Exemplo |
| --- | --- | --- |
| `clinica` | Nome público do estabelecimento | Clínica São João |
| `telefone` | Telefone fixo ou geral | (81) 3333-4444 |
| `whatsapp_confirmado` | `sim`, `nao`, `nao_verificado` ou vazio | sim |
| `email` | E-mail público | contato@exemplo.com |
| `fonte` | URL exata da página pública consultada | https://diretorio.exemplo/clinica |
| `instagram` | URL do perfil público no Instagram | https://instagram.com/clinica |
| `linkedin` | URL do perfil público no LinkedIn | https://linkedin.com/company/clinica |
| `endereco` | Logradouro e número publicados | Rua das Flores, 123 |

Campos ausentes ficam vazios. Nunca preencha por inferência. `fonte` deve ser a
URL exata da fonte consultada, não a página inicial do diretório. `instagram` e
`linkedin` só entram quando o perfil público é exibido na fonte.

Esse é o formato padrão de `create` e `filter`. O comando `merge` preserva o
cabeçalho do CSV existente; se ele já tiver o modelo compacto, a saída continua
no modelo compacto.

## WhatsApp confirmado

`whatsapp_confirmado` não é uma verificação de conta no WhatsApp. É a evidência
publicada na fonte:

- `sim`: a página diz "WhatsApp" ou oferece link `wa.me`/`api.whatsapp.com` para
  o número.
- `nao`: a página apresenta o número apenas como telefone ou diz que não é
  WhatsApp.
- `nao_verificado`: existe telefone, mas não há evidência de WhatsApp.
- vazio: não há telefone.

Nunca faça login no WhatsApp, envie mensagem, ligue ou use API de terceiros para
"provar" que o número existe. O CSV não guarda cor de célula; para o verde,
exporte o XLSX com `scripts/export_xlsx.py` (openpyxl opcional) ou use
formatação condicional no Excel para `whatsapp_confirmado = "sim"`.

## Campos internos do JSON

O JSON de pesquisa pode incluir também os campos usados para filtro geográfico,
deduplicação e o modo `--full`:

`nome_clinica, especialidade, endereco, bairro, cidade, estado, pais,`
`telefone, whatsapp, whatsapp_confirmado, email, site, url_fonte, instagram,`
`linkedin`

- `nome_clinica` é exportado como `clinica`.
- `url_fonte` é exportado como `fonte`.
- `endereco` é exportado no modelo compacto para preservar filiais e permitir
  merge idempotente.
- `bairro`, `cidade`, `estado` e `pais` são usados pelo comando `filter` e pela
  deduplicação; não aparecem no modelo compacto.
- `--full` exporta todas as 15 colunas internas, com os nomes internos
  (`nome_clinica`, `url_fonte` etc.).

## Codificação e dialeto

- Saída padrão: UTF-8 com BOM (`utf-8-sig`), separador vírgula, quebra de linha CRLF.
- CSV existente: o separador, o cabeçalho e a ordem dos registros são preservados.
- Vírgulas, aspas, quebras de linha e acentos são escapados pelo módulo `csv` do Python.
- Se o arquivo existente tiver colunas desconhecidas, elas são preservadas; novos registros recebem vazio nelas.
- Se nenhuma coluna existente for reconhecida, o script falha e pede mapeamento manual (`--map campo="Coluna"`).

## Segurança de saída

- `--report` não sobrescreve arquivo existente sem `--force`; com `--force`, cria
  um `.bak`. O caminho do relatório não pode ser igual à entrada ou à saída.
- `filter --force` também cria `.bak` para cada CSV de saída existente.
- Células de dados que começam com `=`, `+`, `-` ou `@` recebem um apóstrofo no
  CSV para o Excel tratá-las como texto. Exceção: telefone válido em coluna de
  telefone (`+55 (81) 99999-8888`) fica sem apóstrofo; `+SUM(A1)` continua
  protegido. O XLSX grava o valor normal como texto.
- Linha com mais células que o cabeçalho gera `CsvFormatError` com o número da
  linha; não há truncamento silencioso. Linha com menos células é completada com
  vazio e contada em `ragged_rows`.
- Entrada vazia não cria CSV; `create` e `filter` retornam erro, e `validate`
  reporta erro de registro vazio. Registro sem `url_fonte` é erro no `validate`.

## Sinônimos de cabeçalho reconhecidos

O mapeamento ignora maiúsculas, acentos e pontuação. Exemplos:

- `nome_clinica` (exportado como `clinica`): nome, nome da clínica, clínica, estabelecimento, name, clinic
- `especialidade`: especialidade, especialidades, specialty, area
- `endereco`: endereço, address, logradouro, endereco completo
- `bairro`: bairro, neighborhood, district
- `cidade`: cidade, city, município
- `estado`: estado, state, UF, província
- `pais`: país, country
- `telefone`: telefone, fone, tel, phone
- `whatsapp`: whatsapp, whats
- `email`: email, e-mail, correio eletrônico
- `site`: site, website, homepage, url do site
- `url_fonte` (exportado como `fonte`): fonte, source, url_fonte, link da fonte
- `instagram`: instagram, insta, instagram_url, perfil_instagram
- `linkedin`: linkedin, linked_in, linkedin_url, perfil_linkedin
- `whatsapp_confirmado`: whatsapp_confirmado, whatsapp_verificado,
  whatsapp_status, status_whatsapp, confirmacao_whatsapp

## Deduplicação

Duplicata exata removida somente quando há dois sinais fortes e compatíveis:

- mesmo nome normalizado + mesmo endereço
- mesmo nome normalizado + mesmo telefone + mesma fonte, desde que os endereços
  não conflitem (inclusive quando o CSV antigo não tem endereço)
- mesmo site da clínica + mesmo endereço
- mesmo site + mesmo nome, sem endereço nos dois registros

Filiais/unidades com o mesmo nome e endereços diferentes são preservadas, mesmo
que compartilhem telefone. Casos duvidosos são mantidos e listados como
suspeitos:

- mesmo nome na mesma cidade
- mesmo nome + telefone com fonte diferente ou ausente
- mesmo telefone com endereços diferentes (possível filial)
- mesmo endereço com nomes diferentes (possível compartilhamento)
- telefone + endereço sem nome igual
- nomes muito semelhantes na mesma cidade

Telefones são normalizados para dígitos; prefixo de país 55 e zero de tronco são removidos. Sites ignoram esquema, `www`, barra final e query string. Endereços ignoram acentos, pontuação, CEP e abreviações comuns (`r.`, `av.`, `al.`). A comparação de endereço respeita limite de palavra: `500` não casa com `5000`.

Com `endereco` no modelo compacto, filiais com o mesmo nome e telefone continuam
distinguíveis. Se o CSV antigo não tiver endereço, nome + telefone só é duplicata
quando a fonte também é a mesma; fonte diferente mantém a linha como suspeita.
Isso evita readicionar a mesma clínica em merges repetidos sem apagar filiais.

## Modos dos scripts

```bash
# Novo CSV no modelo compacto
python scripts/process_csv.py create --input records.json --output clinicas_recife.csv

# Novo CSV com todas as colunas internas
python scripts/process_csv.py create --input records.json --output clinicas_recife_full.csv --full

# Separar por localização (saídas no modelo compacto)
python scripts/process_csv.py filter \
  --input records.json \
  --location "Boa Viagem, Recife, PE, Brasil" \
  --output-dir .

# Validar antes de entregar
python scripts/process_csv.py validate --input clinicas_recife.csv

# Inspecionar um CSV existente
python scripts/process_csv.py inspect --input clinicas_existentes.csv

# Adicionar somente novos registros (saída: clinicas_existentes_atualizado.csv)
python scripts/process_csv.py merge --input records.json --into clinicas_existentes.csv

# Adicionar só a coluna whatsapp_confirmado ao modelo compacto existente
python scripts/process_csv.py merge --input records.json --into clinicas_existentes.csv \
  --add-compact-columns

# Mapeamento manual quando o cabeçalho não é reconhecido
python scripts/process_csv.py merge --input records.json --into existente.csv \
  --map clinica="Nome Fantasia" --map cidade="Município"

# Gerar XLSX com as linhas de WhatsApp confirmado em verde
python scripts/export_xlsx.py --input clinicas.csv --output clinicas.xlsx

# Deduplicar um CSV mantendo todas as colunas originais
python scripts/deduplicate.py --input clinicas.csv --report suspeitos.csv

# Pré-visualizar sem gravar
python scripts/process_csv.py merge --input records.json --into existente.csv --dry-run
```

`--force` só deve ser usado após autorização explícita do usuário; antes de
sobrescrever, o script cria um backup `.bak`.

O `filter` grava somente os conjuntos não vazios:

- `clinicas_<local>_confirmados.csv`
- `clinicas_<local>_fora_da_regiao.csv`
- `clinicas_<local>_nao_verificados.csv`

O `validate` retorna código `0` quando não há erros, `3` quando há erros (ou
avisos com `--strict`) e `2` para erro de uso/arquivo. O relatório opcional
(`--report`) lista índice, severidade, campo e mensagem.
