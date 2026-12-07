# Changelog

Todas as mudanças relevantes deste projeto são registradas aqui. O formato segue
o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa
versionamento semântico.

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
