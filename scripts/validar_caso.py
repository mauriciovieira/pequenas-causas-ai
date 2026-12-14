"""Valida o pacote do caso (Fase 2) e gera a lista do que falta.

Duas camadas:
  1. Estrutura: o caso.json bate com schemas/caso.schema.json.
  2. Regras do caso: provas ligadas aos fatos, arquivos PDF existentes, soma dos pedidos,
     teto da triagem, CPF/CNPJ, documentos pessoais e dados que a petição e o eproc exigem.

O resultado separa:
  - erros: algo está errado e precisa ser corrigido (o caso não avança);
  - perguntar: informação que falta e deve ser perguntada ao usuário;
  - documentos_faltantes: arquivos que o usuário precisa providenciar;
  - avisos: pontos de atenção que não bloqueiam.

Uso:
    python scripts/validar_caso.py casos/<id>/caso.json              # resumo em texto
    python scripts/validar_caso.py casos/<id>/caso.json --checklist  # também grava casos/<id>/pendencias.md
    python scripts/validar_caso.py casos/<id>/caso.json --json       # saída para o agente
    python scripts/validar_caso.py exemplos/caso-exemplo.json --exemplo  # aceita CPF/CNPJ fictícios

Código de saída: 0 = pronto para a próxima fase; 1 = há pendências; 2 = há erros.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

import estados
from documentos import cep_valido, cnpj_valido, cpf_valido, so_digitos

RAIZ = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((RAIZ / "schemas" / "caso.schema.json").read_text(encoding="utf-8"))

ROTULO_ESTADO_CIVIL = "estado civil (solteiro, casado, divorciado, viúvo, separado ou união estável)"
CAMPOS_ENDERECO = {
    "logradouro": "rua/avenida",
    "numero": "número",
    "bairro": "bairro",
    "cidade": "cidade",
    "uf": "estado (UF)",
    "cep": "CEP",
}
DOCUMENTOS_PESSOAIS = {
    "identidade": "Documento de identidade com foto (RG ou CNH) de quem entra com a ação",
    "comprovante_endereco": "Comprovante de endereço recente (conta de água, luz, telefone ou banco)",
}
DOCUMENTOS_EMPRESA = {
    "contrato_social": "Contrato social ou requerimento de empresário da sua empresa",
    "comprovante_me_epp": "Comprovante de que a empresa é ME/EPP (ex.: certidão da Junta Comercial ou do Simples)",
}
PEDIDOS_COM_VALOR = {"restituicao", "danos_materiais", "danos_morais"}
TOLERANCIA = 0.01


def _brl(valor: float) -> str:
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def _data_br(iso: str) -> str:
    try:
        return date.fromisoformat(iso).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return str(iso)


def _eh_pdf(caminho: Path) -> bool:
    with open(caminho, "rb") as f:
        return f.read(5) == b"%PDF-"


class Resultado:
    def __init__(self) -> None:
        self.erros: list[str] = []
        self.perguntar: list[str] = []
        self.documentos_faltantes: list[str] = []
        self.avisos: list[str] = []

    @property
    def situacao(self) -> str:
        if self.erros:
            return "com_erros"
        if self.perguntar or self.documentos_faltantes:
            return "incompleto"
        return "pronto"

    def como_dict(self) -> dict:
        return {
            "situacao": self.situacao,
            "erros": self.erros,
            "perguntar": self.perguntar,
            "documentos_faltantes": self.documentos_faltantes,
            "avisos": self.avisos,
        }


def _validar_estrutura(caso: dict, r: Resultado) -> None:
    validador = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
    for erro in sorted(validador.iter_errors(caso), key=lambda e: list(e.absolute_path)):
        caminho = "/".join(str(p) for p in erro.absolute_path) or "(raiz)"
        r.erros.append(f"Estrutura inválida em '{caminho}': {erro.message}")


def _validar_parte(parte: dict, papel: str, r: Resultado, exemplo: bool) -> None:
    nome = parte.get("nome") or papel
    tipo = parte.get("tipo")
    documento = parte.get("documento", "")

    if tipo == "pessoa_fisica":
        ok, rotulo = cpf_valido(documento), "CPF"
    else:
        ok, rotulo = cnpj_valido(documento), "CNPJ"
    if documento and not ok:
        msg = f"{rotulo} de {nome} ({documento}) é inválido: confira os números."
        (r.avisos if exemplo else r.erros).append(msg + (" (aceito no modo exemplo)" if exemplo else ""))

    endereco = parte.get("endereco") or {}
    if papel == "autor":
        faltando = [rot for campo, rot in CAMPOS_ENDERECO.items() if not endereco.get(campo)]
        if faltando:
            r.perguntar.append(f"Seu endereço completo: falta {', '.join(faltando)}.")
        if tipo == "pessoa_fisica":
            if not parte.get("nacionalidade"):
                r.perguntar.append("Sua nacionalidade (ex.: brasileira).")
            if not parte.get("estado_civil"):
                r.perguntar.append(f"Seu {ROTULO_ESTADO_CIVIL}.")
            if not parte.get("profissao"):
                r.perguntar.append("Sua profissão (se não trabalha, pode ser 'do lar', 'estudante', 'aposentado'...).")
        else:
            if not parte.get("representante"):
                r.perguntar.append("Nome do sócio ou administrador que representa a empresa.")
        if not parte.get("email") and not parte.get("telefone"):
            r.perguntar.append("Um e-mail ou telefone para o Juizado falar com você.")
    else:
        essenciais = ["logradouro", "cidade", "uf"]
        faltando = [CAMPOS_ENDERECO[c] for c in essenciais if not endereco.get(c)]
        if faltando:
            r.perguntar.append(
                f"Endereço de {nome} (para o Juizado enviar a citação): falta {', '.join(faltando)}."
            )
        elif not endereco.get("cep"):
            r.avisos.append(f"Endereço de {nome} sem CEP: tente encontrar, ajuda na citação.")

    cep = endereco.get("cep")
    if cep and not cep_valido(cep):
        r.erros.append(f"CEP de {nome} ({cep}) deve ter 8 números.")
    if cep and so_digitos(cep) == "00000000":
        (r.avisos if exemplo else r.erros).append(f"CEP de {nome} parece fictício ({cep}).")


def _validar_fatos_e_provas(caso: dict, pasta: Path | None, hoje: date, r: Resultado) -> None:
    provas = caso.get("provas") or []
    ids = [p.get("id") for p in provas]
    duplicados = {i for i in ids if ids.count(i) > 1}
    for i in sorted(duplicados):
        r.erros.append(f"Há mais de uma prova com o id '{i}'.")
    por_id = {p.get("id"): p for p in provas}

    citadas: set[str] = set()
    datas_validas: list[date] = []
    for fato in caso.get("fatos") or []:
        descricao = fato.get("descricao", "")
        resumo = descricao if len(descricao) <= 70 else descricao[:67] + "..."
        try:
            quando = date.fromisoformat(fato.get("data", ""))
        except (TypeError, ValueError):
            continue  # a camada de estrutura já acusou
        datas_validas.append(quando)
        if quando > hoje:
            r.erros.append(f"O fato '{resumo}' está com data no futuro ({_data_br(fato['data'])}).")

        refs = fato.get("provas") or []
        for ref in refs:
            citadas.add(ref)
            if ref not in por_id:
                r.erros.append(f"O fato '{resumo}' cita a prova '{ref}', que não está na lista de provas.")
        if fato.get("relevante", True) and not refs:
            r.documentos_faltantes.append(
                f"Prova do fato de {_data_br(fato.get('data'))}: {resumo} "
                "(print, comprovante, e-mail, protocolo, foto...)"
            )

    if datas_validas != sorted(datas_validas):
        r.avisos.append("Os fatos não estão em ordem cronológica; a petição vai ordená-los.")

    tipos_presentes = set()
    for prova in provas:
        tipo = prova.get("tipo", "documento_do_caso")
        tipos_presentes.add(tipo)
        arquivo = prova.get("arquivo", "")
        descricao = prova.get("descricao", arquivo)
        if tipo == "documento_do_caso" and prova.get("id") not in citadas:
            r.avisos.append(f"A prova '{descricao}' não está ligada a nenhum fato.")
        if pasta is None or not arquivo:
            continue
        caminho = (pasta / arquivo).resolve()
        if pasta.resolve() not in caminho.parents:
            r.erros.append(f"O arquivo '{arquivo}' precisa ficar dentro da pasta do caso.")
        elif not caminho.exists():
            r.documentos_faltantes.append(f"{descricao} (arquivo esperado: {arquivo})")
        elif not _eh_pdf(caminho):
            r.erros.append(f"O arquivo '{arquivo}' não é um PDF de verdade. Converta antes de anexar.")

    autor_tipo = (caso.get("autor") or {}).get("tipo")
    exigidos = dict(DOCUMENTOS_PESSOAIS)
    if autor_tipo in {"microempresa", "empresa_pequeno_porte"}:
        exigidos.update(DOCUMENTOS_EMPRESA)
    for tipo, descricao in exigidos.items():
        if tipo not in tipos_presentes:
            r.documentos_faltantes.append(descricao)


def _validar_valores(caso: dict, r: Resultado) -> None:
    pedidos = caso.get("pedidos") or []
    soma = 0.0
    for pedido in pedidos:
        valor = pedido.get("valor")
        if pedido.get("tipo") in PEDIDOS_COM_VALOR and valor is None:
            r.perguntar.append(f"Quanto você quer pedir em: {pedido.get('descricao', pedido.get('tipo'))}?")
        if isinstance(valor, (int, float)):
            soma += valor

    valor_causa = caso.get("valor_causa")
    triagem = caso.get("triagem") or {}
    teto = triagem.get("teto_sem_advogado")
    renuncia = triagem.get("renuncia_excedente", False)
    if not isinstance(valor_causa, (int, float)):
        return

    if renuncia:
        if teto is not None and valor_causa > teto + TOLERANCIA:
            r.erros.append(
                f"Com renúncia ao excedente, o valor da causa deve ser no máximo {_brl(teto)} "
                f"(está {_brl(valor_causa)})."
            )
        if soma > valor_causa + TOLERANCIA:
            r.avisos.append(
                f"Os pedidos somam {_brl(soma)}, mas por causa da renúncia o máximo a receber é {_brl(valor_causa)}."
            )
    else:
        if abs(soma - valor_causa) > TOLERANCIA:
            r.erros.append(
                f"O valor da causa ({_brl(valor_causa)}) deve ser a soma dos pedidos ({_brl(soma)})."
            )
        if teto is not None and valor_causa > teto + TOLERANCIA:
            r.erros.append(
                f"O valor da causa ({_brl(valor_causa)}) passou do limite sem advogado ({_brl(teto)}). "
                "Refaça a triagem para decidir sobre a renúncia ao excedente."
            )


def validar(caso: dict, pasta: Path | None = None, hoje: date | None = None, exemplo: bool = False) -> dict:
    """Valida o caso. `pasta` é a pasta do caso, para conferir os arquivos; None pula essa parte."""
    hoje = hoje or date.today()
    r = Resultado()
    _validar_estrutura(caso, r)

    triagem = caso.get("triagem") or {}
    if triagem.get("cabe_no_jec") is False:
        r.erros.append("A triagem concluiu que este caso não cabe no JEC sem advogado. O fluxo deve parar.")
    elif triagem.get("cabe_no_jec"):
        try:
            estados.do_caso(caso)
        except estados.EstadoNaoAtendido as erro:
            r.erros.append(str(erro))

    if isinstance(caso.get("autor"), dict):
        _validar_parte(caso["autor"], "autor", r, exemplo)
    for reu in caso.get("reus") or []:
        if isinstance(reu, dict):
            _validar_parte(reu, "réu", r, exemplo)

    _validar_fatos_e_provas(caso, pasta, hoje, r)
    _validar_valores(caso, r)
    return r.como_dict()


def montar_checklist(caso: dict, resultado: dict) -> str:
    """Texto em linguagem simples para casos/<id>/pendencias.md."""
    linhas = [f"# O que falta no seu caso ({caso.get('id', 'sem id')})", ""]
    situacao = resultado["situacao"]
    if situacao == "pronto":
        linhas += ["✅ **Está tudo certo.** Podemos seguir para a busca de jurisprudência.", ""]
    else:
        linhas += ["Assim que você resolver os itens abaixo, o caso fica pronto para a próxima etapa.", ""]

    if resultado["erros"]:
        linhas += ["## Para corrigir", ""] + [f"- ❗ {e}" for e in resultado["erros"]] + [""]
    if resultado["perguntar"]:
        linhas += ["## Informações que faltam", ""] + [f"- [ ] {p}" for p in resultado["perguntar"]] + [""]
    if resultado["documentos_faltantes"]:
        linhas += [
            "## Documentos para providenciar",
            "",
            "Pode mandar foto, print ou PDF: o agente converte para PDF e coloca na pasta certa.",
            "",
        ] + [f"- [ ] {d}" for d in resultado["documentos_faltantes"]] + [""]
    if resultado["avisos"]:
        linhas += ["## Atenção", ""] + [f"- {a}" for a in resultado["avisos"]] + [""]
    linhas += ["---", "_Gerado automaticamente pelo Processa Já. Não é orientação jurídica._", ""]
    return "\n".join(linhas)


def _resumo_texto(resultado: dict) -> str:
    titulos = {
        "erros": "Erros",
        "perguntar": "Perguntar ao usuário",
        "documentos_faltantes": "Documentos faltantes",
        "avisos": "Avisos",
    }
    partes = [f"Situação: {resultado['situacao']}"]
    for chave, titulo in titulos.items():
        if resultado[chave]:
            partes.append(f"\n{titulo}:")
            partes += [f"  - {item}" for item in resultado[chave]]
    return "\n".join(partes)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Valida o caso.json do Processa Já.")
    parser.add_argument("caso", type=Path, help="caminho do caso.json")
    parser.add_argument("--json", action="store_true", help="saída em JSON")
    parser.add_argument("--checklist", action="store_true", help="grava pendencias.md na pasta do caso")
    parser.add_argument("--exemplo", action="store_true", help="aceita CPF/CNPJ/CEP fictícios (só para exemplos)")
    args = parser.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")

    try:
        caso = json.loads(args.caso.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as erro:
        print(f"Não foi possível ler {args.caso}: {erro}", file=sys.stderr)
        return 2

    pasta = args.caso.resolve().parent
    resultado = validar(caso, pasta=pasta, exemplo=args.exemplo)

    if args.checklist:
        (pasta / "pendencias.md").write_text(montar_checklist(caso, resultado), encoding="utf-8")

    print(json.dumps(resultado, ensure_ascii=False, indent=2) if args.json else _resumo_texto(resultado))
    return {"pronto": 0, "incompleto": 1, "com_erros": 2}[resultado["situacao"]]


if __name__ == "__main__":
    sys.exit(main())
