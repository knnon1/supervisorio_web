"""Servidor do supervisorio gerado.

Usa apenas a biblioteca padrao do Python + os drivers de CLP incluidos em libs/.
Uso:  python servidor.py [--porta 8080] [--host 0.0.0.0]
"""
import argparse
import json
import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(RAIZ, "libs"))
sys.path.insert(0, RAIZ)

from nucleo.arquivo import desempacotar  # noqa: E402
from nucleo.acesso import AcessoNegado  # noqa: E402
from nucleo.motor import Motor  # noqa: E402

PASTA_WEB = os.path.join(RAIZ, "web")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("image/svg+xml", ".svg")
PROJETO = None
MOTOR = None


class Manipulador(BaseHTTPRequestHandler):
    server_version = "Supervisorio/1.0"

    def log_message(self, formato, *args):  # silencia o log de cada requisicao
        pass

    def _json(self, dados, status=200):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _arquivo(self, caminho_url):
        from urllib.parse import unquote
        relativo = unquote(caminho_url).lstrip("/") or "index.html"
        caminho = os.path.normpath(os.path.join(PASTA_WEB, relativo))
        if not caminho.startswith(PASTA_WEB + os.sep) or not os.path.isfile(caminho):
            self.send_error(404, "Nao encontrado")
            return
        with open(caminho, "rb") as arq:
            corpo = arq.read()
        tipo = mimetypes.guess_type(caminho)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo.endswith("javascript"):
            tipo += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        if tipo.startswith("image/"):  # SVG aberto direto no navegador nao pode rodar script
            self.send_header("Content-Security-Policy", "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox")
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        caminho = self.path.split("?", 1)[0]
        token = self.headers.get("X-Sessao-Usuario")
        if caminho == "/api/projeto":
            self._json(MOTOR.projeto_cliente(token))
        elif caminho == "/api/estado":
            self._json(MOTOR.estado(token))
        elif caminho == "/api/historico":
            from urllib.parse import parse_qs, urlsplit
            q = parse_qs(urlsplit(self.path).query)
            tags = [t for t in (q.get("tags", [""])[0]).split(",") if t]
            try:
                segundos = float(q.get("segundos", ["60"])[0])
            except ValueError:
                segundos = 60
            self._json(MOTOR.historico_tags(tags, segundos, token))
        else:
            self._arquivo(caminho)

    def do_POST(self):
        caminho = self.path.split("?", 1)[0]
        if caminho not in ("/api/escrever", "/api/evento", "/api/entrar", "/api/sair"):
            self.send_error(404, "Nao encontrado")
            return
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
            if tamanho > 1_000_000:
                raise ValueError("Requisicao grande demais.")
            pedido = json.loads(self.rfile.read(tamanho).decode("utf-8"))
            token = self.headers.get("X-Sessao-Usuario")
            if caminho == "/api/evento":
                self._json(dict(MOTOR.evento(pedido, token), ok=True))
            elif caminho == "/api/entrar":
                self._json(dict(MOTOR.entrar(pedido), ok=True))
            elif caminho == "/api/sair":
                MOTOR.sair(token)
                self._json({"ok": True})
            else:
                MOTOR.escrever_cliente(pedido, token)
                self._json({"ok": True})
        except AcessoNegado as exc:
            self._json({"ok": False, "erro": str(exc), "negado": True}, status=403)
        except Exception as exc:
            self._json({"ok": False, "erro": str(exc)}, status=400)


def main():
    global PROJETO, MOTOR
    with open(os.path.join(RAIZ, "projeto.dat"), "rb") as arq:
        PROJETO = desempacotar(arq.read())

    parser = argparse.ArgumentParser(description="Supervisorio web")
    parser.add_argument("--porta", type=int, default=int(PROJETO.get("porta") or 8080))
    parser.add_argument("--host", default="0.0.0.0",
                        help="0.0.0.0 = acessivel pela rede; 127.0.0.1 = somente este computador")
    args = parser.parse_args()

    MOTOR = Motor(PROJETO)
    MOTOR.iniciar()
    servidor = ThreadingHTTPServer((args.host, args.porta), Manipulador)
    servidor.daemon_threads = True
    print(f"Supervisorio '{PROJETO['nome']}' em execucao.")
    print(f"Abra no navegador: http://localhost:{args.porta}/")
    print("Pressione Ctrl+C para encerrar.")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        MOTOR.parar()
        servidor.server_close()


if __name__ == "__main__":
    main()
