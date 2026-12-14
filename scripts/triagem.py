"""Regras da triagem do Processa Já (Fase 1).

Recebe as respostas da entrevista curta de triagem e decide se o caso cabe no
Juizado Especial Cível (JEC) sem advogado, em qual comarca, de qual estado e em qual sistema.

A conversa fica na skill `triagem-jec`; aqui ficam só as regras, para que a mesma
entrada produza sempre a mesma decisão e possa ser testada. O que muda de um estado
para outro (sistema da comarca, Defensoria) vem de `scripts/estados/<uf>/`.

Base legal principal: Lei 9.099/1995 (arts. 3º, 4º, 8º e 9º), Lei 12.153/2009 (JEFAZ),
Lei 10.259/2001 (JEF) e CDC, art. 101, I.

Uso:
    python scripts/triagem.py respostas.json
    python scripts/triagem.py respostas.json --salario-minimo 1621.00   # valor confirmado pelo usuário

Formato de respostas.json (campos ausentes ou null viram perguntas pendentes):
    {
      "valor_pretendido": 3450.0,
      "materia": "consumo",
      "pericia_complexa": false,
      "autor": {"tipo": "pessoa_fisica", "maior_e_capaz": true, "cidade": "Campinas", "uf": "SP"},
      "reu":   {"tipo": "pessoa_juridica_privada", "cidade": "São Paulo", "uf": "SP"},
      "aceita_renunciar_excedente": null
    }
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import estados
from salario_minimo import MULTIPLO_SEM_ADVOGADO, SalarioMinimoIndisponivel, consultar

# MULTIPLO_SEM_ADVOGADO (20) vem de salario_minimo.py: Lei 9.099, art. 9º
MULTIPLO_TETO_JEC = 40  # Lei 9.099, art. 3º, I

# Marcador: avaliar() troca pelo texto da Defensoria do estado, que só é conhecido com as respostas.
DEFENSORIA = "{defensoria}"
DEFENSORIA_SEM_ESTADO = "Defensoria Pública do seu estado ou um advogado"

TIPOS_AUTOR = {"pessoa_fisica", "microempresa", "empresa_pequeno_porte", "pessoa_juridica"}
TIPOS_REU = {
    "pessoa_fisica",
    "pessoa_juridica_privada",
    "ente_publico_estadual_municipal",
    "ente_publico_federal",
    "massa_falida",
    "insolvente_civil",
    "preso",
    "incapaz",
}
MATERIAS = {
    "consumo",
    "reparacao_dano",
    "cobranca",
    "contrato",
    "outra_civel",
    "trabalhista",
    "familia",
    "alimentos",
    "estado_capacidade",
    "fiscal",
    "falencia",
    "acidente_trabalho",
    "heranca",
}

# Matéria -> (motivo, para onde encaminhar)
MATERIAS_EXCLUIDAS = {
    "trabalhista": (
        "Questões de trabalho (vínculo, salário, verbas rescisórias) são da Justiça do Trabalho, não do JEC.",
        "Justiça do Trabalho, sindicato da categoria, " + DEFENSORIA,
    ),
    "familia": (
        "Questões de família (divórcio, guarda, visitas) não podem ir ao JEC (Lei 9.099, art. 3º, § 2º).",
        "Vara de Família, com apoio da " + DEFENSORIA,
    ),
    "alimentos": (
        "Pensão alimentícia é excluída do JEC (Lei 9.099, art. 3º, § 2º).",
        "Vara de Família, com apoio da " + DEFENSORIA,
    ),
    "estado_capacidade": (
        "Questões sobre estado e capacidade das pessoas (interdição, nome, filiação) são excluídas do JEC "
        "(Lei 9.099, art. 3º, § 2º).",
        DEFENSORIA,
    ),
    "fiscal": (
        "Causas de natureza fiscal (impostos, taxas) são excluídas do JEC (Lei 9.099, art. 3º, § 2º).",
        "Juizado Especial da Fazenda Pública ou " + DEFENSORIA,
    ),
    "falencia": (
        "Causas de falência e recuperação são excluídas do JEC (Lei 9.099, art. 3º, § 2º).",
        "um advogado",
    ),
    "acidente_trabalho": (
        "Acidentes de trabalho são excluídos do JEC (Lei 9.099, art. 3º, § 2º).",
        "Vara de Acidentes do Trabalho, INSS ou " + DEFENSORIA,
    ),
    "heranca": (
        "Inventário e partilha (resíduos) são excluídos do JEC (Lei 9.099, art. 3º, § 2º).",
        "Vara de Família e Sucessões ou " + DEFENSORIA,
    ),
}

# Tipo de réu -> (motivo, para onde encaminhar)
REUS_EXCLUIDOS = {
    "ente_publico_estadual_municipal": (
        "Ações contra o Estado, municípios e seus órgãos não vão ao JEC: vão ao Juizado Especial da Fazenda "
        "Pública (JEFAZ, Lei 12.153/2009), que este projeto ainda não atende.",
        "Juizado Especial da Fazenda Pública (JEFAZ) da sua comarca ou " + DEFENSORIA,
    ),
    "ente_publico_federal": (
        "Ações contra a União, o INSS, a Caixa, os Correios e outros órgãos federais vão ao Juizado Especial "
        "Federal (Lei 10.259/2001), não ao JEC estadual.",
        "Juizado Especial Federal (JEF) ou Defensoria Pública da União (https://www.dpu.def.br)",
    ),
    "massa_falida": (
        "Massa falida não pode ser ré no JEC (Lei 9.099, art. 8º).",
        "um advogado",
    ),
    "insolvente_civil": (
        "Insolvente civil não pode ser réu no JEC (Lei 9.099, art. 8º).",
        "um advogado",
    ),
    "preso": (
        "Pessoa presa não pode ser ré no JEC (Lei 9.099, art. 8º).",
        DEFENSORIA,
    ),
    "incapaz": (
        "Pessoa incapaz não pode ser ré no JEC (Lei 9.099, art. 8º).",
        DEFENSORIA,
    ),
}

MATERIAS_FORO_DO_AUTOR = {"consumo", "reparacao_dano"}


def _brl(valor: float) -> str:
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def _nao_cabe(motivo: str, encaminhamento: str, base: dict) -> dict:
    triagem = {"cabe_no_jec": False, "motivo": motivo, "encaminhamento": encaminhamento, **base}
    return {"decisao": "nao_cabe", "pendencias": [], "triagem": triagem}


def _definir_foro(materia: str, autor: dict, reu: dict) -> tuple[str | None, str | None, str]:
    """Devolve (cidade do foro, uf, fundamento) segundo a Lei 9.099, art. 4º."""
    if materia in MATERIAS_FORO_DO_AUTOR:
        fundamento = (
            "Em relação de consumo e em pedido de reparação de dano, a ação pode ser proposta no domicílio do "
            "autor (Lei 9.099, art. 4º, III; CDC, art. 101, I)."
        )
        return autor.get("cidade"), autor.get("uf"), fundamento
    fundamento = (
        "Regra geral: domicílio do réu (Lei 9.099, art. 4º, I). Também é possível o local onde a obrigação "
        "deveria ser cumprida (art. 4º, II)."
    )
    return reu.get("cidade"), reu.get("uf"), fundamento


def _defensoria(uf: str | None) -> str:
    if (uf or "").strip().upper() in estados.disponiveis():
        return estados.carregar(uf).DEFENSORIA
    return DEFENSORIA_SEM_ESTADO


def avaliar(respostas: dict, salario_minimo: dict, sistemas: dict | None = None, hoje: date | None = None) -> dict:
    """Aplica as regras e devolve {"decisao", "pendencias", "triagem"}.

    decisao:
      - "cabe": triagem completa, pode seguir para a entrevista;
      - "nao_cabe": há um impedimento; explicar e encaminhar;
      - "falta_informacao": faltam respostas (ver "pendencias").

    `sistemas` e `hoje` só são passados pelos testes.
    """
    resultado = _aplicar_regras(respostas, salario_minimo, sistemas, hoje)
    triagem = resultado["triagem"]
    if triagem:
        # Defensoria do estado onde a ação vai correr; antes de haver foro, a do estado do autor.
        defensoria = _defensoria(triagem.get("uf") or (respostas.get("autor") or {}).get("uf"))
        for campo in ("motivo", "encaminhamento"):
            if campo in triagem:
                triagem[campo] = triagem[campo].replace(DEFENSORIA, defensoria)
        if "alertas" in triagem:
            triagem["alertas"] = [alerta.replace(DEFENSORIA, defensoria) for alerta in triagem["alertas"]]
    return resultado


def _aplicar_regras(respostas: dict, salario_minimo: dict, sistemas: dict | None, hoje: date | None) -> dict:
    sm = float(salario_minimo["valor"])
    teto_sem_advogado = round(MULTIPLO_SEM_ADVOGADO * sm, 2)
    teto_jec = round(MULTIPLO_TETO_JEC * sm, 2)

    base = {
        "salario_minimo": {
            "valor": sm,
            "mes_referencia": salario_minimo.get("mes_referencia"),
            "consultado_em": salario_minimo.get("consultado_em"),
            "fonte": salario_minimo.get("fonte"),
        },
        "teto_sem_advogado": teto_sem_advogado,
    }
    alertas: list[str] = list(salario_minimo.get("alertas", []))

    autor = respostas.get("autor") or {}
    reu = respostas.get("reu") or {}
    materia = respostas.get("materia")
    valor = respostas.get("valor_pretendido")

    # 1) Impedimentos definitivos: param a triagem na hora, sem precisar das outras respostas.
    if materia in MATERIAS_EXCLUIDAS:
        return _nao_cabe(*MATERIAS_EXCLUIDAS[materia], base)

    if reu.get("tipo") in REUS_EXCLUIDOS:
        return _nao_cabe(*REUS_EXCLUIDOS[reu["tipo"]], base)

    if autor.get("tipo") == "pessoa_juridica":
        return _nao_cabe(
            "Só podem entrar com ação no JEC pessoas físicas capazes, microempresas e empresas de pequeno porte "
            "(Lei 9.099, art. 8º, § 1º). Empresas de outro porte não podem ser autoras.",
            "a Justiça Comum, com um advogado",
            base,
        )

    if autor.get("tipo") == "pessoa_fisica" and autor.get("maior_e_capaz") is False:
        return _nao_cabe(
            "Pessoa menor de idade ou incapaz não pode ser autora no JEC (Lei 9.099, art. 8º).",
            DEFENSORIA,
            base,
        )

    if respostas.get("pericia_complexa") is True:
        return _nao_cabe(
            "Casos que dependem de perícia técnica complexa (laudo de engenheiro, médico, contador etc.) não "
            "combinam com o rito simples do JEC (Lei 9.099, art. 3º).",
            "a Justiça Comum, com " + DEFENSORIA,
            base,
        )

    # 2) Perguntas que ainda faltam.
    pendencias = []
    if materia not in MATERIAS:
        pendencias.append("materia")
    if reu.get("tipo") not in TIPOS_REU:
        pendencias.append("reu.tipo")
    if autor.get("tipo") not in TIPOS_AUTOR:
        pendencias.append("autor.tipo")
    if autor.get("tipo") == "pessoa_fisica" and autor.get("maior_e_capaz") is None:
        pendencias.append("autor.maior_e_capaz")
    if respostas.get("pericia_complexa") is None:
        pendencias.append("pericia_complexa")
    if not isinstance(valor, (int, float)) or isinstance(valor, bool) or valor <= 0:
        pendencias.append("valor_pretendido")

    if pendencias:
        return {"decisao": "falta_informacao", "pendencias": pendencias, "triagem": None}

    # 3) Valor da causa.
    renuncia = False
    if valor > teto_sem_advogado:
        aceita = respostas.get("aceita_renunciar_excedente")
        excedente = valor - teto_sem_advogado
        if aceita is None:
            return {"decisao": "falta_informacao", "pendencias": ["aceita_renunciar_excedente"], "triagem": None}
        if aceita is False:
            if valor <= teto_jec:
                motivo = (
                    f"O valor pedido ({_brl(valor)}) passa de 20 salários mínimos ({_brl(teto_sem_advogado)}). "
                    "Nessa faixa o JEC exige advogado (Lei 9.099, art. 9º)."
                )
                encaminhamento = "um advogado (no JEC, até 40 salários mínimos) ou a " + DEFENSORIA
            else:
                motivo = (
                    f"O valor pedido ({_brl(valor)}) passa do teto do JEC, de 40 salários mínimos "
                    f"({_brl(teto_jec)}) (Lei 9.099, art. 3º, I)."
                )
                encaminhamento = "a Justiça Comum, com " + DEFENSORIA
            return _nao_cabe(motivo, encaminhamento, base)
        renuncia = True
        alertas.append(
            f"Você aceitou abrir mão de {_brl(excedente)}: o máximo que o juiz pode conceder será "
            f"{_brl(teto_sem_advogado)} (Lei 9.099, art. 3º, § 3º). Essa renúncia não pode ser desfeita depois."
        )
        if valor > teto_jec:
            alertas.append(
                "O valor original é mais que o dobro do limite sem advogado. Antes de renunciar, considere "
                "procurar a " + DEFENSORIA + "."
            )

    # 4) Foro e sistema.
    cidade, uf, fundamento_foro = _definir_foro(materia, autor, reu)
    if not cidade or not uf:
        campo = "autor.cidade" if materia in MATERIAS_FORO_DO_AUTOR else "reu.cidade"
        return {"decisao": "falta_informacao", "pendencias": [campo], "triagem": None}

    uf = uf.strip().upper()
    if uf not in estados.disponiveis():
        atendidos = [estados.carregar(sigla) for sigla in estados.disponiveis()]
        return _nao_cabe(
            f"A comarca competente fica em {cidade}/{uf}, fora de {', '.join(e.NOME for e in atendidos)}. "
            f"O Processa Já atende só o {', '.join(e.TRIBUNAL for e in atendidos)} por enquanto.",
            f"o Juizado Especial Cível de {cidade}/{uf} (atendimento presencial ou site do tribunal local) "
            "ou a Defensoria Pública do seu estado",
            base,
        )

    sistema, alertas_sistema = estados.carregar(uf, "triagem").sistema_da_comarca(cidade, sistemas, hoje)
    alertas.extend(alertas_sistema)
    alertas.append(
        f"Municípios pequenos podem pertencer à comarca de uma cidade vizinha. Confirme a comarca de {cidade} "
        "antes do protocolo."
    )

    motivo = (
        f"Cabe no JEC sem advogado: valor de {_brl(min(valor, teto_sem_advogado))} dentro do limite de 20 "
        f"salários mínimos ({_brl(teto_sem_advogado)}), autor e réu admitidos e matéria sem perícia complexa."
    )
    triagem = {
        "cabe_no_jec": True,
        "motivo": motivo,
        "comarca": cidade,
        "uf": uf,
        "sistema": sistema,
        "renuncia_excedente": renuncia,
        "fundamento_foro": fundamento_foro,
        **base,
        "alertas": alertas,
    }
    return {"decisao": "cabe", "pendencias": [], "triagem": triagem}


def _saida_utf8() -> None:
    """No Windows o console pode não estar em UTF-8; sem isso os acentos saem quebrados."""
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Triagem do Processa Já (JEC).")
    parser.add_argument("respostas", type=Path, help="arquivo JSON com as respostas da triagem")
    parser.add_argument(
        "--salario-minimo",
        type=float,
        help="valor confirmado pelo usuário em site oficial (use só se a consulta ao Banco Central falhar)",
    )
    args = parser.parse_args(argv)
    _saida_utf8()

    with open(args.respostas, encoding="utf-8") as f:
        respostas = json.load(f)

    if args.salario_minimo:
        from datetime import datetime, timezone

        sm = {
            "valor": args.salario_minimo,
            "mes_referencia": None,
            "consultado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "fonte": "Informado pelo usuário após conferir em site oficial",
        }
    else:
        try:
            sm = consultar()
        except SalarioMinimoIndisponivel as erro:
            print(json.dumps({"erro": str(erro), "acao": "peça ao usuário o valor oficial e use --salario-minimo"},
                             ensure_ascii=False), file=sys.stderr)
            return 2

    resultado = avaliar(respostas, sm)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
