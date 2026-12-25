import json,urllib.request,urllib.parse
def g(u): return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Onisciente"}),timeout=60).read())
B="https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo?"
for ente in (1,52,5208707):
    for ano in (2021,2022,2023,2024,2025):
        try:
            d=g(B+urllib.parse.urlencode({"an_exercicio":ano,"nr_periodo":6,"co_tipo_demonstrativo":"RREO","no_anexo":"RREO-Anexo 03","id_ente":ente}))["items"]
            for x in d:
                if "RECEITA CORRENTE L" in x["conta"].upper() and ("12" in x["coluna"].upper() and "LTIMOS" in x["coluna"].upper()): print("RCL",ente,ano,x["conta"][:90],"|",x["coluna"][:45],"|",x["valor"])
            if not d: print("RCL",ente,ano,"vazio")
        except Exception as e: print("RCL",ente,ano,"ERRO",e)
