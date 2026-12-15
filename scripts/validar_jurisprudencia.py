"""Valida casos/<id>/jurisprudencia.json (Fase 3).

O schema e o formato do link são os do estado do caso (scripts/estados/<uf>/jurisprudencia.py).

Regras, além do schema:
  - cada decisão precisa estar no registro de buscas do caso (jurisprudencia/buscas.json),
    com o mesmo processo, órgão julgador e data: nada citado "de memória";
  - o trecho da ementa precisa estar, literalmente, na ementa devolvida pela busca;
  - o link oficial precisa abrir um PDF (pule com --sem-rede, por exemplo em testes);
  - os pedidos relacionados precisam existir no caso.json;
  - nenhuma decisão repetida.

Uso:
    python scripts/validar_jurisprudencia.py casos/<id>/jurisprudencia.json
    python scripts/validar_jurisprudencia.py casos/<id>/jurisprudencia.json --sem-rede

Código de saída: 0 = válido; 2 = há erros.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable

from jsonschema import Draft202012Validator, FormatChecker

import estados
from jurisprudencia import verificar_link


def _normalizar_texto(texto: str) -> str:
    return " ".join(texto.split()).casefold()


def _indice_de_buscas(pasta_caso: Path, chave: str) -> dict[str, dict]:
    arquivo = pasta_caso / "jurisprudencia" / "buscas.json"
    try:
        registro = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    indice = {}
    for busca in registro.get("buscas", []):
        for r in busca.get("resultados", []):
            indice[r[chave]] = r
    return indice


def validar(dados: dict, pasta_caso: Path, verificar: Callable[[str], bool] | None = verificar_link) -> dict:
    erros: list[str] = []
    avisos: list[str] = []

    caso = {}
    try:
        caso = json.loads((pasta_caso / "caso.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    try:
        tribunal = estados.do_caso(caso, "jurisprudencia")
    except estados.EstadoNaoAtendido as erro:
        return {"valido": False, "erros": [f"Sem o estado do caso não dá para validar: {erro}"], "avisos": avisos}
    chave = tribunal.CHAVE_DA_DECISAO

    validador = Draft202012Validator(tribunal.SCHEMA, format_checker=FormatChecker())
    for erro in sorted(validador.iter_errors(dados), key=lambda e: list(e.absolute_path)):
        caminho = "/".join(str(p) for p in erro.absolute_path) or "(raiz)"
        erros.append(f"Estrutura inválida em '{caminho}': {erro.message}")
    if erros:
        return {"valido": False, "erros": erros, "avisos": avisos}

    if caso.get("id") != dados["caso_id"]:
        erros.append(f"caso_id '{dados['caso_id']}' não bate com o id do caso.json ('{caso.get('id')}').")
    pedidos_do_caso = {p.get("tipo") for p in caso.get("pedidos", [])}

    indice = _indice_de_buscas(pasta_caso, chave)
    vistos = set()
    for i, d in enumerate(dados["decisoes"]):
        rotulo = f"Decisão {i + 1} ({d['processo']})"
        if d[chave] in vistos:
            erros.append(f"{rotulo} aparece mais de uma vez.")
        vistos.add(d[chave])

        if d["link"] != tribunal.link_da_decisao(d):
            erros.append(f"{rotulo}: o link não corresponde aos códigos informados na decisão.")

        original = indice.get(d[chave])
        if original is None:
            erros.append(f"{rotulo} não veio de nenhuma busca registrada do caso. Não cite de memória.")
        else:
            for campo in tribunal.CAMPOS_CONFERIDOS:
                if str(original.get(campo)) != str(d.get(campo)):
                    erros.append(f"{rotulo}: '{campo}' diferente do resultado oficial ({original.get(campo)}).")
            trecho = _normalizar_texto(d["ementa_trecho"].strip(" .…").removesuffix("..."))
            if trecho not in _normalizar_texto(original.get("ementa", "")):
                erros.append(f"{rotulo}: o trecho da ementa não aparece na ementa oficial. Copie literalmente.")

        faltando = [p for p in d["pedidos_relacionados"] if p not in pedidos_do_caso]
        if faltando:
            erros.append(f"{rotulo}: pedidos {faltando} não existem no caso.json.")

        if verificar is not None and not verificar(d["link"]):
            erros.append(f"{rotulo}: o link oficial não abriu um PDF agora. Tente de novo ou retire a decisão.")

        if d.get("arquivo") and not (pasta_caso / d["arquivo"]).exists():
            avisos.append(f"{rotulo}: o arquivo '{d['arquivo']}' não foi encontrado.")

    if not dados["decisoes"]:
        avisos.append("Sem citação de jurisprudência: a petição se apoiará na lei e nos fatos (aceitável no JEC).")

    return {"valido": not erros, "erros": erros, "avisos": avisos}


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Valida o jurisprudencia.json do Processa Já.")
    parser.add_argument("arquivo", type=Path)
    parser.add_argument("--sem-rede", action="store_true", help="não abre os links oficiais")
    args = parser.parse_args(argv)
    try:
        dados = json.loads(args.arquivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as erro:
        print(f"Não foi possível ler {args.arquivo}: {erro}", file=sys.stderr)
        return 2
    resultado = validar(dados, args.arquivo.resolve().parent, verificar=None if args.sem_rede else verificar_link)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0 if resultado["valido"] else 2


if __name__ == "__main__":
    sys.exit(main())
