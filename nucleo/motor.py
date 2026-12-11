"""Motor de aquisicao: uma thread por conexao le as tags ciclicamente,
mantem a tabela de valores e aplica as escritas pedidas pelas telas."""
import queue
import threading
import time

from .acesso import Acesso, AcessoNegado
from .drivers import criar_driver

TEMPO_RECONEXAO_S = 3.0


class _Canal(threading.Thread):
    def __init__(self, motor, conexao, tags):
        super().__init__(daemon=True, name=f"canal-{conexao['nome']}")
        self.motor = motor
        self.conexao = conexao
        self.tags = tags
        self.escritas = queue.Queue()
        self.status = {"nome": conexao["nome"], "tipo": conexao["tipo"], "ok": False, "erro": "Iniciando..."}

    def _marcar_falha(self, mensagem):
        self.status.update(ok=False, erro=mensagem)
        for tag in self.tags:
            self.motor._publicar(tag["nome"], None, "erro")

    def _aplicar_escritas(self, driver):
        while True:
            try:
                tag, valor = self.escritas.get_nowait()
            except queue.Empty:
                return
            try:
                driver.escrever(tag, valor)
                self.motor.ultimo_erro_escrita = ""
            except Exception as exc:  # falha de uma escrita nao derruba o canal
                self.motor.ultimo_erro_escrita = f"{tag['nome']}: {exc}"

    def run(self):
        intervalo = max(int(self.conexao.get("intervalo_ms") or 1000), 100) / 1000.0
        parar = self.motor._parar
        while not parar.is_set():
            driver = criar_driver(self.conexao)
            try:
                driver.conectar()
                self.status.update(ok=True, erro="")
                while not parar.is_set():
                    inicio = time.time()
                    self._aplicar_escritas(driver)
                    for nome, valor in driver.ler(self.tags).items():
                        if isinstance(valor, Exception):
                            self.motor._publicar(nome, None, "erro")
                        else:
                            self.motor._publicar(nome, valor, "ok")
                    # espera curta para as escritas terem resposta rapida
                    while not parar.is_set() and time.time() - inicio < intervalo:
                        if not self.escritas.empty():
                            break
                        time.sleep(0.02)
            except Exception as exc:
                self._marcar_falha(str(exc) or exc.__class__.__name__)
            finally:
                driver.desconectar()
            parar.wait(TEMPO_RECONEXAO_S)
        self.status.update(ok=False, erro="Parado")


class Motor:
    """Recebe o projeto compilado (dict) e mantem os valores das tags."""

    def __init__(self, projeto, ocioso_s=0):
        self.projeto = projeto
        self.ocioso_s = ocioso_s  # >0: para sozinho se ninguem consultar (uso no editor)
        self.ultimo_acesso = time.time()
        self.ultimo_erro_escrita = ""
        self._parar = threading.Event()
        self._trava = threading.Lock()
        self._valores = {}
        self._tags = {t["nome"]: t for t in projeto.get("tags", [])}
        self._canais = {}
        self.scripts = None
        self.historico = None  # so existe se o projeto tiver banco de dados com historico
        self._bancos = {b["nome"]: b for b in projeto.get("bancos", [])}
        self._objetos_banco = {}
        self.acesso = Acesso(projeto)
        for nome in self._tags:
            self._valores[nome] = {"v": None, "q": "init"}

    def _publicar(self, nome, valor, qualidade):
        with self._trava:
            antigo = self._valores.get(nome, {}).get("v")
            self._valores[nome] = {"v": valor, "q": qualidade}
        if self.historico is not None:
            self.historico.notificar(nome, valor, qualidade)
        if self.scripts is not None:
            self.scripts.notificar(nome, antigo, valor, qualidade)

    # ---- consultas usadas pelos scripts
    def existe(self, nome):
        return nome in self._tags

    def valor(self, nome):
        with self._trava:
            return self._valores.get(nome, {}).get("v")

    def qualidade(self, nome):
        with self._trava:
            return self._valores.get(nome, {}).get("q")

    def banco(self, nome):
        """Objeto de banco para os scripts (Application.GetDatabase)."""
        if nome not in self._bancos:
            raise KeyError(nome)
        if nome not in self._objetos_banco:
            from .banco import ObjetoBanco
            self._objetos_banco[nome] = ObjetoBanco(self._bancos[nome])
        return self._objetos_banco[nome]

    def historico_tags(self, tags, segundos, token=None):
        """Historico gravado no banco para o grafico de tendencia."""
        if not self.acesso.pode_ver(token):
            return {"ok": False, "erro": "login", "tags": {}}
        banco = next((b for b in self._bancos.values() if b.get("historico")), None)
        if banco is None:
            return {"ok": False, "erro": "sem banco de historico", "tags": {}}
        validas = [t for t in tags if t in self._tags and self._tags[t].get("historico")][:8]
        if not validas:
            return {"ok": True, "tags": {}}
        segundos = min(max(float(segundos or 60), 1), 31 * 86400)
        try:
            return {"ok": True, "tags": self.banco(banco["nome"]).historico_agrupado(validas, segundos)}
        except Exception as exc:
            return {"ok": False, "erro": str(exc), "tags": {}}

    def iniciar(self):
        from .scripts import Scripts
        if any(b.get("historico") for b in self._bancos.values()):
            from .banco import Historico
            historico = Historico(list(self._bancos.values()), list(self._tags.values()))
            if historico.ativo:
                historico.iniciar()
                self.historico = historico
        self.scripts = Scripts(self, self.projeto)
        self.scripts.iniciar()
        for conexao in self.projeto.get("conexoes", []):
            tags = [t for t in self._tags.values() if t["conexao"] == conexao["id"]]
            canal = _Canal(self, conexao, tags)
            self._canais[conexao["id"]] = canal
            canal.start()
        if self.ocioso_s:
            threading.Thread(target=self._vigiar, daemon=True).start()

    def _vigiar(self):
        while not self._parar.wait(1.0):
            if time.time() - self.ultimo_acesso > self.ocioso_s:
                self.parar()

    def parar(self):
        if self._parar.is_set():
            return
        self._parar.set()
        if self.scripts is not None:
            self.scripts.parar()
        if self.historico is not None:
            self.historico.parar()
        for objeto in self._objetos_banco.values():
            objeto.fechar()

    @property
    def ativo(self):
        return not self._parar.is_set()

    def estado(self, token=None):
        self.ultimo_acesso = time.time()
        if not self.acesso.pode_ver(token):
            return {"bloqueado": True, "usuario": self.acesso.publico(None), "valores": {}, "conexoes": [], "bancos": [],
                    "erro_escrita": "", "erro_script": None}
        with self._trava:
            valores = dict(self._valores)
        return {
            "valores": valores,
            "conexoes": [dict(c.status) for c in self._canais.values()],
            "bancos": self.historico.status() if self.historico is not None else [],
            "erro_escrita": self.ultimo_erro_escrita,
            "erro_script": self.scripts.erro if self.scripts is not None else None,
            "usuario": self.acesso.publico(token),
        }

    def projeto_cliente(self, token=None):
        """O que o navegador recebe: telas sem o codigo dos scripts (e nada antes do login, se exigido)."""
        from .scripts import visao_cliente
        acesso = {"usuarios": self.acesso.ativo, "exigir_login": self.acesso.exigir_login,
                  "usuario": self.acesso.publico(token)}
        if not self.acesso.pode_ver(token):
            return {"nome": self.projeto["nome"], "bloqueado": True, "acesso": acesso, "telas": [], "classes": []}
        return {"nome": self.projeto["nome"], "tela_inicial": self.projeto.get("tela_inicial"),
                "telas": visao_cliente(self.projeto.get("telas", [])),
                "classes": self.projeto.get("classes", []), "acesso": acesso}

    def evento(self, pedido, token=None):
        """Evento de tela/item vindo do navegador."""
        try:
            if not self.acesso.pode_ver(token):
                raise AcessoNegado("Entre com um usuário.")
            usuario = self.acesso.checar_evento(token, pedido.get("tela"), pedido.get("item"))
        except AcessoNegado as exc:
            return {"comandos": [], "cancelar": True, "erro": None, "negado": str(exc)}
        if self.scripts is None:
            return {"comandos": [], "cancelar": False, "erro": None}
        return self.scripts.evento_tela(pedido.get("sessao", ""), pedido.get("visita"), pedido.get("tela"),
                                        pedido.get("item"), pedido.get("evento"), pedido.get("args"), usuario)

    # ---- usuarios
    def registrar(self, texto):
        if self.scripts is not None:
            self.scripts.registrar(texto)
        else:
            print(texto, flush=True)

    def entrar(self, pedido):
        """Login: devolve {"token", "usuario"}; AcessoNegado se usuario/senha errados."""
        try:
            token, publico = self.acesso.entrar(pedido.get("usuario"), pedido.get("senha"))
        except AcessoNegado:
            self.registrar(f"[acesso] tentativa de login recusada: {str(pedido.get('usuario'))[:40]!r}")
            raise
        self.registrar(f"[acesso] {publico['usuario']} entrou (nivel {publico['nivel']})")
        return {"token": token, "usuario": publico}

    def sair(self, token):
        s = self.acesso.sair(token)
        if s:
            self.registrar(f"[acesso] {s['usuario']} saiu")

    def escrever_cliente(self, pedido, token=None):
        """Escrita pedida pelo navegador: confere o nivel de acesso antes."""
        if not self.acesso.pode_ver(token):
            raise AcessoNegado("Entre com um usuário.")
        tag = str(pedido.get("tag"))
        sessao = self.acesso.checar_escrita(token, tag)
        self.escrever(tag, pedido.get("valor"))
        if self.acesso.ativo:
            self.registrar(f"[acesso] {sessao['usuario'] or '(sem usuario)'} escreveu {tag} = {pedido.get('valor')!r}")

    def escrever(self, nome, valor):
        tag = self._tags.get(nome)
        if tag is None:
            raise ValueError(f"Tag desconhecida: {nome}")
        canal = self._canais.get(tag["conexao"])
        if canal is None:
            raise ValueError(f"Tag sem conexao: {nome}")
        canal.escritas.put((tag, valor))
