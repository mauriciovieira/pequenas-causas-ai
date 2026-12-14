"""Cenários da triagem (Fase 1). Salário mínimo injetado: nenhum teste depende de rede."""

import copy
import json
from datetime import date
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from estados.sp.triagem import carregar_sistemas
from triagem import avaliar

RAIZ = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((RAIZ / "schemas" / "caso.schema.json").read_text(encoding="utf-8"))
VALIDADOR_TRIAGEM = Draft202012Validator(SCHEMA["properties"]["triagem"])

SM = {
    "valor": 1621.0,
    "mes_referencia": "2026-12-01",
    "consultado_em": "2026-12-13T12:00:00+00:00",
    "fonte": "teste",
    "alertas": [],
}
HOJE = date(2026, 12, 13)
TETO = 20 * 1621.0  # 32.420,00

CASO_BASE = {
    "valor_pretendido": 3450.0,
    "materia": "consumo",
    "pericia_complexa": False,
    "autor": {"tipo": "pessoa_fisica", "maior_e_capaz": True, "cidade": "Campinas", "uf": "SP"},
    "reu": {"tipo": "pessoa_juridica_privada", "cidade": "Barueri", "uf": "SP"},
    "aceita_renunciar_excedente": None,
}


def caso(**mudancas):
    c = copy.deepcopy(CASO_BASE)
    for chave, valor in mudancas.items():
        if "__" in chave:
            parte, campo = chave.split("__")
            c[parte][campo] = valor
        else:
            c[chave] = valor
    return c


def rodar(respostas, sistemas=None):
    resultado = avaliar(respostas, SM, sistemas=sistemas, hoje=HOJE)
    if resultado["triagem"] is not None:
        erros = list(VALIDADOR_TRIAGEM.iter_errors(resultado["triagem"]))
        assert not erros, [e.message for e in erros]
    return resultado


# --- Os 5 cenários exigidos pelo BRIEFING -------------------------------------------------------


def test_cabe_compra_nao_entregue():
    r = rodar(caso())
    assert r["decisao"] == "cabe"
    t = r["triagem"]
    assert t["cabe_no_jec"] is True
    assert t["comarca"] == "Campinas"  # consumo: domicílio do autor
    assert t["sistema"] == "eproc"
    assert t["renuncia_excedente"] is False
    assert t["teto_sem_advogado"] == TETO
    assert t["salario_minimo"]["valor"] == 1621.0


def test_valor_alto_sem_renuncia_nao_cabe():
    r = rodar(caso(valor_pretendido=50_000.0, aceita_renunciar_excedente=False))
    assert r["decisao"] == "nao_cabe"
    assert "20 salários mínimos" in r["triagem"]["motivo"]
    assert "advogado" in r["triagem"]["encaminhamento"]


def test_pericia_complexa_nao_cabe():
    r = rodar(caso(pericia_complexa=True))
    assert r["decisao"] == "nao_cabe"
    assert "perícia" in r["triagem"]["motivo"]


def test_ente_publico_vai_para_jefaz():
    r = rodar(caso(reu__tipo="ente_publico_estadual_municipal"))
    assert r["decisao"] == "nao_cabe"
    assert "JEFAZ" in r["triagem"]["motivo"]


def test_trabalhista_nao_cabe():
    r = rodar(caso(materia="trabalhista"))
    assert r["decisao"] == "nao_cabe"
    assert "Justiça do Trabalho" in r["triagem"]["motivo"]


# --- Cenários adicionais ------------------------------------------------------------------------


def test_ente_publico_federal_vai_para_jef():
    r = rodar(caso(reu__tipo="ente_publico_federal"))
    assert r["decisao"] == "nao_cabe"
    assert "Juizado Especial Federal" in r["triagem"]["motivo"]


@pytest.mark.parametrize("materia", ["familia", "alimentos", "estado_capacidade", "fiscal", "falencia",
                                     "acidente_trabalho", "heranca"])
def test_materias_excluidas_pela_lei_9099(materia):
    r = rodar(caso(materia=materia))
    assert r["decisao"] == "nao_cabe"
    assert r["triagem"]["encaminhamento"]


def test_impedimento_tem_prioridade_sobre_pendencias():
    # Trabalhista já basta para encerrar, mesmo sem o valor.
    r = rodar(caso(materia="trabalhista", valor_pretendido=None))
    assert r["decisao"] == "nao_cabe"


def test_valor_acima_do_limite_pergunta_renuncia():
    r = rodar(caso(valor_pretendido=35_000.0))
    assert r["decisao"] == "falta_informacao"
    assert r["pendencias"] == ["aceita_renunciar_excedente"]


def test_renuncia_ao_excedente_aceita():
    r = rodar(caso(valor_pretendido=35_000.0, aceita_renunciar_excedente=True))
    assert r["decisao"] == "cabe"
    assert r["triagem"]["renuncia_excedente"] is True
    assert any("não pode ser desfeita" in a for a in r["triagem"]["alertas"])


def test_renuncia_de_valor_acima_de_40_sm_alerta_defensoria():
    r = rodar(caso(valor_pretendido=80_000.0, aceita_renunciar_excedente=True))
    assert r["decisao"] == "cabe"
    assert any("mais que o dobro" in a for a in r["triagem"]["alertas"])


def test_valor_acima_do_teto_do_jec_sem_renuncia():
    r = rodar(caso(valor_pretendido=80_000.0, aceita_renunciar_excedente=False))
    assert r["decisao"] == "nao_cabe"
    assert "40 salários mínimos" in r["triagem"]["motivo"]


def test_valor_exatamente_no_limite_cabe_sem_renuncia():
    r = rodar(caso(valor_pretendido=TETO))
    assert r["decisao"] == "cabe"
    assert r["triagem"]["renuncia_excedente"] is False


def test_empresa_que_nao_e_me_epp_nao_pode_ser_autora():
    r = rodar(caso(autor__tipo="pessoa_juridica"))
    assert r["decisao"] == "nao_cabe"
    assert "microempresas" in r["triagem"]["motivo"]


@pytest.mark.parametrize("tipo", ["microempresa", "empresa_pequeno_porte"])
def test_me_e_epp_podem_ser_autoras(tipo):
    r = rodar(caso(autor__tipo=tipo))
    assert r["decisao"] == "cabe"


def test_autor_menor_de_idade_nao_cabe():
    r = rodar(caso(autor__maior_e_capaz=False))
    assert r["decisao"] == "nao_cabe"


@pytest.mark.parametrize("tipo", ["massa_falida", "insolvente_civil", "preso", "incapaz"])
def test_reus_excluidos_pelo_art_8(tipo):
    r = rodar(caso(reu__tipo=tipo))
    assert r["decisao"] == "nao_cabe"
    assert "art. 8º" in r["triagem"]["motivo"]


def test_cobranca_usa_domicilio_do_reu():
    r = rodar(caso(materia="cobranca"))
    assert r["decisao"] == "cabe"
    assert r["triagem"]["comarca"] == "Barueri"
    assert "art. 4º, I" in r["triagem"]["fundamento_foro"]


def test_comarca_fora_de_sp_nao_cabe_neste_projeto():
    r = rodar(caso(autor__cidade="Curitiba", autor__uf="PR"))
    assert r["decisao"] == "nao_cabe"
    assert "TJSP" in r["triagem"]["motivo"]


def test_respostas_vazias_listam_pendencias():
    r = rodar({})
    assert r["decisao"] == "falta_informacao"
    assert set(r["pendencias"]) >= {"materia", "reu.tipo", "autor.tipo", "pericia_complexa", "valor_pretendido"}


def test_cidade_faltando_vira_pendencia():
    r = rodar(caso(autor__cidade=None))
    assert r["decisao"] == "falta_informacao"
    assert r["pendencias"] == ["autor.cidade"]


@pytest.mark.parametrize("valor", [0, -10, "mil reais", True])
def test_valor_invalido_vira_pendencia(valor):
    r = rodar(caso(valor_pretendido=valor))
    assert r["decisao"] == "falta_informacao"
    assert "valor_pretendido" in r["pendencias"]


def test_teto_acompanha_o_salario_minimo_consultado():
    sm = dict(SM, valor=2000.0)
    r = avaliar(caso(valor_pretendido=35_000.0), sm, hoje=HOJE)
    assert r["decisao"] == "cabe"  # 20 x 2000 = 40.000
    assert r["triagem"]["teto_sem_advogado"] == 40_000.0


# --- Sistema eproc / e-SAJ ----------------------------------------------------------------------


def test_comarca_em_excecao_usa_esaj():
    sistemas = carregar_sistemas()
    sistemas["jec"]["excecoes_esaj"] = ["Campinas"]
    r = rodar(caso(), sistemas=sistemas)
    assert r["triagem"]["sistema"] == "esaj"


def test_dado_de_sistema_vencido_gera_alerta():
    sistemas = carregar_sistemas()
    sistemas["verificado_em"] = "2025-01-01"
    r = rodar(caso(), sistemas=sistemas)
    assert any("Confirme na consulta oficial" in a for a in r["triagem"]["alertas"])


def test_arquivo_de_sistemas_tem_fonte_e_data():
    sistemas = carregar_sistemas()
    assert date.fromisoformat(sistemas["verificado_em"])
    assert sistemas["jec"]["sistema_padrao"] in {"eproc", "esaj"}
    assert all(f["url"].startswith("https://www.tjsp.jus.br/") for f in sistemas["jec"]["fontes"])


# --- Contrato de dados --------------------------------------------------------------------------


def test_caso_exemplo_valida_contra_o_schema():
    exemplo = json.loads((RAIZ / "exemplos" / "caso-exemplo.json").read_text(encoding="utf-8"))
    erros = list(Draft202012Validator(SCHEMA).iter_errors(exemplo))
    assert not erros, [e.message for e in erros]


def test_schema_exige_comarca_quando_cabe():
    triagem = {"cabe_no_jec": True, "motivo": "x"}
    assert list(VALIDADOR_TRIAGEM.iter_errors(triagem))
    assert not list(VALIDADOR_TRIAGEM.iter_errors({"cabe_no_jec": False, "motivo": "x"}))
