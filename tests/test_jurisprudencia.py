"""Busca de jurisprudência e validação do jurisprudencia.json (Fase 3). Sem rede, salvo --rede."""

import json
from datetime import date
from pathlib import Path

import pytest

import jurisprudencia as jur
from estados.sp import jurisprudencia as jur_sp
from estados.sp import mcp as mcp_sp
from validar_jurisprudencia import validar

HOJE = date(2026, 12, 13)

LINHA_OK = {
    "processo": "1000475-83.2024.8.26.0458",
    "cd_acordao": "2423195",
    "cd_foro": "9061",
    "classe_assunto": "Recurso Inominado Cível / Perdas e Danos",
    "relator": "Relator Exemplo",
    "comarca": "Piratininga",
    "orgao_julgador": "7ª Turma Recursal Cível",
    "data_julgamento": "09/12/2026",
    "data_publicacao": "10/12/2026",
    "ementa": "JUIZADO ESPECIAL CÍVEL. RECURSO INOMINADO. Produto não entregue.   Dano moral configurado. "
              "Sentença mantida.",
}


class FonteFalsa:
    def __init__(self, linhas=None, erro=None):
        self.linhas = [LINHA_OK] if linhas is None else linhas
        self.erro = erro
        self.chamadas = []

    def __call__(self, termos, baixar_sg, inicio, fim):
        self.chamadas.append((termos, baixar_sg, inicio, fim))
        if self.erro:
            raise self.erro
        return self.linhas


@pytest.fixture
def ambiente(tmp_path):
    pasta_caso = tmp_path / "casos" / "2026-12-13-teste"
    pasta_caso.mkdir(parents=True)
    caso = {"id": "2026-12-13-teste", "triagem": {"uf": "SP"},
            "pedidos": [{"tipo": "restituicao"}, {"tipo": "danos_morais"}]}
    (pasta_caso / "caso.json").write_text(json.dumps(caso), encoding="utf-8")
    return pasta_caso, tmp_path / "cache"


def rodar(ambiente, fonte, termos="produto não entregue dano moral", **kw):
    pasta_caso, cache = ambiente
    return jur.buscar(termos, pasta_caso=pasta_caso, cache_dir=cache, fonte=fonte, hoje=HOJE,
                      dormir=lambda s: None, **kw)


# --- Busca --------------------------------------------------------------------------------------


def test_normaliza_resultado_com_link_oficial(ambiente):
    r = rodar(ambiente, FonteFalsa())
    d = r["resultados"][0]
    assert d["tribunal"] == "TJSP"
    assert d["origem"] == "colegio_recursal"
    assert d["data_julgamento"] == "2026-12-09"
    assert d["link"] == ("https://esaj.tjsp.jus.br/cjsg/getArquivo.do?cdAcordao=2423195&cdForo=9061"
                         "&casChecked=true")
    assert "  " not in d["ementa"]


def test_colegio_recursal_e_o_padrao_e_janela_de_12_meses(ambiente):
    fonte = FonteFalsa()
    rodar(ambiente, fonte)
    termos, baixar_sg, inicio, fim = fonte.chamadas[0]
    assert baixar_sg is False
    assert (inicio, fim) == ("14/12/2025", "13/12/2026")


def test_segundo_grau(ambiente):
    fonte = FonteFalsa()
    r = rodar(ambiente, fonte, origem="segundo_grau")
    assert fonte.chamadas[0][1] is True
    assert r["resultados"][0]["origem"] == "segundo_grau"


def test_linhas_incompletas_sao_descartadas(ambiente):
    ruins = [dict(LINHA_OK, cd_acordao=""), dict(LINHA_OK, data_julgamento="ontem"), dict(LINHA_OK, processo="")]
    r = rodar(ambiente, FonteFalsa(linhas=ruins + [LINHA_OK]))
    assert len(r["resultados"]) == 1


def test_cache_evita_nova_consulta_e_nao_conta_limite(ambiente):
    fonte = FonteFalsa()
    primeira = rodar(ambiente, fonte)
    segunda = rodar(ambiente, fonte, termos="  Produto NÃO entregue   dano moral ")
    assert len(fonte.chamadas) == 1
    assert primeira["do_cache"] is False and segunda["do_cache"] is True
    contagem = json.loads((ambiente[0] / "jurisprudencia" / "consultas.json").read_text(encoding="utf-8"))
    assert contagem["consultas_novas"] == 1


def test_limite_de_consultas_por_caso(ambiente):
    fonte = FonteFalsa()
    for i in range(jur.MAX_CONSULTAS_POR_CASO):
        rodar(ambiente, fonte, termos=f"termo {i}")
    with pytest.raises(jur.LimiteDeConsultas):
        rodar(ambiente, fonte, termos="mais um termo")


def test_pausa_entre_consultas(ambiente, tmp_path):
    esperas = []
    pasta_caso, cache = ambiente
    for termos in ("a b", "c d"):
        jur.buscar(termos, pasta_caso=pasta_caso, cache_dir=cache, fonte=FonteFalsa(), hoje=HOJE,
                   dormir=esperas.append)
    assert esperas and esperas[-1] > 0


def test_registro_de_buscas_por_caso(ambiente):
    rodar(ambiente, FonteFalsa())
    registro = json.loads((ambiente[0] / "jurisprudencia" / "buscas.json").read_text(encoding="utf-8"))
    assert registro["buscas"][0]["resultados"][0]["cd_acordao"] == "2423195"


@pytest.mark.parametrize("termos", ["", "   ", "x" * 121])
def test_termos_invalidos(ambiente, termos):
    with pytest.raises(ValueError):
        rodar(ambiente, FonteFalsa(), termos=termos)


def test_origem_invalida(ambiente):
    with pytest.raises(ValueError):
        rodar(ambiente, FonteFalsa(), origem="stf")


def test_falha_da_fonte_vira_busca_falhou(ambiente):
    with pytest.raises(jur.BuscaFalhou):
        rodar(ambiente, lambda *a: (_ for _ in ()).throw(jur.BuscaFalhou("fora do ar")))


def test_limita_quantidade_de_resultados(ambiente):
    linhas = [dict(LINHA_OK, cd_acordao=str(1000 + i)) for i in range(20)]
    r = rodar(ambiente, FonteFalsa(linhas=linhas))
    assert len(r["resultados"]) == jur.MAX_RESULTADOS


def test_link_exige_codigos_numericos():
    with pytest.raises(ValueError):
        jur_sp.link_inteiro_teor("123&x=1", "9061")


def test_baixar_inteiro_teor_confere_pdf(ambiente):
    pasta_caso, _ = ambiente
    r = jur.baixar_inteiro_teor(pasta_caso, "2423195", "9061", baixar=lambda url: b"%PDF-1.7 conteudo")
    assert r["link_verificado"] and Path(r["arquivo"]).exists()
    with pytest.raises(jur.BuscaFalhou):
        jur.baixar_inteiro_teor(pasta_caso, "2423195", "9061", baixar=lambda url: b"<html>erro</html>")


# --- Validação do jurisprudencia.json -----------------------------------------------------------


def decisao(**mudancas):
    base = {
        "tribunal": "TJSP",
        "origem": "colegio_recursal",
        "processo": LINHA_OK["processo"],
        "orgao_julgador": LINHA_OK["orgao_julgador"],
        "relator": LINHA_OK["relator"],
        "data_julgamento": "2026-12-09",
        "ementa_trecho": "Produto não entregue. Dano moral configurado.",
        "link": jur_sp.link_inteiro_teor("2423195", "9061"),
        "cd_acordao": "2423195",
        "cd_foro": "9061",
        "consultado_em": "2026-12-13T12:00:00+00:00",
        "pedidos_relacionados": ["danos_morais"],
        "por_que_se_aplica": "Mesma situação: compra não entregue.",
    }
    base.update(mudancas)
    return base


def arquivo(*decisoes, **extra):
    return {"caso_id": "2026-12-13-teste", "gerado_em": "2026-12-13T12:00:00+00:00",
            "decisoes": list(decisoes), **extra}


def validar_com_busca(ambiente, dados, link_ok=True):
    rodar(ambiente, FonteFalsa())
    return validar(dados, ambiente[0], verificar=lambda url: link_ok)


def test_decisao_valida(ambiente):
    r = validar_com_busca(ambiente, arquivo(decisao()))
    assert r["valido"], r["erros"]


def test_decisao_inventada_e_recusada(ambiente):
    r = validar_com_busca(ambiente, arquivo(decisao(cd_acordao="999", link=jur_sp.link_inteiro_teor("999", "9061"))))
    assert any("não veio de nenhuma busca" in e for e in r["erros"])


def test_dados_alterados_sao_recusados(ambiente):
    r = validar_com_busca(ambiente, arquivo(decisao(orgao_julgador="1ª Turma Recursal Cível")))
    assert any("orgao_julgador" in e for e in r["erros"])


def test_trecho_de_ementa_inventado_e_recusado(ambiente):
    r = validar_com_busca(ambiente, arquivo(decisao(ementa_trecho="Dano moral de R$ 10.000,00 é devido.")))
    assert any("trecho da ementa" in e for e in r["erros"])


def test_link_que_nao_abre_e_recusado(ambiente):
    r = validar_com_busca(ambiente, arquivo(decisao()), link_ok=False)
    assert any("não abriu um PDF" in e for e in r["erros"])


def test_link_diferente_do_codigo_e_recusado(ambiente):
    r = validar_com_busca(ambiente, arquivo(decisao(link=jur_sp.link_inteiro_teor("2423196", "9061"))))
    assert any("não corresponde" in e for e in r["erros"])


def test_pedido_que_nao_existe_no_caso(ambiente):
    r = validar_com_busca(ambiente, arquivo(decisao(pedidos_relacionados=["tutela_urgencia"])))
    assert any("não existem no caso.json" in e for e in r["erros"])


def test_no_maximo_tres_decisoes(ambiente):
    r = validar_com_busca(ambiente, arquivo(*[decisao()] * 4))
    assert not r["valido"]


def test_decisao_repetida(ambiente):
    r = validar_com_busca(ambiente, arquivo(decisao(), decisao()))
    assert any("mais de uma vez" in e for e in r["erros"])


def test_sem_citacao_exige_motivo(ambiente):
    assert not validar_com_busca(ambiente, arquivo())["valido"]
    r = validar_com_busca(ambiente, arquivo(sem_citacao_motivo="Nenhuma decisão parecida nos últimos 12 meses."))
    assert r["valido"]
    assert r["avisos"]


def test_numero_de_processo_fora_do_padrao_cnj(ambiente):
    r = validar_com_busca(ambiente, arquivo(decisao(processo="123")))
    assert not r["valido"]


def test_caso_id_diferente(ambiente):
    dados = arquivo(decisao())
    dados["caso_id"] = "2026-12-13-outro"
    r = validar_com_busca(ambiente, dados)
    assert any("caso_id" in e for e in r["erros"])


# --- MCP e instalador ---------------------------------------------------------------------------


def test_servidor_mcp_registra_as_ferramentas():
    import asyncio

    import mcp_jurisprudencia as servidor_mcp

    ferramentas = asyncio.run(servidor_mcp.servidor.list_tools())
    nomes = {f.name for f in ferramentas}
    assert {"buscar_jurisprudencia_tjsp", "baixar_acordao_tjsp"} <= nomes


def test_mcp_recusa_caso_id_perigoso():
    resposta = mcp_sp.buscar_jurisprudencia_tjsp("produto", caso_id="../../etc")
    assert "erro" in resposta


def test_mcp_esta_no_mcp_json():
    raiz = Path(__file__).resolve().parent.parent
    config = json.loads((raiz / ".mcp.json").read_text(encoding="utf-8"))
    assert config["mcpServers"]["processa-ja-jurisprudencia"]["args"] == ["scripts/mcp_jurisprudencia.py"]


def test_instalador_brlaw_monta_comandos():
    import instalar_brlaw

    comandos = instalar_brlaw.comandos_de_cadastro(Path("ferramentas/brlaw_mcp_server"))
    assert comandos["Claude Code"].startswith("claude mcp add brlaw -- uv --directory")
    assert "run serve" in comandos["Codex"]


# --- Rede (pytest --rede) -----------------------------------------------------------------------


@pytest.mark.rede
def test_busca_real_nos_colegios_recursais(tmp_path):
    r = jur.buscar("produto não entregue dano moral", cache_dir=tmp_path, uf="SP")
    assert r["resultados"], "o TJSP não devolveu resultados"
    d = r["resultados"][0]
    assert "Turma Recursal" in d["orgao_julgador"]
    assert jur.verificar_link(d["link"])
