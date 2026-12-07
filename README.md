# clinic-finder
Encontra clínicas, consultórios, hospitais, UBS e laboratórios com dados
públicos e gera CSV/XLSX. A pesquisa é feita pelo agente; a skill organiza,
filtra, valida e exporta.
## O que faz
- Busca por estado, cidade, bairro, especialidade e tipo.
- Gera uma planilha visível e um CSV mestre separado.
- Importa para uma planilha existente sem criar colunas visíveis.
- Confirma WhatsApp apenas por `wa.me` ou indicação expressa da fonte.
- Marca o telefone em verde no XLSX quando o mestre diz `sim`.
- Registra suspeitos de filial/duplicata para revisão manual.
## O que precisa
- Python 3.9 ou mais novo (sem dependências obrigatórias).
- `openpyxl` só para gerar XLSX: `python -m pip install openpyxl`.
- Uma ferramenta de busca no agente (web search, MCP ou navegador).
## Instalação
Claude Code:
```bash
git clone https://github.com/evfernandes-dev/clinic-finder.git ~/.claude/skills/clinic-finder
```
OpenCode:
```bash
git clone https://github.com/evfernandes-dev/clinic-finder.git ~/.config/opencode/skills/clinic-finder
```

Reinicie o agente e peça: “use a skill clinic-finder”. As instruções estão em `SKILL.md`.
## Exemplos de pedido
### 1. Planilha nova
Peça para pesquisar as clínicas e salvar o JSON. Depois:

```bash
python scripts/process_csv.py create --input clinicas.json --output planilha.csv --master planilha_master.csv
python scripts/export_xlsx.py --input planilha.csv --master planilha_master.csv --output planilha.xlsx
```
### 2. Adicionar a uma planilha existente
```bash
python scripts/process_csv.py merge --input novas.json --into planilha.csv --master planilha_master.csv --output planilha_atualizada.csv --master-output planilha_atualizada_master.csv
```
Para preencher campos vazios, sem sobrescrever:
```bash
python scripts/process_csv.py update --master planilha_master.csv --input novas.json --visible planilha.csv --master-output planilha_master_atualizado.csv --visible-output planilha_atualizada.csv --dry-run
```
### 3. Vários estados, um por vez
```bash
python scripts/process_csv.py filter --input todas.json --states SP,BA,RS --progress progresso.json --output-dir por_estado
```

Rode de novo para retomar; se o JSON mudar, os estados são reprocessados com `.bak`.

Para importar um XLSX existente, recuperando links (inclusive `=HYPERLINK`) e telefones verdes:

```bash
python scripts/import_xlsx.py --input planilha.xlsx --output importado.csv --master importado_master.csv
```

## Colunas

Planilha visível, exatamente:

`clinica, telefone, email, fonte, instagram, linkedin, observacao`

O CSV mestre guarda também:

`endereco, bairro, cidade, estado, pais, especialidade, tipo, status_ativo, verificado_em, whatsapp_confirmado, whatsapp_evidencia, whatsapp, site`

O mestre é a fonte da deduplicação, do filtro e do verde no XLSX. Linha antiga sem endereço e mesmo telefone vai para suspeitos, sem duplicar.
No XLSX, fonte/Instagram/LinkedIn mostram só o domínio, em link azul; o CSV mantém a URL completa.
## Limitações

- Não tem busca própria: depende da ferramenta do agente.
- Sites podem bloquear, mudar ou estar desatualizados.
- Não garante encontrar todas as clínicas.
- Não prova que o WhatsApp existe; confirma apenas evidência pública.
- Redes sociais podem não ser conferíveis.
- CSV não guarda cor; o verde só existe no XLSX.
- Deduplicação pode exigir revisão manual.
- Confira os dados antes de usar.
