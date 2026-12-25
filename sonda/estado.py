import re, urllib.request, html, subprocess, pathlib
UA={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}
def abrir(u): return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=120).read()
o=pathlib.Path("sonda/saida"); o.mkdir(exist_ok=True, parents=True)
for u in ("https://goias.gov.br/economia/legislacao-diversa/","https://goias.gov.br/economia/orcamento-anual/","https://goias.gov.br/economia/loa/"):
    try:
        t=abrir(u).decode("utf-8","replace")
        for a,b in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>',t,re.S):
            b=re.sub(r"<[^>]+>"," ",html.unescape(b)).strip()
            if re.search(r"emenda|anexo iv|portaria.*(limite|0?49)|loa|or.ament",(a+" "+b),re.I): print("LINK",u[-20:],a,"|",b[:120])
    except Exception as e: print("ERRO",u,e)
for i,u in enumerate(("https://goias.gov.br/economia/wp-content/uploads/sites/45/2026/03/Portaria-49-e-anexo-unico.pdf",)):
    try:
        (o/"a.pdf").write_bytes(abrir(u)); subprocess.run(["pdftotext","-layout",str(o/"a.pdf"),str(o/f"estado{i}.txt")],check=True); (o/"a.pdf").unlink(); print("PDF",u,(o/f"estado{i}.txt").stat().st_size)
    except Exception as e: print("ERRO",u,e)
