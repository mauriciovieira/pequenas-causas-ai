"""Triagem em São Paulo: em qual sistema a comarca recebe a petição inicial do JEC (eproc ou e-SAJ).

O dado fica em `sistemas.json`, nesta pasta, com fonte oficial e data de verificação.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

ARQUIVO_SISTEMAS = Path(__file__).with_name("sistemas.json")


def carregar_sistemas(caminho: Path = ARQUIVO_SISTEMAS) -> dict:
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def sistema_da_comarca(comarca: str, sistemas: dict | None = None, hoje: date | None = None) -> tuple[str, list[str]]:
    """Devolve (sistema, alertas). `sistemas` e `hoje` só são passados pelos testes."""
    sistemas = sistemas or carregar_sistemas()
    hoje = hoje or date.today()
    jec = sistemas["jec"]
    alertas = []
    excecoes = {c.casefold() for c in jec.get("excecoes_esaj", [])}
    sistema = "esaj" if comarca.casefold() in excecoes else jec["sistema_padrao"]

    verificado = date.fromisoformat(sistemas["verificado_em"])
    if (hoje - verificado).days > sistemas.get("validade_dias", 90):
        alertas.append(
            f"A informação sobre o sistema (eproc/e-SAJ) foi verificada em {verificado:%d/%m/%Y}. "
            f"Confirme na consulta oficial: {jec['consulta_oficial']}"
        )
    return sistema, alertas
