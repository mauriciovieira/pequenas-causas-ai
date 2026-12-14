"""O que é de cada estado mora em scripts/estados/<uf>/; o resto do código pede pela UF do caso."""

import copy

import pytest

import estados
from gerar_peticao import GeracaoFalhou, gerar
from test_peticao import CASO, HOJE, montar_pasta
from test_triagem import caso, rodar
from validar_caso import validar


def test_sp_e_atendido():
    assert "SP" in estados.disponiveis()
    assert estados.carregar("sp").TRIBUNAL == "TJSP"
    assert estados.carregar(" SP ", "triagem").carregar_sistemas()["jec"]["sistema_padrao"]


def test_so_pasta_de_duas_letras_com_init_e_estado(tmp_path, monkeypatch):
    for nome, com_init in [("sp", True), ("__pycache__", True), ("rj", False), ("abc", True), ("BA", True)]:
        (tmp_path / nome).mkdir()
        if com_init:
            (tmp_path / nome / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "mg").write_text("arquivo, não pasta", encoding="utf-8")
    monkeypatch.setattr(estados, "PASTA", tmp_path)
    assert estados.disponiveis() == ["SP"]


@pytest.mark.parametrize("uf", [None, "", "PR", "../sp", "sp/../sp", "sp.triagem", "__pycache__", "s"])
def test_uf_fora_da_lista_nunca_vira_import(uf):
    with pytest.raises(estados.EstadoNaoAtendido):
        estados.carregar(uf)


def test_triagem_grava_a_uf_do_foro():
    assert rodar(caso())["triagem"]["uf"] == "SP"
    assert rodar(caso(autor__uf=" sp "))["triagem"]["uf"] == "SP"


def test_caso_sem_uf_nao_vira_sp_em_silencio(tmp_path):
    sem_uf = copy.deepcopy(CASO)
    del sem_uf["triagem"]["uf"]
    with pytest.raises(estados.EstadoNaoAtendido, match='"uf"'):
        estados.do_caso(sem_uf)
    assert any('"uf"' in erro for erro in validar(sem_uf, hoje=HOJE, exemplo=True)["erros"])
    with pytest.raises(GeracaoFalhou, match='"uf"'):
        gerar(montar_pasta(tmp_path, sem_uf, com_jurisprudencia=False), hoje=HOJE)


def test_recusa_antes_do_foro_indica_a_defensoria_do_estado_do_autor():
    de_sp = rodar(caso(materia="familia"))["triagem"]["encaminhamento"]
    assert "Defensoria Pública do Estado de São Paulo" in de_sp
    for respostas in (caso(materia="familia", autor__uf="PR"), {"materia": "familia"}):
        de_fora = rodar(respostas)["triagem"]["encaminhamento"]
        assert "Defensoria Pública do seu estado" in de_fora
        assert "São Paulo" not in de_fora


@pytest.mark.parametrize("respostas", [
    caso(), caso(materia="trabalhista"), caso(reu__tipo="preso"), caso(pericia_complexa=True),
    caso(autor__uf="PR"), caso(valor_pretendido=90000.0, aceita_renunciar_excedente=True),
    caso(valor_pretendido=40000.0, aceita_renunciar_excedente=False),
])
def test_marcador_da_defensoria_nunca_chega_ao_usuario(respostas):
    triagem = rodar(respostas)["triagem"]
    textos = [triagem["motivo"], triagem.get("encaminhamento", ""), *triagem.get("alertas", [])]
    assert "{" not in "".join(textos)
