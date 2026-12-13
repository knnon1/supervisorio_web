from django import forms

from .models import Classe, BancoDados, Conexao, Projeto, Tag, Tela, Usuario
from .servicos import PORTAS_PADRAO, ErroProjeto, limpar_scripts, validar_endereco
from nucleo.drivers import ErroDriver, interpretar_tsap
from nucleo.scripts import EVENTOS_PROJETO, EVENTOS_TAG

AJUDA_SCRIPTS = {
    "Global": "Executado uma vez ao iniciar. Funcoes, variaveis e imports definidos aqui ficam disponiveis "
              "em todos os outros scripts.",
    "OnStartRunning": "Executado quando o supervisorio inicia (depois do Global).",
    "OnStopRunning": "Executado quando o supervisorio e encerrado.",
    "OnRead": "Executado a cada leitura com sucesso da tag. Value = valor lido; Me = a propria tag.",
    "OnValueChanged": "Executado quando o valor lido muda. Value = novo valor, OldValue = anterior.",
}


def _campo_script(evento):
    return forms.CharField(
        label=f"Script {evento}", required=False, help_text=AJUDA_SCRIPTS.get(evento, ""),
        widget=forms.Textarea(attrs={"class": "codigo", "rows": 6, "spellcheck": "false"}))


class _ComScripts:
    """Mistura: um campo de texto por evento, gravados em instance.scripts."""
    eventos_script = ()

    def _iniciar_scripts(self, scripts):
        for evento in self.eventos_script:
            self.fields[f"script_{evento}"] = _campo_script(evento)
            self.fields[f"script_{evento}"].initial = (scripts or {}).get(evento, "")

    def _scripts_limpos(self):
        bruto = {e: self.cleaned_data.get(f"script_{e}") or "" for e in self.eventos_script}
        limpos = {}
        for evento, codigo in bruto.items():
            try:
                limpos.update(limpar_scripts({evento: codigo}, self.eventos_script))
            except ErroProjeto as exc:
                self.add_error(f"script_{evento}", str(exc))
        return limpos


class _FormUnicoNoProjeto(forms.ModelForm):
    """Valida 'nome unico por projeto' (o campo projeto nao aparece no formulario)."""

    def __init__(self, *args, projeto, **kwargs):
        super().__init__(*args, **kwargs)
        self.projeto = projeto
        self.instance.projeto = projeto

    def clean_nome(self):
        nome = self.cleaned_data["nome"].strip()
        repetido = type(self.instance).objects.filter(projeto=self.projeto, nome__iexact=nome)
        if self.instance.pk:
            repetido = repetido.exclude(pk=self.instance.pk)
        if repetido.exists():
            raise forms.ValidationError("Ja existe um registro com este nome no projeto.")
        return nome


class ProjetoForm(forms.ModelForm):
    class Meta:
        model = Projeto
        fields = ["nome", "descricao", "porta", "tela_inicial"]
        widgets = {"descricao": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["tela_inicial"].queryset = self.instance.telas.all()
            self.fields["tela_inicial"].empty_label = "(primeira tela)"
        else:
            del self.fields["tela_inicial"]


class ConexaoForm(_FormUnicoNoProjeto):
    class Meta:
        model = Conexao
        fields = ["nome", "tipo", "ip", "porta", "ponto_acesso", "mpi_endereco", "mpi_tipo", "tsap_remoto", "tsap_local",
                  "unidade", "rack", "slot", "inverter_palavras", "xy_octal",
                  "url", "seguranca", "usuario", "senha", "intervalo_ms"]
        widgets = {"senha": forms.PasswordInput(render_value=True)}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in ("porta", "unidade", "seguranca", "mpi_endereco", "mpi_tipo"):  # so usados em alguns protocolos
            self.fields[campo].required = False

    def clean_porta(self):
        porta = self.cleaned_data.get("porta")
        if porta is None:
            porta = PORTAS_PADRAO.get(self.cleaned_data.get("tipo"), 502)
        return porta

    def clean(self):
        dados = super().clean()
        dados["seguranca"] = dados.get("seguranca") or "nenhuma"
        dados["mpi_tipo"] = dados.get("mpi_tipo") or "pg"
        dados["ponto_acesso"] = (dados.get("ponto_acesso") or "").strip() or "S7ONLINE"
        if dados.get("mpi_endereco") is None:
            dados["mpi_endereco"] = 2
        for campo in ("tsap_remoto", "tsap_local"):
            valor = (dados.get(campo) or "").strip()
            dados[campo] = valor
            if valor and dados.get("tipo") == "siemens_mpi":
                try:
                    tsap = interpretar_tsap(valor)
                    dados[campo] = f"{tsap >> 8:02X}.{tsap & 0xFF:02X}"
                except ErroDriver as exc:
                    self.add_error(campo, str(exc))
        if dados.get("tipo") == "opcua":
            url = (dados.get("url") or "").strip()
            if not url.startswith("opc.tcp://") or len(url) < 12:
                self.add_error("url", "Informe o endereco do servidor, ex.: opc.tcp://192.168.0.10:4840")
            dados["url"] = url
        return dados

    def clean_unidade(self):
        unidade = self.cleaned_data.get("unidade")
        return 1 if unidade is None else unidade


class TagForm(_ComScripts, _FormUnicoNoProjeto):
    eventos_script = EVENTOS_TAG

    class Meta:
        model = Tag
        fields = ["nome", "conexao", "tipo", "endereco", "descricao", "historico", "banda_morta", "historico_periodo_s",
                  "nivel"]
        help_texts = {
            "endereco": (
                "Rockwell Logix: nome da tag (Motor1.Ligado, Program:Main.Nivel, Vetor[3]). "
                "SLC/MicroLogix: N7:0, B3:0/1, F8:2. "
                "Siemens (Ethernet ou MPI): DB1.DBX0.0, DB1.DBW2, DB1.DBD4, M0.0, MW10, I0.1, Q0.0. "
                "Mitsubishi: D100, D100.5, W1A, R0, M10, X1F, Y20, B0, SM400, TN0, CN3. "
                "Omron: D100, D100.05, CIO0.01 (ou 0.01), W10, H5.03, A100, E0_100, T5, C5. "
                "OPC UA: NodeId (ns=2;s=Canal1.Dispositivo1.Tag1, ns=3;i=1001) - use 'Procurar no servidor'. "
                "CODESYS / Modbus TCP: HR100 (holding register), IR5 (input register), C0 (coil), "
                "DI3 (entrada discreta), HR100.3 (bit do registrador), %MW100 ou 40101. "
                "Simulador: vazio (memoria), seno:0:100:20, rampa:0:100:20, aleatorio:0:100, pulso:2."
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["conexao"].queryset = self.projeto.conexoes.all()
        self.fields["conexao"].empty_label = None
        for campo in ("banda_morta", "historico_periodo_s"):  # opcionais: vazio = 0
            self.fields[campo].required = False
        self._iniciar_scripts(self.instance.scripts)

    def clean_banda_morta(self):
        return self.cleaned_data.get("banda_morta") or 0

    def clean_historico_periodo_s(self):
        return self.cleaned_data.get("historico_periodo_s") or 0

    def clean(self):
        dados = super().clean()
        conexao = dados.get("conexao")
        if conexao:
            dados["endereco"] = (dados.get("endereco") or "").strip()
            erro = validar_endereco(conexao, dados["endereco"], dados.get("tipo"))
            if erro:
                self.add_error("endereco", erro)
        self.instance.scripts = self._scripts_limpos()
        return dados


class BancoForm(_FormUnicoNoProjeto):
    class Meta:
        model = BancoDados
        fields = ["nome", "tipo", "ativo", "host", "porta", "banco", "usuario", "senha", "ssl",
                  "historico", "esquema", "tabela"]
        widgets = {"senha": forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._senha_atual = self.instance.senha if self.instance.pk else ""
        if self._senha_atual:
            self.fields["senha"].help_text = "Ja existe uma senha gravada. Deixe vazio para manter."

    def clean_senha(self):
        return self.cleaned_data.get("senha") or self._senha_atual


class TelaForm(_FormUnicoNoProjeto):
    class Meta:
        model = Tela
        fields = ["nome", "largura", "altura", "fundo", "fundo_imagem", "fundo_ajuste", "ordem", "classe", "nivel"]
        widgets = {"fundo": forms.TextInput(attrs={"type": "color"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        nomes = list(self.projeto.imagens.values_list("nome", flat=True))
        atual = self.instance.fundo_imagem
        if atual and atual not in nomes:
            nomes.append(atual)
        self.fields["fundo_imagem"].widget = forms.Select(choices=[("", "(nenhuma)")] + [(n, n) for n in nomes])
        classes = list(self.projeto.classes.values_list("nome", flat=True))
        if self.instance.classe and self.instance.classe not in classes:
            classes.append(self.instance.classe)
        self.fields["classe"].widget = forms.Select(choices=[("", "(tela comum)")] + [(n, n) for n in classes])
        if not nomes:
            self.fields["fundo_imagem"].help_text = "Importe imagens na secao Imagens da pagina do projeto."
        self.fields["fundo_ajuste"].required = False

    def clean_fundo_ajuste(self):
        return self.cleaned_data.get("fundo_ajuste") or "cobrir"


class QuadroForm(_FormUnicoNoProjeto):
    """Tela dividida em quadros: ocupa a janela inteira, entao nao tem tamanho proprio."""
    class Meta:
        model = Tela
        fields = ["nome", "fundo", "ordem", "nivel"]
        labels = {"fundo": "cor das divisórias"}
        help_texts = {"fundo": "Aparece nas divisórias e nas sobras em volta das telas.",
                      "nivel": "Nível mínimo para abrir esta divisão. Cada tela mostrada nos quadros continua valendo com o nível dela."}
        widgets = {"fundo": forms.TextInput(attrs={"type": "color"})}


class ImportarForm(forms.Form):
    arquivo = forms.FileField(label="Arquivo base (.svbase)")


class ScriptsProjetoForm(_ComScripts, forms.Form):
    eventos_script = EVENTOS_PROJETO

    def __init__(self, *args, projeto, **kwargs):
        super().__init__(*args, **kwargs)
        self.projeto = projeto
        self._iniciar_scripts(projeto.scripts)
        self.fields["script_Global"].widget.attrs["rows"] = 14

    def clean(self):
        dados = super().clean()
        self.scripts = self._scripts_limpos()
        return dados

    def save(self):
        self.projeto.scripts = self.scripts
        self.projeto.save(update_fields=["scripts", "atualizado_em"])


class ClasseForm(_FormUnicoNoProjeto):
    class Meta:
        model = Classe
        fields = ["nome", "descricao", "largura", "altura", "janela"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        nomes = list(self.projeto.telas.filter(quadros__isnull=True).values_list("nome", flat=True))
        if self.instance.janela and self.instance.janela not in nomes:
            nomes.append(self.instance.janela)
        self.fields["janela"].widget = forms.Select(choices=[("", "(nenhuma)")] + [(n, n) for n in nomes])


class UsuarioForm(_FormUnicoNoProjeto):
    senha = forms.CharField(label="senha", required=False, strip=False, widget=forms.PasswordInput(render_value=False),
                            help_text="Mínimo 4 caracteres.")
    confirmar = forms.CharField(label="confirmar a senha", required=False, strip=False, widget=forms.PasswordInput())

    class Meta:
        model = Usuario
        fields = ["nome", "nome_completo", "nivel", "senha", "confirmar", "ativo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["senha"].help_text = "Deixe em branco para manter a senha atual."
        else:
            self.fields["senha"].required = True
            self.fields["confirmar"].required = True

    def clean(self):
        dados = super().clean()
        senha, confirmar = dados.get("senha") or "", dados.get("confirmar") or ""
        if senha or confirmar:
            if senha != confirmar:
                self.add_error("confirmar", "As senhas não conferem.")
            elif len(senha) < 4:
                self.add_error("senha", "Use pelo menos 4 caracteres.")
        return dados

    def save(self, commit=True):
        from nucleo.acesso import gerar_hash
        usuario = super().save(commit=False)
        if self.cleaned_data.get("senha"):
            usuario.senha_hash = gerar_hash(self.cleaned_data["senha"])
        if commit:
            usuario.save()
        return usuario


class AcessoForm(forms.ModelForm):
    class Meta:
        model = Projeto
        fields = ["exigir_login", "sessao_minutos"]
