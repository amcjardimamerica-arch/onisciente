"""Travas das procurações (frente Q, 03/12/2026).

Pedido da titular de 01/12/2026: "Veja se tem como validar se existem procurações de administrador de alguma
destas empresas". Tudo sem rede: um PDF de contrato montado aqui (texto e campo de assinatura com um certificado
ICP-Brasil falso, CN "NOME:CPF"), a lista de documentos do PNCP falsa e um quadro de sócios falso. Cada trava
falha se um indício deixar de sair (assinante fora do quadro, contrato que cita procuração, a mesma pessoa em
empresas diferentes, contrato sem representante, contrato sem documento), se um homônimo com CPF diferente for
tomado pela mesma pessoa, ou se um PDF sem texto virar palpite em vez de falha de leitura em cinza.
"""

from __future__ import annotations

import json
import urllib.request
from datetime import date

import pytest

from onisciente import historico, rastreio
from onisciente.coletores import base
from onisciente.coletores import cnpj as cnpj_rf
from onisciente.coletores import pncp_arquivos as pa
from onisciente.conferencias import procuracoes as pr
from onisciente.nucleo.indicios import Verificacao

HOJE = date(2026, 12, 3)
ORGAO = "01612092000123"
SECRETARIO = ("CARLA MENDES ROCHA", "11122233344")


# --- Fixtures: DER, certificado, PKCS#7 e PDF mínimos ------------------------------------------------

def _tlv(tag: int, conteudo: bytes) -> bytes:
    n = len(conteudo)
    if n < 0x80:
        tam = bytes([n])
    else:
        b = n.to_bytes((n.bit_length() + 7) // 8, "big")
        tam = bytes([0x80 | len(b)]) + b
    return bytes([tag]) + tam + conteudo


def _seq(*p): return _tlv(0x30, b"".join(p))
def _set(*p): return _tlv(0x31, b"".join(p))
def _int(n: int): return _tlv(0x02, n.to_bytes(max(1, (n.bit_length() + 8) // 8), "big"))


def _oid(texto: str) -> bytes:
    p = [int(x) for x in texto.split(".")]
    corpo = bytes([p[0] * 40 + p[1]])
    for n in p[2:]:
        partes = [n & 0x7F]
        n >>= 7
        while n:
            partes.append(0x80 | (n & 0x7F))
            n >>= 7
        corpo += bytes(reversed(partes))
    return _tlv(0x06, corpo)


def _nome(cn: str) -> bytes:
    return _seq(_set(_seq(_oid("2.5.4.6"), _tlv(0x13, b"BR"))),
                _set(_seq(_oid("2.5.4.10"), _tlv(0x0C, "ICP-Brasil".encode()))),
                _set(_seq(_oid("2.5.4.3"), _tlv(0x0C, cn.encode("utf-8")))))


def _certificado(cn: str, serial: int, *, outros: dict | None = None) -> bytes:
    algo = _seq(_oid("1.2.840.113549.1.1.11"), _tlv(0x05, b""))
    validade = _seq(_tlv(0x17, b"250101000000Z"), _tlv(0x17, b"280101000000Z"))
    chave = _seq(_seq(_oid("1.2.840.113549.1.1.1"), _tlv(0x05, b"")), _tlv(0x03, b"\x00" + b"\x01" * 16))
    exts = [_seq(_oid("2.5.29.19"), _tlv(0x04, _seq()))]
    if outros:
        nomes = b"".join(_tlv(0xA0, _oid(k) + _tlv(0xA0, _tlv(0x04, v.encode()))) for k, v in outros.items())
        exts.append(_seq(_oid("2.5.29.17"), _tlv(0x04, _seq(nomes))))
    tbs = _seq(_tlv(0xA0, _int(2)), _int(serial), algo, _nome("AC FALSA DE TESTE v5"), validade, _nome(cn), chave,
               _tlv(0xA3, _seq(*exts)))
    return _seq(tbs, algo, _tlv(0x03, b"\x00" + b"\x02" * 16))


def pkcs7(cn: str, serial: int = 4242, **kw) -> bytes:
    """Uma assinatura PKCS#7 destacada com o certificado do signatário (o que a ICP-Brasil põe no PDF)."""
    cert = _certificado(cn, serial, **kw)
    sha = _seq(_oid("2.16.840.1.101.3.4.2.1"))
    signer = _seq(_int(1), _seq(_nome("AC FALSA DE TESTE v5"), _int(serial)), sha,
                  _seq(_oid("1.2.840.113549.1.1.1")), _tlv(0x04, b"\x03" * 32))
    assinado = _seq(_int(1), _set(sha), _seq(_oid("1.2.840.113549.1.7.1")), _tlv(0xA0, cert), _set(signer))
    return _seq(_oid("1.2.840.113549.1.7.2"), _tlv(0xA0, assinado))


def _escapar(t: str) -> str:
    return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def pdf(linhas: list[str], assinaturas: list[bytes] = ()) -> bytes:
    """Um PDF de uma página com o texto em Helvetica e um campo de assinatura (/FT /Sig) por PKCS#7."""
    conteudo = "BT /F1 9 Tf 40 800 Td 11 TL " + " ".join(f"({_escapar(x)}) Tj T*" for x in linhas) + " ET"
    objs = {
        2: "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        4: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        5: f"<< /Length {len(conteudo.encode('latin-1'))} >>\nstream\n{conteudo}\nendstream",
    }
    campos = []
    for i, p7 in enumerate(assinaturas):
        v, f = 10 + 2 * i, 11 + 2 * i
        objs[v] = (f"<< /Type /Sig /Filter /Adobe.PPKLite /SubFilter /adbe.pkcs7.detached /Name (Assinante {i}) "
                   f"/M (D:20250410120000-03'00') /Contents <{p7.hex().upper()}{'0' * 64}> >>")
        objs[f] = (f"<< /Type /Annot /Subtype /Widget /FT /Sig /T (Assinatura{i + 1}) /V {v} 0 R /Rect [0 0 0 0] "
                   f"/P 3 0 R /F 132 >>")
        campos.append(f"{f} 0 R")
    form = f" /AcroForm << /Fields [{' '.join(campos)}] /SigFlags 3 >>" if campos else ""
    objs[1] = f"<< /Type /Catalog /Pages 2 0 R{form} >>"
    objs[3] = ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> "
               f"/Contents 5 0 R{' /Annots [' + ' '.join(campos) + ']' if campos else ''} >>")
    saida, offsets = bytearray(b"%PDF-1.7\n"), {}
    for n in sorted(objs):
        offsets[n] = len(saida)
        saida += f"{n} 0 obj\n{objs[n]}\nendobj\n".encode("latin-1")
    xref = len(saida)
    total = max(objs) + 1
    saida += f"xref\n0 {total}\n0000000000 65535 f \n".encode()
    for n in range(1, total):
        saida += (f"{offsets[n]:010d} 00000 n \n" if n in offsets else "0000000000 65535 f \n").encode()
    saida += f"trailer\n<< /Size {total} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(saida)


def _cnpj_fmt(c: str) -> str:
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


def termo(cnpj: str, razao: str, qualificacao_da_contratada: str, *, rotulo_antes: bool = False,
          fecho: str = "") -> list[str]:
    """O texto de um termo de contrato nos dois jeitos de qualificar as partes."""
    if rotulo_antes:
        topo = ["CONTRATO N. 15/2025", "CONTRATANTE: MUNICIPIO DE GOIANIA, por meio da Secretaria Municipal de",
                f"Educacao, neste ato representado pela Secretaria, Sra. {SECRETARIO[0]}, CPF 111.222.333-44.",
                f"CONTRATADA: {razao}, inscrita no CNPJ sob o n. {_cnpj_fmt(cnpj)}, com sede em Goiania,",
                qualificacao_da_contratada,
                "As partes resolvem celebrar o presente contrato, que se regera pelas clausulas seguintes."]
    else:
        topo = ["CONTRATO N. 16/2025", "O MUNICIPIO DE GOIANIA, por meio da Secretaria Municipal de Educacao,",
                f"neste ato representado pela Secretaria, Sra. {SECRETARIO[0]}, doravante denominado CONTRATANTE,",
                f"e a empresa {razao}, inscrita no CNPJ sob o n. {_cnpj_fmt(cnpj)}, com sede em Goiania,",
                qualificacao_da_contratada + " doravante denominada CONTRATADA,",
                "resolvem celebrar o presente contrato, que se regera pelas clausulas seguintes."]
    corpo = [f"CLAUSULA {n}: objeto e obrigacoes das partes conforme o termo de referencia e a proposta." for n in
             range(1, 8)]
    return topo + corpo + ["Goiania, 10 de abril de 2025.", fecho or f"{SECRETARIO[0]} CONTRATANTE"]


# --- O cenário: sete contratos de sete empresas, um procurador e o homônimo dele --------------------------

A, B, C, D, E, F, G = ("11111111000111", "22222222000122", "33333333000133", "44444444000144", "55555555000155",
                       "66666666000166", "77777777000177")
PROCURADOR = ("PEDRO ALVES MOURA", "98765432100")          # miolo 654321
HOMONIMO = ("PEDRO ALVES MOURA", "12399988877")            # mesmo nome, miolo 999888: outra pessoa


def _cid(n: int) -> str:
    return f"{ORGAO}-2-{n:06d}/2025"


CONTRATOS = {
    # A: o texto diz "procurador" e o representante não está no quadro: (a) e (b).
    1: (A, "ALFA OBRAS LTDA", termo(A, "ALFA OBRAS LTDA", f"neste ato representada por seu procurador, Sr. "
                                     f"{PROCURADOR[0]}, portador do CPF 987.654.321-00, brasileiro, casado,"),
        [pkcs7(f"{PROCURADOR[0]}:{PROCURADOR[1]}", 101), pkcs7(f"{SECRETARIO[0]}:{SECRETARIO[1]}", 102)]),
    # B: o mesmo procurador (nome e CPF) por outra empresa: (a) e (c).
    2: (B, "BETA SERVICOS LTDA", termo(B, "BETA SERVICOS LTDA", f"representada por {PROCURADOR[0]}, inscrito no "
                                       "CPF sob o n. 987.654.321-00,", rotulo_antes=True),
        [pkcs7(f"{PROCURADOR[0]}:{PROCURADOR[1]}", 201), pkcs7(f"{SECRETARIO[0]}:{SECRETARIO[1]}", 202)]),
    # C: assina quem está no quadro (o mesmo miolo do CPF): nada.
    3: (C, "GAMA COMERCIO LTDA", termo(C, "GAMA COMERCIO LTDA", "representada por sua socia administradora, "
                                       "JULIANA PRADO VIEIRA, CPF 000.111.222-33,"),
        [pkcs7("JULIANA PRADO VIEIRA:00011122233", 301), pkcs7(f"{SECRETARIO[0]}:{SECRETARIO[1]}", 302)]),
    # D: o homônimo do procurador assina, só pelo certificado e no fecho; é sócio da D (mesmo miolo): nada. Não
    # pode virar "a mesma pessoa" de A e B, porque o CPF é outro.
    4: (D, "DELTA ENGENHARIA LTDA", termo(D, "DELTA ENGENHARIA LTDA", "com endereco na Rua 10, Setor Oeste,",
                                          fecho=f"{SECRETARIO[0]} CONTRATANTE {HOMONIMO[0]} CONTRATADA"),
        [pkcs7(f"{HOMONIMO[0]}:{HOMONIMO[1]}", 401), pkcs7(f"{SECRETARIO[0]}:{SECRETARIO[1]}", 402)]),
    # E: o texto não diz quem representa a contratada e só o secretário assina: (d).
    5: (E, "EPSILON LIMPEZA LTDA", termo(E, "EPSILON LIMPEZA LTDA", "com endereco na Avenida Goias, Centro,"),
        [pkcs7(f"{SECRETARIO[0]}:{SECRETARIO[1]}", 502)]),
    # F: a lista de documentos do PNCP responde vazia: (e).
    6: (F, "ZETA TRANSPORTES LTDA", None, []),
    # G: o PDF é imagem (sem texto): falha de leitura em cinza, nunca palpite.
    7: (G, "ETA ALIMENTOS LTDA", ["CONTRATO"], []),
}

QSA = {
    A: [("RODRIGO ALFA NETO", "***111999**", "Socio-Administrador")],
    B: [("MARIA SOUZA LIMA", "***333444**", "Socio-Administrador")],
    C: [("JULIANA PRADO VIEIRA", "***111222**", "Socio-Administrador")],
    D: [(HOMONIMO[0], "***999888**", "Socio-Administrador")],
    E: [("LUCAS EPSILON COSTA", "***777666**", "Administrador")],
    F: [("ANA ZETA REIS", "***121212**", "Socio-Administrador")],
    G: [("BRUNO ETA SALES", "***343434**", "Socio-Administrador")],
}


def _banco(tmp_path) -> historico.Banco:
    b = historico.Banco(tmp_path / "h.db")
    cnpj_rf.preparar(b.con)
    for n, (cnpj, razao, _t, _a) in CONTRATOS.items():
        b.inserir("contratos_pncp", {"pncp_id": _cid(n), "mes": "2025-04", "data_assinatura": "2025-04-10",
                                     "orgao_cnpj": ORGAO, "orgao": "MUNICIPIO DE GOIANIA", "fornecedor_ni": cnpj,
                                     "fornecedor": razao, "objeto": "Servicos", "valor_global": 1000.0 * n})
        b.inserir("cnpj_empresas", {"cnpj": cnpj, "cnpj_basico": cnpj[:8], "razao": razao, "natureza": "2062",
                                    "fonte": "receita", "data_base": "2026-11"})
        for nome, cpf, quali in QSA[cnpj]:
            b.inserir("cnpj_socios", {"cnpj": cnpj, "nome": nome, "cpf_cnpj": cpf, "identificador": "2",
                                      "qualificacao": quali, "fonte": "receita", "data_base": "2026-11"})
    # Um contrato de 2023 fica fora do escopo (R-01): não é listado.
    b.inserir("contratos_pncp", {"pncp_id": f"{ORGAO}-2-000099/2023", "mes": "2023-05", "data_assinatura":
                                 "2023-05-02", "orgao_cnpj": ORGAO, "orgao": "MUNICIPIO DE GOIANIA",
                                 "fornecedor_ni": A, "fornecedor": "ALFA OBRAS LTDA", "valor_global": 9.0})
    b.con.commit()
    return b


def _respostas() -> dict[str, tuple[int, bytes]]:
    r = {}
    for n, (_c, _r, texto, assin) in CONTRATOS.items():
        lista = pa.url_lista(_cid(n))
        if texto is None:
            r[lista] = (200, b"[]")
            continue
        r[lista] = (200, json.dumps([
            {"sequencialDocumento": 1, "tipoDocumentoNome": "Contrato", "titulo": f"Contrato {n}",
             "url": "https://exemplo.invalido/nao-seguir", "dataPublicacaoPncp": "2025-04-11T10:00:00",
             "statusAtivo": True},
            {"sequencialDocumento": 2, "tipoDocumentoNome": "Termo de Referencia", "titulo": "TR anexo",
             "statusAtivo": True}]).encode())
        r[pa.url_arquivo(_cid(n), 1)] = (200, pdf(texto, assin))
    return r


@pytest.fixture()
def sem_rede(monkeypatch):
    def proibido(*a, **k):
        raise AssertionError("a trava não pode sair para a rede")
    monkeypatch.setattr(urllib.request, "urlopen", proibido)


@pytest.fixture()
def coletado(tmp_path, sem_rede):
    b = _banco(tmp_path)
    respostas, chamadas = _respostas(), []

    def ler(url, tempo=60, cabecalhos=None, **_):
        chamadas.append(url)
        if url in respostas:
            codigo, corpo = respostas[url]
            return base.Leitura(True, url, corpo, http=codigo)
        return base.Leitura(False, url, b'{"message": "erro"}', http=500, erro="HTTP 500")

    rid = rastreio.abrir_rodada(b.con, [pa.MOTOR], "teste")
    ctx = historico.Contexto(b, ["2025-04"], HOJE, ler_url=ler, dormir=lambda s: None, pausa=0)
    resumo = pa.motor(ctx)
    rastreio.fechar_rodada(b.con, rid)
    b.con.commit()
    yield b, resumo, chamadas, tmp_path
    b.fechar()


# --- O coletor --------------------------------------------------------------------------------------

def test_certificado_icp_brasil_le_nome_e_cpf_do_cn():
    a = pa.signatario_do_pkcs7(pkcs7("FULANA DE TAL SOUZA:12345678901"))
    assert (a["nome"], a["cpf"], a["cnpj"], a["erro"]) == ("FULANA DE TAL SOUZA", "12345678901", "", "")
    # e-CNPJ: o CNPJ no CN e o responsável no SAN (OID 2.16.76.1.3.2 e 3.4: nascimento + CPF)
    e = pa.signatario_do_pkcs7(pkcs7("ALFA OBRAS LTDA:11111111000111", outros={
        "2.16.76.1.3.2": "RODRIGO ALFA NETO", "2.16.76.1.3.4": "01011980" + "55511199900" + "0" * 30}))
    assert e["cnpj"] == A and e["responsavel"] == "RODRIGO ALFA NETO" and e["responsavel_cpf"] == "55511199900"
    assert pa.signatario_do_pkcs7(b"lixo")["erro"]                        # ilegível: erro, nunca palpite
    assert pa.ler_cn("SEM CPF") == ("SEM CPF", "", "")


def test_coletor_lista_baixa_so_o_termo_e_guarda_texto_assinantes_e_hash(coletado):
    b, resumo, chamadas, tmp_path = coletado
    assert resumo["contratos"] == 7 and resumo["listados"] == 7
    assert not [u for u in chamadas if "/2023/" in u]                   # fora do escopo 2024 a 2026
    assert not [u for u in chamadas if "exemplo.invalido" in u]         # o endereço da resposta não é seguido
    linhas = {(r[0], r[1]): r[2:] for r in b.con.execute(
        "SELECT contrato_id, sequencial_documento, situacao, sha256, assinaturas, url FROM pncp_arquivos")}
    assert linhas[(_cid(1), 2)][0] == pa.FORA_DO_ALVO                     # o termo de referência não é baixado
    sit, sha, assin, url = linhas[(_cid(1), 1)]
    assert sit == pa.LIDO and url == pa.url_arquivo(_cid(1), 1)
    corpo = _respostas()[url][1]
    import hashlib
    assert sha == hashlib.sha256(corpo).hexdigest()
    assert (tmp_path / "pncp_arquivos" / f"{sha}.pdf").exists()          # o PDF ao lado do banco, pelo hash
    nomes = {(a["nome"], a["cpf"]) for a in json.loads(assin)}
    assert nomes == {PROCURADOR, SECRETARIO}
    sit, motivo = b.con.execute("SELECT situacao, motivo FROM pncp_arquivos WHERE contrato_id = ? AND "
                                "sequencial_documento = 1", (_cid(7),)).fetchone()
    assert sit == pa.TEXTO_NAO_EXTRAIDO and "OCR" in motivo
    assert b.con.execute("SELECT documentos FROM pncp_arquivos_listas WHERE contrato_id = ?",
                         (_cid(6),)).fetchone() == (0,)
    # Cada registro novo tem o seu hash no formato do rastreio (o selo do banco).
    assert rastreio.verificar(b.con)["integro"]


def test_coletor_continua_de_onde_parou_e_nao_baixa_de_novo(coletado):
    b, _r, chamadas, _p = coletado
    antes = len(chamadas)

    def ler(url, **_):
        chamadas.append(url)
        return base.Leitura(False, url, b"", http=500, erro="HTTP 500")
    ctx = historico.Contexto(b, ["2025-04"], HOJE, ler_url=ler, dormir=lambda s: None, pausa=0)
    resumo = pa.motor(ctx)
    assert resumo["listados"] == 0 and resumo["baixados"] == 0 and len(chamadas) == antes


def test_download_que_falha_fica_como_falha_de_leitura_e_e_refeito(tmp_path, sem_rede):
    b = _banco(tmp_path)
    respostas = _respostas()

    def ler(url, **_):
        if url == pa.url_arquivo(_cid(1), 1):
            return base.Leitura(False, url, b"", http=503, erro="HTTP 503")
        codigo, corpo = respostas.get(url, (500, b""))
        return base.Leitura(codigo == 200, url, corpo, http=codigo)
    ctx = historico.Contexto(b, ["2025-04"], HOJE, ler_url=ler, dormir=lambda s: None, pausa=0, disjuntor=99)
    pa.motor(ctx)
    assert b.con.execute("SELECT situacao FROM pncp_arquivos WHERE contrato_id = ? AND sequencial_documento = 1",
                         (_cid(1),)).fetchone() == (pa.FALHA_LEITURA,)
    ctx = historico.Contexto(b, ["2025-04"], HOJE, ler_url=lambda url, **_: base.Leitura(
        True, url, respostas[url][1], http=200), dormir=lambda s: None, pausa=0)
    pa.motor(ctx)
    assert b.con.execute("SELECT situacao FROM pncp_arquivos WHERE contrato_id = ? AND sequencial_documento = 1",
                         (_cid(1),)).fetchone() == (pa.LIDO,)
    b.fechar()


# --- A conferência ----------------------------------------------------------------------------------

def _conf(coletado):
    return pr.conferir(coletado[0].con)


def _de(conf, tipo):
    return [a for a in conf.achados if a.tipo == tipo]


def test_assinante_fora_do_quadro_e_apontado_com_fonte_e_hash(coletado):
    conf = _conf(coletado)
    fora = {a.dados["cnpj"]: a for a in _de(conf, "assinante_fora_do_qsa")}
    assert set(fora) == {A, B}, {k: v.descricao for k, v in fora.items()}
    a = fora[A]
    assert a.dados["pessoa"]["nome"] == PROCURADOR[0] and "987.654.321-00" in a.descricao   # sem máscara (P-01)
    assert "procurador" in a.dados["pessoa"]["qualidade"].lower()
    f = pr.ficha(a)
    assert f.custodia and f.custodia[0].url == pa.url_arquivo(_cid(1), 1) and len(f.custodia[0].sha256) == 64
    assert f.custodia[0].registro and len(f.hash_achado) == 64
    assert f.verificacao is Verificacao.INDICIARIO                       # indício a conferir, nunca acusação
    assert "Lei de Acesso" in f.providencia and "procuração" in f.providencia
    assert "não acusação" in f.como_esta


def test_socio_do_quadro_que_assina_nao_e_apontado(coletado):
    conf = _conf(coletado)
    apontados = {a.dados["cnpj"] for a in conf.achados if a.tipo in ("assinante_fora_do_qsa", "sem_representante")}
    assert C not in apontados and D not in apontados
    # O secretário assina todos os contratos pelo Município e não é representante de ninguém.
    assert not [a for a in conf.achados if SECRETARIO[0] in json.dumps(a.dados.get("pessoa") or {})]


def test_contrato_que_cita_procuracao_e_apontado(coletado):
    cita = _de(_conf(coletado), "cita_procuracao")
    assert [a.dados["cnpj"] for a in cita] == [A]
    assert "procurador" in cita[0].dados["trecho"].lower()


def test_mesma_pessoa_em_empresas_diferentes_pelo_nome_e_miolo_do_cpf(coletado):
    mesmo = _de(_conf(coletado), "mesmo_representante")
    assert len(mesmo) == 1
    assert set(mesmo[0].dados["cnpjs"]) == {A, B}                        # o homônimo da D fica de fora
    assert mesmo[0].dados["pessoa"]["chave"] == f"PF:{PROCURADOR[0]}|654321"


def test_homonimo_com_outro_miolo_do_cpf_nao_casa():
    quadro = [pr.Pessoa(PROCURADOR[0], "***999888**", "Socio-Administrador")]
    mesmo_cpf = pr.Representante(PROCURADOR[0], "12399988877")
    outro_cpf = pr.Representante(PROCURADOR[0], PROCURADOR[1])
    assert pr.no_quadro(mesmo_cpf, quadro) == (quadro[0], False)
    assert pr.no_quadro(outro_cpf, quadro) == (None, False)            # homônimo: não é a pessoa do quadro
    assert pr.chave_pessoa(*HOMONIMO) != pr.chave_pessoa(*PROCURADOR)
    assert pr.chave_pessoa(PROCURADOR[0], "") is None                   # o nome sozinho nunca é chave
    # Sem CPF de um dos lados, casa só pelo nome e a ficha diz que é coincidência de nome.
    assert pr.no_quadro(pr.Representante(PROCURADOR[0], ""), quadro) == (quadro[0], True)


def test_contrato_sem_representante_da_contratada(coletado):
    sem = _de(_conf(coletado), "sem_representante")
    assert [a.dados["cnpj"] for a in sem] == [E]
    assert "89" in pr.ficha(sem[0]).norma


def test_contrato_sem_documento_no_pncp(coletado):
    sem = _de(_conf(coletado), "sem_documento")
    assert [a.dados["cnpj"] for a in sem] == [F]
    f = pr.ficha(sem[0])
    assert f.verificacao is Verificacao.INCONCLUSIVO and f.custodia[0].url == pa.url_lista(_cid(6))


def test_pdf_sem_texto_e_falha_de_leitura_em_cinza_nunca_palpite(coletado):
    conf = _conf(coletado)
    assert [f["contrato"] for f in conf.falhas] == [_cid(7)]
    assert not [a for a in conf.achados if a.dados.get("cnpj") == G]
    sis = [f for f in conf.fichas() if f.codigo == "SIS-PROCURACOES-LEITURA"]
    assert sis and sis[0].verificacao is Verificacao.INCONCLUSIVO


def test_oficio_da_lei_de_acesso_pede_a_copia_da_procuracao(coletado, tmp_path):
    conf = _conf(coletado)
    oficios = conf.oficios()
    assert oficios
    texto = "\n".join(o.texto(hoje=HOJE) for o in oficios)
    assert "procuração" in texto and _cid(1) in texto and "89, § 1º" in texto
    arquivos = pr.gravar(conf, tmp_path / "saida", hoje=HOJE)
    dados = json.loads(arquivos[0].read_text(encoding="utf-8"))
    assert dados["por_tipo"]["assinante_fora_do_qsa"] == 2
    assert all(len(i["hash"]) == 64 and i["documentos"] for i in dados["indicios"])


def test_sem_coleta_a_conferencia_diz_que_nao_foi_feita(tmp_path):
    b = historico.Banco(tmp_path / "h.db")
    try:
        conf = pr.conferir(b.con)
        assert not conf.achados and conf.cobertura.get("coleta_nao_feita")
    finally:
        b.fechar()


def test_leitura_do_texto_nos_dois_jeitos_de_qualificar():
    for rotulo_antes in (False, True):
        linhas = termo(A, "ALFA OBRAS LTDA", "neste ato representada por sua socia, Sra. ANA PAULA REIS, CPF "
                                             "123.456.789-01,", rotulo_antes=rotulo_antes)
        r = pa.recortes("\n".join(linhas), A, "ALFA OBRAS LTDA")
        contratante, contratada = pr.partes_do_texto(r["qualificacao"], r["ancora"])
        assert SECRETARIO[0] in contratante and SECRETARIO[0] not in contratada
        reps = pr.representantes_no_texto(contratada)
        assert [(x.nome, x.cpf) for x in reps] == [("ANA PAULA REIS", "123.456.789-01")], rotulo_antes
    assert pr.menciona_procuracao("representado pelo Procurador-Geral do Municipio") == ""


# --- A tela das empresas ------------------------------------------------------------------------------

def test_painel_das_empresas_mostra_os_indicios_com_fonte_e_hash(coletado, tmp_path):
    from test_telas import _dados, _desenhar
    from onisciente.telas import entradas as ent
    from onisciente.telas import gerar
    b, *_ = coletado
    entrada = {"gerado_em": HOJE.isoformat(), **ent.procuracoes(b.con)}
    assert entrada["situacao"] == "dado" and entrada["por_tipo"]["mesmo_representante"] == 1
    b.con.commit()
    site = tmp_path / "site"
    gerar(site, banco=b.caminho, hoje=HOJE, entradas={"procuracoes": json.loads(json.dumps(entrada))})
    d = _dados(site / "empresas.html")["d-tela"]
    pq = d["procuracoes"]
    assert {i["tipo"] for i in pq["indicios"]} == set(pr.TITULOS)
    fontes = _dados(site / "empresas.html")["d-fontes"]
    for i in pq["indicios"]:
        assert len(i["hash"]) == 64 and i["fonte"] in fontes
    um = next(i for i in pq["indicios"] if i["tipo"] == "assinante_fora_do_qsa")
    f = fontes[um["fonte"]]
    assert f["u"].startswith(pa.PNCP_API) and len(f["h"]) == 64 and len(f["hr"]) == 64   # endereço, arquivo e registro
    tela = _desenhar(site / "empresas.html", "2025-04|")["2025-04|"]
    assert not tela["erros"], tela["erros"]
    html = tela["tela"]
    assert "Quem assina pela empresa" in html and PROCURADOR[0] in html and um["hash"][:12] in html
    assert "1 documento(s) sem texto" in html                            # a falha de leitura, em cinza
    assert "—" not in html


def test_painel_sem_coleta_mostra_cinza(tmp_path):
    from test_telas import _desenhar
    from onisciente.telas import entradas as ent
    from onisciente.telas import gerar
    b = _banco(tmp_path)
    entrada = {"gerado_em": HOJE.isoformat(), **ent.procuracoes(b.con)}
    assert entrada["situacao"] == "coleta_nao_feita"
    b.con.commit()
    site = tmp_path / "site"
    gerar(site, banco=b.caminho, hoje=HOJE, entradas={"procuracoes": entrada})
    html = _desenhar(site / "empresas.html", "2025-04|")["2025-04|"]["tela"]
    assert "Coleta ainda não feita: documentos dos contratos no PNCP" in html
    b.fechar()


def test_propostas_de_requisitos_da_frente_q_tem_trava_que_existe():
    import yaml
    from onisciente import RAIZ, requisitos
    itens = yaml.safe_load((RAIZ / "config" / "requisitos_propostas" / "q-procuracoes.yml").read_text(encoding="utf-8"))
    assert itens and not requisitos.problemas(itens, desde=270, contigua=False)
    for i in itens:
        assert i["situacao"] != "cumprido" or i.get("trava"), i["id"]          # cumprido só com trava
    # Decisão G-01 do titular (24/12/2026): nenhuma consulta paga. Antes esta trava exigia o 277 "ausente", fora do
    # alcance automático, à espera da certidão paga da JUCEG; agora nenhuma proposta pode pedir consulta paga.
    from testes.test_gratuidade import PAGAS
    assert not any(PAGAS.search(str(i.get(k) or "")) for i in itens for k in ("requisito", "falta"))
