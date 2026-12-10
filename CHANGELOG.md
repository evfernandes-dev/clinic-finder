# Changelog

Todas as mudanças relevantes deste projeto são registradas aqui. O formato segue
o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa
versionamento semântico.

## [2.3.0] - 2026-12-10

### Adicionado

- O XLSX visual passou a ter larguras compactas, cabeçalho preto, domínios em
  link azul e telefone verde com fundo, borda e negrito, no modelo da planilha
  de prospecção.
- Gerador XLSX interno usando só a biblioteca padrão (`scripts/xlsx_writer.py`).
  `openpyxl` virou opcional: se não existir, o XLSX é gerado do mesmo jeito.
- `create`, `merge` e `update` sempre gravam o XLSX ao lado do CSV visível. Se
  o arquivo já existir, ele é regravado com cópia `.bak`.
- Se o XLSX original estiver aberto no Excel e não puder ser sobrescrito, a
  skill gera uma versão alternativa (`_2.xlsx`) em vez de falhar.

### Corrigido

- `update --visible-output` sem `--visible` retorna erro claro, sem traceback.
- CSV com células extras vazias no fim da linha é aceito (o Excel costuma
  acrescentar separadores sobrando).
- Evidências negativas de WhatsApp ("não temos WhatsApp", "desativado",
  "indisponível") não confirmam mais o número.
- `whatsapp_confirmado`, `tipo` e `status_ativo` são normalizados para
  minúsculo na saída.
- `export_xlsx --dry-run` apenas avisa quando o XLSX já existe, em vez de
  falhar.

## [2.2.1] - 2026-12-07

### Alterado

- Ao final da busca, a skill abre o XLSX automaticamente quando há interface
  gráfica, para o usuário ver os telefones verdes sem passo extra.

## [2.2.0] - 2026-12-07

### Adicionado

- `create`, `merge` e `update` geram automaticamente o XLSX visual ao lado do
  CSV: domínios em link azul e telefone verde. O CSV continua como cópia de
  dados com as URLs completas.

## [2.1.1] - 2026-12-07

### Corrigido

- `create` e `filter` aceitam `--delimiter ";"`; no Excel pt-BR o CSV abre em
  colunas em vez de ficar tudo na coluna A. O XLSX continua sendo a versão
  visual com domínios, links azuis e WhatsApp verde.

## [2.1.0] - 2026-12-07

### Alterado

- Modo one-shot: o usuário informa o local e a skill roda pesquisa, filtro,
  validação, CSV visível/mestre e XLSX sem pedir confirmação. Local incompleto
  assume a capital do estado (ex.: "Centro da Bahia" = Centro, Salvador, BA).
- O XLSX com domínios, links azuis e WhatsApp verde passa a ser saída padrão,
  sempre gerada depois do CSV visível.

## [2.0.2] - 2026-12-07

### Corrigido

- Linha antiga sem endereço, mesmo nome e telefone, não é duplicada no merge
  visível nem no mestre; o registro completo vai para o arquivo de suspeitos.
  Filiais com endereços conhecidos diferentes continuam preservadas.
- Importação XLSX reconhece `=HYPERLINK("https://...","domínio")` e recupera a
  URL completa, inclusive com o telefone verde.

## [2.0.1] - 2026-12-07

### Corrigido

- WhatsApp `sim` aceita link `wa.me`/`api.whatsapp.com` ou texto expresso da
  fonte; a evidência fica em `whatsapp_evidencia` e, sem ela, o status vira
  `nao_verificado`.
- `create`, `merge` e `update` retiram páginas de resultados de busca da
  planilha, listam no relatório e salvam o registro completo na quarentena.
- `google.com/maps/search` é rejeitado como fonte; ficha
  `google.com/maps/place/...` continua válida.
- `--states` guarda o hash do JSON e reprocessa estados quando o arquivo muda,
  com `.bak` antes de sobrescrever.
- XLSX mostra fonte/Instagram/LinkedIn como domínio em link azul sublinhado,
  mantendo a URL completa no CSV.
- Linha antiga com fonte/rede só domínio ou vazia não é duplicada pelo merge;
  o update troca o domínio pelo endereço completo com backup, e o XLSX atual
  pode ser importado preservando links e telefones verdes.

## [2.0.0] - 2026-12-07

### Adicionado

- Planilha visível de 7 colunas e CSV mestre separado com endereço, tipo,
  status, data de verificação e WhatsApp.
- `update` para preencher somente campos vazios, com `--dry-run`, backup e
  proteção contra linhas ambíguas.
- Filtro por especialidade e tipo; `filter --states` com progresso retomável.
- Suspeitos de filial em arquivo próprio, sem descartar a linha antiga nem
  duplicar a nova.
- XLSX com cabeçalho preto e telefone verde lido do mestre.
- Validação de Instagram/LinkedIn, rejeição de página de busca como fonte e
  saneamento de WhatsApp sem evidência.

## [1.2.3] - 2026-12-07

### Corrigido

- Telefones válidos com `+55` não recebem mais apóstrofo no CSV; fórmulas como
  `+SUM(A1)` continuam neutralizadas.
- `filter --force` cria `.bak` de cada CSV de saída existente.
- Lista vazia não gera CSV: `create`/`filter` retornam erro e `validate`
  reporta erro de entrada vazia.
- Registro sem `url_fonte` agora é erro no `validate`, não apenas aviso.

## [1.2.2] - 2026-12-07

### Corrigido

- `endereco` agora faz parte do modelo compacto, preservando filiais no fluxo
  `filter -> create -> merge`.
- Deduplicação em CSV antigo sem endereço: nome + telefone + mesma fonte é
  duplicata; fonte diferente é suspeita, sem apagar filiais.
- Merge idempotente: rodar o mesmo merge duas vezes não duplica a segunda.
- `--report` não sobrescreve arquivo existente sem `--force`, cria `.bak` e
  rejeita caminho igual à entrada ou à saída.
- Células iniciadas por `=`, `+`, `-` ou `@` são neutralizadas no CSV e gravadas
  como texto no XLSX; telefones com `+55` continuam corretos.
- Linha com mais células que o cabeçalho gera erro claro em vez de descartar a
  célula extra.
- CI do Ubuntu usa `ubuntu-24.04` para manter Python 3.9 disponível.

## [1.2.1] - 2026-12-07

### Corrigido

- Deduplicação não remove mais duas clínicas de nomes diferentes só porque
  compartilham telefone e endereço; esse caso vira suspeito.
- `500` e `5000` não são mais tratados como o mesmo número de endereço.
- Mesmo nome + mesmo telefone com endereços conflitantes vira suspeito, para
  preservar filiais.

### Adicionado

- `merge --add-compact-columns`: adiciona apenas as colunas do modelo compacto
  ao CSV existente, sem inflar a planilha com as 15 colunas internas.
- Testes de regressão em `tests/test_dedup_regressions.py` e no merge compacto.

## [1.2.0] - 2026-12-07

### Adicionado

- Modelo compacto de CSV:
  `clinica, telefone, whatsapp_confirmado, email, fonte, instagram, linkedin`.
- Campos `instagram`, `linkedin` e `whatsapp_confirmado` no JSON e nos
  sinônimos de cabeçalho.
- `whatsapp_confirmado`: `sim` só com evidência pública de WhatsApp (`wa.me`),
  sem login, mensagem ou API de terceiros.
- `scripts/export_xlsx.py`: XLSX opcional com telefone e status em verde para
  WhatsApp confirmado; usa `openpyxl` somente quando solicitado.
- Opção `--full` em `create` e `filter` para exportar as 15 colunas internas.
- `--map` aceita os nomes de saída `clinica` e `fonte` e rejeita duas colunas
  de destino iguais.

### Alterado

- `create` e `filter` agora gravam o modelo compacto de 7 colunas por padrão.
- `SKILL.md`, `README.md`, `references/csv-format.md`,
  `references/research-playbook.md` e `examples/records_exemplo.json`
  atualizados para o novo modelo.
- O JSON continua usando `nome_clinica` e `url_fonte` internamente; eles são
  exportados como `clinica` e `fonte`.

## [1.1.0] - 2026-12-07

### Adicionado

- `process_csv.py filter`: filtro geográfico real com três saídas
  (`*_confirmados.csv`, `*_fora_da_regiao.csv`, `*_nao_verificados.csv`),
  relatório de classificação e modo `--dry-run`.
- `scripts/locate.py`: parser de localização, dicionário de UF/estados
  brasileiros, códigos dos EUA, sinônimos de país e classificação por região.
- `process_csv.py validate`: validação de registros com severidades, completude
  por coluna, nota geral, detecção de duplicatas e relatório em CSV. Código de
  saída `3` quando a validação reprova.
- `scripts/validation.py`: checagens de URL, e-mail, telefone, localização e
  consistência de UF.
- `references/research-playbook.md`: fontes por país, modelos de busca,
  verificação, sinais de alerta e critério de parada.
- `references/troubleshooting.md`: erros de script, dados, ferramentas e
  ambiente, com como recuperar.
- `examples/records_exemplo.json`: dados fictícios para demonstrar o fluxo.
- `tests/test_filter.py`, `tests/test_validate.py`, `tests/test_cli.py` e
  `tests/test_skill_metadata.py`.
- CI em GitHub Actions (Linux e Windows; Python 3.9, 3.12 e 3.13), configuração
  do Ruff, `requirements-dev.txt`, `CONTRIBUTING.md` e este changelog.

### Alterado

- `SKILL.md` reestruturado em fluxo único (confirmar → detectar ferramentas →
  pesquisar → gravar → filtrar → validar → exportar → reportar), com regras de
  localização, portão de qualidade e referências progressivas.
- `README.md` reescrito com badges, demonstração, instalação por agente,
  comandos, saídas, limitações e desenvolvimento.
- `references/csv-format.md` atualizado com filtro, validação e códigos de saída.
- `process_csv.py` aceita `--city/--state/--country/--neighborhood` além de
  `--location`, e organiza os subcomandos em uma CLI única.

### Corrigido

- Comparação de localidade não confunde mais UF (`PE`) com código de país
  (`PE` = Peru).
- Caminhos com acento e espaços são tratados corretamente nas saídas.
- Linhas longas, imports duplicados e avisos do Ruff eliminados.

## [1.0.0] - 2026-12-07

### Adicionado

- Versão inicial da skill: pesquisa de clínicas, CSV UTF-8 com BOM,
  deduplicação conservadora, `create`, `merge`, `inspect` e testes com
  `unittest`.
