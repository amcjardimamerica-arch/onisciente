import csv, io, urllib.request, zipfile, collections, unicodedata
def n(t): return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper().strip()
def v(t):
    try: return float((t or "0").replace(".", "").replace(",", "."))
    except ValueError: return 0.0
csv.field_size_limit(10**9)
b = urllib.request.urlopen(urllib.request.Request("https://portaldatransparencia.gov.br/download-de-dados/emendas-parlamentares/UNICO", headers={"User-Agent": "Mozilla/5.0 (Onisciente; leitura de dados publicos)"}), timeout=240).read()
z = zipfile.ZipFile(io.BytesIO(b))
print("DATA", [(i.filename, i.date_time) for i in z.infolist()][:2])
r = csv.DictReader(io.TextIOWrapper(z.open("EmendasParlamentares_PorFavorecido.csv"), "cp1252"), delimiter=";")
C = collections.Counter; mes = C(); tf = C(); nm = C(); nj = C(); ano = C(); esp = []; todos = C(); dup = C()
for l in r:
    if l["UF Favorecido"].strip() != "GO": continue
    a = l["Ano/Mês"][:4]
    todos[(a, l["Tipo Favorecido"], "GYN" if n(l["Município Favorecido"]) == "GOIANIA" else n(l["Município Favorecido"])[:12] if not l["Município Favorecido"].strip() or "SEM" in n(l["Município Favorecido"]) else "resto")] += v(l["Valor Recebido"])
    if a != "2026" or n(l["Município Favorecido"]) != "GOIANIA": continue
    x = v(l["Valor Recebido"]); mes[l["Ano/Mês"]] += x; tf[l["Tipo Favorecido"]] += x; nj[l["Natureza Jurídica"]] += x; nm[(l["Favorecido"] if l["Tipo Favorecido"] == "Pessoa Jurídica" else "PF", l["Tipo de Emenda"][:40])] += x; ano[l["Código da Emenda"][:4]] += x
    dup[tuple(l.values())] += 1
for t, c in (("MES", mes), ("TIPOFAV", tf), ("NATUREZA", nj), ("ANOEMENDA", ano), ("NOMES", nm)): print(t, [(k, round(x)) for k, x in c.most_common(22)])
print("REPETIDAS", sum(k - 1 for k in dup.values()))
for k in sorted(todos):
    if k[0] >= "2024": print("T", k, round(todos[k]))
