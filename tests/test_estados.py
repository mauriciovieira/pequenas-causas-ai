"""O que é de cada estado mora em scripts/estados/<uf>/; o resto do código pede pela UF do caso."""

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

import estados
import jurisprudencia as jur
from gerar_peticao import GeracaoFalhou, gerar
from test_peticao import CASO, HOJE, montar_pasta
from test_triagem import caso, rodar
from validar_caso import validar
from validar_jurisprudencia import validar as validar_jurisprudencia

RAIZ = Path(__file__).resolve().parent.parent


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


# --- Jurisprudência -----------------------------------------------------------------------------


def pasta_de_caso(tmp_path, uf):
    pasta = tmp_path / "caso"
    pasta.mkdir()
    (pasta / "caso.json").write_text(json.dumps({"id": "2026-12-13-teste", "triagem": {"uf": uf}}), encoding="utf-8")
    return pasta


def buscar(tmp_path, **kw):
    return jur.buscar("produto", cache_dir=tmp_path / "cache", fonte=lambda *a: [], dormir=lambda s: None, **kw)


def test_busca_sem_caso_e_sem_uf_e_recusada(tmp_path):
    with pytest.raises(estados.EstadoNaoAtendido):
        buscar(tmp_path)
    assert buscar(tmp_path, uf="sp")["resultados"] == []


def test_busca_usa_o_estado_do_caso(tmp_path):
    with pytest.raises(estados.EstadoNaoAtendido):
        buscar(tmp_path, pasta_caso=pasta_de_caso(tmp_path, "PR"))


def test_uf_pedida_diferente_da_do_caso_e_recusada(tmp_path):
    with pytest.raises(ValueError, match="O caso é de SP"):
        buscar(tmp_path, pasta_caso=pasta_de_caso(tmp_path, "SP"), uf="PR")


def test_cache_de_um_estado_nao_serve_a_outro():
    assert jur._chave("produto", "colegio_recursal", "SP") != jur._chave("produto", "colegio_recursal", "BA")


def test_validador_de_jurisprudencia_exige_o_estado_do_caso(tmp_path):
    dados = {"caso_id": "2026-12-13-teste", "gerado_em": "2026-12-13T12:00:00+00:00", "decisoes": []}
    r = validar_jurisprudencia(dados, tmp_path, verificar=None)
    assert not r["valido"] and "estado do caso" in r["erros"][0]


def test_fonte_do_estado_nao_importa_o_motor():
    """O motor roda como __main__: se a fonte o importasse, haveria duas cópias dele e de suas exceções."""
    for uf in estados.disponiveis():
        codigo = (estados.PASTA / uf.lower() / "jurisprudencia.py").read_text(encoding="utf-8")
        assert "import jurisprudencia" not in codigo and "from jurisprudencia" not in codigo


def test_linha_de_comando_da_busca_devolve_erro_em_json():
    r = subprocess.run([sys.executable, str(RAIZ / "scripts" / "jurisprudencia.py"), "buscar", "produto"],
                       capture_output=True)
    assert r.returncode == 1
    assert "estado" in json.loads(r.stderr.decode("utf-8"))["erro"]


def test_identificador_da_decisao_nunca_vira_caminho(tmp_path, monkeypatch):
    """O primeiro identificador vira nome de arquivo: o motor confere, mesmo que a fonte do estado não confira."""
    from estados.sp import jurisprudencia as sp

    monkeypatch.setattr(sp, "link_inteiro_teor", lambda *ids: "https://exemplo.invalid/x.pdf")
    with pytest.raises(ValueError, match="inválido"):
        jur.baixar_inteiro_teor(pasta_de_caso(tmp_path, "SP"), "../../fora", "1", baixar=lambda url: b"%PDF-1.7")
    assert not (tmp_path / "fora.pdf").exists()
