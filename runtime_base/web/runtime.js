/* Execucao do supervisorio: carrega o projeto, desenha a tela atual,
 * atualiza os itens com os valores das tags e dispara os eventos de script. */
(function () {
  'use strict';

  var API = window.API_BASE || 'api';
  var CICLO_MS = 500;
  var projeto = null;
  var originais = {};      // nome da tela -> JSON original (scripts podem alterar a copia em uso)
  var telaAtual = null;    // tela aberta (a tela comum ou a tela dividida em quadros)
  var contador = 0;        // cada abertura de tela ganha um numero: zera as alteracoes feitas por script
  /* painel = lugar onde uma tela esta aberta: {nome, tela, visita, itens: [{item, caixa, el, ctx}], area, palco, ajuste}.
   * Tela comum: um painel sem nome, na area toda. Tela dividida: um painel por quadro. */
  var paineis = [];
  var divisao = null;      // tela dividida em quadros aberta: {tela, visita, itens: [], raiz}
  var ultimoEstado = null;
  var ultimoErroScript = null;
  var palco = document.getElementById('palco');
  var area = document.getElementById('area');
  var abas = document.getElementById('abas');
  var conexoes = document.getElementById('conexoes');
  var aviso = document.getElementById('aviso');

  var sessao = sessionStorage.getItem('sv-sessao');
  if (!sessao) {
    sessao = Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
    sessionStorage.setItem('sv-sessao', sessao);
  }

  // ------------------------------------------------------------- usuarios e niveis de acesso
  var ANONIMO = { usuario: '', nome: '', nivel: 0 };
  var token = sessionStorage.getItem('sv-token') || '';
  var usuarioAtual = ANONIMO;
  var acesso = { usuarios: false, exigir_login: false };

  function cabecalhos(semCorpo) {
    var h = semCorpo ? {} : { 'Content-Type': 'application/json' };
    if (window.CSRF && !semCorpo) h['X-CSRFToken'] = window.CSRF;
    if (token) h['X-Sessao-Usuario'] = token;
    return h;
  }
  function obter(url) { return fetch(url, { cache: 'no-store', headers: cabecalhos(true) }); }

  function nivelDe(obj) { return Math.max(0, Math.min(9, parseInt(obj && obj.nivel, 10) || 0)); }
  function permitido(n) { return !acesso.usuarios || usuarioAtual.nivel >= n; }

  function escrever(tag, valor) {
    fetch(API + '/escrever', { method: 'POST', headers: cabecalhos(), body: JSON.stringify({ tag: tag, valor: valor }) })
      .then(function (r) { return r.json(); })
      .then(function (r) {
        if (r.negado) { mostrarAviso(r.erro); pedirLogin(r.erro); }
        else if (!r.ok) mostrarAviso('Falha ao escrever em ' + tag + ': ' + r.erro);
      })
      .catch(function () { mostrarAviso('Sem comunicacao com o servidor.'); });
  }

  var caixaLogin = null, aoEntrar = null;
  function pedirLogin(motivo, depois) {
    if (!acesso.usuarios) return;
    aoEntrar = depois || null;
    if (!caixaLogin) {
      caixaLogin = document.createElement('div');
      caixaLogin.className = 'rt-login';
      caixaLogin.innerHTML =
        '<form class="rt-login-caixa" autocomplete="off">' +
        '<div class="rt-login-cabeca"><span class="rt-login-icone" aria-hidden="true"></span><div><b>Entrar</b><small class="rt-login-projeto"></small></div></div>' +
        '<p class="rt-login-motivo"></p>' +
        '<label>Usuário<input name="usuario" autocapitalize="off" spellcheck="false" required></label>' +
        '<label>Senha<input name="senha" type="password" required></label>' +
        '<p class="rt-login-erro" role="alert"></p>' +
        '<div class="rt-login-botoes"><button type="button" class="rt-login-cancelar">Cancelar</button><button type="submit" class="rt-login-entrar">Entrar</button></div>' +
        '</form>';
      document.body.appendChild(caixaLogin);
      var form = caixaLogin.querySelector('form');
      caixaLogin.querySelector('.rt-login-cancelar').addEventListener('click', fecharLogin);
      caixaLogin.addEventListener('keydown', function (ev) { if (ev.key === 'Escape' && !loginObrigatorio()) fecharLogin(); });
      form.addEventListener('submit', function (ev) {
        ev.preventDefault();
        var botao = form.querySelector('.rt-login-entrar'), erro = form.querySelector('.rt-login-erro');
        botao.disabled = true; erro.textContent = '';
        fetch(API + '/entrar', { method: 'POST', headers: cabecalhos(),
          body: JSON.stringify({ usuario: form.usuario.value, senha: form.senha.value }) })
          .then(function (r) { return r.json(); })
          .then(function (r) {
            botao.disabled = false;
            if (!r.ok) { erro.textContent = r.erro || 'Não foi possível entrar.'; form.senha.select(); return; }
            token = r.token;
            sessionStorage.setItem('sv-token', token);
            mudarUsuario(r.usuario);
            var depois = aoEntrar;
            fecharLogin();
            if (!projeto || projeto.bloqueado) carregarProjeto();
            else if (depois) depois();
          })
          .catch(function () { botao.disabled = false; erro.textContent = 'Sem comunicação com o servidor.'; });
      });
    }
    caixaLogin.querySelector('.rt-login-projeto').textContent = projeto ? projeto.nome : '';
    caixaLogin.querySelector('.rt-login-motivo').textContent = motivo || '';
    caixaLogin.querySelector('.rt-login-erro').textContent = '';
    caixaLogin.querySelector('.rt-login-cancelar').hidden = loginObrigatorio();
    var f = caixaLogin.querySelector('form');
    f.senha.value = '';
    caixaLogin.hidden = false;
    (f.usuario.value ? f.senha : f.usuario).focus();
  }
  function loginObrigatorio() { return acesso.exigir_login && !usuarioAtual.usuario; }
  function fecharLogin() { if (caixaLogin) caixaLogin.hidden = true; aoEntrar = null; }

  function sair() {
    fetch(API + '/sair', { method: 'POST', headers: cabecalhos(), body: '{}' }).catch(function () {});
    token = '';
    sessionStorage.removeItem('sv-token');
    mudarUsuario(ANONIMO);
    if (acesso.exigir_login) { location.reload(); return; }
    if (telaAtual && !permitido(nivelDe(telaAtual))) abrirTela(primeiraTelaPermitida());
  }

  function mudarUsuario(u) {
    usuarioAtual = u && u.usuario ? u : ANONIMO;
    desenharUsuario();
    atualizarBloqueios();
    revisarQuadros();
  }

  var botaoUsuario = null, menuUsuario = null;
  function desenharUsuario() {
    if (!acesso.usuarios) { if (botaoUsuario) botaoUsuario.hidden = true; return; }
    if (!botaoUsuario) {
      botaoUsuario = document.createElement('button');
      botaoUsuario.type = 'button';
      botaoUsuario.className = 'rt-usuario';
      var relogio = document.getElementById('relogio');
      relogio.parentNode.insertBefore(botaoUsuario, relogio);
      botaoUsuario.addEventListener('click', function (ev) {
        ev.stopPropagation();
        if (!usuarioAtual.usuario) { pedirLogin(''); return; }
        menuUsuario.hidden = !menuUsuario.hidden;
      });
      menuUsuario = document.createElement('div');
      menuUsuario.className = 'rt-usuario-menu';
      menuUsuario.hidden = true;
      menuUsuario.innerHTML = '<div class="rt-usuario-info"></div><button type="button" data-a="trocar">Trocar de usuário</button><button type="button" data-a="sair">Sair</button>';
      menuUsuario.addEventListener('click', function (ev) {
        var a = ev.target.getAttribute('data-a');
        if (!a) return;
        menuUsuario.hidden = true;
        if (a === 'sair') sair(); else pedirLogin('Entre com outro usuário.');
      });
      document.body.appendChild(menuUsuario);
      document.addEventListener('click', function () { menuUsuario.hidden = true; });
    }
    botaoUsuario.hidden = false;
    botaoUsuario.classList.toggle('logado', !!usuarioAtual.usuario);
    botaoUsuario.textContent = usuarioAtual.usuario ? usuarioAtual.usuario + ' · nível ' + usuarioAtual.nivel : 'Entrar';
    botaoUsuario.title = usuarioAtual.usuario ? (usuarioAtual.nome || usuarioAtual.usuario) : 'Entrar com usuário e senha';
    menuUsuario.querySelector('.rt-usuario-info').textContent = (usuarioAtual.nome || usuarioAtual.usuario) + ' — nível ' + usuarioAtual.nivel;
  }

  /* cadeado sobre o comando quando o usuario nao tem o nivel */
  function aplicarBloqueio(par, nivelTela) {
    var n = Math.max(nivelDe(par.item), nivelTela || 0);
    var ok = permitido(n);
    if (ok && par.cadeado) { par.cadeado.remove(); par.cadeado = null; }
    if (!ok && !par.cadeado) {
      var c = document.createElement('div');
      c.className = 'rt-cadeado';
      c.title = 'Exige nível ' + n;
      c.addEventListener('click', function (ev) {
        ev.stopPropagation();
        pedirLogin('Este comando exige nível ' + n + '.');
      });
      par.caixa.appendChild(c);
      par.cadeado = c;
    }
  }
  var COMANDOS = { botao: 1, entrada: 1, navegacao: 1, objeto: 1 };
  function atualizarBloqueios() {
    paineis.forEach(function (p) {
      p.itens.forEach(function (par) { if (COMANDOS[par.item.tipo] || nivelDe(par.item)) aplicarBloqueio(par); });
    });
    if (janela) {
      var nj = nivelDe(janela.tela);
      janela.itens.forEach(function (par) { if (COMANDOS[par.item.tipo] || nivelDe(par.item)) aplicarBloqueio(par, nj); });
    }
    Array.prototype.forEach.call(abas.children, function (b) {
      var t = projeto && projeto.telas.filter(function (x) { return x.nome === b.dataset.tela; })[0];
      b.classList.toggle('bloqueada', !!t && !permitido(nivelDe(t)));
    });
  }
  function primeiraTelaPermitida() {
    if (!projeto) return null;
    var lista = projeto.telas.filter(function (t) { return !t.classe && permitido(nivelDe(t)); });
    var inicial = lista.filter(function (t) { return t.nome === projeto.tela_inicial; })[0];
    return (inicial || lista[0] || {}).nome || null;
  }

  // ------------------------------------------------------------- scripts
  function temEvento(lista, evento) { return !!lista && lista.indexOf(evento) >= 0; }

  /* alvo = de onde veio o evento: painel, janela (popup) ou a propria tela dividida */
  function idSessao(alvo) { return sessao + (alvo.popup ? '#janela' : alvo.nome ? '#' + alvo.nome : ''); }
  function disparar(item, evento, args, alvo) {
    var nomeTela = alvo.tela.nome;
    var minhaVisita = alvo.visita;
    return fetch(API + '/evento', {
      method: 'POST', headers: cabecalhos(),
      body: JSON.stringify({ sessao: idSessao(alvo), visita: minhaVisita, tela: nomeTela, item: item ? item.nome : null, evento: evento, args: args || {} })
    }).then(function (r) { return r.json(); }).then(function (r) {
      if (!r.ok) { mostrarAviso('Falha no script: ' + r.erro); return { cancelar: true }; }
      if (r.negado) { mostrarAviso(r.negado); pedirLogin(r.negado); return { cancelar: true }; }
      if (r.erro) mostrarAviso('Erro no script: ' + r.erro);
      if (alvo.visita === minhaVisita) executarComandos(r.comandos || [], alvo);  // so se a tela do script ainda estiver aberta
      return r;
    }).catch(function () { mostrarAviso('Sem comunicacao com o servidor.'); return { cancelar: true }; });
  }
  function executarComandos(comandos, alvo) {
    comandos.forEach(function (c) {
      if (c.mensagem !== undefined) mensagem(c.mensagem);
      else if (c.abrir !== undefined) irPara(c.abrir, c.arg, c.quadro, alvo);
      else if (c.popup !== undefined) abrirJanela(c.popup, c.objeto, alvo.popup ? alvo.origem : alvo);
      else if (c.fechar_janela) fecharJanela();
      else if (c.login) pedirLogin('');
      else if (c.logout) sair();
      else if (c.item !== undefined) alterarItem(c.item, c.prop, c.valor, alvo);
    });
  }
  function alterarItem(nome, prop, valor, alvo) {
    alvo.itens.forEach(function (par) {
      if (par.item.nome !== nome) return;
      par.item[prop] = valor;
      if (prop === 'visivel' || prop === 'habilitado') { aplicarEstadoItem(par); return; }
      posicionar(par.caixa, par.item);
      var novo = Widgets.criar(par.item, par.ctx);
      par.caixa.replaceChild(novo, par.el);
      par.el = novo;
      if (ultimoEstado && Widgets.usaTags(par.item)) Widgets.atualizarComValores(novo, par.item, par.valores ? par.valores(ultimoEstado.valores) : ultimoEstado.valores);
    });
    if (!alvo.popup && janela) atualizarJanela();  // valor fixo de objeto mudou: a janela dele acompanha
  }

  function aplicarEstadoItem(par) {
    par.caixa.style.display = par.item.visivel === false ? 'none' : '';
    var desligado = par.item.habilitado === false;
    par.caixa.style.pointerEvents = desligado ? 'none' : '';
    par.caixa.style.opacity = desligado ? '0.45' : '';
  }

  var caixaMensagem = null;
  function mensagem(texto) {
    if (!caixaMensagem) {
      caixaMensagem = document.createElement('div');
      caixaMensagem.className = 'rt-msg';
      caixaMensagem.innerHTML = '<div class="rt-msg-caixa"><div class="rt-msg-texto"></div><button type="button">OK</button></div>';
      caixaMensagem.querySelector('button').addEventListener('click', function () {
        var fila = caixaMensagem._fila;
        fila.shift();
        if (fila.length) caixaMensagem.querySelector('.rt-msg-texto').textContent = fila[0];
        else caixaMensagem.hidden = true;
      });
      caixaMensagem._fila = [];
      document.body.appendChild(caixaMensagem);
    }
    caixaMensagem._fila.push(String(texto));
    caixaMensagem.querySelector('.rt-msg-texto').textContent = caixaMensagem._fila[0];
    caixaMensagem.hidden = false;
    caixaMensagem.querySelector('button').focus();
  }

  function argsMouse(ev, alvo) {
    var r = alvo.palco.getBoundingClientRect();
    var escalaX = r.width / alvo.tela.largura || 1, escalaY = r.height / alvo.tela.altura || 1;
    return {
      Button: ev.button === 2 ? 2 : ev.button === 1 ? 4 : 1,
      ShiftState: (ev.shiftKey ? 4 : 0) + (ev.ctrlKey ? 8 : 0),
      MouseX: Math.round((ev.clientX - r.left) / escalaX),
      MouseY: Math.round((ev.clientY - r.top) / escalaY)
    };
  }

  function ligarEventos(par, alvo) {
    var item = par.item, caixa = par.caixa;
    if (temEvento(item.eventos, 'Click')) caixa.addEventListener('click', function () { disparar(item, 'Click', null, alvo); });
    if (temEvento(item.eventos, 'DblClick')) caixa.addEventListener('dblclick', function () { disparar(item, 'DblClick', null, alvo); });
    if (temEvento(item.eventos, 'MouseDown')) caixa.addEventListener('mousedown', function (ev) { disparar(item, 'MouseDown', argsMouse(ev, alvo), alvo); });
    if (temEvento(item.eventos, 'MouseUp')) caixa.addEventListener('mouseup', function (ev) { disparar(item, 'MouseUp', argsMouse(ev, alvo), alvo); });
    if (item.eventos && item.eventos.length) caixa.style.cursor = 'pointer';
    // objeto de classe com janela: clique abre a janela de comandos dele
    var cls = item.tipo === 'objeto' && !alvo.popup && Widgets.classes[item.classe];
    if (cls && cls.janela) {
      caixa.style.cursor = 'pointer';
      caixa.title = 'Abrir ' + cls.janela;
      caixa.addEventListener('click', function () { if (item.habilitado !== false) abrirJanela(cls.janela, item.nome, alvo); });
    }
  }

  // ------------------------------------------------------------- janelas (popup)
  var janela = null;   // {popup, tela, visita, itens, palco, objeto, origem (painel do objeto), fundo}
  var CAMPOS_TAG = ['tag', 'tag2', 'tag3', 'tag4'];
  function camposTag(item) {
    return item.tipo === 'objeto' ? Object.keys(item).filter(function (k) { return k.indexOf('tag_') === 0; }) : CAMPOS_TAG;
  }
  function parObjeto(nome, painel) {
    var itens = painel ? painel.itens : [];
    for (var i = 0; i < itens.length; i++) if (itens[i].item.nome === nome && itens[i].item.tipo === 'objeto') return itens[i];
    return null;
  }
  /* valores vistos pela janela: as tags + '@prop' (propriedades do objeto que nao estao ligadas a tags) */
  function valoresJanela(valores) {
    if (!janela) return valores;
    var v = Object.assign({}, valores || {});
    var obj = janela.objeto && parObjeto(janela.objeto, janela.origem);
    var cls = obj && Widgets.classes[obj.item.classe];
    (janela.props || []).forEach(function (p) {
      if (!obj || !cls) { v['@' + p] = { v: null, q: 'erro' }; return; }
      var def = cls.propriedades.filter(function (x) { return x.nome === p; })[0];
      var fixo = obj.item['val_' + p];
      v['@' + p] = { v: fixo === undefined || fixo === '' ? (def ? def.padrao : null) : fixo, q: 'ok' };
    });
    return v;
  }
  function escreverJanela(tag, valor) {
    if (String(tag).charAt(0) !== '@') { escrever(tag, valor); return; }
    if (!janela || !janela.objeto) return;
    alterarItem(janela.objeto, 'val_' + tag.slice(1), valor, janela.origem);   // valor fixo do objeto (nesta tela)
  }
  var ctxJanela = {};   // herda de ctx (ligado depois que ctx existe)
  ctxJanela.escrever = escreverJanela;
  ctxJanela.entrada = function (item, valor) {
    if (!temEvento(item.eventos, 'Validate')) { if (item.tag) escreverJanela(item.tag, valor); return; }
    disparar(item, 'Validate', { NewValue: valor }, janela).then(function (r) {
      if (r && !r.cancelar && item.tag) escreverJanela(item.tag, valor);
    });
  };
  ctxJanela.navegar = function (nome, modo, quadro) {
    var origem = janela && janela.origem;
    if (modo === 'fechar') fecharJanela();
    else if (modo === 'janela') abrirJanela(nome, janela ? janela.objeto : null, origem);
    else { fecharJanela(); irPara(nome, undefined, quadro, origem); }
  };
  function fecharJanela() {
    if (!janela) return;
    janela.visita = -1;
    janela.fundo.remove();
    janela = null;
    document.removeEventListener('keydown', escJanela);
  }
  function escJanela(ev) { if (ev.key === 'Escape') fecharJanela(); }
  function abrirJanela(nome, nomeObjeto, origem) {
    if (!originais[nome]) { mostrarAviso('Janela nao encontrada: ' + nome); return; }
    if (dadosTela(nome).quadros) { abrirTela(nome); return; }   // divisao em quadros so abre na janela inteira
    var tela = JSON.parse(originais[nome]);
    var obj = nomeObjeto ? parObjeto(nomeObjeto, origem) : null;
    var exigido = Math.max(nivelDe(tela), obj ? nivelDe(obj.item) : 0);
    if (!permitido(exigido)) {
      pedirLogin('A janela ' + nome + ' exige nível ' + exigido + '.', function () { abrirJanela(nome, nomeObjeto, origem); });
      return;
    }
    fecharJanela();
    var props = {};
    // '@prop' -> tag ligada a propriedade do objeto (ou continua '@prop' = valor fixo)
    tela.itens.forEach(function (item) {
      camposTag(item).forEach(function (c) {
        var v = item[c];
        if (typeof v !== 'string' || v.charAt(0) !== '@') return;
        var prop = v.slice(1), tag = obj && obj.item['tag_' + prop];
        if (tag) item[c] = tag; else props[prop] = 1;
      });
    });
    var fundo = document.createElement('div');
    fundo.className = 'rt-janela';
    var caixa = document.createElement('div');
    caixa.className = 'rt-janela-caixa';
    var barra = document.createElement('div');
    barra.className = 'rt-janela-barra';
    var titulo = document.createElement('span');
    titulo.textContent = obj ? obj.item.nome + ' · ' + obj.item.classe : tela.nome;
    var fechar = document.createElement('button');
    fechar.type = 'button';
    fechar.title = 'Fechar (Esc)';
    fechar.textContent = '✕';
    fechar.addEventListener('click', fecharJanela);
    barra.appendChild(titulo);
    barra.appendChild(fechar);
    var moldura = document.createElement('div');
    moldura.className = 'rt-janela-moldura';
    var palcoJ = document.createElement('div');
    palcoJ.className = 'rt-janela-palco';
    palcoJ.style.width = tela.largura + 'px';
    palcoJ.style.height = tela.altura + 'px';
    Widgets.fundoTela(palcoJ, tela);
    var escala = Math.min(1, (window.innerWidth * 0.92) / tela.largura, (window.innerHeight * 0.85 - 40) / tela.altura);
    palcoJ.style.transform = 'scale(' + escala + ')';
    moldura.style.width = tela.largura * escala + 'px';
    moldura.style.height = tela.altura * escala + 'px';
    moldura.appendChild(palcoJ);
    caixa.appendChild(barra);
    caixa.appendChild(moldura);
    fundo.appendChild(caixa);
    fundo.addEventListener('mousedown', function (ev) { if (ev.target === fundo) fecharJanela(); });
    janela = { popup: true, tela: tela, visita: ++contador, itens: [], palco: palcoJ, origem: origem || null, objeto: obj ? obj.item.nome : null, props: Object.keys(props), fundo: fundo };
    tela.itens.forEach(function (item) {
      if (!Widgets.normalizar(item)) return;
      var c = document.createElement('div');
      posicionar(c, item);
      var e = Widgets.criar(item, ctxJanela);
      c.appendChild(e);
      palcoJ.appendChild(c);
      var par = { item: item, caixa: c, el: e, ctx: ctxJanela, valores: valoresJanela };
      aplicarEstadoItem(par);
      ligarEventos(par, janela);
      janela.itens.push(par);
    });
    document.body.appendChild(fundo);
    document.addEventListener('keydown', escJanela);
    atualizarBloqueios();
    atualizarJanela();
    if (temEvento(tela.eventos, 'OnPreShow') || temEvento(tela.eventos, 'OnShow')) disparar(null, '_abrir', { Arg: janela.objeto }, janela);
  }
  function atualizarJanela() {
    if (!janela) return;
    var valores = valoresJanela(ultimoEstado ? ultimoEstado.valores : {});
    janela.itens.forEach(function (par) {
      if (Widgets.usaTags(par.item)) Widgets.atualizarComValores(par.el, par.item, valores);
    });
  }

  var pedidosHistorico = {};
  var ctx = {
    escrever: escrever,
    /* historico gravado no banco (se o projeto tiver): resolve true quando trouxe dados novos */
    historico: function (tags, segundos) {
      var inicio = Date.now() - segundos * 1000;
      var faltam = Widgets.precisaHistorico(tags, inicio);
      if (!faltam.length) return Promise.resolve(false);
      var chave = faltam.join(',') + '|' + segundos;
      if (pedidosHistorico[chave]) return pedidosHistorico[chave];
      var pedido = obter(API + '/historico?tags=' + encodeURIComponent(faltam.join(',')) + '&segundos=' + Math.round(segundos))
        .then(function (r) { return r.json(); })
        .then(function (r) {
          // sem banco de historico no projeto: marca como carregado para nao perguntar de novo;
          // banco fora do ar: tenta de novo na proxima abertura da tela
          if (r.ok || r.erro === 'sem banco de historico') Widgets.mesclarHistorico(r.ok ? r.tags : {}, inicio, faltam);
          return !!(r.ok && Object.keys(r.tags).length);
        })
        .catch(function () { return false; })
        .then(function (mudou) { delete pedidosHistorico[chave]; return mudou; });
      pedidosHistorico[chave] = pedido;
      return pedido;
    }
  };
  /* contexto dos itens de um painel: navegacao e entrada dependem de onde o item esta */
  function contextoDe(painel) {
    var c = Object.create(ctx);
    c.navegar = function (nome, modo, quadro) {
      if (modo === 'fechar') fecharJanela();
      else if (modo === 'janela') abrirJanela(nome, null, painel);
      else { fecharJanela(); irPara(nome, undefined, quadro, painel); }
    };
    c.entrada = function (item, valor) {
      if (!temEvento(item.eventos, 'Validate')) { if (item.tag) escrever(item.tag, valor); return; }
      disparar(item, 'Validate', { NewValue: valor }, painel).then(function (r) {
        if (r && !r.cancelar && item.tag) escrever(item.tag, valor);
      });
    };
    return c;
  }

  Object.setPrototypeOf(ctxJanela, ctx);

  // ------------------------------------------------------------- telas
  var temporizadorAviso = null;
  function mostrarAviso(texto, fixo) {
    aviso.textContent = texto;
    aviso.hidden = !texto;
    clearTimeout(temporizadorAviso);
    if (texto && !fixo) temporizadorAviso = setTimeout(function () { aviso.hidden = true; }, 6000);
  }

  function ajustarEscala() { paineis.forEach(ajustarPainel); }
  function ajustarPainel(p) {
    if (!p.tela) return;
    var g = Widgets.encaixar(p.tela.largura, p.tela.altura, p.area.clientWidth, p.area.clientHeight, p.ajuste);
    p.palco.style.transform = 'scale(' + g.sx + ',' + g.sy + ')';
    p.palco.style.left = g.x + 'px';
    p.palco.style.top = g.y + 'px';
  }

  function posicionar(caixa, item) {
    caixa.style.cssText = 'position:absolute;left:' + item.x + 'px;top:' + item.y + 'px;width:' + item.w + 'px;height:' + item.h + 'px;';
  }

  function abrirTela(nome, arg) {
    if (!originais[nome]) nome = projeto.tela_inicial && originais[projeto.tela_inicial] ? projeto.tela_inicial : (projeto.telas.filter(function (t) { return !t.classe; })[0] || projeto.telas[0] || {}).nome;
    if (!nome) { palco.innerHTML = ''; mostrarAviso('O projeto nao possui telas.', true); return; }
    var alvoTela = projeto.telas.filter(function (t) { return t.nome === nome; })[0];
    if (alvoTela && !permitido(nivelDe(alvoTela))) {
      var pedidoNome = nome, pedidoArg = arg;
      var motivo = 'A tela ' + nome + ' exige nível ' + nivelDe(alvoTela) + '.';
      if (!telaAtual) {   // primeira abertura: mostra uma tela permitida por baixo
        var outra = primeiraTelaPermitida();
        if (outra) abrirTela(outra);
      }
      pedirLogin(motivo, function () { abrirTela(pedidoNome, pedidoArg); });
      return;
    }
    fecharJanela();
    fecharPaineis();
    var tela = dadosTela(nome);
    telaAtual = tela;
    Array.prototype.forEach.call(abas.children, function (b) {
      b.classList.toggle('ativa', b.dataset.tela === tela.nome);
    });
    abas.style.visibility = tela.quadros && tela.quadros.esconder_abas ? 'hidden' : '';
    document.title = tela.nome + ' - ' + projeto.nome;
    if (location.hash !== '#' + encodeURIComponent(tela.nome)) history.replaceState(null, '', '#' + encodeURIComponent(tela.nome));
    if (tela.quadros) { abrirDivisao(tela, arg); return; }
    palco.hidden = false;
    var p = novoPainel('', area, palco, 'ajustar');
    mostrarNoPainel(p, tela, arg);
  }

  /* copia da tela: alteracoes de script valem so ate sair dela */
  function dadosTela(nome) { return JSON.parse(originais[nome]); }

  function novoPainel(nome, areaDele, palcoDele, ajuste) {
    var p = { nome: nome, area: areaDele, palco: palcoDele, ajuste: ajuste, tela: null, visita: -1, itens: [], pendente: null };
    p.ctx = contextoDe(p);
    paineis.push(p);
    return p;
  }
  /* sai da tela do painel: avisa o script (OnHide) e ignora respostas atrasadas dela */
  function esvaziar(p) {
    if (p.tela && temEvento(p.tela.eventos, 'OnHide')) disparar(null, 'OnHide', null, p);
    if (janela && janela.origem === p) fecharJanela();
    p.visita = -1;
    p.tela = null;
    p.itens = [];
    p.palco.innerHTML = '';
  }
  function fecharPaineis() {
    paineis.forEach(esvaziar);
    paineis = [];
    if (divisao) {
      if (temEvento(divisao.tela.eventos, 'OnHide')) disparar(null, 'OnHide', null, divisao);
      divisao.visita = -1;
      divisao.raiz.remove();
      divisao = null;
    }
  }

  function mostrarNoPainel(p, tela, arg) {
    esvaziar(p);
    p.tela = tela;
    p.visita = ++contador;
    p.area.scrollTop = p.area.scrollLeft = 0;
    p.palco.style.width = tela.largura + 'px';
    p.palco.style.height = tela.altura + 'px';
    Widgets.fundoTela(p.palco, tela);
    tela.itens.forEach(function (item) {
      if (!Widgets.normalizar(item)) return;
      var caixa = document.createElement('div');
      posicionar(caixa, item);
      var e = Widgets.criar(item, p.ctx);
      caixa.appendChild(e);
      p.palco.appendChild(caixa);
      var par = { item: item, caixa: caixa, el: e, ctx: p.ctx };
      aplicarEstadoItem(par);
      ligarEventos(par, p);
      p.itens.push(par);
    });
    atualizarBloqueios();
    ajustarPainel(p);
    if (ultimoEstado) atualizarPainel(p, ultimoEstado.valores);
    if (temEvento(tela.eventos, 'OnPreShow') || temEvento(tela.eventos, 'OnShow')) disparar(null, '_abrir', { Arg: arg === undefined ? null : arg }, p);
  }

  // ------------------------------------------------------------- telas divididas em quadros
  function abrirDivisao(tela, arg) {
    palco.hidden = true;
    var q = tela.quadros, abrir = [];
    var raiz = document.createElement('div');
    raiz.className = 'rt-quadros';
    raiz.style.background = tela.fundo;
    divisao = { tela: tela, visita: ++contador, itens: [], raiz: raiz };
    raiz.appendChild(montarNo(q.raiz, q, abrir));
    area.appendChild(raiz);
    abrir.forEach(function (f) { abrirNoQuadro(f.painel, f.tela); });
    if (temEvento(tela.eventos, 'OnPreShow') || temEvento(tela.eventos, 'OnShow')) disparar(null, '_abrir', { Arg: arg === undefined ? null : arg }, divisao);
  }
  function montarNo(no, q, abrir) {
    var e = document.createElement('div');
    if (!no.partes) {
      e.className = 'rt-quadro' + (no.ajuste === 'original' ? ' rola' : '');
      e.dataset.quadro = no.nome;
      var palcoQ = document.createElement('div');
      palcoQ.className = 'rt-quadro-palco';
      e.appendChild(palcoQ);
      abrir.push({ painel: novoPainel(no.nome, e, palcoQ, no.ajuste), tela: no.tela });
      return e;
    }
    e.className = 'rt-divisao ' + no.dir;
    no.partes.forEach(function (parte, i) {
      if (i && q.borda) e.appendChild(divisoria(no, i, q, e));
      var filho = montarNo(parte, q, abrir);
      filho.style.flex = no.tam[i] + ' 1 0px';
      e.appendChild(filho);
    });
    return e;
  }
  function divisoria(no, i, q, pai) {
    var d = document.createElement('div');
    d.className = 'rt-divisoria' + (q.arrastar ? ' movel' : '');
    d.style.flex = '0 0 ' + q.borda + 'px';
    if (!q.arrastar) return d;
    d.addEventListener('pointerdown', function (ev) {
      ev.preventDefault();
      d.setPointerCapture(ev.pointerId);
      var linhas = no.dir === 'linhas', inicio = linhas ? ev.clientY : ev.clientX;
      var total = (linhas ? pai.clientHeight : pai.clientWidth) - q.borda * (no.partes.length - 1);
      var a = no.tam[i - 1], soma = a + no.tam[i];
      function mover(m) {
        var novo = a + ((linhas ? m.clientY : m.clientX) - inicio) * 100 / total;
        novo = Math.max(Math.min(3, soma / 2), Math.min(soma - Math.min(3, soma / 2), novo));
        no.tam[i - 1] = novo; no.tam[i] = soma - novo;
        d.previousSibling.style.flexGrow = novo;
        d.nextSibling.style.flexGrow = soma - novo;
        ajustarEscala();
      }
      function soltar() {
        d.removeEventListener('pointermove', mover);
        d.removeEventListener('pointerup', soltar);
        d.removeEventListener('pointercancel', soltar);
      }
      d.addEventListener('pointermove', mover);
      d.addEventListener('pointerup', soltar);
      d.addEventListener('pointercancel', soltar);
    });
    return d;
  }
  function recado(p, texto, acao) {
    if (p.recado) { p.recado.remove(); p.recado = null; }
    if (!texto) return;
    p.recado = document.createElement('div');
    p.recado.className = 'rt-quadro-recado';
    p.recado.appendChild(document.createElement('span')).textContent = texto;
    if (acao) {
      var b = p.recado.appendChild(document.createElement('button'));
      b.type = 'button'; b.textContent = 'Entrar';
      b.addEventListener('click', acao);
    }
    p.area.appendChild(p.recado);
  }
  /* abre a tela num quadro; sem nivel: o quadro mostra o motivo e abre sozinho depois do login */
  function abrirNoQuadro(p, nome, arg) {
    p.pendente = null;
    recado(p, '');
    p.palco.hidden = false;
    if (!nome || !originais[nome]) {
      esvaziar(p); p.palco.hidden = true;
      recado(p, nome ? 'A tela ' + nome + ' não existe.' : 'Quadro ' + p.nome + ' sem tela.');
      return;
    }
    var tela = dadosTela(nome), n = nivelDe(tela);
    if (tela.quadros) {
      esvaziar(p); p.palco.hidden = true;
      recado(p, nome + ' também é dividida em quadros e não pode abrir dentro de um quadro.');
      return;
    }
    if (!permitido(n)) {
      var motivo = 'A tela ' + nome + ' exige nível ' + n + '.';
      esvaziar(p); p.palco.hidden = true;
      p.pendente = { tela: nome, arg: arg };
      recado(p, motivo, function () { pedirLogin(motivo); });
      return;
    }
    mostrarNoPainel(p, tela, arg);
  }
  /* depois de entrar ou sair: abre os quadros liberados e fecha os que perderam o acesso */
  function revisarQuadros() {
    if (!divisao || !permitido(nivelDe(divisao.tela))) return;
    paineis.forEach(function (p) {
      if (p.pendente) { if (permitido(nivelDe(dadosTela(p.pendente.tela)))) abrirNoQuadro(p, p.pendente.tela, p.pendente.arg); }
      else if (p.tela && !permitido(nivelDe(p.tela))) abrirNoQuadro(p, p.tela.nome);
    });
  }

  /* navegacao e OpenScreen. quadro: '' = onde o comando esta; '_tudo' = a janela inteira; ou o nome de um quadro */
  function irPara(nome, arg, quadro, origem) {
    if (!divisao || quadro === '_tudo' || (originais[nome] && dadosTela(nome).quadros)) { abrirTela(nome, arg); return; }
    if (origem && origem.popup) origem = origem.origem;
    var p = quadro ? paineis.filter(function (x) { return x.nome === quadro; })[0] : null;
    if (!p && origem !== divisao) p = origem;
    if (!p || paineis.indexOf(p) < 0) { abrirTela(nome, arg); return; }
    if (!originais[nome]) { mostrarAviso('Tela nao encontrada: ' + nome); return; }
    var n = nivelDe(dadosTela(nome));
    if (!permitido(n)) {   // mantem a tela que ja esta no quadro
      pedirLogin('A tela ' + nome + ' exige nível ' + n + '.', function () { irPara(nome, arg, quadro, origem); });
      return;
    }
    abrirNoQuadro(p, nome, arg);
  }

  function atualizarPainel(p, valores) {
    p.itens.forEach(function (par) {
      if (Widgets.usaTags(par.item)) Widgets.atualizarComValores(par.el, par.item, valores);
    });
  }

  function aplicarEstado(estado) {
    if (estado.bloqueado) { if (!caixaLogin || caixaLogin.hidden) location.reload(); return; }
    if (estado.usuario && usuarioAtual.usuario && estado.usuario.usuario !== usuarioAtual.usuario) {
      // sessao expirou (tempo sem operar) ou servidor reiniciou
      token = ''; sessionStorage.removeItem('sv-token');
      mudarUsuario(ANONIMO);
      mostrarAviso('Sessão encerrada. Entre de novo para operar.');
      if (acesso.exigir_login) { location.reload(); return; }
      if (telaAtual && !permitido(nivelDe(telaAtual))) abrirTela(primeiraTelaPermitida());
    }
    ultimoEstado = estado;
    paineis.forEach(function (p) { atualizarPainel(p, estado.valores); });
    atualizarJanela();
    conexoes.innerHTML = '';
    estado.conexoes.forEach(function (c) {
      var s = document.createElement('span');
      s.className = 'conexao ' + (c.ok ? 'ok' : 'falha');
      s.textContent = c.nome;
      s.title = c.ok ? 'Conectado' : (c.erro || 'Desconectado');
      conexoes.appendChild(s);
    });
    (estado.bancos || []).forEach(function (b) {
      var s = document.createElement('span');
      s.className = 'conexao ' + (b.ok && !b.erro ? 'ok' : 'falha');
      s.textContent = '🗄 ' + b.nome;
      s.title = (b.ok ? 'Banco conectado - ' + b.gravadas + ' registro(s) gravado(s)' : 'Banco fora do ar') +
        (b.erro ? '\n' + b.erro : '') + (b.pendentes ? '\n' + b.pendentes + ' aguardando gravacao' : '');
      conexoes.appendChild(s);
    });
    if (estado.erro_escrita) mostrarAviso('Falha na escrita: ' + estado.erro_escrita);
    var es = estado.erro_script;
    if (es && ultimoErroScript !== null && es.n !== ultimoErroScript) mostrarAviso('Erro no script: ' + es.texto);
    ultimoErroScript = es ? es.n : 0;
  }

  function semServidor() {
    paineis.forEach(function (p) { atualizarPainel(p, {}); });
    conexoes.innerHTML = '<span class="conexao falha">servidor fora do ar</span>';
  }

  function ciclo() {
    var tokenPedido = token;
    obter(API + '/estado')
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (estado) {
        if (tokenPedido !== token) return;   // trocou de usuario durante o pedido
        Widgets.registrar(estado.valores); aplicarEstado(estado);
      })
      .catch(semServidor)
      .then(function () { setTimeout(ciclo, CICLO_MS); });
  }

  function relogio() {
    document.getElementById('relogio').textContent = new Date().toLocaleString('pt-BR');
  }

  var cicloIniciado = false;
  function carregarProjeto() {
  obter(API + '/projeto')
    .then(function (r) { return r.json(); })
    .then(function (p) {
      projeto = p;
      acesso = p.acesso || { usuarios: false, exigir_login: false };
      document.getElementById('titulo').textContent = p.nome;
      if (token && (!acesso.usuario || !acesso.usuario.usuario)) { token = ''; sessionStorage.removeItem('sv-token'); }
      mudarUsuario(acesso.usuario);
      if (p.bloqueado) { pedirLogin('Entre com seu usuário para abrir o supervisório.'); return; }
      Widgets.definirClasses(p.classes || []);
      abas.innerHTML = '';
      p.telas.forEach(function (t) {
        originais[t.nome] = JSON.stringify(t);
        if (t.classe) return;   // janela de objeto: abre como popup, nao vira aba
        var b = document.createElement('button');
        b.type = 'button';
        b.textContent = t.nome;
        b.dataset.tela = t.nome;
        b.addEventListener('click', function () { abrirTela(t.nome); });
        abas.appendChild(b);
      });
      var pedida = decodeURIComponent(location.hash.slice(1));
      abrirTela(pedida || primeiraTelaPermitida() || p.tela_inicial);
      if (!cicloIniciado) { cicloIniciado = true; ciclo(); }
    })
    .catch(function () { mostrarAviso('Nao foi possivel carregar o projeto.', true); });
  }
  carregarProjeto();

  window.addEventListener('resize', ajustarEscala);
  window.addEventListener('hashchange', function () {
    var nome = decodeURIComponent(location.hash.slice(1));
    if (projeto && telaAtual && nome && nome !== telaAtual.nome) abrirTela(nome);
  });
  window.addEventListener('pagehide', function () {
    if (!navigator.sendBeacon || window.CSRF) return;
    paineis.concat(divisao || []).forEach(function (p) {
      if (!p.tela || !temEvento(p.tela.eventos, 'OnHide')) return;
      navigator.sendBeacon(API + '/evento', JSON.stringify({ sessao: idSessao(p), visita: p.visita, tela: p.tela.nome, item: null, evento: 'OnHide', args: {} }));
    });
  });
  relogio();
  setInterval(relogio, 1000);
})();
