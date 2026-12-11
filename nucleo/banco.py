"""Banco de dados (opcional): historico de tags e consultas pelos scripts.

Comeca com PostgreSQL, usando a biblioteca pg8000 (100% Python, vai junto no ZIP).
Se o projeto nao tiver banco configurado, nada daqui e carregado.
"""
import collections
import datetime
import re
import threading
import time

NOME_SQL = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
MAX_PENDENTES = 200_000      # linhas guardadas na memoria enquanto o banco esta fora do ar
LOTE = 2000                  # linhas por INSERT
INTERVALO_GRAVACAO_S = 1.0
TEMPO_RECONEXAO_S = 5.0


class ErroBanco(Exception):
    pass


def _identificador(nome, oque):
    nome = str(nome or "").strip()
    if not NOME_SQL.match(nome):
        raise ErroBanco(f"Nome de {oque} invalido: {nome!r} (use letras, numeros e _).")
    return '"' + nome + '"'


def tabela_qualificada(cfg):
    return _identificador(cfg.get("esquema") or "public", "esquema") + "." + \
        _identificador(cfg.get("tabela") or "historico", "tabela")


def conectar(cfg, timeout=8):
    """Abre uma conexao DB-API (parametros no estilo %s)."""
    if (cfg.get("tipo") or "postgresql") != "postgresql":
        raise ErroBanco(f"Tipo de banco nao suportado: {cfg.get('tipo')}")
    try:
        import pg8000.dbapi as pg
    except ImportError as exc:
        raise ErroBanco("Biblioteca pg8000 nao encontrada (pip install pg8000).") from exc
    ssl_context = None
    if cfg.get("ssl"):
        import ssl
        ssl_context = ssl.create_default_context()
        if not cfg.get("ssl_verificar"):
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE
    try:
        conexao = pg.connect(
            user=cfg.get("usuario") or "postgres", password=cfg.get("senha") or None,
            host=cfg.get("host") or "127.0.0.1", port=int(cfg.get("porta") or 5432),
            database=cfg.get("banco") or "postgres", ssl_context=ssl_context, timeout=timeout,
            application_name="supervisorio")
    except Exception as exc:
        raise ErroBanco(_mensagem(exc, cfg)) from exc
    conexao.autocommit = True
    return conexao


def _mensagem(exc, cfg):
    texto = str(exc) or exc.__class__.__name__
    if isinstance(exc.args[0] if exc.args else None, dict):  # erros do servidor vem como dict
        d = exc.args[0]
        texto = d.get("M") or texto
        codigo = d.get("C")
        if codigo == "28P01":
            texto = "usuario ou senha incorretos"
        elif codigo == "3D000":
            texto = f"o banco '{cfg.get('banco')}' nao existe no servidor"
    elif "Can't create a connection" in texto or isinstance(exc, (ConnectionError, OSError)) and not isinstance(exc, TimeoutError):
        texto = "servidor nao responde (confira IP, porta, firewall e se o PostgreSQL aceita conexoes de rede)"
    elif isinstance(exc, TimeoutError) or "timed out" in texto:
        texto = "tempo esgotado aguardando o servidor"
    return f"PostgreSQL {cfg.get('host')}:{cfg.get('porta') or 5432}: {texto}"


def criar_tabela(conexao, cfg):
    tabela = tabela_qualificada(cfg)
    indice = _identificador((cfg.get("tabela") or "historico") + "_tag_data", "indice")
    cur = conexao.cursor()
    if (cfg.get("esquema") or "public") != "public":
        cur.execute(f"CREATE SCHEMA IF NOT EXISTS {_identificador(cfg['esquema'], 'esquema')}")
    cur.execute(f"""CREATE TABLE IF NOT EXISTS {tabela} (
        id bigserial PRIMARY KEY,
        data_hora timestamptz NOT NULL,
        tag varchar(60) NOT NULL,
        valor double precision,
        texto text,
        qualidade varchar(10) NOT NULL)""")
    cur.execute(f"CREATE INDEX IF NOT EXISTS {indice} ON {tabela} (tag, data_hora)")
    cur.close()


def testar(cfg):
    """Usado pelo botao Testar do editor: conecta e (se for gravar historico) cria a tabela."""
    conexao = conectar(cfg)
    try:
        cur = conexao.cursor()
        cur.execute("SELECT version()")
        versao = cur.fetchone()[0].split(",")[0]
        cur.close()
        if cfg.get("historico"):
            criar_tabela(conexao, cfg)
            return f"Conectado: {versao}. Tabela {cfg.get('esquema') or 'public'}.{cfg.get('tabela') or 'historico'} pronta."
        return f"Conectado: {versao}."
    except ErroBanco:
        raise
    except Exception as exc:
        raise ErroBanco(_mensagem(exc, cfg)) from exc
    finally:
        try:
            conexao.close()
        except Exception:
            pass


# --------------------------------------------------------------------------
# Historico: grava as tags marcadas, ao mudar (com banda morta) e periodicamente
# --------------------------------------------------------------------------
class _Gravador(threading.Thread):
    def __init__(self, cfg, parar):
        super().__init__(daemon=True, name=f"banco-{cfg.get('nome')}")
        self.cfg = cfg
        self.parar = parar
        self.fila = collections.deque()
        self.trava = threading.Lock()
        self.descartadas = 0
        self.status = {"nome": cfg.get("nome"), "tipo": "banco", "ok": False, "erro": "Iniciando...",
                       "pendentes": 0, "gravadas": 0}

    def adicionar(self, linha):
        with self.trava:
            if len(self.fila) >= MAX_PENDENTES:
                self.fila.popleft()
                self.descartadas += 1
            self.fila.append(linha)
            self.status["pendentes"] = len(self.fila)

    def _gravar(self, conexao, tabela):
        while True:
            with self.trava:
                lote = [self.fila[i] for i in range(min(LOTE, len(self.fila)))]
            if not lote:
                return
            cur = conexao.cursor()
            cur.executemany(
                f"INSERT INTO {tabela} (data_hora, tag, valor, texto, qualidade) VALUES (%s, %s, %s, %s, %s)", lote)
            cur.close()
            with self.trava:
                for _ in range(len(lote)):
                    self.fila.popleft()
                self.status["pendentes"] = len(self.fila)
            self.status["gravadas"] += len(lote)

    def run(self):
        tabela = tabela_qualificada(self.cfg)
        while True:
            conexao = None
            try:
                conexao = conectar(self.cfg)
                criar_tabela(conexao, self.cfg)
                self.status.update(ok=True, erro="")
                while True:
                    fim = self.parar.wait(INTERVALO_GRAVACAO_S)
                    self._gravar(conexao, tabela)
                    if self.descartadas:
                        self.status["erro"] = f"{self.descartadas} registro(s) descartado(s) com o banco fora do ar"
                    if fim:
                        return
            except Exception as exc:
                texto = str(exc) if isinstance(exc, ErroBanco) else _mensagem(exc, self.cfg)
                self.status.update(ok=False, erro=texto + f" ({len(self.fila)} registro(s) aguardando)")
            finally:
                if conexao is not None:
                    try:
                        conexao.close()
                    except Exception:
                        pass
            if self.parar.wait(TEMPO_RECONEXAO_S):
                return


class Historico:
    """Recebe as publicacoes do motor e decide o que vai para o banco."""

    def __init__(self, bancos, tags):
        self.parar_evento = threading.Event()
        self.gravadores = [_Gravador(b, self.parar_evento) for b in bancos if b.get("historico")]
        self.tags = {t["nome"]: t for t in tags if t.get("historico")}
        self.ultimo = {}  # nome -> (valor, qualidade, momento)
        self.trava = threading.Lock()

    @property
    def ativo(self):
        return bool(self.gravadores and self.tags)

    def iniciar(self):
        for g in self.gravadores:
            g.start()

    def parar(self):
        self.parar_evento.set()
        for g in self.gravadores:
            g.join(timeout=5)

    def status(self):
        return [dict(g.status) for g in self.gravadores]

    def notificar(self, nome, valor, qualidade, agora=None):
        tag = self.tags.get(nome)
        if tag is None or qualidade == "init":
            return
        agora = agora if agora is not None else time.time()
        numero, texto = None, None
        if qualidade == "ok":
            if isinstance(valor, bool):
                numero = 1.0 if valor else 0.0
            elif isinstance(valor, (int, float)):
                numero = float(valor)
            else:
                texto = str(valor)
        with self.trava:
            anterior = self.ultimo.get(nome)
            if anterior is not None and not self._deve_gravar(tag, anterior, numero, texto, qualidade, agora):
                return
            self.ultimo[nome] = (numero if texto is None else texto, qualidade, agora)
        momento = datetime.datetime.fromtimestamp(agora, datetime.timezone.utc)
        for g in self.gravadores:
            g.adicionar((momento, nome, numero, texto, qualidade))

    @staticmethod
    def _deve_gravar(tag, anterior, numero, texto, qualidade, agora):
        valor_ant, qualidade_ant, momento_ant = anterior
        if qualidade != qualidade_ant:
            return True
        periodo = float(tag.get("historico_periodo_s") or 0)
        if periodo > 0 and agora - momento_ant >= periodo:
            return True
        if qualidade != "ok":
            return False
        if texto is not None:
            return texto != valor_ant
        if valor_ant is None or isinstance(valor_ant, str):
            return True
        banda = float(tag.get("banda_morta") or 0)
        return abs(numero - valor_ant) > banda if banda > 0 else numero != valor_ant


# --------------------------------------------------------------------------
# Acesso pelos scripts: Application.GetDatabase("nome")
# --------------------------------------------------------------------------
class ObjetoBanco:
    """Banco visto pelos scripts. Uma conexao por banco, reaberta se cair."""

    def __init__(self, cfg):
        self._cfg = cfg
        self._conexao = None
        self._trava = threading.Lock()

    @property
    def Name(self):
        return self._cfg.get("nome")

    def _executar(self, sql, parametros, buscar):
        if not isinstance(sql, str) or not sql.strip():
            raise ErroBanco("Informe o comando SQL.")
        with self._trava:
            for tentativa in (1, 2):
                if self._conexao is None:
                    self._conexao = conectar(self._cfg)
                try:
                    cur = self._conexao.cursor()
                    cur.execute(sql, tuple(parametros or ()))
                    if buscar:
                        colunas = [c[0] for c in (cur.description or [])]
                        linhas = [dict(zip(colunas, linha)) for linha in cur.fetchall()]
                        cur.close()
                        return linhas
                    total = cur.rowcount
                    cur.close()
                    return total
                except Exception as exc:
                    erro_de_rede = exc.__class__.__name__ in ("InterfaceError", "OperationalError") or \
                        isinstance(exc, (OSError, ConnectionError))
                    if erro_de_rede:
                        try:
                            self._conexao.close()
                        except Exception:
                            pass
                        self._conexao = None
                        if tentativa == 1:
                            continue
                    raise ErroBanco(_mensagem(exc, self._cfg)) from exc

    def Query(self, sql, *parametros):
        """Lista de linhas (dict coluna -> valor). Use %s para os parametros."""
        return self._executar(sql, parametros, True)

    def QueryValue(self, sql, *parametros):
        """Primeira coluna da primeira linha (ou None)."""
        linhas = self._executar(sql, parametros, True)
        return next(iter(linhas[0].values())) if linhas and linhas[0] else None

    def Execute(self, sql, *parametros):
        """INSERT/UPDATE/DELETE: devolve o numero de linhas afetadas."""
        return self._executar(sql, parametros, False)

    def GetHistory(self, tag, minutos=60):
        """Historico gravado da tag nos ultimos N minutos: [(data_hora, valor), ...]."""
        tabela = tabela_qualificada(self._cfg)
        linhas = self._executar(
            f"SELECT data_hora, COALESCE(valor::text, texto) AS v, qualidade FROM {tabela} "
            "WHERE tag = %s AND data_hora >= now() - (%s * interval '1 minute') ORDER BY data_hora",
            (tag, float(minutos)), True)
        return [(l["data_hora"], _numero(l["v"]) if l["qualidade"] == "ok" else None) for l in linhas]

    def historico_agrupado(self, tags, segundos, pontos=1500):
        """Para o grafico: {tag: [[ms, valor|None], ...]} da janela pedida, com no maximo ~'pontos'
        por tag (media de cada intervalo; intervalo so com falha = None)."""
        tabela = tabela_qualificada(self._cfg)
        segundos = max(1.0, float(segundos))
        balde = segundos / max(10, int(pontos))
        linhas = self._executar(
            f"SELECT tag, floor(extract(epoch FROM data_hora) / %s) * %s AS t, "
            f"avg(valor) FILTER (WHERE qualidade = 'ok') AS v FROM {tabela} "
            "WHERE tag = ANY(%s) AND data_hora >= now() - (%s * interval '1 second') "
            "GROUP BY tag, t ORDER BY tag, t",
            (balde, balde, list(tags), segundos), True)
        saida = {t: [] for t in tags}
        for l in linhas:
            saida[l["tag"]].append([int(float(l["t"]) * 1000), None if l["v"] is None else float(l["v"])])
        return saida

    def fechar(self):
        with self._trava:
            if self._conexao is not None:
                try:
                    self._conexao.close()
                except Exception:
                    pass
                self._conexao = None


def _numero(texto):
    try:
        return float(texto)
    except (TypeError, ValueError):
        return texto
