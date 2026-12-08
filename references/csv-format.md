# Formato CSV

## Planilha visível (7 colunas)

| Coluna | Conteúdo | Exemplo |
| --- | --- | --- |
| `clinica` | Nome público do estabelecimento | Clínica São João |
| `telefone` | Telefone fixo ou geral | (81) 3333-4444 |
| `email` | E-mail público | contato@exemplo.com |
| `fonte` | URL exata da página de detalhe | https://clinica.exemplo/contato |
| `instagram` | URL do perfil público | https://instagram.com/clinica |
| `linkedin` | URL de empresa ou pessoa | https://linkedin.com/company/clinica |
| `observacao` | Texto curto do usuário | manter |

O CSV visível nunca recebe endereço, tipo, status ou WhatsApp. A planilha é uma
projeção do mestre; não acrescente colunas visíveis no `merge`.

## CSV mestre (19 colunas)

O mestre guarda, além das 7 colunas visíveis:
`endereco, bairro, cidade, estado, pais, especialidade, tipo, status_ativo,`
`verificado_em, whatsapp_confirmado, whatsapp_evidencia, whatsapp, site`.

- `tipo`: `clinica`, `consultorio`, `hospital`, `ubs`, `laboratorio` ou
  `nao_verificado`.
- `status_ativo`: `sim`, `nao` ou `nao_verificado`; sem site oficial/CNES,
  `nao_verificado`.
- `verificado_em`: `YYYY-MM-DD` quando a atividade foi conferida.
- O mestre é obrigatório para filtro por tipo/especialidade, deduplicação de
  filiais, `update` e verde no XLSX.

## WhatsApp confirmado

`whatsapp_confirmado` não prova que a conta existe. É a evidência pública:

- `sim`: a página oferece link `wa.me`/`api.whatsapp.com` ou diz expressamente
  que o número é WhatsApp; guarde o link/trecho em `whatsapp_evidencia`.
- `nao`: a página apresenta o número apenas como telefone ou diz que não é
  WhatsApp.
- `nao_verificado`: existe telefone, mas não há evidência.
- vazio: não há telefone.

Nunca faça login, envie mensagem, ligue ou use API de terceiros. O CSV não
guarda cor; o verde só existe no XLSX (`export_xlsx.py --master`).

## Campos internos do JSON

`nome_clinica, especialidade, endereco, bairro, cidade, estado, pais,`
`telefone, whatsapp, whatsapp_confirmado, email, site, url_fonte, instagram,`
`linkedin, tipo, status_ativo, verificado_em, observacao`

- `nome_clinica` é exportado como `clinica`; `url_fonte` como `fonte`.
- `endereco` e `cidade`/`estado` alimentam o mestre e o filtro.
- Fonte de busca (`google.com/search`, `google.com/maps/search` etc.) é
  removida da planilha, listada no relatório e preservada na quarentena.
- Domínio solto em fonte/rede antiga é substituído pelo update; o merge não
  cria linha visível duplicada quando nome/telefone não conflitam.
- `instagram` só aceita `instagram.com`; `linkedin` só `/company/` ou `/in/`.
- `url_fonte` não pode ser página de resultados de busca.

## Codificação e dialeto

- Saída padrão: UTF-8 com BOM (`utf-8-sig`), separador vírgula, quebra de linha CRLF.
- Para abrir no Excel em português, use `--delimiter ";"` em `create`/`filter`;
  o CSV abre em colunas. O XLSX é a versão visual (domínios e verde) e é
  gerado automaticamente por `create`, `merge` e `update`.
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

Com `endereco` no mestre, filiais com o mesmo nome e telefone continuam
distinguíveis. Se a linha antiga não tiver endereço, nome + telefone viram
suspeita registrada, sem descartar a antiga nem duplicar a nova. O arquivo de
suspeitos guarda o registro completo do mestre mais `motivo` e `tipo_suspeita`.

## Modos dos scripts

```bash
# Novo CSV visível + mestre
python scripts/process_csv.py create --input records.json \
  --output clinicas_recife.csv --master clinicas_recife_master.csv

# Filtrar por local, tipo e especialidade
python scripts/process_csv.py filter --input records.json \
  --state PE --city Recife --type clinica --specialty cardiologia \
  --output-dir .

# Vários estados com progresso
python scripts/process_csv.py filter --input records.json \
  --states SP,BA,RS --progress progresso.json --output-dir por_estado

# Validar
python scripts/process_csv.py validate --input clinicas_recife_master.csv

# Merge preservando as 7 colunas visíveis
python scripts/process_csv.py merge --input records.json \
  --into clinicas_existentes.csv --master clinicas_master.csv \
  --output clinicas_atualizado.csv --master-output clinicas_atualizado_master.csv

# Update só em campos vazios
python scripts/process_csv.py update --master clinicas_master.csv \
  --input records.json --visible clinicas.csv \
  --master-output clinicas_master_atualizado.csv \
  --visible-output clinicas_atualizado.csv --dry-run

# Mapeamento manual
python scripts/process_csv.py merge --input records.json --into existente.csv \
  --map clinica="Nome Fantasia" --map cidade="Município"

# XLSX com cabeçalho preto e telefone verde
python scripts/export_xlsx.py --input clinicas.csv \
  --master clinicas_master.csv --output clinicas.xlsx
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
