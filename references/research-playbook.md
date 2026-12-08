# Playbook de pesquisa

Este documento orienta a etapa de pesquisa. Ele não substitui as regras de
segurança do `SKILL.md`: nada de login, formulário, CAPTCHA ou coleta de dados
de pacientes.

## Regra de ouro

Só entra no CSV o que está **publicado** e foi **lido na página**. Nome em
snippet de busca não confirma endereço; endereço em agregador não confirma
telefone; telefone na bio de rede social não confirma especialidade.

Quando duas fontes divergem, mantenha os valores da fonte oficial ou da página
mais específica e registre a divergência no resumo. Não "corrija" um dado por
suposição.

## Montagem das buscas

Combine variações de termo, especialidade e local. Exemplos em português:

- `clínica {local}`
- `clínica médica {local}`
- `consultório médico {local}`
- `clínica odontológica {local}`
- `{especialidade} {local}`
- `"endereço" clínica {local}`
- `clínica {bairro} {cidade} telefone`

Em inglês/espanhol, adapte: `clinic {location}`, `medical center {location}`,
`clínica {ubicación}`, `consultorio {ubicación}`.

Use `site:` apenas quando souber quais domínios são úteis. Evite consultas que
peçam listas prontas de terceiros: elas costumam estar desatualizadas e não têm
fonte verificável por registro.

## Hierarquia de fontes

1. **Registro oficial** (nome, endereço e natureza do estabelecimento).
2. **Site próprio da clínica** (especialidades, contato, unidades).
3. **Diretório público com página de detalhe** (Doctoralia, BoaConsulta,
   Google Business Profile, Healthgrades etc.).
4. **Perfil público em rede social** (endereço/telefone quando publicados).

Uma fonte de nível 3 ou 4 só confirma um campo se a página de detalhe mostrar o
campo. Página de categoria ("clínicas em Recife") não serve como `fonte`
(interno `url_fonte`).

## Fontes por país

### Brasil

- **CNES/DataSUS** (`cnes.datasus.gov.br`): consulta de estabelecimentos por
  município, tipo e natureza. Ótimo para nome, endereço e telefone de unidades
  públicas e privadas. O CNES inclui UBS e hospitais: se o usuário quer apenas
  clínicas privadas, filtre pelo tipo e diga o critério no resumo.
- **Secretarias municipais de saúde**: listas de unidades e serviços.
- **Conselhos profissionais** (CRM, CRO): busca por profissional ou clínica,
  quando pública.
- **ANS**: rede credenciada de planos, quando o objetivo for rede.
- **Sites e perfis públicos de clínicas**: especialidades, convênios, contato.

### Portugal

- **ERS** (Entidade Reguladora da Saúde): registo de estabelecimentos.
- **SNS** e agrupamentos de centros de saúde: unidades públicas.
- **Ordem dos Médicos / Ordem dos Médicos Dentistas**: verificação profissional.
- Diretórios locais e sites próprios.

### Estados Unidos

- **NPI Registry** (CMS) para organizações e endereços.
- **State licensing boards** para verificação de licença.
- Diretórios de saúde (Healthgrades, Yelp) e sites próprios.

### Outros países

Procure o registro sanitário ou conselho profissional local. Se não houver
registro público acessível, trabalhe com site próprio e diretórios de detalhe e
reduza a confiança do resultado, marcando o que não foi possível verificar.

## Coleta campo a campo

- `clinica` (interno `nome_clinica`): nome fantasia como publicado. Não invente
  sufixo societário.
- `especialidade`: apenas o que a página lista. Se não houver, deixe vazio.
- `endereco`: logradouro, número e complemento quando publicados. Não junte
  cidade/estado no endereço se houver campos próprios.
- `bairro`, `cidade`, `estado`, `pais`: copie a hierarquia publicada. Se o
  endereço cita a cidade mas o campo não existe, preencha a cidade visível.
- `telefone`: número de contato geral. Vários números podem ser separados por
  `;` quando a página lista mais de um.
- `whatsapp`: número ou link `wa.me`; nunca envie mensagem.
- `whatsapp_confirmado`: `sim` só com link `wa.me`/`api.whatsapp.com`; `nao`
  quando a página trata o número só como telefone; `nao_verificado` quando há
  telefone sem evidência; vazio quando não há número.
- `email`: e-mail comercial publicado. Não deduza `contato@dominio`.
- `site`: domínio próprio da clínica. Não use a URL do diretório.
- `fonte` (interno `url_fonte`): URL de detalhe com `https://`; rejeite páginas
  de resultados de busca.
- `instagram`: só `instagram.com/<perfil>`; `linkedin`: só `/company/` ou `/in/`.
  URL inválida fica vazia e vai para o relatório.
- `tipo`: `clinica`, `consultorio`, `hospital`, `ubs`, `laboratorio` ou
  `nao_verificado`.
- `status_ativo`/`verificado_em`: confira site oficial ou CNES; sem evidência,
  `nao_verificado` e data vazia. Nunca invente atividade.
- `observacao`: curta, factual e opcional.

## Paginação

Percorra as próximas páginas do diretório, uma por vez, com limite de 5 páginas
por diretório. Pare antes se a página não trouxer clínica nova ou se o usuário
pediu um limite. Registre quantas páginas foram lidas e não repita a mesma
página.

## Verificação

Antes de considerar um registro confirmado:

1. O endereço publicado fica na localidade pedida? Cidade e bairro aparecem na
   própria página, não só no título da busca.
2. Nome e endereço formam um par coerente (a mesma unidade)?
3. O telefone aparece na mesma página do endereço?
4. É uma unidade da rede com o mesmo nome em vários endereços? Mantenha cada
   endereço como registro separado.
5. É telemedicina sem endereço físico? Vai para `nao_verificados` se a
   localização não puder ser confirmada.
6. É hospital, UBS, laboratório ou consultório? O usuário pediu clínica; não
   misture categorias sem avisar.

## Sinais de alerta

- Agregadores que copiam listas e não têm página de detalhe.
- Páginas com muitos anúncios, sem endereço ou com telefone "0800".
- Registros duplicados com pequenas variações de nome/telefone.
- Sites fora do ar, domínios expirados ou perfis sem atividade há anos.
- Números que são centrais de atendimento, não da unidade.
- Listas pagas ("clínicas perto de você") sem fonte verificável.

## Limites e cortesia

- Abra poucas páginas por fonte e evite repetir a mesma consulta em sequência.
- Não tente contornar bloqueios, limites de requisição ou páginas de login.
- Respeite `robots.txt` quando usar navegador automatizado.
- Se uma fonte bloquear, registre o motivo e siga para outra.

## Critério de parada

Pare quando:

- os resultados começarem a repetir os mesmos estabelecimentos;
- o limite pedido pelo usuário for atingido;
- as fontes acessíveis se esgotarem;
- novas páginas só trouxerem registros já vistos.

No resumo, diga quantos registros foram encontrados, quantos ficaram fora da
área, quantos não puderam ser verificados e quais fontes bloquearam.
