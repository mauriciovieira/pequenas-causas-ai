"""Fase 5: ficha de preenchimento, registro do protocolo e trava do navegador. Sem rede."""

import copy
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

import guarda_navegador as guarda
from aprovar_peticao import aprovar
from estados.sp.protocolo import BOTOES_PROIBIDOS, LIMITE_PDF_BYTES, preparar
from gerar_peticao import gerar
from registrar_protocolo import registrar_protocolado, registrar_revisao
from test_peticao import CASO, HOJE, RAIZ, montar_pasta

SCHEMA_CASO = json.loads((RAIZ / "schemas" / "caso.schema.json").read_text(encoding="utf-8"))
AGORA = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


def sm(valor):
    return {"valor": valor, "teto_sem_advogado": round(20 * valor, 2), "mes_referencia": "2026-12-01",
            "consultado_em": "2026-12-14T12:00:00+00:00", "alertas": []}


def caso_aprovado(tmp_path, caso=None):
    pasta = montar_pasta(tmp_path, caso)
    shutil.copytree(RAIZ / "exemplos" / "provas", pasta / "provas")
    gerar(pasta, hoje=HOJE)
    assert aprovar(pasta)["aprovada"]
    return pasta


def caso_com(**mudancas):
    c = copy.deepcopy(CASO)
    for chave, valor in mudancas.items():
        if "__" in chave:
            de, campo = chave.split("__")
            c[de][campo] = valor
        else:
            c[chave] = valor
    return c


# --- estados/sp/protocolo -------------------------------------------------------------------------


def test_caso_exemplo_fica_pronto_com_as_respostas(tmp_path):
    pasta = caso_aprovado(tmp_path)
    r = preparar(pasta, justica_gratuita=False, juizo_100_digital=True, salario_hoje=sm(1621.0), agora=AGORA)
    assert r["situacao"] == "pronto", r
    assert r["erros"] == []
    f = r["ficha"]
    t1 = f["tela_1_informacoes_do_processo"]
    assert t1["desejo_entrar_com_a_acao_em"] == "Cidade Fictícia"
    assert t1["valor_da_causa"] == "3450,00"
    assert t1["rito"] == "JUIZADO ESPECIAL"
    assert t1["classe_processual"] == "PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL"
    assert t1["renuncia_valor_excedente"] is False
    assert [a["filtro"] for a in f["tela_2_assuntos"]] == ["Indenização por Dano Material", "Indenização por Dano Moral"]
    assert f["tela_2_assuntos"][0]["principal"] is True
    assert all(a["preferir_ramo"] == "DIREITO DO CONSUMIDOR" for a in f["tela_2_assuntos"])
    autor = f["tela_3_autores"][0]
    assert autor["cpf"] == "000.000.000-00" and autor["justica_gratuita"] == "Não Requerida"
    assert {c["forma"] for c in autor["contatos"]} == {"E-mail", "Celular"}
    reu = f["tela_4_reus"][0]
    assert reu["cnpj"] == "00.000.000/0001-00" and reu["principal"] is True
    assert autor["endereco"]["tipo"] == "Residencial" and reu["endereco"]["tipo"] == "Comercial"
    docs = f["tela_5_documentos"]
    assert docs["informacoes_adicionais"]["opcao_por_juizo_100_digital"] is True
    assert docs["informacoes_adicionais"]["requer_liminar_antecipacao_de_tutela"] is False
    anexos = docs["anexos"]
    assert anexos[0]["tipo_sugerido"] == "PETIÇÃO INICIAL" and anexos[0]["arquivo"].endswith("peticao.pdf")
    # doc. N da petição = N-ésimo anexo depois da petição
    assert [a.get("doc") for a in anexos[1:]] == [1, 2, 3, 4, 5]
    assert all(Path(a["arquivo"]).is_absolute() for a in anexos)
    assert "Confirmar ajuizamento" in f["parada"]["nunca_clicar"]
    assert f["conferencias"]["sha256_pdf"] == json.loads((pasta / "caso.json").read_text(encoding="utf-8"))["peticao"]["sha256_pdf"]


def test_ficha_traz_explicacao_de_cada_tela(tmp_path):
    pasta = caso_aprovado(tmp_path)
    ficha = preparar(pasta, False, True, sm(1621.0), agora=AGORA)["ficha"]
    explicar = ficha["explicar"]
    # toda tela preenchida tem explicação, e todo campo da tela 1 também
    for tela in ("tela_1_informacoes_do_processo", "tela_2_assuntos", "tela_3_autores", "tela_4_reus",
                 "tela_5_documentos", "revisao"):
        assert explicar[tela]["resumo"]
        assert all(c["explicacao"] and c["quem_decide"] in {"caso", "usuario", "nao_se_aplica"}
                   for c in explicar[tela]["campos"].values())
    for campo in ficha["tela_1_informacoes_do_processo"]:
        if campo != "valor_da_causa_por_extenso":
            assert campo in explicar["tela_1_informacoes_do_processo"]["campos"], campo
    # as 8 caixas de "Informações adicionais" do manual estão explicadas
    t5 = explicar["tela_5_documentos"]["campos"]
    for chave in ("prioridade_doenca_grave", "prioridade_idoso", "lei_14289", "liminar",
                  "prioridade_deficiencia", "juizo_100_digital", "ministerio_publico", "prioridade_crianca"):
        assert chave in t5
    assert "por vídeo" in t5["juizo_100_digital"]["explicacao"]


def test_perguntas_usam_a_explicacao(tmp_path):
    pasta = caso_aprovado(tmp_path)
    perguntas = preparar(pasta, None, None, sm(1621.0), agora=AGORA)["perguntas"]
    assert perguntas[0].startswith("Justiça gratuita.") and "art. 54" in perguntas[0]
    assert perguntas[1].startswith("Juízo 100% Digital.") and "por vídeo" in perguntas[1]


def test_explicacoes_so_citam_lei_conhecida():
    import re
    textos = json.dumps(json.loads((RAIZ / "scripts" / "estados" / "sp" / "explicacoes_eproc.json").read_text(encoding="utf-8")),
                        ensure_ascii=False)
    citadas = set(re.findall(r"\(((?:Lei|CPC|Resolução)[^)]*)\)", textos))
    permitidas = ("Lei 9.099", "CPC", "Resolução CNJ 345/2020", "Lei 14.289/2022", "Lei 13.146/2015")
    assert citadas and all(c.startswith(permitidas) for c in citadas), citadas


def test_avisa_que_documentos_ficticios_serao_recusados(tmp_path):
    pasta = caso_aprovado(tmp_path)
    r = preparar(pasta, False, False, sm(1621.0), agora=AGORA)
    assert sum("não é válido" in a for a in r["avisos"]) == 2


def test_faltam_respostas_do_usuario(tmp_path):
    pasta = caso_aprovado(tmp_path)
    r = preparar(pasta, None, None, sm(1621.0), agora=AGORA)
    assert r["situacao"] == "faltam_respostas"
    assert len(r["perguntas"]) == 2
    assert r["ficha"]["tela_3_autores"][0]["justica_gratuita"] is None


def test_bloqueia_sem_aprovacao(tmp_path):
    pasta = montar_pasta(tmp_path)
    shutil.copytree(RAIZ / "exemplos" / "provas", pasta / "provas")
    gerar(pasta, hoje=HOJE)
    r = preparar(pasta, False, False, sm(1621.0), agora=AGORA)
    assert r["situacao"] == "bloqueado"
    assert any("ainda não aprovou" in e for e in r["erros"])


def test_bloqueia_pdf_alterado_depois_da_aprovacao(tmp_path):
    pasta = caso_aprovado(tmp_path)
    with open(pasta / "peticao.pdf", "ab") as f:
        f.write(b"%")
    r = preparar(pasta, False, False, sm(1621.0), agora=AGORA)
    assert r["situacao"] == "bloqueado"
    assert any("mudou depois da aprovação" in e for e in r["erros"])


def test_bloqueia_valor_acima_do_teto_de_hoje(tmp_path):
    pasta = caso_aprovado(tmp_path)
    r = preparar(pasta, False, False, sm(150.0), agora=AGORA)  # teto de hoje: R$ 3.000,00
    assert r["situacao"] == "bloqueado"
    assert any("passou do limite" in e for e in r["erros"])


def test_avisa_teto_mudou_e_renuncia(tmp_path):
    caso = caso_com(triagem__renuncia_excedente=True)
    pasta = caso_aprovado(tmp_path, caso)
    r = preparar(pasta, False, False, sm(1700.0), agora=AGORA)
    assert r["situacao"] == "pronto"
    aviso = next(a for a in r["avisos"] if "mudou desde a triagem" in a)
    assert "R$ 32.420,00" in aviso and "R$ 34.000,00" in aviso and "renúncia" in aviso
    assert r["ficha"]["tela_1_informacoes_do_processo"]["renuncia_valor_excedente"] is True


def test_sem_rede_avisa(tmp_path):
    pasta = caso_aprovado(tmp_path)
    r = preparar(pasta, False, False, None, agora=AGORA)
    assert any("modo sem rede" in a for a in r["avisos"])


def test_bloqueia_comarca_esaj(tmp_path):
    pasta = caso_aprovado(tmp_path, caso_com(triagem__sistema="esaj"))
    r = preparar(pasta, False, False, sm(1621.0), agora=AGORA)
    assert any("não o eproc" in e for e in r["erros"])


def test_bloqueia_anexo_faltando_e_grande_demais(tmp_path):
    pasta = caso_aprovado(tmp_path)
    (pasta / "provas" / "p2-rastreio.pdf").unlink()
    with open(pasta / "provas" / "p3-reclamacoes.pdf", "ab") as f:
        f.write(b"0" * (LIMITE_PDF_BYTES + 1))
    r = preparar(pasta, False, False, sm(1621.0), agora=AGORA)
    assert r["situacao"] == "bloqueado"
    assert any("p2-rastreio.pdf" in e for e in r["erros"])
    assert any("p3-reclamacoes.pdf" in e and "11 MB" in e for e in r["erros"])


def test_tutela_de_urgencia_marca_liminar(tmp_path):
    caso = copy.deepcopy(CASO)
    caso["pedidos"].append({"tipo": "tutela_urgencia", "descricao": "Bloqueio da cobrança."})
    pasta = montar_pasta(tmp_path, caso)
    # a petição não precisa ser gerada para conferir o mapeamento da ficha
    r = preparar(pasta, False, False, sm(1621.0), agora=AGORA)
    assert r["ficha"]["tela_5_documentos"]["informacoes_adicionais"]["requer_liminar_antecipacao_de_tutela"] is True


def test_pergunta_email_e_celular_que_faltam(tmp_path):
    caso = copy.deepcopy(CASO)
    caso["autor"].pop("telefone")
    pasta = montar_pasta(tmp_path, caso)
    r = preparar(pasta, False, False, sm(1621.0), agora=AGORA)
    assert r["situacao"] in {"faltam_respostas", "bloqueado"}
    assert any("celular" in q for q in r["perguntas"])
    assert not any("e-mail?" in q for q in r["perguntas"])


def test_reu_sem_documento_e_sem_endereco(tmp_path):
    caso = copy.deepcopy(CASO)
    caso["reus"][0].pop("documento")
    caso["reus"][0].pop("endereco")
    pasta = montar_pasta(tmp_path, caso)
    r = preparar(pasta, False, False, sm(1621.0), agora=AGORA)
    reu = r["ficha"]["tela_4_reus"][0]
    assert any("citação por edital" in a for a in r["avisos"])
    assert reu["sem_documento"] is True
    assert reu["endereco"] == {"desconhecido": True}


# --- registrar_protocolo ------------------------------------------------------------------------


def test_registra_revisao_e_protocolo_informado(tmp_path):
    pasta = caso_aprovado(tmp_path)
    (pasta / "revisao.png").write_bytes(b"\x89PNG")
    r = registrar_revisao(pasta, pasta / "revisao.png", agora=AGORA)
    assert r["registrado"], r
    caso = json.loads((pasta / "caso.json").read_text(encoding="utf-8"))
    assert caso["protocolo"]["print_revisao"] == "revisao.png"
    assert caso["protocolo"]["protocolado_pelo_usuario"] is False
    assert caso["fase_atual"] == "protocolo"

    assert not registrar_protocolado(pasta, "123")["registrado"]
    r = registrar_protocolado(pasta, "1000123-45.2026.8.26.0100", agora=AGORA)
    assert r["registrado"]
    caso = json.loads((pasta / "caso.json").read_text(encoding="utf-8"))
    assert caso["fase_atual"] == "concluido"
    assert caso["protocolo"]["numero_processo"] == "1000123-45.2026.8.26.0100"
    erros = list(Draft202012Validator(SCHEMA_CASO, format_checker=FormatChecker()).iter_errors(caso))
    assert erros == [], [e.message for e in erros]


def test_revisao_recusada_sem_print_ou_sem_aprovacao(tmp_path):
    pasta = caso_aprovado(tmp_path)
    assert not registrar_revisao(pasta, pasta / "revisao.png")["registrado"]
    (pasta / "revisao.png").write_bytes(b"\x89PNG")
    with open(pasta / "peticao.pdf", "ab") as f:
        f.write(b"%")
    assert not registrar_revisao(pasta, pasta / "revisao.png")["registrado"]


def test_protocolo_sem_revisao_e_recusado(tmp_path):
    pasta = caso_aprovado(tmp_path)
    assert not registrar_protocolado(pasta, "1000123-45.2026.8.26.0100")["registrado"]


# --- trava do navegador -------------------------------------------------------------------------

SNAPSHOT_EPROC = """### Page
- Page URL: https://eproc1g.tjsp.jus.br/eproc/controlador.php?acao=peticionamento
- Page Title: eproc
### Snapshot
```yaml
- combobox "Desejo entrar com a ação em:" [ref=e10]
- textbox "Valor da Causa: (R$) (Somente números)" [ref=e11]
- button "Próxima >" [ref=e12] [cursor=pointer]
- button "Finalizar" [ref=e13]
- button "Confirmar ajuizamento" [ref=e14]
- button "Cancelar" [ref=e15]
- textbox "Assunto (nome ou código)" [ref=e16]
- button "Azul sem nome" [ref=e17]
```"""

SNAPSHOT_GOVBR = """- Page URL: https://sso.acesso.gov.br/login?client_id=eproc
```yaml
- textbox "Número do CPF" [ref=e3]
- button "Continuar" [ref=e4]
```"""


def estado_de(texto):
    return guarda.atualizar_estado({"tool_response": [{"type": "text", "text": texto}]},
                                   {"url": None, "elementos": {}, "dialogo": None})


def acao(ferramenta, **entrada):
    return {"tool_name": f"mcp__playwright__{ferramenta}", "tool_input": entrada}


@pytest.fixture
def eproc():
    return estado_de(SNAPSHOT_EPROC)


def test_estado_guarda_url_e_nomes(eproc):
    assert eproc["url"].startswith("https://eproc1g.tjsp.jus.br/")
    assert eproc["elementos"]["e14"] == "Confirmar ajuizamento"
    assert eproc["elementos"]["e12"] == "Próxima >"


@pytest.mark.parametrize("ref,descricao", [
    ("e12", "botão Próxima"),
    ("e13", "botão Finalizar"),
    ("e15", "Cancelar"),
    ("e10", "combo Desejo entrar com a ação em"),
])
def test_cliques_permitidos(eproc, ref, descricao):
    assert guarda.decidir(acao("browser_click", element=descricao, ref=ref), eproc) is None


def test_bloqueia_confirmar_ajuizamento_mesmo_com_descricao_disfarcada(eproc):
    # o agente descreve como "botão azul", mas a trava lê o nome real do elemento
    motivo = guarda.decidir(acao("browser_click", element="botão azul", ref="e14"), eproc)
    assert motivo and "só o usuário clica" in motivo


@pytest.mark.parametrize("nome", BOTOES_PROIBIDOS + ["Peticionar", "Entrar", "Entrar com gov.br",
                                                     "Certificado Digital", "Login"])
def test_bloqueia_cada_botao_proibido(nome):
    estado = estado_de(f'- Page URL: https://eproc1g.tjsp.jus.br/eproc\n- button "{nome}" [ref=e1]')
    assert guarda.decidir(acao("browser_click", element="x", ref="e1"), estado)


def test_formato_novo_com_target(eproc):
    assert guarda.decidir(acao("browser_click", element="azul", target="e14"), eproc)
    assert guarda.decidir(acao("browser_click", element="Próxima", target="e12"), eproc) is None
    # seletor CSS não está no snapshot: bloqueado
    assert guarda.decidir(acao("browser_click", element="Próxima", target="#confirmar-ajuizamento"), eproc)
    campos = [{"name": "campo", "type": "textbox", "target": "e30", "value": "x"}]
    estado = estado_de(SNAPSHOT_EPROC + '\n- textbox "Senha" [ref=e30]')
    assert guarda.decidir(acao("browser_fill_form", fields=campos), estado)


def test_bloqueia_ref_desconhecido(eproc):
    assert "snapshot" in guarda.decidir(acao("browser_click", element="Próxima", ref="e999"), eproc)


def test_bloqueia_javascript(eproc):
    assert guarda.decidir(acao("browser_evaluate", function="() => 1"), eproc)
    assert guarda.decidir(acao("browser_run_code_unsafe", code="page.click('x')"), eproc)


def test_digitacao_no_eproc_passa(eproc):
    assert guarda.decidir(acao("browser_type", element="Valor da causa", ref="e11", text="3450,00"), eproc) is None
    assert guarda.decidir(acao("browser_type", element="Assunto", ref="e16", text="Dano Moral"), eproc) is None
    campos = [{"name": "Valor da causa", "type": "textbox", "ref": "e11", "value": "3450,00"}]
    assert guarda.decidir(acao("browser_fill_form", fields=campos), eproc) is None
    assert guarda.decidir(acao("browser_select_option", element="Comarca", ref="e10", values=["São Paulo"]), eproc) is None


def test_bloqueia_digitar_no_login_govbr():
    estado = estado_de(SNAPSHOT_GOVBR)
    motivo = guarda.decidir(acao("browser_type", element="CPF", ref="e3", text="12345678900"), estado)
    assert motivo and "não é o eproc" in motivo
    assert "não é o eproc" in guarda.decidir(acao("browser_click", element="Continuar", ref="e4"), estado)


SNAPSHOT_LOGIN_TJSP = """- Page URL: https://sso.tjsp.jus.br/realms/eproc/protocol/openid-connect/auth?client_id=eproc1g.tjsp.jus.br
```yaml
- textbox "Usuário" [active] [ref=f1e107]
- textbox "Senha" [ref=f1e112]
- button "Entrar" [ref=f1e116] [cursor=pointer]
- button "Certificado Digital" [ref=f1e122] [cursor=pointer]
- link "Entrar no Sistema" [ref=f1e41] [cursor=pointer]
```"""


def test_login_real_do_eproc_e_intocavel():
    estado = estado_de(SNAPSHOT_LOGIN_TJSP)
    assert estado["elementos"]["f1e116"] == "Entrar"
    for ref in ("f1e116", "f1e122", "f1e41"):
        assert guarda.decidir(acao("browser_click", element="x", target=ref), estado)
    assert guarda.decidir(acao("browser_type", element="Usuário", target="f1e107", text="x"), estado)
    # mesmo se o link "Entrar no Sistema" aparecer dentro do eproc
    no_eproc = estado_de('- Page URL: https://eproc1g.tjsp.jus.br/eproc\n- link "Entrar no Sistema" [ref=e41]')
    assert guarda.decidir(acao("browser_click", element="menu", target="e41"), no_eproc)


def test_bloqueia_campo_de_senha_mesmo_no_eproc(eproc):
    estado = estado_de(SNAPSHOT_EPROC + '\n- textbox "Senha" [ref=e30]')
    assert guarda.decidir(acao("browser_type", element="campo", ref="e30", text="x"), estado)
    assert guarda.decidir(acao("browser_type", element="Código de verificação", ref="e11", text="1"), eproc)


def test_bloqueia_enter_e_submit(eproc):
    assert guarda.decidir(acao("browser_press_key", key="Enter"), eproc)
    assert guarda.decidir(acao("browser_press_key", key="Tab"), eproc) is None
    assert guarda.decidir(acao("browser_type", element="Valor", ref="e11", text="1", submit=True), eproc)


def test_dialogo_de_confirmacao_nao_pode_ser_aceito(eproc):
    estado = guarda.atualizar_estado(
        {"tool_response": '### Modal state\n- ["confirm" dialog with message "Confirmar ajuizamento do processo?"]'},
        eproc)
    assert guarda.decidir(acao("browser_handle_dialog", accept=True), estado)
    assert guarda.decidir(acao("browser_handle_dialog", accept=False), estado) is None
    aviso = guarda.atualizar_estado({"tool_response": '["alert" dialog with message "Informe o endereço"]'}, eproc)
    assert guarda.decidir(acao("browser_handle_dialog", accept=True), aviso) is None


def test_leitura_sempre_passa_e_outras_ferramentas_nao_sao_afetadas(eproc):
    assert guarda.decidir(acao("browser_snapshot"), eproc) is None
    assert guarda.decidir(acao("browser_take_screenshot", filename="revisao.png"), eproc) is None
    assert guarda.decidir({"tool_name": "Bash", "tool_input": {}}, eproc) is None


def test_ferramenta_desconhecida_e_bloqueada(eproc):
    assert guarda.decidir(acao("browser_nova_ferramenta"), eproc)


def test_le_snapshot_gravado_em_arquivo(tmp_path, monkeypatch):
    monkeypatch.setattr(guarda, "RAIZ", tmp_path)
    (tmp_path / ".playwright-mcp").mkdir()
    (tmp_path / ".playwright-mcp" / "page-1.yml").write_text(
        '- button "Confirmar ajuizamento" [ref=e40] [cursor=pointer]\n- button [ref=e41]: Assinar\n',
        encoding="utf-8")
    resposta = ("### Page\n- Page URL: https://eproc1g.tjsp.jus.br/eproc\n### Snapshot r1\n"
                "- [Snapshot](.playwright-mcp\\page-1.yml)")
    estado = estado_de(resposta)
    assert estado["elementos"] == {"e40": "Confirmar ajuizamento", "e41": "Assinar"}
    assert guarda.decidir(acao("browser_click", element="x", target="e40"), estado)
    assert guarda.decidir(acao("browser_click", element="x", target="e41"), estado)


def test_elemento_sem_nome_nao_pega_a_linha_seguinte():
    estado = estado_de('- Page URL: http://127.0.0.1:8765/\n- generic [ref=e10]:\n  - heading "Assuntos" [ref=e37]')
    assert "e10" not in estado["elementos"]
    assert estado["elementos"]["e37"] == "Assuntos"


def test_mudanca_de_pagina_limpa_os_nomes(eproc):
    novo = guarda.atualizar_estado({"tool_response": "- Page URL: https://eproc1g.tjsp.jus.br/outra"}, eproc)
    assert novo["elementos"] == {}


def test_hook_pela_linha_de_comando(tmp_path, monkeypatch):
    import subprocess
    import sys
    env = {**__import__("os").environ, "CLAUDE_PROJECT_DIR": str(tmp_path)}
    script = str(RAIZ / "scripts" / "guarda_navegador.py")
    pos = {"tool_name": "mcp__playwright__browser_snapshot", "tool_response": [{"type": "text", "text": SNAPSHOT_EPROC}]}
    subprocess.run([sys.executable, script, "pos"], input=json.dumps(pos).encode(), env=env, check=True)
    bloqueado = subprocess.run([sys.executable, script, "pre"], capture_output=True, env=env,
                               input=json.dumps(acao("browser_click", element="b", ref="e14")).encode())
    assert bloqueado.returncode == 2
    assert "só o usuário clica" in bloqueado.stderr.decode("utf-8")
    liberado = subprocess.run([sys.executable, script, "pre"], capture_output=True, env=env,
                              input=json.dumps(acao("browser_click", element="b", ref="e12")).encode())
    assert liberado.returncode == 0


def test_settings_liga_a_trava():
    settings = json.loads((RAIZ / ".claude" / "settings.json").read_text(encoding="utf-8"))
    for evento, modo in (("PreToolUse", "pre"), ("PostToolUse", "pos")):
        grupo = settings["hooks"][evento][0]
        assert grupo["matcher"] == "mcp__playwright__.*"
        comando = grupo["hooks"][0]["command"]
        assert f'guarda_navegador.py" {modo}' in comando
    # se o script quebrar (exit 1), a ação é bloqueada mesmo assim (exit 2)
    assert settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"].endswith("|| exit 2")


def test_aviso_do_certificado_logo_no_inicio():
    """Quem clona o projeto precisa saber, antes de tudo, que protocolar exige certificado digital A1."""
    for arquivo in ("README.md", "docs/MANUAL.md", "CLAUDE.md", "AGENTS.md", ".claude/commands/processa-ja.md"):
        texto = (RAIZ / arquivo).read_text(encoding="utf-8")
        inicio = texto[: len(texto) // 2]
        assert "certificado digital A1" in inicio, arquivo
        assert "gov.br" in inicio, arquivo
    comando = (RAIZ / ".claude/commands/processa-ja.md").read_text(encoding="utf-8")
    assert comando.index("certificado digital A1") < comando.index("salario_minimo.py")


def test_inicio_de_sessao_pede_para_comecar_o_atendimento(tmp_path):
    import subprocess
    import sys
    sys.path.insert(0, str(RAIZ / "scripts"))
    import inicio_sessao

    assert "Não há casos" in inicio_sessao.contexto(tmp_path)
    (tmp_path / "casos" / "2026-12-14-x").mkdir(parents=True)
    (tmp_path / "casos" / "2026-12-14-x" / "caso.json").write_text('{"fase": "entrevista"}', encoding="utf-8")
    (tmp_path / "casos" / "quebrado").mkdir()
    (tmp_path / "casos" / "quebrado" / "caso.json").write_text("{", encoding="utf-8")
    texto = inicio_sessao.contexto(tmp_path)
    assert "2026-12-14-x (fase: entrevista)" in texto and "quebrado (fase: ?)" in texto

    saida = subprocess.run([sys.executable, str(RAIZ / "scripts" / "inicio_sessao.py")],
                           capture_output=True, check=True)
    dados = json.loads(saida.stdout.decode("utf-8"))
    assert dados["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "processa-ja.md" in dados["hookSpecificOutput"]["additionalContext"]

    settings = json.loads((RAIZ / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert "inicio_sessao.py" in settings["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    for arquivo in ("CLAUDE.md", "AGENTS.md"):
        assert "Comece o atendimento sozinho" in (RAIZ / arquivo).read_text(encoding="utf-8")


def test_apresentacao_nao_comeca_com_nao_sou_advogado():
    comando = (RAIZ / ".claude/commands/processa-ja.md").read_text(encoding="utf-8")
    passo1 = comando.split("\n1. ", 1)[1].split("\n2. ", 1)[0]
    assert "assistente de IA" in passo1
    assert '"Oi! Sou o Processa Já, seu assistente de IA' in passo1
    assert '"Não sou advogado.' not in comando
