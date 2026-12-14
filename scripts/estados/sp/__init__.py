"""São Paulo: Juizado Especial Cível do TJSP.

Aqui ficam só constantes. Tudo o que é específico de São Paulo mora nesta pasta.
"""

import re

NOME = "São Paulo"
TRIBUNAL = "TJSP"

# Onde o agente pode preencher. O login (sso.tjsp.jus.br, certificado) fica de fora: quem entra é o usuário.
HOSTS_PREENCHIMENTO = {"eproc1g.tjsp.jus.br"}

# Número de processo do TJSP no padrão do CNJ (8.26 = Justiça Estadual de São Paulo).
RE_PROCESSO = re.compile(r"^\d{7}-\d{2}\.\d{4}\.8\.26\.\d{4}$")
EXEMPLO_DE_PROCESSO = "0000000-00.0000.8.26.0000"

DEFENSORIA = "Defensoria Pública do Estado de São Paulo (https://www.defensoria.sp.def.br) ou um advogado"

# Frase que apresenta as decisões citadas na petição.
INTRODUCAO_DA_JURISPRUDENCIA = (
    "As Turmas Recursais do Tribunal de Justiça de São Paulo, que julgam os "
    "recursos dos Juizados Especiais, já decidiram casos semelhantes:"
)
