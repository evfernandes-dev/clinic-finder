# clinic-finder

Acha clínicas com dados públicos e entrega uma planilha pronta pra usar, com o
WhatsApp conferido na fonte. Você pede em português normal; a skill pesquisa,
filtra, valida e salva os arquivos sozinha.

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
