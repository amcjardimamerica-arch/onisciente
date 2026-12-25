import urllib.request,re,io,csv,json,concurrent.futures as cf
D="https://dadosabertos.go.gov.br/"
def g(u,t=240):
    for k in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}),timeout=t).read()
        except Exception as e: err=e
    raise err
def urls(ds): return [(ds,i,n) for i,n in sorted(set(re.findall(r'/resource/([0-9a-f-]{36})/download/([^"]*_2026\d\d\.csv)',g(D+"dataset/"+ds).decode("utf8","replace"))))]
def ler(a):
    ds,i,n=a
    try: r=list(csv.DictReader(io.StringIO(g(D+"datastore/dump/"+i).decode("utf-8-sig","replace")))); return ds,n,r
    except Exception as e: print("ARQ ERRO",ds,n,e); return ds,n,[]
with cf.ThreadPoolExecutor(6) as ex:
    U=[x for l in ex.map(urls,("empenhos","liquidacoes","pagamentos")) for x in l]; R=list(ex.map(ler,U))
O={}
for ds,n,r in R:
    e=[x for x in r if re.search("emenda|\\bepi\\b",json.dumps(x,ensure_ascii=False),re.I)]; O[ds+"/"+n]=e
    print("ARQ",ds,n,len(r),"emenda",len(e),"|",";".join(r[0]) if r else "")
json.dump(O,open("sonda/saida/go2.json","w"),ensure_ascii=False)
