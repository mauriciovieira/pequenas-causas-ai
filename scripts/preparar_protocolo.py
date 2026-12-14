"""Confere o caso antes do protocolo (Fase 5) e monta a ficha de preenchimento do eproc.

O agente só abre o navegador depois que este script responde "pronto". A ficha
(casos/<id>/protocolo-ficha.json) traz, tela por tela, o valor exato de cada campo do
eproc e a lista de anexos na ordem certa. No navegador, o agente copia da ficha: não
interpreta nem recalcula nada.

O que é conferido:
- a petição é a mesma que o usuário aprovou (hash do PDF, Fase 4);
- a comarca usa o eproc;
- o salário mínimo de hoje (Banco Central): o teto que vale é o da data do protocolo;
- cada anexo existe, é PDF e cabe no limite do eproc (11 MB por arquivo);
- as duas perguntas que só o usuário responde (justiça gratuita e Juízo 100% Digital).

Uso:
    python scripts/preparar_protocolo.py casos/<id> --justica-gratuita nao --juizo-100-digital sim
    python scripts/preparar_protocolo.py casos/<id> --sem-rede   # testes: não consulta o Banco Central

Código de saída: 0 = pronto; 2 = bloqueado (não abra o eproc); 3 = faltam respostas do usuário.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import salario_minimo
from aprovar_peticao import verificar
from documentos import cnpj_valido, cpf_valido, formatar_cnpj, formatar_cpf, so_digitos
from gerar_peticao import brl

RAIZ = Path(__file__).resolve().parent.parent
LIMITE_PDF_BYTES = 11 * 1024 * 1024  # manual "Eproc para o Cidadão", 13/04/2026: PDF até 11 MB
MAPA_VERIFICADO_EM = "2026-12-14"  # data em que o mapa de telas foi conferido com o manual oficial
URL_EPROC = "https://eproc1g.tjsp.jus.br/eproc"

# Botões que nunca podem ser clicados pelo agente: quem distribui a ação é o usuário.
BOTOES_PROIBIDOS = ["Confirmar ajuizamento", "Protocolar", "Ajuizar", "Distribuir", "Assinar", "Enviar"]

# Assuntos: o agente digita o filtro no eproc e escolhe, na lista, o assunto com esse nome.
# Não há códigos aqui de propósito: o nome é conferido na tela, não decorado.
ASSUNTOS_POR_PEDIDO = {
    "danos_morais": "Indenização por Dano Moral",
    "danos_materiais": "Indenização por Dano Material",
    "restituicao": "Indenização por Dano Material",
    "obrigacao_de_fazer": "Obrigação de Fazer",
}

TIPO_DOCUMENTO = {
    "identidade": "Documento de identificação",
    "comprovante_endereco": "Comprovante de endereço",
    "contrato_social": "Contrato social",
    "comprovante_me_epp": "Comprovante de enquadramento ME/EPP",
    "documento_do_caso": "Documento de prova",
}

RESPOSTAS = {"sim": True, "nao": False, "não": False}

# O que o agente explica ao usuário em cada tela (linguagem simples, com base legal conferida).
ARQUIVO_EXPLICACOES = RAIZ / "dados" / "explicacoes_eproc.json"


def explicacoes() -> dict:
    return json.loads(ARQUIVO_EXPLICACOES.read_text(encoding="utf-8"))["telas"]


def _documento(parte: dict) -> dict:
    """CPF/CNPJ como o eproc pede; sem número válido, a parte vai como 'Sem CPF/Sem CNPJ'."""
    digitos = so_digitos(parte.get("documento"))
    pessoa_fisica = parte.get("tipo") == "pessoa_fisica"
    if pessoa_fisica and len(digitos) == 11:
        return {"tipo_pessoa": "Física", "cpf": formatar_cpf(digitos)}
    if not pessoa_fisica and len(digitos) == 14:
        return {"tipo_pessoa": "Jurídica", "cnpj": formatar_cnpj(digitos)}
    return {"tipo_pessoa": "Física" if pessoa_fisica else "Jurídica", "sem_documento": True}


def _endereco(parte: dict) -> dict:
    end = parte.get("endereco")
    if not end:
        return {"desconhecido": True}
    return {
        "tipo": "Residencial" if parte.get("tipo") == "pessoa_fisica" else "Comercial",
        "cep": end.get("cep"),
        "logradouro": end.get("logradouro"),
        "numero": end.get("numero"),
        "complemento": end.get("complemento"),
        "bairro": end.get("bairro"),
        "cidade": end.get("cidade"),
        "uf": end.get("uf"),
        "favorito": True,
    }


def _contatos(parte: dict) -> list[dict]:
    contatos = []
    if parte.get("email"):
        contatos.append({"forma": "E-mail", "contato": parte["email"]})
    if parte.get("telefone"):
        contatos.append({"forma": "Celular", "contato": parte["telefone"]})
    return contatos


def _assuntos(caso: dict, relacao_de_consumo: bool | None) -> list[dict]:
    vistos, assuntos = set(), []
    for pedido in caso.get("pedidos", []):
        nome = ASSUNTOS_POR_PEDIDO.get(pedido["tipo"])
        if nome and nome not in vistos:
            vistos.add(nome)
            assuntos.append({"filtro": nome, "pedido": pedido["tipo"]})
    for i, assunto in enumerate(assuntos):
        assunto["principal"] = i == 0
        if relacao_de_consumo:
            assunto["preferir_ramo"] = "DIREITO DO CONSUMIDOR"
    return assuntos


def _anexos(caso: dict, pasta: Path, aprovacao: dict, erros: list[str]) -> list[dict]:
    pdf_peticao = pasta / aprovacao.get("arquivo_pdf", "peticao.pdf")
    lista = [{
        "ordem": 1,
        "arquivo": str(pdf_peticao.resolve()),
        "tipo_filtro": "inic",
        "tipo_sugerido": "PETIÇÃO INICIAL",
        "sigilo": "Sem Sigilo (Nível 0)",
        "descricao": "Petição inicial",
    }]
    for n, prova in enumerate(caso.get("provas", []), start=1):
        caminho = pasta / prova["arquivo"]
        lista.append({
            "ordem": n + 1,
            "doc": n,
            "arquivo": str(caminho.resolve()),
            "tipo_filtro": None,
            "tipo_sugerido": TIPO_DOCUMENTO.get(prova.get("tipo", "documento_do_caso")),
            "sigilo": "Sem Sigilo (Nível 0)",
            "descricao": prova["descricao"],
        })
    for anexo in lista:
        caminho = Path(anexo["arquivo"])
        if not caminho.exists():
            erros.append(f"Anexo não encontrado: {caminho.name}.")
            continue
        anexo["tamanho_bytes"] = caminho.stat().st_size
        if caminho.suffix.lower() != ".pdf":
            erros.append(f"{caminho.name} não é PDF. Converta com scripts/imagem_para_pdf.py.")
        if anexo["tamanho_bytes"] > LIMITE_PDF_BYTES:
            erros.append(f"{caminho.name} tem mais de 11 MB, o limite do eproc por arquivo. Reduza ou divida.")
    return lista


def _conferir_teto(caso: dict, sm_hoje: dict | None, avisos: list[str], erros: list[str]) -> dict:
    triagem = caso.get("triagem") or {}
    teto_triagem = triagem.get("teto_sem_advogado")
    valor = float(caso.get("valor_causa", 0))
    if sm_hoje is None:
        avisos.append("Salário mínimo não consultado agora (modo sem rede). Use só em testes.")
        return {"teto_triagem": teto_triagem, "teto_hoje": None, "consultado_em": None}
    teto_hoje = sm_hoje["teto_sem_advogado"]
    avisos.extend(sm_hoje.get("alertas", []))
    if valor > teto_hoje + 0.005:
        erros.append(
            f"O valor da causa ({brl(valor)}) passou do limite sem advogado de hoje ({brl(teto_hoje)}). "
            "Volte à triagem antes de protocolar."
        )
    if teto_triagem and abs(teto_hoje - teto_triagem) > 0.005:
        aviso = (f"O salário mínimo mudou desde a triagem: o limite sem advogado era {brl(teto_triagem)} "
                 f"e hoje é {brl(teto_hoje)}.")
        if triagem.get("renuncia_excedente"):
            aviso += (" Este caso tem renúncia ao que passa do limite. Com o novo limite, talvez a renúncia "
                      "precise ser refeita. Fale com o usuário antes de seguir.")
        avisos.append(aviso)
    return {"teto_triagem": teto_triagem, "teto_hoje": teto_hoje,
            "salario_minimo": sm_hoje["valor"], "consultado_em": sm_hoje["consultado_em"]}


def preparar(pasta: Path, justica_gratuita: bool | None, juizo_100_digital: bool | None,
             salario_hoje: dict | None, agora: datetime | None = None) -> dict:
    """Confere tudo e devolve {situacao: pronto|bloqueado|faltam_respostas, erros, avisos, ficha}."""
    agora = agora or datetime.now(timezone.utc)
    erros: list[str] = []
    avisos: list[str] = []
    perguntas: list[str] = []

    caso = json.loads((pasta / "caso.json").read_text(encoding="utf-8"))
    aprovacao = verificar(pasta)
    if not aprovacao["aprovada"]:
        erros.append(aprovacao["motivo"])

    triagem = caso.get("triagem") or {}
    if not triagem.get("cabe_no_jec"):
        erros.append("A triagem não confirmou que o caso cabe no JEC.")
    if triagem.get("sistema") != "eproc":
        erros.append(f"A comarca usa o sistema {triagem.get('sistema') or 'desconhecido'}, não o eproc. "
                     "Esta skill só cobre o eproc.")
    if not triagem.get("comarca"):
        erros.append("Falta a comarca na triagem.")

    teto = _conferir_teto(caso, salario_hoje, avisos, erros)
    anexos = _anexos(caso, pasta, caso.get("peticao") or {}, erros)

    redacao_path = pasta / "redacao.json"
    relacao_de_consumo = None
    if redacao_path.exists():
        relacao_de_consumo = json.loads(redacao_path.read_text(encoding="utf-8")).get("relacao_de_consumo")

    if justica_gratuita is None:
        perguntas.append("Justiça gratuita. " + explicacoes()["tela_3_autores"]["campos"]["justica_gratuita"]["explicacao"]
                         + " Quer pedir? Responda sim ou não.")
    if juizo_100_digital is None:
        perguntas.append("Juízo 100% Digital. " + explicacoes()["tela_5_documentos"]["campos"]["juizo_100_digital"]["explicacao"]
                         + " Quer optar? Responda sim ou não.")

    autor = caso["autor"]
    # O eproc só deixa avançar com e-mail E celular do autor (manual, tela Partes).
    if not autor.get("email"):
        perguntas.append("Qual é o seu e-mail? O eproc exige um e-mail para o Juizado mandar avisos do processo. "
                         "Grave a resposta no caso.json (autor.email) e rode este script de novo.")
    if not autor.get("telefone"):
        perguntas.append("Qual é o seu celular com DDD? O eproc exige um celular para contato. "
                         "Grave a resposta no caso.json (autor.telefone) e rode este script de novo.")
    for reu in caso.get("reus", []):
        if not reu.get("endereco"):
            avisos.append(f"Não há endereço de {reu['nome']}. No Juizado não existe citação por edital "
                          "(Lei 9.099, art. 18, § 2º): sem endereço, o processo pode não andar. Pergunte ao usuário "
                          "se ele consegue o endereço (nota fiscal, site da empresa, consumidor.gov.br) antes de seguir.")
    for parte in [autor, *caso.get("reus", [])]:
        digitos = so_digitos(parte.get("documento"))
        if digitos and not (cpf_valido(digitos) or cnpj_valido(digitos)):
            avisos.append(f"O CPF/CNPJ de {parte['nome']} não é válido: o eproc vai recusar a consulta na "
                          "Receita Federal. Confira o número com o usuário.")
    if autor.get("tipo") != "pessoa_fisica":
        avisos.append("O autor é empresa: o login no eproc é do representante, e a tela de partes pode ser "
                      "diferente do mapa. Confira cada tela com atenção.")

    pedidos = caso.get("pedidos", [])
    ficha = {
        "caso_id": caso["id"],
        "gerada_em": agora.isoformat(timespec="seconds"),
        "mapa_verificado_em": MAPA_VERIFICADO_EM,
        "url_eproc": URL_EPROC,
        "conferencias": {
            "peticao_aprovada": aprovacao["aprovada"],
            "sha256_pdf": aprovacao.get("sha256_pdf"),
            "teto": teto,
        },
        "login": {
            "quem_faz": "o usuário, na janela do navegador",
            "nome_esperado_na_tela": autor["nome"],
        },
        "tela_1_informacoes_do_processo": {
            "desejo_entrar_com_a_acao_em": triagem.get("comarca"),
            "valor_da_causa": f"{float(caso.get('valor_causa', 0)):.2f}".replace(".", ","),
            "valor_da_causa_por_extenso": brl(float(caso.get("valor_causa", 0))),
            "rito": "JUIZADO ESPECIAL",
            "area": "Cível",
            "classe_processual": "PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL",
            "renuncia_valor_excedente": bool(triagem.get("renuncia_excedente")),
            "nivel_de_sigilo": "Nível 0 (sem sigilo)",
            "processo_originario": None,
        },
        "tela_2_assuntos": _assuntos(caso, relacao_de_consumo),
        "tela_3_autores": [{
            "nome": autor["nome"],
            **_documento(autor),
            "principal": True,
            "justica_gratuita": None if justica_gratuita is None else
                ("Requerida" if justica_gratuita else "Não Requerida"),
            "endereco": _endereco(autor),
            "contatos": _contatos(autor),
        }],
        "tela_4_reus": [{
            "nome": reu["nome"],
            **_documento(reu),
            "principal": i == 0,
            "endereco": _endereco(reu),
            "contatos": _contatos(reu),
        } for i, reu in enumerate(caso.get("reus", []))],
        "tela_5_documentos": {
            "informacoes_adicionais": {
                "requer_liminar_antecipacao_de_tutela": any(p["tipo"] == "tutela_urgencia" for p in pedidos),
                "opcao_por_juizo_100_digital": juizo_100_digital,
                "demais_opcoes": "deixar como o eproc mostrar (prioridade de idoso é marcada pelo próprio sistema)",
            },
            "anexos": anexos,
        },
        "parada": {
            "pode_clicar": "Finalizar (só abre o resumo do cadastro)",
            "tela_de_revisao": "Resumo das Informações, com o botão 'Confirmar ajuizamento'",
            "nunca_clicar": BOTOES_PROIBIDOS,
            "print": str((pasta / "revisao.png").resolve()),
        },
    }

    # Cada tela da ficha leva o que explicar ao usuário e o que perguntar a ele.
    textos = explicacoes()
    ficha["explicar"] = {
        tela: {
            "resumo": dados["resumo"],
            "campos": {chave: {"rotulo": c["rotulo"], "quem_decide": c["quem_decide"], "explicacao": c["explicacao"]}
                       for chave, c in dados["campos"].items()},
        }
        for tela, dados in textos.items()
    }

    if erros:
        situacao = "bloqueado"
    elif perguntas:
        situacao = "faltam_respostas"
    else:
        situacao = "pronto"
    return {"situacao": situacao, "erros": erros, "avisos": avisos, "perguntas": perguntas, "ficha": ficha}


def _resposta(valor: str | None) -> bool | None:
    if valor is None:
        return None
    return RESPOSTAS[valor.casefold()]


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pasta", type=Path)
    parser.add_argument("--justica-gratuita", choices=["sim", "nao"])
    parser.add_argument("--juizo-100-digital", choices=["sim", "nao"])
    parser.add_argument("--sem-rede", action="store_true", help="não consulta o salário mínimo (só testes)")
    args = parser.parse_args(argv)

    salario_hoje = None
    if not args.sem_rede:
        try:
            salario_hoje = salario_minimo.consultar()
        except salario_minimo.SalarioMinimoIndisponivel as erro:
            print(json.dumps({"situacao": "bloqueado", "erros": [
                f"{erro} O teto precisa ser conferido no dia do protocolo: tente de novo em alguns minutos."
            ]}, ensure_ascii=False, indent=2))
            return 2

    resultado = preparar(args.pasta, _resposta(args.justica_gratuita), _resposta(args.juizo_100_digital),
                         salario_hoje)
    if resultado["situacao"] != "bloqueado":
        (args.pasta / "protocolo-ficha.json").write_text(
            json.dumps(resultado["ficha"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    saida = {k: v for k, v in resultado.items() if k != "ficha"}
    if resultado["situacao"] != "bloqueado":
        saida["ficha"] = str(args.pasta / "protocolo-ficha.json")
    print(json.dumps(saida, ensure_ascii=False, indent=2))
    return {"pronto": 0, "bloqueado": 2, "faltam_respostas": 3}[resultado["situacao"]]


if __name__ == "__main__":
    sys.exit(main())
