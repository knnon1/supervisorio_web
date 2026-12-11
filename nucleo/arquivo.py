"""Formato do arquivo de projeto do supervisorio gerado (projeto.dat).

E um formato somente de execucao: o editor nao importa este arquivo.
A edicao e feita apenas a partir do arquivo base (.svbase) / banco do editor.
"""
import json
import zlib

MAGICO = b"SUPERVISORIO-RUNTIME-1\n"
FORMATO_RUNTIME = "supervisorio-runtime"
FORMATO_BASE = "supervisorio-base"


def empacotar(projeto):
    bruto = json.dumps(projeto, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return MAGICO + zlib.compress(bruto, 9)


def desempacotar(dados):
    if not dados.startswith(MAGICO):
        raise ValueError("Arquivo de projeto invalido.")
    return json.loads(zlib.decompress(dados[len(MAGICO):]).decode("utf-8"))
