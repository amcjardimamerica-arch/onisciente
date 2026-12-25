import csv,gzip,io,urllib.request,re,collections
b=urllib.request.urlopen(urllib.request.Request("https://www1.siop.planejamento.gov.br/downloads/rdf/loa2026.csv.gz",headers={"User-Agent":"Mozilla/5.0 (Onisciente)"}),timeout=200).read()
C=collections.Counter()
for l in csv.DictReader(io.StringIO(gzip.decompress(b).decode())):
    if l["resultado_primario_codigo"]=="6": C[l["subtitulo_descricao"]]+=float(l["valor_empenhado"] or 0)
print("QTD",len(C)); 
for k,v in C.items():
    if re.search(r"goi|\bGO\b|/GO|centro-oeste|entorno|an[aá]polis|aparecida",k,re.I): print("L",k,round(v))
print([ (k,round(v)) for k,v in C.most_common(400)][::9])
