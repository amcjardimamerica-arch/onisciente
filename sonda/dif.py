import urllib.request,re,zipfile,io
B="https://portaldatransparencia.gov.br/download-de-dados/"
def g(u,n=None): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}),timeout=300)
for p in ("emendas-parlamentares-documentos","apoiamento-emendas-parlamentares-documentos"):
    t=g(B+p).read().decode("utf8","replace"); print("PAG",p,len(t))
    for m in re.findall(r'(arquivos\.push\([^\n]{0,160})',t)[:4]+re.findall(r'(arquivos\.push\([^\n]{0,160})',t)[-3:]: print("ARQ",m)
    for m in re.findall(r'href="([^"]*(?:dicionario|download-de-dados/)[^"]*)"',t)[:12]: print("HREF",m)
    for m in re.findall(r'(?i)<script[^>]*>([^<]*download[^<]{0,600})',t)[:2]: print("SCR",re.sub(r"\s+"," ",m)[:700])
    for s in ("UNICO","2026","202612"):
        try:
            r=g(B+p+"/"+s); b=r.read(); print("ZIP",p,s,len(b),r.url)
            z=zipfile.ZipFile(io.BytesIO(b))
            for i in z.infolist():
                f=z.open(i); h=[f.readline().decode("latin1").strip() for _ in range(3)]; print("  ",i.filename,i.file_size); [print("   >",x[:900]) for x in h]
            break
        except Exception as e: print("ERRO",p,s,e)
