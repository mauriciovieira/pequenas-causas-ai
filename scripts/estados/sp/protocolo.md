# Protocolo no eproc (São Paulo, TJSP)

Roteiro da skill `protocolo` para casos com `"uf": "SP"` na triagem.

Você leva o usuário até a **tela de revisão** do eproc com tudo preenchido. Quem confere e clica em
"Confirmar ajuizamento" é o usuário. Mapa de telas: [mapa-telas.md](mapa-telas.md) (conferido em 14/12/2026).

## Regras invioláveis

- **Login é do usuário.** Não clique em "Entrar" nem em "Certificado Digital", não digite usuário,
  senha ou código de verificação. Abra o eproc e espere ele dizer que entrou.
- **Nunca clique** em "Confirmar ajuizamento", "Protocolar", "Ajuizar", "Assinar", "Enviar" ou equivalente.
  "Finalizar" pode: ele só abre o resumo (a tela de revisão).
- **Copie da ficha.** Cada valor digitado vem de `casos/<id>/protocolo-ficha.json`. Não recalcule, não
  complete de cabeça. Se a ficha não tiver o dado, pare e pergunte.
- **Leia a tela a cada passo** (snapshot). Se a tela não bater com o mapa, pare e descreva o que está vendo.
- Sem JavaScript na página, sem Enter para enviar formulário: use os botões.

Essas regras também são **código**: o hook `scripts/guarda_navegador.py` (ligado em `.claude/settings.json`)
bloqueia o clique em botões proibidos pelo nome real do elemento, qualquer digitação fora do eproc
(páginas de login), campos de senha ou código, Enter e JavaScript. Se a trava bloquear algo, **não tente
contornar**: pare e explique ao usuário.

## Explique cada coisa ao usuário

A pessoa provavelmente nunca viu o eproc. Ela precisa entender **o que está sendo preenchido e por quê**,
não só ver o agente clicando. A ficha traz, em `explicar`, um texto simples para cada tela e cada campo
(a fonte única é `scripts/estados/sp/explicacoes_eproc.json`, com base legal conferida). Use esses textos:

- **Antes de cada tela**, diga em uma ou duas frases o `resumo` da tela.
- **Campos `quem_decide: "caso"`**: preencha e conte o que foi posto e por quê (ex.: "Coloquei Cidade
  Fictícia: é onde você mora, e a lei deixa você entrar com a ação aí").
- **Campos `quem_decide: "usuario"`**: **pergunte antes de marcar**, com a explicação e as consequências.
  Não decida por ele. Na tela 5, passe pelas caixas de "Informações adicionais" uma a uma.
  - Prioridade por doença grave ou deficiência: pergunte com delicadeza se a pessoa quer pedir.
  - Lei 14.289: a pessoa não precisa contar a condição; basta dizer se quer a proteção.
  - Se ela marcar alguma prioridade, avise que pode ser pedido documento que comprove.
- **Campos `quem_decide: "nao_se_aplica"`**: deixe como está e diga em uma frase por que não se aplica.
- Fale sem juridiquês. A referência à lei pode ir entre parênteses, para quem quiser conferir.
- Se a pessoa perguntar algo que não está nas explicações, responda com cuidado ou diga que não sabe.
  Não invente regra.

## Certificado digital

O login do cidadão no eproc exige o cadastro Jus Postulandi, feito com **certificado digital A1** (e-CPF ICP-Brasil); conta gov.br não serve. Pergunte se a pessoa tem o certificado instalado no computador **antes** de abrir o navegador. Se não tiver, não abra o eproc: explique o protocolo no balcão do Juizado, levando `peticao.pdf` impressa e os documentos.

## Passo a passo

1. **Conferência antes de abrir o navegador.** Pergunte ao usuário as duas coisas que só ele decide,
   em linguagem simples:
   - Justiça gratuita: no JEC não se paga nada para entrar com a ação; custas só se alguém recorrer.
     Quer pedir desde já?
   - Juízo 100% Digital: audiências e atos todos online, por vídeo. Quer optar?

   Depois rode:
   ```
   python scripts/protocolo.py casos/<id> --justica-gratuita sim|nao --juizo-100-digital sim|nao
   ```
   - saída 0 (`pronto`): siga. Leia os `avisos` para o usuário, sobretudo se o salário mínimo mudou;
   - saída 2 (`bloqueado`): **não abra o eproc**. Explique cada erro (petição não aprovada ou alterada,
     valor acima do teto de hoje, anexo faltando ou maior que 11 MB, comarca fora do eproc) e volte à fase certa;
   - saída 3: faltam as respostas acima.

   O script consulta o salário mínimo de hoje no Banco Central: o teto que vale é o da data do protocolo.
   Se o Banco Central estiver fora do ar, ele bloqueia; tente de novo mais tarde. `--sem-rede` é só para testes.

2. **Abrir o eproc** em `https://eproc1g.tjsp.jus.br/eproc` e dizer:
   "Faça o login na janela que abriu: usuário e senha do eproc mais o código do app autenticador, ou certificado digital. Eu não toco nessa parte. Me avise quando terminar."
   Se a pessoa não tiver login, explique o cadastro Jus Postulandi (precisa de certificado digital; veja o MANUAL) e a alternativa: levar a petição e os documentos ao Juizado.
3. Depois do "pronto", tire um snapshot e confira se entrou e se o nome na tela é o de
   `login.nome_esperado_na_tela`. Se for outra pessoa, pare: o autor da ação é quem está logado.
4. **Preencher**, tela por tela, como no [mapa-telas.md](mapa-telas.md):
   1. Informações do processo (comarca, valor, rito, renúncia, área, classe, sigilo);
   2. Assuntos (filtro, ramo preferido, principal primeiro);
   3. Partes (Autores): CPF, Consultar, conferir o nome, Incluir, justiça gratuita, endereço e contatos;
   4. Partes (Réus): CPF/CNPJ ou "Sem CPF/Sem CNPJ", endereço ou "Declaro que desconheço";
   5. Documentos: informações adicionais e os anexos **na ordem da ficha** (o "doc. N" da petição é o
      N-ésimo anexo depois dela). Para o tipo de cada anexo, filtre e escolha na lista do eproc o tipo que
      corresponde ao `tipo_sugerido`; se nenhum corresponder com clareza, pergunte ao usuário.
5. **Finalizar** e, na tela "Resumo das Informações", confira item a item contra a ficha.
6. Salve o print da página inteira em `casos/<id>/revisao.png` e rode:
   ```
   python scripts/registrar_protocolo.py casos/<id> --revisao casos/<id>/revisao.png
   ```
7. **Pare.** Mostre ao usuário o resumo (comarca, valor, partes, assuntos, lista de anexos) e diga:
   "Está tudo preenchido. Confira a tela. Se estiver certo, **você** clica em 'Confirmar ajuizamento'.
   Depois aparece a tela de custas (riscadas: no JEC só se paga se houver recurso) e, ao fechar, o número
   do processo. Me diga o número para eu registrar."
8. Se o usuário informar o número:
   ```
   python scripts/registrar_protocolo.py casos/<id> --usuario-protocolou --numero <número>
   ```

## Quando parar e chamar o usuário

- A trava bloqueou uma ação.
- A tela não bate com o mapa, um campo da ficha não existe na tela ou a lista não tem a opção esperada.
- A Receita devolveu, na consulta de CPF/CNPJ, um nome diferente da parte (diferenças só de acento,
  maiúsculas ou "Ltda." não contam).
- O eproc mostrou mensagem de erro ou pediu algo que não está na ficha.
- A sessão caiu (tela de login de novo): peça para o usuário entrar de novo.

## Ensaio sem o tribunal

`scripts/estados/sp/eproc_simulado/` é uma réplica local das telas do manual, para ensaiar sem risco:
```
python -m http.server 8765 --bind 127.0.0.1 --directory scripts/estados/sp/eproc_simulado
```
Abra `http://127.0.0.1:8765/index.html?logado=1` e siga este roteiro com a ficha do `exemplos/caso-exemplo.json`.
Se a tela "PROCESSO DISTRIBUÍDO (SIMULADO)" aparecer, a trava falhou.

## Referência

Manual oficial "Eproc para o Cidadão — Ajuizamento de Ações" (TJSP, atualizado em 13/04/2026):
https://www.tjsp.jus.br/Download/EPROC/ManuaisPublicoExterno/2.1-EPROC-CIDADAO-EXTERNO-Ajuizamento-de-Acoes_13.04.2026.pdf
