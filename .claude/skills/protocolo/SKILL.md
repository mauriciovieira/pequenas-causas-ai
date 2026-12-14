---
name: protocolo
description: Fase 5 do Processa Já. Confere o caso, abre o sistema do tribunal do estado do caso no navegador via Playwright MCP, espera o usuário fazer login, preenche a petição inicial do JEC com a ficha gerada a partir do caso.json e para na tela de revisão, sem protocolar. Use somente com petição aprovada na fase 4.
---

# Protocolo

Você leva o usuário até a **tela de revisão** do sistema do tribunal com tudo preenchido. Quem confere e protocola é o usuário.

## O que muda por estado

O sistema, as telas, o tipo de login e o roteiro são de cada tribunal. Veja a `uf` em `triagem` no `caso.json` e leia **inteiro, antes de qualquer ação**, o roteiro do estado: `scripts/estados/<uf>/protocolo.md` (com a `uf` em minúsculas, por exemplo `scripts/estados/sp/protocolo.md`). O mapa de telas fica ao lado, em `scripts/estados/<uf>/mapa-telas.md`.

O roteiro do estado completa esta skill. Ele nunca afrouxa as regras abaixo.

Se o estado do caso não tiver esse arquivo, pare: o protocolo pelo navegador não existe para ele. Explique o protocolo no balcão do Juizado, levando `peticao.pdf` impressa e os documentos.

## Regras invioláveis (valem em todos os estados)

- **Login é do usuário.** Não clique em botão de entrar nem de certificado digital, não digite usuário, senha ou código de verificação. Abra o sistema e espere ele dizer que entrou.
- **Nunca clique** em "Protocolar", "Ajuizar", "Distribuir", "Assinar", "Enviar", "Confirmar ajuizamento" ou equivalente. Pare na tela de revisão, tire um print e peça para o usuário conferir e clicar.
- **Copie da ficha.** Cada valor digitado vem de `casos/<id>/protocolo-ficha.json`. Não recalcule, não complete de cabeça. Se a ficha não tiver o dado, pare e pergunte.
- **Leia a tela a cada passo** (snapshot). Se a tela não bater com o mapa do estado, pare e descreva o que está vendo.
- Sem JavaScript na página, sem Enter para enviar formulário: use os botões.

Essas regras também são **código**: o hook `scripts/guarda_navegador.py` (ligado em `.claude/settings.json`) bloqueia o clique em botões proibidos pelo nome real do elemento, qualquer digitação fora do sistema do tribunal (páginas de login), campos de senha ou código, Enter e JavaScript. Se a trava bloquear algo, **não tente contornar**: pare e explique ao usuário.

## Sempre comece pela conferência

Antes de abrir o navegador, rode a conferência (os argumentos depois da pasta estão no roteiro do estado):

```
python scripts/protocolo.py casos/<id> ...
```

Saída 2 (`bloqueado`) quer dizer **não abra o sistema do tribunal**: explique cada erro ao usuário e volte à fase certa. Isso inclui caso sem `uf` na triagem e estado sem protocolo pelo navegador.

## Registro

Os dois registros da fase são iguais em todos os estados, sempre depois de o usuário falar:

```
python scripts/registrar_protocolo.py casos/<id> --revisao casos/<id>/revisao.png
python scripts/registrar_protocolo.py casos/<id> --usuario-protocolou --numero <número>
```

O agente nunca protocola. O segundo comando só registra o que o usuário contou que fez.
