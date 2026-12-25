"""Lê o cadastro público de cada CNPJ da lista (um pedido por vez, com pausa)."""
import json, sys, time, urllib.request
lista = json.load(open("sonda/faltam.json")); n, i = 4, int(sys.argv[1]); out, erro = {}, {}
for c in lista[i::n]:
    for t in range(4):
        try:
            r = urllib.request.Request(f"https://minhareceita.org/{c}", headers={"User-Agent": "onisciente/1.0"})
            out[c] = json.load(urllib.request.urlopen(r, timeout=40)); erro.pop(c, None); break
        except Exception as e:  # noqa: BLE001
            erro[c] = str(e); time.sleep(4 * (t + 1))
    time.sleep(0.6)
json.dump({"ok": out, "erro": erro}, open(f"sonda/saida/cnpjc_{i}.json", "w"), ensure_ascii=False)
print(len(out), erro)
