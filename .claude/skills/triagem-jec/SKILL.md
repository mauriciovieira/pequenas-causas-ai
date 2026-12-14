---
name: triagem-jec
description: Fase 1 do Processa Já. Verifica se um caso pode ir ao Juizado Especial Cível sem advogado, em qual comarca, de qual estado e em qual sistema. Use no início de todo caso novo, antes de qualquer coleta detalhada.
---

# Triagem JEC

## Objetivo
Decidir, com poucas perguntas curtas, se o caso cabe no JEC **sem advogado**, qual é a comarca competente, de qual estado, e qual sistema ela usa. A decisão é tomada pelo script `scripts/triagem.py`, nunca "de cabeça": a skill conduz a conversa, o script aplica as regras.

## Como conduzir

- **Uma pergunta por vez**, em linguagem simples, com exemplos quando ajudar.
- **Pare assim que aparecer um impedimento.** Não faça as outras perguntas se o caso já não cabe.
- Não peça nome, CPF, endereço completo nem documentos nesta fase. Isso é da entrevista (fase 2).
- Se o usuário não souber responder, explique a pergunta de outro jeito. Não chute.

### Perguntas, nesta ordem

| # | Pergunta (sugestão de texto) | Campo em `respostas.json` |
|---|------------------------------|---------------------------|
| 1 | "Em poucas palavras, o que aconteceu?" | ajuda a escolher `materia` (confirme com o usuário) |
| 2 | "Contra quem é a ação? Uma empresa, uma pessoa ou um órgão público (prefeitura, estado, INSS, Caixa, Correios...)?" | `reu.tipo` |
| 3 | "Você vai entrar como pessoa física ou como empresa? Se for pessoa física: você tem 18 anos ou mais?" (se empresa: "É microempresa ou empresa de pequeno porte?") | `autor.tipo`, `autor.maior_e_capaz` |
| 4 | "Dá para provar com documentos, prints, fotos ou testemunhas? Ou precisaria de um laudo técnico de engenheiro, médico ou contador?" | `pericia_complexa` |
| 5 | "Somando tudo o que você quer pedir (devolução, prejuízo, danos morais), quanto dá, mais ou menos?" | `valor_pretendido` |
| 6 | Só se o script pedir: "O valor passa do limite sem advogado, que hoje é R$ X. Você aceita pedir no máximo R$ X e abrir mão do resto? Essa escolha não pode ser desfeita." | `aceita_renunciar_excedente` |
| 7 | "Em que cidade você mora?" e, se o script pedir, "Em que cidade fica a empresa ou a pessoa contra quem é a ação?" | `autor.cidade`/`uf`, `reu.cidade`/`uf` |

### Valores aceitos

- `materia`: `consumo`, `reparacao_dano`, `cobranca`, `contrato`, `outra_civel`, `trabalhista`, `familia`, `alimentos`, `estado_capacidade`, `fiscal`, `falencia`, `acidente_trabalho`, `heranca`.
  - Compra, serviço, banco, operadora, companhia aérea, plano de saúde → `consumo`.
  - Batida de carro, dano causado por vizinho, ofensa → `reparacao_dano`.
- `reu.tipo`: `pessoa_fisica`, `pessoa_juridica_privada`, `ente_publico_estadual_municipal`, `ente_publico_federal`, `massa_falida`, `insolvente_civil`, `preso`, `incapaz`.
  - Concessionárias privadas (Sabesp, Enel, operadoras) são `pessoa_juridica_privada`. INSS, Caixa e Correios são `ente_publico_federal`.
- `autor.tipo`: `pessoa_fisica`, `microempresa`, `empresa_pequeno_porte`, `pessoa_juridica` (outras empresas).

## Passo a passo técnico

1. Crie a pasta do caso, se ainda não existir: `casos/<AAAA-MM-DD>-<apelido>/`.
2. Grave as respostas em `casos/<id>/triagem-respostas.json` (campos que faltarem ficam `null`).
3. Rode:
   ```bash
   python scripts/triagem.py casos/<id>/triagem-respostas.json
   ```
   O script consulta o **salário mínimo na hora** (API do Banco Central, série 1619).
4. Leia o campo `decisao`:
   - `falta_informacao` → faça só as perguntas listadas em `pendencias` e rode de novo.
   - `nao_cabe` → explique o `motivo` e o `encaminhamento` com palavras simples e **pare o fluxo**. Não crie `caso.json`.
   - `cabe` → grave o bloco `triagem` em `casos/<id>/caso.json` (com `id` e `fase_atual: "entrevista"`), mostre o resumo e os `alertas`.
5. Se o script disser que **não conseguiu consultar o Banco Central**, não use valor de memória. Peça ao usuário para conferir o salário mínimo vigente num site oficial (gov.br) e rode com `--salario-minimo <valor>`. O script registra que o valor foi informado pelo usuário.

## O que muda por estado

O script devolve, no bloco `triagem`, a `uf` da comarca competente e o `sistema` que ela usa. Cada estado atendido tem uma pasta em `scripts/estados/`. Quando a decisão for `cabe`, leia `scripts/estados/<uf>/triagem.md` (com a `uf` em minúsculas, por exemplo `scripts/estados/sp/triagem.md`): ali está de onde vem a informação sobre o sistema e o que fazer se ela estiver vencida.

Se a comarca for de um estado sem pasta, o script devolve `nao_cabe` e diz quais estados o Processa Já atende.

## Como falar o resultado

**Cabe:**
> "Seu caso pode ir ao Juizado Especial Cível sem advogado. Limite hoje: R$ X (20 salários mínimos de R$ Y, consultado no Banco Central agora). Comarca: Z. Sistema: eproc. Pontos para confirmar: ... Posso seguir para a próxima etapa?"

**Não cabe:**
> "Pelo que você contou, este caso não pode ir ao Juizado sem advogado, porque [motivo em uma frase]. O caminho indicado é [encaminhamento]. Isso não quer dizer que você não tem direito, só que o caminho é outro."

Nunca diga que o usuário vai ganhar. Sempre lembre: "Esta é uma triagem automática; a decisão final é do juiz."

## Saída
- `casos/<id>/triagem-respostas.json`: as respostas.
- `casos/<id>/caso.json`: bloco `triagem` (só quando cabe), conforme `schemas/caso.schema.json`.

## Testes
`pytest tests/test_triagem.py` cobre os cenários: cabe, valor alto, perícia, ente público, trabalhista, família, renúncia ao excedente, empresa que não é ME/EPP, foro do consumidor e comarca de estado não atendido. `pytest tests/test_estados.py` cobre a escolha do estado.
