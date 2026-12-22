"""Motor dos indicadores de resultado dos planos municipais (requisito 106): o que cada pasta entrega à população.

A qualidade do plano de cada pasta (``rio/secretarias.py``, ``qualidade_do_plano``) mede o orçamento do plano
(aderência e execução) e o indicador de resultado lido da fonte nacional. O IDEB da Educação entrou pela planilha do
INEP lida no Chrome da titular (06/12/2026). Este motor lê os outros, nas fontes públicas oficiais, conforme o
``[[qualidade.coleta]]`` de cada ``dominios/*.toml``:

* Educação: matrículas em creche da rede municipal, nos microdados do Censo Escolar (INEP), escola a escola;
* Saúde: cobertura da atenção primária (e-Gestor AB / relatórios públicos da APS, Ministério da Saúde);
* Assistência Social: famílias em acompanhamento pelo PAIF, no Registro Mensal de Atendimentos (RMA) do SUAS,
  CRAS a CRAS e mês a mês;
* Comurg (limpeza urbana): o indicador de despesa do manejo de resíduos por habitante no SINISA (antigo SNIS).

O motor não sabe o nome de nenhuma fonte: o endereço, o arquivo de dentro do zip, as colunas e o filtro ficam no
toml, e se ajustam lá, sem mudar código, quando a sondagem (``onisciente/sondagem.py``, fonte ``h_qualidade``)
mostrar o formato real. Cada linha do Município entra como a fonte publicou (texto, sem conversão) em
``indicadores_linhas``; a soma, o filtro e o último período do ano são a leitura do sistema, feita depois
(``rio/secretarias.py``). Cada arquivo tentado fica em ``indicadores_arquivos`` (endereço, tamanho, sha256,
o formato achado e, se não deu, por quê). Uma fonte que recusa o robô fica anotada, e o mesmo formato de linha
pode chegar por uma captura do Chrome da titular (``captura`` no toml, um JSON em ``dados/onisciente/capturas``).

Escopo (decisão do usuário, 28/11/2026, R-01): só períodos de 2024 em diante entram.
"""

from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
import zipfile
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

MOTOR = "indicadores"
TEMPO = 25                    # minutos por rodada: o zip do Censo Escolar tem dezenas de MB
TEMPO_LEITURA = 300           # segundos por arquivo

ESQUEMA = """
CREATE TABLE IF NOT EXISTS indicadores_linhas (indicador TEXT, ano INTEGER, periodo TEXT, chave TEXT, coluna TEXT,
    valor TEXT, lida_em TEXT, origem TEXT, PRIMARY KEY (indicador, periodo, chave, coluna, lida_em));
CREATE TABLE IF NOT EXISTS indicadores_arquivos (indicador TEXT, ano INTEGER, url TEXT, ok INTEGER, http INTEGER,
    bytes INTEGER, sha256 TEXT, formato TEXT, linhas INTEGER, nota TEXT, lida_em TEXT,
    PRIMARY KEY (indicador, ano, url));
"""
TABELAS_DO_MOTOR = [("coletas", f"motor = '{MOTOR}' AND ok = 0")]


# --- Cabeçalhos e valores ------------------------------------------------------------------------

def _sem_acento(t) -> str:
    return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().strip()


def casa(padrao: str, cabecalho: str) -> bool:
    """O cabeçalho casa com o padrão do toml (expressão regular inteira, sem caixa e sem acento)."""
    return bool(re.fullmatch(_sem_acento(padrao), _sem_acento(cabecalho), flags=re.IGNORECASE))


def coluna(cabecalhos: list[str], padrao: str | None) -> str | None:
    if not padrao:
        return None
    return next((c for c in cabecalhos if casa(padrao, c)), None)


def periodo_de(texto, ano_padrao: int | None = None) -> str | None:
    """O período como o sistema o guarda: AAAA ou AAAA-MM, lido de AAAAMM, MM/AAAA, AAAA-MM(-DD) ou AAAA."""
    t = str(texto or "").strip()
    m = re.fullmatch(r"(\d{4})(\d{2})", t) or re.match(r"(\d{4})[-/.](\d{1,2})(?:\D|$)", t)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    m = re.match(r"(\d{1,2})[-/.](\d{4})$", t) or re.match(r"\d{1,2}[-/.](\d{1,2})[-/.](\d{4})", t)
    if m:
        mes, ano = (m.group(1), m.group(2))
        if 1 <= int(mes) <= 12:
            return f"{ano}-{int(mes):02d}"
    m = re.fullmatch(r"(\d{4})(?:\.0)?", t)
    if m:
        return m.group(1)
    return str(ano_padrao) if ano_padrao else None


def numero(texto) -> float | None:
    """O número de um texto publicado: 1.234 e 1.234,5 (brasileiro), 1234.5, 71,5% e '-' (sem valor)."""
    t = str(texto if texto is not None else "").strip().replace("%", "").replace("R$", "").replace("\xa0", "")
    t = t.replace(" ", "")
    if not t or t in ("-", "...", "..", "X", "x"):
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def do_municipio(celula, ibge: int) -> bool:
    """O código do Município na célula, com 7 dígitos (IBGE) ou 6 (sem o verificador, como o SUAS e o SUS usam);
    a planilha às vezes o traz como número (5208707.0)."""
    t = re.sub(r"\.0+$", "", str(celula if celula is not None else "").strip())
    return re.sub(r"\D", "", t) in (str(ibge), str(ibge)[:6])


# --- As tabelas: CSV, planilha, JSON, dentro ou fora de um zip -------------------------------------

def _texto_de(cabeca: bytes) -> str:
    for cod in ("utf-8-sig", "latin-1"):
        try:
            return cabeca.decode(cod)
        except UnicodeDecodeError:
            continue
    return cabeca.decode("latin-1")


def _codificacao(cabeca: bytes) -> str:
    corte = cabeca[: cabeca.rfind(b"\n") + 1] or cabeca
    try:
        corte.decode("utf-8")
        return "utf-8-sig"
    except UnicodeDecodeError:
        return "latin-1"


def _separador(primeira: str) -> str:
    return max((";", ",", "\t", "|"), key=primeira.count)


def _linhas_csv(fluxo_binario, spec: dict, ibge: int) -> tuple[list[str], list[dict]]:
    cabeca = fluxo_binario.peek(65536)[:65536] if hasattr(fluxo_binario, "peek") else b""
    cod = _codificacao(cabeca) if cabeca else "utf-8-sig"
    texto = io.TextIOWrapper(fluxo_binario, encoding=cod, errors="replace", newline="")
    primeira = texto.readline()
    sep = _separador(primeira)
    cab = next(csv.reader([primeira], delimiter=sep))
    cab = [c.strip() for c in cab]
    col_mun = coluna(cab, spec.get("municipio"))
    if col_mun is None:
        return cab, []
    i = cab.index(col_mun)
    saida = []
    for linha in csv.reader(texto, delimiter=sep):
        if len(linha) > i and do_municipio(linha[i], ibge):
            saida.append(dict(zip(cab, linha)))
    return cab, saida


def _linhas_xlsx(conteudo: bytes, spec: dict, ibge: int) -> tuple[list[str], list[dict]]:
    from openpyxl import load_workbook
    livro = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    abas = [a for a in livro.worksheets if not spec.get("aba") or casa(spec["aba"], a.title)] or livro.worksheets
    for aba in abas:
        cab: list[str] = []
        saida: list[dict] = []
        col_mun = None
        for n, linha in enumerate(aba.iter_rows(values_only=True)):
            celulas = ["" if c is None else str(c).strip() for c in linha]
            if col_mun is None:
                if n > 30:
                    break
                achada = coluna(celulas, spec.get("municipio"))
                if achada is not None:
                    cab, col_mun = celulas, achada
                continue
            i = cab.index(col_mun)
            if len(celulas) > i and do_municipio(celulas[i], ibge):
                saida.append(dict(zip(cab, celulas)))
        if col_mun is not None:
            return cab, saida
    return [], []


def _registros_json(dados) -> list[dict]:
    """A primeira lista de registros (dicionários) de uma resposta JSON: a raiz, ``response.docs`` (Solr) ou
    qualquer lista dentro de ``data``, ``dados``, ``resultado``, ``items``, ``content`` ou ``registros``."""
    fila = [dados]
    while fila:
        x = fila.pop(0)
        if isinstance(x, list) and x and all(isinstance(i, dict) for i in x):
            return x
        if isinstance(x, dict):
            fila.extend(x.values())
    return []


def _linhas_json(conteudo: bytes, spec: dict, ibge: int) -> tuple[list[str], list[dict]]:
    registros = _registros_json(json.loads(_texto_de(conteudo)))
    if not registros:
        return [], []
    cab = list(dict.fromkeys(k for r in registros for k in r))
    col_mun = coluna(cab, spec.get("municipio"))
    if col_mun is None:
        return cab, []
    return cab, [{k: "" if v is None else str(v) for k, v in r.items()} for r in registros
                 if do_municipio(r.get(col_mun), ibge)]


def formato(conteudo: bytes) -> str:
    cabeca = conteudo[:512].lstrip()
    if conteudo[:4] == b"PK\x03\x04":
        try:
            nomes = zipfile.ZipFile(io.BytesIO(conteudo)).namelist()
        except zipfile.BadZipFile:
            return "zip quebrado"
        return "xlsx" if "xl/workbook.xml" in nomes else "zip"
    if cabeca[:1] in (b"{", b"["):
        return "json"
    baixo = cabeca.lower()
    if baixo.startswith((b"<!doctype html", b"<html")) or b"<html" in baixo[:200]:
        return "html"
    if conteudo[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "xls"
    return "csv"


def ler_tabela(conteudo: bytes, spec: dict, ibge: int) -> tuple[str, list[str], list[dict], str]:
    """(formato, cabeçalho, linhas do Município, nota). Nunca levanta exceção: o que não deu fica na nota."""
    tipo = formato(conteudo)
    try:
        if tipo == "zip":
            z = zipfile.ZipFile(io.BytesIO(conteudo))
            nomes = [n for n in z.namelist() if not n.endswith("/")]
            padrao = spec.get("membro")
            escolhidos = [n for n in nomes if padrao and re.search(padrao, n, re.IGNORECASE)] or \
                [n for n in nomes if n.lower().endswith((".csv", ".xlsx", ".txt"))]
            if not escolhidos:
                return tipo, [], [], f"nenhum arquivo do zip casa com {padrao!r}: {nomes[:10]}"
            nome = escolhidos[0]
            if nome.lower().endswith(".xlsx"):
                cab, linhas = _linhas_xlsx(z.read(nome), spec, ibge)
            else:
                with z.open(nome) as f:
                    cab, linhas = _linhas_csv(io.BufferedReader(f, 1 << 20), spec, ibge)
            return f"zip ({nome})", cab, linhas, ""
        if tipo == "xlsx":
            cab, linhas = _linhas_xlsx(conteudo, spec, ibge)
            return tipo, cab, linhas, ""
        if tipo == "json":
            cab, linhas = _linhas_json(conteudo, spec, ibge)
            return tipo, cab, linhas, ""
        if tipo == "csv":
            cab, linhas = _linhas_csv(io.BufferedReader(io.BytesIO(conteudo)), spec, ibge)
            return tipo, cab, linhas, ""
        if tipo == "xls":
            return tipo, [], [], "planilha .xls antiga: sem leitor aqui (xlrd não é instalado); ler pelo Chrome da titular"
        return tipo, [], [], "a resposta é uma página, não a tabela"
    except Exception as e:  # noqa: BLE001 (formato inesperado vira nota, nunca derruba o motor)
        return tipo, [], [], f"formato inesperado: {type(e).__name__}: {e}"[:300]


def links_da_pagina(html: str, base: str, padrao: str) -> list[str]:
    """Os endereços dos arquivos que a página lista e que casam com o padrão do toml (na ordem da página)."""
    saida = []
    for href in re.findall(r"""href\s*=\s*["']([^"']+)["']""", html, flags=re.IGNORECASE):
        url = urljoin(base, unescape(href))
        if re.search(padrao, url, re.IGNORECASE) and url not in saida:
            saida.append(url)
    return saida


# --- As linhas guardadas ---------------------------------------------------------------------------

def colunas_guardadas(spec: dict, cab: list[str]) -> list[str]:
    """As colunas que entram no banco: as do toml, o valor, o filtro, a chave e o período."""
    padroes = list(spec.get("colunas") or []) + [spec.get("valor"), spec.get("chave"), spec.get("periodo")]
    padroes += list((spec.get("filtro") or {}).keys())
    return [c for c in cab if any(p and casa(p, c) for p in padroes)]


def linhas_do_banco(spec: dict, cab: list[str], linhas: list[dict], ano_padrao: int | None, lida_em: str,
                    origem: str, piso: int) -> list[dict]:
    """Cada célula guardada vira uma linha de ``indicadores_linhas``, com o texto como a fonte publicou."""
    col_chave = coluna(cab, spec.get("chave"))
    # Sem a coluna da chave que o toml pede (o CRAS, a escola), cada linha da fonte fica com a sua chave: a do
    # Município sozinha juntaria os CRAS de um mês numa célula só, e a soma ficaria com o último deles.
    por_linha = bool(spec.get("chave")) and col_chave is None
    col_chave = col_chave or coluna(cab, spec.get("municipio"))
    col_per = coluna(cab, spec.get("periodo"))
    guardar = colunas_guardadas(spec, cab)
    saida = []
    for n, l in enumerate(linhas):
        per = periodo_de(l.get(col_per), ano_padrao) if col_per else (str(ano_padrao) if ano_padrao else None)
        if not per or int(per[:4]) < piso:
            continue
        chave = str(l.get(col_chave) or "").strip() if col_chave else ""
        chave = f"{chave} linha {n + 1}".strip() if por_linha else (chave or f"linha {n + 1}")
        for c in guardar:
            saida.append({"indicador": spec["id"], "ano": int(per[:4]), "periodo": per, "chave": chave,
                          "coluna": c, "valor": l.get(c), "lida_em": lida_em, "origem": origem})
    return saida


# --- O motor ----------------------------------------------------------------------------------------

def coletas_do_alvo(alvo) -> list[dict]:
    """As coletas de indicador de todos os domínios ativos do alvo (``[[qualidade.coleta]]``)."""
    saida = []
    for d in alvo.ativos():
        for c in d.qualidade.get("coleta") or []:
            if c.get("id"):
                saida.append({**c, "dominio": d.id})
    return saida


def enderecos(spec: dict, ibge: int, anos: list[int]) -> list[tuple[int | None, str]]:
    saida = []
    for modelo in spec.get("enderecos") or []:
        campos = {"ibge": ibge, "ibge6": str(ibge)[:6], "uf": str(ibge)[:2]}
        if "{ano}" in modelo:
            saida += [(a, modelo.format(ano=a, **campos)) for a in anos]
        else:
            saida.append((None, modelo.format(**campos)))
    return saida


def coletar(ctx, spec: dict, ibge: int) -> dict:
    """Lê os endereços (e as páginas que listam arquivos) de uma coleta e guarda as linhas do Município."""
    from .. import escopo
    piso = escopo.primeiro_exercicio()
    anos = list(range(piso, ctx.hoje.year + 1))
    hoje = ctx.hoje.isoformat()
    fila = enderecos(spec, ibge, anos)
    for pagina in spec.get("paginas") or []:
        lida = ctx.ler(MOTOR, spec["id"], pagina, tempo=90)
        achados = links_da_pagina(lida.texto, pagina, spec.get("links") or r"\.(csv|xlsx|zip)$") if lida.ok else []
        ctx.banco.inserir("indicadores_arquivos", {
            "indicador": spec["id"], "ano": 0, "url": pagina, "ok": int(bool(achados)), "http": lida.http,
            "bytes": len(lida.conteudo), "sha256": lida.original.sha256 if lida.original else None,
            "formato": "página", "linhas": len(achados), "lida_em": hoje,
            "nota": (f"{len(achados)} arquivos listados" if achados else
                     (lida.erro or "nenhum arquivo da página casa com o padrão do toml"))})
        for url in achados:
            m = re.search(r"(20\d{2})", url.rsplit("/", 1)[-1])
            ano = int(m.group(1)) if m else None
            if ano is None or ano >= piso:
                fila.append((ano, url))
    resumo = {"arquivos": 0, "linhas": 0, "falhas": 0}
    for ano, url in fila:
        lida = ctx.ler(MOTOR, spec["id"], url, tempo=TEMPO_LEITURA)
        registro = {"indicador": spec["id"], "ano": ano or 0, "url": url, "ok": 0, "http": lida.http,
                    "bytes": len(lida.conteudo), "sha256": lida.original.sha256 if lida.original else None,
                    "formato": None, "linhas": 0, "lida_em": hoje, "nota": lida.erro or None}
        if lida.ok:
            tipo, cab, linhas, nota = ler_tabela(lida.conteudo, spec, ibge)
            guardadas = linhas_do_banco(spec, cab, linhas, ano, hoje, url, piso)
            # Cada leitura é uma versão do período (a chave tem a data da leitura): o parecer de uma data usa a
            # última versão lida até ela, e a releitura do mesmo dia troca o período inteiro, sem sobrar a escola
            # ou o CRAS que a fonte tirou.
            for per in sorted({g["periodo"] for g in guardadas}):
                ctx.banco.con.execute("delete from indicadores_linhas where indicador = ? and periodo = ? "
                                      "and lida_em = ?", (spec["id"], per, hoje))
            for g in guardadas:
                ctx.banco.inserir("indicadores_linhas", g)
            if linhas and spec.get("chave") and coluna(cab, spec.get("chave")) is None and not nota:
                nota = f"nenhuma coluna casa com a chave do toml; cada linha ficou com a sua; cabeçalho: {cab[:40]}"
            registro.update(formato=tipo, linhas=len(linhas), ok=int(bool(linhas)),
                            nota=nota or (None if linhas else
                                          f"nenhuma linha do Município (código {ibge}); cabeçalho: {cab[:12]}"))
            resumo["arquivos"] += 1
            resumo["linhas"] += len(linhas)
        else:
            resumo["falhas"] += 1
        ctx.banco.inserir("indicadores_arquivos", registro)
    ctx.banco.con.commit()
    return resumo


def motor(ctx, alvo=None) -> dict:
    if alvo is None:
        from ..config import carregar_alvo
        alvo = carregar_alvo()
    return {c["id"]: coletar(ctx, c, alvo.ibge) for c in coletas_do_alvo(alvo)
            if c.get("enderecos") or c.get("paginas")}


# --- A captura do Chrome da titular ----------------------------------------------------------------

def linhas_da_captura(spec: dict, raiz: Path) -> list[dict]:
    """As linhas de uma captura feita no Chrome da titular (``captura`` no toml): um JSON com ``lida_em`` e
    ``linhas`` (cada uma com ``periodo``, ``chave`` e as colunas como a fonte publicou), no mesmo formato do banco."""
    padrao = spec.get("captura")
    if not padrao:
        return []
    saida = []
    for arq in sorted(raiz.glob(padrao)):
        dados = json.loads(arq.read_text(encoding="utf-8"))
        lida = str(dados.get("lida_em") or "")
        for n, l in enumerate(dados.get("linhas") or []):
            per = periodo_de(l.get("periodo"))
            if not per:
                continue
            for c, v in l.items():
                if c in ("periodo", "chave"):
                    continue
                saida.append({"indicador": spec["id"], "ano": int(per[:4]), "periodo": per,
                              "chave": str(l.get("chave") or f"linha {n + 1}"), "coluna": c, "valor": v,
                              "lida_em": lida, "origem": f"captura {arq.name}"})
    return saida

