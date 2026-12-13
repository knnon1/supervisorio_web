"""Scripts Python por eventos, no estilo do Elipse E3.

Dois contextos, como no E3:
  * Viewer (telas e itens): Click, DblClick, MouseDown, MouseUp, Validate (entrada),
    OnPreShow, OnShow, OnHide. O script roda no servidor, mas age sobre a tela do
    navegador que gerou o evento: mudancas de propriedades, OpenScreen e MsgBox
    voltam como comandos para aquele navegador.
  * Servidor (tags e projeto): OnRead, OnValueChanged, OnStartRunning, OnStopRunning
    e o modulo "Global" com funcoes compartilhadas por todos os scripts.

Objetos disponiveis nos scripts: Application, Me, Screen (viewer), Tags, MsgBox, RGB,
print (vai para o log) e os parametros do evento (Arg, Button, NewValue, Cancel...).
"""
import collections
import queue
import sys
import threading
import time
import traceback

from .drivers import converter_valor

LIMITE_S = 5.0  # tempo maximo de um script (laços em Python sao interrompidos)

EVENTOS_ITEM = ("Click", "DblClick", "MouseDown", "MouseUp")
EVENTOS_ENTRADA = EVENTOS_ITEM + ("Validate",)
EVENTOS_TELA = ("OnPreShow", "OnShow", "OnHide")
EVENTOS_TAG = ("OnRead", "OnValueChanged")
EVENTOS_PROJETO = ("Global", "OnStartRunning", "OnStopRunning")
PARAMETROS = {
    "MouseDown": ("Button", "ShiftState", "MouseX", "MouseY"),
    "MouseUp": ("Button", "ShiftState", "MouseX", "MouseY"),
    "Validate": ("Cancel", "NewValue"),
    "OnPreShow": ("Arg",),
    "OnRead": ("Value",),
    "OnValueChanged": ("Value", "OldValue"),
}
PREFIXOS_ITEM = {"texto": "Texto", "valor": "Valor", "lampada": "Lampada", "botao": "Botao",
                 "entrada": "Entrada", "barra": "Barra", "retangulo": "Retangulo", "navegacao": "Navegacao", "imagem": "Imagem",
                 "grafico": "Grafico", "forma": "Forma", "objeto": "Objeto"}
# nomes no estilo E3 -> propriedades dos itens deste sistema
APELIDOS = {"X": "x", "Y": "y", "Width": "w", "Height": "h", "Visible": "visivel", "Enabled": "habilitado",
            "Caption": "texto", "Text": "texto", "TextColor": "cor", "ForegroundColor": "cor", "ForeColor": "cor",
            "BackgroundColor": "fundo", "BackColor": "fundo"}
PROPS_COMUNS = {"visivel": True, "habilitado": True}
PROPS_CONHECIDAS = set(APELIDOS.values())


def eventos_do_item(tipo):
    return EVENTOS_ENTRADA if tipo == "entrada" else EVENTOS_ITEM


def verificar(codigo):
    """Devolve None se o script compila, ou (linha, mensagem)."""
    try:
        compile(codigo or "", "<script>", "exec")
        return None
    except SyntaxError as exc:
        return exc.lineno or 1, exc.msg


def visao_cliente(telas):
    """Telas para o navegador: sem o codigo dos scripts, so a lista de eventos."""
    saida = []
    for tela in telas:
        itens = []
        for item in tela["itens"]:
            copia = {k: v for k, v in item.items() if k != "scripts"}
            copia["eventos"] = sorted(e for e, c in (item.get("scripts") or {}).items() if c.strip())
            itens.append(copia)
        eventos = sorted(e for e, c in (tela.get("scripts") or {}).items() if c.strip())
        saida.append({**{k: v for k, v in tela.items() if k not in ("scripts", "itens")},
                      "itens": itens, "eventos": eventos})
    return saida


class TempoEsgotado(BaseException):
    """BaseException: um 'except Exception' no script nao consegue engolir."""


class ErroScript(Exception):
    pass


_atual = threading.local()


def _contexto():
    ctx = getattr(_atual, "ctx", None)
    if ctx is None:
        raise ErroScript("Fora de um script.")
    return ctx


class _Contexto:
    def __init__(self, motor, sessao=None, tela=None, usuario=None):
        self.motor = motor
        self.usuario = usuario or {"usuario": "", "nome": "", "nivel": 0}
        self.sessao = sessao  # dict da sessao do navegador (None = servidor)
        self.tela = tela      # dict da tela (viewer)
        self.comandos = []

    @property
    def viewer(self):
        return self.sessao is not None


# ------------------------------------------------------------------- objetos
class ObjetoTag:
    """Tag acessada por script: .Value (leitura/escrita), .Quality, .Good, .Name"""

    def __init__(self, motor, nome):
        object.__setattr__(self, "_motor", motor)
        object.__setattr__(self, "_nome", nome)

    @property
    def Name(self):
        return self._nome

    @property
    def Value(self):
        return self._motor.valor(self._nome)

    @Value.setter
    def Value(self, valor):
        self._motor.escrever(self._nome, valor)

    @property
    def Quality(self):
        return 192 if self.Good else 0  # 192 = qualidade boa (OPC)

    @property
    def Good(self):
        return self._motor.qualidade(self._nome) == "ok"

    def __setattr__(self, nome, valor):
        if nome != "Value":
            raise AttributeError(f"A tag '{self._nome}' so permite alterar Value.")
        object.__setattr__(self, nome, valor)

    def __repr__(self):
        return f"<Tag {self._nome}={self.Value!r}>"


class Aplicacao:
    """Objeto Application (unico; age conforme o contexto do script em execucao)."""

    def GetObject(self, caminho):
        motor = _contexto().motor
        nome = str(caminho)
        if not motor.existe(nome) and "." in nome:
            nome = nome.split(".", 1)[1]  # aceita "Dados.Tag1" como no E3
        if not motor.existe(nome):
            raise ErroScript(f"Objeto nao encontrado: {caminho}")
        return ObjetoTag(motor, nome)

    def GetValue(self, tag):
        return self.GetObject(tag).Value

    def SetValue(self, tag, valor):
        self.GetObject(tag).Value = valor

    def ToggleValue(self, tag, valor1=True, valor2=False):
        objeto = self.GetObject(tag)
        objeto.Value = valor2 if objeto.Value == valor1 else valor1

    def OpenScreen(self, tela, Arg=None, Frame=None):
        """Frame: quadro onde abrir ("" ou None = o proprio quadro; "_tudo" = a janela inteira)."""
        ctx = _contexto()
        if not ctx.viewer:
            raise ErroScript("OpenScreen so pode ser usado em scripts de tela ou de item.")
        if tela not in ctx.motor.scripts.telas:
            raise ErroScript(f"Tela nao encontrada: {tela}")
        quadro = str(Frame or "")
        if quadro and quadro != "_tudo" and quadro not in ctx.motor.scripts.quadros:
            raise ErroScript(f"Quadro nao encontrado: {quadro}")
        comando = {"abrir": tela, "arg": _simples(Arg)}
        if quadro:
            comando["quadro"] = quadro
        ctx.comandos.append(comando)

    def GetFrame(self, nome=""):
        """Quadro de uma tela dividida: Application.GetFrame("Meio").OpenScreen("Tela", Arg)"""
        ctx = _contexto()
        if not ctx.viewer:
            raise ErroScript("GetFrame so pode ser usado em scripts de tela ou de item.")
        nome = str(nome or "")
        if nome and nome != "_tudo" and nome not in ctx.motor.scripts.quadros:
            raise ErroScript(f"Quadro nao encontrado: {nome}")
        return ObjetoQuadro(nome)

    def ShowPopup(self, tela, Objeto=None):
        """Abre a tela como janela (popup). Objeto: item de classe cujas propriedades a janela usa (@prop)."""
        ctx = _contexto()
        if not ctx.viewer:
            raise ErroScript("ShowPopup so pode ser usado em scripts de tela ou de item.")
        if tela not in ctx.motor.scripts.telas:
            raise ErroScript(f"Tela nao encontrada: {tela}")
        nome = Objeto._item["nome"] if isinstance(Objeto, ObjetoTela) else (str(Objeto) if Objeto else None)
        ctx.comandos.append({"popup": tela, "objeto": nome})

    def ClosePopup(self):
        """Fecha a janela (popup) aberta."""
        ctx = _contexto()
        if not ctx.viewer:
            raise ErroScript("ClosePopup so pode ser usado em scripts de tela ou de item.")
        ctx.comandos.append({"fechar_janela": True})

    def GetDatabase(self, nome):
        """Banco de dados configurado no projeto: .Query, .QueryValue, .Execute, .GetHistory"""
        try:
            return _contexto().motor.banco(str(nome))
        except KeyError:
            raise ErroScript(f"Banco de dados nao encontrado: {nome}")

    def Trace(self, *mensagem):
        _contexto().motor.scripts.registrar(" ".join(str(m) for m in mensagem))

    @property
    def User(self):
        """Usuario logado no navegador que disparou o script ("" = ninguem)."""
        return _contexto().usuario["usuario"]

    @property
    def UserLevel(self):
        """Nivel de acesso do usuario logado (0 = sem login)."""
        return _contexto().usuario["nivel"]

    def HasAccess(self, nivel):
        """True se o usuario logado tem pelo menos este nivel."""
        return _contexto().usuario["nivel"] >= int(nivel)

    def Login(self):
        """Abre a janela de login no navegador."""
        ctx = _contexto()
        if not ctx.viewer:
            raise ErroScript("Login so pode ser usado em scripts de tela ou de item.")
        ctx.comandos.append({"login": True})

    def Logout(self):
        """Encerra a sessao do usuario no navegador."""
        ctx = _contexto()
        if not ctx.viewer:
            raise ErroScript("Logout so pode ser usado em scripts de tela ou de item.")
        ctx.comandos.append({"logout": True})

    def IsWebViewer(self):
        return _contexto().viewer

    def GetComputerName(self):
        import socket
        return socket.gethostname()


class ObjetoQuadro:
    """Quadro de uma tela dividida: .Name e .OpenScreen(tela, Arg)"""

    def __init__(self, nome):
        self.Name = nome

    def OpenScreen(self, tela, Arg=None):
        Application.OpenScreen(tela, Arg, self.Name)

    def __repr__(self):
        return f"<Quadro {self.Name or 'atual'}>"


def _nomes_quadros(no):
    if "partes" in no:
        for parte in no["partes"]:
            yield from _nomes_quadros(parte)
    elif no.get("nome"):
        yield no["nome"]


class _Tags:
    """Atalho: Tags["Nivel"] le e Tags["Nivel"] = 10 escreve."""

    def __getitem__(self, nome):
        return Application.GetObject(nome).Value

    def __setitem__(self, nome, valor):
        Application.GetObject(nome).Value = valor

    def __contains__(self, nome):
        return _contexto().motor.existe(nome)


Application = Aplicacao()
Tags = _Tags()


def MsgBox(mensagem, *args):
    """Mostra uma mensagem no navegador (nao bloqueia o script; devolve 1 = OK)."""
    ctx = _contexto()
    if ctx.viewer:
        ctx.comandos.append({"mensagem": str(mensagem)})
    else:
        ctx.motor.scripts.registrar("MsgBox: " + str(mensagem))
    return 1


def RGB(r, g, b):
    return "#%02x%02x%02x" % (int(r) & 255, int(g) & 255, int(b) & 255)


def _print(*args, sep=" ", **_):
    _contexto().motor.scripts.registrar(sep.join(str(a) for a in args))


def _simples(valor):
    if valor is None or isinstance(valor, (bool, int, float, str)):
        return valor
    return str(valor)


class ObjetoTela:
    """Item de tela no script de viewer. Aceita nomes do E3 (Visible, Caption,
    BackgroundColor...) e os nomes das propriedades do item (texto, cor, fundo...)."""

    def __init__(self, ctx, item):
        object.__setattr__(self, "_ctx", ctx)
        object.__setattr__(self, "_item", item)

    def _props(self):
        return self._ctx.sessao["props"].setdefault(self._item["nome"], {})

    def __getattr__(self, nome):
        item = self._item
        if nome == "Name":
            return item["nome"]
        if nome == "Screen":
            return ObjetoTelaPai(self._ctx)
        if nome == "Value":
            return self._ctx.motor.valor(item["tag"]) if item.get("tag") else None
        if item.get("tipo") == "objeto" and ("val_" + nome in item or "tag_" + nome in item):
            # propriedade da classe: le a tag ligada ou o valor fixo
            if item.get("tag_" + nome):
                return self._ctx.motor.valor(item["tag_" + nome])
            props = self._props()
            return props.get("val_" + nome, item.get("val_" + nome))
        chave = APELIDOS.get(nome, nome)
        props = self._props()
        if chave in props:
            return props[chave]
        if chave in item:
            return item[chave]
        if chave in PROPS_COMUNS:
            return PROPS_COMUNS[chave]
        if chave in PROPS_CONHECIDAS:
            return None
        raise AttributeError(f"O item '{item['nome']}' nao tem a propriedade '{nome}'.")

    def __setattr__(self, nome, valor):
        item = self._item
        if nome == "Value":
            if not item.get("tag"):
                raise ErroScript(f"O item '{item['nome']}' nao esta ligado a uma tag.")
            self._ctx.motor.escrever(item["tag"], valor)
            return
        if item.get("tipo") == "objeto" and ("val_" + nome in item or "tag_" + nome in item):
            if item.get("tag_" + nome):
                self._ctx.motor.escrever(item["tag_" + nome], valor)
                return
            valor = _simples(valor)
            self._props()["val_" + nome] = valor
            self._ctx.comandos.append({"item": item["nome"], "prop": "val_" + nome, "valor": valor})
            return
        chave = APELIDOS.get(nome, nome)
        if chave in ("tipo", "nome", "tag", "tag2", "tag3", "tag4", "scripts", "eventos", "classe") or (
                chave.startswith("tag_") or chave.startswith("val_")) or (
                chave not in item and chave not in PROPS_COMUNS and chave not in PROPS_CONHECIDAS):
            raise AttributeError(f"Nao e possivel alterar '{nome}' do item '{item['nome']}'.")
        if chave in ("x", "y", "w", "h"):
            valor = int(round(float(valor)))
        elif chave in PROPS_COMUNS:
            valor = bool(valor)
        else:
            valor = _simples(valor)
        self._props()[chave] = valor
        self._ctx.comandos.append({"item": item["nome"], "prop": chave, "valor": valor})

    def __repr__(self):
        return f"<Item {self._item['nome']} ({self._item['tipo']})>"


class ObjetoTelaPai:
    """Objeto Screen: .Name, .Item("Botao1"), .Count, iteracao sobre os itens."""

    def __init__(self, ctx):
        self._ctx = ctx

    @property
    def Name(self):
        return self._ctx.tela["nome"]

    @property
    def Count(self):
        return len(self._ctx.tela["itens"])

    def Item(self, nome):
        for item in self._ctx.tela["itens"]:
            if item.get("nome") == nome:
                return ObjetoTela(self._ctx, item)
        raise ErroScript(f"Item nao encontrado na tela '{self.Name}': {nome}")

    def __iter__(self):
        return (ObjetoTela(self._ctx, i) for i in self._ctx.tela["itens"])

    def __repr__(self):
        return f"<Tela {self.Name}>"


# --------------------------------------------------------------------- motor
class Scripts:
    def __init__(self, motor, projeto):
        self.motor = motor
        self.trava = threading.RLock()
        self.fila = queue.Queue(maxsize=5000)
        self.log = collections.deque(maxlen=300)
        self.erro = None  # {"n": sequencia, "texto": ...}
        self._n_erro = 0
        self.sessoes = {}
        self._parar = threading.Event()
        self._codigos = {}
        self.telas = {t["nome"]: t for t in projeto.get("telas", [])}
        self.quadros = {n for t in self.telas.values() if t.get("quadros") for n in _nomes_quadros(t["quadros"]["raiz"])}
        self.tags_com_script = {}
        for tag in projeto.get("tags", []):
            scripts = {e: c for e, c in (tag.get("scripts") or {}).items() if e in EVENTOS_TAG and c.strip()}
            if scripts:
                self.tags_com_script[tag["nome"]] = scripts
        self.projeto = {e: c for e, c in (projeto.get("scripts") or {}).items() if c.strip()}
        self.global_ns = {"__name__": "Global", "__builtins__": __builtins__,
                          "Application": Application, "Tags": Tags, "MsgBox": MsgBox, "RGB": RGB, "print": _print}

    # ------------------------------------------------------------ utilidades
    def registrar(self, texto, erro=False):
        linha = time.strftime("%H:%M:%S ") + texto
        self.log.append(linha)
        print(("[ERRO] " if erro else "[script] ") + linha, flush=True)
        if erro:
            self._n_erro += 1
            self.erro = {"n": self._n_erro, "texto": texto}

    def _codigo(self, nome, fonte):
        codigo = self._codigos.get(nome)
        if codigo is None:
            codigo = self._codigos[nome] = compile(fonte, f"<script:{nome}>", "exec")
        return codigo

    @staticmethod
    def _rastreador(limite):
        fim = time.monotonic() + limite

        def rastro(frame, evento, arg):
            if not frame.f_code.co_filename.startswith("<script:"):
                return None  # so rastreia codigo de script (sem custo no resto)
            if time.monotonic() > fim:
                raise TempoEsgotado()
            return rastro
        return rastro

    def _executar(self, nome, fonte, ctx, variaveis):
        """Roda um script. Devolve o namespace final ou None em caso de erro."""
        with self.trava:
            anterior_ctx = getattr(_atual, "ctx", None)
            _atual.ctx = ctx
            anterior_rastro = sys.gettrace()
            ns = dict(self.global_ns) if nome != "Global" else self.global_ns
            ns.update(variaveis)
            try:
                codigo = self._codigo(nome, fonte)
                sys.settrace(self._rastreador(LIMITE_S))
                try:
                    exec(codigo, ns)
                finally:
                    sys.settrace(anterior_rastro)
                return ns
            except TempoEsgotado:
                self.registrar(f"{nome}: script interrompido apos {LIMITE_S:.0f} s (laco infinito?)", erro=True)
            except SyntaxError as exc:
                self.registrar(f"{nome}, linha {exc.lineno}: erro de sintaxe ({exc.msg})", erro=True)
            except BaseException as exc:  # noqa: B902 - erro do usuario nao derruba o supervisorio
                onde = nome
                for quadro in traceback.extract_tb(exc.__traceback__):
                    if quadro.filename.startswith("<script:"):  # ultimo quadro de script (pode ser do Global)
                        onde = f"{quadro.filename[8:-1]}, linha {quadro.lineno}"
                self.registrar(f"{onde}: {exc.__class__.__name__}: {exc}", erro=True)
            finally:
                _atual.ctx = anterior_ctx
            return None

    # ---------------------------------------------------- scripts de servidor
    def iniciar(self):
        if "Global" in self.projeto:
            self._executar("Global", self.projeto["Global"], _Contexto(self.motor), {})
        threading.Thread(target=self._trabalhar, daemon=True, name="scripts").start()
        if "OnStartRunning" in self.projeto:
            self.fila.put(("projeto", "OnStartRunning", {}))

    def parar(self):
        if "OnStopRunning" in self.projeto:
            self._executar("Projeto.OnStopRunning", self.projeto["OnStopRunning"], _Contexto(self.motor), {})
        self._parar.set()
        try:
            self.fila.put_nowait(None)
        except queue.Full:
            pass

    def notificar(self, nome, antigo, novo, qualidade):
        """Chamado pelo motor a cada leitura de tag (precisa ser barato)."""
        scripts = self.tags_com_script.get(nome)
        if not scripts or qualidade != "ok":
            return
        eventos = []
        if "OnRead" in scripts:
            eventos.append("OnRead")
        if "OnValueChanged" in scripts and antigo != novo:
            eventos.append("OnValueChanged")
        for evento in eventos:
            try:
                self.fila.put_nowait(("tag", nome, evento, {"Value": novo, "OldValue": antigo}))
            except queue.Full:
                self.registrar("Fila de scripts cheia: eventos de tag descartados (scripts lentos?)", erro=True)
                return

    def _trabalhar(self):
        while not self._parar.is_set():
            tarefa = self.fila.get()
            if tarefa is None:
                return
            if tarefa[0] == "projeto":
                _, evento, variaveis = tarefa
                self._executar(f"Projeto.{evento}", self.projeto[evento], _Contexto(self.motor), variaveis)
            else:
                _, nome, evento, variaveis = tarefa
                variaveis = dict(variaveis, Me=ObjetoTag(self.motor, nome))
                self._executar(f"{nome}.{evento}", self.tags_com_script[nome][evento], _Contexto(self.motor), variaveis)

    # ------------------------------------------------------ scripts de viewer
    def _sessao(self, sessao_id, visita, tela):
        agora = time.time()
        for chave in [k for k, s in self.sessoes.items() if agora - s["t"] > 1800]:
            del self.sessoes[chave]
        sessao = self.sessoes.get(sessao_id)
        if sessao is None or sessao["tela"] != tela or sessao["visita"] != visita:
            sessao = self.sessoes[sessao_id] = {"tela": tela, "visita": visita, "props": {}}
        sessao["t"] = agora
        return sessao

    def evento_tela(self, sessao_id, visita, nome_tela, nome_item, evento, argumentos, usuario=None):
        """Evento vindo do navegador. Devolve {"comandos", "cancelar", "erro"}."""
        tela = self.telas.get(nome_tela)
        if tela is None:
            return {"comandos": [], "cancelar": False, "erro": f"Tela desconhecida: {nome_tela}"}
        sessao = self._sessao(str(sessao_id)[:64], visita, nome_tela)
        ctx = _Contexto(self.motor, sessao, tela, usuario)
        argumentos = argumentos if isinstance(argumentos, dict) else {}
        n_erro = self._n_erro
        cancelar = False
        if nome_item:  # evento de item
            item = next((i for i in tela["itens"] if i.get("nome") == nome_item), None)
            fonte = ((item or {}).get("scripts") or {}).get(evento, "")
            if item is not None and fonte.strip() and evento in eventos_do_item(item["tipo"]):
                variaveis = {"Me": ObjetoTela(ctx, item), "Screen": ObjetoTelaPai(ctx)}
                for parametro in PARAMETROS.get(evento, ()):
                    variaveis[parametro] = _simples(argumentos.get(parametro))
                if evento == "Validate":
                    variaveis["Cancel"] = False
                ns = self._executar(f"{nome_tela}/{nome_item}.{evento}", fonte, ctx, variaveis)
                cancelar = bool(ns and ns.get("Cancel")) or (evento == "Validate" and ns is None)
        else:  # eventos da tela ("_abrir" = OnPreShow + OnShow)
            scripts = tela.get("scripts") or {}
            for nome_evento in (("OnPreShow", "OnShow") if evento == "_abrir" else (evento,)):
                fonte = scripts.get(nome_evento, "")
                if nome_evento in EVENTOS_TELA and fonte.strip():
                    variaveis = {"Me": ObjetoTelaPai(ctx), "Screen": ObjetoTelaPai(ctx),
                                 "Arg": _simples(argumentos.get("Arg"))}
                    self._executar(f"{nome_tela}.{nome_evento}", fonte, ctx, variaveis)
        erro = self.erro["texto"] if self._n_erro != n_erro and self.erro else None
        return {"comandos": ctx.comandos, "cancelar": cancelar, "erro": erro}
