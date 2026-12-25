"""Sonda: os dados que o painel público de emendas da Prefeitura mostra a qualquer visitante. Só lê."""
import base64, gzip, html, json, re, urllib.request, uuid
from urllib.parse import urlparse, parse_qs, unquote
PAGINA = "https://www.goiania.go.gov.br/sing_transparencia/painel-emendas-parlamentares-2026/"
UA = {"User-Agent": "Mozilla/5.0 (Onisciente; leitura de dados publicos)"}
def abrir(url, cab=None, corpo=None):
    r = urllib.request.Request(url, headers={**UA, **(cab or {})}, data=corpo)
    with urllib.request.urlopen(r, timeout=90) as x:
        b = x.read()
        return x.status, gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b
st, b = abrir(PAGINA); t = html.unescape(b.decode("utf-8", "replace"))
print("pagina", st, len(b))
links = re.findall(r"https://app\.powerbi\.com/view\?r=[^\"'\s<>]+", t)
print("paineis", len(links), [l[:45] for l in links])
print("iframes", re.findall(r"<iframe[^>]+src=[\"']([^\"']{0,90})", t))
for l in dict.fromkeys(links):
    r = parse_qs(urlparse(l).query)["r"][0]
    d = json.loads(base64.b64decode(r + "=" * (-len(r) % 4)))
    st, b = abrir(l); v = b.decode("utf-8", "replace")
    m = re.search(r"resolvedClusterUri\s*=\s*'([^']+)'", v) or re.search(r"https://wabi-[a-z0-9-]+\.analysis\.windows\.net", v)
    uri = m.group(1) if m and m.groups() else (m.group(0) if m else "")
    print("view", st, len(v), uri)
    api = uri.rstrip("/").replace("-redirect", "-api")
    cab = {"X-PowerBI-ResourceKey": d["k"], "ActivityId": str(uuid.uuid4()), "RequestId": str(uuid.uuid4()), "Accept": "application/json"}
    st, b = abrir(f"{api}/public/reports/{d['k']}/modelsAndExploration?preferReadOnlySession=true", cab)
    j = json.loads(b); print("modelo", st, len(b), list(j))
    for mm in j["models"]: print("MODELO", {k: mm.get(k) for k in ("id", "dbName", "LastRefreshTime", "lastRefreshTime", "displayName")})
    doc = json.loads(j["exploration"]["explorationContent"]["explorationDocument"])
    ENT = "f_ Emendas 2026"
    COL = ["Processo SEI", "Número Emenda", "Parlamentar", "Instituição", "CNPJ", "Situação Atual", "Status Final", "Objeto da emenda",
           "Fundamentação da escolha do objeto e do beneficiário", "REDESTINAÇÃO/OBSERVAÇÃO", "Data do pagamento"]
    MED = ["Valor Total TF", "Valor Pago", "Qtd Emendas"]
    def pergunta(cols, med, ent=ENT, janela=30000, token=None):
        fr = [{"Name": "f", "Entity": ent, "Type": 0}] + ([{"Name": "m", "Entity": "Medidas", "Type": 0}] if med else [])
        sel = [{"Column": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": c}, "Name": c} for c in cols] + \
              [{"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": c}, "Name": c} for c in med]
        prim = {"Window": {"Count": janela, **({"RestartTokens": token} if token else {})}}
        corpo = {"version": "1.0.0", "queries": [{"Query": {"Commands": [{"SemanticQueryDataShapeCommand": {
            "Query": {"Version": 2, "From": fr, "Select": sel},
            "Binding": {"Primary": {"Groupings": [{"Projections": list(range(len(sel)))}]}, "DataReduction": {"DataVolume": 6, "Primary": prim}, "Version": 1}}}]},
            "QueryId": "", "ApplicationContext": {"DatasetId": j["models"][0]["dbName"], "Sources": [{"ReportId": j["exploration"]["report"]["objectId"]}]}}],
            "cancelQueries": [], "modelId": j["models"][0]["id"]}
        st, b = abrir(f"{api}/public/reports/querydata?synchronous=true", {**cab, "Content-Type": "application/json"}, json.dumps(corpo).encode())
        return json.loads(b)
    for nome, a in (("ATUALIZACAO", (["Atualização"], [], "z. Data da Última Atualização")), ("TOTAIS", ([], MED)), ("LINHAS", (COL, MED))):
        r = pergunta(*a); t = json.dumps(r, ensure_ascii=False)
        ds = (r["results"][0]["result"]["data"].get("dsr") or {}).get("DS", [{}])[0]
        print(nome, len(t), {k: v for k, v in ds.items() if k not in ("PH", "ValueDicts")}, "linhas", [len(x) for ph in ds.get("PH", []) for x in ph.values()], {k: len(v) for k, v in ds.get("ValueDicts", {}).items()})
        print(t[:2500]); print("...", t[-700:])
