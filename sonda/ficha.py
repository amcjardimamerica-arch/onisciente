import json,urllib.request,urllib.error,time
from concurrent.futures import ThreadPoolExecutor
ids=json.load(open('sonda/ids.json'))
def g(e,i):
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(f'https://mapaosc.ipea.gov.br/api/api/osc/{e}/{i}',headers={'User-Agent':'Mozilla/5.0 (compatible; dados-abertos)'}),timeout=40) as r: return json.loads(r.read())
        except urllib.error.HTTPError as x: return {'http':x.code}
        except Exception as x: time.sleep(3*(n+1))
    return {'http':'tempo'}
def um(p):
    c,i=p; return {'cnpj':c,'id':i}|{e:g(e,i) for e in ('dados_gerais','descricao','certificados')}
with ThreadPoolExecutor(6) as ex: out=list(ex.map(um,ids))
json.dump(out,open('sonda/saida/fichas.json','w'),ensure_ascii=False); print(len(out))
