"""Sondagem de arquivos que só se leem abrindo: a lista de dentro de um zip e o cabeçalho de cada planilha.

    python -m onisciente.sondagem_arquivos

Roda no GitHub (a rede do ambiente de trabalho não alcança essas fontes). Para cada página da lista ``ALVOS``, lê a
página, acha os links que casam com o padrão, baixa cada arquivo até ``TETO`` bytes e guarda em
``relatorios/onisciente/sondagem/arquivos.json``: o código de resposta, o tamanho, o sha256, os nomes de dentro do zip,
o cabeçalho e as linhas de Goiânia (código IBGE 5208707 ou o nome) de cada CSV ou planilha. Só lê; não mexe no banco.
Serve para ajustar o coletor ao formato real sem adivinhar (24/12/2026: SINISA de resíduos, matriz de critérios do
PNTP e a página de acesso automatizado do TCM-GO, achados pela tarefa dos portais).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from datetime import datetime, timezone
from html import unescape
from urllib.parse import urljoin

from . import RAIZ
from .coletores.base import ler

SAIDA = RAIZ / "relatorios" / "onisciente" / "sondagem" / "arquivos.json"
TETO = 80_000_000
GOIANIA = re.compile(r"5208707|520870\b|GOI[AÂ]NIA", re.IGNORECASE)

ALVOS = [
    {"id": "sinisa_residuos_2024",
     "pagina": "https://www.gov.br/cidades/pt-br/acesso-a-informacao/acoes-e-programas/saneamento/sinisa/"
               "resultados-sinisa/resultados-sinisa-2025",
     "links": r"(?i)res[ií]duos.*\.(zip|xlsx|csv)(\?|$)"},
    {"id": "atricon_criterios_2026",
     "pagina": "https://radardatransparencia.atricon.org.br/",
     "links": r"(?i)criterios?_pntp_2026\.(zip|xlsx)|matriz.*2026.*\.(zip|xlsx)"},
    {"id": "tcmgo_api", "pagina": "https://acessoainformacao.tcmgo.tc.br/", "links": r"(?i)api|automatizad", "texto": True},
]


def _links(base: str, html: str, padrao: str) -> list[str]:
    achados = []
    for href in re.findall(r'href\s*=\s*["\']([^"\']+)["\']', html, flags=re.IGNORECASE):
        url = urljoin(base, unescape(href))
        if re.search(padrao, url) and url not in achados:
            achados.append(url)
    return achados[:12]


def _tabela(nome: str, dados: bytes) -> dict:
    """Cabeçalho e linhas de Goiânia de um CSV ou de cada aba de uma planilha."""
    if nome.lower().endswith(".xlsx"):
        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(dados), read_only=True, data_only=True)
        except Exception as e:  # noqa: BLE001
            return {"erro": f"{type(e).__name__}: {e}"}
        abas = {}
        for ws in wb.worksheets[:12]:
            linhas = []
            goiania = []
            for i, linha in enumerate(ws.iter_rows(values_only=True)):
                celulas = ["" if c is None else str(c) for c in linha]
                if i < 8:
                    linhas.append(celulas[:60])
                if any(GOIANIA.search(c) for c in celulas[:12]):
                    goiania.append(celulas[:80])
                if len(goiania) >= 3 or i > 20000:
                    break
            abas[ws.title] = {"primeiras_linhas": linhas, "goiania": goiania}
        return {"abas": abas}
    texto = None
    for cod in ("utf-8-sig", "latin-1"):
        try:
            texto = dados.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    if texto is None:
        return {"erro": "sem codificação legível"}
    amostra = texto[:4000]
    sep = ";" if amostra.count(";") > amostra.count(",") else ","
    leitor = csv.reader(io.StringIO(texto), delimiter=sep)
    primeiras, goiania = [], []
    for i, linha in enumerate(leitor):
        if i < 6:
            primeiras.append(linha[:60])
        if any(GOIANIA.search(c) for c in linha[:12]):
            goiania.append(linha[:80])
        if len(goiania) >= 3:
            break
    return {"separador": sep, "primeiras_linhas": primeiras, "goiania": goiania}


def _arquivo(url: str) -> dict:
    leitura = ler(url, tempo=300, fonte="sondagem_arquivos")
    corpo = leitura.conteudo or b""
    out = {"url": url, "ok": leitura.ok, "http": leitura.http, "erro": leitura.erro or "", "bytes": len(corpo),
           "sha256": hashlib.sha256(corpo).hexdigest() if corpo else None}
    if not leitura.ok or not corpo:
        return out
    if corpo[:2] == b"PK":
        try:
            z = zipfile.ZipFile(io.BytesIO(corpo))
        except zipfile.BadZipFile as e:
            out["erro"] = f"zip quebrado: {e}"
            return out
        if any(n.endswith("xl/workbook.xml") for n in z.namelist()):
            out["tabelas"] = {url.rsplit("/", 1)[-1]: _tabela("a.xlsx", corpo)}
            return out
        out["membros"] = [{"nome": i.filename, "bytes": i.file_size} for i in z.infolist()][:200]
        tabelas = {}
        for i in z.infolist():
            if i.filename.lower().endswith((".csv", ".xlsx", ".txt")) and i.file_size < 60_000_000 and len(tabelas) < 12:
                tabelas[i.filename] = _tabela(i.filename, z.read(i.filename))
        out["tabelas"] = tabelas
    elif url.lower().endswith((".csv", ".xlsx")):
        out["tabelas"] = {url.rsplit("/", 1)[-1]: _tabela(url, corpo)}
    return out


def _texto(html: str) -> str:
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", unescape(t)).strip()


def sondar(alvos: list[dict] | None = None) -> list[dict]:
    saida = []
    for alvo in alvos or ALVOS:
        pagina = ler(alvo["pagina"], tempo=120, fonte="sondagem_arquivos")
        html = (pagina.conteudo or b"").decode("utf-8", "replace")
        item = {"id": alvo["id"], "pagina": alvo["pagina"], "ok": pagina.ok, "http": pagina.http,
                "erro": pagina.erro or "", "lida_em": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        links = _links(alvo["pagina"], html, alvo["links"]) if pagina.ok else []
        item["links"] = links
        if alvo.get("texto"):
            item["texto"] = _texto(html)[:6000]
            item["paginas_ligadas"] = []
            for url in links[:4]:
                sub = ler(url, tempo=120, fonte="sondagem_arquivos")
                item["paginas_ligadas"].append({"url": url, "ok": sub.ok, "http": sub.http,
                                                "texto": _texto((sub.conteudo or b"").decode("utf-8", "replace"))[:8000]})
        else:
            item["arquivos"] = [_arquivo(u) for u in links[:4]]
        saida.append(item)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return saida


if __name__ == "__main__":
    for r in sondar():
        print(r["id"], r["http"], len(r.get("links", [])), "link(s)")
    sys.exit(0)
