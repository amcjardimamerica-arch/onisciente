"""Travas do motor dos documentos das contratações no PNCP (lacuna L7, bloco 3 do pedido "Seguir a ordem toda" de
03/12/2026). A forma da lista é a da resposta real (sondagem p_compras_docs de 03/12/2026)."""
import json
from datetime import date

from onisciente import historico
from onisciente.coletores import base, pncp_compras_arquivos as pc
from test_procuracoes import pdf

HOJE = date(2026, 12, 3)
ORG = "17577524000142"
INEX, PREGAO, VELHA = f"{ORG}-1-000010/2026", f"{ORG}-1-000013/2025", f"{ORG}-1-000002/2023"
TR = pdf(["TERMO DE REFERENCIA", "A contratacao se da por inexigibilidade, dada a inviabilidade de competicao,",
          "conforme carta de exclusividade emitida pela fabricante em favor da empresa.",
          "Trata-se de servico comum de engenharia, sem complexidade que exija servico especial de engenharia.",
          "Prazo de execucao de doze meses, contados da assinatura do contrato pelas partes interessadas."])


def _lista(*docs):
    return json.dumps([{"sequencialDocumento": n, "tipoDocumentoId": tid, "tipoDocumentoNome": tipo, "titulo": tit,
                        "dataPublicacaoPncp": data, "statusAtivo": ativo,
                        "url": "https://exemplo.invalido/nao-seguir"}
                       for n, tid, tipo, tit, data, ativo in docs]).encode()


RESPOSTAS = {
    pc.url_lista(INEX): (200, _lista(
        (1, 20, "Ato que autoriza a Contratação Direta", "ACATO.pdf", "2026-03-18T15:31:38", True),
        (2, 10, "Documento de Formalização da Demanda - DFD", "DFD.pdf", "2026-03-18T15:31:39", True),
        (3, 4, "Termo de Referência", "TR locacao.pdf", "2026-03-18T15:31:39", True),
        (4, 3, "Minuta do Contrato", "Minuta.pdf", "2026-03-18T15:31:40", True))),
    pc.url_arquivo(INEX, 1): (200, pdf(["ATO"])),
    pc.url_arquivo(INEX, 3): (200, TR),
    pc.url_lista(PREGAO): (200, _lista((2, 2, "Edital", "9267480", "2025-08-12T07:43:50", True))),
}


def _rodar(tmp_path):
    b = historico.Banco(tmp_path / "h.db")
    for pid, mod, valor in ((INEX, "Inexigibilidade", 900.0), (PREGAO, "Pregão - Eletrônico", 500.0),
                            (VELHA, "Dispensa", 1.0)):
        b.inserir("contratacoes_pncp", {"pncp_id": pid, "mes": "20" + pid[-2:] + "-03", "modalidade": mod,
                                        "orgao_cnpj": ORG, "valor_homologado": valor})
    chamadas = []

    def ler(url, **_):
        chamadas.append(url)
        if url in RESPOSTAS:
            codigo, corpo = RESPOSTAS[url]
            return base.Leitura(True, url, corpo, http=codigo)
        return base.Leitura(False, url, b"", http=500, erro="HTTP 500")

    ctx = historico.Contexto(b, ["2026-03"], HOJE, ler_url=ler, dormir=lambda s: None, pausa=0)
    return b, pc.motor(ctx), chamadas


def test_lista_os_documentos_da_compra_e_marca_edital_ou_aviso(tmp_path):
    b, resumo, chamadas = _rodar(tmp_path)
    assert resumo["compras"] == 2 and resumo["listadas"] == 2           # a de 2023 fica fora do escopo (R-01)
    assert not [u for u in chamadas if "/2023/" in u or "exemplo.invalido" in u]
    lst = dict(b.con.execute("SELECT compra_id, edital_ou_aviso FROM pncp_compras_arquivos_listas"))
    assert lst == {INEX: 1, PREGAO: 1}
    assert b.con.execute("SELECT primeira_publicacao FROM pncp_compras_arquivos_listas WHERE compra_id = ?",
                         (INEX,)).fetchone()[0] == "2026-03-18T15:31:38"
    sit = dict(((c, n), s) for c, n, s in b.con.execute(
        "SELECT compra_id, sequencial_documento, situacao FROM pncp_compras_arquivos"))
    # O edital só se registra (não é baixado); a minuta e o DFD também não; o TR e o ato da contratação direta sim.
    assert sit[(PREGAO, 2)] == pc.FORA_DO_ALVO and sit[(INEX, 4)] == pc.FORA_DO_ALVO and sit[(INEX, 2)] == pc.FORA_DO_ALVO
    assert sit[(INEX, 3)] == pc.LIDO and sit[(INEX, 1)] == pc.TEXTO_NAO_EXTRAIDO
    b.fechar()


def test_termo_de_referencia_guarda_os_trechos_como_a_fonte_publica(tmp_path):
    b, _, _ = _rodar(tmp_path)
    temas, trechos, sha = b.con.execute("SELECT temas, trechos, sha256 FROM pncp_compras_arquivos WHERE compra_id = ? "
                                        "AND sequencial_documento = 3", (INEX,)).fetchone()
    assert set(temas.split(",")) >= {"exclusividade", "inviabilidade", "engenharia_comum", "engenharia_especial"}
    t = json.loads(trechos)
    assert "carta de exclusividade" in t["exclusividade"][0]
    import hashlib
    assert sha == hashlib.sha256(TR).hexdigest() and (tmp_path / "pncp_compras_arquivos" / f"{sha}.pdf").exists()
    b.fechar()


def test_continua_de_onde_parou_e_nao_rebaixa_o_que_leu(tmp_path):
    b, _, _ = _rodar(tmp_path)
    chamadas = []

    def ler(url, **_):
        chamadas.append(url)
        return base.Leitura(False, url, b"", http=500, erro="HTTP 500")

    ctx = historico.Contexto(b, ["2026-03"], HOJE, ler_url=ler, dormir=lambda s: None, pausa=0)
    resumo = pc.motor(ctx)
    assert resumo["listadas"] == 0 and not [u for u in chamadas if u.endswith("/arquivos")]
    assert pc.url_arquivo(INEX, 3) not in chamadas
    b.fechar()


def test_licitacao_sem_edital_e_direta_sem_ato_viram_alerta_so_com_a_lista_lida(tmp_path):
    """Requisito 258: o alerta só nasce da lista que a fonte respondeu; a compra que não foi lida fica fora."""
    from onisciente.conferencias import licitacao as L
    from onisciente.legal.mapa import carregar
    b = historico.Banco(tmp_path / "h.db")
    b.con.executescript(pc.ESQUEMA)
    compras = [(f"{ORG}-1-000001/2025", "Pregão - Eletrônico", "Edital"),            # tem edital: nada
               (f"{ORG}-1-000002/2025", "Pregão - Eletrônico", "Termo de Referência"),  # sem edital: alerta
               (f"{ORG}-1-000003/2025", "Dispensa", "Documento de Formalização da Demanda - DFD"),  # sem ato: alerta
               (f"{ORG}-1-000004/2025", "Dispensa", "Ato que autoriza a Contratação Direta"),       # com ato: nada
               (f"{ORG}-1-000005/2025", "Pregão - Eletrônico", None)]                  # lista não lida: nada
    for cid, mod, tipo in compras:
        b.inserir("contratacoes_pncp", {"pncp_id": cid, "mes": "2025-05", "modalidade": mod, "orgao_cnpj": ORG,
                                        "orgao": "SECRETARIA", "objeto": "Servicos", "valor_homologado": 100.0})
        if tipo:
            b.inserir("pncp_compras_arquivos_listas", {"compra_id": cid, "documentos": 1,
                                                       "edital_ou_aviso": int(pc.e_edital_ou_aviso(tipo))})
            b.inserir("pncp_compras_arquivos", {"compra_id": cid, "sequencial_documento": 1, "tipo": tipo,
                                                "situacao": pc.FORA_DO_ALVO})
    b.con.commit()
    out = L.conferir(b.con, mapa=carregar(), desde=2024)
    achados = sorted(a.chave for a in out.achados if a.tipo == "sem_edital")
    assert achados == [f"{ORG}-1-000002/2025", f"{ORG}-1-000003/2025"]
    assert out.cobertura["compras_com_documentos_lidos"] == 4 and L.CODIGOS["sem_edital"] == "PRC-LIC13"
    b.fechar()
