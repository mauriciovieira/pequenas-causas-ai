"""Geração, conferência e aprovação da petição (Fase 4). Sem rede."""

import copy
import json
from datetime import date
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

import jurisprudencia as jur
from aprovar_peticao import aprovar, verificar
from conferir_peticao import artigos_permitidos, conferir
from gerar_peticao import GeracaoFalhou, gerar, nome_da_acao, valor_extenso

RAIZ = Path(__file__).resolve().parent.parent
HOJE = date(2026, 12, 13)
CASO = json.loads((RAIZ / "exemplos" / "caso-exemplo.json").read_text(encoding="utf-8"))
REDACAO = json.loads((RAIZ / "exemplos" / "redacao-exemplo.json").read_text(encoding="utf-8"))

LINHA = {
    "processo": "1012235-90.2024.8.26.0664",
    "cd_acordao": "2380688",
    "cd_foro": "9061",
    "classe_assunto": "Recurso Inominado Cível",
    "relator": "Relator Exemplo",
    "comarca": "Votuporanga",
    "orgao_julgador": "5ª Turma Recursal Cível",
    "data_julgamento": "23/10/2026",
    "data_publicacao": "23/10/2026",
    "ementa": "COMPRA E VENDA PELA INTERNET. NÃO ENTREGA DOS PRODUTOS ADQUIRIDOS. DANOS MORAIS. "
              "MANUTENÇÃO DO QUANTUM INDENIZATÓRIO DE R$ 2.000,00.",
}


def montar_pasta(tmp_path, caso=None, redacao=None, com_jurisprudencia=True):
    caso = caso or CASO
    pasta = tmp_path / "casos" / caso["id"]
    pasta.mkdir(parents=True)
    (pasta / "caso.json").write_text(json.dumps(caso, ensure_ascii=False), encoding="utf-8")
    (pasta / "redacao.json").write_text(json.dumps(redacao or REDACAO, ensure_ascii=False), encoding="utf-8")
    if com_jurisprudencia:
        resposta = jur.buscar("produto não entregue", pasta_caso=pasta, cache_dir=tmp_path / "cache",
                              fonte=lambda *a: [LINHA], hoje=HOJE, dormir=lambda s: None)
        r = resposta["resultados"][0]
        decisao = {k: r[k] for k in ["tribunal", "origem", "processo", "orgao_julgador", "relator",
                                     "data_julgamento", "link", "cd_acordao", "cd_foro", "consultado_em"]}
        decisao |= {"ementa_trecho": "NÃO ENTREGA DOS PRODUTOS ADQUIRIDOS. DANOS MORAIS.",
                    "pedidos_relacionados": ["danos_morais"], "por_que_se_aplica": "Mesma situação."}
        dados = {"caso_id": caso["id"], "gerado_em": "2026-12-13T12:00:00+00:00", "decisoes": [decisao]}
        (pasta / "jurisprudencia.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return pasta


def gerar_e_conferir(tmp_path, caso=None, redacao=None, **kw):
    pasta = montar_pasta(tmp_path, caso, redacao, **kw)
    gerar(pasta, hoje=HOJE)
    return pasta, conferir(pasta)


def redacao_com(**mudancas):
    r = copy.deepcopy(REDACAO)
    r.update(mudancas)
    return r


def com_paragrafo_no_direito(texto):
    r = copy.deepcopy(REDACAO)
    r["direito"][0]["paragrafos"].append(texto)
    return r


# --- Geração ------------------------------------------------------------------------------------


def test_peticao_do_exemplo_passa_na_conferencia(tmp_path):
    pasta, resultado = gerar_e_conferir(tmp_path)
    assert resultado == {"aprovada_na_conferencia": True, "erros": [], "avisos": []}
    md = (pasta / "peticao.md").read_text(encoding="utf-8")
    for trecho in ["JUIZADO ESPECIAL CÍVEL DA COMARCA DE CIDADE FICTÍCIA – SP",
                   "AÇÃO DE RESTITUIÇÃO DE VALORES C/C INDENIZAÇÃO POR DANOS MORAIS",
                   "inscrito(a) no CPF sob o nº 000.000.000-00", "(doc. 3)", "(doc. 5)",
                   "## I – DOS FATOS", "## II – DO DIREITO", "### Da jurisprudência",
                   "processo nº 1012235-90.2024.8.26.0664, julgado em 23/10/2026",
                   "cdAcordao=2380688&cdForo=9061&casChecked=true",
                   "b) a inversão do ônus da prova", "c.1)", "no valor de R$ 450,00;",
                   "no valor de R$ 3.000,00.",
                   "R$ 3.450,00 (três mil quatrocentos e cinquenta reais)",
                   "Cidade Fictícia, 13 de dezembro de 2026.", "Doc. 5 – Protocolos de reclamação."]:
        assert trecho in md, trecho
    pdf = (pasta / "peticao.pdf").read_bytes()
    assert pdf.startswith(b"%PDF-") and pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") >= 1


def test_pdf_e_deterministico(tmp_path):
    pasta = montar_pasta(tmp_path)
    primeiro = gerar(pasta, hoje=HOJE)["sha256_pdf"]
    assert gerar(pasta, hoje=HOJE)["sha256_pdf"] == primeiro


def test_sem_jurisprudencia_nao_cria_topico(tmp_path):
    pasta, resultado = gerar_e_conferir(tmp_path, com_jurisprudencia=False)
    assert resultado["aprovada_na_conferencia"], resultado
    assert "Da jurisprudência" not in (pasta / "peticao.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("valor,extenso", [
    (3450, "três mil quatrocentos e cinquenta reais"),
    (1500, "mil e quinhentos reais"),
    (100, "cem reais"),
    (101, "cento e um reais"),
    (1, "um real"),
    (0.01, "um centavo"),
    (2050.5, "dois mil e cinquenta reais e cinquenta centavos"),
    (21000, "vinte e um mil reais"),
    (32420, "trinta e dois mil quatrocentos e vinte reais"),
    (1_000_000, "um milhão de reais"),
])
def test_valor_por_extenso(valor, extenso):
    assert valor_extenso(valor) == extenso


@pytest.mark.parametrize("tipos,nome", [
    (["restituicao", "danos_morais"], "AÇÃO DE RESTITUIÇÃO DE VALORES C/C INDENIZAÇÃO POR DANOS MORAIS"),
    (["danos_morais", "declaratoria"], "AÇÃO DECLARATÓRIA C/C INDENIZAÇÃO POR DANOS MORAIS"),
    (["obrigacao_de_fazer", "tutela_urgencia"], "AÇÃO DE OBRIGAÇÃO DE FAZER COM PEDIDO DE TUTELA DE URGÊNCIA"),
    (["outro"], "AÇÃO DE CONHECIMENTO"),
])
def test_nome_da_acao(tipos, nome):
    assert nome_da_acao([{"tipo": t} for t in tipos]) == nome


def test_prova_inexistente_nos_fatos(tmp_path):
    with pytest.raises(GeracaoFalhou, match="p9"):
        gerar_e_conferir(tmp_path, redacao=redacao_com(fatos=["Em 05/10/2026, comprou [p9]."]))


def test_redacao_de_outro_caso(tmp_path):
    with pytest.raises(GeracaoFalhou, match="outro caso"):
        gerar_e_conferir(tmp_path, redacao=redacao_com(caso_id="2026-01-01-outro"))


def test_redacao_fora_do_formato(tmp_path):
    with pytest.raises(GeracaoFalhou, match="formato"):
        gerar_e_conferir(tmp_path, redacao=redacao_com(direito=[]))


def test_renuncia_ao_excedente(tmp_path):
    caso = copy.deepcopy(CASO)
    caso["triagem"]["renuncia_excedente"] = True
    pasta, resultado = gerar_e_conferir(tmp_path, caso=caso)
    assert resultado["aprovada_na_conferencia"], resultado
    md = (pasta / "peticao.md").read_text(encoding="utf-8")
    assert "DA RENÚNCIA AO EXCEDENTE" in md and "(R$ 32.420,00)" in md


def test_microempresa_autora_e_varios_reus(tmp_path):
    caso = copy.deepcopy(CASO)
    caso["autor"] = {"tipo": "microempresa", "nome": "Padaria Exemplo Ltda.", "documento": "00.000.000/0002-00",
                     "representante": "Fulano de Tal", "endereco": CASO["autor"]["endereco"]}
    segundo = copy.deepcopy(CASO["reus"][0]) | {"nome": "Transportadora Exemplo S.A.", "nome_fantasia": "Transp"}
    caso["reus"].append(segundo)
    pasta, resultado = gerar_e_conferir(tmp_path, caso=caso)
    assert resultado["aprovada_na_conferencia"], resultado
    md = (pasta / "peticao.md").read_text(encoding="utf-8")
    assert "microempresa, inscrita no CNPJ" in md and "neste ato representada por Fulano de Tal" in md
    assert "a citação das partes rés" in md and "TRANSPORTADORA EXEMPLO S.A." in md


# --- Conferência ---------------------------------------------------------------------------------


@pytest.mark.parametrize("texto,erro", [
    ("A parte autora gastou R$ 80,00 com transporte.", "Valor que não está no caso: R$ 80,00"),
    ("A ré prometeu devolver 200 reais.", "Valor que não está no caso: R$ 200,00"),
    ("Em 02/11/2026 houve nova tentativa.", "Data que não está no caso: 02/11/2026"),
    ("Em 3 de novembro de 2026 houve nova tentativa.", "Data que não está no caso: 03/11/2026"),
    ("Em março de 2026 houve outra compra.", "Mês/ano que não está no caso: março de 2026"),
    ("Veja o processo 0000001-11.2025.8.26.0100.", "Processo citado que não está no jurisprudencia.json"),
    ("Aplica-se a Súmula 479.", "súmula"),
    ("Como decidiu o STJ.", "tribunal superior"),
    ("É prática abusiva (CDC, art. 39, V).", "Artigo fora da lista conferida"),
    ("Aplica-se o art. 35 do CDC.", "fora do padrão"),
    ("Veja (Lei 8.666, art. 10).", "fora do padrão"),
    ("A ré certamente será condenada.", "Promessa de resultado"),
    ("A lei garante a indenização.", "Promessa de resultado"),
    ("O CPF 111.444.777-35 também comprou.", "CPF/CNPJ que não é de nenhuma parte"),
    ("A Outra Empresa Ltda. também vendeu.", "Empresa citada que não é parte do caso"),
    ("Pedido número 9876543 no site.", "Número que não aparece no caso: 9876543"),
])
def test_conferencia_recusa_o_que_esta_fora_do_caso(tmp_path, texto, erro):
    _, resultado = gerar_e_conferir(tmp_path, redacao=com_paragrafo_no_direito(texto))
    assert not resultado["aprovada_na_conferencia"]
    assert any(erro.lower() in e.lower() for e in resultado["erros"]), resultado["erros"]


@pytest.mark.parametrize("texto", [
    "Responsabilidade objetiva (CDC, art. 14; Código Civil, arts. 186 e 927).",
    "O produto custou R$ 450,00 (doc. 3) e a entrega era em 15/10/2026.",
    "A reclamação teve o protocolo 123456.",
    "Facilitação da defesa (CDC, art. 6º, VIII) e devolução (CDC, art. 18, § 1º, II).",
    "A loja Loja Exemplo Comércio Eletrônico Ltda. não respondeu.",
])
def test_conferencia_aceita_o_que_esta_no_caso(tmp_path, texto):
    _, resultado = gerar_e_conferir(tmp_path, redacao=com_paragrafo_no_direito(texto))
    assert resultado["aprovada_na_conferencia"], resultado["erros"]


def test_data_aproximada_aceita_mes_e_ano(tmp_path):
    caso = copy.deepcopy(CASO)
    caso["fatos"][2]["data_aproximada"] = True
    redacao = copy.deepcopy(REDACAO)
    redacao["fatos"][2] = "Em meados de outubro de 2026, a parte autora reclamou no SAC [p3]."
    _, resultado = gerar_e_conferir(tmp_path, caso=caso, redacao=redacao)
    assert resultado["aprovada_na_conferencia"], resultado["erros"]


def test_aviso_de_fato_e_documento_esquecidos(tmp_path):
    redacao = redacao_com(fatos=REDACAO["fatos"][:1])
    _, resultado = gerar_e_conferir(tmp_path, redacao=redacao)
    assert resultado["aprovada_na_conferencia"]
    assert not any("15/10/2026" in a for a in resultado["avisos"])  # 15/10 aparece no 1º fato
    assert any("20/10/2026" in a for a in resultado["avisos"])
    assert any("Doc. 5" in a for a in resultado["avisos"])


def test_peticao_editada_a_mao_e_recusada(tmp_path):
    pasta = montar_pasta(tmp_path)
    gerar(pasta, hoje=HOJE)
    md = pasta / "peticao.md"
    md.write_text(md.read_text(encoding="utf-8") + "\nTexto acrescentado.\n", encoding="utf-8")
    assert any("alterada depois de gerada" in e for e in conferir(pasta)["erros"])


def test_conferencia_sem_peticao(tmp_path):
    pasta = montar_pasta(tmp_path)
    assert not conferir(pasta)["aprovada_na_conferencia"]


def test_artigos_permitidos_vem_da_skill():
    permitidos = artigos_permitidos()
    for item in [("CDC", 2), ("CDC", 3), ("CDC", 6), ("CDC", 35), ("CDC", 101), ("LEI_9099", 3),
                 ("LEI_9099", 9), ("CC", 927), ("CPC", 319), ("ANAC_400", 27)]:
        assert item in permitidos, item
    assert ("CDC", 39) not in permitidos and ("CC", 1) not in permitidos


# --- Aprovação ----------------------------------------------------------------------------------


def test_aprovacao_grava_hash_e_libera_protocolo(tmp_path):
    pasta = montar_pasta(tmp_path)
    gerar(pasta, hoje=HOJE)
    assert verificar(pasta)["aprovada"] is False
    resultado = aprovar(pasta)
    assert resultado["aprovada"]
    caso = json.loads((pasta / "caso.json").read_text(encoding="utf-8"))
    assert caso["fase_atual"] == "protocolo"
    assert caso["peticao"]["aprovada_pelo_usuario"] is True
    schema = json.loads((RAIZ / "schemas" / "caso.schema.json").read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(caso))
    assert verificar(pasta)["aprovada"] is True


def test_pdf_alterado_depois_da_aprovacao(tmp_path):
    pasta = montar_pasta(tmp_path)
    gerar(pasta, hoje=HOJE)
    aprovar(pasta)
    with open(pasta / "peticao.pdf", "ab") as f:
        f.write(b"%")
    assert "mudou depois da aprovação" in verificar(pasta)["motivo"]


def test_nova_versao_revoga_aprovacao(tmp_path):
    pasta = montar_pasta(tmp_path)
    gerar(pasta, hoje=HOJE)
    aprovar(pasta)
    redacao = redacao_com(fatos=REDACAO["fatos"] + ["Novo parágrafo sobre a compra."])
    (pasta / "redacao.json").write_text(json.dumps(redacao, ensure_ascii=False), encoding="utf-8")
    meta = gerar(pasta, hoje=HOJE)
    assert meta.get("aprovacao_anterior_revogada") is True
    caso = json.loads((pasta / "caso.json").read_text(encoding="utf-8"))
    assert "peticao" not in caso and caso["fase_atual"] == "redacao"
    assert verificar(pasta)["aprovada"] is False


def test_nao_aprova_peticao_reprovada_na_conferencia(tmp_path):
    pasta = montar_pasta(tmp_path, redacao=com_paragrafo_no_direito("Certamente procede."))
    gerar(pasta, hoje=HOJE)
    resultado = aprovar(pasta)
    assert resultado["aprovada"] is False and resultado["erros"]
    assert "peticao" not in json.loads((pasta / "caso.json").read_text(encoding="utf-8"))


def test_exemplo_de_redacao_segue_o_schema():
    schema = json.loads((RAIZ / "schemas" / "redacao.schema.json").read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(schema).iter_errors(REDACAO))
