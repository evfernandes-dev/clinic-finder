# clinic-finder

Skill no padrão Agent Skills para pesquisar clínicas públicas em **qualquer localização** e gerar ou atualizar um CSV. A localização é sempre informada na conversa.

## Como funciona

1. Você diz onde pesquisar (ex.: "Encontre clínicas em Boa Viagem, Recife").
2. O agente pesquisa fontes públicas com as ferramentas disponíveis: busca web, MCP de navegador ou Playwright.
3. Os resultados são filtrados pela localização, deduplicados e exportados em CSV UTF-8 com BOM.
4. Se você indicar um CSV existente, apenas registros novos são adicionados em `<arquivo>_atualizado.csv`; o original não é alterado.

Exemplos:

- `Encontre clínicas em Recife, Pernambuco.`
- `Encontre clínicas em Boa Viagem, Recife e salve em clinicas.csv.`
- `Adicione novas clínicas de Lisboa ao arquivo clinicas.csv.`

## Instalação

Requisitos: Python 3.9+ e um agente com busca web, MCP de navegador ou Playwright. Nenhuma dependência Python externa é necessária.

### Claude Code

Instale no projeto (`.claude/skills/`) ou pessoalmente (`~/.claude/skills/`):

```bash
mkdir -p .claude/skills
git clone https://github.com/evfernandes-dev/clinic-finder.git .claude/skills/clinic-finder
```

Windows PowerShell:

```powershell
New-Item -ItemType Directory -Force .claude\skills | Out-Null
git clone https://github.com/evfernandes-dev/clinic-finder.git .claude\skills\clinic-finder
```

Reinicie o Claude Code. A skill será descoberta automaticamente.

### OpenCode

Instale no projeto (`.opencode/skills/`) ou globalmente (`~/.config/opencode/skills/`):

```bash
mkdir -p .opencode/skills
git clone https://github.com/evfernandes-dev/clinic-finder.git .opencode/skills/clinic-finder
```

Windows PowerShell:

```powershell
New-Item -ItemType Directory -Force .opencode\skills | Out-Null
git clone https://github.com/evfernandes-dev/clinic-finder.git .opencode\skills\clinic-finder
```

Reinicie o OpenCode. O OpenCode também carrega skills de `~/.claude/skills/`.

## MCP e Playwright (opcional)

A skill usa o que estiver disponível e não exige configuração a cada execução. Busca web nativa já é suficiente para começar; navegador é opcional.

Cada agente tem configuração própria. Configurar MCP no Claude Code **não** configura o OpenCode, e vice-versa.

Claude Code (Playwright MCP):

```bash
claude mcp add playwright -- npx -y @playwright/mcp
```

OpenCode (`opencode.json`):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "playwright": {
      "type": "local",
      "command": ["npx", "-y", "@playwright/mcp"],
      "enabled": true
    }
  }
}
```

Não instale MCPs, navegadores ou pacotes sem autorização.

## CSV

Colunas: `nome_clinica, especialidade, endereco, bairro, cidade, estado, pais, telefone, whatsapp, email, site, url_fonte`.

- Arquivo novo: UTF-8 com BOM, vírgula, CRLF (compatível com Excel).
- Arquivo existente: separador, cabeçalho, ordem e registros antigos preservados; a saída padrão é uma cópia `_atualizado.csv`.
- Campos não encontrados ficam vazios. `url_fonte` guarda a origem de cada registro.
- Duplicatas exatas são removidas; duplicatas suspeitas são mantidas e sinalizadas.

## Testes

```bash
python -m unittest discover -s tests -v
```

Sem dependências externas. Os testes usam somente dados fictícios.

## Limitações

- Os resultados dependem de fontes públicas acessíveis e podem ser parciais.
- Google Maps, Doctoralia e similares podem bloquear o acesso; a skill não contorna CAPTCHA, login ou proteção anti-bot.
- Campos não publicados não são inventados.
- A qualidade do filtro geográfico depende dos endereços publicados.
- A skill não faz agendamentos, contatos ou coleta de dados de pacientes.

## Licença

MIT. Veja [LICENSE](LICENSE).
