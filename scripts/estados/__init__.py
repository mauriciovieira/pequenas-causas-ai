"""Porta de entrada para o que muda de um estado para outro.

Cada estado atendido tem uma pasta `scripts/estados/<uf>/`. O código genérico nunca importa
um estado pelo nome: pede pela UF, e a UF é conferida contra as pastas que existem antes de
virar import.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from types import ModuleType

PASTA = Path(__file__).resolve().parent


class EstadoNaoAtendido(ValueError):
    """A UF não tem pasta em scripts/estados/, ou o caso não diz de que estado é."""


class BuscaFalhou(RuntimeError):
    """A fonte de jurisprudência não respondeu como esperado. O fluxo segue sem citação.

    Mora aqui, e não no motor (scripts/jurisprudencia.py), para a fonte de cada estado
    poder levantá-la sem importar o motor.
    """


def disponiveis() -> list[str]:
    """UFs atendidas: pastas de duas letras minúsculas com __init__.py (o que deixa __pycache__ de fora)."""
    return sorted(
        p.name.upper() for p in PASTA.iterdir()
        if len(p.name) == 2 and p.name.isalpha() and p.name.islower() and (p / "__init__.py").is_file()
    )


def carregar(uf: str | None, modulo: str = "") -> ModuleType:
    """Devolve o pacote do estado ou um módulo dele, ex.: carregar("SP", "triagem")."""
    sigla = (uf or "").strip().upper()
    if sigla not in disponiveis():
        raise EstadoNaoAtendido(
            f"O Processa Já não atende o estado {uf!r}. Estados atendidos: {', '.join(disponiveis())}."
        )
    return importlib.import_module(f"{__name__}.{sigla.lower()}" + (f".{modulo}" if modulo else ""))


def do_caso(caso: dict, modulo: str = "") -> ModuleType:
    """Estado do caso, pelo campo triagem.uf. Não há estado padrão: caso sem UF é erro."""
    uf = (caso.get("triagem") or {}).get("uf")
    if not uf:
        raise EstadoNaoAtendido(
            'O caso.json não diz de que estado é (falta "uf" em "triagem"). Refaça a triagem ou, em caso '
            'criado antes desse campo existir, acrescente "uf": "SP" ao bloco "triagem".'
        )
    return carregar(uf, modulo)
