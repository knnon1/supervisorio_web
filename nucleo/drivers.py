"""Drivers de comunicacao com CLPs.

Cada driver recebe o dicionario da conexao:
    {"tipo", "ip", "rack", "slot", "porta", "unidade", "inverter_palavras", "xy_octal",
     "url", "usuario", "senha", "seguranca", "intervalo_ms"}
e trabalha com dicionarios de tag:
    {"nome", "endereco", "tipo"}   tipo em BOOL / INT / UINT / DINT / REAL

Interface:
    conectar()                 abre a conexao (levanta excecao em caso de falha)
    desconectar()              fecha a conexao (nunca levanta excecao)
    ler(tags) -> dict          nome -> valor, ou nome -> Exception se a tag falhou
    escrever(tag, valor)       escreve um valor (levanta excecao em caso de falha)
"""
import math
import os
import random
import re
import struct
import time

TIPOS_DADO = ("BOOL", "INT", "UINT", "DINT", "REAL")


class ErroDriver(Exception):
    pass


def converter_valor(tipo, valor):
    """Converte o valor recebido da tela para o tipo de dado da tag."""
    if tipo == "BOOL":
        if isinstance(valor, str):
            return valor.strip().lower() in ("1", "true", "verdadeiro", "on", "ligado")
        return bool(valor)
    if isinstance(valor, str):
        valor = valor.strip().replace(",", ".")
    if tipo == "REAL":
        return float(valor)
    return int(round(float(valor)))


# --------------------------------------------------------------------------
# Rockwell (Allen-Bradley) - pycomm3
# --------------------------------------------------------------------------
class DriverRockwell:
    """ControlLogix / CompactLogix / Micro800 (tags por nome) e SLC / MicroLogix
    (enderecos de arquivo, ex.: N7:0, B3:0/1, F8:2)."""

    def __init__(self, conexao):
        self.conexao = conexao
        self.plc = None

    def conectar(self):
        try:
            import pycomm3
        except ImportError as exc:
            raise ErroDriver("Biblioteca pycomm3 nao encontrada.") from exc
        ip = self.conexao["ip"]
        if self.conexao["tipo"] == "rockwell_slc":
            self.plc = pycomm3.SLCDriver(ip)
        else:
            slot = int(self.conexao.get("slot") or 0)
            caminho = f"{ip}/{slot}" if slot else ip
            self.plc = pycomm3.LogixDriver(caminho)
        if not self.plc.open():
            self.plc = None
            raise ErroDriver(f"Nao foi possivel conectar ao CLP em {ip}.")

    def desconectar(self):
        if self.plc is not None:
            try:
                self.plc.close()
            except Exception:
                pass
            self.plc = None

    def ler(self, tags):
        if not tags:
            return {}
        resposta = self.plc.read(*[t["endereco"] for t in tags])
        if not isinstance(resposta, (list, tuple)):
            resposta = [resposta]
        saida = {}
        for tag, res in zip(tags, resposta):
            if res is None or res.error:
                saida[tag["nome"]] = ErroDriver(str(getattr(res, "error", "sem resposta")))
            else:
                saida[tag["nome"]] = res.value
        return saida

    def escrever(self, tag, valor):
        res = self.plc.write((tag["endereco"], converter_valor(tag["tipo"], valor)))
        if res is None or res.error:
            raise ErroDriver(str(getattr(res, "error", "sem resposta")))


# --------------------------------------------------------------------------
# Siemens S7 - python-snap7
# --------------------------------------------------------------------------
_FORMATO_S7 = {"INT": ">h", "UINT": ">H", "DINT": ">i", "REAL": ">f"}
_RE_DB = re.compile(r"^DB(\d+)\.DB([XBWD])(\d+)(?:\.(\d))?$")
_RE_AREA = re.compile(r"^([MIEQA])([XBWD]?)(\d+)(?:\.(\d))?$")
_AREAS_S7 = {"M": "MK", "I": "PE", "E": "PE", "Q": "PA", "A": "PA"}


def interpretar_endereco_s7(endereco):
    """Retorna (area, numero_db, byte, bit). Exemplos aceitos:
    DB1.DBX0.0  DB1.DBW2  DB1.DBD4  M0.0  MW10  MD20  I0.1  Q0.0  (E/A = I/Q)"""
    texto = (endereco or "").strip().upper().replace(" ", "")
    m = _RE_DB.match(texto)
    if m:
        return "DB", int(m.group(1)), int(m.group(3)), int(m.group(4) or 0)
    m = _RE_AREA.match(texto)
    if m:
        return _AREAS_S7[m.group(1)], 0, int(m.group(3)), int(m.group(4) or 0)
    raise ErroDriver(f"Endereco S7 invalido: {endereco!r}")


class DriverSiemens:
    """S7-300/400/1200/1500 via ISO-on-TCP (porta 102).
    No S7-1200/1500 e preciso habilitar PUT/GET e usar DBs nao otimizados."""

    def __init__(self, conexao):
        self.conexao = conexao
        self.cliente = None
        self._areas = None

    def conectar(self):
        try:
            import snap7
            try:
                from snap7.type import Area
            except ImportError:  # versoes antigas do python-snap7
                from snap7.types import Areas as Area
        except ImportError as exc:
            raise ErroDriver("Biblioteca python-snap7 nao encontrada.") from exc
        self._areas = Area
        self.cliente = snap7.client.Client()
        try:
            self._abrir(snap7)
        except ErroDriver:
            self.desconectar()
            raise
        if not self.cliente.get_connected():
            self.desconectar()
            raise ErroDriver(f"Nao foi possivel conectar ao CLP em {self.conexao['ip']}.")

    def _abrir(self, snap7):
        self.cliente.connect(
            self.conexao["ip"],
            int(self.conexao.get("rack") or 0),
            int(self.conexao.get("slot") or 0),
        )

    def desconectar(self):
        if self.cliente is not None:
            try:
                self.cliente.disconnect()
            except Exception:
                pass
            self.cliente = None

    def _ler_um(self, tag):
        area, db, byte, bit = interpretar_endereco_s7(tag["endereco"])
        tipo = tag["tipo"]
        codigo = getattr(self._areas, area)
        if tipo == "BOOL":
            dado = self.cliente.read_area(codigo, db, byte, 1)
            return bool(dado[0] & (1 << bit))
        fmt = _FORMATO_S7[tipo]
        dado = self.cliente.read_area(codigo, db, byte, struct.calcsize(fmt))
        return struct.unpack(fmt, bytes(dado))[0]

    def ler(self, tags):
        saida = {}
        falhas = 0
        for tag in tags:
            try:
                saida[tag["nome"]] = self._ler_um(tag)
            except Exception as exc:
                saida[tag["nome"]] = exc
                falhas += 1
        # se todas falharam, provavelmente a conexao caiu: forca a reconexao
        if tags and falhas == len(tags) and not self.cliente.get_connected():
            raise ErroDriver("Conexao com o CLP perdida.")
        return saida

    def escrever(self, tag, valor):
        area, db, byte, bit = interpretar_endereco_s7(tag["endereco"])
        tipo = tag["tipo"]
        codigo = getattr(self._areas, area)
        valor = converter_valor(tipo, valor)
        if tipo == "BOOL":
            atual = self.cliente.read_area(codigo, db, byte, 1)[0]
            novo = (atual | (1 << bit)) if valor else (atual & ~(1 << bit) & 0xFF)
            dado = bytearray([novo])
        else:
            dado = bytearray(struct.pack(_FORMATO_S7[tipo], valor))
        self.cliente.write_area(codigo, db, byte, dado)


# --------------------------------------------------------------------------
# Modbus TCP (CLPs CODESYS e qualquer equipamento Modbus TCP)
# Implementado so com a biblioteca padrao: nao precisa de pacote externo.
# --------------------------------------------------------------------------
_RE_MODBUS = re.compile(r"^(HR|IR|DI|C|%MW)(\d+)(?:\.(\d{1,2}))?$")
_AREAS_MODBUS = {"HR": "HR", "%MW": "HR", "IR": "IR", "DI": "DI", "C": "C"}
_NOTACAO_MODBUS = {0: "C", 1: "DI", 3: "IR", 4: "HR"}
_ERROS_MODBUS = {
    1: "funcao nao suportada pelo CLP",
    2: "endereco inexistente no CLP",
    3: "valor invalido",
    4: "falha no equipamento",
}


def interpretar_tsap(texto):
    """'03.02', '0302', '3.2' ou '0x0302' -> 0x0302."""
    texto = str(texto or "").strip().lower()
    if not texto:
        return None
    try:
        if "." in texto:
            alto, baixo = texto.split(".", 1)
            alto, baixo = int(alto, 16), int(baixo, 16)
        else:
            valor = int(texto, 16)
            alto, baixo = valor >> 8, valor & 0xFF
    except ValueError:
        raise ErroDriver(f"TSAP invalido: {texto} (use o formato 03.02 ou 0302).")
    if not (0 <= alto <= 0xFF and 0 <= baixo <= 0xFF):
        raise ErroDriver(f"TSAP invalido: {texto}.")
    return (alto << 8) | baixo


class DriverSiemensMPI(DriverSiemens):
    """S7-300/400 com interface MPI (ou PROFIBUS DP) atraves de um adaptador MPI-Ethernet que
    fala RFC1006 / ISO-on-TCP (Helmholz NETLink PRO, Softing/Deltalogic ACCON-NetLink, IBH Link
    S7++, Process-Informatik S7-LAN, Hilscher NL-MPI...). O IP e o do adaptador; o adaptador
    encaminha para a CPU cujo endereco MPI vai no TSAP (rack 0, slot = endereco MPI)."""

    TIPOS_CONEXAO = {"pg": 1, "op": 2, "s7": 3}

    def _abrir(self, snap7):
        conexao = self.conexao
        mpi = int(conexao.get("mpi_endereco") if conexao.get("mpi_endereco") is not None else 2)
        if not 0 <= mpi <= 126:
            raise ErroDriver("Endereco MPI deve estar entre 0 e 126.")
        remoto = interpretar_tsap(conexao.get("tsap_remoto"))
        if remoto is None:  # convencao dos adaptadores: TSAP = tipo de conexao + endereco MPI
            remoto = (self.TIPOS_CONEXAO.get(conexao.get("mpi_tipo") or "pg", 1) << 8) | mpi
        local = interpretar_tsap(conexao.get("tsap_local"))
        if local is None:
            local = 0x0100
        # o snap7 monta o TSAP remoto como (tipo << 8) | (rack << 5) | slot: com rack 0 o
        # byte baixo vai inteiro no "slot", o que permite qualquer TSAP (MPI ate 126)
        self.cliente.set_connection_params(conexao["ip"], local, remoto)
        self.cliente.set_connection_type(remoto >> 8)
        porta = int(conexao.get("porta") or 102)
        try:
            self.cliente.connect(conexao["ip"], 0, remoto & 0xFF, porta)
        except TypeError:  # python-snap7 antigo sem o parametro de porta
            self.cliente.connect(conexao["ip"], 0, remoto & 0xFF)
        except Exception as exc:
            raise ErroDriver(
                f"Falha ao conectar no adaptador MPI {conexao['ip']}:{porta} (MPI {mpi}, TSAP "
                f"{remoto >> 8:02X}.{remoto & 0xFF:02X}): {exc or exc.__class__.__name__}. Confira se o "
                "adaptador esta em modo RFC1006/ISO-on-TCP e o endereco MPI da CPU.") from exc


# --------------------------------------------------------------------------
# Siemens S7-300/400 pelo PC Adapter USB/RS232 (MPI/PROFIBUS) - driver Siemens S7ONLINE
# --------------------------------------------------------------------------
# O cabo e acessado pelo driver da propria Siemens (instalado com STEP 7 / TIA Portal /
# SIMATIC NET), atraves da DLL s7onlinx e do ponto de acesso escolhido em
# "Set PG/PC Interface" (S7ONLINE -> PC Adapter(MPI)). A sequencia de blocos segue a
# implementacao de engenharia reversa do libnodave (Thomas Hergenhahn, LGPL).
_CAMINHOS_S7ONLINE = [
    r"C:\Program Files\Common Files\Siemens\Automation\Simatic OAM\bin\s7onlinx64.dll",
    r"C:\Windows\System32\s7onlinx64.dll",
    "s7onlinx64.dll",
]
_AREAS_S7_COD = {"PE": 0x81, "PA": 0x82, "MK": 0x83, "DB": 0x84}
_TAM_BLOCO = 600  # 80 de cabecalho + 520 de dados


class _BlocoS7O:
    """Bloco trocado com a s7onlinx.dll (estrutura empacotada, little-endian)."""
    CAMPOS = {"headerlength": (4, "B"), "number": (5, "<H"), "allways2": (7, "B"), "field5": (8, "B"),
              "field6": (12, "B"), "field7": (13, "B"), "field8": (14, "<H"), "validDataLength": (16, "<H"),
              "payloadLength": (19, "<H"), "payloadStart": (21, "<H"), "field10": (35, "B"),
              "functionCode": (38, "<h"), "field13": (42, "B"), "field11": (43, "B"), "field12": (44, "B")}

    def __init__(self, **campos):
        self.dados = bytearray(_TAM_BLOCO)
        for nome, valor in campos.items():
            self[nome] = valor

    def __setitem__(self, nome, valor):
        pos, fmt = self.CAMPOS[nome]
        struct.pack_into(fmt, self.dados, pos, valor)

    def __getitem__(self, nome):
        pos, fmt = self.CAMPOS[nome]
        return struct.unpack_from(fmt, self.dados, pos)[0]

    def carga(self, conteudo):
        self.dados[80:80 + len(conteudo)] = conteudo
        self["payloadLength"] = len(conteudo)


class DriverSiemensPCAdapter:
    """S7-300/400 pela porta MPI/DP com o cabo PC Adapter USB (ou RS232/TS Adapter) da Siemens.
    Requer o driver Siemens instalado (STEP 7 / TIA Portal / SIMATIC NET) e a interface do ponto
    de acesso (normalmente S7ONLINE) configurada para o cabo em 'Set PG/PC Interface'."""

    TIMEOUT_S = 5  # a s7onlinx conta em segundos (0 = nao espera, 0xFFFF = espera para sempre)

    def __init__(self, conexao):
        self.conexao = conexao
        self.dll = None
        self.h = -1
        self.pdu_max = 240
        self._ref = 0
        self._ultima = None  # ultima resposta de dados: o libnodave a reenvia para pedir a proxima
        self._codigo_conexao = None

    # ---------------------------------------------------------- DLL / blocos
    def _carregar(self):
        import ctypes
        if os.name != "nt":
            raise ErroDriver("O PC Adapter (S7ONLINE) so funciona no Windows.")
        ultimo = None
        for caminho in _CAMINHOS_S7ONLINE:
            try:
                if os.path.isabs(caminho):
                    if not os.path.exists(caminho):
                        continue
                    os.add_dll_directory(os.path.dirname(caminho))
                dll = ctypes.WinDLL(caminho)
                break
            except OSError as exc:
                ultimo = exc
        else:
            raise ErroDriver("Driver Siemens S7ONLINE (s7onlinx64.dll) nao encontrado. Instale o STEP 7, "
                             "TIA Portal ou SIMATIC NET com o driver do PC Adapter." + (f" ({ultimo})" if ultimo else ""))
        dll.SCP_openW.restype = ctypes.c_int
        dll.SCP_openW.argtypes = [ctypes.c_wchar_p]
        dll.SCP_close.argtypes = [ctypes.c_int]
        dll.SCP_send.restype = ctypes.c_int
        dll.SCP_send.argtypes = [ctypes.c_int, ctypes.c_ushort, ctypes.c_char_p]
        dll.SCP_receive.restype = ctypes.c_int
        dll.SCP_receive.argtypes = [ctypes.c_int, ctypes.c_ushort, ctypes.POINTER(ctypes.c_int),
                                    ctypes.c_ushort, ctypes.c_char_p]
        dll.SCP_get_errno.restype = ctypes.c_int
        self.dll = dll

    def _enviar(self, bloco):
        bloco["headerlength"] = 80
        bloco["allways2"] = 2
        bloco["payloadStart"] = 80
        tamanho = 80 + bloco["payloadLength"]
        if self.dll.SCP_send(self.h, tamanho, bytes(bloco.dados[:tamanho])) < 0:
            raise ConnectionError(f"S7ONLINE: falha no envio (erro {self.dll.SCP_get_errno()}).")

    def _receber(self):
        import ctypes
        buf = ctypes.create_string_buffer(_TAM_BLOCO)
        tamanho = ctypes.c_int(0)
        if self.dll.SCP_receive(self.h, self.TIMEOUT_S, ctypes.byref(tamanho), _TAM_BLOCO, buf) < 0:
            raise ConnectionError(f"S7ONLINE: falha na recepcao (erro {self.dll.SCP_get_errno()}).")
        if tamanho.value <= 0:
            raise ConnectionError(f"S7ONLINE: sem resposta em {self.TIMEOUT_S} s")
        resposta = _BlocoS7O()
        resposta.dados[:] = buf.raw
        return resposta

    @staticmethod
    def _base(**extra):
        return _BlocoS7O(field6=64, field8=16642, **extra)

    # -------------------------------------------------------------- S7 PDU
    def _pdu_job(self, parametros, dados=b""):
        self._ref = (self._ref + 1) & 0xFFFF
        return struct.pack(">BBHHHH", 0x32, 1, 0, self._ref, len(parametros), len(dados)) + parametros + dados

    def _troca(self, pdu):
        """Envia um PDU S7 (job) e devolve (parametros, dados) da resposta."""
        envio = self._base(field7=6, field10=1)
        envio.carga(pdu)
        envio["validDataLength"] = len(pdu)
        self._enviar(envio)
        self._receber()  # confirmacao do envio
        if self._ultima is not None:  # como o libnodave: devolve o ultimo bloco recebido
            pedido = _BlocoS7O()
            pedido.dados[:] = self._ultima.dados
        else:
            pedido = self._base(field7=7, field10=1)
            pedido["payloadLength"] = 480
        self._enviar(pedido)
        resposta = self._receber()
        self._ultima = resposta
        bruto = bytes(resposta.dados[80:80 + max(resposta["payloadLength"], 12)])
        if len(bruto) < 12 or bruto[0] != 0x32:
            raise ConnectionError("S7ONLINE: resposta S7 invalida.")
        tipo = bruto[1]
        inicio = 12 if tipo in (2, 3) else 10
        if tipo in (2, 3) and (bruto[10] or bruto[11]):
            raise ErroDriver(f"CLP recusou o pedido (classe {bruto[10]:#04x}, codigo {bruto[11]:#04x}).")
        tam_par, tam_dados = struct.unpack_from(">HH", bruto, 6)
        return bruto[inicio:inicio + tam_par], bruto[inicio + tam_par:inicio + tam_par + tam_dados]

    # -------------------------------------------------------------- conexao
    def conectar(self):
        mpi = int(self.conexao.get("mpi_endereco") if self.conexao.get("mpi_endereco") is not None else 2)
        if not 0 <= mpi <= 126:
            raise ErroDriver("Endereco MPI deve estar entre 0 e 126.")
        if self.dll is None:
            self._carregar()
        ponto = (self.conexao.get("ponto_acesso") or "S7ONLINE").strip() or "S7ONLINE"
        self.h = self.dll.SCP_openW(ponto)
        if self.h < 0:
            erro = self.dll.SCP_get_errno()
            self.h = -1
            raise ErroDriver(f"Nao foi possivel abrir o ponto de acesso '{ponto}' (erro {erro}). Confira em "
                             "'Set PG/PC Interface' se ele aponta para o PC Adapter e se o cabo esta ligado.")
        try:
            self._enviar(_BlocoS7O(number=110, field6=64, field8=16642))
            self._receber()
            p2 = bytearray([0x00, 0x02, 0x01, 0x00, 0x0C, 0x01, 0x00, 0x00, 0x00, 0x06,
                            0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x02, 0x01])
            p2[9] = mpi
            bloco = _BlocoS7O(number=111, field6=64, field7=1, field8=16642, field10=1, field13=2, field12=114)
            bloco.carga(bytes(p2) + bytes(126 - len(p2)))
            bloco["validDataLength"] = 126
            self._enviar(bloco)
            self._codigo_conexao = self._receber()["field8"]
            # negocia o tamanho do PDU (setup communication)
            parametros, _ = self._troca(self._pdu_job(bytes([0xF0, 0, 0, 1, 0, 1, 0x03, 0xC0])))
            if len(parametros) >= 8:
                self.pdu_max = struct.unpack_from(">H", parametros, 6)[0] or 240
        except Exception as exc:
            self.desconectar()
            if isinstance(exc, ErroDriver):
                raise
            codigo = f", codigo do driver {self._codigo_conexao}" if self._codigo_conexao not in (None, 1) else ""
            raise ErroDriver(f"PC Adapter: o CLP no endereco MPI {mpi} nao respondeu ({exc}{codigo}). Confira o "
                             "cabo, a velocidade em 'Set PG/PC Interface' e se o STEP 7 esta offline.") from exc

    def desconectar(self):
        self._ultima = None
        if self.dll is not None and self.h >= 0:
            try:
                self.dll.SCP_close(self.h)
            except Exception:
                pass
        self.h = -1

    # ------------------------------------------------------ leitura/escrita
    @staticmethod
    def _item(tag):
        area, db, byte, bit = interpretar_endereco_s7(tag["endereco"])
        if tag["tipo"] == "BOOL":
            return 0x01, 1, _AREAS_S7_COD[area], db, byte * 8 + bit, 1
        tamanho = struct.calcsize(_FORMATO_S7[tag["tipo"]])
        return 0x02, tamanho, _AREAS_S7_COD[area], db, byte * 8, tamanho

    def _ler_grupo(self, tags):
        itens = b""
        for tag in tags:
            transporte, qtd, area, db, endereco, _ = self._item(tag)
            itens += struct.pack(">BBBBHHB", 0x12, 0x0A, 0x10, transporte, qtd, db, area) + endereco.to_bytes(3, "big")
        _, dados = self._troca(self._pdu_job(bytes([0x04, len(tags)]) + itens))
        saida, pos = {}, 0
        for tag in tags:
            if pos + 4 > len(dados):
                saida[tag["nome"]] = ErroDriver("Resposta incompleta do CLP.")
                continue
            retorno, tipo_ret, tamanho = dados[pos], dados[pos + 1], struct.unpack_from(">H", dados, pos + 2)[0]
            if tipo_ret in (0x03, 0x04, 0x05):  # tamanho em bits
                tamanho = (tamanho + 7) // 8
            valor = dados[pos + 4:pos + 4 + tamanho]
            pos += 4 + tamanho + (tamanho % 2 if tag is not tags[-1] else 0)
            if retorno != 0xFF:
                saida[tag["nome"]] = ErroDriver(f"CLP recusou {tag['endereco']} (codigo {retorno:#04x}: "
                                                "area/DB inexistente ou fora do tamanho).")
            elif tag["tipo"] == "BOOL":
                saida[tag["nome"]] = bool(valor[0] & 1)
            else:
                saida[tag["nome"]] = struct.unpack(_FORMATO_S7[tag["tipo"]], valor)[0]
        return saida

    def ler(self, tags):
        saida, validas = {}, []
        for tag in tags:
            try:
                self._item(tag)
                validas.append(tag)
            except Exception as exc:
                saida[tag["nome"]] = exc
        # varios itens por pedido, respeitando o PDU negociado (cada item ~ 12 + 4 + dados bytes)
        grupo, uso = [], 19
        for tag in validas:
            custo = 12 + 4 + self._item(tag)[5] + 1
            if grupo and (len(grupo) >= 18 or uso + custo > self.pdu_max):
                saida.update(self._ler_grupo(grupo))
                grupo, uso = [], 19
            grupo.append(tag)
            uso += custo
        if grupo:
            saida.update(self._ler_grupo(grupo))
        return saida

    def escrever(self, tag, valor):
        transporte, qtd, area, db, endereco, tamanho = self._item(tag)
        valor = converter_valor(tag["tipo"], valor)
        if tag["tipo"] == "BOOL":
            dados = struct.pack(">BBH", 0x00, 0x03, 1) + bytes([1 if valor else 0])
        else:
            dados = struct.pack(">BBH", 0x00, 0x04, tamanho * 8) + struct.pack(_FORMATO_S7[tag["tipo"]], valor)
        parametros = bytes([0x05, 1]) + struct.pack(">BBBBHHB", 0x12, 0x0A, 0x10, transporte, qtd, db, area) \
            + endereco.to_bytes(3, "big")
        _, resposta = self._troca(self._pdu_job(parametros, dados))
        if not resposta or resposta[0] != 0xFF:
            raise ErroDriver(f"CLP recusou a escrita em {tag['endereco']} (codigo {resposta[0] if resposta else 0:#04x}).")


def interpretar_endereco_modbus(endereco):
    """Retorna (area, deslocamento, bit). Areas: C (coil), DI (entrada discreta),
    IR (input register), HR (holding register). Formatos aceitos:
        HR100  IR5  C0  DI3      deslocamento a partir de 0
        HR100.3                  bit 3 do holding register 100
        %MW100                   igual a HR100
        40101 / 400101           notacao classica (40001 = HR0, 30001 = IR0,
                                 10001 = DI0, 00001 = C0)
    """
    texto = (endereco or "").strip().upper().replace(" ", "")
    m = _RE_MODBUS.match(texto)
    if m:
        area = _AREAS_MODBUS[m.group(1)]
        deslocamento = int(m.group(2))
        bit = int(m.group(3)) if m.group(3) is not None else None
        if deslocamento <= 65535 and (bit is None or (bit <= 15 and area in ("HR", "IR"))):
            return area, deslocamento, bit
    elif texto.isdigit() and len(texto) in (5, 6):
        divisor = 10 ** (len(texto) - 1)
        area = _NOTACAO_MODBUS.get(int(texto) // divisor)
        numero = int(texto) % divisor
        if area and 1 <= numero <= 65536:
            return area, numero - 1, None
    raise ErroDriver(f"Endereco Modbus invalido: {endereco!r}")


class DriverModbus:
    """Cliente Modbus TCP. No CODESYS, adicione um 'Modbus TCP Slave Device'
    (ou habilite o servidor Modbus do CLP) e mapeie as variaveis nos registradores."""

    TEMPO_LIMITE_S = 3.0

    def __init__(self, conexao):
        self.conexao = conexao
        self.sock = None
        self.transacao = 0
        self.unidade = int(conexao.get("unidade", 1) or 0) & 0xFF
        self.inverter = bool(conexao.get("inverter_palavras"))

    def conectar(self):
        import socket
        porta = int(self.conexao.get("porta") or 502)
        try:
            self.sock = socket.create_connection((self.conexao["ip"], porta), timeout=self.TEMPO_LIMITE_S)
        except OSError as exc:
            self.sock = None
            raise ErroDriver(f"Nao foi possivel conectar em {self.conexao['ip']}:{porta} ({exc}).") from exc

    def desconectar(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def _receber(self, tamanho):
        dados = b""
        while len(dados) < tamanho:
            parte = self.sock.recv(tamanho - len(dados))
            if not parte:
                raise ConnectionError("Conexao Modbus encerrada pelo CLP.")
            dados += parte
        return dados

    def _pedido(self, funcao, dados):
        """Envia uma requisicao e devolve os dados da resposta (sem o codigo da funcao).
        Falhas de rede levantam OSError (o canal reconecta); excecoes Modbus, ErroDriver."""
        self.transacao = (self.transacao + 1) & 0xFFFF
        pdu = bytes([funcao]) + dados
        self.sock.sendall(struct.pack(">HHHB", self.transacao, 0, len(pdu) + 1, self.unidade) + pdu)
        transacao, _, tamanho, _ = struct.unpack(">HHHB", self._receber(7))
        if tamanho < 2 or tamanho > 260:
            raise ConnectionError("Resposta Modbus invalida.")
        corpo = self._receber(tamanho - 1)
        if transacao != self.transacao:
            raise ConnectionError("Resposta Modbus fora de sequencia.")
        if corpo[0] & 0x80:
            codigo = corpo[1] if len(corpo) > 1 else 0
            raise ErroDriver("Modbus: " + _ERROS_MODBUS.get(codigo, f"excecao {codigo}"))
        return corpo[1:]

    def _ler_registradores(self, area, deslocamento, quantidade):
        resposta = self._pedido(3 if area == "HR" else 4, struct.pack(">HH", deslocamento, quantidade))
        dado = resposta[1:1 + 2 * quantidade]
        if len(dado) != 2 * quantidade:
            raise ErroDriver("Modbus: resposta incompleta")
        return dado

    def _ler_um(self, tag):
        area, deslocamento, bit = interpretar_endereco_modbus(tag["endereco"])
        tipo = tag["tipo"]
        if area in ("C", "DI"):
            resposta = self._pedido(1 if area == "C" else 2, struct.pack(">HH", deslocamento, 1))
            ligado = bool(resposta[1] & 1)
            return ligado if tipo == "BOOL" else int(ligado)
        if bit is not None:
            registro = struct.unpack(">H", self._ler_registradores(area, deslocamento, 1))[0]
            ligado = bool((registro >> bit) & 1)
            return ligado if tipo == "BOOL" else int(ligado)
        if tipo == "BOOL":
            return struct.unpack(">H", self._ler_registradores(area, deslocamento, 1))[0] != 0
        fmt = _FORMATO_S7[tipo]  # mesmos formatos big-endian do S7
        dado = self._ler_registradores(area, deslocamento, struct.calcsize(fmt) // 2)
        if len(dado) == 4 and self.inverter:
            dado = dado[2:4] + dado[0:2]
        return struct.unpack(fmt, dado)[0]

    def ler(self, tags):
        saida = {}
        for tag in tags:
            try:
                saida[tag["nome"]] = self._ler_um(tag)
            except (ErroDriver, struct.error) as exc:  # OSError sobe e forca a reconexao
                saida[tag["nome"]] = exc
        return saida

    def escrever(self, tag, valor):
        area, deslocamento, bit = interpretar_endereco_modbus(tag["endereco"])
        tipo = tag["tipo"]
        valor = converter_valor(tipo, valor)
        if area in ("DI", "IR"):
            raise ErroDriver("Endereco Modbus somente de leitura.")
        if area == "C":
            self._pedido(5, struct.pack(">HH", deslocamento, 0xFF00 if valor else 0))
            return
        if bit is not None:
            registro = struct.unpack(">H", self._ler_registradores(area, deslocamento, 1))[0]
            registro = (registro | (1 << bit)) if valor else (registro & ~(1 << bit) & 0xFFFF)
            self._pedido(6, struct.pack(">HH", deslocamento, registro))
            return
        if tipo == "BOOL":
            self._pedido(6, struct.pack(">HH", deslocamento, 1 if valor else 0))
            return
        try:
            dado = struct.pack(_FORMATO_S7[tipo], valor)
        except struct.error as exc:
            raise ErroDriver(f"Valor fora da faixa do tipo {tipo}.") from exc
        if len(dado) == 2:
            self._pedido(6, struct.pack(">H", deslocamento) + dado)
        else:
            if self.inverter:
                dado = dado[2:4] + dado[0:2]
            self._pedido(16, struct.pack(">HHB", deslocamento, 2, 4) + dado)


# --------------------------------------------------------------------------
# Mitsubishi MELSEC - protocolo MC, quadro 3E binario (SLMP)
# Q / L / iQ-R (modo compativel Q/L) e iQ-F (FX5). Implementado so com stdlib.
# --------------------------------------------------------------------------
# nome: (codigo do dispositivo, dispositivo de bit?, base numerica; "xy" = 16 ou 8)
_DISPOSITIVOS_MC = {
    "X": (0x9C, True, "xy"), "Y": (0x9D, True, "xy"),
    "M": (0x90, True, 10), "L": (0x92, True, 10), "F": (0x93, True, 10),
    "B": (0xA0, True, 16), "SM": (0x91, True, 10), "SB": (0xA1, True, 16),
    "TS": (0xC1, True, 10), "CS": (0xC4, True, 10),
    "D": (0xA8, False, 10), "W": (0xB4, False, 16), "R": (0xAF, False, 10),
    "SD": (0xA9, False, 10), "SW": (0xB5, False, 16),
    "TN": (0xC2, False, 10), "CN": (0xC5, False, 10),
}
_RE_MC = re.compile(r"^(SM|SB|SD|SW|TS|CS|TN|CN|X|Y|M|L|F|B|D|W|R)([0-9A-F]+)(?:\.([0-9A-F]|1[0-5]))?$")


def interpretar_endereco_mc(endereco, xy_octal=False):
    """Retorna (codigo, numero, dispositivo_de_bit, bit). Exemplos:
    D100  D100.5  D100.F  W1A  R0  M10  X1F (hex; octal no iQ-F)  Y20  B0  SM400  TN0  CN3
    """
    texto = (endereco or "").strip().upper().replace(" ", "")
    m = _RE_MC.match(texto)
    if m:
        codigo, eh_bit, base = _DISPOSITIVOS_MC[m.group(1)]
        if base == "xy":
            base = 8 if xy_octal else 16
        try:
            numero = int(m.group(2), base)
        except ValueError:
            numero = None
        bit = m.group(3)
        if bit is not None:
            bit = int(bit, 16) if len(bit) == 1 else int(bit)
        if numero is not None and numero <= 0xFFFFFF and not (eh_bit and bit is not None):
            return codigo, numero, eh_bit, bit
    raise ErroDriver(f"Endereco Mitsubishi invalido: {endereco!r}")


class DriverMitsubishi:
    """Cliente MC protocol 3E binario via TCP. No CLP, abra uma conexao
    'MC protocol / SLMP' TCP em codigo binario na porta escolhida e, para escrever
    com o CLP em RUN, habilite a escrita online (Q/L: 'Enable online change')."""

    TEMPO_LIMITE_S = 5.0
    TEMPORIZADOR = 0x0010  # 16 x 250 ms = 4 s

    def __init__(self, conexao):
        self.conexao = conexao
        self.sock = None
        self.octal = bool(conexao.get("xy_octal"))

    def conectar(self):
        import socket
        porta = int(self.conexao.get("porta") or 5007)
        try:
            self.sock = socket.create_connection((self.conexao["ip"], porta), timeout=self.TEMPO_LIMITE_S)
        except OSError as exc:
            self.sock = None
            raise ErroDriver(f"Nao foi possivel conectar em {self.conexao['ip']}:{porta} ({exc}).") from exc

    def desconectar(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    _receber = DriverModbus._receber

    def _pedido(self, comando, subcomando, corpo):
        dados = struct.pack("<HHH", self.TEMPORIZADOR, comando, subcomando) + corpo
        # subcabecalho 50 00, rede 00, CLP FF, modulo 03FF, estacao 00, tamanho
        self.sock.sendall(struct.pack("<HBBHBH", 0x0050, 0x00, 0xFF, 0x03FF, 0x00, len(dados)) + dados)
        cabecalho = self._receber(9)
        if cabecalho[0:2] != b"\xd0\x00":
            raise ConnectionError("Resposta MC invalida.")
        tamanho = struct.unpack("<H", cabecalho[7:9])[0]
        if tamanho < 2:
            raise ConnectionError("Resposta MC invalida.")
        resposta = self._receber(tamanho)
        fim = struct.unpack("<H", resposta[0:2])[0]
        if fim:
            raise ErroDriver(f"Mitsubishi: CLP recusou o pedido (codigo de erro 0x{fim:04X})")
        return resposta[2:]

    @staticmethod
    def _dispositivo(codigo, numero, pontos):
        return struct.pack("<I", numero)[:3] + bytes([codigo]) + struct.pack("<H", pontos)

    def _ler_palavras(self, codigo, numero, quantidade):
        dado = self._pedido(0x0401, 0x0000, self._dispositivo(codigo, numero, quantidade))
        if len(dado) != 2 * quantidade:
            raise ErroDriver("Mitsubishi: resposta incompleta")
        return dado

    def _ler_um(self, tag):
        codigo, numero, eh_bit, bit = interpretar_endereco_mc(tag["endereco"], self.octal)
        tipo = tag["tipo"]
        if eh_bit:
            if tipo != "BOOL":
                raise ErroDriver("Dispositivo de bit exige tag BOOL.")
            dado = self._pedido(0x0401, 0x0001, self._dispositivo(codigo, numero, 1))
            if not dado:
                raise ErroDriver("Mitsubishi: resposta incompleta")
            return bool(dado[0] & 0x10)  # 4 bits por ponto, primeiro ponto no nibble alto
        if bit is not None or tipo == "BOOL":
            palavra = struct.unpack("<H", self._ler_palavras(codigo, numero, 1))[0]
            return bool((palavra >> bit) & 1) if bit is not None else palavra != 0
        fmt = _FORMATO_LE[tipo]
        return struct.unpack(fmt, self._ler_palavras(codigo, numero, struct.calcsize(fmt) // 2))[0]

    ler = DriverModbus.ler

    def escrever(self, tag, valor):
        codigo, numero, eh_bit, bit = interpretar_endereco_mc(tag["endereco"], self.octal)
        tipo = tag["tipo"]
        valor = converter_valor(tipo, valor)
        if eh_bit:
            self._pedido(0x1401, 0x0001, self._dispositivo(codigo, numero, 1) + (b"\x10" if valor else b"\x00"))
            return
        if bit is not None:
            palavra = struct.unpack("<H", self._ler_palavras(codigo, numero, 1))[0]
            palavra = (palavra | (1 << bit)) if valor else (palavra & ~(1 << bit) & 0xFFFF)
            dado = struct.pack("<H", palavra)
        elif tipo == "BOOL":
            dado = struct.pack("<H", 1 if valor else 0)
        else:
            try:
                dado = struct.pack(_FORMATO_LE[tipo], valor)
            except struct.error as exc:
                raise ErroDriver(f"Valor fora da faixa do tipo {tipo}.") from exc
        self._pedido(0x1401, 0x0000, self._dispositivo(codigo, numero, len(dado) // 2) + dado)


_FORMATO_LE = {"INT": "<h", "UINT": "<H", "DINT": "<i", "REAL": "<f"}


# --------------------------------------------------------------------------
# Omron FINS (TCP ou UDP) - CS / CJ / CP / NJ / NX. Implementado so com stdlib.
# --------------------------------------------------------------------------
# prefixo: (codigo de area em palavra, codigo de area em bit)
_AREAS_FINS = {"CIO": (0xB0, 0x30), "W": (0xB1, 0x31), "H": (0xB2, 0x32),
               "A": (0xB3, 0x33), "D": (0x82, 0x02), "DM": (0x82, 0x02)}
_RE_FINS = re.compile(r"^(CIO|DM|D|W|H|A|E[0-9A-F]_|T|C)?(\d{1,5})(?:\.(\d{1,2}))?$")
_ERROS_FINS = {
    (0x01, 0x01): "no local fora da rede", (0x02, 0x01): "no de destino fora da rede",
    (0x02, 0x05): "tempo de resposta esgotado no CLP", (0x04, 0x01): "comando nao suportado",
    (0x10, 0x01): "comando muito longo", (0x10, 0x02): "comando muito curto",
    (0x11, 0x01): "area de memoria inexistente", (0x11, 0x03): "endereco fora da faixa",
    (0x11, 0x04): "endereco fora da faixa", (0x21, 0x01): "area somente de leitura",
    (0x21, 0x07): "escrita bloqueada pelo modo de operacao do CLP",
    (0x22, 0x01): "nao executavel no modo atual do CLP", (0x23, 0x01): "sem memoria de arquivo",
}


def interpretar_endereco_fins(endereco):
    """Retorna (area_palavra, area_bit, endereco, bit). Exemplos:
    D100  D100.05  CIO0.01 (ou 0.01)  W10  H5.3  A100  E0_100 (banco EM 0)
    T5 / C5 (valor atual; tag BOOL = flag de conclusao)"""
    texto = (endereco or "").strip().upper().replace(" ", "")
    m = _RE_FINS.match(texto)
    if m:
        prefixo = m.group(1) or "CIO"
        numero = int(m.group(2))
        bit = int(m.group(3)) if m.group(3) is not None else None
        if bit is None or bit <= 15:
            if prefixo in ("T", "C"):
                if bit is None and numero <= 0x7FFF:
                    return 0x89, 0x09, numero + (0x8000 if prefixo == "C" else 0), None
            elif numero <= 0xFFFF:
                if prefixo.startswith("E") and prefixo.endswith("_"):
                    banco = int(prefixo[1], 16)
                    return 0xA0 + banco, 0x20 + banco, numero, bit
                palavra, area_bit = _AREAS_FINS[prefixo]
                return palavra, area_bit, numero, bit
    raise ErroDriver(f"Endereco Omron invalido: {endereco!r}")


class DriverOmron:
    """Cliente FINS. TCP (porta 9600): os nos sao negociados no handshake.
    UDP (porta 9600): usa a geracao automatica de nos do Omron
    (no = ultimo octeto do IP do CLP e do computador)."""

    TEMPO_LIMITE_S = 3.0

    def __init__(self, conexao):
        self.conexao = conexao
        self.udp = conexao["tipo"] == "omron_fins_udp"
        self.sock = None
        self.sid = 0
        self.no_clp = 0
        self.no_local = 0

    def conectar(self):
        import socket
        ip = self.conexao["ip"]
        porta = int(self.conexao.get("porta") or 9600)
        try:
            if self.udp:
                self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.sock.settimeout(self.TEMPO_LIMITE_S)
                self.sock.connect((ip, porta))
                self.no_clp = int(ip.rsplit(".", 1)[1])
                self.no_local = int(self.sock.getsockname()[0].rsplit(".", 1)[1])
                if self.no_local == self.no_clp:  # mesmo computador (testes)
                    self.no_local = 254 if self.no_clp != 254 else 253
                # le D0: qualquer resposta FINS confirma que o CLP esta acessivel
                try:
                    self._pedido(b"\x01\x01", bytes([0x82]) + struct.pack(">HBH", 0, 0, 1))
                except ErroDriver:
                    pass
            else:
                self.sock = socket.create_connection((ip, porta), timeout=self.TEMPO_LIMITE_S)
                # handshake FINS/TCP: envia no do cliente 0 = atribuicao automatica
                self.sock.sendall(b"FINS" + struct.pack(">IIII", 12, 0, 0, 0))
                magico, tamanho, comando, erro = struct.unpack(">4sIII", self._receber(16))
                if magico != b"FINS" or comando != 1 or erro or tamanho != 16:
                    raise ErroDriver(f"CLP recusou a conexao FINS/TCP (codigo {erro}).")
                self.no_local, self.no_clp = struct.unpack(">II", self._receber(8))
                self.no_local &= 0xFF
                self.no_clp &= 0xFF
        except ErroDriver:
            self.desconectar()
            raise
        except OSError as exc:
            self.desconectar()
            raise ErroDriver(f"Nao foi possivel conectar em {ip}:{porta} ({exc}).") from exc

    def desconectar(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    _receber = DriverModbus._receber

    def _pedido(self, comando, parametros):
        self.sid = (self.sid + 1) & 0xFF
        quadro = bytes([0x80, 0x00, 0x02, 0x00, self.no_clp, 0x00, 0x00, self.no_local, 0x00, self.sid])
        quadro += comando + parametros
        if self.udp:
            self.sock.send(quadro)
            while True:  # descarta respostas atrasadas de pedidos anteriores
                resposta = self.sock.recv(2048)
                if len(resposta) >= 14 and resposta[9] == self.sid and resposta[10:12] == comando:
                    break
        else:
            self.sock.sendall(b"FINS" + struct.pack(">III", 8 + len(quadro), 2, 0) + quadro)
            magico, tamanho, _, erro = struct.unpack(">4sIII", self._receber(16))
            if magico != b"FINS" or erro or tamanho < 8:
                raise ConnectionError(f"Erro FINS/TCP (codigo {erro}).")
            resposta = self._receber(tamanho - 8)
            if len(resposta) < 14 or resposta[9] != self.sid or resposta[10:12] != comando:
                raise ConnectionError("Resposta FINS fora de sequencia.")
        principal, secundario = resposta[12] & 0x7F, resposta[13] & 0x3F
        if principal or secundario:
            mensagem = _ERROS_FINS.get((principal, secundario), f"codigo {principal:02X}{secundario:02X}")
            raise ErroDriver("Omron: " + mensagem)
        return resposta[14:]

    def _ler(self, area, endereco, bit, quantidade):
        return self._pedido(b"\x01\x01", bytes([area]) + struct.pack(">HBH", endereco, bit, quantidade))

    def _escrever(self, area, endereco, bit, quantidade, dado):
        self._pedido(b"\x01\x02", bytes([area]) + struct.pack(">HBH", endereco, bit, quantidade) + dado)

    def _ler_um(self, tag):
        area, area_bit, endereco, bit = interpretar_endereco_fins(tag["endereco"])
        tipo = tag["tipo"]
        if bit is not None or (tipo == "BOOL" and area == 0x89):
            dado = self._ler(area_bit, endereco, bit or 0, 1)
            if len(dado) != 1:
                raise ErroDriver("Omron: resposta incompleta")
            ligado = bool(dado[0] & 1)
            return ligado if tipo == "BOOL" else int(ligado)
        palavras = 2 if tipo in ("DINT", "REAL") else 1
        dado = self._ler(area, endereco, 0, palavras)
        if len(dado) != 2 * palavras:
            raise ErroDriver("Omron: resposta incompleta")
        if tipo == "BOOL":
            return dado != b"\x00\x00"
        if palavras == 2:  # palavra menos significativa no endereco menor
            dado = dado[2:4] + dado[0:2]
        return struct.unpack(_FORMATO_S7[tipo], dado)[0]

    ler = DriverModbus.ler

    def escrever(self, tag, valor):
        area, area_bit, endereco, bit = interpretar_endereco_fins(tag["endereco"])
        tipo = tag["tipo"]
        valor = converter_valor(tipo, valor)
        if area == 0x89 and tipo == "BOOL":
            raise ErroDriver("Flag de conclusao de temporizador/contador e somente leitura.")
        if bit is not None:
            self._escrever(area_bit, endereco, bit, 1, b"\x01" if valor else b"\x00")
            return
        if tipo == "BOOL":
            self._escrever(area, endereco, 0, 1, struct.pack(">H", 1 if valor else 0))
            return
        try:
            dado = struct.pack(_FORMATO_S7[tipo], valor)
        except struct.error as exc:
            raise ErroDriver(f"Valor fora da faixa do tipo {tipo}.") from exc
        if len(dado) == 4:
            dado = dado[2:4] + dado[0:2]
        self._escrever(area, endereco, 0, len(dado) // 2, dado)


# --------------------------------------------------------------------------
# OPC UA (cliente) - asyncua
# --------------------------------------------------------------------------
SEGURANCAS_OPCUA = ("nenhuma", "assinar", "assinar_criptografar")
PASTA_PKI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pki")
URI_CLIENTE_OPCUA = "urn:supervisorio-web:cliente"


def interpretar_endereco_opcua(endereco):
    """Valida um NodeId: ns=2;s=Canal1.Dispositivo1.Tag1  ns=3;i=1001  i=2258  ns=2;g=...  ns=2;b=..."""
    texto = (endereco or "").strip()
    if not re.match(r"^(ns=\d+;)?[isgb]=.+$", texto):
        raise ErroDriver(f"NodeId OPC UA invalido: {endereco!r}")
    try:
        from asyncua import ua
    except ImportError:
        return texto
    try:
        ua.NodeId.from_string(texto)
    except Exception as exc:
        raise ErroDriver(f"NodeId OPC UA invalido: {endereco!r}") from exc
    return texto


_FAIXAS_INTEIROS_OPCUA = {
    "SByte": (-128, 127), "Byte": (0, 255), "Int16": (-32768, 32767), "UInt16": (0, 65535),
    "Int32": (-2**31, 2**31 - 1), "UInt32": (0, 2**32 - 1), "Int64": (-2**63, 2**63 - 1), "UInt64": (0, 2**64 - 1),
}


def _valor_simples(valor):
    """Converte o valor lido para algo que vira JSON (o resto vira texto)."""
    if valor is None or isinstance(valor, (bool, int, float, str)):
        return valor
    return str(valor)


class DriverOpcUa:
    """Cliente OPC UA. Seguranca 'nenhuma' ou Basic256Sha256 (assinar / assinar e
    criptografar) com certificado proprio gerado na pasta pki/ - nesse caso o
    certificado precisa ser aceito (confiavel) no servidor OPC UA."""

    TEMPO_LIMITE_S = 10.0

    def __init__(self, conexao):
        self.conexao = conexao
        self.loop = None
        self.cliente = None
        self.nos = {}
        self.tipos = {}

    def _rodar(self, corotina):
        import asyncio
        return self.loop.run_until_complete(asyncio.wait_for(corotina, self.TEMPO_LIMITE_S))

    def _certificado(self):
        from asyncua.crypto.cert_gen import setup_self_signed_certificate
        from cryptography.x509.oid import ExtendedKeyUsageOID
        from pathlib import Path
        import socket
        os.makedirs(PASTA_PKI, exist_ok=True)
        chave, certificado = Path(PASTA_PKI) / "cliente_chave.pem", Path(PASTA_PKI) / "cliente_cert.der"
        self._rodar(setup_self_signed_certificate(
            chave, certificado, URI_CLIENTE_OPCUA, socket.gethostname(),
            [ExtendedKeyUsageOID.CLIENT_AUTH], {"commonName": "Supervisorio Web", "organizationName": "Supervisorio Web"}))
        return str(certificado), str(chave)

    def conectar(self):
        try:
            import asyncio
            from asyncua import Client, ua
            from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256
        except ImportError as exc:
            raise ErroDriver(f"Biblioteca asyncua indisponivel ({exc}). Confira a versao do Python "
                             "indicada no LEIAME.txt.") from exc
        url = (self.conexao.get("url") or "").strip()
        if not url.startswith("opc.tcp://"):
            raise ErroDriver("Informe o endereco do servidor (opc.tcp://...).")
        # loop proprio desta thread; o seletor evita problemas do Proactor no Windows
        self.loop = asyncio.SelectorEventLoop() if os.name == "nt" else asyncio.new_event_loop()
        try:
            cliente = Client(url=url, timeout=4)
            cliente.application_uri = URI_CLIENTE_OPCUA
            cliente.name = "Supervisorio Web"
            if self.conexao.get("usuario"):
                cliente.set_user(self.conexao["usuario"])
                cliente.set_password(self.conexao.get("senha") or "")
            seguranca = self.conexao.get("seguranca") or "nenhuma"
            if seguranca != "nenhuma":
                certificado, chave = self._certificado()
                modo = (ua.MessageSecurityMode.Sign if seguranca == "assinar"
                        else ua.MessageSecurityMode.SignAndEncrypt)
                self._rodar(cliente.set_security(SecurityPolicyBasic256Sha256, certificado, chave, mode=modo))
            self._rodar(cliente.connect())
            self.cliente = cliente
        except Exception as exc:
            self.desconectar()
            if isinstance(exc, ErroDriver):
                raise
            mensagem = str(exc) or exc.__class__.__name__
            if exc.__class__.__name__ in ("TimeoutError", "CancelledError"):
                mensagem = "tempo esgotado"
            raise ErroDriver(f"Falha ao conectar em {url} ({mensagem}).") from exc

    def desconectar(self):
        if self.cliente is not None:
            try:
                self._rodar(self.cliente.disconnect())
            except Exception:
                pass
            self.cliente = None
        if self.loop is not None:
            try:  # encerra as tarefas de fundo do asyncua antes de fechar o loop
                import asyncio
                pendentes = [t for t in asyncio.all_tasks(self.loop) if not t.done()]
                for tarefa in pendentes:
                    tarefa.cancel()
                if pendentes:
                    self.loop.run_until_complete(asyncio.gather(*pendentes, return_exceptions=True))
            except Exception:
                pass
            try:
                self.loop.close()
            except Exception:
                pass
            self.loop = None
        self.nos.clear()
        self.tipos.clear()

    def _verificar_conexao(self):
        """O loop so roda durante as chamadas: processa eventos pendentes (ex.: socket
        fechado pelo servidor) e falha na hora em vez de esperar o tempo limite."""
        import asyncio
        self._rodar(asyncio.sleep(0))
        protocolo = getattr(self.cliente.uaclient, "protocol", None)
        if protocolo is None or getattr(protocolo, "state", None) == getattr(protocolo, "CLOSED", "closed"):
            raise ConnectionError("Conexao com o servidor OPC UA perdida.")

    def _no(self, endereco):
        no = self.nos.get(endereco)
        if no is None:
            no = self.nos[endereco] = self.cliente.get_node(interpretar_endereco_opcua(endereco))
        return no

    def ler(self, tags):
        saida, validas = {}, []
        for tag in tags:
            try:
                validas.append((tag, self._no(tag["endereco"])))
            except Exception as exc:
                saida[tag["nome"]] = ErroDriver(str(exc))
        self._verificar_conexao()
        if validas:
            # uma unica requisicao; falha de comunicacao sobe e forca a reconexao
            resultados = self._rodar(self.cliente.read_attributes([no for _, no in validas]))
            for (tag, _), dv in zip(validas, resultados):
                if dv.StatusCode is not None and not dv.StatusCode.is_good():
                    saida[tag["nome"]] = ErroDriver(f"OPC UA: {dv.StatusCode.name}")
                else:
                    valor = dv.Value.Value if dv.Value is not None else None
                    saida[tag["nome"]] = _valor_simples(valor)
        return saida

    def escrever(self, tag, valor):
        from asyncua import ua
        no = self._no(tag["endereco"])
        tipo = self.tipos.get(tag["endereco"])
        if tipo is None:
            tipo = self.tipos[tag["endereco"]] = self._rodar(no.read_data_type_as_variant_type())
        try:
            if tipo == ua.VariantType.Boolean:
                valor = converter_valor("BOOL", valor)
            elif tipo in (ua.VariantType.Float, ua.VariantType.Double):
                valor = converter_valor("REAL", valor)
            elif tipo == ua.VariantType.String:
                valor = str(valor)
            else:
                valor = int(converter_valor("DINT", valor))
                faixa = _FAIXAS_INTEIROS_OPCUA.get(tipo.name)
                if faixa and not faixa[0] <= valor <= faixa[1]:
                    raise ErroDriver(f"Valor fora da faixa do tipo {tipo.name} ({faixa[0]} a {faixa[1]}).")
        except (TypeError, ValueError) as exc:
            raise ErroDriver(f"Valor invalido para o tipo {tipo.name}.") from exc
        try:
            self._rodar(no.write_value(ua.DataValue(ua.Variant(valor, tipo))))
        except ua.UaStatusCodeError as exc:
            raise ErroDriver(f"OPC UA recusou a escrita ({exc.__class__.__name__}).") from exc

    def navegar(self, no_pai=None):
        """Lista os filhos de um no (padrao: pasta Objects) para o editor."""
        from asyncua import ua
        pai = self.cliente.get_node(no_pai) if no_pai else self.cliente.nodes.objects
        filhos = self._rodar(pai.get_children_descriptions())
        itens = []
        for ref in filhos:
            classe = ref.NodeClass
            if classe not in (ua.NodeClass.Object, ua.NodeClass.Variable):
                continue
            itens.append({
                "nome": ref.DisplayName.Text or ref.BrowseName.Name,
                "no": ref.NodeId.to_string(),
                "variavel": classe == ua.NodeClass.Variable,
            })
        itens.sort(key=lambda i: (i["variavel"], i["nome"].lower()))
        if itens:
            valores = self._rodar(self.cliente.read_attributes(
                [self.cliente.get_node(i["no"]) for i in itens if i["variavel"]]))
            it = iter(valores)
            for item in itens:
                if item["variavel"]:
                    dv = next(it)
                    item["valor"] = (_valor_simples(dv.Value.Value) if dv.StatusCode.is_good() and dv.Value
                                     else dv.StatusCode.name)
                    if isinstance(item["valor"], str) and len(item["valor"]) > 60:
                        item["valor"] = item["valor"][:60] + "..."
        return itens


# --------------------------------------------------------------------------
# Simulador (para desenvolver e testar sem CLP)
# --------------------------------------------------------------------------
class DriverSimulador:
    """Gera valores sem CLP. O endereco da tag define o comportamento:
        (vazio) ou memoria     valor fixo que aceita escrita
        seno:min:max:periodo   onda senoidal (periodo em segundos)
        rampa:min:max:periodo  dente de serra
        aleatorio:min:max      valor aleatorio
        pulso:periodo          booleano que alterna
    """

    def __init__(self, conexao):
        self.conexao = conexao
        self.memoria = {}
        self.inicio = time.time()

    def conectar(self):
        self.inicio = time.time()

    def desconectar(self):
        pass

    @staticmethod
    def _parametros(endereco, padroes):
        partes = (endereco or "").split(":")[1:]
        valores = list(padroes)
        for i, parte in enumerate(partes[: len(valores)]):
            try:
                valores[i] = float(parte.replace(",", "."))
            except ValueError:
                pass
        return valores

    def _valor(self, tag):
        endereco = (tag.get("endereco") or "").strip().lower()
        funcao = endereco.split(":")[0]
        t = time.time() - self.inicio
        tipo = tag["tipo"]
        if funcao == "seno":
            minimo, maximo, periodo = self._parametros(endereco, (0, 100, 20))
            bruto = minimo + (maximo - minimo) * (0.5 + 0.5 * math.sin(2 * math.pi * t / max(periodo, 0.1)))
        elif funcao == "rampa":
            minimo, maximo, periodo = self._parametros(endereco, (0, 100, 20))
            periodo = max(periodo, 0.1)
            bruto = minimo + (maximo - minimo) * ((t % periodo) / periodo)
        elif funcao == "aleatorio":
            minimo, maximo = self._parametros(endereco, (0, 100))
            bruto = random.uniform(minimo, maximo)
        elif funcao == "pulso":
            (periodo,) = self._parametros(endereco, (2,))
            bruto = int(t / max(periodo / 2, 0.05)) % 2
        else:
            return self.memoria.get(tag["nome"], False if tipo == "BOOL" else 0)
        if tipo == "BOOL":
            return bool(round(bruto)) if funcao == "pulso" else bruto > 0
        if tipo == "REAL":
            return round(bruto, 3)
        return int(round(bruto))

    def ler(self, tags):
        return {tag["nome"]: self._valor(tag) for tag in tags}

    def escrever(self, tag, valor):
        self.memoria[tag["nome"]] = converter_valor(tag["tipo"], valor)


_DRIVERS = {
    "rockwell_logix": DriverRockwell,
    "rockwell_slc": DriverRockwell,
    "siemens_s7": DriverSiemens,
    "siemens_mpi": DriverSiemensMPI,
    "siemens_pcadapter": DriverSiemensPCAdapter,
    "modbus_tcp": DriverModbus,
    "mitsubishi_mc": DriverMitsubishi,
    "omron_fins_tcp": DriverOmron,
    "omron_fins_udp": DriverOmron,
    "opcua": DriverOpcUa,
    "simulador": DriverSimulador,
}


def criar_driver(conexao):
    try:
        return _DRIVERS[conexao["tipo"]](conexao)
    except KeyError:
        raise ErroDriver(f"Tipo de conexao desconhecido: {conexao.get('tipo')!r}")
