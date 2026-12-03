"""Motor dos documentos dos contratos no PNCP: o termo assinado, quem o assinou e quem representa a contratada.

Pedido da titular de 01/12/2026: "Veja se tem como validar se existem procurações de administrador de alguma
destas empresas". Não há índice público e gratuito de procurações (relatorios/onisciente/
procuracoes_viabilidade.md). O que se lê sem login é o documento do contrato no PNCP, e a Lei 14.133/21,
Artigo 89, § 1º, manda o contrato nomear os representantes das partes. Este motor lê esse documento.

Para cada contrato do banco (``contratos_pncp``) assinado de 2024 a 2026 (decisão do usuário de 28/11/2026,
R-01: "Quero somente dados de 2024, 2025 e 2026"):

1. lista os documentos: ``GET https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/contratos/{ano}/{sequencial}/arquivos``;
2. baixa cada documento do termo (contrato, aditivo, apostilamento, rescisão, procuração):
   ``GET …/arquivos/{sequencialDocumento}``. O endereço é sempre montado aqui, com o CNPJ, o ano e os
   sequenciais; o endereço que a resposta traz é só guardado, nunca seguido;
3. guarda o arquivo no disco (``dados/onisciente/pncp_arquivos/<sha256>.pdf``, fora do git, como todo PDF do
   projeto: a prova é o par SHA-256 e endereço oficial) e, no banco, o hash, o recorte do texto que qualifica
   as partes, o fecho (onde ficam as assinaturas), os trechos que falam de procuração e os assinantes lidos
   dos certificados digitais embutidos no PDF (ICP-Brasil: o campo CN traz "NOME:CPF"; o e-CNPJ traz o CNPJ e
   o responsável).

Toda chamada passa pelo ``ctx.ler`` (espera em 429 e 5xx, disjuntor, registro em ``coletas`` com o SHA-256 da
resposta). O motor continua de onde parou: o contrato cuja lista já respondeu não é listado de novo, e o
documento que falhou é baixado de novo na rodada seguinte.

Texto que não sai do PDF (imagem digitalizada, sem OCR no robô) fica ``texto_nao_extraido``: é falha de
leitura do próprio sistema (cinza), nunca palpite e nunca culpa do Município. O dado fica como a fonte
publica (decisão P-01): nome e CPF do representante como estão no documento.

Para registrar no ``historico.py``::

    ESQUEMA += pncp_arquivos.ESQUEMA
    MOTORES += ("pncp_arquivos",); TEMPO_DO_MOTOR["pncp_arquivos"] = pncp_arquivos.TEMPO
    TABELAS_DO_MOTOR["pncp_arquivos"] = pncp_arquivos.TABELAS_DO_MOTOR
    chamadas["pncp_arquivos"] = lambda: pncp_arquivos.motor(ctx)
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .. import RAIZ

MOTOR = "pncp_arquivos"
TEMPO = 30                     # minutos por rodada; o resto fica para a rodada seguinte
PNCP_API = "https://pncp.gov.br/api/pncp/v1/"
PASTA = RAIZ / "dados" / "onisciente" / "pncp_arquivos"   # a do banco real; ao lado de outro banco, a dele
ESCOPO = (2024, 2026)          # decisão do usuário de 28/11/2026 (R-01): só 2024, 2025 e 2026
MAIOR_ARQUIVO = 30 * 1024 * 1024
MINIMO_DE_TEXTO = 200          # menos que isso é carimbo ou página digitalizada: texto não extraído
PAGINAS_LIDAS = (40, 10)       # num PDF longo, as 40 primeiras e as 10 últimas páginas
DEPOIS_DA_ANCORA = 1100        # o banco guarda recortes, não o texto inteiro (o banco tem limite de tamanho):
FECHO = 1200                   # a qualificação até 1.100 caracteres depois do CNPJ da contratada e o fecho

# O que cada situação de documento quer dizer (a conferência e a tela usam as mesmas palavras).
LIDO = "lido"
TEXTO_NAO_EXTRAIDO = "texto_nao_extraido"   # falha de leitura do sistema (cinza)
FALHA_LEITURA = "falha_leitura"             # o download falhou (refeito na rodada seguinte)
PENDENTE = "pendente"                       # listado, ainda não baixado
FORA_DO_ALVO = "fora_do_alvo"               # tipo de documento que não é o termo (não baixado)
INATIVO = "inativo"                         # retirado pelo órgão no PNCP (a lista diz statusAtivo false)

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pncp_arquivos_listas (contrato_id TEXT PRIMARY KEY, orgao_cnpj TEXT, ano INTEGER,
    sequencial INTEGER, url TEXT, http INTEGER, documentos INTEGER, sha256 TEXT, quando TEXT);
CREATE TABLE IF NOT EXISTS pncp_arquivos (contrato_id TEXT, sequencial_documento INTEGER, tipo TEXT, titulo TEXT,
    data_publicacao TEXT, url TEXT, url_informada TEXT, situacao TEXT, motivo TEXT, sha256 TEXT, bytes INTEGER,
    formato TEXT, paginas INTEGER, texto_caracteres INTEGER, texto_sha256 TEXT, qualificacao TEXT,
    ancora INTEGER, fecho TEXT, trechos_procuracao TEXT, assinaturas TEXT, quando TEXT,
    PRIMARY KEY (contrato_id, sequencial_documento));
"""
# No --somar, só as coletas que falharam saem: as listas e os documentos lidos ficam (o motor continua).
TABELAS_DO_MOTOR = [("coletas", f"motor = '{MOTOR}' AND ok = 0")]

# Documentos do termo: o que nomeia as partes e os representantes (e a procuração, se o órgão a publicou).
TIPOS_DO_TERMO = re.compile(r"CONTRAT|ADITIV|APOSTIL|RESCIS|TERMO|PROCURA|SUBSTABELEC|ATA DE REGISTRO", re.I)


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sem_acento(t: str) -> str:
    """Maiúsculas sem acento, caractere a caractere (o comprimento não muda: as posições valem no original)."""
    return "".join((unicodedata.normalize("NFKD", c)[:1] or c) for c in t).upper()


def preparar(con) -> None:
    con.executescript(ESQUEMA)


# --- Endereços ----------------------------------------------------------------------------------

def id_do_contrato(contrato_id: str) -> tuple[str, int, int] | None:
    """``04973965000111-2-000043/2024`` vira (cnpj, ano, sequencial)."""
    m = re.fullmatch(r"(\d{14})-\d-(\d+)/(\d{4})", str(contrato_id or ""))
    return (m.group(1), int(m.group(3)), int(m.group(2))) if m else None


def url_lista(contrato_id: str) -> str | None:
    p = id_do_contrato(contrato_id)
    return f"{PNCP_API}orgaos/{p[0]}/contratos/{p[1]}/{p[2]}/arquivos" if p else None


def url_arquivo(contrato_id: str, sequencial_documento: int) -> str | None:
    base = url_lista(contrato_id)
    return f"{base}/{int(sequencial_documento)}" if base else None


FORA_DO_TERMO = re.compile(r"TERMO\s+DE\s+REFER|ESTUDO\s+T[EÉ]CNICO|EDITAL|NOTA\s+DE\s+EMPENHO", re.I)


def do_termo(tipo: str, titulo: str) -> bool:
    """O termo do contrato e o que muda ou explica quem assina (aditivo, apostila, rescisão, procuração); o termo
    de referência, o estudo técnico, o edital e a nota de empenho não nomeiam o representante e não são baixados,
    a não ser que o título fale em procuração."""
    texto = f"{tipo or ''} {titulo or ''}"
    if re.search(r"PROCURA|SUBSTABELEC", _sem_acento(texto)):
        return True
    return bool(TIPOS_DO_TERMO.search(texto)) and not FORA_DO_TERMO.search(_sem_acento(texto))


# --- Contratos do escopo ------------------------------------------------------------------------

@dataclass(frozen=True)
class ContratoAlvo:
    id: str
    mes: str
    fornecedor_ni: str
    fornecedor: str
    valor: float


def contratos_no_escopo(con, escopo: tuple[int, int] = ESCOPO) -> list[ContratoAlvo]:
    """Os contratos de 2024 a 2026 (pela data de assinatura, ou pelo mês da coleta), os maiores primeiro."""
    try:
        linhas = con.execute(
            "SELECT pncp_id, COALESCE(data_assinatura, mes, ''), COALESCE(mes, ''), COALESCE(fornecedor_ni, ''), "
            "COALESCE(fornecedor, ''), COALESCE(valor_global, 0) FROM contratos_pncp").fetchall()
    except Exception:  # noqa: BLE001 (banco sem o motor do PNCP)
        return []
    saida = []
    for pid, data, mes, ni, forn, valor in linhas:
        ano = str(data or mes)[:4]
        if not (ano.isdigit() and escopo[0] <= int(ano) <= escopo[1]) or not id_do_contrato(pid):
            continue
        saida.append(ContratoAlvo(pid, (mes or str(data))[:7], re.sub(r"\D", "", ni), forn, float(valor or 0)))
    return sorted(saida, key=lambda c: (-c.valor, c.id))


# --- Leitura do PDF: texto e assinaturas ----------------------------------------------------------

@dataclass
class Extracao:
    formato: str = ""
    paginas: int = 0
    texto: str = ""
    assinaturas: list | None = None
    erro: str = ""


def extrair(conteudo: bytes) -> Extracao:
    """O texto e as assinaturas digitais de um PDF (ou dos PDFs de um zip). Nunca levanta exceção."""
    if conteudo[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
                nomes = [n for n in z.namelist() if n.lower().endswith(".pdf")][:5]
                partes = [extrair(z.read(n)) for n in nomes if z.getinfo(n).file_size <= MAIOR_ARQUIVO]
        except (zipfile.BadZipFile, OSError, RuntimeError) as e:
            return Extracao("zip", erro=f"zip ilegível: {type(e).__name__}")
        if not partes:
            return Extracao("zip", erro="zip sem PDF dentro")
        return Extracao("zip", sum(p.paginas for p in partes), "\n".join(p.texto for p in partes if p.texto),
                        [a for p in partes for a in (p.assinaturas or [])],
                        "; ".join(p.erro for p in partes if p.erro))
    if b"%PDF" not in conteudo[:1024]:
        return Extracao("desconhecido", erro="o arquivo não é PDF nem zip")
    try:
        from pypdf import PdfReader
    except ImportError:
        return Extracao("pdf", erro="pypdf não instalado no robô: texto não extraído")
    try:
        leitor = PdfReader(io.BytesIO(conteudo), strict=False)
        if leitor.is_encrypted:
            try:
                leitor.decrypt("")
            except Exception:  # noqa: BLE001
                return Extracao("pdf", erro="PDF protegido por senha")
        n = len(leitor.pages)
        primeiras, ultimas = PAGINAS_LIDAS
        indices = list(range(n)) if n <= primeiras + ultimas else [*range(primeiras), *range(n - ultimas, n)]
        textos = []
        for i in indices:
            try:
                textos.append(leitor.pages[i].extract_text() or "")
            except Exception:  # noqa: BLE001 (uma página ruim não derruba o documento)
                textos.append("")
        assinaturas = assinaturas_do_pdf(leitor)
    except Exception as e:  # noqa: BLE001 (PDF malformado: falha de leitura, nunca palpite)
        return Extracao("pdf", erro=f"PDF ilegível: {type(e).__name__}: {str(e)[:120]}")
    return Extracao("pdf", n, "\n".join(textos), assinaturas)


def _bytes(obj) -> bytes:
    original = getattr(obj, "original_bytes", None)
    if original is not None:
        return bytes(original)
    if isinstance(obj, (bytes, bytearray)):
        return bytes(obj)
    return str(obj or "").encode("latin-1", "ignore")


def assinaturas_do_pdf(leitor) -> list[dict]:
    """Os campos de assinatura do PDF (``/FT /Sig``) e, de cada um, o signatário do certificado."""
    try:
        raiz = leitor.trailer["/Root"]
        form = raiz.get("/AcroForm")
        campos = list(form.get_object().get("/Fields", [])) if form else []
    except Exception:  # noqa: BLE001
        return []
    saida, pilha, vistos = [], campos, 0
    while pilha and vistos < 500:
        vistos += 1
        try:
            campo = pilha.pop().get_object()
            if "/Kids" in campo:
                pilha.extend(campo["/Kids"])
            if campo.get("/FT") != "/Sig" or "/V" not in campo:
                continue
            v = campo["/V"].get_object()
            assinatura = signatario_do_pkcs7(_bytes(v.get("/Contents", b"")))
            assinatura.update({"campo": str(campo.get("/T") or ""), "nome_no_pdf": str(v.get("/Name") or ""),
                               "data": str(v.get("/M") or "")})
            saida.append(assinatura)
        except Exception:  # noqa: BLE001 (assinatura ilegível: fica de fora, o resto segue)
            continue
    return saida


# --- PKCS#7 / CMS em DER, sem dependência: só o necessário para achar o certificado do signatário ---

OID_CN, OID_SERIAL = "2.5.4.3", "2.5.4.5"
OID_SAN, OID_BASICO = "2.5.29.17", "2.5.29.19"
OID_PF_DADOS, OID_PJ_RESPONSAVEL, OID_PJ_CNPJ, OID_PJ_RESPONSAVEL_DADOS = (
    "2.16.76.1.3.1", "2.16.76.1.3.2", "2.16.76.1.3.3", "2.16.76.1.3.4")


@dataclass
class No:
    tag: int
    valor: bytes
    filhos: list

    @property
    def construido(self) -> bool:
        return bool(self.tag & 0x20)


def der(buf: bytes, *, limite: int = 50000) -> list[No]:
    """Os nós TLV de ``buf`` (DER, e BER de comprimento indefinido), recursivamente."""
    contagem = [0]

    def ler(i: int, fim: int, profundidade: int) -> tuple[list[No], int]:
        nos = []
        while i < fim:
            if fim - i >= 2 and buf[i] == 0 and buf[i + 1] == 0:      # fim do comprimento indefinido
                return nos, i + 2
            contagem[0] += 1
            if contagem[0] > limite or profundidade > 40:
                raise ValueError("estrutura grande demais")
            tag = buf[i]
            i += 1
            if tag & 0x1F == 0x1F:
                while i < fim and buf[i] & 0x80:
                    i += 1
                i += 1
            if i >= fim:
                raise ValueError("TLV cortado")
            n = buf[i]
            i += 1
            if n == 0x80:
                filhos, j = ler(i, fim, profundidade + 1)
                nos.append(No(tag, buf[i:j], filhos))
                i = j
                continue
            if n & 0x80:
                k = n & 0x7F
                if k > 4 or i + k > fim:
                    raise ValueError("comprimento inválido")
                n = int.from_bytes(buf[i:i + k], "big")
                i += k
            if i + n > fim:
                raise ValueError("TLV cortado")
            valor = buf[i:i + n]
            filhos = ler(i, i + n, profundidade + 1)[0] if tag & 0x20 else []
            nos.append(No(tag, valor, filhos))
            i += n
        return nos, i

    return ler(0, len(buf), 0)[0]


def oid(valor: bytes) -> str:
    if not valor:
        return ""
    partes = [valor[0] // 40, valor[0] % 40]
    n = 0
    for b in valor[1:]:
        n = (n << 7) | (b & 0x7F)
        if not b & 0x80:
            partes.append(n)
            n = 0
    return ".".join(map(str, partes))


def _texto(no: No) -> str:
    """O texto de um valor ASN.1 (UTF8, Printable, IA5, T61, BMP ou OCTET STRING com texto)."""
    while no.filhos and no.construido:
        no = no.filhos[0]
    if no.tag == 0x1E:
        return no.valor.decode("utf-16-be", "replace")
    if no.tag == 0x0C:
        return no.valor.decode("utf-8", "replace")
    return no.valor.decode("latin-1", "replace")


def _nome_x500(no: No) -> dict[str, str]:
    """Um Name (SEQUENCE de SET de SEQUENCE {OID, valor}) como {oid: valor}."""
    saida = {}
    for rdn in no.filhos:
        for atv in rdn.filhos:
            if len(atv.filhos) >= 2 and atv.filhos[0].tag == 0x06:
                saida.setdefault(oid(atv.filhos[0].valor), _texto(atv.filhos[1]))
    return saida


def _pares_oid(no: No, saida: dict[str, str]) -> None:
    """Cada OID da árvore com o texto do nó irmão seguinte (os otherName da ICP-Brasil no SAN)."""
    for i, f in enumerate(no.filhos):
        if f.tag == 0x06 and i + 1 < len(no.filhos):
            saida.setdefault(oid(f.valor), _texto(no.filhos[i + 1]))
        if f.filhos:
            _pares_oid(f, saida)


@dataclass
class Certificado:
    serial: bytes
    emissor: dict
    sujeito: dict
    autoridade: bool
    outros: dict


def _certificado(no: No) -> Certificado | None:
    if no.tag != 0x30 or len(no.filhos) < 3 or no.filhos[0].tag != 0x30 or no.filhos[-1].tag != 0x03:
        return None
    tbs = list(no.filhos[0].filhos)
    if tbs and tbs[0].tag == 0xA0:
        tbs = tbs[1:]
    if len(tbs) < 6 or tbs[0].tag != 0x02:
        return None
    serial, emissor, sujeito = tbs[0].valor, _nome_x500(tbs[2]), _nome_x500(tbs[4])
    autoridade, outros = False, {}
    for ext in tbs[6:]:
        if ext.tag != 0xA3 or not ext.filhos:
            continue
        for e in ext.filhos[0].filhos:
            if not e.filhos or e.filhos[0].tag != 0x06:
                continue
            nome, conteudo = oid(e.filhos[0].valor), e.filhos[-1]
            try:
                interno = der(conteudo.valor)
            except ValueError:
                continue
            if nome == OID_BASICO:
                autoridade = any(f.tag == 0x01 and f.valor[:1] not in (b"", b"\x00") for n in interno
                                 for f in n.filhos)
            elif nome == OID_SAN:
                for n in interno:
                    _pares_oid(n, outros)
    return Certificado(serial, emissor, sujeito, autoridade, outros)


def _certificados_e_seriais(nos: list[No]) -> tuple[list[Certificado], list[bytes]]:
    certs: list[Certificado] = []
    seriais: list[bytes] = []
    pilha = list(nos)
    while pilha:
        no = pilha.pop()
        if no.tag == 0xA0 and no.filhos and all(f.tag == 0x30 for f in no.filhos):
            achados = [c for c in (_certificado(f) for f in no.filhos) if c]
            if achados:
                certs.extend(achados)
                continue
        # SignerInfo: SEQUENCE {versão, SEQUENCE {Name, INTEGER serial}, ...}
        if (no.tag == 0x30 and len(no.filhos) >= 4 and no.filhos[0].tag == 0x02 and no.filhos[1].tag == 0x30
                and len(no.filhos[1].filhos) == 2 and no.filhos[1].filhos[1].tag == 0x02
                and no.filhos[1].filhos[0].tag == 0x30):
            seriais.append(no.filhos[1].filhos[1].valor)
        pilha.extend(no.filhos)
    return certs, seriais


def _so_digitos(t: str) -> str:
    return re.sub(r"\D", "", t or "")


def ler_cn(cn: str) -> tuple[str, str, str]:
    """(nome, CPF, CNPJ) do CN da ICP-Brasil: ``NOME:12345678901`` ou ``RAZAO:12345678000199``."""
    m = re.fullmatch(r"\s*(.*?)\s*:\s*(\d{11}|\d{14})\s*", cn or "")
    if not m:
        return (cn or "").strip(), "", ""
    return m.group(1), (m.group(2) if len(m.group(2)) == 11 else ""), (m.group(2) if len(m.group(2)) == 14 else "")


def signatario_do_pkcs7(conteudo: bytes) -> dict:
    """O signatário de uma assinatura PKCS#7/CMS: nome e CPF (pessoa física) ou CNPJ e responsável (e-CNPJ),
    lidos do certificado. O que não estiver no certificado fica vazio; nada é deduzido."""
    vazio = {"nome": "", "cpf": "", "cnpj": "", "responsavel": "", "responsavel_cpf": "", "emissor": "", "erro": ""}
    conteudo = conteudo.rstrip(b"\x00") if conteudo else b""
    if not conteudo:
        return {**vazio, "erro": "assinatura sem conteúdo"}
    try:
        certs, seriais = _certificados_e_seriais(der(conteudo))
    except ValueError as e:
        return {**vazio, "erro": f"PKCS#7 ilegível: {e}"}
    if not certs:
        return {**vazio, "erro": "nenhum certificado na assinatura"}
    do_signatario = [c for c in certs if c.serial in seriais]
    folhas = [c for c in certs if not c.autoridade]
    emissores = {c.emissor.get(OID_CN) for c in certs}
    escolhido = (do_signatario or [c for c in folhas if c.sujeito.get(OID_CN) not in emissores] or folhas
                 or certs)[0]
    nome, cpf, cnpj = ler_cn(escolhido.sujeito.get(OID_CN, ""))
    serial_attr = _so_digitos(escolhido.sujeito.get(OID_SERIAL, ""))
    if not cpf and len(serial_attr) == 11:
        cpf = serial_attr
    dados_pf = _so_digitos(escolhido.outros.get(OID_PF_DADOS, ""))
    if not cpf and len(dados_pf) >= 19:
        cpf = dados_pf[8:19]
    if not cnpj and len(_so_digitos(escolhido.outros.get(OID_PJ_CNPJ, ""))) == 14:
        cnpj = _so_digitos(escolhido.outros[OID_PJ_CNPJ])
    resp_dados = _so_digitos(escolhido.outros.get(OID_PJ_RESPONSAVEL_DADOS, ""))
    return {**vazio, "nome": nome, "cpf": cpf if cpf != "0" * 11 else "", "cnpj": cnpj,
            "responsavel": (escolhido.outros.get(OID_PJ_RESPONSAVEL) or "").strip(),
            "responsavel_cpf": resp_dados[8:19] if len(resp_dados) >= 19 and resp_dados[8:19] != "0" * 11 else "",
            "emissor": escolhido.emissor.get(OID_CN, "")}


# --- Recortes do texto (o banco guarda o que a conferência precisa, não o PDF inteiro) ------------

PROCURACAO = re.compile(r"PROCURA[CÇ][AÃ]O|PROCURADOR|OUTORGAD|SUBSTABELEC", re.I)


def ancora_da_contratada(texto: str, cnpj: str, razao: str) -> int:
    """Onde o texto qualifica a contratada: o CNPJ dela (com ou sem pontuação); sem o CNPJ, a razão social."""
    if len(cnpj) == 14:
        p = r"\D?".join([cnpj[:2], cnpj[2:5], cnpj[5:8], cnpj[8:12], cnpj[12:]])
        m = re.search(rf"(?<!\d){p}(?!\d)", texto)
        if m:
            return m.start()
    palavras = [p for p in re.findall(r"[A-Z0-9]+", _sem_acento(razao or ""))
                if len(p) >= 3 and p not in {"LTDA", "EIRELI", "EPP", "ME", "S/A", "SA", "CIA"}][:3]
    if len(palavras) >= 2:
        m = re.search(r"\W+".join(map(re.escape, palavras)), _sem_acento(texto))
        if m:
            return m.start()
    return -1


def recortes(texto: str, cnpj: str, razao: str) -> dict:
    """A qualificação das partes (do começo até depois da contratada), o fecho e os trechos de procuração."""
    t = re.sub(r"[ \t\r\f\v]+", " ", texto or "")
    t = re.sub(r"\s*\n\s*", "\n", t).strip()
    a = ancora_da_contratada(t, cnpj, razao)
    if a < 0:
        qualificacao, ancora, guardados = t[:3000], -1, [(0, 3000)]
    elif a < 2500:
        qualificacao, ancora, guardados = t[:a + DEPOIS_DA_ANCORA], a, [(0, a + DEPOIS_DA_ANCORA)]
    else:
        inicio = t[:1800] + " [...] "
        qualificacao, ancora = inicio + t[a - 300:a + DEPOIS_DA_ANCORA], len(inicio) + 300
        guardados = [(0, 1800), (a - 300, a + DEPOIS_DA_ANCORA)]
    fecho = t[-FECHO:] if len(t) > len(qualificacao) else ""
    if fecho:
        guardados.append((len(t) - len(fecho), len(t)))
    trechos: list[dict] = []
    for m in PROCURACAO.finditer(t):
        if any(i <= m.start() < f for i, f in guardados):
            continue                       # já está na qualificação ou no fecho
        if trechos and m.start() - trechos[-1]["pos"] < 300:
            continue
        trechos.append({"pos": m.start(), "texto": t[max(0, m.start() - 250):m.end() + 250]})
        if len(trechos) >= 5:
            break
    return {"qualificacao": qualificacao, "ancora": ancora, "fecho": fecho, "trechos": trechos,
            "caracteres": len(t), "sha256": hashlib.sha256(t.encode("utf-8")).hexdigest()}


# --- O motor --------------------------------------------------------------------------------------

def _anotar(ctx, alvo: str, url: str, mes: str, erro: str, conteudo: bytes = b"") -> None:
    """Falha que não é de rede (formato), junto das chamadas, com o hash da resposta que a causou."""
    ctx.banco.inserir("coletas", {
        "motor": MOTOR, "alvo": alvo[:80], "mes": mes, "url": url, "ok": 0, "http": None, "erro": erro[:300],
        "tentativas": 0, "segundos": 0, "bytes": len(conteudo),
        "sha256": hashlib.sha256(conteudo).hexdigest() if conteudo else None, "quando": _agora()})


def _json(conteudo: bytes):
    try:
        return json.loads(conteudo.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None


def _nenhum(leitura) -> bool:
    """A lista respondeu que não há documento: 204, ou 404 com a mensagem "Nenhum ... encontrado"."""
    if leitura.http == 204:
        return True
    return leitura.http == 404 and b"encontrad" in (leitura.conteudo or b"").lower()


def listar(ctx, c: ContratoAlvo) -> bool:
    """Lê a lista de documentos do contrato. True quando a fonte respondeu (com ou sem documento)."""
    con, url = ctx.banco.con, url_lista(c.id)
    leitura = ctx.ler(MOTOR, f"lista {c.id}", url, mes=c.mes, tempo=60)
    sha = hashlib.sha256(leitura.conteudo or b"").hexdigest()
    if not leitura.ok and not _nenhum(leitura):
        return False
    itens = [] if _nenhum(leitura) or not (leitura.conteudo or b"").strip() else _json(leitura.conteudo)
    if isinstance(itens, dict):
        itens = itens.get("data") or itens.get("documentos") or itens.get("items")
    if not isinstance(itens, list):
        _anotar(ctx, f"lista {c.id}", url, c.mes, "formato: a lista de documentos não é uma lista JSON",
                leitura.conteudo)
        return False
    p = id_do_contrato(c.id)
    for d in itens:
        if not isinstance(d, dict):
            continue
        try:
            n = int(d.get("sequencialDocumento"))
        except (TypeError, ValueError):
            continue
        tipo, titulo = str(d.get("tipoDocumentoNome") or ""), str(d.get("titulo") or "")
        situacao = (INATIVO if d.get("statusAtivo") is False else PENDENTE if do_termo(tipo, titulo)
                    else FORA_DO_ALVO)
        antigo = con.execute("SELECT situacao FROM pncp_arquivos WHERE contrato_id = ? AND sequencial_documento = ?",
                             (c.id, n)).fetchone()
        if antigo and antigo[0] in (LIDO, TEXTO_NAO_EXTRAIDO) and situacao == PENDENTE:
            continue                     # já lido numa rodada anterior: não se baixa de novo
        ctx.banco.inserir("pncp_arquivos", {
            "contrato_id": c.id, "sequencial_documento": n, "tipo": tipo, "titulo": titulo,
            "data_publicacao": str(d.get("dataPublicacaoPncp") or "") or None,
            "url": url_arquivo(c.id, n), "url_informada": str(d.get("url") or d.get("uri") or "") or None,
            "situacao": situacao, "quando": _agora()})
    ctx.banco.inserir("pncp_arquivos_listas", {
        "contrato_id": c.id, "orgao_cnpj": p[0], "ano": p[1], "sequencial": p[2], "url": url,
        "http": leitura.http, "documentos": len(itens), "sha256": sha, "quando": _agora()})
    return True


def baixar(ctx, c: ContratoAlvo, linha: dict, pasta: Path | None = PASTA) -> bool:
    """Baixa um documento, guarda o arquivo pelo hash e grava o texto recortado e os assinantes."""
    url = url_arquivo(c.id, linha["sequencial_documento"])
    leitura = ctx.ler(MOTOR, f"arquivo {c.id} {linha['sequencial_documento']}", url, mes=c.mes, tempo=120)
    novo = {**linha, "url": url, "quando": _agora()}
    if not leitura.ok:
        ctx.banco.inserir("pncp_arquivos", {**novo, "situacao": FALHA_LEITURA,
                                            "motivo": (leitura.erro or "sem resposta")[:200]})
        return False
    conteudo = leitura.conteudo or b""
    sha = hashlib.sha256(conteudo).hexdigest()
    novo.update(sha256=sha, bytes=len(conteudo))
    if len(conteudo) > MAIOR_ARQUIVO:
        ctx.banco.inserir("pncp_arquivos", {**novo, "situacao": TEXTO_NAO_EXTRAIDO,
                                            "motivo": "arquivo maior que 30 MB: não lido"})
        return True
    ext = extrair(conteudo)
    if pasta is not None and ext.formato in ("pdf", "zip"):
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            destino = pasta / f"{sha}.{ext.formato}"
            if not destino.exists():
                destino.write_bytes(conteudo)
        except OSError:
            pass                          # o disco é cópia de trabalho; a prova é o hash e o endereço
    r = recortes(ext.texto, c.fornecedor_ni, c.fornecedor)
    novo.update(formato=ext.formato, paginas=ext.paginas, texto_caracteres=r["caracteres"],
                texto_sha256=r["sha256"] if r["caracteres"] else None,
                assinaturas=json.dumps(ext.assinaturas or [], ensure_ascii=False))
    if ext.erro and not r["caracteres"]:
        novo.update(situacao=TEXTO_NAO_EXTRAIDO, motivo=ext.erro[:200])
    elif r["caracteres"] < MINIMO_DE_TEXTO:
        novo.update(situacao=TEXTO_NAO_EXTRAIDO,
                    motivo="o PDF não tem camada de texto (imagem digitalizada); o robô não faz OCR")
    else:
        novo.update(situacao=LIDO, motivo=ext.erro[:200] or None, qualificacao=r["qualificacao"],
                    ancora=r["ancora"], fecho=r["fecho"] or None,
                    trechos_procuracao=json.dumps(r["trechos"], ensure_ascii=False) if r["trechos"] else None)
    ctx.banco.inserir("pncp_arquivos", novo)
    return True


def _tempo_acabou(ctx) -> bool:
    import time
    return ctx.fim_do_motor is not None and time.monotonic() > ctx.fim_do_motor


def pasta_do_banco(banco) -> Path | None:
    """Os arquivos ficam ao lado do banco (``dados/onisciente/pncp_arquivos`` no banco real)."""
    caminho = getattr(banco, "caminho", None)
    return Path(caminho).parent / "pncp_arquivos" if isinstance(caminho, (str, Path)) and str(caminho) != ":memory:" \
        else None


def motor(ctx, *, pasta: Path | None = None) -> dict:
    """Lista e baixa os documentos dos contratos de 2024 a 2026, continuando de onde a rodada anterior parou."""
    con = ctx.banco.con
    pasta = pasta if pasta is not None else pasta_do_banco(ctx.banco)
    preparar(con)
    contratos = contratos_no_escopo(con)
    por_id = {c.id: c for c in contratos}
    resumo = {"contratos": len(contratos), "listados": 0, "baixados": 0, "falhas": 0}
    pausa, ctx.pausa = ctx.pausa, min(ctx.pausa, 0.3)
    try:
        listados = {i for (i,) in con.execute("SELECT contrato_id FROM pncp_arquivos_listas")}
        faltam = [c for c in contratos if c.id not in listados]
        bloco = max(1, ctx.paralelo * 4)
        for i in range(0, len(faltam), bloco):
            if _tempo_acabou(ctx):
                break
            parte = faltam[i:i + bloco]
            ctx.antecipar(MOTOR, [url_lista(c.id) for c in parte])
            for c in parte:
                resumo["listados"] += int(listar(ctx, c))
            con.commit()
        cur = con.execute("SELECT * FROM pncp_arquivos WHERE situacao IN (?, ?) ORDER BY contrato_id, "
                          "sequencial_documento", (PENDENTE, FALHA_LEITURA))
        nomes = [d[0] for d in cur.description]
        pendentes = [dict(zip(nomes, r)) for r in cur.fetchall() if r[0] in por_id]
        pendentes.sort(key=lambda d: (-por_id[d["contrato_id"]].valor, d["contrato_id"], d["sequencial_documento"]))
        for i in range(0, len(pendentes), bloco):
            if _tempo_acabou(ctx):
                break
            parte = pendentes[i:i + bloco]
            ctx.antecipar(MOTOR, [url_arquivo(d["contrato_id"], d["sequencial_documento"]) for d in parte], tempo=120)
            for d in parte:
                if baixar(ctx, por_id[d["contrato_id"]], d, pasta):
                    resumo["baixados"] += 1
                else:
                    resumo["falhas"] += 1
            con.commit()
    finally:
        ctx.pausa = pausa
    ctx.banco.inserir("meta", {"chave": "pncp_arquivos", "valor": json.dumps(resumo, ensure_ascii=False)})
    con.commit()
    return resumo
