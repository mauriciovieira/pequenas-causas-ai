"""Servidor MCP do Processa Já: jurisprudência com link oficial.

Expõe como ferramentas MCP a mesma busca de `scripts/jurisprudencia.py` (cache, limite de consultas,
registro por caso). As ferramentas são de cada estado e ficam em `scripts/estados/<uf>/mcp.py`.
Registrado em `.mcp.json` como `processa-ja-jurisprudencia`.

Rodar à mão (para testar):  python scripts/mcp_jurisprudencia.py
Requer: pip install -r requirements.txt
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import estados  # noqa: E402

try:  # SDK mcp 2.x
    from mcp.server.mcpserver import MCPServer as _Servidor
except ImportError:  # SDK mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Servidor

INSTRUCOES = (
    "Busca decisões reais dos tribunais atendidos (Turmas Recursais por padrão) com link oficial do "
    "inteiro teor. Use só para o Processa Já: poucas consultas, termos curtos. Nunca cite uma decisão que "
    "não tenha vindo destas ferramentas."
)

servidor = _Servidor(name="processa-ja-jurisprudencia", instructions=INSTRUCOES)

for _uf in estados.disponiveis():
    estados.carregar(_uf, "mcp").registrar(servidor)


if __name__ == "__main__":
    servidor.run()
