from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

TIPOS_CONEXAO = [
    ("rockwell_logix", "Rockwell - ControlLogix / CompactLogix / Micro800"),
    ("rockwell_slc", "Rockwell - SLC 500 / MicroLogix"),
    ("siemens_s7", "Siemens - S7-300 / 400 / 1200 / 1500"),
    ("siemens_mpi", "Siemens - S7-300 / 400 via MPI (adaptador MPI-Ethernet)"),
    ("siemens_pcadapter", "Siemens - S7-300 / 400 via MPI (cabo PC Adapter USB / RS232)"),
    ("modbus_tcp", "CODESYS / Modbus TCP"),
    ("mitsubishi_mc", "Mitsubishi - MELSEC Q / L / iQ-R / iQ-F (protocolo MC 3E / SLMP)"),
    ("omron_fins_tcp", "Omron - FINS/TCP (CS / CJ / CP / NJ / NX)"),
    ("omron_fins_udp", "Omron - FINS/UDP (CS / CJ / CP / NJ / NX)"),
    ("opcua", "OPC UA (cliente)"),
    ("simulador", "Simulador (sem CLP)"),
]

TIPOS_DADO = [
    ("BOOL", "BOOL - bit"),
    ("INT", "INT - inteiro 16 bits"),
    ("UINT", "UINT / WORD - 16 bits sem sinal"),
    ("DINT", "DINT - inteiro 32 bits"),
    ("REAL", "REAL - ponto flutuante"),
]

NIVEIS = [(0, "0 · Livre (sem login)"), (1, "1 · Operador"), (2, "2"), (3, "3"), (4, "4"),
          (5, "5 · Supervisor"), (6, "6"), (7, "7"), (8, "8 · Manutenção"), (9, "9 · Administrador")]

validar_cor = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use o formato #RRGGBB.")
validar_nome_tag = RegexValidator(
    r"^[A-Za-z_][A-Za-z0-9_]*$",
    "Use apenas letras, numeros e _ (sem espacos), comecando por letra.",
)


class Projeto(models.Model):
    nome = models.CharField("nome", max_length=80)
    descricao = models.TextField("descricao", blank=True)
    porta = models.PositiveIntegerField(
        "porta do supervisorio", default=8080,
        validators=[MinValueValidator(1), MaxValueValidator(65535)],
        help_text="Porta HTTP em que o supervisorio gerado sera servido.",
    )
    tela_inicial = models.ForeignKey(
        "Tela", verbose_name="tela inicial", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    # scripts do projeto: Global, OnStartRunning, OnStopRunning (evento -> codigo Python)
    scripts = models.JSONField(default=dict, blank=True)
    exigir_login = models.BooleanField(
        "exigir login para abrir o supervisório", default=False, db_default=False,
        help_text="Sem login, ninguém vê as telas. Desmarcado: qualquer um vê e opera o que tiver nível 0 (livre).")
    sessao_minutos = models.PositiveIntegerField(
        "sair sozinho após (minutos sem operar)", default=30, db_default=30, validators=[MaxValueValidator(1440)],
        help_text="0 = a sessão não expira.")
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Conexao(models.Model):
    projeto = models.ForeignKey(Projeto, on_delete=models.CASCADE, related_name="conexoes")
    nome = models.CharField("nome", max_length=40)
    tipo = models.CharField("tipo de CLP", max_length=20, choices=TIPOS_CONEXAO)
    ip = models.GenericIPAddressField("endereco IP", protocol="IPv4", default="192.168.0.1")
    rack = models.PositiveSmallIntegerField(
        "rack", default=0, help_text="Somente Siemens. Normalmente 0.")
    slot = models.PositiveSmallIntegerField(
        "slot", default=0,
        help_text="Siemens: S7-300 = 2, S7-1200/1500 = 1. Rockwell: slot da CPU (normalmente 0).")
    porta = models.PositiveIntegerField(
        "porta TCP", default=502,
        validators=[MinValueValidator(1), MaxValueValidator(65535)],
        help_text="Modbus TCP: 502. Omron FINS: 9600. S7 via MPI: 102 (porta RFC1006 do adaptador). "
                  "Mitsubishi: a porta aberta para MC/SLMP no CLP.")
    unidade = models.PositiveSmallIntegerField(
        "ID da unidade (Unit ID)", default=1, validators=[MaxValueValidator(255)],
        help_text="Somente Modbus TCP. Normalmente 1 (alguns CLPs usam 0 ou 255).")
    inverter_palavras = models.BooleanField(
        "inverter palavras em valores de 32 bits", default=False,
        help_text="Somente Modbus TCP. Marque se DINT/REAL aparecerem com valores absurdos "
                  "(palavra menos significativa no primeiro registrador, comum no CODESYS).")
    url = models.CharField(
        "endereco do servidor OPC UA", max_length=200, blank=True,
        help_text="Ex.: opc.tcp://192.168.0.10:4840 (Kepware: porta 49320; CODESYS: 4840; Siemens S7-1500: 4840).")
    seguranca = models.CharField(
        "seguranca OPC UA", max_length=24, default="nenhuma",
        choices=[("nenhuma", "Nenhuma (None)"),
                 ("assinar", "Basic256Sha256 - assinar (Sign)"),
                 ("assinar_criptografar", "Basic256Sha256 - assinar e criptografar (SignAndEncrypt)")],
        help_text="Com seguranca, o supervisorio gera um certificado proprio na pasta pki/ que precisa "
                  "ser aceito (marcado como confiavel) no servidor OPC UA.")
    usuario = models.CharField("usuario OPC UA", max_length=80, blank=True,
                               help_text="Deixe vazio para acesso anonimo.")
    senha = models.CharField(
        "senha OPC UA", max_length=120, blank=True,
        help_text="Fica gravada sem criptografia no projeto, no arquivo base e no supervisorio gerado.")
    xy_octal = models.BooleanField(
        "X/Y em octal (iQ-F / FX5)", default=False,
        help_text="Somente Mitsubishi. Marque para CLPs iQ-F (FX5), que numeram X e Y em octal. "
                  "Q, L e iQ-R usam hexadecimal.")
    mpi_endereco = models.PositiveSmallIntegerField(
        "endereco MPI da CPU", default=2, validators=[MaxValueValidator(126)],
        help_text="S7 via MPI (adaptador ou PC Adapter). Normalmente 2 na CPU S7-300 (veja na configuracao de hardware do Step 7).")
    mpi_tipo = models.CharField(
        "tipo de conexao S7", max_length=2, default="pg",
        choices=[("pg", "PG (programadora) - padrao"), ("op", "OP (painel)"), ("s7", "S7 basica")],
        help_text="Somente S7 via MPI. Troque para OP se o adaptador ou a CPU recusar a conexao PG.")
    ponto_acesso = models.CharField(
        "ponto de acesso (PG/PC)", max_length=40, default="S7ONLINE", blank=True,
        help_text="Somente PC Adapter. Ponto de acesso configurado em 'Set PG/PC Interface' apontando para "
                  "o PC Adapter (MPI). Normalmente S7ONLINE.")
    tsap_remoto = models.CharField(
        "TSAP remoto (opcional)", max_length=9, blank=True,
        help_text="Somente S7 via MPI. Deixe vazio para calcular pelo endereco MPI (ex.: MPI 2 = 01.02). "
                  "Preencha (ex.: 03.02) se o manual do adaptador indicar outro TSAP.")
    tsap_local = models.CharField(
        "TSAP local (opcional)", max_length=9, blank=True,
        help_text="Somente S7 via MPI. Vazio = 01.00.")
    intervalo_ms = models.PositiveIntegerField(
        "intervalo de leitura (ms)", default=1000,
        validators=[MinValueValidator(100), MaxValueValidator(60000)])

    class Meta:
        ordering = ["nome"]
        constraints = [models.UniqueConstraint(fields=["projeto", "nome"], name="conexao_unica_por_projeto")]
        verbose_name = "conexao"

    def __str__(self):
        return self.nome

    def como_dict(self):
        return {"id": self.pk, "nome": self.nome, "tipo": self.tipo, "ip": self.ip,
                "rack": self.rack, "slot": self.slot, "porta": self.porta, "unidade": self.unidade,
                "inverter_palavras": self.inverter_palavras, "xy_octal": self.xy_octal,
                "url": self.url, "seguranca": self.seguranca, "usuario": self.usuario, "senha": self.senha,
                "mpi_endereco": self.mpi_endereco, "mpi_tipo": self.mpi_tipo, "ponto_acesso": self.ponto_acesso,
                "tsap_remoto": self.tsap_remoto, "tsap_local": self.tsap_local,
                "intervalo_ms": self.intervalo_ms}


class Tag(models.Model):
    projeto = models.ForeignKey(Projeto, on_delete=models.CASCADE, related_name="tags")
    nome = models.CharField("nome", max_length=60, validators=[validar_nome_tag])
    conexao = models.ForeignKey(Conexao, verbose_name="conexao", on_delete=models.CASCADE, related_name="tags")
    endereco = models.CharField("endereco no CLP", max_length=120, blank=True)
    tipo = models.CharField("tipo de dado", max_length=8, choices=TIPOS_DADO, default="BOOL")
    descricao = models.CharField("descricao", max_length=200, blank=True)
    scripts = models.JSONField(default=dict, blank=True)  # OnRead, OnValueChanged
    historico = models.BooleanField(
        "gravar historico no banco de dados", default=False,
        help_text="So tem efeito se o projeto tiver um banco de dados com historico ligado.")
    banda_morta = models.FloatField(
        "banda morta", default=0, validators=[MinValueValidator(0)],
        help_text="Grava quando o valor variar mais que isto. 0 = grava qualquer mudanca.")
    historico_periodo_s = models.PositiveIntegerField(
        "gravar tambem a cada (s)", default=0,
        help_text="Grava o valor periodicamente mesmo sem mudanca. 0 = so quando mudar.")
    nivel = models.PositiveSmallIntegerField(
        "nível mínimo para escrever", default=0, db_default=0, choices=NIVEIS, blank=True,
        help_text="Além do nível do botão/entrada, a escrita nesta tag exige este nível.")

    class Meta:
        ordering = ["nome"]
        constraints = [models.UniqueConstraint(fields=["projeto", "nome"], name="tag_unica_por_projeto")]

    def __str__(self):
        return self.nome


class Tela(models.Model):
    projeto = models.ForeignKey(Projeto, on_delete=models.CASCADE, related_name="telas")
    nome = models.CharField("nome", max_length=60)
    largura = models.PositiveIntegerField(
        "largura (px)", default=1280, validators=[MinValueValidator(20), MaxValueValidator(8000)])
    altura = models.PositiveIntegerField(
        "altura (px)", default=720, validators=[MinValueValidator(20), MaxValueValidator(8000)])
    fundo = models.CharField("cor de fundo", max_length=7, default="#0d1117", validators=[validar_cor])
    ordem = models.PositiveIntegerField("ordem no menu", default=0)
    itens = models.JSONField(default=list, blank=True)
    scripts = models.JSONField(default=dict, blank=True)  # OnPreShow, OnShow, OnHide
    fundo_imagem = models.CharField("imagem de fundo", max_length=100, blank=True,
                                    help_text="Imagem da biblioteca do projeto desenhada atras dos itens.")
    nivel = models.PositiveSmallIntegerField(
        "nível de acesso", default=0, db_default=0, choices=NIVEIS, blank=True,
        help_text="Nível mínimo para abrir esta tela e operar os comandos dela.")
    classe = models.CharField(
        "janela de objeto da classe", max_length=40, blank=True,
        help_text="Use esta tela como janela (popup) de uma classe: os itens podem usar as propriedades do objeto "
                  "clicado (ex.: botão Ligar escrevendo em @ligado).")
    fundo_ajuste = models.CharField(
        "ajuste da imagem de fundo", max_length=10, default="cobrir",
        choices=[("cobrir", "Preencher a tela (pode cortar)"), ("ajustar", "Ajustar (mostra a imagem inteira)"),
                 ("esticar", "Esticar"), ("centro", "Tamanho original, centralizada")])

    # tela dividida em quadros (ver editor/quadros.py); None = tela comum
    quadros = models.JSONField(null=True, blank=True, default=None)

    class Meta:
        ordering = ["ordem", "nome"]
        constraints = [models.UniqueConstraint(fields=["projeto", "nome"], name="tela_unica_por_projeto")]

    def __str__(self):
        return self.nome


class Imagem(models.Model):
    """Imagem importada para o projeto (guardada no banco: vai junto no arquivo base e no ZIP)."""
    projeto = models.ForeignKey(Projeto, on_delete=models.CASCADE, related_name="imagens")
    nome = models.CharField("nome do arquivo", max_length=100)
    tipo = models.CharField(max_length=40)  # tipo MIME
    dados = models.BinaryField()
    tamanho = models.PositiveIntegerField(default=0)
    criado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nome"]
        constraints = [models.UniqueConstraint(fields=["projeto", "nome"], name="imagem_unica_por_projeto")]

    def __str__(self):
        return self.nome


TIPOS_BANCO = [("postgresql", "PostgreSQL")]

validar_nome_sql = RegexValidator(
    r"^[A-Za-z_][A-Za-z0-9_]{0,62}$", "Use letras, numeros e _ (sem espacos), comecando por letra.")


class BancoDados(models.Model):
    """Banco de dados opcional: historico das tags e consultas pelos scripts."""
    projeto = models.ForeignKey(Projeto, on_delete=models.CASCADE, related_name="bancos")
    nome = models.CharField("nome", max_length=40, validators=[validar_nome_tag],
                            help_text="Usado nos scripts: Application.GetDatabase(\"nome\").")
    tipo = models.CharField("tipo de banco", max_length=20, choices=TIPOS_BANCO, default="postgresql")
    ativo = models.BooleanField("ativo", default=True,
                                help_text="Desmarque para manter a configuracao sem usar o banco.")
    host = models.CharField("servidor (IP ou nome)", max_length=200, default="127.0.0.1")
    porta = models.PositiveIntegerField("porta", default=5432, validators=[MinValueValidator(1), MaxValueValidator(65535)])
    banco = models.CharField("nome do banco", max_length=63, default="supervisorio",
                             help_text="O banco precisa existir no servidor (CREATE DATABASE).")
    usuario = models.CharField("usuario", max_length=63, default="postgres")
    senha = models.CharField("senha", max_length=120, blank=True)
    ssl = models.BooleanField("usar SSL", default=False)
    historico = models.BooleanField(
        "gravar historico das tags", default=True,
        help_text="Grava as tags marcadas com 'gravar historico'. A tabela e criada automaticamente.")
    esquema = models.CharField("esquema", max_length=63, default="public", validators=[validar_nome_sql])
    tabela = models.CharField("tabela do historico", max_length=63, default="historico", validators=[validar_nome_sql])

    class Meta:
        ordering = ["nome"]
        constraints = [models.UniqueConstraint(fields=["projeto", "nome"], name="banco_unico_por_projeto")]

    def __str__(self):
        return self.nome

    def como_dict(self):
        return {"nome": self.nome, "tipo": self.tipo, "host": self.host, "porta": self.porta, "banco": self.banco,
                "usuario": self.usuario, "senha": self.senha, "ssl": self.ssl, "historico": self.historico,
                "esquema": self.esquema, "tabela": self.tabela}


class Usuario(models.Model):
    """Usuário do supervisório (não do editor): entra pelo navegador e opera conforme o nível."""
    projeto = models.ForeignKey(Projeto, on_delete=models.CASCADE, related_name="usuarios")
    nome = models.CharField("usuário", max_length=40, validators=[RegexValidator(
        r"^[A-Za-z0-9_.\-]+$", "Use letras, números, ponto, hífen ou _ (sem espaços e sem acentos).")])
    nome_completo = models.CharField("nome completo", max_length=80, blank=True)
    nivel = models.PositiveSmallIntegerField(
        "nível de acesso", default=1, choices=[n for n in NIVEIS if n[0] > 0],
        help_text="Pode abrir telas e operar comandos com nível igual ou menor que este.")
    senha_hash = models.CharField(max_length=200, editable=False)
    ativo = models.BooleanField("ativo", default=True, help_text="Desmarcado: o usuário não consegue entrar.")

    class Meta:
        ordering = ["-nivel", "nome"]
        constraints = [models.UniqueConstraint(fields=["projeto", "nome"], name="usuario_unico_por_projeto")]

    def __str__(self):
        return self.nome

    def como_dict(self):
        return {"nome": self.nome, "nome_completo": self.nome_completo, "nivel": self.nivel,
                "hash": self.senha_hash, "ativo": self.ativo}


TIPOS_PROPRIEDADE = [("bool", "Ligado/desligado (bool)"), ("numero", "Número"), ("texto", "Texto")]


class Classe(models.Model):
    """Objeto reutilizavel (ex.: Valvula): pecas desenhadas + propriedades proprias + animacoes por peca.

    propriedades: [{"nome": "ligado", "tipo": "bool", "padrao": false, "descricao": ""}, ...]
    itens: pecas como os itens de tela, cada uma com "animacoes":
           [{"prop": "ligado", "op": "ligado", "valor": "", "attr": "fundo", "res": "#2f9e68"}, ...]
    """
    projeto = models.ForeignKey(Projeto, on_delete=models.CASCADE, related_name="classes")
    nome = models.CharField("nome", max_length=40, validators=[validar_nome_tag],
                            help_text="Ex.: Valvula, Motor, Bomba. Letras, números e _.")
    descricao = models.CharField("descrição", max_length=200, blank=True)
    largura = models.PositiveIntegerField("largura (px)", default=80,
                                          validators=[MinValueValidator(10), MaxValueValidator(2000)])
    altura = models.PositiveIntegerField("altura (px)", default=80,
                                         validators=[MinValueValidator(10), MaxValueValidator(2000)])
    janela = models.CharField(
        "janela ao clicar", max_length=60, blank=True,
        help_text="Tela aberta como janela (popup) quando o operador clica num objeto desta classe.")
    propriedades = models.JSONField(default=list, blank=True)
    itens = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["nome"]
        constraints = [models.UniqueConstraint(fields=["projeto", "nome"], name="classe_unica_por_projeto")]

    def __str__(self):
        return self.nome

    def como_dict(self):
        return {"nome": self.nome, "descricao": self.descricao, "largura": self.largura, "altura": self.altura,
                "janela": self.janela, "propriedades": self.propriedades or [], "itens": self.itens or []}
