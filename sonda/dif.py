import urllib.request,re,io,csv,json,concurrent.futures as cf,collections
D="https://dadosabertos.go.gov.br/dataset/"
def g(u,t=200):
    for k in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}),timeout=t).read()
        except Exception as e: err=e
    raise err
def urls(ds): return ds,sorted(set(re.findall(r'https?://[^"]+/download/[^"]*_2026\d\d\.csv',g(D+ds).decode("utf8","replace"))))
def ler(a):
    ds,u=a
    try:
        t=g(u).decode("utf-8-sig","replace"); r=list(csv.DictReader(io.StringIO(t),delimiter=";")); return ds,u.rsplit("/",1)[1],r
    except Exception as e: print("ARQ ERRO",u,e); return ds,u,[]
with cf.ThreadPoolExecutor(12) as ex:
    U=[(d,u) for d,l in ex.map(urls,("empenhos","pagamentos","liquidacoes")) for u in l]; R=list(ex.map(ler,U))
O=collections.defaultdict(dict); num=lambda x: re.sub(r"\D","",x)
campo=lambda r:next((k for k in r if re.search("EMPENHO$",k) and "DATA" not in k and "SALDO" not in k and "VALR" not in k),None)
ch=set()
for ds,n,r in R:
    if not r: continue
    k=campo(r[0]); e=[x for x in r if re.search("emenda",json.dumps(x,ensure_ascii=False),re.I)]; ch|={num(x.get(k) or "") for x in e}
    print("ARQ",ds,n,len(r),"emenda",len(e),"|",k,"|",";".join(r[0]))
for ds,n,r in R:
    if r:
        k=campo(r[0]); O[ds][n]=[x for x in r if num(x.get(k) or "") in ch and num(x.get(k) or "")]; print("SAI",ds,n,len(O[ds][n]))
json.dump(O,open("sonda/saida/go.json","w"),ensure_ascii=False)
