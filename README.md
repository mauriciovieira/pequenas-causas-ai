# ⚖️ Processa Já

**Abra uma ação no Juizado Especial Cível conversando com uma IA.**
Você conta o que aconteceu, o Claude Code organiza o caso, escreve a petição, busca jurisprudência real e preenche o peticionamento no site do tribunal por você. No final, quem confere e clica em "Protocolar" é você.

[![testes](https://github.com/donavanfadel/pequenas-causas-ai/actions/workflows/testes.yml/badge.svg)](https://github.com/donavanfadel/pequenas-causas-ai/actions/workflows/testes.yml)

> [!IMPORTANT]
> **Para protocolar a ação, você precisa de um certificado digital A1.**
>
> - A conta **gov.br não serve**. No eproc do TJSP, quem entra com ação sem advogado usa o cadastro "Jus Postulandi", e esse cadastro só é feito com certificado digital ([manual oficial do TJSP](https://tjsp.jus.br/download/EPROC/ManuaisPublicoExterno/1.1-EPROC_CIDADAO-Cadastro_Jus_postulandi_04.04.25.pdf)).
> - O certificado é um **e-CPF ICP-Brasil do tipo A1**, um arquivo instalado no seu computador. Ele é comprado numa certificadora (Certisign, Serasa, Valid, Soluti e outras) e costuma ter validade de 1 ano.
> - Também é preciso um **app autenticador no celular** (por exemplo Microsoft Authenticator), porque o eproc exige verificação em duas etapas.
> - **Sem certificado**, o Processa Já ainda faz a triagem, a entrevista, a jurisprudência e a petição em PDF. Aí você leva a petição e os documentos ao Juizado Especial da sua cidade e protocola no balcão.

> Repositório: `pequenas-causas-ai` · Produto: **Processa Já** · Tribunal suportado: **TJSP (eproc)**

> [!WARNING]
> **Isto não é um advogado e não substitui um.** O Processa Já é uma ferramenta de automação de redação e de navegação. Não oferece consultoria jurídica, não garante resultado e não há advogado responsável pelo conteúdo gerado. Leia o [AVISO LEGAL](AVISO-LEGAL.md) antes de usar.

---

## O que ele faz

```
 você conta o caso  ──►  triagem  ──►  entrevista  ──►  jurisprudência  ──►  petição  ──►  eproc
                         cabe no      fatos, datas,     decisões reais      PDF no        login seu,
                         JEC?         provas, valores   com link            padrão TJSP   resto ele preenche
```

| Fase | Skill | O que acontece |
|------|-------|----------------|
| 1 | `triagem-jec` | Verifica se o caso cabe no JEC: valor, complexidade, quem pode ser autor, foro, eproc ou e-SAJ |
| 2 | `entrevista-caso` | Entrevista guiada; gera o **pacote do caso** (`caso.json`) e o checklist de provas |
| 3 | `pesquisa-jurisprudencia` | Busca decisões reais; só entra na petição o que tiver fonte verificável |
| 4 | `redacao-peticao` | Redige a petição inicial, gera o PDF e confere que nada saiu de fora do caso |
| 5 | `protocolo-eproc` | Confere o caso e o teto do dia, abre o eproc, **espera você fazer login**, preenche tudo e **para na tela de revisão**; quem clica em "Confirmar ajuizamento" é você |

## Por que é diferente de "pedir uma petição pro ChatGPT"

- **Não inventa jurisprudência.** As decisões vêm de busca real nas Turmas Recursais do TJSP (MCP próprio do projeto), com link oficial do inteiro teor. O validador recusa qualquer decisão que não tenha vindo da busca.
- **Não inventa fatos nem valores.** Uma conferência automática compara a petição com o caso e recusa valor, data, número, artigo de lei ou citação que não estejam no pacote. O PDF só segue para o protocolo depois que você aprova.
- **Não para no texto.** Um agente com navegador (Playwright MCP) preenche o eproc de verdade, lendo a tela a cada passo em vez de depender de seletores fixos.
- **Humano no controle.** Senha, login e o clique final são sempre seus. O agente nunca vê sua credencial. No Claude Code isso é garantido por código: uma trava (`scripts/guarda_navegador.py`) bloqueia o clique em "Confirmar ajuizamento", qualquer digitação na tela de login e campos de senha.
- **Funciona com outros agentes.** O padrão é o Claude Code, mas o `AGENTS.md` permite usar Codex e outros com as mesmas regras.
- **Dados ficam na sua máquina.** Casos ficam em `casos/`, que é ignorada pelo Git.

## Requisitos

- [Claude Code](https://docs.claude.com/en/docs/claude-code/overview) instalado e logado
- Node.js 18 ou superior (para o Playwright MCP via `npx`)
- Python 3.11 ou superior (scripts de triagem, validação e conversão de imagens; o agente instala o que faltar com `pip install -r requirements.txt`)
- Para protocolar pelo eproc: **certificado digital A1** (e-CPF ICP-Brasil; conta gov.br não serve, porque o cadastro de cidadão sem advogado, o perfil "Jus Postulandi", só é feito com certificado) e um aplicativo autenticador no celular, porque o eproc exige verificação em duas etapas. Sem certificado, as etapas 1 a 4 funcionam igual e você leva a petição impressa ao Juizado. Veja o [manual oficial de cadastro](https://tjsp.jus.br/download/EPROC/ManuaisPublicoExterno/1.1-EPROC_CIDADAO-Cadastro_Jus_postulandi_04.04.25.pdf).
- Um caso que caiba no JEC sem advogado: **até 20 salários mínimos — hoje, R$ 32.420,00** (dez/2026). A triagem consulta o valor atualizado no Banco Central e avisa o limite do dia.

## Começo rápido

```bash
git clone https://github.com/donavanfadel/pequenas-causas-ai.git
cd pequenas-causas-ai
pip install -r requirements.txt
claude
```

Escreva qualquer coisa, por exemplo "oi". O agente começa o atendimento sozinho: avisa sobre o certificado digital, explica o limite de valor e pergunta o que aconteceu. Se preferir, comece direto com:

```bash
claude "/processa-ja"
```

Na primeira vez, o Claude Code pergunta se você confia na pasta e se pode ligar os servidores MCP e os hooks do projeto. Aceite: os hooks são o que inicia o atendimento e a trava do navegador. O passo a passo completo está no [MANUAL](docs/MANUAL.md).

## Estrutura

```
pequenas-causas-ai/
├── CLAUDE.md                    # regras do agente (segurança, ordem das fases)
├── AGENTS.md                    # as mesmas regras para Codex e outros agentes
├── .mcp.json                    # MCPs: Playwright (navegador) e jurisprudência do TJSP
├── .claude/
│   ├── commands/processa-ja.md  # comando que orquestra o fluxo
│   └── skills/                  # uma skill por fase
├── scripts/                     # triagem, salário mínimo, validação, imagem → PDF, jurisprudência, MCP, petição, protocolo, trava do navegador
│   └── estados/sp/              # o que é específico de São Paulo (ex.: sistemas.json: eproc ou e-SAJ, com fonte e data de verificação)
├── tests/                       # pytest e o eproc simulado (tests/eproc_simulado) para ensaiar a fase 5
├── schemas/caso.schema.json     # contrato do pacote do caso
├── exemplos/                    # caso fictício completo, com PDFs de prova fictícios
├── casos/                       # seus casos (fora do Git)
└── docs/
    ├── MANUAL.md
    ├── BRIEFING.md              # contexto e decisões para quem desenvolve
    └── ARQUITETURA.md
```

## Rodando os testes

```bash
pip install -r requirements-dev.txt
pytest            # offline
pytest --rede     # inclui a consulta real ao salário mínimo no Banco Central
ruff check .      # lint: estilo da PEP 8, ordem dos imports, nomes e erros de lógica (regras em ruff.toml)
```

## Status

| Fase | Status |
|------|--------|
| 0. Estrutura, manual, arquitetura | ✅ |
| 1. Triagem | ✅ |
| 2. Entrevista e pacote do caso | ✅ |
| 3. Jurisprudência | ✅ |
| 4. Redação e PDF | ✅ |
| 5. Protocolo no eproc | ✅ |

## Autor

**[Donavan Fadel](https://github.com/donavanfadel)** — Gerente de TI, especialista em Governança de TI e Cibersegurança (Unicamp), construindo soluções práticas com IA.

## Licença

[AGPL-3.0](LICENSE) © 2026 Donavan Fadel. Use, estude, melhore. Se você modificar o projeto e oferecê-lo a outras pessoas, inclusive como serviço pela internet, precisa publicar o código-fonte sob a mesma licença. Se for oferecer isso como serviço a terceiros, leia o [AVISO LEGAL](AVISO-LEGAL.md) primeiro.
