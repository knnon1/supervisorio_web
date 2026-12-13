"""Importacao e exportacao de tags.

Lê a lista de tags de:
  Rockwell  Studio 5000 / RSLogix 5000 (.L5X e .CSV), RSLogix 500 (.CSV) e direto do CLP (Logix)
  Siemens   TIA Portal (tabela de tags .xlsx, .xml, .sdf), STEP 7 (simbolos .sdf, .asc)
            e fontes de DB/UDT (.db, .udt, .scl, .awl), calculando o endereco de cada campo
  Editor    .csv exportado por este editor (e .json com nome/tipo/endereco/descricao)

Nada e gravado aqui ate `gravar`: `ler_arquivos` e `ler_do_clp` so devolvem a lista para o usuario escolher.
"""
import csv
import io
import json
import re
import unicodedata
import zipfile
from collections import Counter
from xml.etree import ElementTree

from django.db import transaction

from nucleo.drivers import ErroDriver, criar_driver, interpretar_endereco_s7
from nucleo.scripts import EVENTOS_TAG

from .models import TIPOS_DADO, Tag, validar_nome_tag
from .servicos import ErroProjeto, limpar_scripts, nivel_valido, validar_endereco

LIMITE_LINHAS = 50_000
LIMITE_ARQUIVO = 100 * 1024 * 1024  # .xlsx descompactado
PROFUNDIDADE = 12
TIPOS = {t for t, _ in TIPOS_DADO}
SIEMENS = ("siemens_s7", "siemens_mpi", "siemens_pcadapter")
CONEXOES = {"logix": ("rockwell_logix",), "slc": ("rockwell_slc",), "siemens": SIEMENS}
COLUNAS = ["nome", "conexao", "endereco", "tipo", "descricao", "historico", "banda_morta",
           "historico_periodo_s", "nivel", "scripts"]


class Leitura:
    """Acumula as tags encontradas e o que foi deixado de fora (com o motivo)."""

    def __init__(self, limite_array=50, dbs=None):
        self.limite_array = max(1, limite_array)
        self.dbs = dbs or {}
        self.linhas, self.avisos, self.ignoradas = [], [], Counter()
        self.familia, self.formatos = None, []

    def definir(self, familia, formato):
        if self.familia and self.familia != familia:
            raise ErroProjeto("Importe os arquivos de cada tipo de CLP separadamente.")
        self.familia = familia
        if formato not in self.formatos:
            self.formatos.append(formato)

    def avisar(self, texto):
        if texto not in self.avisos:
            self.avisos.append(texto)

    def tag(self, simbolo, endereco, tipo, descricao="", **extra):
        if len(self.linhas) >= LIMITE_LINHAS:
            self.avisar(f"O arquivo tem mais de {LIMITE_LINHAS} tags: só as primeiras foram lidas.")
            return
        if len(endereco) > 120:
            self.ignoradas["endereço com mais de 120 caracteres"] += 1
            return
        self.linhas.append({"simbolo": simbolo, "endereco": endereco, "tipo": tipo,
                            "descricao": " ".join(str(descricao or "").split())[:200], **extra})


# --------------------------------------------------------------------------
# Auxiliares
# --------------------------------------------------------------------------
def _texto(dados):
    if dados[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return dados.decode("utf-16", errors="replace")
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("cp1252", errors="replace")


def _xml(dados):
    if b"<!DOCTYPE" in dados or b"<!ENTITY" in dados:
        raise ErroProjeto("XML com DOCTYPE não é aceito.")
    try:
        return ElementTree.fromstring(dados)
    except ElementTree.ParseError as exc:
        raise ErroProjeto(f"XML inválido ({exc}).")


def nome_de_tag(simbolo, prefixo=""):
    """'Program:Main.Motor[1].Ligado' -> 'Main_Motor_1_Ligado'"""
    texto = re.sub(r"^Program:", "", simbolo, flags=re.I)
    texto = unicodedata.normalize("NFKD", prefixo + texto).encode("ascii", "ignore").decode()
    texto = re.sub(r"[^A-Za-z0-9_]+", "_", texto).rstrip("_") or "tag"
    return (texto if re.match(r"[A-Za-z_]", texto) else "_" + texto)[:60]


# --------------------------------------------------------------------------
# Rockwell Logix
# --------------------------------------------------------------------------
TIPOS_LOGIX = {"BOOL": "BOOL", "BIT": "BOOL", "SINT": "INT", "INT": "INT", "DINT": "DINT", "REAL": "REAL",
               "USINT": "UINT", "UINT": "UINT", "LREAL": "REAL"}
_BITS_TIMER = [(b, "BOOL", ()) for b in ("EN", "TT", "DN")]
_VALORES = [("PRE", "DINT", ()), ("ACC", "DINT", ())]
PREDEFINIDOS = {
    "TIMER": _VALORES + _BITS_TIMER,
    "COUNTER": _VALORES + [(b, "BOOL", ()) for b in ("CU", "CD", "DN", "OV", "UN")],
    "CONTROL": [("LEN", "DINT", ()), ("POS", "DINT", ())]
    + [(b, "BOOL", ()) for b in ("EN", "EU", "DN", "EM", "ER", "UL", "IN", "FD")],
}


def _indices(dims, limite):
    """Indices de um array, no maximo `limite`: (2,3) -> '0,0' '0,1' ..."""
    total = 1
    for d in dims:
        total *= d
    for n in range(min(total, limite)):
        partes = []
        for d in reversed(dims):
            partes.append(str(n % d))
            n //= d
        yield ",".join(reversed(partes))


class _Logix:
    """Abre tags estruturadas em campos. tipos: NOME -> [(membro, tipo, dims, descricao?)]"""

    def __init__(self, leitura, tipos=None):
        self.l = leitura
        self.tipos = {**PREDEFINIDOS, **(tipos or {})}

    def abrir(self, endereco, tipo, dims, descricao="", comentarios=None, caminho="", nivel=0):
        nome = tipo.upper()
        if dims:
            total = 1
            for d in dims:
                total *= d
            if total > self.l.limite_array:
                self.l.avisar(f"{endereco}: array de {total} elementos, lidos os primeiros {self.l.limite_array} "
                              "(aumente em 'Elementos por array').")
            for i in _indices(dims, self.l.limite_array):
                self.abrir(f"{endereco}[{i}]", tipo, (), descricao, comentarios, f"{caminho}[{i}]", nivel)
            return
        texto = (comentarios or {}).get(caminho.lower()) or descricao
        if nome in TIPOS_LOGIX:
            self.l.tag(endereco, endereco, TIPOS_LOGIX[nome], texto)
        elif nome in self.tipos and nivel < PROFUNDIDADE:
            for membro in self.tipos[nome]:
                desc = membro[3] if len(membro) > 3 and membro[3] else ""
                self.abrir(f"{endereco}.{membro[0]}", membro[1], membro[2],
                           " - ".join(p for p in (texto, desc) if p), comentarios, f"{caminho}.{membro[0]}", nivel + 1)
        else:
            self.l.ignoradas[f"tipo {tipo}"] += 1

    def tipo_de(self, operando, base):
        """Tipo e dims de 'Motor.Cmd[2].Ligado' a partir de base: NOME -> (endereco, tipo, dims)."""
        m = re.match(r"([^.\[]+)(.*)$", operando)
        achada = base.get(m.group(1).lower()) if m else None
        if not achada:
            return None
        endereco, tipo, dims = achada
        for indice, membro in re.findall(r"\[([^\]]*)\]|\.([^.\[]+)", m.group(2)):
            if indice:
                endereco, dims = f"{endereco}[{indice}]", ()
            elif membro.isdigit():
                endereco, tipo, dims = f"{endereco}.{membro}", "BOOL", ()
            else:
                campo = next((c for c in self.tipos.get(tipo.upper(), ()) if c[0].lower() == membro.lower()), None)
                if campo is None:
                    return None
                endereco, tipo, dims = f"{endereco}.{campo[0]}", campo[1], campo[2]
        return endereco, tipo, dims

    def apelido(self, endereco, alvo, programa, bases, descricao):
        """Alias: le pelo endereco original, que o CLP sempre aceita."""
        for escopo in ((programa, "") if programa else ("",)):
            achado = self.tipo_de(alvo, bases.get(escopo, {}))
            if achado:
                inicio = len(self.l.linhas)
                self.abrir(*achado, descricao)
                for linha in self.l.linhas[inicio:]:
                    linha["simbolo"] = endereco + linha["endereco"][len(achado[0]):]
                return
        if ":" in alvo and re.search(r"\.\d+$", alvo):  # ponto de um modulo de E/S
            self.l.tag(endereco, alvo, "BOOL", descricao)
        else:
            self.l.ignoradas["alias sem tipo conhecido"] += 1


def _processar_logix(leitura, tipos, tags):
    """tags: [(programa, nome, tipo, dims, alvo_alias, descricao, comentarios, acesso)]"""
    logix = _Logix(leitura, tipos)
    bases = {}
    for programa, nome, tipo, dims, alvo, *_ in tags:
        if not alvo:
            endereco = f"Program:{programa}.{nome}" if programa else nome
            bases.setdefault(programa, {})[nome.lower()] = (endereco, tipo, dims)
    for programa, nome, tipo, dims, alvo, descricao, comentarios, acesso in tags:
        endereco = f"Program:{programa}.{nome}" if programa else nome
        if acesso.strip().lower() == "none":
            leitura.ignoradas["External Access = None"] += 1
        elif alvo:
            logix.apelido(endereco, alvo, programa, bases, descricao)
        else:
            logix.abrir(endereco, tipo, dims, descricao, comentarios)


def _dims(texto):
    return tuple(int(n) for n in re.findall(r"\d+", texto or "") if int(n) > 0)


def _filho(no, nome):
    """Texto de um elemento filho (Description pode ter um texto por idioma: usa o primeiro)."""
    alvo = no.find(nome)
    if alvo is None:
        return ""
    if len(alvo):
        alvo = alvo[0]
    return " ".join("".join(alvo.itertext()).split())


def _ler_l5x(raiz, leitura):
    leitura.definir("logix", "Studio 5000 (L5X)")
    tipos = {}
    for dt in raiz.iter("DataType"):
        if (dt.get("Family") or "").lower().startswith("string"):
            continue
        tipos[dt.get("Name", "").upper()] = [
            (m.get("Name"), m.get("DataType", ""), _dims(m.get("Dimension")), _filho(m, "Description"))
            for m in dt.iterfind("Members/Member")
            if (m.get("Hidden") or "").lower() != "true" and (m.get("ExternalAccess") or "") != "None"]
    for aoi in raiz.iter("AddOnInstructionDefinition"):
        tipos[aoi.get("Name", "").upper()] = [
            (p.get("Name"), p.get("DataType", ""), _dims(p.get("Dimensions")), _filho(p, "Description"))
            for p in aoi.iterfind("Parameters/Parameter")
            if p.get("Usage") != "InOut" and (p.get("ExternalAccess") or "") != "None"]
    tags = []

    def juntar(no, programa):
        for t in no.iterfind("Tags/Tag"):
            comentarios = {(c.get("Operand") or "").lower(): " ".join("".join(
                (c[0] if len(c) else c).itertext()).split()) for c in t.iterfind("Comments/Comment")}
            tags.append((programa, t.get("Name"), t.get("DataType") or "", _dims(t.get("Dimensions")),
                         t.get("AliasFor") or "", _filho(t, "Description"), comentarios, t.get("ExternalAccess") or ""))

    for controlador in raiz.iter("Controller"):
        juntar(controlador, "")
        for programa in controlador.iterfind("Programs/Program"):
            juntar(programa, programa.get("Name"))
    _processar_logix(leitura, tipos, tags)


_ESCAPES = {"$N": " ", "$L": " ", "$R": " ", "$T": " ", "$P": " ", "$$": "$", "$'": "'", "$Q": '"'}


def _ler_csv_logix(texto, leitura):
    leitura.definir("logix", "Studio 5000 (CSV)")
    colunas, linhas, comentarios = None, [], {}
    for campos in csv.reader(io.StringIO(texto)):
        if colunas is None:
            if [c.strip().upper() for c in campos[:3]] == ["TYPE", "SCOPE", "NAME"]:
                colunas = [c.strip().upper() for c in campos]
            continue
        if not campos:
            continue
        r = dict(zip(colunas, campos))
        r["DESCRIPTION"] = re.sub(r"\$[NLRTPQ$']", lambda m: _ESCAPES[m.group()], r.get("DESCRIPTION", ""), flags=re.I)
        tipo = r["TYPE"].strip().upper()
        if tipo == "COMMENT":
            m = re.match(r"[^.\[]+(.*)$", r.get("SPECIFIER", ""))
            if m:
                comentarios.setdefault((r["SCOPE"], r["NAME"].lower()), {})[m.group(1).lower()] = r["DESCRIPTION"]
        elif tipo in ("TAG", "ALIAS"):
            linhas.append((tipo, r))
    tags = []
    for tipo, r in linhas:
        m = re.match(r"\s*([^\[\s]*)\s*(?:\[([^\]]*)\])?", r.get("DATATYPE", ""))
        acesso = re.search(r"ExternalAccess\s*:=\s*([\w/ ]+)", r.get("ATTRIBUTES") or "")
        tags.append((r["SCOPE"].strip(), r["NAME"].strip(), m.group(1), _dims(m.group(2)),
                     r.get("SPECIFIER", "").strip() if tipo == "ALIAS" else "", r["DESCRIPTION"],
                     comentarios.get((r["SCOPE"], r["NAME"].lower()), {}), acesso.group(1) if acesso else ""))
    _processar_logix(leitura, {}, tags)
    if any(m.startswith("tipo ") for m in leitura.ignoradas):
        leitura.avisar("O CSV do Studio 5000 não traz a definição das estruturas (UDT/AOI). Para importar os campos "
                       "delas, exporte em L5X (File > Save As > .L5X) ou use 'Ler do CLP'.")


def ler_do_clp(conexao, leitura):
    """Lê a lista de tags de um ControlLogix / CompactLogix em rede."""
    if conexao.tipo != "rockwell_logix":
        raise ErroProjeto("Só os CLPs Rockwell Logix guardam a lista de tags e a entregam pela rede. "
                          "Para os demais, importe o arquivo exportado do software do CLP.")
    driver = criar_driver(conexao.como_dict())
    try:
        driver.conectar()
        lista = driver.plc.get_tag_list("*")
    except ErroDriver as exc:
        raise ErroProjeto(str(exc))
    except Exception as exc:
        raise ErroProjeto(f"O CLP não entregou a lista de tags ({exc}).")
    finally:
        driver.desconectar()
    _converter_pycomm3(lista, leitura)


def _converter_pycomm3(lista, leitura):
    leitura.definir("logix", "lido do CLP")
    tipos, tags = {}, []

    def tipo_de(info):
        """Nome do tipo; registra a estrutura em `tipos` na primeira vez."""
        dt = info.get("data_type")
        if not isinstance(dt, dict):
            return str(dt or info.get("data_type_name") or "?")
        nome = dt["name"] or "?"
        if not dt.get("string") and nome.upper() not in tipos and nome.upper() not in PREDEFINIDOS:
            tipos[nome.upper()] = []  # antes dos membros, por causa de referencias repetidas
            for membro in dt["attributes"]:
                interno = dt["internal_tags"][membro]
                tipos[nome.upper()].append((membro, *bits(tipo_de(interno), _dims(str(interno.get("array") or "")))))
        return nome

    def bits(tipo, dims):  # o CLP guarda BOOL[n] em palavras de 32 bits
        return ("BOOL", dims[:-1] + (dims[-1] * 32,)) if tipo == "DWORD" and dims else (tipo, dims)

    for t in lista:
        programa, nome = "", t["tag_name"]
        m = re.match(r"Program:([^.]+)\.(.+)$", nome)
        if m:
            programa, nome = m.groups()
        dims = tuple(d for d in (t.get("dimensions") or ())[:t.get("dim") or 0] if d)
        tags.append((programa, nome, *bits(tipo_de(t), dims), "", "", {}, t.get("external_access") or ""))
    _processar_logix(leitura, tipos, tags)


# --------------------------------------------------------------------------
# Rockwell SLC 500 / MicroLogix
# --------------------------------------------------------------------------
_RE_SLC = re.compile(r"^(?:([BNFLTCRSIO])(\d*):(\d+)(?:\.\d+)?(?:/(\d+)|\.(ACC|PRE|LEN|POS|DN|EN|TT|CU|CD))?"
                     r"|B(\d+)/(\d+))$")


def _ler_csv_slc(linhas, leitura):
    leitura.definir("slc", "RSLogix 500 (CSV)")
    for campos in linhas:
        campos = [c.strip() for c in campos]
        endereco = campos[0].upper() if campos else ""
        m = _RE_SLC.match(endereco)
        if not m:
            continue
        arquivo, _, _, bit, sub = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        if m.group(7) is not None:  # B3/17 -> B3:1/1
            endereco, tipo = f"B{m.group(6)}:{int(m.group(7)) // 16}/{int(m.group(7)) % 16}", "BOOL"
        elif bit is not None or sub in ("DN", "EN", "TT", "CU", "CD"):
            tipo = "BOOL"
        elif arquivo in "TCR" and sub is None:
            leitura.ignoradas["temporizador/contador inteiro (use .ACC, .PRE ou .DN)"] += 1
            continue
        else:
            tipo = {"F": "REAL", "L": "DINT"}.get(arquivo, "INT")
        textos = [c for c in campos[1:] if c and c.lower() not in ("global", "local")]
        simbolo = next((c for c in textos if re.fullmatch(r"[A-Za-z_][\w\[\]]*", c)), "")
        descricao = " ".join(c for c in textos if c != simbolo)
        leitura.tag(simbolo or endereco, endereco, tipo, descricao)


# --------------------------------------------------------------------------
# Siemens: tabelas de simbolos
# --------------------------------------------------------------------------
TIPOS_S7 = {"BOOL": "BOOL", "INT": "INT", "WORD": "UINT", "UINT": "UINT", "DATE": "UINT", "DINT": "DINT",
            "DWORD": "DINT", "UDINT": "DINT", "TIME": "DINT", "TOD": "DINT", "TIME_OF_DAY": "DINT", "REAL": "REAL"}
_LARGURA = {"BOOL": "X", "INT": "W", "UINT": "W", "DINT": "D", "REAL": "D"}
_RE_S7 = re.compile(r"^(?:[MIQEA][BWDX]?\d+(?:\.[0-7])?|DB\d+\.DB[XBWD]\d+(?:\.[0-7])?)$")


def _tag_s7(leitura, nome, endereco, tipo, descricao):
    """Linha de tabela de simbolos. Blocos, temporizadores e tipos sem leitura ficam de fora."""
    limpo = re.sub(r"\s+", "", endereco).lstrip("%").upper()
    tipo = tipo.strip().strip('"').upper()
    if not _RE_S7.match(limpo):
        leitura.ignoradas["endereço que não é M, I, Q ou DB (blocos, temporizadores, periferia)"] += 1
        return
    if tipo not in TIPOS_S7:
        leitura.ignoradas[f"tipo {tipo or 'vazio'}"] += 1
        return
    nosso = TIPOS_S7[tipo]
    parte = limpo.split(".")[1][2:] if limpo.startswith("DB") else limpo[1:]
    largura = parte[0] if parte[0].isalpha() else "X"
    if largura != _LARGURA[nosso] or (nosso == "BOOL") != bool(re.search(r"\.[0-7]$", limpo)):
        leitura.ignoradas["endereço que não combina com o tipo"] += 1
        return
    if tipo in ("DWORD", "UDINT"):
        leitura.avisar("DWord e UDInt são lidos como DINT: valores acima de 2.147.483.647 aparecem negativos.")
    leitura.tag(nome, limpo, nosso, descricao)


def _ler_xlsx(dados, leitura):
    try:
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            if sum(i.file_size for i in z.infolist()) > LIMITE_ARQUIVO:
                raise ErroProjeto("Planilha grande demais.")
            nomes = z.namelist()
            local = lambda e: e.tag.rsplit("}", 1)[-1]
            textos = []
            if "xl/sharedStrings.xml" in nomes:
                textos = ["".join(t.text or "" for t in si.iter() if local(t) == "t")
                          for si in _xml(z.read("xl/sharedStrings.xml")) if local(si) == "si"]
            achou = False
            for nome in sorted(n for n in nomes if re.match(r"xl/worksheets/[^/]+\.xml$", n)):
                colunas = None
                for linha in (e for e in _xml(z.read(nome)).iter() if local(e) == "row"):
                    celulas, coluna = {}, 0
                    for c in linha:
                        ref = re.match(r"[A-Z]+", c.get("r") or "")
                        if ref:
                            coluna = 0
                            for letra in ref.group():
                                coluna = coluna * 26 + ord(letra) - 64
                        else:
                            coluna += 1
                        valor = "".join(t.text or "" for t in c.iter() if local(t) in ("v", "t"))
                        celulas[coluna] = textos[int(valor)] if c.get("t") == "s" and valor else valor
                    if colunas is None:
                        colunas = {str(v).strip().lower(): k for k, v in celulas.items()}
                        if not ("name" in colunas and "logical address" in colunas):
                            break
                        achou = True
                        continue
                    if celulas.get(colunas["name"]):
                        _tag_s7(leitura, celulas[colunas["name"]], celulas.get(colunas["logical address"], ""),
                                celulas.get(colunas.get("data type"), ""), celulas.get(colunas.get("comment"), ""))
    except (zipfile.BadZipFile, IndexError, ValueError, RuntimeError) as exc:
        raise ErroProjeto(f"Planilha inválida ({exc}).")
    if not achou:
        raise ErroProjeto("A planilha não é uma tabela de tags do TIA Portal (faltam as colunas Name e Logical Address).")
    leitura.definir("siemens", "TIA Portal (planilha)")


def _ler_tabela_tia_xml(raiz, leitura):
    leitura.definir("siemens", "TIA Portal (XML)")
    for t in raiz.iter("Tag"):
        _tag_s7(leitura, (t.text or "").strip() or t.get("name") or "", t.get("addr") or "", t.get("type") or "",
                t.get("remark") or "")


_RE_ENDERECO_SDF = re.compile(r"^%?\s*[A-Z]{1,3}\s*\d+(\.\d+)?(:P)?\s*$", re.I)
_RE_ASC = re.compile(r"^\d+,(.{24})(.{12})(.{10})(.*)$")


def _ler_sdf(linhas, leitura):
    leitura.definir("siemens", "tabela de símbolos (SDF)")
    for campos in linhas:
        campos = [c.strip() for c in campos]
        if len(campos) < 3 or not _RE_ENDERECO_SDF.match(campos[1]):
            continue
        comentario = next((c for c in campos[3:] if c and c.lower() not in ("true", "false")), "")
        _tag_s7(leitura, campos[0], campos[1], campos[2], comentario)


def _ler_asc(linhas, leitura):
    leitura.definir("siemens", "STEP 7 (ASC)")
    for linha in linhas:
        m = _RE_ASC.match(linha)
        if m:
            _tag_s7(leitura, *(p.strip() for p in m.groups()))


# --------------------------------------------------------------------------
# Siemens: fontes de DB e UDT (o endereco e calculado pela ordem dos campos)
# --------------------------------------------------------------------------
_TOKEN = re.compile(r"""(?P<coment>//[^\n]*|\(\*.*?\*\))|(?P<atrib>\{[^}]*\})|(?P<aspas>"[^"]*")
    |(?P<texto>'(?:\$.|[^'$])*')|(?P<op>:=|\.\.|[:;,.\[\]()=+\-])|(?P<nome>[^\s:;,.\[\](){}='"+\-]+)|(?P<linha>\n)|\s+|.""",
                    re.X | re.S)
_BYTES_S7 = {
    **dict.fromkeys(("BYTE", "CHAR", "SINT", "USINT"), 1),
    **dict.fromkeys(("WORD", "INT", "UINT", "DATE", "S5TIME", "WCHAR"), 2),
    **dict.fromkeys(("DWORD", "DINT", "UDINT", "REAL", "TIME", "TOD", "TIME_OF_DAY"), 4),
    **dict.fromkeys(("LREAL", "LWORD", "LINT", "ULINT", "LTIME", "LTOD", "LTIME_OF_DAY", "LDT", "DT",
                     "DATE_AND_TIME"), 8),
    "DTL": 12, "POINTER": 6, "ANY": 10,
    **dict.fromkeys(("IEC_TIMER", "TON_TIME", "TOF_TIME", "TP_TIME"), 16),
}


class _SemTamanho(Exception):
    """Campo cujo tamanho nao se conhece: os enderecos dali em diante seriam chute."""


class _FonteS7:
    def __init__(self, texto):
        self.tokens, self.comentarios, n = [], {}, 1
        texto = re.sub(r"(?im)^[ \t]*TITLE[ \t]*=.*$", "", texto)  # texto livre, pode ter aspas soltas
        for m in _TOKEN.finditer(texto):
            tipo, valor = m.lastgroup, m.group()
            if tipo == "coment":
                self.comentarios.setdefault(n, (valor[2:] if valor[0] == "/" else valor[2:-2]).strip())
            elif tipo in ("atrib", "aspas", "texto", "op", "nome"):
                self.tokens.append((tipo, valor, n))
            n += valor.count("\n")
        self.i = 0

    def ver(self, d=0):
        return self.tokens[self.i + d] if self.i + d < len(self.tokens) else ("fim", "", 0)

    def palavra(self, d=0):
        tipo, valor, _ = self.ver(d)
        return valor.upper() if tipo in ("nome", "op") else ""

    def tirar(self, esperado=None):
        t = self.ver()
        if t[0] == "fim" or (esperado and t[1].upper() != esperado):
            raise ErroProjeto(f"Fonte do bloco inválida na linha {t[2] or 'final'}: esperado {esperado or 'mais texto'}"
                              f"{', veio ' + t[1] if t[1] else ''}.")
        self.i += 1
        return t

    def blocos(self):
        """Devolve (udts, dbs): udts {NOME: tipo}; dbs [(nome, numero|None, tipo, otimizado)]."""
        udts, dbs = {}, []
        while self.ver()[0] != "fim":
            palavra = self.palavra()
            if palavra not in ("DATA_BLOCK", "TYPE"):
                self.i += 1
                continue
            self.i += 1
            nome = self._referencia()
            tipo, otimizado = self._cabecalho()
            if palavra == "TYPE":
                udts[nome.upper()] = tipo
            else:
                m = re.fullmatch(r"DB\s*(\d+)", nome, re.I)
                dbs.append((nome.replace(" ", ""), int(m.group(1)) if m else None, tipo, otimizado))
            fim = "END_" + palavra
            while self.ver()[0] != "fim" and self.palavra() != fim:
                self.i += 1
        return udts, dbs

    def _referencia(self):
        """Nome de bloco: "Motores", DB10, DB 10, UDT 1, Motores"""
        tipo, valor, _ = self.tirar()
        if tipo == "aspas":
            return valor[1:-1]
        if valor.upper() in ("DB", "UDT", "FB", "SFB") and self.ver()[1].isdigit():
            return f"{valor.upper()} {self.tirar()[1]}"
        m = re.fullmatch(r"(DB|UDT|FB|SFB)(\d+)", valor, re.I)
        return f"{m.group(1).upper()} {m.group(2)}" if m else valor

    def _cabecalho(self):
        otimizado = False
        while True:
            tipo, valor, _ = self.ver()
            palavra = self.palavra()
            if tipo == "fim" or palavra in ("BEGIN", "END_DATA_BLOCK", "END_TYPE"):
                return None, otimizado
            if palavra in ("STRUCT", "VAR"):
                self.i += 1
                while self.palavra() in ("RETAIN", "NON_RETAIN"):
                    self.i += 1
                tipo = self._struct("END_" + palavra)
                while self.palavra() == "VAR":  # VAR e VAR RETAIN em seguida sao um bloco so
                    tipo[1].extend(self._cabecalho()[0][1])
                return tipo, otimizado
            if tipo == "atrib":
                otimizado |= bool(re.search(r"S7_Optimized_Access\s*:=\s*'TRUE'", valor, re.I))
            elif palavra in (":", "="):  # VERSION : 0.1, AUTHOR : "x"
                self.i += 1
            elif tipo == "aspas" or (palavra in ("UDT", "FB", "SFB") and self.ver(1)[1].isdigit()) \
                    or re.fullmatch(r"(UDT|S?FB)\d+", palavra):
                return ("udt", self._referencia().upper()), otimizado  # DB de um tipo
            self.i += 1

    def _struct(self, fim):
        membros = []
        while self.palavra() != fim or self.ver(1)[1] == ":":
            nomes = []
            while True:
                tipo, valor, linha = self.tirar()
                nomes.append(valor[1:-1] if tipo == "aspas" else valor.lstrip("#"))
                while self.ver()[0] == "atrib":
                    self.i += 1
                if self.ver()[1] != ",":
                    break
                self.i += 1
            self.tirar(":")
            declarado = self._tipo()
            while self.ver()[1] != ";" and self.palavra() != fim:  # valor inicial
                if self.ver()[0] == "fim":
                    self.tirar(";")
                self.i += 1
            if self.ver()[1] == ";":
                self.i += 1
            membros += [(n, declarado, self.comentarios.get(linha, "")) for n in nomes]
        self.i += 1
        return "struct", membros

    def _tipo(self):
        palavra = self.palavra()
        if palavra == "ARRAY":
            self.i += 1
            self.tirar("[")
            partes = []
            while self.ver()[1] != "]":
                partes.append(self.tirar()[1])
            self.tirar("]")
            self.tirar("OF")
            faixas = []
            for faixa in "".join(partes).split(","):
                m = re.fullmatch(r"(-?\d+)\.\.(-?\d+)", faixa)
                faixas.append((int(m.group(1)), int(m.group(2))) if m else None)
            return "array", faixas, self._tipo()
        if palavra == "STRUCT":
            self.i += 1
            return self._struct("END_STRUCT")
        if palavra in ("STRING", "WSTRING"):
            self.i += 1
            tamanho = 254
            if self.ver()[1] == "[":
                self.i += 1
                lido = self.tirar()[1]
                tamanho = int(lido) if lido.isdigit() else None
                self.tirar("]")
            return "string", palavra, tamanho
        nome = self._referencia()
        return ("simples", nome.upper()) if nome.upper() in _BYTES_S7 or nome.upper() == "BOOL" else ("udt", nome.upper())


class _Enderecos:
    """Percorre um DB de acesso padrao somando bits, com as regras de alinhamento do S7."""

    def __init__(self, leitura, udts, db):
        self.l, self.udts, self.db = leitura, udts, db

    @staticmethod
    def _alinhar(pos, bits):
        return (pos + bits - 1) // bits * bits

    def andar(self, tipo, pos, nome, descricao, emitir, nivel=0):
        """Posiciona `tipo` a partir do bit `pos` e devolve o primeiro bit livre depois dele."""
        if nivel > 24:
            raise _SemTamanho(f"{nome}: estrutura aninhada demais")
        especie = tipo[0] if tipo else None
        if especie == "simples":
            return self._simples(tipo[1], pos, nome, descricao, emitir)
        pos = self._alinhar(pos, 16)
        if especie == "string":
            if tipo[2] is None:
                raise _SemTamanho(f"{nome}: tamanho da {tipo[1]} definido por constante")
            if emitir:
                self.l.ignoradas[f"tipo {tipo[1]}"] += 1
            pos += 8 * (tipo[2] + 2) if tipo[1] == "STRING" else 16 * (tipo[2] + 2)
        elif especie == "struct":
            for campo, t, comentario in tipo[1]:
                pos = self.andar(t, pos, f"{nome}.{campo}", comentario or descricao, emitir, nivel + 1)
        elif especie == "array":
            pos = self._array(tipo, pos, nome, descricao, emitir, nivel)
        elif especie == "udt" and self.udts.get(tipo[1]):
            return self.andar(self.udts[tipo[1]], pos, nome, descricao, emitir, nivel + 1)
        else:
            raise _SemTamanho(f"{nome}: tipo {tipo[1] if tipo else '?'} sem definição nos arquivos enviados")
        return self._alinhar(pos, 16)

    def _simples(self, tipo, pos, nome, descricao, emitir):
        if tipo == "BOOL":
            if emitir:
                self.l.tag(nome, f"DB{self.db}.DBX{pos // 8}.{pos % 8}", "BOOL", descricao)
            return pos + 1
        tamanho = _BYTES_S7[tipo]
        pos = self._alinhar(pos, 8 if tamanho == 1 else 16)
        if emitir:
            if tipo in TIPOS_S7:
                _tag_s7(self.l, nome, f"DB{self.db}.DB{_LARGURA[TIPOS_S7[tipo]]}{pos // 8}", tipo, descricao)
            else:
                self.l.ignoradas[f"tipo {tipo}"] += 1
        return pos + tamanho * 8

    def _array(self, tipo, pos, nome, descricao, emitir, nivel):
        _, faixas, elemento = tipo
        if None in faixas:
            raise _SemTamanho(f"{nome}: limites do array definidos por constante")
        if len(faixas) > 1 and elemento[0] == "simples" and (elemento[1] == "BOOL" or _BYTES_S7[elemento[1]] == 1):
            raise _SemTamanho(f"{nome}: array de bits/bytes com mais de uma dimensão")
        tamanhos = [max(0, fim - inicio + 1) for inicio, fim in faixas]
        total = 1
        for t in tamanhos:
            total *= t
        if not total:
            return pos
        passo = self.andar(elemento, 0, nome, "", False, nivel + 1)
        if emitir:
            if total > self.l.limite_array:
                self.l.avisar(f"{nome}: array de {total} elementos, lidos os primeiros {self.l.limite_array} "
                              "(aumente em 'Elementos por array').")
            for n, indice in enumerate(_indices(tamanhos, self.l.limite_array)):
                real = ",".join(str(int(i) + faixas[d][0]) for d, i in enumerate(indice.split(",")))
                self.andar(elemento, pos + n * passo, f"{nome}[{real}]", descricao, True, nivel + 1)
        return pos + total * passo


def _ler_fontes_s7(textos, leitura):
    leitura.definir("siemens", "fonte de DB")
    udts, dbs = {}, []
    for nome_arquivo, texto in textos:
        try:
            u, d = _FonteS7(texto).blocos()
        except ErroProjeto as exc:
            raise ErroProjeto(f"{nome_arquivo}: {exc}")
        udts.update(u)
        dbs += d
    if not dbs:
        raise ErroProjeto("Os arquivos só tem tipos (UDT). Envie junto a fonte do DB que os usa.")
    sem_numero = [n for n, numero, _, ot in dbs if numero is None and not ot and n.lower() not in leitura.dbs]
    if len(sem_numero) == 1 and "" in leitura.dbs:
        leitura.dbs[sem_numero[0].lower()] = leitura.dbs[""]
    elif sem_numero:
        exemplo = "; ".join(f"{n}={10 + i}" for i, n in enumerate(sem_numero[:3]))
        raise ErroProjeto("A fonte do TIA Portal não traz o número do DB. Preencha 'Número do DB' "
                          f"(ele aparece na árvore do projeto, ex.: {sem_numero[0]} [DB10]). Formato: {exemplo}")
    for nome, numero, tipo, otimizado in dbs:
        if otimizado:
            leitura.avisar(f"O DB {nome} usa acesso otimizado e não tem endereços fixos: não foi lido. No TIA Portal, "
                           "desmarque 'Acesso otimizado ao bloco' nas propriedades do DB, compile, carregue no CLP e "
                           "gere a fonte de novo.")
            continue
        numero = leitura.dbs.get(nome.lower(), numero)
        try:
            _Enderecos(leitura, udts, numero).andar(tipo, 0, nome, "", True)
        except _SemTamanho as exc:
            leitura.avisar(f"DB {nome}: a leitura parou em {exc}. Os campos dali em diante ficaram de fora, porque o "
                           "endereço deles depende do tamanho desse campo.")


def numeros_de_db(texto):
    """'10' -> {'': 10};  'Motores=10; Valvulas=11' -> {'motores': 10, 'valvulas': 11}"""
    saida = {}
    for parte in re.split(r"[;\n]", texto or ""):
        if not parte.strip():
            continue
        m = re.fullmatch(r'\s*(?:"?([^"=]+?)"?\s*=\s*)?(?:DB)?\s*(\d{1,5})\s*', parte, re.I)
        if not m:
            raise ErroProjeto("Número do DB inválido. Use 10 ou, para vários, Motores=10; Valvulas=11.")
        saida[(m.group(1) or "").lower()] = int(m.group(2))
    return saida


# --------------------------------------------------------------------------
# Arquivo do proprio editor
# --------------------------------------------------------------------------
def exportar(projeto):
    saida = io.StringIO()
    w = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    w.writerow(COLUNAS)
    for t in projeto.tags.select_related("conexao"):
        w.writerow([t.nome, t.conexao.nome, t.endereco, t.tipo, t.descricao, "sim" if t.historico else "",
                    str(t.banda_morta).replace(".", ",") if t.banda_morta else "", t.historico_periodo_s or "",
                    t.nivel or "", json.dumps(t.scripts, ensure_ascii=False) if t.scripts else ""])
    return saida.getvalue().encode("utf-8-sig")  # BOM: o Excel reconhece os acentos


def _ler_editor(registros, leitura):
    leitura.definir("editor", "tags deste editor")
    for r in registros:
        r = {str(k).strip().lower(): v for k, v in r.items() if k}
        nome = str(r.get("nome") or "").strip()
        if not nome:
            continue
        extra = {}
        for chave in COLUNAS[5:]:
            if r.get(chave) not in (None, ""):
                extra[chave] = r[chave]
        leitura.tag(nome, str(r.get("endereco") or "").strip(), str(r.get("tipo") or "").strip().upper(),
                    r.get("descricao"), conexao=str(r.get("conexao") or "").strip(), **extra)


# --------------------------------------------------------------------------
# Entrada
# --------------------------------------------------------------------------
def ler_arquivos(arquivos, leitura):
    """arquivos: [(nome, bytes)]. O formato e descoberto pelo conteudo, nao pela extensao."""
    fontes = []
    for nome, dados in arquivos:
        try:
            fonte = _ler_um(dados, leitura)
        except ErroProjeto as exc:
            raise ErroProjeto(f"{nome}: {exc}")
        if fonte is not None:
            fontes.append((nome, fonte))
    if fontes:  # juntos: um DB pode usar o UDT de outro arquivo
        _ler_fontes_s7(fontes, leitura)


def _ler_um(dados, leitura):
    if dados[:2] == b"PK":
        return _ler_xlsx(dados, leitura)
    if dados.lstrip(b"\xef\xbb\xbf\xff\xfe \t\r\n").startswith(b"<"):
        raiz = _xml(dados)
        if raiz.tag == "RSLogix5000Content":
            return _ler_l5x(raiz, leitura)
        if raiz.tag.lower() == "tagtable":
            return _ler_tabela_tia_xml(raiz, leitura)
        raise ErroProjeto("XML desconhecido: use o .L5X do Studio 5000 ou a tabela de tags do TIA Portal.")
    texto = _texto(dados)
    if texto.lstrip()[:1] in ("[", "{"):
        try:
            lista = json.loads(texto)
        except ValueError:
            lista = None
        if isinstance(lista, list) and all(isinstance(r, dict) for r in lista):
            return _ler_editor(lista, leitura)
    if re.search(r"^\s*(DATA_BLOCK|TYPE)\s+[\"\w]", texto, re.I | re.M):
        return texto
    linhas = [l for l in texto.splitlines() if l.strip()]
    if not linhas:
        raise ErroProjeto("o arquivo está vazio.")
    if re.match(r'"?nome"?\s*[;,\t]', linhas[0], re.I):
        separador = max(";,\t", key=linhas[0].count)
        return _ler_editor(csv.DictReader(io.StringIO(texto), delimiter=separador), leitura)
    if re.search(r"^TYPE,SCOPE,NAME", texto, re.I | re.M):
        return _ler_csv_logix(texto, leitura)
    if sum(bool(_RE_ASC.match(l)) for l in linhas) > len(linhas) / 2:
        return _ler_asc(linhas, leitura)
    tabela = list(csv.reader(io.StringIO(texto), delimiter=max(",;\t", key=texto.count)))
    if any(_RE_SLC.match(c[0].strip().upper()) for c in tabela if c):
        return _ler_csv_slc(tabela, leitura)
    if any(len(c) >= 3 and _RE_ENDERECO_SDF.match(c[1].strip()) for c in tabela):
        return _ler_sdf(tabela, leitura)
    raise ErroProjeto("formato não reconhecido. Veja na página quais arquivos são aceitos.")


def preparar(projeto, leitura, conexao, prefixo=""):
    """Da um nome valido e unico a cada linha e marca o que ja existe no projeto."""
    aceitas = CONEXOES.get(leitura.familia)
    if aceitas and conexao.tipo not in aceitas:
        marca = {"logix": "Rockwell Logix", "slc": "Rockwell SLC/MicroLogix", "siemens": "Siemens"}[leitura.familia]
        raise ErroProjeto(f"As tags são de um CLP {marca}, mas a conexão '{conexao.nome}' é de outro tipo.")
    existentes = {t.nome: t for t in projeto.tags.select_related("conexao")}
    enderecos = {(t.conexao_id, t.endereco.upper()): t.nome for t in existentes.values() if t.endereco}
    conexoes = {c.nome: c for c in projeto.conexoes.all()}
    usados = set()
    for linha in leitura.linhas:
        base = nome = nome_de_tag(linha["simbolo"], prefixo)
        n = 2
        while nome in usados:
            nome, n = f"{base[:60 - len(str(n)) - 1]}_{n}", n + 1
        usados.add(nome)
        linha["nome"] = nome
        destino = conexoes.get(linha.get("conexao"), conexao)
        linha["conexao"] = destino.nome
        atual = existentes.get(nome)
        if atual is None:
            repetida = enderecos.get((destino.pk, linha["endereco"].upper()))
            linha["situacao"] = "endereco" if repetida else "nova"
            if repetida:
                linha["igual"] = repetida
        else:
            igual = (atual.conexao_id, atual.endereco, atual.tipo) == (destino.pk, linha["endereco"], linha["tipo"])
            linha["situacao"] = "igual" if igual else "existe"
    return leitura


def _numero(valor, padrao=0.0):
    try:
        numero = float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        return padrao
    return numero if 0 <= numero < 1e9 else padrao


def gravar(projeto, linhas, conexao, atualizar=False):
    """Grava as linhas escolhidas. Devolve (criadas, atualizadas, mantidas, erros)."""
    if not isinstance(linhas, list) or not linhas:
        raise ErroProjeto("Marque pelo menos uma tag.")
    conexoes = {c.nome: c for c in projeto.conexoes.all()}
    existentes = {t.nome: t for t in projeto.tags.all()}
    novas, mudadas, mantidas, erros, vistos = [], [], 0, [], set()
    for linha in linhas:
        if not isinstance(linha, dict):
            raise ErroProjeto("Lista de tags inválida.")
        nome = str(linha.get("nome") or "")
        destino = conexoes.get(linha.get("conexao"), conexao)
        tipo, endereco = str(linha.get("tipo") or ""), str(linha.get("endereco") or "").strip()
        if len(nome) > 60 or not validar_nome_tag.regex.match(nome) or nome in vistos:
            erros.append(f"{nome[:60]}: nome inválido ou repetido.")
            continue
        vistos.add(nome)
        erro = (f"tipo '{tipo}' desconhecido." if tipo not in TIPOS else
                "endereço longo demais." if len(endereco) > 120 else validar_endereco(destino, endereco, tipo))
        scripts = None
        if not erro and linha.get("scripts"):
            try:
                bruto = linha["scripts"]
                scripts = limpar_scripts(json.loads(bruto) if isinstance(bruto, str) else bruto, EVENTOS_TAG)
            except (ErroProjeto, ValueError) as exc:
                erro = f"script inválido ({exc})"
        if erro:
            erros.append(f"{nome}: {erro}")
            continue
        tag = existentes.get(nome)
        if tag is not None and not atualizar:
            mantidas += 1
            continue
        nova = tag is None
        if nova:
            tag = Tag(projeto=projeto, nome=nome)
        tag.conexao, tag.tipo, tag.endereco = destino, tipo, endereco
        if linha.get("descricao") or nova:
            tag.descricao = str(linha.get("descricao") or "")[:200]
        if "historico" in linha:
            tag.historico = str(linha["historico"]).strip().lower() in ("sim", "s", "1", "true", "x", "verdadeiro")
        if "banda_morta" in linha:
            tag.banda_morta = _numero(linha["banda_morta"])
        if "historico_periodo_s" in linha:
            tag.historico_periodo_s = int(_numero(linha["historico_periodo_s"]))
        if "nivel" in linha:
            tag.nivel = nivel_valido(linha["nivel"])
        if scripts is not None:
            tag.scripts = scripts
        (novas if nova else mudadas).append(tag)
    with transaction.atomic():
        Tag.objects.bulk_create(novas, batch_size=200)
        if mudadas:
            Tag.objects.bulk_update(mudadas, ["conexao", "tipo", "endereco", "descricao", "historico", "banda_morta",
                                              "historico_periodo_s", "nivel", "scripts"], batch_size=50)
        projeto.save(update_fields=["atualizado_em"])
    return len(novas), len(mudadas), mantidas, erros
