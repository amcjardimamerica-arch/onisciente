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
GOIANIA = re.compile(r"^(5208707|520870|GOI[AÂ]NIA)$", re.IGNORECASE)   # a célula inteira (não "Aparecida de Goiânia")

ALVOS = [
    {"id": "sinisa_residuos_2024",
     "pagina": "https://www.gov.br/cidades/pt-br/acesso-a-informacao/acoes-e-programas/saneamento/sinisa/"
               "resultados-sinisa/resultados-sinisa-2025",
     "links": r"(?i)res[ií]duos.*\.(zip|xlsx|csv)(\?|$)", "membros": r"(?i)indicadores|despesas"},
    # A matriz de critérios do PNTP 2026 (pntp.atricon.org.br/dados-abertos, lida em 24/12/2026).
    {"id": "atricon_criterios_2026", "arquivos": ["https://cdn.atricon.org.br/2026/08/criterios_pntp_2026.zip"],
     "completa": True},
    # A cartilha oficial: as páginas de detalhamento de cada critério (onde a fundamentação legal deve estar).
    {"id": "atricon_cartilha_2026", "pdf": "https://cdn.atricon.org.br/2026/08/Cartilha-PNTP-2026.pdf"},
    # A API do TCM-GO, com o cabeçalho que a página "Acesso Automatizado aos Dados Abertos (API)" manda usar
    # (acessoainformacao.tcmgo.tc.br/cidadao/outras_informacoes/acesso_automatizado, lida em 24/12/2026).
    {"id": "tcmgo_api_imputados", "json": "https://acessoainformacao.tcmgo.tc.br/api/imputados_recolhimento_tcm"
                                          "?acao=listar&limit=0,15&txtbusca=GOIANIA",
     "cabecalhos": {"X-NucleoGov-Services": "true"}},
]


def _links(base: str, html: str, padrao: str) -> list[str]:
    achados = []
    for href in re.findall(r'href\s*=\s*["\']([^"\']+)["\']', html, flags=re.IGNORECASE):
        url = urljoin(base, unescape(href))
        if re.search(padrao, url) and url not in achados:
            achados.append(url)
    return achados[:12]


def _tabela(nome: str, dados: bytes, completa: bool = False) -> dict:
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
                if i < 16 or (completa and i < 600):
                    linhas.append(celulas[:90] if not completa else celulas[:14])
                if any(GOIANIA.search(c.strip()) for c in celulas[:12]):
                    goiania.append(celulas[:200])
                if len(goiania) >= 2 or i > 20000:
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
        if any(GOIANIA.search(c.strip()) for c in linha[:12]):
            goiania.append(linha[:80])
        if len(goiania) >= 3:
            break
    return {"separador": sep, "primeiras_linhas": primeiras, "goiania": goiania}


def _arquivo(url: str, membros: str | None = None, completa: bool = False) -> dict:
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
            out["tabelas"] = {url.rsplit("/", 1)[-1]: _tabela("a.xlsx", corpo, completa)}
            return out
        out["membros"] = [{"nome": i.filename, "bytes": i.file_size} for i in z.infolist()][:200]
        tabelas = {}
        for i in z.infolist():
            if membros and not re.search(membros, i.filename):
                continue
            if i.filename.lower().endswith((".csv", ".xlsx", ".txt")) and i.file_size < 60_000_000 and len(tabelas) < 12:
                tabelas[i.filename] = _tabela(i.filename, z.read(i.filename), completa)
        out["tabelas"] = tabelas
    elif url.lower().endswith((".csv", ".xlsx")):
        out["tabelas"] = {url.rsplit("/", 1)[-1]: _tabela(url, corpo)}
    return out


def _fundamentacoes(texto: str) -> dict:
    """Para cada critério da cartilha, a fundamentação, a classificação e a quem se aplica, como a cartilha escreve.

    O detalhamento de cada critério começa pela linha "N.N Pergunta?" e segue com "➢ Fundamentação: ...",
    "➢ Classificação: ..." e "➢ Aplicável a: ...". O índice do começo da cartilha não tem essas marcas.
    """
    saida: dict = {}
    for m in re.finditer(r"Fundamenta[cç][aã]o\s*:\s*(.+?)\s*➢?\s*Classifica[cç][aã]o\s*:\s*(.+?)\s*➢?\s*"
                         r"Aplic[aá]ve(?:l|is) a\s*:\s*(.+?)\s*(?:➢|Ite)", texto, flags=re.S):
        antes = texto[max(0, m.start() - 1500): m.start()]
        ids = re.findall(r"(?m)^(\d{1,2}\.\d{1,2})\.?\s+\S", antes)
        if not ids:
            continue
        limpa = lambda t: re.sub(r"\s*\[p\d+\]\s*", " ", re.sub(r"\s+", " ", t)).strip()
        saida.setdefault(ids[-1], {"fundamentacao": limpa(m.group(1)), "classificacao": limpa(m.group(2)),
                                   "aplicavel_a": limpa(m.group(3))})
    return saida


def _texto(html: str) -> str:
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", unescape(t)).strip()


def sondar(alvos: list[dict] | None = None) -> list[dict]:
    saida = []
    for alvo in alvos or ALVOS:
        item = {"id": alvo["id"], "lida_em": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if alvo.get("json"):
            r = ler(alvo["json"], tempo=120, fonte="sondagem_arquivos", cabecalhos=alvo.get("cabecalhos"))
            item.update(url=alvo["json"], ok=r.ok, http=r.http, erro=r.erro or "",
                        corpo=(r.conteudo or b"")[:20000].decode("utf-8", "replace"))
        elif alvo.get("pdf"):
            r = ler(alvo["pdf"], tempo=300, fonte="sondagem_arquivos")
            item.update(url=alvo["pdf"], ok=r.ok, http=r.http, erro=r.erro or "", bytes=len(r.conteudo or b""))
            if r.ok and r.conteudo:
                from pypdf import PdfReader
                paginas = [(pg.extract_text() or "") for pg in PdfReader(io.BytesIO(r.conteudo)).pages]
                texto = "\n".join(f"[p{n + 1}] {t}" for n, t in enumerate(paginas))
                item["paginas"] = len(paginas)
                item["caracteres"] = len(texto)
                item["fundamentacao"] = _fundamentacoes(texto)
                corpo = texto[texto.find("[p53]"):] if "[p53]" in texto else texto
                item["sem_fundamentacao"] = {
                    i: [corpo[m.start(): m.start() + 1500] for m in re.finditer(rf"(?m)^{re.escape(i)}\.?\s", corpo)][:2]
                    for i in ("11.10", "15.2", "16.3", "18.2") if i not in item["fundamentacao"]}
        elif alvo.get("arquivos"):
            item["arquivos"] = [_arquivo(u, alvo.get("membros"), alvo.get("completa", False)) for u in alvo["arquivos"]]
        else:
            pagina = ler(alvo["pagina"], tempo=120, fonte="sondagem_arquivos")
            html = (pagina.conteudo or b"").decode("utf-8", "replace")
            item.update(pagina=alvo["pagina"], ok=pagina.ok, http=pagina.http, erro=pagina.erro or "")
            item["links"] = _links(alvo["pagina"], html, alvo["links"]) if pagina.ok else []
            item["arquivos"] = [_arquivo(u, alvo.get("membros")) for u in item["links"][:4]]
        saida.append(item)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return saida


if __name__ == "__main__":
    for r in sondar():
        print(r["id"], r.get("http"), len(r.get("arquivos", [])), "arquivo(s)")
    sys.exit(0)
