"""Monta a petição inicial do JEC (Fase 4): peticao.md e peticao.pdf.

Redação híbrida:
  - O que precisa ser exato sai daqui, direto do caso.json: endereçamento, qualificação,
    nome da ação, pedidos com valores, renúncia ao excedente, valor da causa (com extenso),
    local e data, rol de documentos e a jurisprudência (do jurisprudencia.json).
  - O que precisa de redação vem do agente, em casos/<id>/redacao.json
    (schemas/redacao.schema.json): os parágrafos dos fatos e os tópicos do direito.

Nos fatos, o agente marca as provas com [id] (ex.: [p1] ou [p1, p2]); aqui elas viram
(doc. N), na ordem do rol de documentos.

Junto com a petição é gravado peticao.meta.json com o hash dos dois arquivos. Se a
petição mudar, qualquer aprovação anterior do usuário deixa de valer.

Uso:
    python scripts/gerar_peticao.py casos/<id>          # gera e já confere
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from jsonschema import Draft202012Validator

import estados
from documentos import formatar_cnpj, formatar_cpf, so_digitos

RAIZ = Path(__file__).resolve().parent.parent
SCHEMA_REDACAO = json.loads((RAIZ / "schemas" / "redacao.schema.json").read_text(encoding="utf-8"))

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]
ESTADO_CIVIL = {
    "solteiro": "solteiro(a)",
    "casado": "casado(a)",
    "divorciado": "divorciado(a)",
    "viuvo": "viúvo(a)",
    "separado": "separado(a)",
    "uniao_estavel": "em união estável",
}
TIPO_EMPRESA = {
    "microempresa": "microempresa",
    "empresa_pequeno_porte": "empresa de pequeno porte",
    "pessoa_juridica": "pessoa jurídica de direito privado",
}
NOME_ACAO = {
    "restituicao": "RESTITUIÇÃO DE VALORES",
    "obrigacao_de_fazer": "OBRIGAÇÃO DE FAZER",
    "declaratoria": "DECLARATÓRIA",
    "danos_materiais": "INDENIZAÇÃO POR DANOS MATERIAIS",
    "danos_morais": "INDENIZAÇÃO POR DANOS MORAIS",
}
ORDEM_ACAO = ["declaratoria", "obrigacao_de_fazer", "restituicao", "danos_materiais", "danos_morais"]
MARCADOR_PROVA = re.compile(r"\[([A-Za-z0-9_-]+(?:\s*,\s*[A-Za-z0-9_-]+)*)\]")


class GeracaoFalhou(Exception):
    """Faltam dados ou a redação está inconsistente com o caso."""


# ---------------------------------------------------------------- formatação

def brl(valor: float) -> str:
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def data_br(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


def data_extenso(dia: date) -> str:
    return f"{dia.day} de {MESES[dia.month - 1]} de {dia.year}"


_UNIDADES = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez",
             "onze", "doze", "treze", "quatorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove"]
_DEZENAS = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
_CENTENAS = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos",
             "setecentos", "oitocentos", "novecentos"]


def _ate_999(n: int) -> str:
    if n == 100:
        return "cem"
    partes = []
    if n >= 100:
        partes.append(_CENTENAS[n // 100])
    resto = n % 100
    if resto >= 20:
        partes.append(_DEZENAS[resto // 10])
        if resto % 10:
            partes.append(_UNIDADES[resto % 10])
    elif resto:
        partes.append(_UNIDADES[resto])
    return " e ".join(partes)


def _inteiro_extenso(n: int) -> str:
    if n == 0:
        return "zero"
    grupos = []  # (texto, valor do grupo)
    milhoes, resto = divmod(n, 1_000_000)
    milhares, unidades = divmod(resto, 1000)
    if milhoes:
        grupos.append((_ate_999(milhoes) + (" milhão" if milhoes == 1 else " milhões"), milhoes))
    if milhares:
        grupos.append(("mil" if milhares == 1 else _ate_999(milhares) + " mil", milhares))
    if unidades:
        grupos.append((_ate_999(unidades), unidades))
    texto = grupos[0][0]
    for parte, valor in grupos[1:]:
        # "mil e quinhentos", "dois mil e cinquenta", mas "três mil quatrocentos e cinquenta"
        texto += (" e " if valor < 100 or valor % 100 == 0 else " ") + parte
    return texto


def valor_extenso(valor: float) -> str:
    """Valor em reais por extenso: 3450.0 -> 'três mil quatrocentos e cinquenta reais'."""
    centavos_total = round(valor * 100)
    reais, centavos = divmod(centavos_total, 100)
    partes = []
    if reais:
        texto = _inteiro_extenso(reais)
        if reais % 1_000_000 == 0:
            texto += " de"
        partes.append(texto + (" real" if reais == 1 else " reais"))
    if centavos:
        partes.append(_inteiro_extenso(centavos) + (" centavo" if centavos == 1 else " centavos"))
    return " e ".join(partes) if partes else "zero real"


def _documento(parte: dict) -> str:
    doc = parte.get("documento", "")
    digitos = so_digitos(doc)
    if len(digitos) == 11:
        return f"inscrito(a) no CPF sob o nº {formatar_cpf(digitos)}"
    if len(digitos) == 14:
        return f"inscrita no CNPJ sob o nº {formatar_cnpj(digitos)}"
    return f"documento nº {doc}"


def _endereco(end: dict | None, pessoa_fisica: bool) -> str | None:
    if not end:
        return None
    rua = end.get("logradouro", "")
    if end.get("numero"):
        rua += f", nº {end['numero']}"
    if end.get("complemento"):
        rua += f", {end['complemento']}"
    trechos = [t for t in [rua, end.get("bairro")] if t]
    cidade = end.get("cidade", "")
    if end.get("uf"):
        cidade += f"/{end['uf']}"
    if cidade:
        trechos.append(cidade)
    if end.get("cep"):
        trechos.append(f"CEP {end['cep']}")
    prefixo = "residente e domiciliado(a) na" if pessoa_fisica else "com sede na"
    return f"{prefixo} {', '.join(trechos)}"


def qualificacao(parte: dict) -> str:
    pf = parte.get("tipo") == "pessoa_fisica"
    trechos = [f"**{parte['nome'].upper()}**"]
    if parte.get("nome_fantasia"):
        trechos[0] += f" (nome fantasia “{parte['nome_fantasia']}”)"
    if pf:
        for campo in ("nacionalidade",):
            if parte.get(campo):
                trechos.append(parte[campo])
        if parte.get("estado_civil"):
            trechos.append(ESTADO_CIVIL.get(parte["estado_civil"], parte["estado_civil"]))
        if parte.get("profissao"):
            trechos.append(parte["profissao"])
    else:
        trechos.append(TIPO_EMPRESA.get(parte.get("tipo"), "pessoa jurídica de direito privado"))
    trechos.append(_documento(parte))
    endereco = _endereco(parte.get("endereco"), pf)
    if endereco:
        trechos.append(endereco)
    if parte.get("email"):
        trechos.append(f"e-mail {parte['email']}")
    if parte.get("telefone"):
        trechos.append(f"telefone {parte['telefone']}")
    if not pf and parte.get("representante"):
        trechos.append(f"neste ato representada por {parte['representante']}")
    return ", ".join(trechos)


def nome_da_acao(pedidos: list[dict]) -> str:
    tipos = {p["tipo"] for p in pedidos}
    nomes = [NOME_ACAO[t] for t in ORDEM_ACAO if t in tipos]
    if not nomes:
        titulo = "AÇÃO DE CONHECIMENTO"
    else:
        primeiro = nomes[0]
        titulo = ("AÇÃO " if primeiro == "DECLARATÓRIA" else "AÇÃO DE ") + primeiro
        if nomes[1:]:
            titulo += " C/C " + " E ".join(nomes[1:])
    if "tutela_urgencia" in tipos:
        titulo += " COM PEDIDO DE TUTELA DE URGÊNCIA"
    return titulo


def _texto_pedido(texto: str) -> str:
    texto = texto.strip().rstrip(".;")
    if len(texto) > 1 and texto[0].isupper() and not texto[1].isupper():
        texto = texto[0].lower() + texto[1:]
    return texto


# ---------------------------------------------------------------- montagem

def numerar_provas(caso: dict) -> dict[str, int]:
    return {prova["id"]: i for i, prova in enumerate(caso.get("provas", []), start=1)}


def trocar_marcadores(texto: str, numeros: dict[str, int]) -> str:
    def troca(m: re.Match) -> str:
        ids = [i.strip() for i in m.group(1).split(",")]
        faltando = [i for i in ids if i not in numeros]
        if faltando:
            raise GeracaoFalhou(f"Prova inexistente citada nos fatos: {', '.join(faltando)}")
        docs = sorted({numeros[i] for i in ids})
        if len(docs) == 1:
            return f"(doc. {docs[0]})"
        return "(docs. " + ", ".join(map(str, docs[:-1])) + f" e {docs[-1]})"

    return MARCADOR_PROVA.sub(troca, texto)


def montar(caso: dict, redacao: dict, jurisprudencia: dict | None, hoje: date) -> list[tuple]:
    """Devolve a petição como lista de blocos (tipo, conteúdo)."""
    erros = [e.message for e in Draft202012Validator(SCHEMA_REDACAO).iter_errors(redacao)]
    if erros:
        raise GeracaoFalhou("redacao.json fora do formato: " + "; ".join(erros))
    if redacao["caso_id"] != caso.get("id"):
        raise GeracaoFalhou("redacao.json é de outro caso (caso_id diferente).")
    triagem = caso.get("triagem") or {}
    if not triagem.get("cabe_no_jec") or not triagem.get("comarca"):
        raise GeracaoFalhou("A triagem não confirmou o JEC ou não definiu a comarca.")
    try:
        estado = estados.do_caso(caso)
    except estados.EstadoNaoAtendido as erro:
        raise GeracaoFalhou(str(erro)) from erro
    pedidos = caso["pedidos"]
    if "pedidos" in redacao and len(redacao["pedidos"]) != len(pedidos):
        raise GeracaoFalhou("redacao.json > pedidos precisa ter a mesma quantidade de pedidos do caso.json.")

    numeros = numerar_provas(caso)
    reus = caso["reus"]
    b: list[tuple] = []
    b.append(("enderecamento",
              f"EXCELENTÍSSIMO(A) SENHOR(A) JUIZ(A) DE DIREITO DO JUIZADO ESPECIAL CÍVEL "
              f"DA COMARCA DE {triagem['comarca'].upper()} – {triagem['uf'].upper()}"))
    b.append(("paragrafo", qualificacao(caso["autor"]) +
              ", vem, sem advogado, com fundamento na Lei 9.099/1995, propor a presente"))
    b.append(("titulo_acao", nome_da_acao(pedidos)))
    reus_txt = "; e ".join(qualificacao(r) for r in reus)
    b.append(("paragrafo", f"em face de {reus_txt}, pelos fatos e fundamentos a seguir."))

    secao = iter(["I", "II", "III", "IV", "V", "VI"])
    b.append(("secao", f"{next(secao)} – DOS FATOS"))
    for paragrafo in redacao["fatos"]:
        b.append(("paragrafo", trocar_marcadores(paragrafo, numeros)))

    b.append(("secao", f"{next(secao)} – DO DIREITO"))
    for topico in redacao["direito"]:
        b.append(("subsecao", topico["titulo"]))
        for paragrafo in topico["paragrafos"]:
            if MARCADOR_PROVA.search(paragrafo):
                paragrafo = trocar_marcadores(paragrafo, numeros)
            b.append(("paragrafo", paragrafo))

    decisoes = (jurisprudencia or {}).get("decisoes") or []
    if decisoes:
        b.append(("subsecao", "Da jurisprudência"))
        b.append(("paragrafo", estado.INTRODUCAO_DA_JURISPRUDENCIA))
        for d in decisoes:
            b.append(("paragrafo", f"{d['tribunal']}, {d['orgao_julgador']}, processo nº {d['processo']}, "
                                   f"julgado em {data_br(d['data_julgamento'])}:"))
            ementa = re.sub(r"\s+([.,;:])", r"\1", d["ementa_trecho"].strip())
            b.append(("citacao", f"“{ementa}”"))
            b.append(("paragrafo", f"Inteiro teor: {d['link']}"))

    if triagem.get("renuncia_excedente"):
        teto = triagem.get("teto_sem_advogado")
        if not teto:
            raise GeracaoFalhou("A triagem marcou renúncia ao excedente, mas não registrou o teto.")
        b.append(("secao", f"{next(secao)} – DA RENÚNCIA AO EXCEDENTE"))
        b.append(("paragrafo", "A parte autora, que litiga sem advogado, declara que renuncia ao crédito "
                               f"que exceder o limite de 20 salários mínimos ({brl(teto)}) "
                               "(Lei 9.099, art. 3º, § 3º; Lei 9.099, art. 9º)."))

    b.append(("secao", f"{next(secao)} – DOS PEDIDOS"))
    b.append(("paragrafo", "Diante do exposto, a parte autora pede:"))
    letras = iter("abcdefghij")
    citacao_reu = "das partes rés" if len(reus) > 1 else "da parte ré"
    b.append(("item", (f"{next(letras)})", f"a citação {citacao_reu} para comparecer à audiência de "
                                          "conciliação e, querendo, apresentar defesa;", 0)))
    if redacao["relacao_de_consumo"]:
        b.append(("item", (f"{next(letras)})", "a inversão do ônus da prova, por se tratar de relação "
                                              "de consumo (CDC, art. 6º, VIII);", 0)))
    letra_procedencia = next(letras)
    b.append(("item", (f"{letra_procedencia})", "a procedência dos pedidos, para:", 0)))
    for i, pedido in enumerate(pedidos, start=1):
        texto = _texto_pedido(redacao["pedidos"][i - 1] if "pedidos" in redacao else pedido["descricao"])
        if pedido.get("valor") is not None and pedido["tipo"] in {"restituicao", "danos_materiais", "danos_morais"}:
            texto += f", no valor de {brl(pedido['valor'])}"
        fim = "." if i == len(pedidos) else ";"
        b.append(("item", (f"{letra_procedencia}.{i})", texto + fim, 1)))
    b.append(("item", (f"{next(letras)})", "a produção de todas as provas admitidas em direito, "
                                          "especialmente os documentos anexos.", 0)))

    b.append(("secao", f"{next(secao)} – DO VALOR DA CAUSA"))
    b.append(("paragrafo", f"Dá-se à causa o valor de {brl(caso['valor_causa'])} "
                           f"({valor_extenso(caso['valor_causa'])})."))
    b.append(("paragrafo", "Termos em que pede deferimento."))
    cidade = (caso["autor"].get("endereco") or {}).get("cidade") or triagem["comarca"]
    b.append(("centro", f"{cidade}, {data_extenso(hoje)}."))
    assinatura = [caso["autor"]["nome"].upper()]
    if caso["autor"].get("representante") and caso["autor"].get("tipo") != "pessoa_fisica":
        assinatura.append(f"representada por {caso['autor']['representante']}")
    assinatura.append("parte autora, sem advogado (Lei 9.099, art. 9º)")
    b.append(("assinatura", assinatura))

    b.append(("secao", "DOCUMENTOS ANEXOS"))
    for prova in caso.get("provas", []):
        b.append(("item", (f"Doc. {numeros[prova['id']]} –", prova["descricao"].rstrip(".") + ".", 0)))
    return b


# ---------------------------------------------------------------- saída

def para_markdown(blocos: list[tuple]) -> str:
    linhas = []
    for tipo, conteudo in blocos:
        if tipo == "enderecamento":
            linhas.append(f"**{conteudo}**")
        elif tipo == "titulo_acao":
            linhas.append(f"**{conteudo}**")
        elif tipo == "secao":
            linhas.append(f"## {conteudo}")
        elif tipo == "subsecao":
            linhas.append(f"### {conteudo}")
        elif tipo == "citacao":
            linhas.append(f"> {conteudo}")
        elif tipo == "item":
            marcador, texto, nivel = conteudo
            linhas.append(f"{marcador} {texto}")
        elif tipo == "assinatura":
            linhas.append("  \n".join(conteudo))
        else:
            linhas.append(re.sub(r"(https?://\S+)", r"<\1>", conteudo))
    return "\n\n".join(linhas) + "\n"


def _rl(texto: str) -> str:
    """Texto -> marcação do reportlab (escapa, negrito e links)."""
    texto = html.escape(texto, quote=False)
    texto = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", texto)
    return re.sub(r"(https?://[^\s<]+)", r'<link href="\1" color="blue">\1</link>', texto)


def para_pdf(blocos: list[tuple], destino: Path, titulo: str) -> None:
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer

    base = ParagraphStyle("base", fontName="Times-Roman", fontSize=12, leading=18,
                          alignment=TA_JUSTIFY, spaceAfter=8)
    estilos = {
        "enderecamento": ParagraphStyle("end", parent=base, fontName="Times-Bold", spaceAfter=36),
        "paragrafo": ParagraphStyle("par", parent=base, firstLineIndent=1.25 * cm),
        "titulo_acao": ParagraphStyle("tit", parent=base, fontName="Times-Bold", alignment=TA_CENTER,
                                      spaceBefore=6, spaceAfter=14),
        "secao": ParagraphStyle("sec", parent=base, fontName="Times-Bold", spaceBefore=12, keepWithNext=1),
        "subsecao": ParagraphStyle("sub", parent=base, fontName="Times-BoldItalic", keepWithNext=1),
        "citacao": ParagraphStyle("cit", parent=base, fontSize=11, leading=13.5, leftIndent=4 * cm,
                                  alignment=TA_LEFT),
        "centro": ParagraphStyle("cen", parent=base, alignment=TA_CENTER, spaceBefore=12),
        "assinatura": ParagraphStyle("ass", parent=base, alignment=TA_CENTER, spaceBefore=24),
    }

    historia = []
    for tipo, conteudo in blocos:
        if tipo == "item":
            marcador, texto, nivel = conteudo
            estilo = ParagraphStyle(f"item{nivel}", parent=base, leftIndent=(1.0 + nivel) * cm,
                                    firstLineIndent=0)
            historia.append(Paragraph(_rl(f"{marcador} {texto}"), estilo))
        elif tipo == "assinatura":
            historia.append(KeepTogether([Paragraph("<br/>".join(_rl(t) for t in conteudo),
                                                    estilos["assinatura"])]))
            historia.append(Spacer(1, 18))
        else:
            historia.append(Paragraph(_rl(conteudo), estilos[tipo]))

    def rodape(canvas, doc):
        canvas.saveState()
        canvas.setFont("Times-Roman", 10)
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"{doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(destino), pagesize=A4, leftMargin=3 * cm, topMargin=3 * cm,
                            rightMargin=2 * cm, bottomMargin=2 * cm, title=titulo,
                            author="Processa Já", invariant=1)
    doc.build(historia, onFirstPage=rodape, onLaterPages=rodape)


def sha256(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def gerar(pasta: Path, hoje: date | None = None) -> dict:
    """Gera peticao.md, peticao.pdf e peticao.meta.json na pasta do caso."""
    hoje = hoje or date.today()
    try:
        caso = json.loads((pasta / "caso.json").read_text(encoding="utf-8"))
        redacao = json.loads((pasta / "redacao.json").read_text(encoding="utf-8"))
    except FileNotFoundError as erro:
        raise GeracaoFalhou(f"Arquivo não encontrado: {erro.filename}") from erro
    caminho_jur = pasta / "jurisprudencia.json"
    jurisprudencia = json.loads(caminho_jur.read_text(encoding="utf-8")) if caminho_jur.exists() else None

    blocos = montar(caso, redacao, jurisprudencia, hoje)
    md = pasta / "peticao.md"
    pdf = pasta / "peticao.pdf"
    md.write_text(para_markdown(blocos), encoding="utf-8", newline="\n")
    para_pdf(blocos, pdf, f"Petição inicial – {caso['id']}")

    meta = {
        "caso_id": caso["id"],
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_peticao": hoje.isoformat(),
        "sha256_md": sha256(md),
        "sha256_pdf": sha256(pdf),
    }
    (pasta / "peticao.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")

    # Petição nova = aprovação antiga deixa de valer.
    aprovacao = caso.get("peticao") or {}
    if aprovacao.get("sha256_pdf") and aprovacao["sha256_pdf"] != meta["sha256_pdf"]:
        caso.pop("peticao")
        if caso.get("fase_atual") in {"protocolo"}:
            caso["fase_atual"] = "redacao"
        (pasta / "caso.json").write_text(json.dumps(caso, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
        meta["aprovacao_anterior_revogada"] = True
    return meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gera a petição do caso (peticao.md e peticao.pdf).")
    parser.add_argument("pasta", type=Path, help="pasta do caso (casos/<id>)")
    args = parser.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    try:
        meta = gerar(args.pasta)
    except GeracaoFalhou as erro:
        print(json.dumps({"erro": str(erro)}, ensure_ascii=False))
        return 2

    from conferir_peticao import conferir

    resultado = conferir(args.pasta)
    print(json.dumps({"gerado": meta, "conferencia": resultado}, ensure_ascii=False, indent=2))
    return 0 if resultado["aprovada_na_conferencia"] else 2


if __name__ == "__main__":
    sys.exit(main())
