"""Gera o site (docs/) e o PDF do portfólio a partir de conteudo/ e modelo/.

Uso (na pasta do portfólio):
    python ferramentas/construir.py            # site + PDF
    python ferramentas/construir.py --sem-pdf  # só o site

O que faz:
  1. Lê conteudo/empresa.yaml e conteudo/sistemas/<id>.yaml.
  2. Converte as telas de assets/img/telas/ em WebP redimensionado (docs/img/).
  3. Monta docs/index.html e docs/estilo.css.
  4. Procura termos proibidos no site gerado e no conteúdo; aborta se achar.
  5. Gera o PDF A4 com o Chromium do Playwright (CSS @media print).

Termos proibidos: os genéricos estão abaixo; os que identificam o cliente ficam em
ferramentas/termos_proibidos.local.txt, que NÃO vai para o git (senão o próprio
arquivo revelaria o cliente).
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
import unicodedata
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
CONTEUDO = RAIZ / "conteudo"
MODELO = RAIZ / "modelo"
TELAS = RAIZ / "assets" / "img" / "telas"
MARCA = RAIZ / "assets" / "img" / "marca"
SAIDA = RAIZ / "docs"
EMPRESA = yaml.safe_load((CONTEUDO / "empresa.yaml").read_text(encoding="utf-8"))
PDF_NOME = EMPRESA.get("pdf_nome", "portfolio.pdf")

LARGURA_COMPUTADOR = 1800
LARGURA_CELULAR = 600
QUALIDADE_WEBP = 80

TERMOS_GENERICOS = [
    r"\.gov\.br",
    r"\b(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b",  # IP de rede interna
    r"senha\s*[:=]",
    r"password\s*[:=]",
    r"BEGIN [A-Z ]*PRIVATE KEY",
]


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn").lower()


def termos_proibidos() -> list[re.Pattern]:
    padroes = [re.compile(t, re.I) for t in TERMOS_GENERICOS]
    local = Path(__file__).with_name("termos_proibidos.local.txt")
    if local.exists():
        for linha in local.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if linha and not linha.startswith("#"):
                padroes.append(re.compile(re.escape(sem_acento(linha)), re.I))
    else:
        print(f"AVISO: {local.name} não encontrado; só os termos genéricos serão verificados.")
    return padroes


def ignorado_pelo_git(rel: Path) -> bool:
    """Arquivos privados (listados no .gitignore) não vão para o repositório, então ficam fora da busca."""
    import fnmatch
    gi = RAIZ / ".gitignore"
    regras = [l.strip().rstrip("/") for l in gi.read_text(encoding="utf-8").splitlines()
              if l.strip() and not l.startswith("#")] if gi.exists() else []
    return any(fnmatch.fnmatch(parte, r) for r in regras for parte in rel.parts)


def verificar(pastas: list[Path]) -> None:
    padroes = termos_proibidos()
    achados = []
    textos = {".html", ".css", ".yaml", ".yml", ".md", ".txt", ".js", ".py", ".json", ".svg"}
    for pasta in pastas:
        for arq in pasta.rglob("*"):
            rel = arq.relative_to(RAIZ)
            if not arq.is_file() or ".git" in rel.parts or ignorado_pelo_git(rel):
                continue
            nome = sem_acento(str(rel))
            achados += [f"nome de arquivo: {rel}" for p in padroes if p.search(nome)]
            if arq.suffix.lower() in textos:
                alvo = sem_acento(arq.read_text(encoding="utf-8", errors="ignore"))
                achados += [f"{rel}: '{m.group(0)}'" for p in padroes for m in p.finditer(alvo)]
    if achados:
        print("TERMOS PROIBIDOS ENCONTRADOS — nada foi publicado:")
        for a in achados:
            print("  -", a)
        sys.exit(1)
    print("Busca por termos proibidos: limpa.")


def preparar_imagem(pasta: str, tela: dict) -> dict:
    origem = TELAS / pasta / f"{tela['arquivo']}.png"
    if not origem.exists():
        sys.exit(f"Tela não encontrada: {origem}")
    celular = tela.get("tipo") == "celular"
    destino = SAIDA / "img" / pasta / f"{tela['arquivo']}.webp"
    destino.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(origem) as im:
        im = im.convert("RGB")
        if tela.get("recorte"):
            im = im.crop(tuple(tela["recorte"]))
        largura = LARGURA_CELULAR if celular else LARGURA_COMPUTADOR
        if im.width > largura:
            im = im.resize((largura, round(im.height * largura / im.width)), Image.LANCZOS)
        im.save(destino, "WEBP", quality=QUALIDADE_WEBP, method=6)
        w, h = im.size
    return {
        "src": f"img/{pasta}/{destino.name}",
        "largura": w,
        "altura": h,
        "legenda": tela.get("legenda", ""),
        "celular": celular,
    }


def imagem(info: dict, eager: bool = False) -> Markup:
    carga = "eager" if eager else "lazy"
    return Markup(
        f'<img src="{info["src"]}" width="{info["largura"]}" height="{info["altura"]}" '
        f'alt="{escape(info["legenda"])}" loading="{carga}" decoding="async">'
    )


def tela(info: dict) -> Markup:
    if info["celular"]:
        moldura = f'<div class="moldura moldura-celular">{imagem(info)}</div>'
    else:
        moldura = (
            '<div class="moldura"><div class="moldura-barra" aria-hidden="true"><i></i><i></i><i></i></div>'
            f"{imagem(info)}</div>"
        )
    return Markup(
        f'<figure class="tela"><a class="tela-link" href="{info["src"]}" data-legenda="{escape(info["legenda"])}">'
        f"{moldura}</a><figcaption>{escape(info['legenda'])}</figcaption></figure>"
    )


def checar_marcadores() -> None:
    """Aborta se sobrou algum marcador {{...}} do modelo nos textos."""
    sobras = [f"{a.relative_to(RAIZ)}: {m}" for a in sorted(CONTEUDO.rglob("*.yaml"))
              for m in re.findall(r"\{\{[^}]*\}\}", a.read_text(encoding="utf-8"))]
    if sobras:
        print("Textos ainda com marcadores do modelo — preencha antes de gerar:")
        for item in sobras[:20]:
            print("  -", item)
        sys.exit(1)


def carregar() -> tuple[dict, list[dict]]:
    checar_marcadores()
    empresa = yaml.safe_load((CONTEUDO / "empresa.yaml").read_text(encoding="utf-8"))
    sistemas = []
    for sid in empresa["sistemas"]:
        s = yaml.safe_load((CONTEUDO / "sistemas" / f"{sid}.yaml").read_text(encoding="utf-8"))
        pasta = s.get("pasta_telas", sid)
        s.setdefault("passos", [])
        for p in s["passos"]:
            p["telas"] = [dict(preparar_imagem(pasta, t), tipo=t.get("tipo")) for t in p.get("telas") or []]
        if s.get("gestao"):
            s["gestao"]["telas"] = [preparar_imagem(pasta, t) for t in s["gestao"].get("telas") or []]
        s["capa_img"] = preparar_imagem(pasta, {"arquivo": s["capa"], "legenda": s["nome"]}) if s.get("capa") else None
        sistemas.append(s)
    return empresa, sistemas


def gerar_site() -> None:
    if SAIDA.exists():
        shutil.rmtree(SAIDA)
    SAIDA.mkdir()
    empresa, sistemas = carregar()
    if empresa.get("logo"):
        (SAIDA / "img" / "marca").mkdir(parents=True, exist_ok=True)
        shutil.copy2(MARCA / empresa["logo"], SAIDA / "img" / "marca" / empresa["logo"])
    env = Environment(loader=FileSystemLoader(MODELO), autoescape=select_autoescape(["html", "j2"]))
    env.globals.update(imagem=imagem, tela=tela)
    html = env.get_template("index.html.j2").render(empresa=empresa, sistemas=sistemas, pdf_nome=PDF_NOME)
    (SAIDA / "index.html").write_text(html, encoding="utf-8")
    shutil.copy2(MODELO / "estilo.css", SAIDA / "estilo.css")
    (SAIDA / ".nojekyll").write_text("", encoding="utf-8")
    total = sum(f.stat().st_size for f in SAIDA.rglob("*") if f.is_file())
    print(f"Site gerado em docs/ ({total / 1024 / 1024:.1f} MB).")


def gerar_pdf() -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        nav = p.chromium.launch()
        pagina = nav.new_page()
        pagina.goto((SAIDA / "index.html").as_uri(), wait_until="networkidle")
        # imagens com loading="lazy" só carregam quando visíveis: força o carregamento
        pagina.evaluate("document.querySelectorAll('img').forEach(i => i.loading = 'eager')")
        pagina.wait_for_function("[...document.images].filter(i => i.getAttribute('src')).every(i => i.complete && i.naturalWidth > 0)")
        pagina.emulate_media(media="print")
        pagina.pdf(
            path=str(SAIDA / PDF_NOME),
            format="A4",
            print_background=True,
            display_header_footer=True,
            header_template="<span></span>",
            footer_template=(
                '<div style="width:100%;font-size:8px;color:#7a8696;padding:0 13mm;'
                'display:flex;justify-content:space-between;font-family:Segoe UI,Arial,sans-serif">'
                f"<span>{EMPRESA['nome']} · {EMPRESA['contatos']['whatsapp_texto']}</span>"
                '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>'
            ),
            margin={"top": "14mm", "bottom": "16mm", "left": "13mm", "right": "13mm"},
        )
        nav.close()
    comprimir_pdf(SAIDA / PDF_NOME)
    tamanho = (SAIDA / PDF_NOME).stat().st_size / 1024 / 1024
    print(f"PDF gerado: docs/{PDF_NOME} ({tamanho:.1f} MB).")


def comprimir_pdf(caminho: Path) -> None:
    """Reduz as imagens do PDF (o Chromium as grava sem compressão: ~8 MB -> ~2 MB)."""
    try:
        import pymupdf
    except ImportError:
        print("AVISO: pymupdf não instalado; PDF sem compressão (pip install pymupdf).")
        return
    temporario = caminho.with_suffix(".tmp.pdf")
    with pymupdf.open(caminho) as doc:
        doc.rewrite_images(dpi_threshold=200, dpi_target=170, quality=80, lossy=True, lossless=True)
        doc.set_metadata({"title": f"{EMPRESA['nome']} — Portfólio", "author": EMPRESA["nome"]})
        doc.save(temporario, garbage=4, deflate=True)
    temporario.replace(caminho)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sem-pdf", action="store_true", help="não gera o PDF")
    args = ap.parse_args()
    gerar_site()
    verificar([RAIZ])
    if not args.sem_pdf:
        gerar_pdf()


if __name__ == "__main__":
    main()
