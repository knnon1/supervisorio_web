import json

from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from nucleo.acesso import AcessoNegado
from nucleo.drivers import criar_driver
from nucleo.scripts import EVENTOS_ENTRADA, EVENTOS_ITEM, EVENTOS_TELA, PARAMETROS, visao_cliente

from . import quadros, servicos, tags_arquivo
from .forms import AcessoForm, BancoForm, ClasseForm, ConexaoForm, ImportarForm, ProjetoForm, QuadroForm, ScriptsProjetoForm, TagForm, TelaForm, UsuarioForm
from .models import BancoDados, Classe, Conexao, Imagem, Projeto, Tag, Tela, Usuario


def _formulario(request, form, titulo, voltar, **extra):
    return render(request, "editor/form.html", {"form": form, "titulo": titulo, "voltar": voltar, **extra})


def _painel(projeto, aba=""):
    return reverse("projeto", args=[projeto.pk]) + (f"#{aba}" if aba else "")


# ------------------------------------------------------------------ projetos
def projetos(request):
    return render(request, "editor/projetos.html", {
        "projetos": Projeto.objects.all(), "importar": ImportarForm()})


def projeto_novo(request):
    form = ProjetoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        projeto = form.save()
        messages.success(request, "Projeto criado. Comece configurando a conexao com o CLP.")
        return redirect(_painel(projeto))
    return _formulario(request, form, "Novo projeto", reverse("projetos"))


def projeto_editar(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    form = ProjetoForm(request.POST or None, instance=projeto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Projeto atualizado.")
        return redirect(_painel(projeto))
    return _formulario(request, form, "Configuracoes do projeto", _painel(projeto), projeto=projeto)


@require_POST
def projeto_excluir(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    servicos.parar_motor(projeto.pk)
    projeto.delete()
    messages.success(request, "Projeto excluido.")
    return redirect("projetos")


@require_POST
def projeto_importar(request):
    form = ImportarForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "Selecione um arquivo base.")
        return redirect("projetos")
    try:
        projeto = servicos.importar_base(form.cleaned_data["arquivo"].read())
    except servicos.ErroProjeto as exc:
        messages.error(request, str(exc))
        return redirect("projetos")
    messages.success(request, f"Projeto '{projeto.nome}' importado.")
    return redirect(_painel(projeto))


def projeto(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    uso = servicos.uso_das_tags(projeto)
    tags = list(projeto.tags.select_related("conexao"))
    for tag in tags:
        tag.uso = uso.get(tag.nome, 0)
    telas = list(projeto.telas.all())
    for tela in telas:
        tela.partes = quadros.folhas(tela.quadros)
    return render(request, "editor/projeto.html", {
        "projeto": projeto,
        "conexoes": projeto.conexoes.all(),
        "bancos": projeto.bancos.all(),
        "tags_historico": sum(1 for t in tags if t.historico),
        "tags": tags,
        "telas": telas,
        "classes": _classes_com_uso(projeto),
        "usuarios": projeto.usuarios.all(),
        "form_acesso": AcessoForm(instance=projeto),
        "pendencias": servicos.pendencias(projeto),
        "qtd_scripts": servicos.contar_scripts(projeto),
        "imagens": _imagens_com_uso(projeto),
        "extensao_base": servicos.EXTENSAO_BASE,
    })


def _classes_com_uso(projeto):
    uso = {}
    for tela in projeto.telas.all():
        for item in tela.itens:
            if item.get("tipo") == "objeto":
                uso[item.get("classe")] = uso.get(item.get("classe"), 0) + 1
    classes = list(projeto.classes.all())
    for c in classes:
        c.uso = uso.get(c.nome, 0)
        c.qtd_animacoes = sum(len(p.get("animacoes") or []) for p in c.itens)
    return classes


def _imagens_com_uso(projeto):
    uso = servicos.uso_das_imagens(projeto)
    imagens = list(projeto.imagens.defer("dados"))
    for imagem in imagens:
        imagem.uso = uso.get(imagem.nome, 0)
    return imagens


# ------------------------------------------------------------------- imagens
@require_POST
def imagens_importar(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    arquivos = request.FILES.getlist("arquivos")
    if not arquivos:
        messages.error(request, "Escolha uma ou mais imagens.")
    novas, substituidas = [], []
    for arquivo in arquivos:
        try:
            imagem, substituiu = servicos.salvar_imagem(projeto, arquivo.name, arquivo.read())
        except servicos.ErroProjeto as exc:
            messages.error(request, str(exc))
            continue
        (substituidas if substituiu else novas).append(imagem.nome)
    if novas:
        messages.success(request, f"Imagem(ns) importada(s): {', '.join(novas)}.")
    if substituidas:
        messages.success(request, f"Imagem(ns) substituida(s): {', '.join(substituidas)}.")
    if novas or substituidas:
        projeto.save(update_fields=["atualizado_em"])
    return redirect(_painel(projeto, "imagens"))


def imagem_arquivo(request, pk, nome):
    imagem = get_object_or_404(Imagem, projeto_id=pk, nome=nome)
    resposta = HttpResponse(bytes(imagem.dados), content_type=imagem.tipo)
    resposta["Cache-Control"] = "no-cache"
    resposta["X-Content-Type-Options"] = "nosniff"
    # SVG aberto direto no navegador nao pode rodar script
    resposta["Content-Security-Policy"] = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox"
    return resposta


@require_POST
def imagem_excluir(request, pk):
    imagem = get_object_or_404(Imagem, pk=pk)
    projeto = imagem.projeto
    imagem.delete()
    messages.success(request, f"Imagem {imagem.nome} excluida.")
    return redirect(_painel(projeto, "imagens"))


def projeto_scripts(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    form = ScriptsProjetoForm(request.POST or None, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Scripts do projeto salvos.")
        return redirect(_painel(projeto))
    return _formulario(request, form, "Scripts do projeto", _painel(projeto), projeto=projeto, ajuda_scripts=True)


# ------------------------------------------------------------------ conexoes
def conexao_nova(request, projeto_pk):
    projeto = get_object_or_404(Projeto, pk=projeto_pk)
    form = ConexaoForm(request.POST or None, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Conexao criada.")
        return redirect(_painel(projeto, "conexoes"))
    return _formulario(request, form, "Nova conexao com CLP", _painel(projeto, "conexoes"),
                       projeto=projeto, form_conexao=True)


def conexao_editar(request, pk):
    conexao = get_object_or_404(Conexao, pk=pk)
    projeto = conexao.projeto
    form = ConexaoForm(request.POST or None, instance=conexao, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Conexao atualizada.")
        return redirect(_painel(projeto, "conexoes"))
    return _formulario(request, form, f"Conexao {conexao.nome}", _painel(projeto, "conexoes"),
                       projeto=projeto, form_conexao=True)


@require_POST
def conexao_excluir(request, pk):
    conexao = get_object_or_404(Conexao, pk=pk)
    projeto = conexao.projeto
    conexao.delete()
    messages.success(request, "Conexao e suas tags excluidas.")
    return redirect(_painel(projeto, "conexoes"))


@require_POST
def conexao_testar(request, pk):
    conexao = get_object_or_404(Conexao, pk=pk)
    driver = None
    try:
        driver = criar_driver(conexao.como_dict())
        driver.conectar()
        return JsonResponse({"ok": True, "mensagem": f"Conexao com {conexao.ip} estabelecida."
                             if conexao.tipo != "simulador" else "Simulador pronto."})
    except Exception as exc:
        return JsonResponse({"ok": False, "mensagem": str(exc) or exc.__class__.__name__})
    finally:
        if driver is not None:
            driver.desconectar()


def conexao_navegar(request, pk):
    conexao = get_object_or_404(Conexao, pk=pk, tipo="opcua")
    try:
        itens = servicos.navegar_opcua(conexao, request.GET.get("no"))
    except Exception as exc:
        return JsonResponse({"ok": False, "erro": str(exc) or exc.__class__.__name__})
    return JsonResponse({"ok": True, "itens": itens})


# ------------------------------------------------------------ banco de dados
def banco_novo(request, projeto_pk):
    projeto = get_object_or_404(Projeto, pk=projeto_pk)
    form = BancoForm(request.POST or None, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Banco de dados adicionado. Use 'Testar' para conferir a conexao.")
        return redirect(_painel(projeto, "bancos"))
    return _formulario(request, form, "Novo banco de dados", _painel(projeto, "bancos"), projeto=projeto)


def banco_editar(request, pk):
    banco = get_object_or_404(BancoDados, pk=pk)
    projeto = banco.projeto
    form = BancoForm(request.POST or None, instance=banco, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Banco de dados atualizado.")
        return redirect(_painel(projeto, "bancos"))
    return _formulario(request, form, f"Banco de dados {banco.nome}", _painel(projeto, "bancos"), projeto=projeto)


@require_POST
def banco_excluir(request, pk):
    banco = get_object_or_404(BancoDados, pk=pk)
    projeto = banco.projeto
    banco.delete()
    messages.success(request, "Banco de dados removido do projeto (os dados gravados no servidor nao foram apagados).")
    return redirect(_painel(projeto, "bancos"))


@require_POST
def banco_testar(request, pk):
    banco = get_object_or_404(BancoDados, pk=pk)
    try:
        from nucleo.banco import testar
        return JsonResponse({"ok": True, "mensagem": testar(banco.como_dict())})
    except Exception as exc:
        return JsonResponse({"ok": False, "mensagem": str(exc) or exc.__class__.__name__})


# ------------------------------------------------------------------ usuarios
def usuario_novo(request, projeto_pk):
    projeto = get_object_or_404(Projeto, pk=projeto_pk)
    form = UsuarioForm(request.POST or None, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Usuário '{form.instance.nome}' criado.")
        return redirect(_painel(projeto, "usuarios"))
    return _formulario(request, form, "Novo usuário", _painel(projeto, "usuarios"), projeto=projeto)


def usuario_editar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    projeto = usuario.projeto
    form = UsuarioForm(request.POST or None, instance=usuario, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Usuário '{usuario.nome}' atualizado.")
        return redirect(_painel(projeto, "usuarios"))
    return _formulario(request, form, f"Usuário {usuario.nome}", _painel(projeto, "usuarios"), projeto=projeto)


@require_POST
def usuario_excluir(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    projeto = usuario.projeto
    usuario.delete()
    messages.success(request, f"Usuário '{usuario.nome}' excluído.")
    return redirect(_painel(projeto, "usuarios"))


@require_POST
def projeto_acesso(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    form = AcessoForm(request.POST, instance=projeto)
    if form.is_valid():
        form.save()
        messages.success(request, "Configuração de acesso salva.")
    else:
        messages.error(request, "Configuração de acesso inválida: " + "; ".join(
            f"{campo}: {' '.join(erros)}" for campo, erros in form.errors.items()))
    return redirect(_painel(projeto, "usuarios"))


def _contexto_tag(projeto):
    return {"navegador_opcua": {
        "conexoes": list(projeto.conexoes.filter(tipo="opcua").values_list("pk", flat=True)),
        "url": reverse("conexao_navegar", args=[0]),
    }}


# ---------------------------------------------------------------------- tags
def tag_nova(request, projeto_pk):
    projeto = get_object_or_404(Projeto, pk=projeto_pk)
    if not projeto.conexoes.exists():
        messages.error(request, "Crie uma conexao antes de cadastrar tags.")
        return redirect(_painel(projeto, "conexoes"))
    form = TagForm(request.POST or None, projeto=projeto)
    extra = dict(_contexto_tag(projeto), ajuda_scripts=True)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Tag criada.")
        if "salvar_e_nova" in request.POST:
            return redirect("tag_nova", projeto_pk=projeto.pk)
        return redirect(_painel(projeto, "tags"))
    return _formulario(request, form, "Nova tag", _painel(projeto, "tags"), projeto=projeto, salvar_e_nova=True,
                       **extra)


def tag_editar(request, pk):
    tag = get_object_or_404(Tag, pk=pk)
    projeto = tag.projeto
    nome_antigo = tag.nome
    form = TagForm(request.POST or None, instance=tag, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        tag = form.save()
        servicos.renomear_referencia(projeto, "tag", nome_antigo, tag.nome)
        messages.success(request, "Tag atualizada.")
        return redirect(_painel(projeto, "tags"))
    return _formulario(request, form, f"Tag {nome_antigo}", _painel(projeto, "tags"), projeto=projeto,
                       ajuda_scripts=True, **_contexto_tag(projeto))


@require_POST
def tag_excluir(request, pk):
    tag = get_object_or_404(Tag, pk=pk)
    projeto = tag.projeto
    tag.delete()
    messages.success(request, "Tag excluida.")
    return redirect(_painel(projeto, "tags"))


def tags_exportar(request, projeto_pk):
    projeto = get_object_or_404(Projeto, pk=projeto_pk)
    resposta = HttpResponse(tags_arquivo.exportar(projeto), content_type="text/csv; charset=utf-8")
    nome = servicos.re.sub(r"[^A-Za-z0-9_-]+", "_", projeto.nome).strip("_") or "projeto"
    resposta["Content-Disposition"] = f'attachment; filename="Tags_{nome}.csv"'
    return resposta


def tags_importar(request, projeto_pk):
    """Le as tags do arquivo (ou do CLP), mostra para escolher e grava as escolhidas."""
    projeto = get_object_or_404(Projeto, pk=projeto_pk)
    conexoes = list(projeto.conexoes.all())
    conexao = next((c for c in conexoes if str(c.pk) == request.POST.get("conexao")), conexoes[0] if conexoes else None)
    opcoes = {"prefixo": request.POST.get("prefixo", "").strip()[:20], "dbs": request.POST.get("dbs", ""),
              "limite_array": 50}
    if request.POST.get("limite_array", "").isdigit():
        opcoes["limite_array"] = min(max(int(request.POST["limite_array"]), 1), 5000)
    contexto = {"projeto": projeto, "conexoes": conexoes, "conexao": conexao, "opcoes": opcoes}
    acao = request.POST.get("acao")
    if request.method == "POST" and conexao:
        try:
            if acao == "gravar":
                try:
                    linhas = json.loads(request.POST.get("linhas") or "[]")
                except ValueError:
                    raise servicos.ErroProjeto("Lista de tags invalida.")
                criadas, atualizadas, mantidas, erros = tags_arquivo.gravar(
                    projeto, linhas, conexao, request.POST.get("modo") == "atualizar")
                resumo = [f"{criadas} tag(s) criada(s)"]
                if atualizadas:
                    resumo.append(f"{atualizadas} atualizada(s)")
                if mantidas:
                    resumo.append(f"{mantidas} já existia(m) e foi(ram) mantida(s)")
                messages.success(request, ", ".join(resumo) + ".")
                for erro in erros[:10]:
                    messages.error(request, erro)
                if len(erros) > 10:
                    messages.error(request, f"... e mais {len(erros) - 10} tag(s) com erro.")
                return redirect(_painel(projeto, "tags"))
            leitura = tags_arquivo.Leitura(opcoes["limite_array"], tags_arquivo.numeros_de_db(opcoes["dbs"]))
            if acao == "clp":
                tags_arquivo.ler_do_clp(conexao, leitura)
            else:
                arquivos = request.FILES.getlist("arquivos")
                if not arquivos:
                    raise servicos.ErroProjeto("Escolha o arquivo exportado do software do CLP.")
                tags_arquivo.ler_arquivos([(a.name, a.read()) for a in arquivos], leitura)
            tags_arquivo.preparar(projeto, leitura, conexao, opcoes["prefixo"])
            contexto.update(leitura=leitura, ignoradas=leitura.ignoradas.most_common(),
                            total_ignoradas=sum(leitura.ignoradas.values()))
        except servicos.ErroProjeto as exc:
            messages.error(request, str(exc))
    return render(request, "editor/tags_importar.html", contexto)


# --------------------------------------------------------------------- telas
def tela_nova(request, projeto_pk):
    projeto = get_object_or_404(Projeto, pk=projeto_pk)
    form = TelaForm(request.POST or None, projeto=projeto, initial={"ordem": projeto.telas.count() + 1})
    if request.method == "POST" and form.is_valid():
        tela = form.save()
        return redirect("tela_editor", pk=tela.pk)
    return _formulario(request, form, "Nova tela", _painel(projeto, "telas"), projeto=projeto)


def quadro_novo(request, projeto_pk):
    projeto = get_object_or_404(Projeto, pk=projeto_pk)
    form = QuadroForm(request.POST or None, projeto=projeto, initial={"ordem": projeto.telas.count() + 1})
    if request.method == "POST" and form.is_valid():
        tela = form.save(commit=False)
        tela.quadros = quadros.padrao()
        tela.save()
        return redirect("tela_editor", pk=tela.pk)
    return _formulario(request, form, "Nova tela dividida em quadros", _painel(projeto, "telas"), projeto=projeto)


def tela_config(request, pk):
    tela = get_object_or_404(Tela, pk=pk)
    projeto = tela.projeto
    nome_antigo = tela.nome
    form = (QuadroForm if tela.quadros else TelaForm)(request.POST or None, instance=tela, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        tela = form.save()
        servicos.renomear_referencia(projeto, "tela", nome_antigo, tela.nome)
        messages.success(request, "Tela atualizada.")
        return redirect(request.GET.get("voltar") == "editor" and reverse("tela_editor", args=[tela.pk])
                        or _painel(projeto, "telas"))
    return _formulario(request, form, f"Tela {nome_antigo}", _painel(projeto, "telas"), projeto=projeto)


@require_POST
def tela_excluir(request, pk):
    tela = get_object_or_404(Tela, pk=pk)
    projeto = tela.projeto
    tela.delete()
    messages.success(request, "Tela excluida.")
    return redirect(_painel(projeto, "telas"))


@require_POST
def tela_duplicar(request, pk):
    tela = get_object_or_404(Tela, pk=pk)
    projeto = tela.projeto
    nome = f"{tela.nome[:52]} copia"
    n = 2
    while projeto.telas.filter(nome=nome).exists():
        nome = f"{tela.nome[:50]} copia {n}"
        n += 1
    Tela.objects.create(projeto=projeto, nome=nome, largura=tela.largura, altura=tela.altura,
                        fundo=tela.fundo, ordem=projeto.telas.count() + 1, itens=tela.itens,
                        scripts=tela.scripts, fundo_imagem=tela.fundo_imagem, fundo_ajuste=tela.fundo_ajuste,
                        nivel=tela.nivel, classe=tela.classe, quadros=tela.quadros)
    messages.success(request, f"Tela duplicada como '{nome}'.")
    return redirect(_painel(projeto, "telas"))


def tela_exportar(request, pk):
    tela = get_object_or_404(Tela, pk=pk)
    resposta = HttpResponse(servicos.exportar_tela(tela), content_type="application/json")
    nome = (servicos.re.sub(r"[^A-Za-z0-9_-]+", "_", tela.nome).strip("_") or "tela") + servicos.EXTENSAO_TELA
    resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
    return resposta


@require_POST
def telas_importar(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    arquivos = request.FILES.getlist("arquivos")
    if not arquivos:
        messages.error(request, f"Escolha um ou mais arquivos de tela ({servicos.EXTENSAO_TELA}).")
    for arquivo in arquivos:
        try:
            tela, avisos = servicos.importar_tela(projeto, arquivo.read())
        except servicos.ErroProjeto as exc:
            messages.error(request, f"{arquivo.name}: {exc}")
            continue
        messages.success(request, f"Tela '{tela.nome}' importada ({len(tela.itens)} itens).")
        for aviso in avisos:
            messages.warning(request, aviso)
    projeto.save(update_fields=["atualizado_em"])
    return redirect(_painel(projeto, "telas"))


def _quadro_editor(request, tela):
    projeto = tela.projeto
    comuns = projeto.telas.filter(quadros__isnull=True, classe="")
    return render(request, "editor/quadro_editor.html", {
        "projeto": projeto, "tela": tela,
        "base_imagens": reverse("imagem_arquivo", args=[projeto.pk, "x"])[:-1],
        "dados": {
            "tela": {"nome": tela.nome, "fundo": tela.fundo, "scripts": tela.scripts or {}, "quadros": tela.quadros},
            # desenho de cada tela, para a miniatura dentro do quadro
            "telas": visao_cliente([{"nome": t.nome, "largura": t.largura, "altura": t.altura, "fundo": t.fundo,
                                     "fundo_imagem": t.fundo_imagem, "fundo_ajuste": t.fundo_ajuste, "itens": t.itens}
                                    for t in comuns]),
            "url_telas": {t.nome: reverse("tela_editor", args=[t.pk]) for t in comuns},
            "todas_telas": list(projeto.telas.values_list("nome", flat=True)),
            "tags": [{"nome": t.nome, "tipo": t.tipo, "descricao": t.descricao} for t in projeto.tags.all()],
            "eventos": {"tela": list(EVENTOS_TELA), "parametros": PARAMETROS},
            "classes": [c.como_dict() for c in projeto.classes.all()],
            "max_quadros": quadros.MAX_QUADROS,
            "url_salvar": reverse("tela_salvar", args=[tela.pk]),
        },
    })


def tela_editor(request, pk):
    tela = get_object_or_404(Tela, pk=pk)
    if tela.quadros:
        return _quadro_editor(request, tela)
    projeto = tela.projeto
    return render(request, "editor/tela_editor.html", {
        "projeto": projeto,
        "base_imagens": reverse("imagem_arquivo", args=[projeto.pk, "x"])[:-1],
        "tela": tela,
        "dados": {
            "tela": {"nome": tela.nome, "largura": tela.largura, "altura": tela.altura,
                     "fundo": tela.fundo, "itens": tela.itens, "scripts": tela.scripts or {},
                     "fundo_imagem": tela.fundo_imagem, "fundo_ajuste": tela.fundo_ajuste},
            "eventos": {"tela": list(EVENTOS_TELA), "item": list(EVENTOS_ITEM),
                        "entrada": list(EVENTOS_ENTRADA), "parametros": PARAMETROS},
            "tags": [{"nome": t.nome, "tipo": t.tipo, "descricao": t.descricao} for t in projeto.tags.all()],
            "telas": [t.nome for t in projeto.telas.all()],
            "quadros": sorted({f["nome"] for t in projeto.telas.all() for f in quadros.folhas(t.quadros)}),
            "imagens": list(projeto.imagens.values_list("nome", flat=True)),
            "url_salvar": reverse("tela_salvar", args=[tela.pk]),
            "classes": [c.como_dict() for c in projeto.classes.all()],
            "url_classes": {c.nome: reverse("classe_editor", args=[c.pk]) for c in projeto.classes.all()},
            "janela_classe": tela.classe,
        },
    })


@require_POST
def tela_salvar(request, pk):
    tela = get_object_or_404(Tela, pk=pk)
    try:
        pedido = json.loads(request.body.decode("utf-8"))
        if tela.quadros:
            tela.quadros = servicos.limpar_quadros(pedido.get("quadros") or {})
        else:
            tela.itens = servicos.limpar_itens(pedido.get("itens"))
        tela.scripts = servicos.limpar_scripts(pedido.get("scripts"), EVENTOS_TELA, "Tela: ")
    except (ValueError, AttributeError, servicos.ErroProjeto) as exc:
        return JsonResponse({"ok": False, "erro": str(exc)}, status=400)
    tela.save(update_fields=["itens", "scripts", "quadros"])
    tela.projeto.save(update_fields=["atualizado_em"])
    # devolve os nomes definitivos (itens novos ganham nome no servidor)
    return JsonResponse({"ok": True, "itens": len(tela.itens), "nomes": [i["nome"] for i in tela.itens]})


# ---------------------------------------------------------------------- ajuda
def ajuda(request):
    from nucleo.scripts import EVENTOS_PROJETO, EVENTOS_TAG
    eventos = [
        ("Itens (todos)", EVENTOS_ITEM), ("Entrada", ("Validate",)), ("Telas", EVENTOS_TELA),
        ("Tags", EVENTOS_TAG), ("Projeto", EVENTOS_PROJETO),
    ]
    return render(request, "editor/ajuda.html", {"eventos": eventos, "parametros": PARAMETROS})


# ------------------------------------------------------- classes de objetos
def classe_nova(request, projeto_pk):
    projeto = get_object_or_404(Projeto, pk=projeto_pk)
    form = ClasseForm(request.POST or None, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        classe = form.save()
        return redirect("classe_editor", pk=classe.pk)
    return _formulario(request, form, "Nova classe de objeto", _painel(projeto, "classes"), projeto=projeto)


def classe_config(request, pk):
    classe = get_object_or_404(Classe, pk=pk)
    projeto = classe.projeto
    nome_antigo = classe.nome
    form = ClasseForm(request.POST or None, instance=classe, projeto=projeto)
    if request.method == "POST" and form.is_valid():
        classe = form.save()
        servicos.renomear_referencia(projeto, "classe", nome_antigo, classe.nome)
        messages.success(request, "Classe atualizada.")
        return redirect(request.GET.get("voltar") == "editor" and reverse("classe_editor", args=[classe.pk])
                        or _painel(projeto, "classes"))
    return _formulario(request, form, f"Classe {nome_antigo}", _painel(projeto, "classes"), projeto=projeto)


def classe_editor(request, pk):
    classe = get_object_or_404(Classe, pk=pk)
    projeto = classe.projeto
    return render(request, "editor/tela_editor.html", {
        "projeto": projeto,
        "classe": classe,
        "base_imagens": reverse("imagem_arquivo", args=[projeto.pk, "x"])[:-1],
        "tela": classe,
        "dados": {
            "modo": "classe",
            "tela": {"nome": classe.nome, "largura": classe.largura, "altura": classe.altura, "fundo": "",
                     "itens": classe.itens, "scripts": {}},
            "propriedades": classe.propriedades or [],
            "instancias": servicos.instancias_da_classe(projeto, classe.nome),
            "eventos": {"tela": [], "item": [], "entrada": [], "parametros": {}},
            "tags": [],
            "telas": [t.nome for t in projeto.telas.all()],
            "imagens": list(projeto.imagens.values_list("nome", flat=True)),
            "url_salvar": reverse("classe_salvar", args=[classe.pk]),
            "classes": [],
        },
    })


@require_POST
def classe_salvar(request, pk):
    classe = get_object_or_404(Classe, pk=pk)
    try:
        pedido = json.loads(request.body.decode("utf-8"))
        propriedades = servicos.limpar_propriedades(pedido.get("propriedades") or [])
        itens = servicos.limpar_pecas(pedido.get("itens") or [], propriedades)
    except (ValueError, AttributeError, servicos.ErroProjeto) as exc:
        return JsonResponse({"ok": False, "erro": str(exc)}, status=400)
    classe.propriedades = propriedades
    classe.itens = itens
    classe.save(update_fields=["propriedades", "itens"])
    classe.projeto.save(update_fields=["atualizado_em"])
    return JsonResponse({"ok": True, "nomes": [i["nome"] for i in itens], "propriedades": propriedades})


@require_POST
def classe_excluir(request, pk):
    classe = get_object_or_404(Classe, pk=pk)
    projeto = classe.projeto
    classe.delete()
    messages.success(request, f"Classe '{classe.nome}' excluida.")
    return redirect(_painel(projeto, "classes"))


@require_POST
def classe_duplicar(request, pk):
    classe = get_object_or_404(Classe, pk=pk)
    projeto = classe.projeto
    nome, n = f"{classe.nome[:34]}_copia", 2
    while projeto.classes.filter(nome=nome).exists():
        nome, n = f"{classe.nome[:32]}_copia{n}", n + 1
    Classe.objects.create(projeto=projeto, nome=nome, descricao=classe.descricao, largura=classe.largura,
                          altura=classe.altura, propriedades=classe.propriedades, itens=classe.itens)
    messages.success(request, f"Classe duplicada como '{nome}'.")
    return redirect(_painel(projeto, "classes"))


# ------------------------------------------------- execucao dentro do editor
def executar(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    servicos.iniciar_motor(projeto)
    return render(request, "editor/executar.html", {
        "projeto": projeto, "api": reverse("executar", args=[projeto.pk]) + "api",
        "base_imagens": reverse("imagem_arquivo", args=[projeto.pk, "x"])[:-1]})


def executar_projeto(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    resposta = JsonResponse(servicos.obter_motor(projeto).projeto_cliente(_token(request)))
    resposta["Cache-Control"] = "no-store"
    return resposta


def executar_estado(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    resposta = JsonResponse(servicos.obter_motor(projeto).estado(_token(request)))
    resposta["Cache-Control"] = "no-store"
    return resposta


def executar_historico(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    tags = [t for t in request.GET.get("tags", "").split(",") if t]
    try:
        segundos = float(request.GET.get("segundos", "60"))
    except ValueError:
        segundos = 60
    resposta = JsonResponse(servicos.obter_motor(projeto).historico_tags(tags, segundos, _token(request)))
    resposta["Cache-Control"] = "no-store"
    return resposta


@require_POST
def executar_escrever(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    try:
        pedido = json.loads(request.body.decode("utf-8"))
        servicos.obter_motor(projeto).escrever_cliente(pedido, _token(request))
        return JsonResponse({"ok": True})
    except AcessoNegado as exc:
        return JsonResponse({"ok": False, "erro": str(exc), "negado": True}, status=403)
    except Exception as exc:
        return JsonResponse({"ok": False, "erro": str(exc)}, status=400)


@require_POST
def executar_evento(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    try:
        pedido = json.loads(request.body.decode("utf-8"))
        return JsonResponse(dict(servicos.obter_motor(projeto).evento(pedido, _token(request)), ok=True))
    except Exception as exc:
        return JsonResponse({"ok": False, "erro": str(exc)}, status=400)


def _token(request):
    return request.headers.get("X-Sessao-Usuario")


@require_POST
def executar_entrar(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    try:
        pedido = json.loads(request.body.decode("utf-8"))
        return JsonResponse(dict(servicos.obter_motor(projeto).entrar(pedido), ok=True))
    except AcessoNegado as exc:
        return JsonResponse({"ok": False, "erro": str(exc), "negado": True}, status=403)
    except Exception as exc:
        return JsonResponse({"ok": False, "erro": str(exc)}, status=400)


@require_POST
def executar_sair(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    servicos.obter_motor(projeto).sair(_token(request))
    return JsonResponse({"ok": True})


def executar_parar(request, pk):
    servicos.parar_motor(pk)
    return redirect("projeto", pk=pk)


# ----------------------------------------------------------------- exportar
def exportar_zip(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    conteudo, nome = servicos.gerar_zip(projeto)
    resposta = HttpResponse(conteudo, content_type="application/zip")
    resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
    return resposta


def exportar_base(request, pk):
    projeto = get_object_or_404(Projeto, pk=pk)
    resposta = HttpResponse(servicos.exportar_base(projeto), content_type="application/json")
    nome = servicos.nome_arquivo(projeto) + servicos.EXTENSAO_BASE
    resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
    return resposta
