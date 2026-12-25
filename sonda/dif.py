import urllib.request,pathlib
o=pathlib.Path("sonda/saida")
B="https://goias.gov.br/economia/wp-content/uploads/sites/45/"
for n,u in (("e2026_5.pdf","2026/12/ANEXO-UNICO-5a-Atualizacao-do-Anexo-IV-da-LOA-2026.pdf"),("e2025_5.pdf","2025/12/ANEXO-UNICO-Quinta-Atualizacao-do-Anexo-V-da-Lei-no-23.246-2025.pdf"),("e2024_5.pdf","2024/12/Portaria-e-ANEXO-UNICO-Quinta-atualizacao-do-Anexo-V-da-Lei-no-22536_2024.pdf")):
    try:
        b=urllib.request.urlopen(urllib.request.Request(B+u,headers={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}),timeout=90).read(); (o/n).write_bytes(b); print("OK",n,len(b))
    except Exception as e: print("ERRO",n,e)
import re,html
t=urllib.request.urlopen(urllib.request.Request(B.split("/wp-")[0]+"/legislacao-diversa/",headers={"User-Agent":"Mozilla/5.0"}),timeout=60).read().decode("utf8","replace")
l=[x for x in re.findall(r'href="([^"]+PortariasLOA[^"]*)"',t)]; print("LINKS",l)
(o/"PortariasLOA.xlsx").write_bytes(urllib.request.urlopen(urllib.request.Request(l[0],headers={"User-Agent":"Mozilla/5.0"}),timeout=60).read())
