"""Fase 5: confere o caso e monta a ficha do protocolo, com as regras do estado do caso.

Lê `triagem.uf` no caso.json e repassa todos os argumentos a `scripts/estados/<uf>/protocolo.py`.

Uso (os argumentos depois da pasta são os do estado; veja scripts/estados/<uf>/protocolo.md):
    python scripts/protocolo.py casos/<id> ...

Código de saída: o que o estado devolver (em SP: 0 = pronto; 2 = bloqueado; 3 = faltam respostas).
Caso sem estado, ou de estado sem protocolo pelo navegador: 2, com o JSON de "bloqueado". Quem lê
a saída entende 2 como "não abra o sistema do tribunal".
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import estados

# shortcut: as conferências que valem no país todo (teto do dia, petição aprovada sem alteração) moram em
# estados/sp/protocolo.py; subir para cá quando o segundo estado mostrar onde cortar.


def _bloqueado(motivo: str) -> int:
    print(json.dumps({"situacao": "bloqueado", "erros": [motivo]}, ensure_ascii=False, indent=2))
    return 2


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[1:] if argv is None else argv
    # A pasta do caso é o argumento que é uma pasta: os outros são opções do estado e suas respostas.
    pasta = next((Path(a) for a in argv if not a.startswith("-") and Path(a).is_dir()), None)
    if pasta is None:
        return _bloqueado("Informe a pasta do caso: python scripts/protocolo.py casos/<id> ...")
    try:
        caso = json.loads((pasta / "caso.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as erro:
        return _bloqueado(f"Não consegui ler {pasta / 'caso.json'}: {erro}")
    try:
        estado = estados.do_caso(caso, "protocolo")
    except estados.EstadoNaoAtendido as erro:
        return _bloqueado(str(erro))
    except ImportError as erro:
        if (erro.name or "").endswith(".protocolo"):  # o estado existe, mas não tem protocolo.py
            return _bloqueado("O protocolo pelo navegador não está disponível para o estado deste caso. "
                              "Leve a petição impressa e os documentos ao Juizado.")
        return _bloqueado(f"Não consegui carregar as regras de protocolo do estado deste caso ({erro}). "
                          "É problema de instalação: rode pip install -r requirements.txt e tente de novo.")
    return estado.main(argv)


if __name__ == "__main__":
    sys.exit(main())
