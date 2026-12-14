"""Ferramentas MCP de jurisprudência do TJSP.

Quem sobe o servidor é `scripts/mcp_jurisprudencia.py`, que chama `registrar` de cada estado.
Só o servidor importa este módulo; por isso ele pode importar o motor (`scripts/jurisprudencia.py`).
"""

from __future__ import annotations

from estados.sp.jurisprudencia import ORIGENS
from jurisprudencia import BuscaFalhou, LimiteDeConsultas, baixar_inteiro_teor, buscar, pasta_do_caso


def buscar_jurisprudencia_tjsp(termos: str, origem: str = "colegio_recursal", caso_id: str | None = None) -> dict:
    """Busca acórdãos do TJSP julgados nos últimos 12 meses.

    Args:
        termos: palavras-chave curtas (até 120 caracteres), ex.: "produto não entregue dano moral".
        origem: "colegio_recursal" (Turmas Recursais, padrão, ideal para o JEC) ou "segundo_grau".
        caso_id: id do caso (AAAA-MM-DD-apelido). Registra a busca e aplica o limite de 5 consultas novas.

    Cada resultado traz processo, órgão julgador, relator, data, ementa e link oficial do PDF.
    """
    if origem not in ORIGENS:
        return {"erro": f"origem deve ser uma de: {', '.join(ORIGENS)}"}
    try:
        return buscar(termos, origem=origem, pasta_caso=pasta_do_caso(caso_id), uf="SP")
    except (BuscaFalhou, LimiteDeConsultas, ValueError) as erro:
        return {"erro": str(erro), "acao": "siga sem citação se não houver alternativa"}


def baixar_acordao_tjsp(cd_acordao: str, cd_foro: str, caso_id: str) -> dict:
    """Baixa o inteiro teor oficial (PDF) de um acórdão para casos/<caso_id>/jurisprudencia/ e confirma o link.

    Use os campos cd_acordao e cd_foro de um resultado de buscar_jurisprudencia_tjsp.
    """
    try:
        pasta = pasta_do_caso(caso_id)
        if pasta is None:
            return {"erro": "Informe o caso_id."}
        return baixar_inteiro_teor(pasta, cd_acordao, cd_foro)
    except (BuscaFalhou, ValueError) as erro:
        return {"erro": str(erro)}


def registrar(servidor) -> None:
    servidor.tool()(buscar_jurisprudencia_tjsp)
    servidor.tool()(baixar_acordao_tjsp)
