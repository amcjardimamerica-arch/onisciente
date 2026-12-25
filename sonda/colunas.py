import json
from onisciente.coletores import emendas_empenhos as C
o={}
for u in (C.DOCUMENTOS,C.APOIO):
    cab,l=C._zip(C.abrir(u.format(ano=2026))); o[u]={"cab":cab,"amostra":[next(iter(l))]}
json.dump(o,open("sonda/saida/colunas.json","w"),ensure_ascii=False)
