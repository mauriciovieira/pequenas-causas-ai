"""Trava do navegador (Fase 5): hook do Claude Code para as ferramentas do Playwright MCP.

Regras invioláveis do projeto, agora checadas por código e não só por instrução:
- o agente nunca clica em "Confirmar ajuizamento", "Protocolar", "Assinar", "Enviar" ou equivalente;
- o agente nunca toca no login: não digita nem clica fora do sistema do tribunal (tela de login,
  certificado, gov.br) nem em campo
  de senha ou código;
- o agente não roda JavaScript na página (daria para clicar por baixo dos panos).

Como funciona:
- PostToolUse (`pos`): lê a resposta de cada ferramenta do Playwright e guarda o endereço da página e
  o nome de cada elemento (`button "Próxima" [ref=e12]`). Assim a trava sabe o nome real do botão,
  e não depende da descrição que o agente escreveu.
- PreToolUse (`pre`): antes de cada ação, decide se deixa passar. Na dúvida, bloqueia.

Configurado em .claude/settings.json. Estado em .playwright-mcp/guarda-estado.json (fora do Git).
"""

from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

RAIZ = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parent.parent)
ARQUIVO_ESTADO = RAIZ / ".playwright-mcp" / "guarda-estado.json"

PREFIXO = "mcp__playwright__"

# Hosts onde o agente pode agir no ensaio local. Os do tribunal vêm de cada estado (HOSTS_PREENCHIMENTO
# em scripts/estados/<uf>/__init__.py); a página de login nunca entra nessa lista.
HOSTS_LOCAIS = {"localhost", "127.0.0.1"}

# Botões que só o usuário clica. Comparação sem acento e sem maiúsculas.
PROIBIDOS = [
    "confirmar ajuizamento", "ajuizar", "protocolar", "distribuir", "assinar",
    "enviar", "peticionar", "transmitir",
    # login: quem entra é o usuário
    "gov.br", "govbr", "certificado digital", "autenticar", "acessar com", "entrar com gov",
    "entrar no sistema", "autenticacao em dois fatores", "desativar 2fa", "esqueci minha senha",
]
# Botões de login com nome curto ("Entrar", "Login"): bloqueados só quando o nome é exatamente esse,
# para não confundir com o campo "Desejo entrar com a ação em".
LOGIN_EXATO = {"entrar", "login", "acessar", "logar", "fazer login"}
CAMPOS_SENSIVEIS = ["senha", "password", "2fa", "otp", "token", "codigo de verificacao", "codigo de seguranca",
                    "codigo de acesso", "codigo enviado", "pin do certificado"]

FERRAMENTAS_LEITURA = {
    "browser_snapshot", "browser_take_screenshot", "browser_wait_for", "browser_console_messages",
    "browser_network_requests", "browser_network_request", "browser_tabs", "browser_navigate",
    "browser_navigate_back", "browser_resize", "browser_close", "browser_hover", "browser_find",
    "browser_install", "browser_emulate_media",
}
FERRAMENTAS_JS = {"browser_evaluate", "browser_run_code", "browser_run_code_unsafe"}
FERRAMENTAS_CLIQUE = {"browser_click", "browser_drag", "browser_drop"}
FERRAMENTAS_PREENCHIMENTO = {"browser_type", "browser_fill_form", "browser_select_option",
                             "browser_file_upload", "browser_press_key"}

RE_URL = re.compile(r"Page URL:\s*(\S+)")
RE_ELEMENTO = re.compile(r"""-\s+'?([a-z][\w-]*)\s+"((?:[^"\\]|\\.)*)"[^\n]*?\[ref=([\w-]+)\]""")
RE_ELEMENTO_SEM_ASPAS = re.compile(r'-[ \t]+([a-z][\w-]*)[ \t]+\[ref=([\w-]+)\][^\n:]*:[ \t]*(\S[^\n]*)')
RE_ARQUIVO_SNAPSHOT = re.compile(r'\]\(([^)\n]+?\.ya?ml)\)')
RE_DIALOGO = re.compile(r'dialog with message "((?:[^"\\]|\\.)*)"')


def normalizar(texto: str | None) -> str:
    texto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in texto if not unicodedata.combining(c)).casefold()


def _proibido(texto: str) -> str | None:
    t = normalizar(texto)
    if t.strip(" .:") in LOGIN_EXATO:
        return t.strip(" .:")
    for termo in PROIBIDOS:
        if re.search(rf"(?<![a-z]){re.escape(termo)}(?![a-z])", t):
            return termo
    return None


def _sensivel(texto: str) -> str | None:
    t = normalizar(texto)
    for termo in CAMPOS_SENSIVEIS:
        if re.search(rf"(?<![a-z]){re.escape(termo)}(?![a-z])", t):
            return termo
    return None


def _textos(valor) -> list[str]:
    """Junta todas as strings da resposta da ferramenta, qualquer que seja o formato."""
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, dict):
        return [t for v in valor.values() for t in _textos(v)]
    if isinstance(valor, list):
        return [t for v in valor for t in _textos(v)]
    return []


def ler_estado() -> dict:
    try:
        return json.loads(ARQUIVO_ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"url": None, "elementos": {}, "dialogo": None}


def gravar_estado(estado: dict) -> None:
    ARQUIVO_ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ARQUIVO_ESTADO.write_text(json.dumps(estado, ensure_ascii=False), encoding="utf-8")


def atualizar_estado(evento: dict, estado: dict) -> dict:
    """PostToolUse: guarda a URL, os nomes dos elementos e o diálogo aberto."""
    texto = "\n".join(_textos(evento.get("tool_response")))
    # O Playwright MCP novo grava o snapshot num arquivo .yml e só devolve o link.
    for nome in RE_ARQUIVO_SNAPSHOT.findall(texto):
        caminho = Path(nome.replace("\\", "/"))
        caminho = caminho if caminho.is_absolute() else RAIZ / caminho
        try:
            texto += "\n" + caminho.read_text(encoding="utf-8")
        except OSError:
            pass
    urls = RE_URL.findall(texto)
    if urls and urls[-1] != estado.get("url"):
        estado = {"url": urls[-1], "elementos": {}, "dialogo": None}
    for papel, ref, nome in RE_ELEMENTO_SEM_ASPAS.findall(texto):
        estado.setdefault("elementos", {})[ref] = nome.strip().strip('"')
    for papel, nome, ref in RE_ELEMENTO.findall(texto):
        estado.setdefault("elementos", {})[ref] = nome.replace('\\"', '"')
    dialogos = RE_DIALOGO.findall(texto)
    estado["dialogo"] = dialogos[-1] if dialogos else None
    return estado


def _host(url: str | None) -> str:
    if not url:
        return ""
    partes = urlparse(url)
    return "arquivo-local" if partes.scheme == "file" else (partes.hostname or "")


def hosts_de_preenchimento() -> set[str]:
    """Ensaio local mais os hosts que os estados declaram. Estado quebrado levanta erro, e a trava bloqueia."""
    # Import aqui dentro, e não no topo: erro no import derrubaria o hook antes do bloqueio (falha aberta).
    import estados

    hosts = set(HOSTS_LOCAIS)
    for uf in estados.disponiveis():
        hosts |= set(estados.carregar(uf).HOSTS_PREENCHIMENTO)
    return hosts


def decidir(evento: dict, estado: dict) -> str | None:
    """PreToolUse: devolve o motivo do bloqueio, ou None para deixar passar."""
    nome = evento.get("tool_name", "")
    if not nome.startswith(PREFIXO):
        return None
    ferramenta = nome[len(PREFIXO):]
    entrada = evento.get("tool_input") or {}
    elementos = estado.get("elementos", {})

    if ferramenta in FERRAMENTAS_LEITURA:
        return None

    if ferramenta in FERRAMENTAS_JS:
        return ("Rodar JavaScript na página está bloqueado no Processa Já: daria para clicar em botões "
                "sem passar pela trava. Use snapshot, clique e digitação normais.")

    if ferramenta == "browser_handle_dialog":
        dialogo = estado.get("dialogo") or ""
        termo = _proibido(dialogo)
        if entrada.get("accept") and termo:
            return (f"Este aviso confirma uma ação que só o usuário faz ({termo!r}). Cancele o aviso e peça "
                    "ao usuário para conferir e clicar.")
        return None

    host = _host(estado.get("url"))
    fora_do_eproc = host not in hosts_de_preenchimento() and host != "arquivo-local"

    if ferramenta in FERRAMENTAS_CLIQUE:
        if fora_do_eproc:
            return (f"Bloqueado: a página atual ({host or 'desconhecida'}) não é o eproc. O login "
                    "(usuário, senha, código ou certificado) é sempre feito pelo usuário. Espere ele avisar que terminou.")
        # Playwright MCP novo usa "target"; o antigo, "ref". Um seletor CSS no lugar do ref não está
        # no snapshot e, por isso, é bloqueado.
        refs = [entrada.get(k) for k in ("target", "ref", "startTarget", "endTarget", "startRef", "endRef")
                if entrada.get(k)]
        descricoes = [entrada.get(k) or "" for k in ("element", "startElement", "endElement")]
        for ref in refs:
            if ref not in elementos:
                return ("Não sei que elemento é este (ref fora do último snapshot). Tire um snapshot e "
                        "tente de novo.")
        for texto in [elementos[r] for r in refs] + descricoes:
            termo = _proibido(texto)
            if termo:
                return (f"Bloqueado: '{texto}' é um botão que só o usuário clica ({termo!r}). Pare na tela "
                        "de revisão, tire o print e peça para o usuário conferir e clicar.")
        return None

    if ferramenta in FERRAMENTAS_PREENCHIMENTO:
        if fora_do_eproc:
            return (f"Bloqueado: a página atual ({host or 'desconhecida'}) não é o eproc. O login "
                    "(usuário, senha, código ou certificado) é sempre feito pelo usuário. Espere ele avisar que terminou.")
        if ferramenta == "browser_press_key":
            if normalizar(entrada.get("key")) in {"enter", "return", "numpadenter"}:
                return "Bloqueado: Enter pode enviar o formulário. Clique no botão certo (ex.: 'Próxima')."
            return None
        if entrada.get("submit"):
            return "Bloqueado: digitar com submit=true pode enviar o formulário. Digite sem enviar."
        campos = entrada.get("fields") if ferramenta == "browser_fill_form" else [entrada]
        for campo in campos or []:
            ref = campo.get("target") or campo.get("ref")
            textos = [campo.get("element") or "", campo.get("name") or "", elementos.get(ref, "")]
            for texto in textos:
                termo = _sensivel(texto)
                if termo:
                    return (f"Bloqueado: '{texto}' parece campo de senha ou código ({termo!r}). Isso o usuário "
                            "digita sozinho.")
        return None

    # Ferramenta nova ou desconhecida do Playwright: na dúvida, bloqueia.
    return (f"A ferramenta {ferramenta} não está na lista conferida pela trava do Processa Já. "
            "Use snapshot, clique, digitação e upload.")


def main(argv: list[str]) -> int:
    modo = argv[1] if len(argv) > 1 else "pre"
    try:
        evento = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    except ValueError:
        evento = {}
    if modo == "pos":
        try:
            gravar_estado(atualizar_estado(evento, ler_estado()))
        except Exception:  # noqa: BLE001 - nunca derrubar a sessão por causa do registro
            pass
        return 0
    try:
        motivo = decidir(evento, ler_estado())
    except Exception as erro:  # noqa: BLE001 - na dúvida, bloqueia
        motivo = f"A trava do navegador falhou ({erro}); por segurança, a ação foi bloqueada."
    if motivo:
        sys.stderr.buffer.write(motivo.encode("utf-8"))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
