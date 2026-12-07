# Formato CSV

## Colunas padrão

| Coluna | Conteúdo | Exemplo |
| --- | --- | --- |
| `nome_clinica` | Nome público do estabelecimento | Clínica São João |
| `especialidade` | Especialidade(s) publicada(s) | Clínica médica |
| `endereco` | Logradouro e número | Rua das Flores, 123 |
| `bairro` | Bairro | Boa Viagem |
| `cidade` | Cidade | Recife |
| `estado` | Estado, província ou UF | PE |
| `pais` | País | Brasil |
| `telefone` | Telefone fixo ou geral | (81) 3333-4444 |
| `whatsapp` | WhatsApp somente quando publicado | (81) 99999-8888 |
| `email` | E-mail público | contato@exemplo.com |
| `site` | Site próprio da clínica | https://exemplo.com |
| `url_fonte` | Página pública de onde o registro foi extraído | https://diretorio.exemplo/clinica |

Campos ausentes ficam vazios. Nunca preencha por inferência. `url_fonte` deve ser a URL exata da fonte consultada.

## Codificação e dialeto

- Saída padrão: UTF-8 com BOM (`utf-8-sig`), separador vírgula, quebra de linha CRLF.
- CSV existente: o separador, o cabeçalho e a ordem dos registros são preservados.
- Vírgulas, aspas, quebras de linha e acentos são escapados pelo módulo `csv` do Python.
- Se o arquivo existente tiver colunas desconhecidas, elas são preservadas; novos registros recebem vazio nelas.
- Se nenhuma coluna existente for reconhecida, o script falha e pede mapeamento manual (`--map campo="Coluna"`).

## Sinônimos de cabeçalho reconhecidos

O mapeamento ignora maiúsculas, acentos e pontuação. Exemplos:

- `nome_clinica`: nome, nome da clínica, clínica, estabelecimento, name, clinic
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
- `url_fonte`: fonte, source, url_fonte, link da fonte

## Deduplicação

Duplicata exata removida quando há dois sinais fortes, por exemplo:

- mesmo nome normalizado + mesmo endereço
- mesmo nome normalizado + mesmo telefone
- mesmo telefone + mesmo endereço
- mesmo site da clínica + mesmo endereço

Filiais/unidades com o mesmo nome e endereços diferentes são preservadas. Casos duvidosos são mantidos e listados como suspeitos:

- mesmo nome na mesma cidade
- mesmo telefone com endereços diferentes
- mesmo endereço com nomes diferentes
- nomes muito semelhantes na mesma cidade

Telefones são normalizados para dígitos; prefixo de país 55 e zero de tronco são removidos. Sites ignoram esquema, `www`, barra final e query string. Endereços ignoram acentos, pontuação, CEP e abreviações comuns (`r.`, `av.`, `al.`).

## Modos dos scripts

```bash
# Novo CSV a partir de JSON (lista de objetos)
python scripts/process_csv.py create --input records.json --output clinicas_recife.csv

# Inspecionar um CSV existente
python scripts/process_csv.py inspect --input clinicas_existentes.csv

# Adicionar somente novos registros (saída: clinicas_existentes_atualizado.csv)
python scripts/process_csv.py merge --input records.json --into clinicas_existentes.csv

# Mapeamento manual quando o cabeçalho não é reconhecido
python scripts/process_csv.py merge --input records.json --into existente.csv --map nome_clinica="Nome Fantasia" --map cidade="Município"

# Deduplicar um CSV mantendo todas as colunas originais
python scripts/deduplicate.py --input clinicas.csv --report suspeitos.csv

# Pré-visualizar sem gravar
python scripts/process_csv.py merge --input records.json --into existente.csv --dry-run
```

`--force` só deve ser usado após autorização explícita do usuário; antes de sobrescrever, o script cria um backup `.bak`.
