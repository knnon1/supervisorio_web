"""Quadros: uma tela dividida em partes, cada uma mostrando outra tela (como o Quadro do Elipse E3).

Formato guardado em Tela.quadros (None = tela comum):
    {"raiz": no, "borda": px, "arrastar": bool, "esconder_abas": bool}
    no de divisao: {"dir": "linhas" | "colunas", "tam": [% de cada parte], "partes": [no, ...]}
    quadro:        {"nome": "Superior", "tela": "Cabecalho", "ajuste": "ajustar" | "esticar" | "original"}
"""
import re

NOME_QUADRO = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,39}$")
AJUSTES = ("ajustar", "esticar", "original")
MAX_QUADROS = 16
MAX_NIVEIS = 6
TAM_MINIMO = 2.0


def _folha(nome, tela=""):
    return {"nome": nome, "tela": tela, "ajuste": "ajustar"}


def padrao():
    """Cabecalho, area principal e rodape."""
    return {"raiz": {"dir": "linhas", "tam": [12, 78, 10],
                     "partes": [_folha("Superior"), _folha("Meio"), _folha("Inferior")]},
            "borda": 4, "arrastar": False, "esconder_abas": True}


def folhas(quadros):
    """Todos os quadros (folhas da arvore), na ordem em que aparecem."""
    def andar(no):
        if "partes" in no:
            for parte in no["partes"]:
                yield from andar(parte)
        else:
            yield no
    return list(andar(quadros["raiz"])) if quadros else []


def telas_usadas(quadros):
    return [f["tela"] for f in folhas(quadros) if f.get("tela")]


def renomear_tela(quadros, antigo, novo):
    mudou = False
    for folha in folhas(quadros):
        if folha.get("tela") == antigo:
            folha["tela"] = novo
            mudou = True
    return mudou


def limpar(dados):
    """Valida o que vem do editor ou de arquivo. Levanta ValueError com a explicacao."""
    if not isinstance(dados, dict) or not isinstance(dados.get("raiz"), dict):
        raise ValueError("Divisão em quadros inválida.")
    usados = set()

    def no(bruto, nivel):
        if not isinstance(bruto, dict):
            raise ValueError("Divisão em quadros inválida.")
        if "partes" not in bruto:
            nome = str(bruto.get("nome") or "").strip()
            if not NOME_QUADRO.match(nome):
                raise ValueError(f"Nome de quadro inválido: '{nome}'. Use letras, números e _, começando por letra.")
            if nome.lower() in usados:
                raise ValueError(f"Há dois quadros com o nome '{nome}'.")
            usados.add(nome.lower())
            if len(usados) > MAX_QUADROS:
                raise ValueError(f"A tela aceita no máximo {MAX_QUADROS} quadros.")
            ajuste = bruto.get("ajuste")
            return {"nome": nome, "tela": str(bruto.get("tela") or "")[:60],
                    "ajuste": ajuste if ajuste in AJUSTES else "ajustar"}
        partes, tam = bruto["partes"], bruto.get("tam")
        if nivel >= MAX_NIVEIS:
            raise ValueError(f"Os quadros podem ser divididos em até {MAX_NIVEIS} níveis.")
        if bruto.get("dir") not in ("linhas", "colunas") or not isinstance(partes, list) or len(partes) < 2:
            raise ValueError("Divisão em quadros inválida.")
        try:
            tam = [float(t) for t in tam]
        except (TypeError, ValueError):
            raise ValueError("Tamanho de quadro inválido.")
        if len(tam) != len(partes) or any(not (0 < t < 1e6) for t in tam):
            raise ValueError("Tamanho de quadro inválido.")
        soma = sum(tam)
        tam = [max(t * 100 / soma, TAM_MINIMO) for t in tam]
        soma = sum(tam)
        return {"dir": bruto["dir"], "tam": [round(t * 100 / soma, 2) for t in tam],
                "partes": [no(p, nivel + 1) for p in partes]}

    raiz = no(dados["raiz"], 0)
    try:
        borda = max(0, min(20, int(dados.get("borda", 4))))
    except (TypeError, ValueError):
        borda = 4
    return {"raiz": raiz, "borda": borda, "arrastar": bool(dados.get("arrastar")),
            "esconder_abas": bool(dados.get("esconder_abas"))}
