---
name: pesquisa-jurisprudencia
description: Fase 3 do Processa Já. Busca decisões reais das Turmas Recursais do tribunal do caso (e, se preciso, de outra origem que o estado ofereça) que sustentem os pedidos do caso, sempre com link oficial do inteiro teor, e grava jurisprudencia.json validado. Use depois que o caso.json estiver com situação "pronto".
---

# Pesquisa de jurisprudência

## Objetivo
Achar **de 0 a 3** decisões reais e recentes que se pareçam com o caso, com link oficial que o usuário possa abrir. No JEC, fato bem contado e prova pesam mais que volume de citação: **é melhor não citar nada do que citar algo fraco**.

## Regra de ouro
Só entra em `jurisprudencia.json` decisão que **veio de uma busca desta fase** (registrada em `casos/<id>/jurisprudencia/buscas.json`). Nunca cite de memória, nunca "complete" número de processo, nunca invente ementa. O validador recusa o que não estiver no registro.

## Ferramentas
A fonte muda de um estado para outro. Veja a `uf` em `triagem` no `caso.json` e leia `scripts/estados/<uf>/jurisprudencia.md` (com a `uf` em minúsculas, por exemplo `scripts/estados/sp/jurisprudencia.md`). Ali estão:
- as ferramentas do MCP do projeto (`processa-ja-jurisprudencia`) e os comandos equivalentes de `python scripts/jurisprudencia.py`, que funcionam com qualquer agente;
- as origens que a busca aceita e qual é a padrão;
- o formato de cada decisão no `jurisprudencia.json`.

**Opcional, STJ/STF:** MCP `brlaw` (se o usuário instalou com `python scripts/instalar_brlaw.py`). O `jurisprudencia.json` só aceita decisões do tribunal do estado do caso; use o brlaw apenas para entender o tema, não para citar.

Limites (aplicados pelo script): buscas dos **últimos 12 meses**, **até 5 consultas novas por caso**, cache de 30 dias, pausa entre consultas. Respeite: o site do tribunal é público e compartilhado.

## Passo a passo

1. **Leia o caso.** `casos/<id>/caso.json` precisa estar validado (`python scripts/validar_caso.py casos/<id>/caso.json` → `pronto`). Leia também a skill `fundamentos-juridicos` para entender que tese cada pedido usa.
2. **Monte os termos.** Curtos (3 a 6 palavras), com a situação e o pedido, sem nomes de pessoas ou empresas:
   - compra não entregue → `produto não entregue dano moral`
   - voo cancelado → `cancelamento voo assistência material dano moral`
   - cobrança indevida → `cobrança indevida repetição em dobro`
   - negativação → `negativação indevida dano moral`
3. **Busque na origem padrão do estado** (as Turmas Recursais). Se vier pouca coisa, tente **uma** variação dos termos. Só use outra origem se as Turmas Recursais não trouxerem nada útil.
4. **Selecione com rigor.** Leia as ementas e fique só com decisões que:
   - tratam da **mesma situação** (não basta ser "consumidor");
   - **favorecem** o pedido (leia até o fim: muitas ementas negam o pedido; não use essas);
   - são de **Turma Recursal**, de preferência;
   - cada uma apoia pelo menos um pedido do caso.
   No máximo 3. Melhor 1 ótima do que 3 médias.
5. **Confira o inteiro teor** de cada escolhida: rode `baixar` e leia o PDF salvo em `casos/<id>/jurisprudencia/` (o caminho vem na resposta). Se o acórdão disser outra coisa do que a ementa sugeria, descarte.
6. **Grave** `casos/<id>/jurisprudencia.json`:
   ```json
   {
     "caso_id": "<id>",
     "gerado_em": "<agora, ISO 8601>",
     "decisoes": [{ "<campos da decisão, no formato do estado>": "..." }]
   }
   ```
   Cada decisão copia os campos **como vieram no resultado da busca** e acrescenta `ementa_trecho` (trecho COPIADO LITERALMENTE da ementa), `pedidos_relacionados` e `por_que_se_aplica` (uma frase simples). A lista exata de campos está em `scripts/estados/<uf>/jurisprudencia.md`.
   Sem decisões boas: `"decisoes": []` e `"sem_citacao_motivo": "<por quê, em uma frase>"`.
7. **Valide:**
   ```bash
   python scripts/validar_jurisprudencia.py casos/<id>/jurisprudencia.json
   ```
   Corrija até `"valido": true`. Se um link não abrir agora, tente de novo mais tarde ou retire a decisão.
8. **Seja honesto sobre o que a busca mostrou.** Se muitas decisões **negam** um dos pedidos (ex.: várias turmas consideram a simples não entrega de produto "mero dissabor", sem dano moral), diga isso ao usuário em linguagem simples, sem desanimar nem prometer: "Encontrei decisões dos dois lados sobre o dano moral; o juiz vai olhar as circunstâncias do seu caso (tempo perdido, tentativas de solução, prejuízos)". A decisão de manter ou mudar o pedido é dele.
9. **Mostre ao usuário**, em linguagem simples, cada decisão: tribunal e turma, data, o que foi decidido em uma frase, por que se parece com o caso e o link para ele conferir. Lembre: "Decisões parecidas ajudam, mas não garantem o resultado; cada caso é julgado pelas suas provas."
10. Mude `fase_atual` do `caso.json` para `"redacao"` e pergunte: "Posso seguir para a próxima etapa?"

## Se a busca falhar
O site do tribunal pode estar fora do ar ou ter mudado. Nesse caso:
- diga ao usuário que a busca automática não funcionou agora;
- grave `jurisprudencia.json` sem decisões, com `sem_citacao_motivo` explicando;
- siga para a petição: no JEC isso é aceitável.
O endereço da consulta manual do tribunal está em `scripts/estados/<uf>/jurisprudencia.md`, mas decisões achadas manualmente **não** entram no `jurisprudencia.json` (não passam pelo registro).

## Saída
- `casos/<id>/jurisprudencia.json` validado
- `casos/<id>/jurisprudencia/buscas.json` (registro) e PDFs do inteiro teor
