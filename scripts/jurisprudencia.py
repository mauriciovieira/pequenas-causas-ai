"""Busca de jurisprudência para o Processa Já (Fase 3).

Este é o motor, igual para todos os estados. A fonte (site do tribunal, origens, formato do
resultado, link do inteiro teor) vem de `scripts/estados/<uf>/jurisprudencia.py`, pelo estado do caso.

Cuidados com a fonte pública:
- cache local (30 dias) para não repetir consultas;
- no máximo 5 consultas novas por caso;
- pausa mínima entre consultas.

Toda decisão devolvida traz o link oficial do inteiro teor (PDF no site do tribunal). Com `--caso`,
cada resultado é registrado em `casos/<id>/jurisprudencia/buscas.json`; o validador só aceita
em `jurisprudencia.json` decisões que estejam nesse registro.

Uso (os identificadores do `baixar` são os que o estado define; em SP, cd_acordao e cd_foro):
    python scripts/jurisprudencia.py buscar "produto não entregue dano moral" --caso casos/<id>
    python scripts/jurisprudencia.py buscar "voo cancelado" --origem segundo_grau --caso casos/<id>
    python scripts/jurisprudencia.py buscar "voo cancelado" --uf SP          # sem caso: informe o estado
    python scripts/jurisprudencia.py baixar 2423195 9061 --caso casos/<id>   # salva e confere o PDF
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import estados
from estados import BuscaFalhou  # a exceção mora em estados/ para a fonte de cada estado poder levantá-la

RAIZ = Path(__file__).resolve().parent.parent
CACHE_PADRAO = RAIZ / "casos" / ".cache" / "jurisprudencia"
PADRAO_ID = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9-]+$")

VALIDADE_CACHE_DIAS = 30
MAX_CONSULTAS_POR_CASO = 5
PAUSA_SEGUNDOS = 3.0
MAX_RESULTADOS = 10


class LimiteDeConsultas(RuntimeError):
    """O caso já usou todas as consultas novas permitidas."""


# --- Estado e caso --------------------------------------------------------------------------------

# Recebe (termos, valor da origem em ORIGENS do estado, início, fim) e devolve as linhas cruas da fonte.
Fonte = Callable[..., list[dict]]


def pasta_do_caso(caso_id: str | None) -> Path | None:
    """casos/<caso_id>, só se o id tiver o formato certo e a pasta existir (o id vem de fora, pelo MCP)."""
    if not caso_id:
        return None
    if not PADRAO_ID.match(caso_id):
        raise ValueError("caso_id deve ter o formato AAAA-MM-DD-apelido")
    pasta = RAIZ / "casos" / caso_id
    if not pasta.is_dir():
        raise ValueError(f"Pasta do caso não encontrada: casos/{caso_id}")
    return pasta


def uf_da_busca(pasta_caso: Path | None, uf: str | None = None) -> str:
    """UF cuja fonte será usada: a do caso (triagem.uf). Sem caso, a UF tem de ser informada."""
    uf_do_caso = None
    if pasta_caso is not None:
        uf_do_caso = (_ler_json(pasta_caso / "caso.json", {}).get("triagem") or {}).get("uf")
    if uf and uf_do_caso and uf.strip().upper() != uf_do_caso.strip().upper():
        raise ValueError(f"O caso é de {uf_do_caso}, mas a busca pedida é de {uf}.")
    escolhida = (uf or uf_do_caso or "").strip().upper()
    if not escolhida:
        raise estados.EstadoNaoAtendido(
            'Não sei em que estado buscar: informe a UF ou um caso cujo caso.json tenha "uf" em "triagem".'
        )
    estados.carregar(escolhida)  # recusa UF sem pasta em scripts/estados/
    return escolhida


# --- Cache e limites ------------------------------------------------------------------------------


def _chave(termos: str, origem: str, uf: str) -> str:
    # Sem as datas: a mesma busca feita em outro dia, dentro da validade, reaproveita o cache.
    bruto = json.dumps([termos.strip().lower(), origem, uf], ensure_ascii=False)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()[:32]


def _ler_json(caminho: Path, padrao):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return padrao


def _gravar_json(caminho: Path, dados) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


def _respeitar_pausa(cache_dir: Path, dormir: Callable[[float], None]) -> None:
    marca = cache_dir / ".ultima_consulta"
    try:
        ultima = float(marca.read_text())
    except (OSError, ValueError):
        ultima = 0.0
    espera = PAUSA_SEGUNDOS - (time.time() - ultima)
    if espera > 0:
        dormir(espera)
    marca.parent.mkdir(parents=True, exist_ok=True)
    marca.write_text(str(time.time()))


def buscar(
    termos: str,
    origem: str | None = None,
    pasta_caso: Path | None = None,
    cache_dir: Path = CACHE_PADRAO,
    fonte: Fonte | None = None,
    hoje: date | None = None,
    dormir: Callable[[float], None] = time.sleep,
    uf: str | None = None,
) -> dict:
    """Busca decisões dos últimos 12 meses na fonte do estado. Devolve {"resultados", ...}.

    O estado é o do caso; sem `pasta_caso`, informe `uf`. `origem` e `fonte` têm padrão no estado.
    """
    uf = uf_da_busca(pasta_caso, uf)
    tribunal = estados.carregar(uf, "jurisprudencia")
    origem = origem or tribunal.ORIGEM_PADRAO
    fonte = fonte or tribunal.fonte

    termos = " ".join(termos.split())
    if not termos:
        raise ValueError("Informe os termos de busca.")
    if len(termos) > tribunal.MAX_TERMOS:
        raise ValueError(f"Os termos de busca passam de {tribunal.MAX_TERMOS} caracteres; resuma.")
    if origem not in tribunal.ORIGENS:
        raise ValueError(f"Origem inválida: {origem}. Use: {', '.join(tribunal.ORIGENS)}")

    hoje = hoje or date.today()
    inicio = (hoje - timedelta(days=364)).strftime("%d/%m/%Y")
    fim = hoje.strftime("%d/%m/%Y")
    chave = _chave(termos, origem, uf)
    arquivo_cache = cache_dir / f"{chave}.json"

    cacheado = _ler_json(arquivo_cache, None)
    agora = datetime.now(timezone.utc)
    if cacheado and agora - datetime.fromisoformat(cacheado["consultado_em"]) < timedelta(days=VALIDADE_CACHE_DIAS):
        resultados, consultado_em, do_cache = cacheado["resultados"], cacheado["consultado_em"], True
        inicio, fim = cacheado["periodo"]
    else:
        if pasta_caso is not None:
            contagem = _ler_json(pasta_caso / "jurisprudencia" / "consultas.json", {"consultas_novas": 0})
            if contagem["consultas_novas"] >= MAX_CONSULTAS_POR_CASO:
                raise LimiteDeConsultas(
                    f"Este caso já fez {MAX_CONSULTAS_POR_CASO} consultas novas ao {estados.carregar(uf).TRIBUNAL}. "
                    "Use os resultados já obtidos ou siga sem citação."
                )
        _respeitar_pausa(cache_dir, dormir)
        linhas = fonte(termos, tribunal.ORIGENS[origem], inicio, fim)
        resultados = [r for r in (tribunal.normalizar(linha, origem) for linha in linhas) if r]
        consultado_em = agora.isoformat(timespec="seconds")
        do_cache = False
        _gravar_json(arquivo_cache, {"termos": termos, "origem": origem, "periodo": [inicio, fim],
                                     "consultado_em": consultado_em, "resultados": resultados})
        if pasta_caso is not None:
            contagem["consultas_novas"] += 1
            _gravar_json(pasta_caso / "jurisprudencia" / "consultas.json", contagem)

    resultados = resultados[:MAX_RESULTADOS]
    for r in resultados:
        r["consultado_em"] = consultado_em
    resposta = {
        "termos": termos,
        "origem": origem,
        "periodo": {"inicio": inicio, "fim": fim},
        "consultado_em": consultado_em,
        "do_cache": do_cache,
        "consulta_oficial": tribunal.URL_CONSULTA,
        "resultados": resultados,
    }
    if pasta_caso is not None:
        registrar_busca(pasta_caso, resposta)
    return resposta


def registrar_busca(pasta_caso: Path, resposta: dict) -> None:
    """Guarda as decisões devolvidas: o validador só aceita citações que estejam aqui."""
    arquivo = pasta_caso / "jurisprudencia" / "buscas.json"
    registro = _ler_json(arquivo, {"buscas": []})
    registro["buscas"].append({
        "termos": resposta["termos"],
        "origem": resposta["origem"],
        "periodo": resposta["periodo"],
        "consultado_em": resposta["consultado_em"],
        "resultados": resposta["resultados"],
    })
    _gravar_json(arquivo, registro)


# --- Inteiro teor ---------------------------------------------------------------------------------


def _baixar_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (processa-ja)"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (URL do tribunal, montada pelo estado)
        return resp.read()


def baixar_inteiro_teor(pasta_caso: Path, *identificadores: str,
                        baixar: Callable[[str], bytes] = _baixar_bytes) -> dict:
    """Baixa o PDF oficial para casos/<id>/jurisprudencia/<primeiro identificador>.pdf e confirma que é PDF.

    Os identificadores são os que o estado do caso usa para montar o link (em SP: cd_acordao, cd_foro).
    """
    tribunal = estados.carregar(uf_da_busca(pasta_caso), "jurisprudencia")
    try:
        url = tribunal.link_inteiro_teor(*identificadores)
    except TypeError as erro:
        raise ValueError("Quantidade de identificadores diferente da que o tribunal deste caso usa.") from erro
    if not re.fullmatch(r"[A-Za-z0-9._-]+", str(identificadores[0])):  # vira nome de arquivo dentro do caso
        raise ValueError("Identificador de decisão inválido.")
    try:
        conteudo = baixar(url)
    except (urllib.error.URLError, TimeoutError, OSError) as erro:
        raise BuscaFalhou(f"Não foi possível abrir o link oficial: {erro}") from erro
    if not conteudo.startswith(b"%PDF-"):
        raise BuscaFalhou("O link oficial não devolveu um PDF (documento indisponível ou fora do ar).")
    destino = pasta_caso / "jurisprudencia" / f"{identificadores[0]}.pdf"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(conteudo)
    return {"link": url, "arquivo": str(destino), "bytes": len(conteudo), "link_verificado": True}


def verificar_link(url: str, baixar: Callable[[str], bytes] = _baixar_bytes) -> bool:
    try:
        return baixar(url).startswith(b"%PDF-")
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


# --- Linha de comando -----------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Jurisprudência para o Processa Já.")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_buscar = sub.add_parser("buscar", help="busca decisões dos últimos 12 meses")
    p_buscar.add_argument("termos")
    p_buscar.add_argument("--origem", help="origem das decisões; as opções e o padrão são do estado")
    p_buscar.add_argument("--caso", type=Path, help="pasta do caso (registra a busca e conta o limite)")
    p_buscar.add_argument("--uf", help="estado da busca; só é preciso quando não há --caso")

    p_baixar = sub.add_parser("baixar", help="baixa o inteiro teor oficial (PDF)")
    p_baixar.add_argument("identificadores", nargs="+", help="em SP: cd_acordao e cd_foro")
    p_baixar.add_argument("--caso", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.comando == "buscar":
            saida = buscar(args.termos, origem=args.origem, pasta_caso=args.caso, uf=args.uf)
        else:
            saida = baixar_inteiro_teor(args.caso, *args.identificadores)
    except (BuscaFalhou, LimiteDeConsultas, ValueError) as erro:
        print(json.dumps({"erro": str(erro), "acao": "siga sem citação se não houver alternativa"},
                         ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(saida, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
