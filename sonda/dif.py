import urllib.request,re,io,csv,json,html,concurrent.futures as cf,collections
D="https://dadosabertos.go.gov.br/dataset/"
def g(u,t=150): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}),timeout=t).read()
arq=[]
def pag(ds):
    try: t=g(D+ds).decode("utf8","replace")
    except Exception as e: print("PAG ERRO",ds,e); return
    print("PAG",ds,len(t),re.sub(r"\s+"," ",html.unescape(" ".join(re.findall(r"(?:Última Atualização|Last Updated|atualiza)[^<]*<[^>]*>[^<]*<[^>]*>[^<]*",t))))[:200])
    for i,n in re.findall(r'href="[^"]*?/resource/([0-9a-f-]{36})"[^>]*title="([^"]*)"',t): 
        arq.append((ds,i,html.unescape(n))); 
    print("  REC",[a[2] for a in arq if a[0]==ds][:16], len(re.findall("/resource/",t)))
    for u in sorted(set(re.findall(r'https?://[^"]+/download/[^"]+',t))):
        if "2026" in u or "emenda" in u.lower(): print("  URL",ds,u)
for ds in ("empenhos","pagamentos","liquidacoes","emendas-parlamentares","beneficiarios-dos-pagamentos"): pag(ds)
B=D+"20d96b5d-8a0c-417b-ad6a-04e7f15760c7/resource/"
M={8:"8c128a7c-9215-42f4-aff6-b61c1d84b699",7:"5892bc35-88f9-4ea3-ba14-d1ce152dc163",6:"584391ba-2fa3-4e4e-ba95-c95fa1d46f4a",5:"a1cb9a71-0ff4-42ca-82ec-f757ce9708f4",4:"3048c428-83cc-45f9-af01-4d0ecb44d078",3:"a119db6b-aee8-4417-aacb-1749ebe71d94",2:"40d6e646-b5b9-4d5b-9c6a-292e662c147f",1:"90f31f4b-404d-4762-9bb7-54e9edf01b40"}
def mes(m):
    try:
        b=g(f"{B}{M[m]}/download/empenhos_2026{m:02d}.csv"); t=b.decode("utf-8-sig","replace"); r=list(csv.DictReader(io.StringIO(t),delimiter=";"))
        em=[x for x in r if re.search("emenda",json.dumps(x,ensure_ascii=False),re.I)]; print("MES",m,len(b),len(r),"emenda",len(em),list(r[0])); 
        for x in em[:2]: print("   EX",json.dumps(x,ensure_ascii=False)[:700])
        return m,em
    except Exception as e: print("MES ERRO",m,e); return m,[]
with cf.ThreadPoolExecutor(8) as ex: R=dict(ex.map(mes,M))
json.dump(R,open("sonda/saida/emp_estado.json","w"),ensure_ascii=False)
