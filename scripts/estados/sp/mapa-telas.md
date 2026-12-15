# Mapa de telas do eproc (petição inicial do JEC, cidadão sem advogado)

- **Fonte:** manual oficial "Eproc para o Cidadão — Ajuizamento de Ações", TJSP, atualizado em 13/04/2026.
- **Conferido em:** 14/12/2026, com o manual e com uma visita ao eproc real até a tela de login (sem preencher nada).
- **Validade:** reconfira a cada 90 dias, ou antes, se uma tela não bater. Ao reconferir, atualize esta
  data e `MAPA_VERIFICADO_EM` em `scripts/estados/sp/protocolo.py`.

Em cada tela, "ficha" quer dizer `casos/<id>/protocolo-ficha.json`.

## 0. Entrada

- `https://eproc1g.tjsp.jus.br/eproc` redireciona para o login em `sso.tjsp.jus.br`.
- Tela de login (vista em 14/12/2026):
  - campos "Usuário" e "Senha", botão "Entrar";
  - "Outras opções de acesso": "Certificado Digital" e "Microsoft (@tjsp.jus.br)", esta só para servidores;
  - links "Esqueci minha senha" e "Autenticação em dois fatores".
- Não há opção gov.br. O cidadão usa o perfil Jus Postulandi: cadastro com certificado digital e 2FA
  obrigatório (código de 6 dígitos do app autenticador).
- **O login é do usuário.** A trava bloqueia qualquer ação fora de `eproc1g.tjsp.jus.br`.
- Depois do login, o menu lateral esquerdo tem **"Petição Inicial"**.

## 1. Informações do processo — "Peticionamento Eletrônico (1 de 5)"

| Campo na tela | Valor (ficha `tela_1_informacoes_do_processo`) |
|---|---|
| Desejo entrar com a ação em: | `desejo_entrar_com_a_acao_em` (comarca) |
| Valor da Causa: (R$) (Somente números) | `valor_da_causa` (ex.: `3450,00`) |
| Rito | `rito` = JUIZADO ESPECIAL |
| Renuncia valor excedente legal (Lei n. 9099/95 e Lei n. 12153/09) | aparece depois do rito; `renuncia_valor_excedente` (sim/não) |
| Área | `area` = Cível |
| Classe processual | `classe_processual` = PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL |
| Nível de Sigilo do Processo | `nivel_de_sigilo` = Nível 0 (sem sigilo) |
| Processo Originário / Tipo de Justiça do Processo Originário | deixar em branco |

- Ao preencher o valor, aparece a previsão de custas: elas só são devidas se houver recurso.
- Botão: **"Próxima"**.

## 2. Assuntos — "Peticionamento Eletrônico (2 de 5)"

- Para cada item de `tela_2_assuntos`, na ordem: digite o `filtro`, clique em **"Filtrar"**, clique no assunto da
  lista e depois em **"Incluir"**.
- Se a ficha tiver `preferir_ramo` (por exemplo DIREITO DO CONSUMIDOR) e houver assuntos com o mesmo nome em
  ramos diferentes, escolha o desse ramo.
- O primeiro incluído é o principal (`principal: true`).
- Botão: **"Próxima"**.

## 3. Partes (Autores) — "Peticionamento Eletrônico (3 de 5)"

1. Pessoa física ou jurídica (`tipo_pessoa`). Digite o CPF ou CNPJ e clique em **"Consultar"**. O eproc
   consulta a Receita Federal.
2. Confira o nome devolvido pela Receita com `nome` e clique em **"Incluir"**.
3. Na linha da parte:
   - **"Principal?"**: Sim;
   - **"Tipo Representação"**: não mexer;
   - **"Justiça Gratuita"**: `justica_gratuita` (Não Requerida ou Requerida).
4. Botão da casa, **"Adicionar Endereço e Contato"**. Abre a janela "Cadastro de Endereço e Contato":
   - endereço: Tipo, CEP, Logradouro, Número, Complemento, Bairro, UF, Cidade e **Favorito**, depois
     **"Incluir Endereço"**;
   - contatos: uma linha por item de `contatos` (Forma de Contato e Contato), depois **"Incluir Contato"**.
     **E-mail e celular são obrigatórios** para o autor;
   - **"Salvar"**.
5. Sem endereço e contato, o eproc não deixa avançar e mostra um alerta.
6. Botão: **"Próxima"**.

## 4. Partes (Réus) — "Peticionamento Eletrônico (4 de 5)"

- Igual aos autores, para cada item de `tela_4_reus`.
- Se a ficha tiver `sem_documento: true`: marque **"Sem CPF/Sem CNPJ"**, escolha o motivo e preencha o
  "Cadastro de Pessoa Sem Dados Completos".
- Se a ficha tiver `endereco.desconhecido: true`: na janela de endereço, marque **"Declaro que desconheço
  o endereço da parte"** e clique em "Salvar".
- Botão: **"Próxima"**.

## 5. Documentos — "Peticionamento Eletrônico (5 de 5)"

**Informações adicionais.** Marque só o que a ficha mandar (`tela_5_documentos.informacoes_adicionais`):

| Caixa na tela | Quando marcar |
|---|---|
| Requer Liminar/Antecipação de Tutela | `requer_liminar_antecipacao_de_tutela` |
| Opção por Juízo 100% Digital | `opcao_por_juizo_100_digital` |
| Prioridade de idoso | o próprio eproc marca |
| Demais caixas | só se o usuário pedir |

**Anexos.** Para cada item de `anexos`, na ordem:
1. "Escolher arquivo": escolha o `arquivo`.
2. "Tipo": digite parte do nome (`tipo_filtro`, se houver) ou clique em **"Listar todos"**. Escolha o tipo
   que corresponde a `tipo_sugerido`: a petição é sempre **PETIÇÃO INICIAL**.
3. "Sigilo": Sem Sigilo (Nível 0).
4. Clique em **"Confirmar seleção de documentos"**. Esse botão só inclui o arquivo na lista; ele **não**
   ajuíza.
5. Limites do eproc: PDF até 11 MB. Imagens (JPG, PNG) até 11 MB, mas o projeto converte tudo para PDF.
6. Os arquivos aparecem no quadro "Documentos selecionados e ainda não utilizados em movimentação". A ordem
   pode ser corrigida pelas setas da coluna "Sequencial".
7. Botão: **"Finalizar"**. Ele abre o resumo.

## 6. Resumo: a tela de revisão (PARE AQUI)

- A tela "Peticionamento Eletrônico — Resumo das Informações" mostra:
  - comarca, rito, tipo de ação, sigilo e assunto principal;
  - as partes;
  - a lista de documentos;
  - a pergunta "Confirmar ajuizamento do processo?", com os botões **"Confirmar ajuizamento"** e "Cancelar".
- **Tire o print e pare.** Quem clica em "Confirmar ajuizamento" é o usuário.

## Depois do clique do usuário (só para orientar)

- Tela "Custas Processuais": itens riscados, porque no JEC as custas só são devidas em caso de recurso,
  se não houver gratuidade. Botão "Fechar".
- Tela "Processo distribuído": número do processo, em azul, e chave de consulta. Peça ao usuário para
  guardar os dois.

## Diferenças conhecidas entre o simulado e o real

`scripts/estados/sp/eproc_simulado/` segue o manual, mas:
- os nomes exatos dos tipos de documento do eproc real podem variar. Por isso, escolha sempre pela lista
  da tela;
- a lista de comarcas e de assuntos do simulado é curta;
- a "Receita Federal" do simulado só conhece os documentos do caso de exemplo.
