import io,re,urllib.request,zipfile,html
def g(u): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}),timeout=60).read()
for u in ("https://goias.gov.br/economia/wp-content/uploads/sites/45/2026/12/PortariasLOA.xlsx","https://goias.gov.br/economia/wp-content/uploads/sites/45/2026/06/PortariasDiversas.xlsx"):
    try:
        z=zipfile.ZipFile(io.BytesIO(g(u))); ss=[html.unescape("".join(re.findall(r"<t[^>]*>([^<]*)</t>",x))) for x in re.findall(r"<si>(.*?)</si>",z.read("xl/sharedStrings.xml").decode(),re.S)]
        for x in ss:
            if re.search(r"emenda|anexo|impositiv",x,re.I): print("PT",u[-20:],x[:260])
        for n in z.namelist():
            if "_rels/sheet" in n:
                for a in re.findall(r'Target="([^"]+\.pdf[^"]*)"',z.read(n).decode()): 
                    if re.search("anexo|emenda|049|portaria",a,re.I): print("PDFL",a)
    except Exception as e: print("PT ERRO",u,e)
t=g("https://goias.gov.br/economia/legislacao-diversa/").decode("utf8","replace"); i=0
for m in re.finditer(r"Anexo IV|Emendas Parlamentares Impositivas",t): 
    i+=1; print("CTX",re.sub(r"\s+"," ",re.sub(r"<(?!a )[^>]+>"," ",t[max(0,m.start()-300):m.end()+300]))[:600])
    if i>8: break
try:
    t=g("https://goias.gov.br/economia/orcamento-geral-do-estado/").decode("utf8","replace")
    for a,b in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>',t,re.S):
        if re.search(r"emenda|loa|anexo|202[456]",a+b,re.I): print("OGE",a,"|",re.sub(r"<[^>]+>"," ",b).strip()[:100])
except Exception as e: print("OGE ERRO",e)
