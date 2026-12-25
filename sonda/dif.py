import urllib.request
u="https://dadosabertos.go.gov.br/dataset/20d96b5d-8a0c-417b-ad6a-04e7f15760c7/resource/8c128a7c-9215-42f4-aff6-b61c1d84b699/download/empenhos_202608.csv"
try:
    r=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0 (Onisciente; leitura de dados publicos)"}),timeout=120); b=r.read(); print("CSV",r.status,r.headers.get("Content-Type"),len(b),b[:1500].decode("utf8","replace"))
except Exception as e: print("CSV ERRO",e)
