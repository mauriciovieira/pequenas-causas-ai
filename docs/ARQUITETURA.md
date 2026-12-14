# Arquitetura

O Processa Já é um **agente orquestrado por skills** rodando no Claude Code. Não há backend, banco de dados nem servidor próprio: tudo roda na máquina do usuário.

## Visão geral

```mermaid
flowchart LR
    U([Usuário]) -->|/processa-ja| CC[Claude Code<br/>CLAUDE.md]
    CC --> S1[triagem-jec]
    S1 --> S2[entrevista-caso]
    S2 -->|caso.json| S3[pesquisa-jurisprudencia]
    S3 -->|jurisprudencia.json| S4[redacao-peticao]
    S4 -->|peticao.pdf| S5[protocolo]
    S5 <-->|Playwright MCP| B[(Navegador<br/>eproc TJSP)]
    U -.->|login no eproc<br/>e clique final| B
```

## Decisões de projeto

**1. Skills por fase, não um prompt gigante.**
Cada fase tem uma skill com entrada e saída definidas. O Claude carrega só o que precisa naquele momento, e cada fase pode evoluir e ser testada separadamente.

**2. Contrato de dados explícito (`caso.json`).**
As fases se comunicam por um arquivo validado contra `schemas/caso.schema.json`. A petição e o preenchimento do eproc usam a mesma fonte, então não há divergência entre o que foi escrito e o que foi preenchido.

**2.1. Regras em código, conversa na skill.**
O que pode ser decidido por regra (cabe no JEC? qual comarca? qual o teto?) fica em `scripts/` e é coberto por testes. A skill conduz a conversa e chama o script. Assim, a mesma resposta sempre gera a mesma decisão, e a decisão não depende do modelo. Valores que mudam com o tempo (salário mínimo) são consultados na hora em fonte oficial; dados que mudam devagar (sistema da comarca) ficam na pasta do estado (`scripts/estados/<uf>/`) com fonte e data de verificação.

**3. Navegação por leitura de tela, não por seletores fixos.**
O Playwright MCP entrega ao modelo um snapshot de acessibilidade da página. O agente decide o próximo passo pelo que vê, o que torna o fluxo mais tolerante a mudanças de layout do eproc.

**4. Humano no circuito nos pontos irreversíveis.**
| Ponto | Quem faz | Por quê |
|-------|----------|---------|
| Login (usuário e senha com 2FA, ou certificado) | Usuário | Credencial nunca passa pelo agente |
| Aprovação da petição | Usuário | Responsabilidade pelo conteúdo |
| Clique em "Confirmar ajuizamento" | Usuário | Ação irreversível, em nome dele; bloqueado por código para o agente |

**5. Jurisprudência só com fonte.**
Modelos de linguagem inventam citações com facilidade. Aqui, a busca é feita por um MCP próprio (`scripts/mcp_jurisprudencia.py`, sobre a biblioteca `juscraper`) nas Turmas Recursais do TJSP, e cada resultado é gravado em `casos/<id>/jurisprudencia/buscas.json`. O validador só aceita em `jurisprudencia.json` decisões que estejam nesse registro, com os mesmos dados, trecho literal da ementa e link oficial que abre o PDF. Cache local e limite de consultas protegem o site do tribunal.

**5.1. Petição híbrida e conferida.**
O que precisa ser exato (partes, pedidos com valores, valor da causa, datas, documentos, jurisprudência) é montado por script a partir do `caso.json`; o agente escreve só os fatos e o direito, em `redacao.json`. Depois, `scripts/conferir_peticao.py` recusa qualquer valor, data, número, CPF/CNPJ, empresa, processo ou artigo de lei que não esteja no pacote do caso ou na lista conferida da skill `fundamentos-juridicos`, além de promessas de resultado. A aprovação do usuário grava o hash do PDF; a fase 5 só anexa o PDF aprovado.

**5.2. Protocolo com ficha e trava.**
A fase 5 começa por `scripts/protocolo.py`, que entrega o caso às regras do seu estado (`scripts/estados/sp/protocolo.py`). Elas fazem as conferências e gravam uma ficha com o valor exato de cada campo do eproc. As conferências são:
- o hash da petição aprovada;
- se a comarca usa o eproc;
- o salário mínimo do dia;
- o tamanho e o formato dos anexos.

No navegador, o agente só copia da ficha, tela a tela, seguindo o mapa de telas do estado (`scripts/estados/sp/mapa-telas.md`), que vem do manual oficial e tem data de verificação. As regras "login é do usuário" e "nunca clicar em Confirmar ajuizamento" também são código. O hook `scripts/guarda_navegador.py` lê os snapshots do Playwright e guarda o nome real de cada elemento. Antes de cada ação, ele bloqueia:
- botões proibidos, mesmo que o agente os descreva com outro nome;
- digitação fora do eproc;
- campos de senha;
- Enter;
- JavaScript;
- ferramentas que ele não conhece.

Se o próprio script falhar, a ação é bloqueada. O ensaio de ponta a ponta roda numa réplica local das telas (`scripts/estados/sp/eproc_simulado/`), sem tocar no tribunal.

**6. Privacidade por padrão.**
Dados pessoais ficam em `casos/`, que é ignorada pelo Git. Nenhum dado de caso é gravado em outro lugar do repositório.

## Como adicionar um estado

O que é de um estado mora em `scripts/estados/<uf>/`, com a `uf` em minúsculas. O código comum descobre o estado pelo campo `triagem.uf` do `caso.json` e nunca assume um estado quando o campo falta. Hoje existe só `sp/`, que serve de modelo.

Um estado é uma pasta de duas letras com `__init__.py`. Cada arquivo liga uma fase:

| Arquivo do estado | O que precisa ter | Quem usa |
|---|---|---|
| `__init__.py` | `NOME`, `TRIBUNAL`, `DEFENSORIA`, `INTRODUCAO_DA_JURISPRUDENCIA`, `HOSTS_PREENCHIMENTO`, `RE_PROCESSO`, `EXEMPLO_DE_PROCESSO` | triagem, petição, trava do navegador, registro do protocolo |
| `triagem.py`, `triagem.md` | `sistema_da_comarca(cidade, sistemas, hoje)` | `scripts/triagem.py` e a skill `triagem-jec` |
| `jurisprudencia.py`, `jurisprudencia.md` | `ORIGENS`, `ORIGEM_PADRAO`, `MAX_TERMOS`, `URL_CONSULTA`, `fonte`, `normalizar`, `link_inteiro_teor`, `SCHEMA`, `CHAVE_DA_DECISAO`, `CAMPOS_CONFERIDOS`, `link_da_decisao` | `scripts/jurisprudencia.py`, `scripts/validar_jurisprudencia.py` e a skill `pesquisa-jurisprudencia` |
| `mcp.py` | `registrar(servidor)`, com as ferramentas de busca do tribunal | `scripts/mcp_jurisprudencia.py` |
| `protocolo.py`, `protocolo.md`, `mapa-telas.md` | `main(argv)`, que devolve 0 (pronto), 2 (bloqueado) ou 3 (faltam respostas) | `scripts/protocolo.py` e a skill `protocolo` |

Cuidados:
- O `jurisprudencia.py` do estado não importa o motor (`scripts/jurisprudencia.py`). Falha da fonte é `estados.BuscaFalhou`.
- `link_inteiro_teor` confere os identificadores que recebe: eles vêm de fora, pelo MCP.
- `HOSTS_PREENCHIMENTO` só tem os endereços onde o agente preenche. A página de login fica de fora.
- Nada entra "de memória": endereço do sistema, limite de anexo, padrão do número do processo e fonte da jurisprudência precisam de fonte oficial do tribunal, com data de verificação.

Ainda não está separado por estado: o aviso do certificado A1 na abertura do atendimento, a lista `eproc`/`esaj` de `triagem.sistema` no schema e as conferências que valem no país todo (teto do dia, petição aprovada sem alteração), que moram em `sp/protocolo.py`.

## Riscos conhecidos

| Risco | Mitigação |
|-------|-----------|
| Mudança de layout do eproc | Leitura de tela + mapa de telas com data de verificação + parada segura quando a tela diverge |
| Agente clicar no botão final ou tocar no login | Trava em código (`guarda_navegador.py`) que lê o nome real dos elementos e falha fechada |
| Teto mudar entre a triagem e o protocolo | A conferência da fase 5 (`scripts/protocolo.py`) consulta o salário mínimo do dia e bloqueia ou avisa |
| Comarcas ainda no e-SAJ | Triagem identifica o sistema; protocolo manual com o PDF |
| Erro de fato ou valor na petição | Conferência automática contra o caso (`conferir_peticao.py`) + aprovação do usuário com hash do PDF, conferida na fase 5 |
| Uso como serviço pago a terceiros | Aviso legal explícito (Lei 8.906/1994) |
| Carga excessiva em sites públicos | Poucas consultas, cache local, sem raspagem em massa |
