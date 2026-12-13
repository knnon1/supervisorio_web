"""Compilacao do projeto, arquivo base (editavel) e geracao do ZIP do supervisorio."""
import base64
import importlib.util
import io
import json
import os
import re
import sys
import zipfile
from pathlib import Path

from django.conf import settings
from django.db import transaction

from nucleo.arquivo import FORMATO_BASE, FORMATO_RUNTIME, MAGICO, empacotar
from nucleo.drivers import (ErroDriver, criar_driver, interpretar_endereco_fins, interpretar_endereco_mc,
                            interpretar_endereco_modbus, interpretar_endereco_opcua, interpretar_endereco_s7)
from nucleo.motor import Motor
from nucleo.scripts import (EVENTOS_PROJETO, EVENTOS_TAG, EVENTOS_TELA, PREFIXOS_ITEM, eventos_do_item,
                            verificar)

from . import quadros as modulo_quadros
from .models import TIPOS_BANCO, TIPOS_CONEXAO, TIPOS_DADO, BancoDados, Classe, Conexao, Imagem, Projeto, Tag, Tela, Usuario

VERSAO = 1
EXTENSAO_BASE = ".svbase"
MAX_ITENS_POR_TELA = 2000
MAX_SCRIPT = 100_000
NOME_ITEM = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,59}$")


class ErroProjeto(Exception):
    pass


# --------------------------------------------------------------------------
# Itens de tela
# --------------------------------------------------------------------------
def limpar_scripts(scripts, eventos, onde=""):
    """Valida {evento: codigo}; descarta vazios e recusa erro de sintaxe."""
    if scripts in (None, ""):
        return {}
    if not isinstance(scripts, dict):
        raise ErroProjeto("Scripts invalidos.")
    limpos = {}
    for evento, codigo in scripts.items():
        if evento not in eventos or not isinstance(codigo, str):
            raise ErroProjeto(f"{onde}evento de script desconhecido: {evento}")
        codigo = codigo.replace("\r\n", "\n").replace("\t", "    ")
        if not codigo.strip():
            continue
        if len(codigo) > MAX_SCRIPT:
            raise ErroProjeto(f"{onde}script {evento} grande demais.")
        problema = verificar(codigo)
        if problema:
            raise ErroProjeto(f"{onde}script {evento}, linha {problema[0]}: erro de sintaxe ({problema[1]}).")
        limpos[evento] = codigo
    return limpos


def limpar_quadros(dados):
    """None = tela comum; senao, a divisao em quadros validada."""
    if dados is None:
        return None
    try:
        return modulo_quadros.limpar(dados)
    except ValueError as exc:
        raise ErroProjeto(str(exc))


def limpar_itens(itens):
    """Valida a lista de itens vinda do editor / arquivo base."""
    if not isinstance(itens, list):
        raise ErroProjeto("Lista de itens invalida.")
    if len(itens) > MAX_ITENS_POR_TELA:
        raise ErroProjeto(f"A tela aceita no maximo {MAX_ITENS_POR_TELA} itens.")
    limpos = []
    for item in itens:
        if not isinstance(item, dict) or not isinstance(item.get("tipo"), str):
            raise ErroProjeto("Item de tela invalido.")
        novo = {}
        for chave, valor in item.items():
            if isinstance(chave, str) and (valor is None or isinstance(valor, (str, int, float, bool))):
                novo[chave] = valor
        for chave in ("x", "y", "w", "h"):
            try:
                novo[chave] = int(round(float(novo.get(chave, 0))))
            except (TypeError, ValueError):
                raise ErroProjeto("Posicao ou tamanho de item invalido.")
        novo["w"] = max(novo["w"], 4)
        novo["h"] = max(novo["h"], 4)
        limpos.append((novo, item.get("scripts")))
    # nomes unicos por tela (os scripts acham os itens pelo nome, como no E3)
    usados = set()
    for novo, _ in limpos:
        nome = novo.get("nome")
        if isinstance(nome, str) and NOME_ITEM.match(nome) and nome not in usados:
            usados.add(nome)
        else:
            novo.pop("nome", None)
    for novo, scripts in limpos:
        if "nome" not in novo:
            prefixo, n = PREFIXOS_ITEM.get(novo["tipo"], "Item"), 1
            if novo["tipo"] == "objeto" and NOME_ITEM.match(str(novo.get("classe") or "")):
                prefixo = novo["classe"][:50]
            while f"{prefixo}{n}" in usados:
                n += 1
            novo["nome"] = f"{prefixo}{n}"
            usados.add(novo["nome"])
        scripts = limpar_scripts(scripts, eventos_do_item(novo["tipo"]), f"Item {novo['nome']}: ")
        if scripts:
            novo["scripts"] = scripts
    return [novo for novo, _ in limpos]


CAMPOS_TAG = ("tag", "tag2", "tag3", "tag4")  # o grafico usa ate 4 tags


def campos_tag(item):
    """Campos do item que guardam nomes de tags (objetos de classe usam tag_<propriedade>)."""
    if item.get("tipo") == "objeto":
        return [c for c in item if c.startswith("tag_")]
    return list(CAMPOS_TAG)


def tags_do_item(item):
    """Tags reais usadas pelo item ('@prop' = propriedade do objeto que abriu a janela, nao e tag)."""
    return [item[c] for c in campos_tag(item) if item.get(c) and not str(item[c]).startswith("@")]


def props_objeto_do_item(item):
    return [str(item[c])[1:] for c in campos_tag(item) if str(item.get(c) or "").startswith("@")]


def renomear_referencia(projeto, chave, antigo, novo):
    """Atualiza os itens das telas quando uma tag ou tela muda de nome."""
    if antigo == novo:
        return
    for tela in projeto.telas.all():
        alterou = False
        for item in tela.itens:
            for campo in (campos_tag(item) if chave == "tag" else (chave,)):
                if item.get(campo) == antigo:
                    item[campo] = novo
                    alterou = True
        if chave == "classe" and tela.classe == antigo:
            tela.classe = novo
            alterou = True
        if chave == "tela" and tela.quadros and modulo_quadros.renomear_tela(tela.quadros, antigo, novo):
            alterou = True
        if alterou:
            tela.save(update_fields=["itens", "classe", "quadros"])
    if chave == "tela":
        projeto.classes.filter(janela=antigo).update(janela=novo)


def uso_das_tags(projeto):
    """nome da tag -> quantidade de itens que a utilizam."""
    uso = {}
    for tela in projeto.telas.all():
        for item in tela.itens:
            for tag in tags_do_item(item):
                uso[tag] = uso.get(tag, 0) + 1
    return uso


# --------------------------------------------------------------------------
# Classes de objetos (Valvula, Motor...): pecas + propriedades + animacoes
# --------------------------------------------------------------------------
TIPOS_PECA = ("forma", "retangulo", "lampada", "texto", "valor", "barra", "imagem")
TIPOS_PROP_CLASSE = ("bool", "numero", "texto")
OPERADORES_ANIMACAO = ("ligado", "desligado", "=", "!=", ">", ">=", "<", "<=", "falha")
MAX_PECAS = 200
MAX_PROPRIEDADES = 40
RESERVADOS_CLASSE = {"Name", "Value", "Screen", "X", "Y", "Width", "Height", "Visible", "Enabled",
                     "x", "y", "w", "h", "visivel", "habilitado", "nome", "tipo", "classe"}


def _converter_padrao(valor, tipo):
    if tipo == "bool":
        return valor is True or str(valor).strip().lower() in ("1", "true", "sim", "verdadeiro", "ligado")
    if tipo == "numero":
        try:
            return float(valor) if float(valor) != int(float(valor)) else int(float(valor))
        except (TypeError, ValueError):
            return 0
    return "" if valor is None else str(valor)[:200]


def limpar_propriedades(propriedades):
    if not isinstance(propriedades, list):
        raise ErroProjeto("Lista de propriedades invalida.")
    if len(propriedades) > MAX_PROPRIEDADES:
        raise ErroProjeto(f"A classe aceita no maximo {MAX_PROPRIEDADES} propriedades.")
    limpas, nomes = [], set()
    for p in propriedades:
        if not isinstance(p, dict):
            raise ErroProjeto("Propriedade invalida.")
        nome = str(p.get("nome") or "").strip()
        if not NOME_ITEM.match(nome) or len(nome) > 40:
            raise ErroProjeto(f"Nome de propriedade invalido: '{nome}'. Use letras, numeros e _, comecando por letra.")
        if nome in RESERVADOS_CLASSE:
            raise ErroProjeto(f"'{nome}' e um nome reservado; escolha outro para a propriedade.")
        if nome in nomes:
            raise ErroProjeto(f"Propriedade repetida: '{nome}'.")
        nomes.add(nome)
        tipo = p.get("tipo") if p.get("tipo") in TIPOS_PROP_CLASSE else "bool"
        limpas.append({"nome": nome, "tipo": tipo, "padrao": _converter_padrao(p.get("padrao"), tipo),
                       "descricao": str(p.get("descricao") or "")[:200]})
    return limpas


def limpar_pecas(itens, propriedades):
    """Pecas da classe: itens simples (sem scripts) com regras de animacao."""
    if not isinstance(itens, list) or len(itens) > MAX_PECAS:
        raise ErroProjeto(f"A classe aceita no maximo {MAX_PECAS} pecas.")
    for item in itens:
        if not isinstance(item, dict) or item.get("tipo") not in TIPOS_PECA:
            raise ErroProjeto(f"Tipo de peca nao permitido em classe: {item.get('tipo') if isinstance(item, dict) else item}.")
    animacoes = [item.get("animacoes") for item in itens]
    limpos = limpar_itens([{k: v for k, v in item.items() if k not in ("animacoes", "scripts")} for item in itens])
    nomes_props = {p["nome"] for p in propriedades}
    for peca, regras in zip(limpos, animacoes):
        if peca.get("tag") and peca["tag"] not in nomes_props:
            peca["tag"] = ""
        boas = []
        for regra in regras if isinstance(regras, list) else []:
            if not isinstance(regra, dict):
                continue
            prop, op, attr = regra.get("prop"), regra.get("op"), str(regra.get("attr") or "")
            if prop not in nomes_props or op not in OPERADORES_ANIMACAO or not re.match(r"^_?[a-z_0-9]{1,40}$", attr):
                continue
            if attr in ("tipo", "nome", "tag", "x", "y", "w", "h"):
                continue
            boas.append({"prop": prop, "op": op, "valor": str(regra.get("valor") if regra.get("valor") is not None else "")[:100],
                         "attr": attr, "res": str(regra.get("res") if regra.get("res") is not None else "")[:200]})
        if len(boas) > 50:
            raise ErroProjeto(f"Peca {peca['nome']}: no maximo 50 animacoes.")
        if boas:
            peca["animacoes"] = boas
    return limpos


def criar_classe(projeto, dados):
    """Cria uma classe a partir do dicionario exportado (arquivo base / tela)."""
    propriedades = limpar_propriedades(dados.get("propriedades") or [])
    classe = Classe(projeto=projeto, nome=str(dados.get("nome") or "")[:40], descricao=str(dados.get("descricao") or "")[:200],
                    largura=int(dados.get("largura") or 80), altura=int(dados.get("altura") or 80),
                    janela=str(dados.get("janela") or "")[:60], propriedades=propriedades, itens=limpar_pecas(dados.get("itens") or [], propriedades))
    classe.full_clean(exclude=["projeto"])
    classe.save()
    return classe


def instancias_da_classe(projeto, nome):
    return sum(1 for tela in projeto.telas.all() for i in tela.itens if i.get("tipo") == "objeto" and i.get("classe") == nome)


# --------------------------------------------------------------------------
# Imagens do projeto
# --------------------------------------------------------------------------
MAX_IMAGEM = 10 * 1024 * 1024
TIPOS_IMAGEM = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp",
                "image/bmp": ".bmp", "image/svg+xml": ".svg"}
CAMPOS_IMAGEM = ("imagem", "imagem_ligado")  # propriedades de item que apontam para imagens


def tipo_da_imagem(dados):
    """Descobre o tipo pelo conteudo (nao confia na extensao)."""
    if dados.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if dados.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if dados[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if dados[:4] == b"RIFF" and dados[8:12] == b"WEBP":
        return "image/webp"
    if dados[:2] == b"BM":
        return "image/bmp"
    inicio = dados[:4096].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if (inicio.startswith(b"<?xml") or inicio.startswith(b"<svg") or inicio.startswith(b"<!--")) and b"<svg" in inicio:
        return "image/svg+xml"
    return None


def nome_imagem(nome_original, tipo):
    """Nome seguro (vira nome de arquivo no ZIP) com a extensao certa para o tipo."""
    base = os.path.basename(str(nome_original).replace("\\", "/"))
    base = os.path.splitext(base)[0]
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", base).strip("_")[:80] or "imagem"
    return base + TIPOS_IMAGEM[tipo]


def salvar_imagem(projeto, nome_original, dados):
    """Cria ou substitui (mesmo nome) uma imagem. Devolve (imagem, substituiu)."""
    if len(dados) > MAX_IMAGEM:
        raise ErroProjeto(f"{nome_original}: maior que {MAX_IMAGEM // (1024 * 1024)} MB.")
    tipo = tipo_da_imagem(dados)
    if tipo is None:
        raise ErroProjeto(f"{nome_original}: formato nao reconhecido (use PNG, JPG, GIF, WEBP, BMP ou SVG).")
    nome = nome_imagem(nome_original, tipo)
    imagem, criada = Imagem.objects.update_or_create(
        projeto=projeto, nome=nome, defaults={"tipo": tipo, "dados": dados, "tamanho": len(dados)})
    return imagem, not criada


def uso_das_imagens(projeto):
    """nome da imagem -> quantidade de usos (itens e fundos de tela)."""
    uso = {}
    for tela in projeto.telas.all():
        if tela.fundo_imagem:
            uso[tela.fundo_imagem] = uso.get(tela.fundo_imagem, 0) + 1
        for item in tela.itens:
            for campo in CAMPOS_IMAGEM:
                if item.get(campo):
                    uso[item[campo]] = uso.get(item[campo], 0) + 1
    for classe in projeto.classes.all():
        for peca in classe.itens:
            for campo in CAMPOS_IMAGEM:
                if peca.get(campo):
                    uso[peca[campo]] = uso.get(peca[campo], 0) + 1
            for regra in peca.get("animacoes") or []:
                if regra.get("attr") in CAMPOS_IMAGEM and regra.get("res"):
                    uso[regra["res"]] = uso.get(regra["res"], 0) + 1
    return uso


# --------------------------------------------------------------------------
# Projeto compilado (o que o supervisorio executa)
# --------------------------------------------------------------------------
def compilar(projeto):
    return {
        "formato": FORMATO_RUNTIME,
        "versao": VERSAO,
        "nome": projeto.nome,
        "porta": projeto.porta,
        "tela_inicial": projeto.tela_inicial.nome if projeto.tela_inicial else None,
        "conexoes": [c.como_dict() for c in projeto.conexoes.all()],
        "tags": [
            {"nome": t.nome, "conexao": t.conexao_id, "endereco": t.endereco, "tipo": t.tipo,
             "scripts": t.scripts or {}, "historico": t.historico, "banda_morta": t.banda_morta,
             "historico_periodo_s": t.historico_periodo_s, "nivel": t.nivel}
            for t in projeto.tags.all()
        ],
        "bancos": [b.como_dict() for b in projeto.bancos.filter(ativo=True)],
        "telas": [
            {"nome": t.nome, "largura": t.largura, "altura": t.altura, "fundo": t.fundo, "itens": t.itens,
             "fundo_imagem": t.fundo_imagem, "fundo_ajuste": t.fundo_ajuste, "scripts": t.scripts or {},
             "classe": t.classe, "nivel": t.nivel, "quadros": t.quadros}
            for t in projeto.telas.all()
        ],
        "classes": [c.como_dict() for c in projeto.classes.all()],
        "scripts": projeto.scripts or {},
        # so o hash da senha vai para o supervisorio
        "usuarios": [{"nome": u.nome, "nome_completo": u.nome_completo, "nivel": u.nivel, "hash": u.senha_hash}
                     for u in projeto.usuarios.filter(ativo=True)],
        "acesso": {"exigir_login": projeto.exigir_login, "sessao_minutos": projeto.sessao_minutos},
    }


def pendencias(projeto):
    """Avisos mostrados antes de gerar o supervisorio."""
    avisos = []
    nomes_tags = set(projeto.tags.values_list("nome", flat=True))
    nomes_telas = set(projeto.telas.values_list("nome", flat=True))
    nomes_classes = set(projeto.classes.values_list("nome", flat=True))
    if not nomes_telas:
        avisos.append("O projeto ainda nao possui telas.")
    maior_usuario = max(projeto.usuarios.filter(ativo=True).values_list("nivel", flat=True), default=0)
    exigidos = [t.nivel for t in projeto.telas.all()] + [nivel_valido(i.get("nivel")) for t in projeto.telas.all() for i in t.itens]
    # sem usuarios ativos nao ha restricao nenhuma: o aviso so vale quando existem usuarios
    if maior_usuario and exigidos and max(exigidos) > maior_usuario:
        avisos.append(f"Há telas ou comandos que exigem nível {max(exigidos)}, mas nenhum usuário ativo tem esse nível: "
                      "ninguém conseguirá operá-los. Crie o usuário em Usuários.")
    if projeto.exigir_login and not maior_usuario:
        avisos.append("O projeto pede login, mas não tem usuários ativos: o login fica desligado até criar um.")
    for tela in projeto.telas.all():
        for item in tela.itens:
            for tag in tags_do_item(item):
                if tag not in nomes_tags:
                    avisos.append(f"Tela '{tela.nome}': item usa a tag inexistente '{tag}'.")
            if item.get("tipo") == "objeto" and item.get("classe") not in nomes_classes:
                avisos.append(f"Tela '{tela.nome}': item {item.get('nome')} usa a classe inexistente '{item.get('classe')}'.")
            destino = item.get("tela")
            if item.get("tipo") == "navegacao" and destino and destino not in nomes_telas:
                avisos.append(f"Tela '{tela.nome}': botao aponta para a tela inexistente '{destino}'.")
    telas = list(projeto.telas.all())
    divididas = {t.nome for t in telas if t.quadros}
    janelas_classe = {t.nome for t in telas if t.classe}
    nomes_quadros = {f["nome"] for t in telas for f in modulo_quadros.folhas(t.quadros)}
    for tela in telas:
        for folha in modulo_quadros.folhas(tela.quadros):
            onde, destino = f"Tela '{tela.nome}': quadro {folha['nome']}", folha["tela"]
            if not destino:
                avisos.append(f"{onde} está sem tela.")
            elif destino not in nomes_telas:
                avisos.append(f"{onde} usa a tela inexistente '{destino}'.")
            elif destino in divididas:
                avisos.append(f"{onde} usa '{destino}', que também é dividida em quadros. Escolha uma tela comum.")
            elif destino in janelas_classe:
                avisos.append(f"{onde} usa '{destino}', que é janela de uma classe.")
        for item in tela.itens:
            alvo = item.get("quadro") if item.get("tipo") == "navegacao" else None
            if alvo and alvo != "_tudo" and alvo not in nomes_quadros:
                avisos.append(f"Tela '{tela.nome}': item {item.get('nome')} abre no quadro inexistente '{alvo}'.")
    nomes_imagens = set(projeto.imagens.values_list("nome", flat=True))
    for tela in projeto.telas.all():
        if tela.fundo_imagem and tela.fundo_imagem not in nomes_imagens:
            avisos.append(f"Tela '{tela.nome}': imagem de fundo inexistente '{tela.fundo_imagem}'.")
        for item in tela.itens:
            for campo in CAMPOS_IMAGEM:
                if item.get(campo) and item[campo] not in nomes_imagens:
                    avisos.append(f"Tela '{tela.nome}': item {item.get('nome')} usa a imagem inexistente '{item[campo]}'.")
    classes = {c.nome: c for c in projeto.classes.all()}
    for c in classes.values():
        if c.janela and c.janela not in nomes_telas:
            avisos.append(f"Classe '{c.nome}': a janela '{c.janela}' nao existe.")
    for tela in projeto.telas.all():
        if tela.classe and tela.classe not in classes:
            avisos.append(f"Tela '{tela.nome}': e janela da classe inexistente '{tela.classe}'.")
        props = {p["nome"] for p in classes[tela.classe].propriedades} if tela.classe in classes else set()
        for item in tela.itens:
            for prop in props_objeto_do_item(item):
                if not tela.classe:
                    avisos.append(f"Tela '{tela.nome}': item {item.get('nome')} usa @{prop}, mas a tela nao e janela de uma classe.")
                elif prop not in props:
                    avisos.append(f"Tela '{tela.nome}': item {item.get('nome')} usa @{prop}, que nao existe na classe '{tela.classe}'.")
    for onde, scripts in _todos_scripts(projeto):
        for evento, codigo in scripts.items():
            problema = verificar(codigo)
            if problema:
                avisos.append(f"Script {onde}.{evento}, linha {problema[0]}: erro de sintaxe ({problema[1]}).")
    for _, modulo in _modulos_necessarios(projeto):
        if importlib.util.find_spec(modulo) is None:
            avisos.append(f"A biblioteca {modulo} nao esta instalada neste computador; "
                          f"ela nao sera incluida no ZIP e a conexao nao funcionara.")
    if projeto.conexoes.filter(tipo="opcua").exists():
        versao = f"{sys.version_info.major}.{sys.version_info.minor}"
        avisos.append(f"OPC UA: o ZIP leva bibliotecas compiladas; o computador de destino precisa do "
                      f"Python {versao} 64 bits (Windows).")
    if projeto.conexoes.filter(tipo="opcua").exclude(senha="").exists():
        avisos.append("Ha conexao OPC UA com senha: ela vai gravada sem criptografia no supervisorio gerado.")
    bancos = projeto.bancos.filter(ativo=True)
    if bancos.exists():
        if importlib.util.find_spec("pg8000") is None:
            avisos.append("Banco de dados: a biblioteca pg8000 nao esta instalada no editor (pip install pg8000); "
                          "o ZIP sairia sem ela.")
        if bancos.filter(historico=True).exists() and not projeto.tags.filter(historico=True).exists():
            avisos.append("Banco de dados com historico ligado, mas nenhuma tag esta marcada para gravar historico.")
        if bancos.exclude(senha="").exists():
            avisos.append("A senha do banco de dados vai gravada sem criptografia no supervisorio gerado. "
                          "Use um usuario do PostgreSQL so com as permissoes necessarias.")
    elif projeto.tags.filter(historico=True).exists():
        avisos.append("Ha tags marcadas para gravar historico, mas o projeto nao tem banco de dados ativo.")
    return avisos


def _todos_scripts(projeto):
    yield "Projeto", projeto.scripts or {}
    for tag in projeto.tags.all():
        yield tag.nome, tag.scripts or {}
    for tela in projeto.telas.all():
        yield tela.nome, tela.scripts or {}
        for item in tela.itens:
            yield f"{tela.nome}/{item.get('nome')}", item.get("scripts") or {}


def contar_scripts(projeto):
    return sum(1 for _, s in _todos_scripts(projeto) for c in s.values() if c.strip())


# --------------------------------------------------------------------------
# Execucao dentro do editor (botao "Executar")
# --------------------------------------------------------------------------
_MOTORES = {}


def iniciar_motor(projeto):
    parar_motor(projeto.pk)
    motor = Motor(compilar(projeto), ocioso_s=20)
    motor.iniciar()
    _MOTORES[projeto.pk] = motor
    return motor


def obter_motor(projeto):
    motor = _MOTORES.get(projeto.pk)
    if motor is None or not motor.ativo:
        motor = iniciar_motor(projeto)
    return motor


def parar_motor(projeto_id):
    motor = _MOTORES.pop(projeto_id, None)
    if motor is not None:
        motor.parar()


# --------------------------------------------------------------------------
# Arquivo base (.svbase) - o unico formato que o editor abre
# --------------------------------------------------------------------------
def exportar_base(projeto):
    dados = {
        "formato": FORMATO_BASE,
        "versao": VERSAO,
        "projeto": {
            "nome": projeto.nome,
            "descricao": projeto.descricao,
            "porta": projeto.porta,
            "tela_inicial": projeto.tela_inicial.nome if projeto.tela_inicial else None,
            "scripts": projeto.scripts or {},
            "exigir_login": projeto.exigir_login, "sessao_minutos": projeto.sessao_minutos,
        },
        "usuarios": [u.como_dict() for u in projeto.usuarios.all()],
        "conexoes": [
            {"nome": c.nome, "tipo": c.tipo, "ip": c.ip, "rack": c.rack, "slot": c.slot,
             "porta": c.porta, "unidade": c.unidade, "inverter_palavras": c.inverter_palavras,
             "xy_octal": c.xy_octal, "url": c.url, "seguranca": c.seguranca,
             "usuario": c.usuario, "senha": c.senha, "mpi_endereco": c.mpi_endereco,
             "mpi_tipo": c.mpi_tipo, "ponto_acesso": c.ponto_acesso, "tsap_remoto": c.tsap_remoto, "tsap_local": c.tsap_local,
             "intervalo_ms": c.intervalo_ms}
            for c in projeto.conexoes.all()
        ],
        "bancos": [
            {"nome": b.nome, "tipo": b.tipo, "ativo": b.ativo, "host": b.host, "porta": b.porta, "banco": b.banco,
             "usuario": b.usuario, "senha": b.senha, "ssl": b.ssl, "historico": b.historico,
             "esquema": b.esquema, "tabela": b.tabela}
            for b in projeto.bancos.all()
        ],
        "tags": [
            {"nome": t.nome, "conexao": t.conexao.nome, "endereco": t.endereco, "tipo": t.tipo,
             "descricao": t.descricao, "scripts": t.scripts or {}, "historico": t.historico,
             "banda_morta": t.banda_morta, "historico_periodo_s": t.historico_periodo_s, "nivel": t.nivel}
            for t in projeto.tags.select_related("conexao")
        ],
        "telas": [
            {"nome": t.nome, "largura": t.largura, "altura": t.altura, "fundo": t.fundo,
             "ordem": t.ordem, "itens": t.itens, "scripts": t.scripts or {},
             "fundo_imagem": t.fundo_imagem, "fundo_ajuste": t.fundo_ajuste, "classe": t.classe, "nivel": t.nivel,
             "quadros": t.quadros}
            for t in projeto.telas.all()
        ],
        "classes": [c.como_dict() for c in projeto.classes.all()],
        "imagens": [
            {"nome": i.nome, "dados": base64.b64encode(bytes(i.dados)).decode("ascii")}
            for i in projeto.imagens.all()
        ],
    }
    return json.dumps(dados, ensure_ascii=False, indent=1).encode("utf-8")


def nivel_valido(valor, minimo=0):
    try:
        return min(max(int(valor or 0), minimo), 9)
    except (TypeError, ValueError):
        return minimo


def importar_base(conteudo):
    """Cria um novo projeto a partir de um arquivo base. Recusa o projeto.dat gerado."""
    recusa = ("Este arquivo pertence a um supervisorio gerado e nao pode ser editado. "
              f"Use o arquivo base ({EXTENSAO_BASE}) do projeto.")
    if conteudo.startswith(MAGICO) or conteudo[:2] == b"PK":
        raise ErroProjeto(recusa)
    try:
        dados = json.loads(conteudo.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise ErroProjeto("O arquivo nao e um arquivo base valido.")
    if not isinstance(dados, dict):
        raise ErroProjeto("O arquivo nao e um arquivo base valido.")
    if dados.get("formato") == FORMATO_RUNTIME:
        raise ErroProjeto(recusa)
    if dados.get("formato") != FORMATO_BASE:
        raise ErroProjeto("O arquivo nao e um arquivo base valido.")
    if int(dados.get("versao") or 0) > VERSAO:
        raise ErroProjeto("O arquivo base foi criado por uma versao mais nova do editor.")

    tipos_conexao = {c for c, _ in TIPOS_CONEXAO}
    tipos_dado = {c for c, _ in TIPOS_DADO}
    try:
        with transaction.atomic():
            info = dados["projeto"]
            nome = str(info["nome"])[:80]
            if Projeto.objects.filter(nome=nome).exists():
                nome = f"{nome[:68]} (importado)"
            projeto = Projeto.objects.create(
                nome=nome, descricao=str(info.get("descricao") or ""), porta=int(info.get("porta") or 8080),
                scripts=limpar_scripts(info.get("scripts"), EVENTOS_PROJETO, "Projeto: "),
                exigir_login=bool(info.get("exigir_login")), sessao_minutos=int(info.get("sessao_minutos", 30) or 0))
            for u in dados.get("usuarios", []):
                hash_senha = str(u.get("hash") or "")
                if not hash_senha.startswith("pbkdf2_sha256$"):
                    raise ErroProjeto(f"Usuario {u.get('nome')}: senha em formato desconhecido.")
                usuario = Usuario(projeto=projeto, nome=str(u["nome"])[:40], nome_completo=str(u.get("nome_completo") or "")[:80],
                                  nivel=nivel_valido(u.get("nivel"), 1), senha_hash=hash_senha[:200], ativo=bool(u.get("ativo", True)))
                usuario.full_clean(exclude=["projeto"])
                usuario.save()
            conexoes = {}
            for c in dados.get("conexoes", []):
                if c["tipo"] not in tipos_conexao:
                    raise ErroProjeto(f"Tipo de conexao desconhecido: {c['tipo']}")
                conexao = Conexao(
                    projeto=projeto, nome=str(c["nome"])[:40], tipo=c["tipo"], ip=str(c["ip"]),
                    rack=int(c.get("rack") or 0), slot=int(c.get("slot") or 0),
                    porta=int(c.get("porta") or 502), unidade=int(c.get("unidade", 1) or 0),
                    inverter_palavras=bool(c.get("inverter_palavras")),
                    xy_octal=bool(c.get("xy_octal")),
                    url=str(c.get("url") or "")[:200], seguranca=str(c.get("seguranca") or "nenhuma"),
                    usuario=str(c.get("usuario") or "")[:80], senha=str(c.get("senha") or "")[:120],
                    mpi_endereco=int(c.get("mpi_endereco", 2) if c.get("mpi_endereco") is not None else 2),
                    mpi_tipo=str(c.get("mpi_tipo") or "pg"),
                    ponto_acesso=str(c.get("ponto_acesso") or "S7ONLINE")[:40],
                    tsap_remoto=str(c.get("tsap_remoto") or "")[:9], tsap_local=str(c.get("tsap_local") or "")[:9],
                    intervalo_ms=int(c.get("intervalo_ms") or 1000))
                conexao.full_clean(exclude=["projeto"])
                conexao.save()
                conexoes[conexao.nome] = conexao
            for t in dados.get("tags", []):
                if t["tipo"] not in tipos_dado:
                    raise ErroProjeto(f"Tipo de dado desconhecido: {t['tipo']}")
                tag = Tag(
                    projeto=projeto, nome=str(t["nome"]), conexao=conexoes[t["conexao"]],
                    endereco=str(t.get("endereco") or "")[:120], tipo=t["tipo"],
                    descricao=str(t.get("descricao") or "")[:200],
                    scripts=limpar_scripts(t.get("scripts"), EVENTOS_TAG, f"Tag {t['nome']}: "),
                    historico=bool(t.get("historico")), banda_morta=float(t.get("banda_morta") or 0),
                    historico_periodo_s=int(t.get("historico_periodo_s") or 0), nivel=nivel_valido(t.get("nivel")))
                tag.full_clean(exclude=["projeto", "conexao"])
                tag.save()
            tipos_banco = {c for c, _ in TIPOS_BANCO}
            for b in dados.get("bancos", []):
                if b.get("tipo") not in tipos_banco:
                    raise ErroProjeto(f"Tipo de banco de dados desconhecido: {b.get('tipo')}")
                banco = BancoDados(
                    projeto=projeto, nome=str(b["nome"])[:40], tipo=b["tipo"], ativo=bool(b.get("ativo", True)),
                    host=str(b.get("host") or "127.0.0.1")[:200], porta=int(b.get("porta") or 5432),
                    banco=str(b.get("banco") or "supervisorio")[:63], usuario=str(b.get("usuario") or "postgres")[:63],
                    senha=str(b.get("senha") or "")[:120], ssl=bool(b.get("ssl")),
                    historico=bool(b.get("historico", True)), esquema=str(b.get("esquema") or "public")[:63],
                    tabela=str(b.get("tabela") or "historico")[:63])
                banco.full_clean(exclude=["projeto"])
                banco.save()
            for i in dados.get("imagens", []):
                imagem, _ = salvar_imagem(projeto, i["nome"], base64.b64decode(i["dados"], validate=True))
                if imagem.nome != i["nome"]:
                    raise ErroProjeto(f"Nome de imagem invalido: {i['nome']}")
            for c in dados.get("classes", []):
                criar_classe(projeto, c)
            for t in dados.get("telas", []):
                tela = Tela(
                    projeto=projeto, nome=str(t["nome"])[:60], largura=int(t.get("largura") or 1280),
                    altura=int(t.get("altura") or 720), fundo=str(t.get("fundo") or "#0d1117"),
                    ordem=int(t.get("ordem") or 0), itens=limpar_itens(t.get("itens") or []),
                    scripts=limpar_scripts(t.get("scripts"), EVENTOS_TELA, f"Tela {t['nome']}: "),
                    fundo_imagem=str(t.get("fundo_imagem") or "")[:100],
                    fundo_ajuste=str(t.get("fundo_ajuste") or "cobrir"), classe=str(t.get("classe") or "")[:40],
                    nivel=nivel_valido(t.get("nivel")), quadros=limpar_quadros(t.get("quadros")))
                tela.full_clean(exclude=["projeto"])
                tela.save()
            inicial = info.get("tela_inicial")
            if inicial:
                projeto.tela_inicial = projeto.telas.filter(nome=inicial).first()
                projeto.save(update_fields=["tela_inicial"])
            return projeto
    except ErroProjeto:
        raise
    except Exception as exc:
        raise ErroProjeto(f"Arquivo base corrompido ou incompleto ({exc}).")


# --------------------------------------------------------------------------
# Tela avulsa (.svtela): leva uma tela de um projeto para outro
# --------------------------------------------------------------------------
FORMATO_TELA = "supervisorio-tela"
EXTENSAO_TELA = ".svtela"


def _telas_dos_quadros(projeto, tela):
    """Telas mostradas nos quadros e as que os botoes de navegacao delas abrem (o menu continua funcionando)."""
    comuns = {t.nome: t for t in projeto.telas.filter(quadros__isnull=True)}
    fila, partes = modulo_quadros.telas_usadas(tela.quadros), []
    while fila:
        parte = comuns.pop(fila.pop(0), None)
        if parte is not None:
            partes.append(parte)
            fila += [i["tela"] for i in parte.itens if i.get("tipo") == "navegacao" and i.get("tela")]
    return partes


def exportar_tela(tela):
    projeto = tela.projeto
    partes = _telas_dos_quadros(projeto, tela)
    usadas, tags, nomes_classes = set(), set(), set()
    for origem in [tela] + partes:
        if origem.fundo_imagem:
            usadas.add(origem.fundo_imagem)
        for item in origem.itens:
            usadas.update(item[c] for c in CAMPOS_IMAGEM if item.get(c))
            tags.update(tags_do_item(item))
            if item.get("tipo") == "objeto":
                nomes_classes.add(item.get("classe"))
    classes = list(projeto.classes.filter(nome__in=nomes_classes))
    janelas = list(projeto.telas.filter(nome__in=[c.janela for c in classes if c.janela])
                   .exclude(pk__in=[tela.pk] + [p.pk for p in partes]))
    for janela in janelas:
        for item in janela.itens:
            usadas.update(item[c] for c in CAMPOS_IMAGEM if item.get(c))
            tags.update(tags_do_item(item))
        if janela.fundo_imagem:
            usadas.add(janela.fundo_imagem)
    for classe in classes:
        for peca in classe.itens:
            usadas.update(peca[c] for c in CAMPOS_IMAGEM if peca.get(c))
            usadas.update(r["res"] for r in peca.get("animacoes") or [] if r.get("attr") in CAMPOS_IMAGEM and r.get("res"))
    dados = {
        "formato": FORMATO_TELA,
        "versao": VERSAO,
        "origem": projeto.nome,
        "tela": {"nome": tela.nome, "largura": tela.largura, "altura": tela.altura, "fundo": tela.fundo,
                 "fundo_imagem": tela.fundo_imagem, "fundo_ajuste": tela.fundo_ajuste,
                 "itens": tela.itens, "scripts": tela.scripts or {}, "classe": tela.classe, "nivel": tela.nivel,
                 "quadros": tela.quadros},
        "janelas": [{"nome": j.nome, "largura": j.largura, "altura": j.altura, "fundo": j.fundo,
                     "fundo_imagem": j.fundo_imagem, "fundo_ajuste": j.fundo_ajuste, "itens": j.itens,
                     "scripts": j.scripts or {}, "classe": j.classe, "nivel": j.nivel} for j in partes + janelas],
        "classes": [c.como_dict() for c in classes],
        "imagens": [{"nome": i.nome, "dados": base64.b64encode(bytes(i.dados)).decode("ascii")}
                    for i in projeto.imagens.filter(nome__in=usadas)],
        # so informativo: as tags precisam existir (com o mesmo nome) no projeto de destino
        "tags": [{"nome": t.nome, "tipo": t.tipo, "descricao": t.descricao}
                 for t in projeto.tags.filter(nome__in=tags)],
    }
    return json.dumps(dados, ensure_ascii=False, indent=1).encode("utf-8")


def _nome_livre_tela(projeto, nome):
    nome = str(nome or "Tela").strip()[:60] or "Tela"
    if not projeto.telas.filter(nome=nome).exists():
        return nome
    n = 1
    while True:
        candidato = f"{nome[:46]} (importada{'' if n == 1 else f' {n}'})"
        if not projeto.telas.filter(nome=candidato).exists():
            return candidato
        n += 1


def importar_tela(projeto, conteudo):
    """Cria uma tela no projeto a partir de um .svtela. Devolve (tela, avisos)."""
    if conteudo.startswith(MAGICO) or conteudo[:2] == b"PK":
        raise ErroProjeto("Este arquivo pertence a um supervisorio gerado e nao pode ser importado.")
    try:
        dados = json.loads(conteudo.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise ErroProjeto(f"O arquivo nao e uma tela exportada ({EXTENSAO_TELA}).")
    if not isinstance(dados, dict) or dados.get("formato") != FORMATO_TELA:
        if isinstance(dados, dict) and dados.get("formato") == FORMATO_BASE:
            raise ErroProjeto("Este e um arquivo base de projeto: abra-o em 'Abrir arquivo base' na lista de projetos.")
        raise ErroProjeto(f"O arquivo nao e uma tela exportada ({EXTENSAO_TELA}).")
    if int(dados.get("versao") or 0) > VERSAO:
        raise ErroProjeto("A tela foi exportada por uma versao mais nova do editor.")
    avisos = []
    try:
        with transaction.atomic():
            t = dados["tela"]
            nome = _nome_livre_tela(projeto, t.get("nome"))
            if nome != str(t.get("nome")).strip():
                avisos.append(f"Ja existia uma tela '{t.get('nome')}': a importada se chama '{nome}'.")
            for i in dados.get("imagens", []):
                bruto = base64.b64decode(i["dados"], validate=True)
                existente = projeto.imagens.filter(nome=i["nome"]).first()
                if existente is not None:
                    if bytes(existente.dados) != bruto:
                        avisos.append(f"A imagem '{i['nome']}' ja existia no projeto com outro conteudo e foi mantida.")
                    continue
                imagem, _ = salvar_imagem(projeto, i["nome"], bruto)
                if imagem.nome != i["nome"]:
                    raise ErroProjeto(f"Nome de imagem invalido: {i['nome']}")
            for c in dados.get("classes", []):
                existente = projeto.classes.filter(nome=c.get("nome")).first()
                if existente is None:
                    criar_classe(projeto, c)
                    avisos.append(f"Classe '{c.get('nome')}' importada junto com a tela.")
                elif any(existente.como_dict().get(k) != c.get(k) for k in ("propriedades", "itens", "largura", "altura")):
                    avisos.append(f"A classe '{c.get('nome')}' ja existia no projeto com outro desenho e foi mantida.")
            tela = Tela(projeto=projeto, nome=nome, largura=int(t.get("largura") or 1280),
                        altura=int(t.get("altura") or 720), fundo=str(t.get("fundo") or "#0d1117"),
                        fundo_imagem=str(t.get("fundo_imagem") or "")[:100],
                        fundo_ajuste=str(t.get("fundo_ajuste") or "cobrir"), classe=str(t.get("classe") or "")[:40],
                        ordem=projeto.telas.count() + 1, itens=limpar_itens(t.get("itens") or []),
                        scripts=limpar_scripts(t.get("scripts"), EVENTOS_TELA, "Tela: "), nivel=nivel_valido(t.get("nivel")),
                        quadros=limpar_quadros(t.get("quadros")))
            tela.full_clean(exclude=["projeto"])
            tela.save()
            # numa tela dividida, o que nao e janela de classe veio dos quadros ou do menu deles
            telas_dos_quadros = {j.get("nome") for j in dados.get("janelas", []) if not j.get("classe")} if tela.quadros else set()
            # telas dos quadros e janelas (popups) das classes usadas pela tela
            for j in dados.get("janelas", []):
                if projeto.telas.filter(nome=j.get("nome")).exists():
                    if j.get("nome") != tela.nome:
                        avisos.append(f"A {'tela' if j.get('nome') in telas_dos_quadros else 'janela'} '{j.get('nome')}' "
                                      "ja existia no projeto e foi mantida.")
                    continue
                janela = Tela(projeto=projeto, nome=str(j["nome"])[:60], largura=int(j.get("largura") or 400),
                              altura=int(j.get("altura") or 300), fundo=str(j.get("fundo") or "#15191e"),
                              fundo_imagem=str(j.get("fundo_imagem") or "")[:100],
                              fundo_ajuste=str(j.get("fundo_ajuste") or "cobrir"), classe=str(j.get("classe") or "")[:40],
                              ordem=projeto.telas.count() + 1, itens=limpar_itens(j.get("itens") or []),
                              scripts=limpar_scripts(j.get("scripts"), EVENTOS_TELA, f"Tela {j['nome']}: "),
                              nivel=nivel_valido(j.get("nivel")))
                janela.full_clean(exclude=["projeto"])
                janela.save()
                avisos.append(f"{'Tela' if janela.nome in telas_dos_quadros else 'Janela'} '{janela.nome}' importada junto com a tela.")
    except ErroProjeto:
        raise
    except Exception as exc:
        raise ErroProjeto(f"Arquivo de tela corrompido ou incompleto ({exc}).")
    nomes_tags = set(projeto.tags.values_list("nome", flat=True))
    itens_usados = list(tela.itens)
    for parte in projeto.telas.filter(nome__in=telas_dos_quadros):
        itens_usados += parte.itens
    faltando = sorted({t for i in itens_usados for t in tags_do_item(i) if t not in nomes_tags})
    if faltando:
        avisos.append("Tags usadas pela tela que nao existem neste projeto: " + ", ".join(faltando)
                      + ". Crie-as com o mesmo nome ou troque a tag dos itens.")
    nomes_telas = set(projeto.telas.values_list("nome", flat=True))
    destinos = sorted({i["tela"] for i in itens_usados if i.get("tela") and i["tela"] not in nomes_telas})
    if destinos:
        avisos.append("Botoes de navegacao apontam para telas que nao existem aqui: " + ", ".join(destinos) + ".")
    return tela, avisos


# --------------------------------------------------------------------------
# ZIP do supervisorio (somente execucao)
# --------------------------------------------------------------------------
def nome_arquivo(projeto):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", projeto.nome).strip("_") or "projeto"


def _adicionar_pasta(zf, origem, destino, ignorar=("__pycache__",)):
    for raiz, pastas, arquivos in os.walk(origem):
        pastas[:] = [p for p in pastas if p not in ignorar]
        for arquivo in sorted(arquivos):
            if arquivo.endswith((".pyc", ".pyo")):
                continue
            caminho = Path(raiz) / arquivo
            relativo = caminho.relative_to(origem).as_posix()
            zf.write(caminho, f"{destino}/{relativo}")


# prefixo do tipo de conexao -> (modulo principal, distribuicao pip); as dependencias
# sao descobertas pelos metadados instalados e copiadas junto para libs/
_BIBLIOTECAS = {
    "rockwell": ("pycomm3", "pycomm3"),
    "siemens": ("snap7", "python-snap7"),
    "opcua": ("asyncua", "asyncua"),
}


def _normalizar(nome):
    return re.sub(r"[-_.]+", "-", nome).lower()


def _modulos_com_dependencias(distribuicao):
    """Modulos de topo da distribuicao e de todas as suas dependencias instaladas."""
    import importlib.metadata as metadados
    por_distribuicao = {}
    for modulo, dists in metadados.packages_distributions().items():
        for d in dists:
            por_distribuicao.setdefault(_normalizar(d), set()).add(modulo)
    vistos, fila, modulos = set(), [distribuicao], []
    while fila:
        nome = _normalizar(fila.pop())
        if nome in vistos:
            continue
        vistos.add(nome)
        try:
            requisitos = metadados.requires(nome) or []
        except metadados.PackageNotFoundError:
            continue
        modulos += sorted(m for m in por_distribuicao.get(nome, ()) if not m.startswith("__"))
        for requisito in requisitos:
            nome_req, _, marcador = requisito.partition(";")
            if "extra" in marcador:
                continue
            fila.append(re.split(r"[\s<>=!~\[(]", nome_req.strip(), maxsplit=1)[0])
    return modulos


def _grupos_bibliotecas(projeto):
    """[(modulo, distribuicao)] das bibliotecas que o projeto usa (banco so se houver um ativo)."""
    tipos = set(projeto.conexoes.values_list("tipo", flat=True))
    grupos = [(nome, distribuicao) for prefixo, (nome, distribuicao) in _BIBLIOTECAS.items()
              if any(t.startswith(prefixo) for t in tipos)]
    if projeto.bancos.filter(ativo=True, tipo="postgresql").exists():
        grupos.append(("pg8000", "pg8000"))
    return grupos


def _modulos_necessarios(projeto):
    """[(nome exibido, modulo principal)] das bibliotecas que o projeto usa."""
    return [(nome, nome) for nome, _ in _grupos_bibliotecas(projeto)]  # (exibido, modulo)


def _adicionar_biblioteca(zf, modulo, destino):
    spec = importlib.util.find_spec(modulo)
    if spec is None or not spec.origin and not spec.submodule_search_locations:
        return False
    if spec.submodule_search_locations:
        _adicionar_pasta(zf, list(spec.submodule_search_locations)[0], f"{destino}/{modulo}",
                         ignorar=("__pycache__", "tests", "test"))
    else:  # modulo de arquivo unico (.py ou .pyd)
        zf.write(spec.origin, f"{destino}/{os.path.basename(spec.origin)}")
    # metadados (.dist-info): algumas bibliotecas consultam a propria versao ao importar
    import importlib.metadata as metadados
    for distribuicao in metadados.packages_distributions().get(modulo, []):
        try:
            pasta = getattr(metadados.distribution(distribuicao), "_path", None)
        except metadados.PackageNotFoundError:
            continue
        if pasta and os.path.isdir(pasta) and f"{destino}/{os.path.basename(pasta)}/METADATA" not in zf.namelist():
            _adicionar_pasta(zf, pasta, f"{destino}/{os.path.basename(pasta)}")
    return True


def _versao_binaria(zf):
    """Se o ZIP leva modulos compilados para uma versao do Python, devolve 'X.Y'."""
    marca = f".cp{sys.version_info.major}{sys.version_info.minor}-"
    if any(marca in n for n in zf.namelist()):
        return f"{sys.version_info.major}.{sys.version_info.minor}"
    return None


def _bat(versao=None):
    py = f"-{versao}" if versao else "-3"
    return (
        "@echo off\r\n"
        "title Supervisorio\r\n"
        'cd /d "%~dp0"\r\n'
        "where py >nul 2>nul\r\n"
        f"if %errorlevel%==0 (py {py} servidor.py %*) else (python servidor.py %*)\r\n"
        "pause\r\n"
    )
_SH = '#!/bin/sh\ncd "$(dirname "$0")"\nexec python3 servidor.py "$@"\n'


def _leiame(projeto, bibliotecas, faltando, versao=None):
    linhas = [
        f"SUPERVISORIO: {projeto.nome}",
        "",
        "COMO EXECUTAR",
        (f"  1. Instale o Python {versao} 64 bits no computador (python.org) - esta versao exata,"
         if versao else "  1. Instale o Python 3.9 ou superior no computador (python.org)."),
        *(["     pois o pacote leva bibliotecas compiladas para ela (Windows 64 bits)."] if versao else []),
        "     Nenhuma outra instalacao e necessaria e nao e preciso internet.",
        "  2. Windows: de dois cliques em iniciar.bat",
        "     Linux:   sh iniciar.sh",
        f"  3. Abra o navegador em http://localhost:{projeto.porta}/",
        "     Outros computadores da rede: http://IP-DESTE-COMPUTADOR:" + str(projeto.porta) + "/",
        "",
        "OPCOES",
        "  iniciar.bat --porta 9000        usa outra porta",
        "  iniciar.bat --host 127.0.0.1    aceita acesso somente deste computador",
        "",
        "IMPORTANTE",
        "  - Este pacote e somente de execucao. Para alterar telas, tags ou conexoes",
        "    use o editor com o arquivo base do projeto e gere um novo ZIP.",
        "  - Quem acessa o endereco pela rede pode operar os botoes e escrever no CLP.",
        "    Mantenha o supervisorio em uma rede de automacao protegida.",
        "",
        "BIBLIOTECAS INCLUIDAS: " + (", ".join(bibliotecas) or "nenhuma (projeto usa apenas o simulador)"),
    ]
    if "asyncua" in bibliotecas:
        linhas += ["", "OPC UA: as bibliotecas de criptografia incluidas sao para Windows 64 bits.",
                   "  Em Linux, rode 'pip install asyncua' e apague a pasta libs/cryptography.",
                   "  Se usar seguranca, o certificado do supervisorio e criado em pki/ na primeira",
                   "  conexao e precisa ser aceito no servidor OPC UA."]
    if faltando:
        linhas += ["", "ATENCAO: nao foi possivel incluir: " + ", ".join(faltando),
                   "  Instale com 'pip install' no computador de destino."]
    return "\r\n".join(linhas) + "\r\n"


def gerar_zip(projeto):
    """Monta em memoria o ZIP com tudo o que o supervisorio precisa para rodar."""
    base = Path(settings.BASE_DIR)
    raiz = f"supervisorio_{nome_arquivo(projeto)}"
    grupos = _grupos_bibliotecas(projeto)

    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(base / "runtime_base" / "servidor.py", f"{raiz}/servidor.py")
        _adicionar_pasta(zf, base / "runtime_base" / "web", f"{raiz}/web")
        _adicionar_pasta(zf, base / "nucleo", f"{raiz}/nucleo")
        for imagem in projeto.imagens.all():
            zf.writestr(f"{raiz}/web/imagens/{imagem.nome}", bytes(imagem.dados))
        zf.writestr(f"{raiz}/projeto.dat", empacotar(compilar(projeto)))
        incluidas, faltando = [], []
        copiados = set()
        for nome, distribuicao in grupos:
            if not _adicionar_biblioteca(zf, nome, f"{raiz}/libs"):
                faltando.append(nome)
                continue
            incluidas.append(nome)
            copiados.add(nome)
            for modulo in _modulos_com_dependencias(distribuicao):
                if modulo not in copiados:
                    copiados.add(modulo)
                    _adicionar_biblioteca(zf, modulo, f"{raiz}/libs")
        versao = _versao_binaria(zf)
        zf.writestr(f"{raiz}/iniciar.bat", _bat(versao))
        info = zipfile.ZipInfo(f"{raiz}/iniciar.sh")
        info.external_attr = 0o755 << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info, _SH)
        zf.writestr(f"{raiz}/LEIAME.txt", _leiame(projeto, incluidas, faltando, versao))
    return memoria.getvalue(), f"{raiz}.zip"


PORTAS_PADRAO = {"siemens_mpi": 102, "modbus_tcp": 502, "mitsubishi_mc": 5007, "omron_fins_tcp": 9600, "omron_fins_udp": 9600}


def validar_endereco(conexao, endereco, tipo_dado=None):
    """Devolve uma mensagem de erro ou None."""
    tipo_conexao = conexao.tipo
    if tipo_conexao == "simulador":
        return None
    if not endereco:
        return "Informe o endereco da tag no CLP."
    if tipo_conexao in ("siemens_s7", "siemens_mpi", "siemens_pcadapter"):
        try:
            interpretar_endereco_s7(endereco)
        except ErroDriver:
            return "Endereco Siemens invalido. Exemplos: DB1.DBX0.0, DB1.DBW2, DB1.DBD4, M0.0, MW10, I0.1, Q0.0"
    if tipo_conexao == "modbus_tcp":
        try:
            interpretar_endereco_modbus(endereco)
        except ErroDriver:
            return "Endereco Modbus invalido. Exemplos: HR100, IR5, C0, DI3, HR100.3, %MW100, 40101"
    if tipo_conexao == "mitsubishi_mc":
        try:
            _, _, eh_bit, _ = interpretar_endereco_mc(endereco, conexao.xy_octal)
        except ErroDriver:
            numeracao = "octal" if conexao.xy_octal else "hexadecimal"
            return ("Endereco Mitsubishi invalido. Exemplos: D100, D100.5, W1A, R0, M10, X1F, Y20, B0, "
                    f"SM400, TN0, CN3 (X/Y em {numeracao} nesta conexao; bit so em dispositivo de palavra).")
        if eh_bit and tipo_dado and tipo_dado != "BOOL":
            return "Dispositivos de bit (X, Y, M, L, F, B, SM, SB, TS, CS) exigem tag BOOL."
    if tipo_conexao == "opcua":
        try:
            interpretar_endereco_opcua(endereco)
        except ErroDriver:
            return "NodeId OPC UA invalido. Exemplos: ns=2;s=Canal1.Dispositivo1.Tag1, ns=3;i=1001, i=2258"
    if tipo_conexao in ("omron_fins_tcp", "omron_fins_udp"):
        try:
            interpretar_endereco_fins(endereco)
        except ErroDriver:
            return ("Endereco Omron invalido. Exemplos: D100, D100.05, CIO0.01 (ou 0.01), W10, H5.03, "
                    "A100, E0_100, T5, C5 (bit de 0 a 15).")
    return None


def navegar_opcua(conexao, no=None):
    """Lista os filhos de um no do servidor OPC UA (usado pelo editor de tags)."""
    driver = criar_driver(conexao.como_dict())
    try:
        driver.conectar()
        return driver.navegar(no or None)
    finally:
        driver.desconectar()
