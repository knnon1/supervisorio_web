"""Usuarios e niveis de acesso do supervisorio.

Niveis vao de 0 (livre, sem login) a 9 (administrador). Cada tela, item de comando
e tag pode exigir um nivel minimo. A checagem vale no servidor: o navegador so
esconde/bloqueia por conveniencia.
"""
import hashlib
import hmac
import secrets
import threading
import time

NIVEL_MAX = 9
ITERACOES = 120_000
TENTATIVAS = 5          # erros seguidos antes de bloquear o usuario
BLOQUEIO_S = 60
ANONIMO = {"usuario": "", "nome": "", "nivel": 0}
TIPOS_COMANDO = ("botao", "entrada")   # itens que escrevem em tags pelo navegador


class AcessoNegado(Exception):
    pass


def gerar_hash(senha):
    sal = secrets.token_hex(16)
    dig = hashlib.pbkdf2_hmac("sha256", str(senha).encode("utf-8"), bytes.fromhex(sal), ITERACOES).hex()
    return f"pbkdf2_sha256${ITERACOES}${sal}${dig}"


def conferir_senha(senha, guardado):
    try:
        algoritmo, iteracoes, sal, dig = str(guardado).split("$")
        if algoritmo != "pbkdf2_sha256":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", str(senha).encode("utf-8"), bytes.fromhex(sal), int(iteracoes)).hex()
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calc, dig)


def nivel(valor):
    try:
        return min(max(int(valor or 0), 0), NIVEL_MAX)
    except (TypeError, ValueError):
        return 0


def niveis_de_escrita(projeto):
    """tag -> nivel minimo para o navegador escrever nela.

    Uma tag so pode ser escrita pelo navegador se algum botao/entrada escrever nela
    (direto ou pela janela de uma classe, via @propriedade). Vale o menor nivel entre
    esses itens (nivel do item, da tela e do objeto), nunca abaixo do nivel da propria tag.
    """
    tags = {t["nome"]: nivel(t.get("nivel")) for t in projeto.get("tags", [])}
    telas = projeto.get("telas", [])
    janelas = {}
    for tela in telas:
        if tela.get("classe"):
            janelas.setdefault(tela["classe"], []).append(tela)
    menor = {}

    def anotar(tag, n):
        if tag in tags:
            menor[tag] = min(menor.get(tag, NIVEL_MAX + 1), n)

    instancias = {}   # classe -> [(objeto, nivel da tela onde esta)]
    for tela in telas:
        if tela.get("classe"):
            continue
        for item in tela.get("itens", []):
            if item.get("tipo") == "objeto":
                instancias.setdefault(item.get("classe"), []).append((item, nivel(tela.get("nivel"))))
    for tela in telas:
        n_tela = nivel(tela.get("nivel"))
        for item in tela.get("itens", []):
            if item.get("tipo") not in TIPOS_COMANDO or not item.get("tag"):
                continue
            n = max(n_tela, nivel(item.get("nivel")))
            tag = str(item["tag"])
            if not tag.startswith("@"):
                anotar(tag, n)
            elif tela.get("classe"):
                for objeto, n_tela_obj in instancias.get(tela["classe"], []):
                    destino = objeto.get("tag_" + tag[1:])
                    if destino:
                        anotar(destino, max(n, nivel(objeto.get("nivel")), n_tela_obj))
    return {t: max(n_tag, menor[t]) if t in menor else None for t, n_tag in tags.items()}


class Acesso:
    def __init__(self, projeto):
        cfg = projeto.get("acesso") or {}
        self.usuarios = {u["nome"].lower(): u for u in projeto.get("usuarios", [])}
        self.ativo = bool(self.usuarios)
        self.exigir_login = self.ativo and bool(cfg.get("exigir_login"))
        self.sessao_s = max(int(cfg.get("sessao_minutos") or 0), 0) * 60
        self.escrita = niveis_de_escrita(projeto)
        self.telas = {t["nome"]: t for t in projeto.get("telas", [])}
        self._sessoes = {}
        self._falhas = {}
        self._trava = threading.Lock()

    # ------------------------------------------------------------ sessoes
    def entrar(self, usuario, senha):
        chave = str(usuario or "").strip().lower()
        with self._trava:
            falhas, desde = self._falhas.get(chave, (0, 0))
            if falhas >= TENTATIVAS and time.time() - desde < BLOQUEIO_S:
                raise AcessoNegado(f"Muitas tentativas. Aguarde {BLOQUEIO_S} s.")
        u = self.usuarios.get(chave)
        if u is None or not conferir_senha(senha, u.get("hash", "")):
            with self._trava:
                falhas, _ = self._falhas.get(chave, (0, 0))
                self._falhas[chave] = (falhas + 1, time.time())
            time.sleep(0.3)
            raise AcessoNegado("Usuário ou senha incorretos.")
        token = secrets.token_urlsafe(24)
        with self._trava:
            self._falhas.pop(chave, None)
            self._sessoes[token] = {"usuario": u["nome"], "nome": u.get("nome_completo") or u["nome"],
                                    "nivel": nivel(u.get("nivel")), "t": time.time()}
        return token, self.publico(token)

    def sair(self, token):
        with self._trava:
            return self._sessoes.pop(str(token or ""), None)

    def sessao(self, token, renovar=False):
        """Dados do usuario do token (ou anonimo). renovar=True conta como atividade."""
        if not token:
            return ANONIMO
        agora = time.time()
        with self._trava:
            s = self._sessoes.get(str(token))
            if s is None:
                return ANONIMO
            if self.sessao_s and agora - s["t"] > self.sessao_s:
                del self._sessoes[str(token)]
                return ANONIMO
            if renovar:
                s["t"] = agora
            return s

    def publico(self, token):
        s = self.sessao(token)
        return {"usuario": s["usuario"], "nome": s["nome"], "nivel": s["nivel"]}

    # ------------------------------------------------------------ regras
    def pode_ver(self, token):
        return not self.exigir_login or bool(self.sessao(token)["usuario"])

    def exigir(self, token, minimo, oque):
        if not self.ativo or minimo <= 0:
            return self.sessao(token, renovar=True)
        s = self.sessao(token, renovar=True)
        if s["nivel"] < minimo:
            quem = f"o usuário {s['usuario']} (nível {s['nivel']})" if s["usuario"] else "quem não entrou com usuário"
            raise AcessoNegado(f"Acesso negado: {oque} exige nível {minimo}; {quem} não tem acesso.")
        return s

    def checar_escrita(self, token, tag):
        if not self.ativo:
            return self.sessao(token, renovar=True)
        minimo = self.escrita.get(tag)
        if minimo is None:
            raise AcessoNegado(f"Acesso negado: nenhum comando das telas escreve na tag {tag}.")
        return self.exigir(token, minimo, f"escrever em {tag}")

    def checar_evento(self, token, nome_tela, nome_item):
        tela = self.telas.get(nome_tela) or {}
        minimo = nivel(tela.get("nivel"))
        if nome_item:
            item = next((i for i in tela.get("itens", []) if i.get("nome") == nome_item), {})
            minimo = max(minimo, nivel(item.get("nivel")))
        return self.exigir(token, minimo, f"o comando {nome_item or nome_tela}")
