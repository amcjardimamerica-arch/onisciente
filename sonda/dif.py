import urllib.request,re,zipfile,io,csv,json,collections,concurrent.futures as cf
B="https://portaldatransparencia.gov.br/download-de-dados/"
def g(u,t=200): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}),timeout=t).read()
def linhas(b):
    z=zipfile.ZipFile(io.BytesIO(b)); yield from csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]),"latin-1",newline=""),delimiter=";")
def ano(a):
    n=0; F=collections.Counter(); out=[]
    for x in linhas(g(B+f"emendas-parlamentares-documentos/{a}")):
        n+=1; F[x["Fase da despesa"]]+=1
        if n==1 and a==2026: print("CAB",list(x))
        if x["Fase da despesa"]=="Empenho" and (x["Município Favorecido"]=="GOIANIA" or x["Código IBGE do município de aplicação do recurso"].startswith("520870")): out.append(x)
    print("ANO",a,n,dict(F),"goiania",len(out),"docs",len({x["Código Documento"] for x in out}),"emendas",len({x["Código da Emenda"] for x in out})); return a,out
def ckan(q):
    try:
        d=json.loads(g("https://dadosabertos.go.gov.br/api/3/action/package_search?rows=60&q="+q,60))["result"]
        for p in d["results"]:
            print("CKAN",q,"|",p["title"],"|",p["name"],"|",[(r["name"][:50],r["format"],r["url"][-90:]) for r in p["resources"]][-4:])
    except Exception as e: print("CKAN ERRO",q,e)
with cf.ThreadPoolExecutor(6) as ex:
    R=ex.map(ano,(2026,2025,2024)); C=list(ex.map(ckan,("emenda","despesa","empenho","pagamento")))
    R=dict(R)
json.dump(R,open("sonda/saida/docs.json","w"),ensure_ascii=False)
ap=[x for x in linhas(g(B+"apoiamento-emendas-parlamentares-documentos/2026")) if x["Município Favorecido"]=="GOIANIA"]
print("APOIO",len(ap)); json.dump(ap,open("sonda/saida/apoio.json","w"),ensure_ascii=False)
