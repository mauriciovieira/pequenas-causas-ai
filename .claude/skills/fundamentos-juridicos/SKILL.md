---
name: fundamentos-juridicos
description: Base jurídica do Processa Já para o Juizado Especial Cível. Artigos de lei usados nos casos comuns (CDC, Lei 9.099, Código Civil, CPC, Resolução ANAC 400), com resumo simples e link oficial, e como ligar fatos e pedidos à lei. Use nas fases 3 (para saber o que buscar) e 4 (para redigir o "Do direito").
---

# Fundamentos jurídicos

## Para que serve
Dar ao agente uma base **verificável** para:
- entender qual tese sustenta cada pedido (fase 3: montar a busca de jurisprudência);
- escrever a parte "Do direito" da petição de forma curta e correta (fase 4).

## Regras
- **Lei**: cite só artigos listados em [legislacao.md](legislacao.md), que traz o resumo e o **link oficial** (planalto.gov.br, ANAC). Se precisar de um artigo que não está lá, **não cite**; registre a necessidade para os mantenedores do projeto.
- **Jurisprudência**: só o que estiver em `casos/<id>/jurisprudencia.json` (fase 3). Súmulas e enunciados também são jurisprudência: não cite de memória.
- **Resumo ≠ texto da lei.** Os resumos de `legislacao.md` são para orientar. Na petição, escreva com suas palavras e indique o artigo; não "cite entre aspas" o que não foi conferido no texto oficial.
- Nada de promessas: "a lei garante", "o juiz vai conceder" são proibidos. Use "a lei prevê", "pede-se".
- Linguagem simples. O JEC foi feito para ser usado sem advogado (Lei 9.099, art. 2º: simplicidade e informalidade).

## Como ligar fato → pedido → lei

| Pedido (`pedidos[].tipo`) | Pergunta que a petição responde | Base comum |
|---|---|---|
| `restituicao` | Pagou e não recebeu (ou desistiu no prazo)? | CDC 35, III; CDC 49; CDC 18 § 1º, II; CDC 20, II |
| `danos_materiais` | Teve outro prejuízo comprovado por causa disso? | CDC 6º, VI; CDC 14; CC 186 e 927 |
| `danos_morais` | O problema passou do mero aborrecimento (descaso, tempo perdido, nome sujo, pernoite em aeroporto)? | CDC 6º, VI; CDC 14; CC 186 e 927 |
| `obrigacao_de_fazer` | A empresa precisa entregar, consertar, cancelar ou retirar algo? | CDC 35, I; CDC 84 |
| `declaratoria` | Existe uma dívida que não deveria existir? | CDC 42; CDC 43 |
| `tutela_urgencia` | Há urgência real que não pode esperar o fim do processo? | CPC 300 |
| (todos, consumo) | Quem tem que provar? | CDC 6º, VIII (inversão do ônus da prova) |

## Estrutura sugerida do "Do direito" (fase 4)
1. **Relação de consumo**: o autor é consumidor e a ré é fornecedora (CDC 2º e 3º).
2. **Responsabilidade da ré**: falha na entrega/serviço (CDC 14, 18, 20 ou 35, conforme o caso).
3. **Cada pedido**, um parágrafo curto: fato provado → artigo → o que se pede.
4. **Inversão do ônus da prova** (CDC 6º, VIII), quando houver relação de consumo.
5. **Jurisprudência** (se houver no `jurisprudencia.json`): uma frase por decisão, com turma, número, data e link.

Os roteiros por tipo de caso estão em `.claude/skills/entrevista-caso/tipos-de-caso.md`.
