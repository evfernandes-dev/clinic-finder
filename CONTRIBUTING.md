# Como contribuir

Obrigado pelo interesse. Este repositório é uma Agent Skill e um conjunto de
scripts cujo fluxo CSV não tem dependências de runtime. O `export_xlsx.py`
opcional usa `openpyxl`.

## Antes de abrir um PR

1. Abra uma issue descrevendo o problema ou a melhoria, quando fizer sentido.
2. Rode os testes e o lint:

```bash
python -m unittest discover -s tests -v
python -m pip install -r requirements-dev.txt
ruff check scripts tests
```

3. Adicione ou atualize testes para qualquer mudança de comportamento.
4. Mantenha compatibilidade com Python 3.9+. O fluxo CSV não deve ganhar
   dependências externas; `export_xlsx.py` pode usar `openpyxl` porque é
   opcional.

## Regras do projeto

- Nada de dados reais de pacientes ou de clínicas em testes, exemplos ou issues.
  Use dados fictícios e domínios `.example`.
- Não adicione login, CAPTCHA, scraping agressivo ou qualquer forma de contornar
  proteção de site.
- A saída padrão continua sendo UTF-8 com BOM e vírgula, e arquivos existentes
  continuam preservados.
- `--force` continua exigindo autorização explícita do usuário; nunca remova
  essa proteção.
- Mudanças de comportamento em `filter`, `validate`, `merge` ou deduplicação
  precisam de teste e de nota no `CHANGELOG.md`.

## Estilo

- Python 3.9, Ruff com as regras do `pyproject.toml`, 88 colunas.
- Mensagens de erro em português; `SKILL.md` em inglês para melhor descoberta
  pelo modelo, com exemplos em português.
- Documentação em português, exceto o corpo da skill.
- Commits no formato convencional: `feat:`, `fix:`, `docs:`, `test:`,
  `chore:`.

## Ao editar a skill

`SKILL.md` deve continuar enxuto (menos de ~400 linhas) e mandar os detalhes para
`references/`. O teste `tests/test_skill_metadata.py` verifica o frontmatter e a
existência dos arquivos referenciados.
