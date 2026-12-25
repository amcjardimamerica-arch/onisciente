import urllib.request,pathlib
# Listas públicas das emendas do Estado (Anexo IV da LOA 2026), que o usuário mandou baixar em 24/12/2026.
o=pathlib.Path("sonda/saida"); o.mkdir(exist_ok=True,parents=True)
B="https://goias.gov.br/economia/wp-content/uploads/sites/45/2026/"
for n,u in (("anexo_iv_2026_2.pdf","03/Portaria-49-e-anexo-unico.pdf"),("anexo_iv_2026_3.pdf","10/ANEXO-UNICO-3a-Atualizacao-do-Anexo-IV-da-LOA-2026.pdf"),("anexo_iv_2026_4.pdf","12/ANEXO-UNICO-4a-Atualizacao-do-Anexo-IV-da-LOA-2026.pdf"),("anexo_iv_2026_5.pdf","12/ANEXO-UNICO-5a-Atualizacao-do-Anexo-IV-da-LOA-2026.pdf")):
    try:
        r=urllib.request.urlopen(urllib.request.Request(B+u,headers={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}),timeout=120); b=r.read(); (o/n).write_bytes(b); print("OK",n,len(b),r.headers.get("Last-Modified"))
    except Exception as e: print("ERRO",n,e)
