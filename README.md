# Portfólio — UP_tecnologias em Saúde

Site e PDF de apresentação dos sistemas da UP_tecnologias em Saúde.

- Site: publicado pelo GitHub Pages a partir da pasta `docs/`.
- PDF: `docs/portfolio-up-tecnologias.pdf`, gerado do mesmo conteúdo.

Todas as telas vêm de um ambiente de demonstração, com dados fictícios.

## Como atualizar

1. Edite os textos em `conteudo/` (`empresa.yaml` e `sistemas/<sistema>.yaml`).
2. Rode, nesta pasta:

   ```bash
   pip install pyyaml jinja2 pillow playwright pymupdf
   python -m playwright install chromium
   python ferramentas/construir.py
   ```

3. Confira `docs/index.html` no navegador e o PDF, e então faça o commit.

O gerador procura termos proibidos e para sem gerar nada se encontrar algum.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `conteudo/` | Textos, contatos e a lista de telas de cada sistema |
| `modelo/` | Modelo HTML e CSS (as cores da marca ficam nas variáveis `--marca-*`) |
| `ferramentas/construir.py` | Gera o site, as imagens otimizadas e o PDF |
| `assets/img/marca/` | Logo da empresa (preencha `logo` em `conteudo/empresa.yaml`) |
| `docs/` | Saída gerada, publicada pelo GitHub Pages (não edite à mão) |

## Incluir outro sistema

1. Coloque as telas em `assets/img/telas/<sistema>/`.
2. Crie `conteudo/sistemas/<sistema>.yaml`, seguindo `ambulancias.yaml`.
3. Acrescente o id em `sistemas:` no `conteudo/empresa.yaml` e rode o gerador.
