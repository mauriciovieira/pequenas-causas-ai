# Triagem em São Paulo (TJSP)

Complemento da skill `triagem-jec` para casos em que o script devolveu `"uf": "SP"`.

## Sistema: eproc ou e-SAJ

O arquivo `scripts/estados/sp/sistemas.json` diz qual sistema o JEC usa, com **fonte oficial e data de verificação**. Hoje o TJSP informa que o JEC já está no eproc. Se o script devolver um alerta de informação vencida, ou se o usuário disser que a comarca dele ainda usa o e-SAJ, oriente a conferir em https://www.tjsp.jus.br/PeticionamentoEletronico e, se confirmado, registre a comarca em `excecoes_esaj`.

Comarca no e-SAJ: as fases 1 a 4 funcionam normalmente; o protocolo é manual, com o PDF gerado (a fase 5 não automatiza o e-SAJ).
