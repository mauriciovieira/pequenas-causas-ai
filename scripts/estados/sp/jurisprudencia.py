"""Jurisprudência em São Paulo: Consulta de Jurisprudência do TJSP (e-SAJ, CJSG), via `juscraper` (ABJ, MIT).

- Origem padrão: **Colégios Recursais** (Turmas Recursais), que julgam os recursos do próprio JEC.
- Alternativa: 2º grau do TJSP.

O motor (`scripts/jurisprudencia.py`) e o validador (`scripts/validar_jurisprudencia.py`) usam daqui:
ORIGENS, ORIGEM_PADRAO, MAX_TERMOS, URL_CONSULTA, fonte, normalizar, link_inteiro_teor, SCHEMA,
CHAVE_DA_DECISAO, CAMPOS_CONFERIDOS e link_da_decisao.

Este módulo não importa o motor. Se importasse, `python scripts/jurisprudencia.py` carregaria o
motor duas vezes (como `__main__` e como `jurisprudencia`) e as exceções deixariam de casar.
"""

from __future__ import annotations

import contextlib
import json
import sys
from datetime import datetime
from pathlib import Path

from estados import BuscaFalhou

URL_INTEIRO_TEOR = "https://esaj.tjsp.jus.br/cjsg/getArquivo.do?cdAcordao={cd_acordao}&cdForo={cd_foro}&casChecked=true"
URL_CONSULTA = "https://esaj.tjsp.jus.br/cjsg/consultaCompleta.do"
# Mesmo texto de antes de existir a pasta do estado (\u2014 é o travessão), para os registros já gravados não mudarem.
FONTE = "TJSP \u2014 Consulta de Jurisprudência (e-SAJ)"

ORIGENS = {"colegio_recursal": False, "segundo_grau": True}  # valor = baixar_sg do juscraper
ORIGEM_PADRAO = "colegio_recursal"
MAX_TERMOS = 120  # limite do TJSP
MAX_CARACTERES_EMENTA = 1500

# Formato do jurisprudencia.json de um caso de São Paulo.
SCHEMA = json.loads(Path(__file__).with_name("jurisprudencia.schema.json").read_text(encoding="utf-8"))
# Campo que identifica uma decisão no registro de buscas, e campos que têm de bater com o resultado oficial.
CHAVE_DA_DECISAO = "cd_acordao"
CAMPOS_CONFERIDOS = ("processo", "orgao_julgador", "data_julgamento", "cd_foro")


def fonte(termos: str, baixar_sg: bool, inicio: str, fim: str) -> list[dict]:
    """Consulta real ao TJSP (1 página, até 20 resultados). Datas em DD/MM/AAAA."""
    try:
        import juscraper as jus  # import tardio: os testes não precisam da biblioteca
    except ImportError as erro:
        raise BuscaFalhou("Biblioteca juscraper não instalada: rode pip install -r requirements.txt") from erro

    try:
        # O juscraper mostra barras de progresso; nada pode ir para o stdout (o MCP usa o stdout).
        with contextlib.redirect_stdout(sys.stderr):
            tabela = jus.scraper("tjsp").cjsg(
                termos, paginas=1, baixar_sg=baixar_sg,
                data_julgamento_inicio=inicio, data_julgamento_fim=fim,
            )
    except Exception as erro:  # noqa: BLE001 - qualquer falha da fonte vira BuscaFalhou
        raise BuscaFalhou(f"A consulta ao TJSP falhou: {erro}") from erro
    if isinstance(tabela, int) or tabela is None:
        return []
    return tabela.fillna("").astype(str).to_dict("records")


def link_inteiro_teor(cd_acordao: str, cd_foro: str) -> str:
    if not (str(cd_acordao).isdigit() and str(cd_foro).isdigit()):
        raise ValueError("cd_acordao e cd_foro devem ser só números")
    return URL_INTEIRO_TEOR.format(cd_acordao=cd_acordao, cd_foro=cd_foro)


def link_da_decisao(decisao: dict) -> str:
    """Link oficial que a decisão deveria ter, pelos códigos que ela mesma informa."""
    return link_inteiro_teor(decisao["cd_acordao"], decisao["cd_foro"])


def _data_iso(texto: str) -> str | None:
    try:
        return datetime.strptime(texto.strip(), "%d/%m/%Y").date().isoformat()
    except (ValueError, AttributeError):
        return None


def normalizar(linha: dict, origem: str) -> dict | None:
    """Converte uma linha do CJSG no formato do Processa Já. Linhas incompletas são descartadas."""
    cd_acordao = str(linha.get("cd_acordao", "")).split(".")[0]
    cd_foro = str(linha.get("cd_foro", "")).split(".")[0]
    processo = str(linha.get("processo", "")).strip()
    data_julgamento = _data_iso(str(linha.get("data_julgamento", "")))
    orgao = str(linha.get("orgao_julgador", "")).strip()
    if not (cd_acordao.isdigit() and cd_foro.isdigit() and processo and data_julgamento and orgao):
        return None
    ementa = " ".join(str(linha.get("ementa", "")).split())
    if len(ementa) > MAX_CARACTERES_EMENTA:
        ementa = ementa[: MAX_CARACTERES_EMENTA - 3] + "..."
    return {
        "tribunal": "TJSP",
        "origem": origem,
        "processo": processo,
        "orgao_julgador": orgao,
        "relator": str(linha.get("relator", "")).strip(),
        "comarca": str(linha.get("comarca", "")).strip(),
        "classe_assunto": str(linha.get("classe_assunto", linha.get("classe", ""))).strip(),
        "data_julgamento": data_julgamento,
        "data_publicacao": _data_iso(str(linha.get("data_publicacao", ""))),
        "ementa": ementa,
        "cd_acordao": cd_acordao,
        "cd_foro": cd_foro,
        "link": link_inteiro_teor(cd_acordao, cd_foro),
        "fonte": FONTE,
    }
