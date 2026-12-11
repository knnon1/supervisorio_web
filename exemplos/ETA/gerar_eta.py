"""Gera as telas de exemplo do projeto ETA (estacao de tratamento de agua).

Uso:  python exemplos/ETA/gerar_eta.py
Cria um .svtela por tela nesta pasta e o arquivo tags_eta.json com as tags
(conexao do tipo Simulador) que as telas usam.
"""
import base64
import json
import os

AQUI = os.path.dirname(os.path.abspath(__file__))
MOTORES = json.load(open(os.path.join(AQUI, "..", "Tela_Motores.svtela"), encoding="utf-8"))
VALVULAS = json.load(open(os.path.join(AQUI, "..", "Tela_Valvulas.svtela"), encoding="utf-8"))
MOTOR = next(c for c in MOTORES["classes"] if c["nome"] == "Motor")
VALVULA = next(c for c in VALVULAS["classes"] if c["nome"] == "Valvula")
JANELA_MOTOR = next(j for j in MOTORES["janelas"] if j["nome"] == "Motor_Comandos")

# ------------------------------------------------------------------ paleta
FUNDO, PAINEL, BORDA_P, CAB = "#14181d", "#1c2229", "#2f3842", "#0f1216"
CLARO, APAGADO, AMBAR = "#e6e9ed", "#8f9aa8", "#e9a23b"
VERDE, VERMELHO, AZUL, CIANO, ROXO = "#2f9e68", "#e5534b", "#4a9fe0", "#39b6c4", "#b083f0"
CANO = "#6f7b88"

# ------------------------------------------------------------------ tags (Simulador)
TAGS = [
    ("LT101", "REAL", "seno:35:85:180", "Nível do TQ-101 captação (%)"),
    ("LT201", "REAL", "seno:25:90:240", "Nível do TQ-201 reservatório (%)"),
    ("FT101", "REAL", "aleatorio:112:128", "Vazão de recalque (m³/h)"),
    ("PT101", "REAL", "aleatorio:3.6:4.4", "Pressão de recalque (bar)"),
    ("TT101", "REAL", "rampa:22:27:600", "Temperatura da água (°C)"),
    ("AIT101", "REAL", "aleatorio:6.9:7.4", "pH da água tratada"),
    ("AIT102", "REAL", "seno:0.3:1.3:90", "Turbidez na saída do filtro (NTU)"),
    ("AIT103", "REAL", "aleatorio:0.9:1.5", "Cloro residual (mg/L)"),
    ("B101_Ligado", "BOOL", "", "Bomba B-101 em operação"),
    ("B102_Ligado", "BOOL", "", "Bomba B-102 em operação"),
    ("B103_Ligado", "BOOL", "", "Bomba B-103 em operação"),
    ("B101_Falha", "BOOL", "", "Bomba B-101 em falha"),
    ("B102_Falha", "BOOL", "", "Bomba B-102 em falha"),
    ("B103_Falha", "BOOL", "", "Bomba B-103 em falha"),
    ("B101_Manut", "BOOL", "", "Bomba B-101 em manutenção"),
    ("B102_Manut", "BOOL", "", "Bomba B-102 em manutenção"),
    ("B103_Manut", "BOOL", "", "Bomba B-103 em manutenção"),
    ("B101_Corrente", "REAL", "aleatorio:41:45", "Corrente do motor B-101 (A)"),
    ("B102_Corrente", "REAL", "aleatorio:40:44", "Corrente do motor B-102 (A)"),
    ("B103_Corrente", "REAL", "aleatorio:27:30", "Corrente do motor B-103 (A)"),
    ("XV101_Aberta", "BOOL", "", "Válvula XV-101 aberta (entrada do filtro)"),
    ("XV201_Aberta", "BOOL", "", "Válvula XV-201 aberta (saída do filtro)"),
    ("DOS201_Ligado", "BOOL", "", "Dosadora de cloro DOS-201 ligada"),
    ("DOS201_SP", "REAL", "", "Vazão da dosadora DOS-201 (L/h)"),
    ("SP_LT101", "REAL", "", "Setpoint de nível do TQ-101 (%)"),
    ("SP_LT201", "REAL", "", "Setpoint de nível do TQ-201 (%)"),
    ("PT101_SP", "REAL", "", "Setpoint de pressão de recalque (bar)"),
    ("Modo_Auto", "BOOL", "", "Planta em modo automático"),
    ("AL_NivelAlto_TQ101", "BOOL", "pulso:40", "Alarme: nível alto no TQ-101"),
    ("AL_NivelBaixo_TQ201", "BOOL", "pulso:95", "Alarme: nível baixo no TQ-201"),
    ("AL_PressaoBaixa", "BOOL", "pulso:55", "Alarme: pressão baixa no recalque"),
    ("AL_TurbidezAlta", "BOOL", "pulso:70", "Alarme: turbidez alta na saída do filtro"),
]

# ------------------------------------------------------------------ itens
PADRAO = {
    "texto": dict(texto="", cor=CLARO, fundo="", tamanho=15, negrito=False, alinhamento="left"),
    "valor": dict(tag="", casas=1, unidade="", cor=VERDE, fundo="#0e1216", tamanho=22, alinhamento="right"),
    "lampada": dict(tag="", cor_ligado=VERDE, cor_desligado="#29313a", formato="circulo", invertido=False),
    "botao": dict(tag="", texto="", acao="alternar", valor=1, cor="#2a3440", cor_ativo=VERDE,
                  cor_texto="#ffffff", tamanho=14),
    "entrada": dict(tag="", casas=1, minimo=0, maximo=0, cor=CLARO, fundo="#0e1216", tamanho=18),
    "barra": dict(tag="", minimo=0, maximo=100, orientacao="vertical", cor=AZUL, fundo="#0e1216",
                  mostrar_valor=False, casas=0, unidade=""),
    "retangulo": dict(fundo=PAINEL, borda=BORDA_P, espessura=1, raio=8, tag="", cor_ativo=VERDE),
    "imagem": dict(imagem="", ajuste="contain", tag="", imagem_ligado="", invertido=False),
    "navegacao": dict(modo="trocar", tela="", texto="", cor="#232b34", cor_texto=CLARO, tamanho=14),
    "grafico": dict(titulo="", tag="", cor=AZUL, tag2="", cor2=VERDE, tag3="", cor3=AMBAR, tag4="",
                    cor4=ROXO, janela=300, escala_auto=False, minimo=0, maximo=100, casas=1, unidade="",
                    espessura=2, fundo="#0e1216", cor_texto=APAGADO, usar_banco=True),
    "forma": dict(formato="linha", fundo="", borda=CANO, espessura=8, rotacao=0, tag="", cor_ativo=CIANO),
}


class Tela:
    def __init__(self, nome, titulo, nivel=0):
        self.nome, self.titulo, self.nivel = nome, titulo, nivel
        self.itens, self.scripts = [], {}
        self.nomes = set()

    def add(self, tipo, nome, x, y, w, h, scripts=None, nivel=None, **kw):
        assert nome not in self.nomes, nome
        self.nomes.add(nome)
        i = {"tipo": tipo, "nome": nome, "x": x, "y": y, "w": w, "h": h}
        i.update(PADRAO[tipo])
        i.update(kw)
        if scripts:
            i["scripts"] = scripts
        if nivel:
            i["nivel"] = nivel
        self.itens.append(i)
        return i

    def texto(self, nome, x, y, w, h, t, tam=15, cor=CLARO, **kw):
        return self.add("texto", nome, x, y, w, h, texto=t, tamanho=tam, cor=cor, **kw)

    def painel(self, nome, x, y, w, h, titulo=None):
        self.add("retangulo", nome, x, y, w, h)
        if titulo:
            self.texto(nome + "Tit", x + 16, y + 10, w - 32, 24, titulo, 15, APAGADO, negrito=True)

    def cano(self, nome, x1, y1, x2, y2=None, tag=""):
        """Cano reto: cano(nome, x1, y, x2) horizontal ou cano(nome, x, y1, x, y2) vertical."""
        if y2 is None or y1 == y2:
            self.add("forma", nome, min(x1, x2), y1 - 5, abs(x2 - x1), 10, tag=tag)
        else:
            comp = abs(y2 - y1)
            cx, cy = x1, (y1 + y2) / 2
            self.add("forma", nome, round(cx - comp / 2), round(cy - 5), comp, 10, rotacao=90, tag=tag)

    def leitura(self, nome, x, y, w, rotulo, tag, unidade, casas=1, cor=VERDE, scripts=None):
        self.texto("Rot" + nome, x, y, w, 20, rotulo, 13, APAGADO)
        self.add("valor", "Val" + nome, x, y + 22, w, 40, tag=tag, unidade=unidade, casas=casas, cor=cor,
                 tamanho=21, scripts=scripts)

    def motor(self, nome, x, y, tag, escala=1.0):
        o = {"tipo": "objeto", "classe": "Motor", "nome": nome, "x": x, "y": y,
             "w": round(96 * escala), "h": round(118 * escala)}
        lig = {"ligado": tag + "_Ligado", "falha": tag + "_Falha", "manutencao": tag + "_Manut",
               "corrente": tag + "_Corrente"}
        for p in MOTOR["propriedades"]:
            o["tag_" + p["nome"]] = lig.get(p["nome"], "")
            o["val_" + p["nome"]] = p["padrao"]
        assert nome not in self.nomes
        self.nomes.add(nome)
        self.itens.append(o)

    def valvula(self, nome, x, y, tag, rotulo):
        o = {"tipo": "objeto", "classe": "Valvula", "nome": nome, "x": x, "y": y, "w": 80, "h": 104,
             "scripts": {"Click": (
                 f"# Clique na válvula: abre ou fecha a {rotulo}\n"
                 f"Tags[\"{tag}\"] = not Tags[\"{tag}\"]\n"
                 f"Application.Trace(\"{rotulo}\", \"aberta\" if Tags[\"{tag}\"] else \"fechada\", \"por\", Application.User or \"(sem login)\")\n")}}
        lig = {"ligado": tag}
        for p in VALVULA["propriedades"]:
            o["tag_" + p["nome"]] = lig.get(p["nome"], "")
            o["val_" + p["nome"]] = p["padrao"]
        assert nome not in self.nomes
        self.nomes.add(nome)
        self.itens.append(o)

    def tanque(self, nome, x, y, tag, sp):
        """Tanque 150x225 com barra de nível na janela de vidro."""
        self.add("imagem", nome, x, y, 150, 225, imagem="eta_tanque.svg")
        self.add("barra", "Barra" + nome, x + 56, y + 48, 38, 136, tag=tag, cor=AZUL)
        return (x + 75, y + 210)  # saída no fundo

    def dados(self, extras_janelas=()):
        tela = {"nome": self.nome, "largura": 1280, "altura": 720, "fundo": FUNDO, "fundo_imagem": "",
                "fundo_ajuste": "cobrir", "itens": self.itens, "scripts": self.scripts}
        if self.nivel:
            tela["nivel"] = self.nivel
        usadas = {i.get("tag") for i in self.itens} | {i.get("tag2") for i in self.itens} \
            | {i.get("tag3") for i in self.itens} | {i.get("tag4") for i in self.itens} \
            | {v for i in self.itens for k, v in i.items() if k.startswith("tag_")}
        usadas.discard("")
        usadas.discard(None)
        classes = sorted({i["classe"] for i in self.itens if i["tipo"] == "objeto"})
        return {
            "formato": "supervisorio-tela", "versao": 1, "origem": "Exemplo ETA",
            "tela": tela,
            "classes": [c for c in (MOTOR, VALVULA) if c["nome"] in classes],
            "janelas": [JANELA_MOTOR] if "Motor" in classes else [],
            "imagens": IMAGENS if any(i.get("imagem") == "eta_tanque.svg" for i in self.itens) else [],
            "tags": [{"nome": n, "tipo": t, "descricao": d} for n, t, e, d in TAGS if n in usadas],
        }


# ------------------------------------------------------------------ imagem do tanque
TANQUE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 300">
<defs><linearGradient id="m" x1="0" x2="1">
<stop offset="0" stop-color="#46505b"/><stop offset=".35" stop-color="#a9b3bf"/>
<stop offset=".6" stop-color="#7a8693"/><stop offset="1" stop-color="#363e48"/></linearGradient></defs>
<path d="M20 50 Q20 10 100 10 Q180 10 180 50 V250 Q180 280 100 280 Q20 280 20 250 Z" fill="url(#m)" stroke="#dbe1e8" stroke-width="3"/>
<rect x="88" y="0" width="24" height="14" rx="3" fill="#5b6570" stroke="#dbe1e8" stroke-width="2"/>
<path d="M40 286 L32 300 M160 286 L168 300" stroke="#8f9aa8" stroke-width="6" stroke-linecap="round"/>
<rect x="70" y="60" width="60" height="190" rx="6" fill="#0e1216" stroke="#1b2128" stroke-width="3"/>
<path d="M134 79h8M134 117h8M134 155h8M134 193h8M134 231h8" stroke="#5b6570" stroke-width="2"/>
</svg>"""
IMAGENS = [{"nome": "eta_tanque.svg", "dados": base64.b64encode(TANQUE_SVG.encode()).decode("ascii")}]

# ------------------------------------------------------------------ cabeçalho comum
MENU = [("Visao_Geral", "Visão geral"), ("Bombeamento", "Bombeamento"), ("Qualidade", "Qualidade"),
        ("Tendencias", "Tendências"), ("Alarmes", "Alarmes"), ("Ajustes", "Ajustes")]


def cabecalho(t):
    t.add("retangulo", "Cabecalho", 0, 0, 1280, 56, fundo=CAB, borda=CAB, espessura=0, raio=0)
    t.texto("Planta", 20, 8, 260, 20, "ETA Vila Nova", 12, APAGADO, negrito=True)
    t.texto("Titulo", 20, 24, 300, 28, t.titulo, 20, negrito=True)
    x = 1264 - len(MENU) * 128
    for nome, rotulo in MENU:
        if nome == t.nome:
            t.texto("Menu" + nome, x, 10, 122, 36, rotulo, 14, "#1a1206", fundo=AMBAR, negrito=True,
                    alinhamento="center")
        else:
            t.add("navegacao", "Menu" + nome, x, 10, 122, 36, tela=nome, texto=rotulo)
        x += 128


# ================================================================== 1. Visão geral
def visao_geral():
    t = Tela("Visao_Geral", "Visão geral do processo")
    t.scripts = {
        "OnPreShow": (
            "# Primeira abertura: preenche os setpoints que ainda estão zerados\n"
            "padroes = {\"SP_LT101\": 70, \"SP_LT201\": 80, \"PT101_SP\": 4.0, \"DOS201_SP\": 12}\n"
            "for tag, valor in padroes.items():\n"
            "    if not Tags[tag]:\n"
            "        Tags[tag] = valor\n"),
        "OnShow": (
            "# Mostra o modo da planta e quantas bombas estão rodando\n"
            "rodando = [b for b in (\"B101\", \"B102\", \"B103\") if Tags[b + \"_Ligado\"]]\n"
            "Screen.Item(\"TxtBombas\").Caption = \"%d de 3 bombas em operação\" % len(rodando)\n"
            "modo = Screen.Item(\"TxtModo\")\n"
            "if Tags[\"Modo_Auto\"]:\n"
            "    modo.Caption = \"AUTOMÁTICO\"\n"
            "    modo.BackgroundColor = RGB(47, 158, 104)\n"
            "else:\n"
            "    modo.Caption = \"MANUAL\"\n"
            "    modo.BackgroundColor = RGB(91, 101, 112)\n"),
    }
    cabecalho(t)
    t.painel("PainelProcesso", 16, 72, 984, 632, "Fluxo do tratamento")

    # canos (desenhados antes dos equipamentos)
    t.cano("CanoAgua", 32, 150, 120)
    t.add("forma", "SetaAgua", 32, 136, 30, 28, formato="seta", fundo=CANO, borda=CANO, espessura=0)
    t.texto("RotAgua", 32, 112, 120, 18, "Água bruta", 12, APAGADO)
    t.cano("CanoTQ101", 175, 320, 175, 420)
    t.cano("CanoB101", 175, 420, 470)
    t.cano("CanoDesvio1", 175, 420, 175, 540)
    t.cano("CanoB102", 175, 540, 450)
    t.cano("CanoDesvio2", 450, 420, 450, 540)
    t.cano("CanoFiltro", 470, 420, 860)
    t.cano("CanoTQ201", 915, 440, 915, 560)
    t.cano("CanoRede", 915, 610, 985, 610)

    t.tanque("TQ101", 100, 110, "LT101", "SP_LT101")
    t.texto("RotTQ101", 262, 120, 160, 20, "TQ-101 · Captação", 14, negrito=True)
    t.leitura("LT101", 262, 146, 130, "Nível", "LT101", "%", cor=AZUL)
    t.texto("SPTQ101", 262, 212, 160, 18, "", 12, APAGADO)

    t.motor("B101", 262, 370, "B101")
    t.texto("RotB101", 362, 380, 80, 18, "B-101", 13, APAGADO)
    t.motor("B102", 262, 490, "B102")
    t.texto("RotB102", 362, 500, 80, 18, "B-102", 13, APAGADO)

    t.valvula("XV101", 490, 358, "XV101_Aberta", "XV-101")
    t.texto("RotXV101", 480, 466, 100, 18, "XV-101", 13, APAGADO, alinhamento="center")
    t.add("retangulo", "Filtro", 600, 360, 150, 120, fundo="#22303b", borda="#4b6070", espessura=2, raio=4)
    t.texto("RotFiltro", 600, 368, 150, 20, "F-101 · Filtro", 13, negrito=True, alinhamento="center")
    t.add("valor", "ValTurbFiltro", 616, 400, 118, 36, tag="AIT102", unidade="NTU", casas=2, cor=CIANO,
          tamanho=18)
    t.texto("RotTurbFiltro", 600, 444, 150, 18, "turbidez na saída", 11, APAGADO, alinhamento="center")
    t.valvula("XV201", 770, 358, "XV201_Aberta", "XV-201")
    t.texto("RotXV201", 760, 466, 100, 18, "XV-201", 13, APAGADO, alinhamento="center")

    t.tanque("TQ201", 840, 230, "LT201", "SP_LT201")
    t.texto("RotTQ201", 620, 244, 200, 20, "TQ-201 · Reservatório", 14, negrito=True, alinhamento="right")
    t.leitura("LT201", 690, 270, 130, "Nível", "LT201", "%", cor=AZUL)
    t.motor("B103", 867, 560, "B103")
    t.texto("RotB103", 780, 600, 80, 18, "B-103", 13, APAGADO, alinhamento="right")
    t.add("forma", "SetaRede", 955, 597, 30, 26, formato="seta", fundo=CANO, borda=CANO, espessura=0)
    t.texto("RotRede", 900, 676, 90, 18, "Rede", 12, APAGADO, alinhamento="right")

    t.texto("TxtBombas", 32, 656, 300, 22, "", 13, APAGADO)
    t.texto("DicaVisao", 32, 676, 620, 20,
            "Clique numa bomba para abrir os comandos dela; clique numa válvula para abrir ou fechar.",
            12, APAGADO)

    # indicadores
    t.painel("PainelInd", 1012, 72, 252, 420, "Indicadores")
    y = 108
    for nome, rot, tag, un, casas, cor in [
            ("FT101", "Vazão de recalque", "FT101", "m³/h", 1, VERDE),
            ("PT101", "Pressão de recalque", "PT101", "bar", 2, VERDE),
            ("AIT101", "pH", "AIT101", "", 2, CIANO),
            ("AIT103", "Cloro residual", "AIT103", "mg/L", 2, CIANO),
            ("TT101", "Temperatura", "TT101", "°C", 1, AMBAR)]:
        t.leitura(nome, 1028, y, 220, rot, tag, un, casas, cor)
        y += 74
    t.painel("PainelAlm", 1012, 504, 252, 200, "Alarmes")
    y = 540
    for tag, rot in [("AL_NivelAlto_TQ101", "Nível alto TQ-101"), ("AL_NivelBaixo_TQ201", "Nível baixo TQ-201"),
                     ("AL_PressaoBaixa", "Pressão baixa"), ("AL_TurbidezAlta", "Turbidez alta")]:
        t.add("lampada", "Lamp" + tag, 1028, y, 18, 18, tag=tag, cor_ligado=VERMELHO)
        t.texto("Rot" + tag, 1054, y - 1, 200, 20, rot, 13)
        y += 26
    t.texto("TxtModoRot", 1028, 650, 60, 26, "Modo", 13, APAGADO)
    t.texto("TxtModo", 1080, 648, 168, 28, "MANUAL", 13, "#ffffff", fundo="#5b6570", negrito=True,
            alinhamento="center")
    return t


# ================================================================== 2. Bombeamento
def bombeamento():
    t = Tela("Bombeamento", "Bombeamento")
    cabecalho(t)
    bombas = [("B101", "B-101", "Captação 1"), ("B102", "B-102", "Captação 2 (reserva)"),
              ("B103", "B-103", "Distribuição")]
    for n, (tag, rot, funcao) in enumerate(bombas):
        x = 16 + n * 420
        t.painel("Card" + tag, x, 72, 408, 400)
        t.texto("Tit" + tag, x + 18, 84, 360, 26, rot, 20, negrito=True)
        t.texto("Fun" + tag, x + 18, 112, 360, 20, funcao, 13, APAGADO)
        t.motor("Mot" + tag, x + 24, 144, tag, 1.5)
        yy = 150
        for sufixo, rotulo, cor in [("_Ligado", "Em operação", VERDE), ("_Falha", "Em falha", VERMELHO),
                                     ("_Manut", "Em manutenção", AMBAR)]:
            t.add("lampada", "L" + tag + sufixo, x + 196, yy, 20, 20, tag=tag + sufixo, cor_ligado=cor)
            t.texto("R" + tag + sufixo, x + 224, yy, 170, 20, rotulo, 14)
            yy += 30
        t.leitura(tag + "Corr", x + 196, 246, 190, "Corrente do motor", tag + "_Corrente", "A")
        t.add("botao", "Lig" + tag, x + 18, 346, 180, 42, tag=tag + "_Ligado", texto="Ligar", acao="ligar",
              cor_ativo=VERDE)
        t.add("botao", "Des" + tag, x + 210, 346, 180, 42, tag=tag + "_Ligado", texto="Desligar",
              acao="desligar", cor_ativo="#2a3440")
        t.add("botao", "Man" + tag, x + 18, 400, 180, 42, tag=tag + "_Manut", texto="Manutenção",
              acao="alternar", cor_ativo=AMBAR)
        t.add("botao", "Rec" + tag, x + 210, 400, 180, 42, tag=tag + "_Falha", texto="Reconhecer falha",
              acao="desligar", cor="#4a2626", cor_ativo="#4a2626")

    t.painel("PainelLinha", 16, 484, 830, 220, "Linha de recalque")
    t.leitura("FT101b", 36, 520, 200, "Vazão", "FT101", "m³/h")
    t.leitura("PT101b", 256, 520, 200, "Pressão", "PT101", "bar", 2)
    t.texto("RotPT101Barra", 476, 520, 350, 20, "Pressão (0 a 8 bar) e setpoint", 13, APAGADO)
    t.add("barra", "BarraPT101", 476, 548, 350, 30, tag="PT101", minimo=0, maximo=8, orientacao="horizontal",
          cor=VERDE, mostrar_valor=True, casas=2, unidade=" bar")
    t.add("valor", "ValPTSP", 476, 588, 160, 32, tag="PT101_SP", unidade="bar SP", casas=1, cor=ROXO,
          tamanho=16)

    partida = (
        "# Partida sequencial: liga as bombas de captação disponíveis e depois a distribuição\n"
        "ligadas, puladas = [], []\n"
        "for b in (\"B101\", \"B102\", \"B103\"):\n"
        "    if Tags[b + \"_Falha\"] or Tags[b + \"_Manut\"]:\n"
        "        puladas.append(b)\n"
        "        continue\n"
        "    if b == \"B102\" and \"B101\" in ligadas:\n"
        "        continue  # B-102 é reserva: só entra se a B-101 não puder\n"
        "    Tags[b + \"_Ligado\"] = True\n"
        "    ligadas.append(b)\n"
        "Tags[\"XV101_Aberta\"] = True\n"
        "Tags[\"XV201_Aberta\"] = True\n"
        "texto = \"Ligadas: \" + (\", \".join(ligadas) or \"nenhuma\")\n"
        "if puladas:\n"
        "    texto += \"\\nIndisponíveis (falha/manutenção): \" + \", \".join(puladas)\n"
        "Application.Trace(\"Partida sequencial por\", Application.User or \"(sem login)\", \"-\", texto)\n"
        "MsgBox(texto)\n")
    parada = (
        "# Parada geral: desliga as bombas e fecha as válvulas\n"
        "for b in (\"B101\", \"B102\", \"B103\"):\n"
        "    Tags[b + \"_Ligado\"] = False\n"
        "Tags[\"XV101_Aberta\"] = False\n"
        "Tags[\"XV201_Aberta\"] = False\n"
        "Application.Trace(\"Parada geral por\", Application.User or \"(sem login)\")\n"
        "MsgBox(\"Todas as bombas paradas e válvulas fechadas.\")\n")
    t.add("botao", "BtPartida", 36, 636, 200, 48, texto="Partida sequencial", cor=VERDE, tamanho=15,
          scripts={"Click": partida})
    t.add("botao", "BtParada", 256, 636, 200, 48, texto="Parada geral", cor=VERMELHO, tamanho=15,
          scripts={"Click": parada})
    t.texto("DicaBomb", 476, 640, 360, 44,
            "A partida pula bombas em falha ou manutenção.\nClique no motor para a janela de comandos.",
            12, APAGADO)

    t.painel("PainelModo", 858, 484, 406, 220, "Modo de operação")
    t.add("lampada", "LampModo", 878, 528, 22, 22, tag="Modo_Auto")
    t.texto("RotLampModo", 910, 528, 330, 22, "Automático (aceso) / manual (apagado)", 14)
    t.add("botao", "BtModo", 878, 568, 366, 44, tag="Modo_Auto", texto="Alternar manual / automático",
          acao="alternar", cor_ativo=VERDE)
    t.texto("DicaModo", 878, 624, 366, 60,
            "No automático, o CLP comanda as bombas pelo nível do TQ-201.\n"
            "Os botões Ligar/Desligar continuam disponíveis para teste.", 12, APAGADO)
    return t


# ================================================================== 3. Qualidade
def qualidade():
    t = Tela("Qualidade", "Qualidade da água")
    cabecalho(t)
    cards = [
        ("pH", "pH", "AIT101", "", 2, 0, 14, 6.5, 8.5, "Faixa da portaria: 6,0 a 9,5 · meta 6,5 a 8,5", CIANO),
        ("Turb", "Turbidez", "AIT102", "NTU", 2, 0, 5, 0, 1.0, "Limite: 1,0 NTU na saída do filtro", AMBAR),
        ("Cloro", "Cloro residual", "AIT103", "mg/L", 2, 0, 5, 0.5, 2.0, "Faixa: 0,5 a 2,0 mg/L", VERDE),
    ]
    for n, (nome, rot, tag, un, casas, mn, mx, lo, hi, faixa, cor) in enumerate(cards):
        x = 16 + n * 420
        t.painel("Card" + nome, x, 72, 408, 236, rot)
        t.add("valor", "Val" + nome, x + 18, 110, 372, 64, tag=tag, unidade=un, casas=casas, cor=cor,
              tamanho=40, alinhamento="center")
        t.add("barra", "Barra" + nome, x + 18, 186, 372, 26, tag=tag, minimo=mn, maximo=mx,
              orientacao="horizontal", cor=cor)
        t.texto("Esc" + nome, x + 18, 214, 372, 18, f"Escala {mn} a {mx} {un}".strip(),
                11, APAGADO)
        t.texto("Faixa" + nome, x + 18, 240, 372, 20, faixa, 13)
        if nome == "Turb":
            t.add("lampada", "LampTurb", x + 18, 272, 20, 20, tag="AL_TurbidezAlta", cor_ligado=VERMELHO)
            t.texto("RotLampTurb", x + 46, 272, 340, 20, "Turbidez acima do limite", 13)

    t.painel("PainelDos", 16, 320, 408, 384, "Dosagem de cloro · DOS-201")
    t.add("lampada", "LampDos", 36, 364, 22, 22, tag="DOS201_Ligado")
    t.texto("RotLampDos", 68, 364, 300, 22, "Dosadora ligada", 14)
    t.add("botao", "BtDos", 36, 400, 368, 44, tag="DOS201_Ligado", texto="Ligar / desligar dosadora",
          acao="alternar")
    t.texto("RotDosSP", 36, 460, 368, 20, "Vazão de dosagem (L/h) · 0 a 30", 13, APAGADO)
    t.add("entrada", "EntDosSP", 36, 484, 160, 42, tag="DOS201_SP", casas=1, minimo=0, maximo=30,
          scripts={"Validate": (
              "# Recusa mudanças bruscas: no máximo 5 L/h por vez\n"
              "atual = Tags[\"DOS201_SP\"] or 0\n"
              "if abs(NewValue - atual) > 5:\n"
              "    MsgBox(\"Mude a dosagem no máximo 5 L/h por vez (atual: %.1f L/h).\" % atual)\n"
              "    Cancel = True\n"
              "else:\n"
              "    Application.Trace(\"Dosagem DOS-201: %.1f -> %.1f L/h\" % (atual, NewValue))\n")})
    t.add("botao", "BtDosMenos", 208, 484, 92, 42, texto="− 1", scripts={"Click": (
        "Tags[\"DOS201_SP\"] = max(0, (Tags[\"DOS201_SP\"] or 0) - 1)\n")})
    t.add("botao", "BtDosMais", 312, 484, 92, 42, texto="+ 1", scripts={"Click": (
        "Tags[\"DOS201_SP\"] = min(30, (Tags[\"DOS201_SP\"] or 0) + 1)\n")})
    t.add("botao", "BtVerificar", 36, 548, 368, 44, texto="Verificar qualidade agora", cor="#2d4a66",
          scripts={"Click": (
              "# Confere cada parâmetro contra a sua faixa e mostra o resultado\n"
              "faixas = [(\"pH\", \"AIT101\", 6.5, 8.5, \"\"),\n"
              "          (\"Turbidez\", \"AIT102\", 0, 1.0, \" NTU\"),\n"
              "          (\"Cloro residual\", \"AIT103\", 0.5, 2.0, \" mg/L\")]\n"
              "linhas, fora = [], 0\n"
              "for nome, tag, lo, hi, un in faixas:\n"
              "    v = Tags[tag]\n"
              "    ok = lo <= v <= hi\n"
              "    fora += 0 if ok else 1\n"
              "    linhas.append(\"%s: %.2f%s  %s\" % (nome, v, un, \"ok\" if ok else \"FORA DA FAIXA\"))\n"
              "linhas.append(\"\")\n"
              "linhas.append(\"Água dentro do padrão.\" if fora == 0 else \"%d parâmetro(s) fora da faixa.\" % fora)\n"
              "MsgBox(\"\\n\".join(linhas))\n")})
    t.texto("DicaDos", 36, 604, 368, 80,
            "A caixa de dosagem recusa mudanças maiores que 5 L/h\n"
            "de uma vez (script Validate). Os botões −1 e +1 usam script.", 12, APAGADO)

    t.add("grafico", "GrQualidade", 436, 320, 828, 384, titulo="Qualidade · últimos 10 minutos",
          tag="AIT101", cor=CIANO, tag2="AIT102", cor2=AMBAR, tag3="AIT103", cor3=VERDE, janela=600,
          minimo=0, maximo=10, casas=2)
    return t


# ================================================================== 4. Tendências
def tendencias():
    t = Tela("Tendencias", "Tendências")
    cabecalho(t)
    t.add("grafico", "GrNiveis", 16, 72, 1248, 300, titulo="Níveis dos tanques (%)", tag="LT101", cor=AZUL,
          tag2="LT201", cor2=CIANO, tag3="SP_LT101", cor3=ROXO, tag4="SP_LT201", cor4="#f778ba",
          janela=300, minimo=0, maximo=100, casas=1, unidade="%")
    t.add("grafico", "GrRecalque", 16, 384, 1000, 320, titulo="Recalque: vazão (m³/h) e correntes dos motores (A)",
          tag="FT101", cor=VERDE, tag2="B101_Corrente", cor2=AMBAR, tag3="B103_Corrente", cor3=VERMELHO,
          janela=300, escala_auto=True, casas=1)
    t.painel("PainelJanela", 1028, 384, 236, 320, "Período")
    periodo = ("# Troca a janela de tempo dos dois gráficos\n"
               "for g in (\"GrNiveis\", \"GrRecalque\"):\n"
               "    Screen.Item(g).janela = {s}\n"
               "Screen.Item(\"TxtPeriodo\").Caption = \"Mostrando {r}\"\n")
    y = 420
    for seg, rot in [(60, "1 minuto"), (300, "5 minutos"), (900, "15 minutos"), (3600, "1 hora")]:
        t.add("botao", f"BtP{seg}", 1044, y, 204, 40, texto=rot,
              scripts={"Click": periodo.format(s=seg, r=rot)})
        y += 50
    t.texto("TxtPeriodo", 1044, 624, 204, 20, "Mostrando 5 minutos", 13, APAGADO)
    t.texto("DicaTend", 1044, 648, 204, 48, "Com banco de dados ligado,\no gráfico busca o histórico.",
            11, APAGADO)
    return t


# ================================================================== 5. Alarmes
ALARMES = [
    ("AL_NivelAlto_TQ101", "Nível alto no TQ-101 (captação)", "Alta"),
    ("AL_NivelBaixo_TQ201", "Nível baixo no TQ-201 (reservatório)", "Alta"),
    ("AL_PressaoBaixa", "Pressão baixa na linha de recalque", "Média"),
    ("AL_TurbidezAlta", "Turbidez acima de 1 NTU na saída do filtro", "Média"),
    ("B101_Falha", "Falha na bomba B-101", "Alta"),
    ("B102_Falha", "Falha na bomba B-102", "Alta"),
    ("B103_Falha", "Falha na bomba B-103", "Alta"),
]


def alarmes():
    t = Tela("Alarmes", "Alarmes")
    cabecalho(t)
    t.painel("PainelLista", 16, 72, 860, 632)
    t.texto("HEstado", 36, 86, 60, 20, "Estado", 12, APAGADO, negrito=True)
    t.texto("HTag", 110, 86, 210, 20, "Tag", 12, APAGADO, negrito=True)
    t.texto("HDesc", 330, 86, 420, 20, "Descrição", 12, APAGADO, negrito=True)
    t.texto("HPrio", 760, 86, 100, 20, "Prioridade", 12, APAGADO, negrito=True)
    y = 116
    for n, (tag, desc, prio) in enumerate(ALARMES):
        t.add("retangulo", f"Linha{n}", 28, y, 836, 52, fundo="#20272f" if n % 2 == 0 else PAINEL,
              borda="#20272f" if n % 2 == 0 else PAINEL, espessura=0, raio=4, tag=tag, cor_ativo="#3a1f1f")
        t.add("lampada", f"Lamp{n}", 52, y + 15, 22, 22, tag=tag, cor_ligado=VERMELHO)
        t.texto(f"Tag{n}", 110, y + 15, 210, 22, tag, 13, APAGADO)
        t.texto(f"Desc{n}", 330, y + 15, 420, 22, desc, 15)
        t.texto(f"Prio{n}", 760, y + 15, 90, 22, prio, 13, "#ffffff",
                fundo=VERMELHO if prio == "Alta" else "#8a6a2a", alinhamento="center", negrito=True)
        y += 58
    t.texto("DicaAlm", 36, 640, 820, 40,
            "A linha fica avermelhada enquanto o alarme está ativo. Os quatro primeiros vêm do simulador "
            "e piscam sozinhos;\nas falhas de bomba você provoca e reconhece pelos botões ao lado.", 12, APAGADO)

    lista = "[" + ", ".join(f"(\"{a}\", \"{d}\")" for a, d, _ in ALARMES) + "]"
    t.painel("PainelAcoes", 888, 72, 376, 632, "Ações")
    t.add("botao", "BtResumo", 908, 116, 336, 48, texto="Resumo dos alarmes ativos", cor="#2d4a66",
          scripts={"Click": (
              f"ALARMES = {lista}\n"
              "ativos = [d for tag, d in ALARMES if Tags[tag]]\n"
              "if ativos:\n"
              "    MsgBox(\"%d alarme(s) ativo(s):\\n- \" % len(ativos) + \"\\n- \".join(ativos))\n"
              "else:\n"
              "    MsgBox(\"Nenhum alarme ativo.\")\n")})
    t.add("botao", "BtReconhecer", 908, 176, 336, 48, texto="Reconhecer falhas das bombas",
          scripts={"Click": (
              "# Reconhece (zera) as falhas das bombas; os alarmes de processo voltam sozinhos\n"
              "zeradas = [b for b in (\"B101\", \"B102\", \"B103\") if Tags[b + \"_Falha\"]]\n"
              "for b in zeradas:\n"
              "    Tags[b + \"_Falha\"] = False\n"
              "Application.Trace(\"Falhas reconhecidas:\", zeradas, \"por\", Application.User or \"(sem login)\")\n"
              "MsgBox(\"Falhas reconhecidas: \" + (\", \".join(zeradas) or \"nenhuma\"))\n")})
    t.texto("RotSimular", 908, 252, 336, 20, "Simular falha (para teste)", 13, APAGADO, negrito=True)
    y = 280
    for b, rot in [("B101", "B-101"), ("B102", "B-102"), ("B103", "B-103")]:
        t.add("botao", "Sim" + b, 908, y, 336, 44, tag=b + "_Falha", texto="Provocar falha na " + rot,
              acao="ligar", cor="#4a2626", cor_ativo=VERMELHO, scripts={"Click": (
                  f"# A falha também desliga a bomba, como faria o CLP\n"
                  f"Tags[\"{b}_Ligado\"] = False\n"
                  f"Application.Trace(\"Falha simulada na {rot}\")\n")})
        y += 54
    t.texto("DicaSim", 908, 452, 336, 80,
            "Cada botão escreve na tag de falha (ação Ligar)\ne, pelo script Click, desliga a bomba.",
            12, APAGADO)
    return t


# ================================================================== 6. Ajustes
def ajustes():
    t = Tela("Ajustes", "Ajustes do processo", nivel=5)
    cabecalho(t)
    t.scripts = {"OnShow": (
        "quem = Application.User or \"ninguém (sem login)\"\n"
        "Screen.Item(\"TxtQuem\").Caption = \"Alterações registradas no log em nome de: \" + quem\n")}
    t.painel("PainelSP", 16, 72, 760, 632, "Setpoints")
    ajustes_lista = [
        ("SP_LT101", "Nível do TQ-101 (captação)", "%", 20, 95, 1),
        ("SP_LT201", "Nível do TQ-201 (reservatório)", "%", 20, 95, 1),
        ("PT101_SP", "Pressão de recalque", "bar", 2.0, 6.0, 2),
        ("DOS201_SP", "Dosagem de cloro", "L/h", 0, 30, 1),
    ]
    y = 116
    for tag, rot, un, lo, hi, casas in ajustes_lista:
        t.texto("Rot" + tag, 36, y, 340, 22, rot, 16, negrito=True)
        t.texto("Fx" + tag, 36, y + 26, 340, 20, f"Faixa permitida: {lo} a {hi} {un}", 13, APAGADO)
        t.add("entrada", "Ent" + tag, 400, y + 2, 150, 42, tag=tag, casas=casas - 1 if casas > 1 else 0,
              minimo=lo, maximo=hi, scripts={"Validate": (
                  f"# Confirma a faixa e registra quem mudou\n"
                  f"if NewValue < {lo} or NewValue > {hi}:\n"
                  f"    MsgBox(\"{rot}: use um valor entre {lo} e {hi} {un}.\")\n"
                  f"    Cancel = True\n"
                  f"else:\n"
                  f"    Application.Trace(\"{tag}:\", Tags[\"{tag}\"], \"->\", NewValue, \"por\", Application.User or \"(sem login)\")\n")})
        t.texto("Un" + tag, 560, y + 12, 60, 22, un, 15, APAGADO)
        t.add("valor", "Atual" + tag, 620, y + 2, 136, 42, tag=tag, casas=casas - 1 if casas > 1 else 0,
              unidade=un, cor=ROXO, tamanho=18)
        y += 96
    t.texto("HAtual", 620, 90, 136, 20, "Valor atual", 12, APAGADO, alinhamento="right")
    t.texto("TxtQuem", 36, 516, 720, 22, "", 13, APAGADO)
    t.add("botao", "BtPadroes", 36, 556, 280, 46, texto="Restaurar valores padrão", cor="#2d4a66",
          nivel=8, scripts={"Click": (
              "# Somente nível 8 (manutenção) ou acima\n"
              "padroes = {\"SP_LT101\": 70, \"SP_LT201\": 80, \"PT101_SP\": 4.0, \"DOS201_SP\": 12}\n"
              "for tag, valor in padroes.items():\n"
              "    Tags[tag] = valor\n"
              "MsgBox(\"Setpoints restaurados: \" + \", \".join(\"%s=%s\" % kv for kv in padroes.items()))\n")})
    t.texto("DicaPadroes", 330, 556, 430, 46,
            "Esta tela exige nível 5 e o botão ao lado exige nível 8\n(quando o projeto tiver usuários).",
            12, APAGADO)

    t.painel("PainelSessao", 788, 72, 476, 260, "Sessão")
    t.add("botao", "BtEntrar", 808, 116, 436, 46, texto="Entrar / trocar de usuário",
          scripts={"Click": "Application.Login()\n"})
    t.add("botao", "BtSair", 808, 174, 436, 46, texto="Sair", scripts={"Click": "Application.Logout()\n"})
    t.add("botao", "BtNivel", 808, 232, 436, 46, texto="Qual é o meu nível?", cor="#2d4a66",
          scripts={"Click": (
              "if Application.User:\n"
              "    MsgBox(\"%s · nível %d\" % (Application.User, Application.UserLevel))\n"
              "else:\n"
              "    MsgBox(\"Ninguém entrou neste navegador (nível 0).\")\n")})
    t.painel("PainelInfo", 788, 344, 476, 360, "Sobre os níveis")
    t.texto("InfoNiveis", 808, 384, 436, 150,
            "1 · Operador: liga e desliga equipamentos\n"
            "5 · Supervisor: altera setpoints (esta tela)\n"
            "8 · Manutenção: restaura padrões\n"
            "9 · Administrador\n\n"
            "Cadastre os usuários no editor, em Usuários.\n"
            "Sem usuários cadastrados, tudo fica liberado.", 14)
    return t


TELAS = [visao_geral, bombeamento, qualidade, tendencias, alarmes, ajustes]

if __name__ == "__main__":
    for n, f in enumerate(TELAS, 1):
        t = f()
        nome = os.path.join(AQUI, f"{n}_{t.nome}.svtela")
        with open(nome, "w", encoding="utf-8") as arq:
            json.dump(t.dados(), arq, ensure_ascii=False, indent=1)
        print(f"{os.path.basename(nome)}: {len(t.itens)} itens")
    with open(os.path.join(AQUI, "tags_eta.json"), "w", encoding="utf-8") as arq:
        json.dump([{"nome": n, "tipo": t, "endereco": e, "descricao": d} for n, t, e, d in TAGS], arq,
                  ensure_ascii=False, indent=1)
    print(f"tags_eta.json: {len(TAGS)} tags")
