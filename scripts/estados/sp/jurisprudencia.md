# Jurisprudência em São Paulo (TJSP)

Complemento da skill `pesquisa-jurisprudencia` para casos com `"uf": "SP"` na triagem. A fonte é a Consulta de Jurisprudência do TJSP (e-SAJ), lida pela biblioteca `juscraper`.

## Ferramentas (use a primeira que estiver disponível)

1. **MCP do projeto** `processa-ja-jurisprudencia`:
   - `buscar_jurisprudencia_tjsp(termos, origem, caso_id)`
   - `baixar_acordao_tjsp(cd_acordao, cd_foro, caso_id)`
2. **Linha de comando** (mesma coisa, funciona com qualquer agente):
   ```bash
   python scripts/jurisprudencia.py buscar "<termos>" --caso casos/<id>
   python scripts/jurisprudencia.py buscar "<termos>" --origem segundo_grau --caso casos/<id>
   python scripts/jurisprudencia.py baixar <cd_acordao> <cd_foro> --caso casos/<id>
   ```

## Origens

- `colegio_recursal` (padrão): Colégios Recursais, onde ficam as Turmas Recursais que julgam os recursos do JEC.
- `segundo_grau`: 2º grau do TJSP. Só use se as Turmas Recursais não trouxerem nada útil.

Os termos de busca têm no máximo 120 caracteres (limite do TJSP).

## Formato da decisão no `jurisprudencia.json`

O inteiro teor baixado fica em `casos/<id>/jurisprudencia/<cd_acordao>.pdf`.

```json
{
  "tribunal": "TJSP", "origem": "colegio_recursal",
  "processo": "<igual ao resultado>", "orgao_julgador": "<igual>", "relator": "<igual>",
  "data_julgamento": "<igual>", "cd_acordao": "<igual>", "cd_foro": "<igual>",
  "link": "<igual>", "consultado_em": "<igual>",
  "ementa_trecho": "<trecho COPIADO LITERALMENTE da ementa>",
  "pedidos_relacionados": ["danos_morais"],
  "por_que_se_aplica": "<uma frase simples>",
  "arquivo": "jurisprudencia/<cd_acordao>.pdf"
}
```

O schema completo é `scripts/estados/sp/jurisprudencia.schema.json`.

## Se a busca falhar

O site do TJSP pode estar fora do ar ou ter mudado (o TJSP está migrando do e-SAJ para o eproc). A consulta manual do TJSP (e-SAJ e eproc) está em https://www.tjsp.jus.br/Jurisprudencia, mas decisões achadas manualmente **não** entram no `jurisprudencia.json` (não passam pelo registro).
