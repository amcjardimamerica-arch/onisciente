import urllib.request,re,json,html,concurrent.futures as cf
H={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}
def g(u,t=90,n=None):
    r=urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=t); return r.read(n) if n else r.read()
B="https://dadosabertos.go.gov.br/dataset/20d96b5d-8a0c-417b-ad6a-04e7f15760c7/resource/"; I="8c128a7c-9215-42f4-aff6-b61c1d84b699"
def t(rot,f):
    try: print(rot,f())
    except Exception as e: print(rot,"ERRO",e)
def pag():
    p=g(B+I).decode("utf8","replace"); x=re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",p[p.find("Informações Adicionais") if "Informações Adicionais" in p else -6000:])))[:900]
    return sorted(set(re.findall(r'href="([^"]*(?:datastore|dump|api)[^"]*)"',p))), x
def wb():
    r=json.loads(g("https://web.archive.org/cdx/search/cdx?url=dadosabertos.go.gov.br/dataset/20d96b5d-8a0c-417b-ad6a-04e7f15760c7/*&output=json&from=2026&limit=400",80)); return len(r),[(x[1],x[2][-22:],x[4],x[6]) for x in r if "2026" in x[2]][:60]
with cf.ThreadPoolExecutor(4) as ex:
    for f in [ex.submit(t,"PAGREC",pag),ex.submit(t,"WAYB",wb),ex.submit(t,"DUMP",lambda:g(f"https://dadosabertos.go.gov.br/datastore/dump/{I}",60,900).decode("utf8","replace")),ex.submit(t,"OUT",lambda:g(B+"df1b5d01-fa1c-4410-aa7d-9f191928802c/download/empenhos_202610.csv",60,300).decode("utf8","replace"))]: f.result()
