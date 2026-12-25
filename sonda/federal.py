"""Sonda: SIOP (dados abertos da LOA) e o arquivo unico de emendas do Portal da Transparencia, recorte Goias."""
import csv, gzip, io, sys, urllib.request, zipfile, collections, re, unicodedata
UA = {"User-Agent": "Mozilla/5.0 (Onisciente; leitura de dados publicos)"}
def abrir(u, t=240): return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t)
def n(t): return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper().strip()
def v(t):
    t = (t or "").strip()
    try: return float(t.replace(".", "").replace(",", ".") if "," in t else t)
    except ValueError: return 0.0
csv.field_size_limit(10**9)
def siop(ano):
    try:
        b = abrir(f"https://www1.siop.planejamento.gov.br/downloads/rdf/loa{ano}.csv.gz").read()
        t = gzip.decompress(b).decode("utf-8", "replace") if b[:2] == b"\x1f\x8b" else b.decode("utf-8", "replace")
        sep = ";" if t[:2000].count(";") > t[:2000].count(",") else ","
        r = csv.DictReader(io.StringIO(t), delimiter=sep); ls = list(r)
        print("SIOP", ano, len(b), len(ls), r.fieldnames); print("  ex", ls[0])
        rp = [c for c in r.fieldnames if "result" in n(c).lower() or "RP" in c]
        print("  RP", {c: collections.Counter(l[c] for l in ls).most_common(12) for c in rp})
        g = [l for l in ls if any(re.search(r"GOIAS|- GO\b", n(x)) for x in l.values() if x)]
        print("  linhas com Goias", len(g)); print("  ex", g[:2])
    except Exception as e: print("SIOP", ano, "FALHOU", type(e).__name__, str(e)[:300])
for a in (2024, 2025, 2026): siop(a)
b = abrir("https://portaldatransparencia.gov.br/download-de-dados/emendas-parlamentares/UNICO").read()
z = zipfile.ZipFile(io.BytesIO(b)); print("PORTAL", len(b), [(i.filename, i.file_size) for i in z.infolist()])
nome = [i.filename for i in z.infolist() if i.filename.endswith("EmendasParlamentares.csv")][0]
r = csv.DictReader(io.TextIOWrapper(z.open(nome), "cp1252"), delimiter=";"); print(r.fieldnames)
ac = collections.defaultdict(lambda: [0, 0.0, 0.0, 0.0, 0.0]); loc = collections.Counter(); ex = None
for l in r:
    ano = l["Ano da Emenda"]
    if ano not in ("2024", "2025", "2026"): continue
    uf = n(l["UF"]); mun = n(l["Município"]); loc[(ano, n(l["Localidade de aplicação do recurso"])[:40]) if False else (ano, uf)] += 1
    q = "GOIANIA" if mun == "GOIANIA" else ("OUTRO MUNICIPIO GO" if uf == "GOIAS" and mun not in ("", "MULTIPLO", "SEM INFORMACAO") else ("GOIAS ESTADO" if uf == "GOIAS" else ("nac" if uf in ("NACIONAL", "MULTIPLO", "", "SEM INFORMACAO") else "outra uf")))
    if q == "GOIAS ESTADO" and not ex: ex = dict(l); print("EX", ex)
    x = ac[(ano, l["Tipo de Emenda"], q)]; x[0] += 1; x[1] += v(l["Valor Empenhado"]); x[2] += v(l["Valor Liquidado"]); x[3] += v(l["Valor Pago"]); x[4] += v(l.get("Valor Restos A Pagar Pagos") or l.get("Valor Restos A Pagar Pagos ", ""))
for k in sorted(ac): print("EM", k, [ac[k][0]] + [round(y, 2) for y in ac[k][1:]])
print("UFS", [k for k in loc if k[0] == "2026"])
nome = [i.filename for i in z.infolist() if "PorFavorecido" in i.filename][0]
r = csv.DictReader(io.TextIOWrapper(z.open(nome), "cp1252"), delimiter=";"); print(r.fieldnames)
fa = collections.defaultdict(lambda: [0, 0.0]); e1 = None
for l in r:
    ufk = [c for c in r.fieldnames if "UF" in c][0]
    if l[ufk].strip().upper() not in ("GO", "GOIÁS"): continue
    if not e1 and "FUNDO" in l.get("Favorecido", "").upper(): e1 = l; print("EXF", l)
    am = l.get("Ano/Mês", "") or l.get("Ano/Mes", ""); mk = [c for c in r.fieldnames if "Munic" in c][0]
    x = fa[(am[:4], l.get("Tipo de Emenda", ""), "GOIANIA" if n(l[mk]) == "GOIANIA" else "resto GO")]; x[0] += 1; x[1] += v(l.get("Valor Recebido", ""))
for k in sorted(fa): 
    if k[0] >= "2024": print("FAV", k, fa[k][0], round(fa[k][1], 2))
