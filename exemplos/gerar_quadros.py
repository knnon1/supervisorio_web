"""Gera exemplos/Tela_Quadros.svtela: exemplo de tela dividida em quadros.

Uso:  python exemplos/gerar_quadros.py
Usa as mesmas tags do exemplo ETA (exemplos/ETA/tags_eta.json).
"""
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "ETA"))
from gerar_eta import (AMBAR, APAGADO, AZUL, CAB, CLARO, FUNDO, IMAGENS, JANELA_MOTOR, MOTOR, TAGS,  # noqa: E402
                       VERDE, VERMELHO, Tela)

MENU = [("BtTanques", "Tanques", "Q_Tanques"), ("BtBombas", "Bombas", "Q_Bombas"), ("BtTendencia", "Tendência", "Q_Tendencia")]
INATIVO, ATIVO = "#1c2229", "#3a3222"


def cabecalho():
    t = Tela("Q_Cabecalho", "")
    t.texto("Titulo", 28, 14, 700, 40, "Sistema de água", 28, negrito=True)
    t.texto("Subtitulo", 28, 54, 700, 26, "Captação, recalque e reservatório", 16, APAGADO)
    for n, (nome, rotulo, tag, unidade, casas) in enumerate((
            ("Vazao", "Vazão", "FT101", "m³/h", 0), ("Pressao", "Pressão", "PT101", "bar", 1), ("Temp", "Temperatura", "TT101", "°C", 1))):
        x = 1080 + n * 190
        t.texto("Rot" + nome, x, 14, 170, 22, rotulo, 15, APAGADO)
        t.add("valor", "Val" + nome, x, 38, 170, 46, tag=tag, unidade=unidade, casas=casas, cor=CLARO, tamanho=24)
    t.add("botao", "BtAuto", 1680, 26, 210, 50, tag="Modo_Auto", texto="Automático", tamanho=17)
    return t


def menu():
    t = Tela("Q_Menu", "")
    nomes = [m[0] for m in MENU]
    for n, (nome, texto, destino) in enumerate(MENU):
        t.add("navegacao", nome, 20, 24 + n * 76, 264, 62, tela=destino, quadro="Meio", texto=texto, tamanho=19,
              cor=ATIVO if n == 0 else INATIVO, cor_texto=AMBAR if n == 0 else CLARO,
              scripts={"Click": "# Destaca no menu a tela que está aberta no meio\n"
                                f"for nome in {json.dumps(nomes)}:\n"
                                "    botao = Screen.Item(nome)\n"
                                f"    botao.cor = \"{ATIVO}\" if nome == Me.Name else \"{INATIVO}\"\n"
                                f"    botao.cor_texto = \"{AMBAR}\" if nome == Me.Name else \"{CLARO}\"\n"})
    t.scripts["OnPreShow"] = ("# Arg = botão a destacar, quando outra tela pede\n"
                              "if Arg:\n"
                              f"    for nome in {json.dumps(nomes)}:\n"
                              "        botao = Screen.Item(nome)\n"
                              f"        botao.cor = \"{ATIVO}\" if nome == Arg else \"{INATIVO}\"\n"
                              f"        botao.cor_texto = \"{AMBAR}\" if nome == Arg else \"{CLARO}\"\n")
    t.texto("TitNiveis", 20, 300, 264, 26, "Níveis agora", 16, APAGADO, negrito=True)
    for n, (nome, rotulo, tag) in enumerate((("Cap", "Captação", "LT101"), ("Res", "Reservatório", "LT201"))):
        y = 340 + n * 96
        t.texto("Rot" + nome, 20, y, 150, 26, rotulo, 16)
        t.add("valor", "Val" + nome, 174, y - 4, 110, 34, tag=tag, unidade="%", casas=0, cor=CLARO, fundo="", tamanho=20)
        t.add("barra", "Barra" + nome, 20, y + 34, 264, 20, tag=tag, orientacao="horizontal", cor=AZUL)
    t.add("navegacao", "BtCheia", 20, 642, 264, 54, tela="Q_Tendencia", quadro="_tudo", texto="Tendência em tela cheia", tamanho=16, cor=INATIVO)
    return t


def tanques():
    t = Tela("Q_Tanques", "")
    t.texto("Titulo", 40, 24, 700, 40, "Tanques", 28, negrito=True)
    # canos primeiro: ficam atras dos equipamentos
    t.cano("CanoSaida", 340, 560, 620, tag="B101_Ligado")
    t.cano("CanoRecalque", 716, 560, 1080, tag="B101_Ligado")
    t.cano("CanoSobe", 1080, 565, 1080, 180, tag="B101_Ligado")
    t.cano("CanoEntra", 1076, 180, 1260, tag="B101_Ligado")
    t.cano("CanoDesce", 1260, 176, 1260, 230, tag="B101_Ligado")
    for nome, x, y, titulo, tag, sp in (("TQ101", 110, 200, "TQ-101 captação", "LT101", "SP_LT101"),
                                        ("TQ201", 1120, 200, "TQ-201 reservatório", "LT201", "SP_LT201")):
        t.add("imagem", nome, x, y, 280, 420, imagem="eta_tanque.svg")
        t.add("barra", "Barra" + nome, x + 105, y + 90, 70, 254, tag=tag, cor=AZUL)
        t.texto("Nome" + nome, x, y + 428, 280, 30, titulo, 18, alinhamento="center")
        lado = x + 290
        t.texto("RotN" + nome, lado, y + 120, 150, 22, "Nível", 15, APAGADO)
        t.add("valor", "Val" + nome, lado, y + 144, 150, 48, tag=tag, unidade="%", casas=1, tamanho=24)
        t.texto("RotS" + nome, lado, y + 206, 150, 22, "Setpoint (%)", 15, APAGADO)
        t.add("entrada", "SP" + nome, lado, y + 230, 150, 44, tag=sp, casas=0, minimo=0, maximo=100, tamanho=20)
    t.motor("B101", 620, 462, "B101", 1.3)
    t.texto("NomeB101", 590, 628, 190, 28, "B-101", 18, alinhamento="center")
    t.texto("Dica", 560, 664, 250, 24, "Clique na bomba para comandar", 14, APAGADO, alinhamento="center")
    return t


def bombas():
    t = Tela("Q_Bombas", "")
    t.texto("Titulo", 40, 24, 700, 40, "Bombas", 28, negrito=True)
    for n, (b, nome) in enumerate((("B101", "B-101 recalque"), ("B102", "B-102 reserva"), ("B103", "B-103 lavagem"))):
        x = 40 + n * 515
        t.painel("P" + b, x, 96, 490, 440)
        t.texto("Tit" + b, x + 24, 112, 440, 34, nome, 20, negrito=True)
        t.motor(b, x + 24, 176, b, 1.7)
        for k, (rotulo, sufixo, cor) in enumerate((("Ligada", "Ligado", VERDE), ("Falha", "Falha", VERMELHO), ("Manutenção", "Manut", AMBAR))):
            t.add("lampada", f"L{b}{sufixo}", x + 232, 186 + k * 44, 24, 24, tag=f"{b}_{sufixo}", cor_ligado=cor)
            t.texto(f"R{b}{sufixo}", x + 266, 182 + k * 44, 200, 32, rotulo, 17)
        t.texto("RotC" + b, x + 232, 318, 200, 22, "Corrente", 15, APAGADO)
        t.add("valor", "Cor" + b, x + 232, 342, 200, 46, tag=b + "_Corrente", unidade="A", casas=1, tamanho=24)
        t.add("botao", "Liga" + b, x + 24, 440, 212, 60, tag=b + "_Ligado", texto="Ligar", acao="ligar", tamanho=19)
        t.add("botao", "Desl" + b, x + 254, 440, 212, 60, tag=b + "_Ligado", texto="Desligar", acao="desligar", cor_ativo="#2a3440", tamanho=19)
    t.add("botao", "BtLadoALado", 40, 572, 420, 60, texto="Ver os tanques neste quadro", tamanho=18,
          scripts={"Click": "# Abre outra tela no quadro do meio, por script\n"
                            "Application.GetFrame(\"Meio\").OpenScreen(\"Q_Tanques\")\n"
                            "# Reabre o menu avisando qual botão destacar (chega como Arg no OnPreShow)\n"
                            "Application.GetFrame(\"Menu\").OpenScreen(\"Q_Menu\", \"BtTanques\")\n"})
    return t


def tendencia():
    t = Tela("Q_Tendencia", "")
    t.texto("Titulo", 40, 24, 700, 40, "Tendência", 28, negrito=True)
    t.add("navegacao", "BtVoltar", 1310, 24, 250, 46, tela="Painel_Quadros", texto="Voltar ao painel", tamanho=17)
    t.add("grafico", "GrNiveis", 40, 92, 1520, 340, titulo="Níveis (%)", tag="LT101", cor=AZUL, tag2="LT201", cor2=AMBAR, janela=300, unidade="%")
    t.add("grafico", "GrVazao", 40, 450, 750, 240, titulo="Vazão (m³/h)", tag="FT101", cor=VERDE, janela=300, escala_auto=True)
    t.add("grafico", "GrPressao", 810, 450, 750, 240, titulo="Pressão (bar)", tag="PT101", cor=AMBAR, janela=300, escala_auto=True)
    return t


def rodape():
    t = Tela("Q_Rodape", "")
    t.texto("Titulo", 28, 18, 110, 36, "Alarmes", 17, APAGADO, negrito=True)
    for n, (rotulo, tag) in enumerate((("Nível alto TQ-101", "AL_NivelAlto_TQ101"), ("Nível baixo TQ-201", "AL_NivelBaixo_TQ201"),
                                       ("Pressão baixa", "AL_PressaoBaixa"), ("Turbidez alta", "AL_TurbidezAlta"))):
        x = 170 + n * 290
        t.add("lampada", f"AL{n + 1}", x, 23, 26, 26, tag=tag, cor_ligado=VERMELHO)
        t.texto(f"TA{n + 1}", x + 34, 18, 240, 36, rotulo, 17)
    return t


def folha(nome, tela, ajuste):
    return {"nome": nome, "tela": tela, "ajuste": ajuste}


def gerar():
    partes = [(cabecalho(), 1920, 98, CAB), (menu(), 304, 720, "#181d23"), (tanques(), 1600, 720, FUNDO), (bombas(), 1600, 720, FUNDO),
              (tendencia(), 1600, 720, FUNDO), (rodape(), 1920, 72, CAB)]
    telas, usadas = [], set()
    for t, largura, altura, fundo in partes:
        d = t.dados()
        telas.append({**d["tela"], "largura": largura, "altura": altura, "fundo": fundo, "classe": "", "nivel": 0})
        usadas |= {x["nome"] for x in d["tags"]}
        for i in t.itens:
            assert i["x"] >= 0 and i["y"] >= 0 and i["x"] + i["w"] <= largura and i["y"] + i["h"] <= altura or i["tipo"] == "forma", (t.nome, i["nome"])
    quadros = {
        "raiz": {"dir": "linhas", "tam": [11, 81, 8], "partes": [
            folha("Superior", "Q_Cabecalho", "esticar"),
            {"dir": "colunas", "tam": [16, 84], "partes": [folha("Menu", "Q_Menu", "esticar"), folha("Meio", "Q_Tanques", "ajustar")]},
            folha("Inferior", "Q_Rodape", "esticar")]},
        "borda": 3, "arrastar": True, "esconder_abas": True}
    return {"formato": "supervisorio-tela", "versao": 1, "origem": "Exemplo de quadros",
            "tela": {"nome": "Painel_Quadros", "largura": 1280, "altura": 720, "fundo": "#2f3842", "fundo_imagem": "", "fundo_ajuste": "cobrir",
                     "itens": [], "scripts": {}, "classe": "", "nivel": 0, "quadros": quadros},
            "janelas": telas + [JANELA_MOTOR], "classes": [MOTOR], "imagens": IMAGENS,
            "tags": [{"nome": n, "tipo": t, "descricao": d} for n, t, e, d in TAGS if n in usadas]}


if __name__ == "__main__":
    destino = os.path.join(AQUI, "Tela_Quadros.svtela")
    with open(destino, "w", encoding="utf-8") as arq:
        json.dump(gerar(), arq, ensure_ascii=False, indent=1)
    print(destino)
