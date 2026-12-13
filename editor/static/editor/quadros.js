/* Editor de telas divididas em quadros: dividir, redimensionar e escolher a tela de cada quadro. */
(function () {
  'use strict';

  var dados = JSON.parse(document.getElementById('dados').textContent);
  var q = dados.tela.quadros;
  var scripts = dados.tela.scripts || {};
  var selecionado = null;          // nome do quadro
  var historico = [], sujo = false;
  var palco = document.getElementById('qd-palco');
  var props = document.getElementById('props');
  var estadoSalvo = document.getElementById('estado-salvo');
  var NOME = /^[A-Za-z_][A-Za-z0-9_]{0,39}$/;
  var telas = {};
  dados.telas.forEach(function (t) { telas[t.nome] = t; });
  Widgets.definirClasses(dados.classes || []);

  // ------------------------------------------------------------ utilidades
  function criar(tag, atributos, texto) {
    var e = document.createElement(tag);
    for (var k in atributos || {}) e.setAttribute(k, atributos[k]);
    if (texto !== undefined) e.textContent = texto;
    return e;
  }
  function icone(id) {
    var ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'), use = document.createElementNS(ns, 'use');
    svg.setAttribute('class', 'ic'); svg.setAttribute('aria-hidden', 'true');
    use.setAttribute('href', '#' + id);
    svg.appendChild(use);
    return svg;
  }
  function botao(id, texto, aoClicar, classe) {
    var b = criar('button', { type: 'button', 'class': 'btn mini ' + (classe || '') });
    b.appendChild(icone(id));
    b.appendChild(document.createTextNode(texto));
    b.addEventListener('click', aoClicar);
    return b;
  }
  function folhas(no) { return no.partes ? no.partes.reduce(function (l, p) { return l.concat(folhas(p)); }, []) : [no]; }
  function achar(nome) { return folhas(q.raiz).filter(function (f) { return f.nome === nome; })[0] || null; }
  function paiDe(no, atual) {
    atual = atual || q.raiz;
    if (!atual.partes) return null;
    if (atual.partes.indexOf(no) >= 0) return atual;
    for (var i = 0; i < atual.partes.length; i++) { var r = paiDe(no, atual.partes[i]); if (r) return r; }
    return null;
  }
  function nomes() { return folhas(q.raiz).map(function (f) { return f.nome; }); }
  function nomeLivre() {
    var usados = nomes().map(function (n) { return n.toLowerCase(); }), n = 1;
    while (usados.indexOf('quadro' + n) >= 0) n++;
    return 'Quadro' + n;
  }

  function foto() { return JSON.stringify({ q: q, s: scripts }); }
  function registrar() {
    historico.push(foto());
    if (historico.length > 60) historico.shift();
    marcarSujo();
  }
  function marcarSujo() { sujo = true; estadoSalvo.textContent = 'Alterações não salvas'; estadoSalvo.className = 'pendente'; }
  function avisar(texto) { estadoSalvo.textContent = texto; estadoSalvo.className = 'erro'; }
  function desfazer() {
    if (!historico.length) return;
    var antes = JSON.parse(historico.pop());
    q = antes.q; scripts = antes.s;
    if (!achar(selecionado)) selecionado = null;
    marcarSujo();
    tudo();
  }
  function tudo() { desenhar(); painel(); }

  // --------------------------------------------------------------- desenho
  function desenhar() {
    palco.innerHTML = '';
    palco.style.background = dados.tela.fundo;
    var r = montar(q.raiz);
    r.style.flex = '1 1 0px';
    palco.appendChild(r);
    ajustarMiniaturas();
  }
  function montar(no) {
    if (!no.partes) return montarQuadro(no);
    var e = criar('div', { 'class': 'qd-divisao ' + no.dir });
    no.partes.forEach(function (p, i) {
      if (i) e.appendChild(divisoria(no, i, e));
      var f = montar(p);
      f.style.flex = no.tam[i] + ' 1 0px';
      e.appendChild(f);
    });
    return e;
  }
  function montarQuadro(no) {
    var e = criar('div', { 'class': 'qd-quadro' + (no.nome === selecionado ? ' sel' : ''), tabindex: '0', role: 'button',
      'aria-label': 'Quadro ' + no.nome + ', ' + (no.tela || 'sem tela') });
    e.dataset.nome = no.nome;
    var t = telas[no.tela];
    if (t) {
      var mini = criar('div', { 'class': 'qd-mini' });
      mini.style.width = t.largura + 'px';
      mini.style.height = t.altura + 'px';
      Widgets.fundoTela(mini, t);
      t.itens.forEach(function (item) {
        item = JSON.parse(JSON.stringify(item));
        if (!Widgets.normalizar(item)) return;
        var c = criar('div');
        c.style.cssText = 'position:absolute;left:' + item.x + 'px;top:' + item.y + 'px;width:' + item.w + 'px;height:' + item.h + 'px;';
        c.appendChild(Widgets.criar(item, null));
        mini.appendChild(c);
      });
      e.appendChild(mini);
    } else {
      e.appendChild(criar('span', { 'class': 'qd-vazio' }, no.tela ? no.tela + ' não pode ser usada aqui' : 'Escolha uma tela'));
    }
    var selo = criar('span', { 'class': 'qd-selo' });
    selo.appendChild(criar('b', {}, no.nome));
    if (no.tela) selo.appendChild(document.createTextNode(no.tela));
    e.appendChild(selo);
    e.addEventListener('click', function (ev) { ev.stopPropagation(); selecionar(no.nome); });
    e.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); selecionar(no.nome); } });
    return e;
  }
  function ajustarMiniaturas() {
    Array.prototype.forEach.call(palco.querySelectorAll('.qd-quadro'), function (e) {
      var no = achar(e.dataset.nome), mini = e.querySelector('.qd-mini'), t = no && telas[no.tela];
      if (!mini || !t) return;
      // a area de desenho e menor que o monitor: "tamanho original" simula uma janela de 1920 px
      var reducao = no.ajuste === 'original' ? palco.clientWidth / 1920 : 1;
      var g = Widgets.encaixar(t.largura, t.altura, e.clientWidth / reducao, e.clientHeight / reducao, no.ajuste);
      mini.style.transform = 'scale(' + g.sx * reducao + ',' + g.sy * reducao + ')';
      mini.style.left = g.x * reducao + 'px';
      mini.style.top = g.y * reducao + 'px';
    });
  }
  function divisoria(no, i, pai) {
    var d = criar('div', { 'class': 'qd-divisoria', title: 'Arraste para mudar o tamanho' });
    d.style.flex = '0 0 ' + q.borda + 'px';
    d.addEventListener('click', function (ev) { ev.stopPropagation(); });
    d.addEventListener('pointerdown', function (ev) {
      if (ev.button !== 0) return;
      ev.preventDefault();
      d.setPointerCapture(ev.pointerId);
      d.classList.add('ativa');
      var linhas = no.dir === 'linhas', inicio = linhas ? ev.clientY : ev.clientX, mudou = false;
      var total = (linhas ? pai.clientHeight : pai.clientWidth) - q.borda * (no.partes.length - 1);
      var a = no.tam[i - 1], soma = a + no.tam[i], minimo = Math.min(3, soma / 2);
      function mover(m) {
        if (!mudou) { registrar(); mudou = true; }
        var novo = a + ((linhas ? m.clientY : m.clientX) - inicio) * 100 / total;
        novo = Math.max(minimo, Math.min(soma - minimo, Math.round(novo * 2) / 2));
        no.tam[i - 1] = novo;
        no.tam[i] = Math.round((soma - novo) * 100) / 100;
        d.previousSibling.style.flexGrow = no.tam[i - 1];
        d.nextSibling.style.flexGrow = no.tam[i];
        ajustarMiniaturas();
        painel();
      }
      function soltar() {
        d.classList.remove('ativa');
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
  function selecionar(nome) {
    selecionado = nome;
    Array.prototype.forEach.call(palco.querySelectorAll('.qd-quadro'), function (e) { e.classList.toggle('sel', e.dataset.nome === nome); });
    painel();
  }

  // ------------------------------------------------------------- operacoes
  function dividir(no, dir) {
    if (nomes().length >= dados.max_quadros) { avisar('O limite é de ' + dados.max_quadros + ' quadros.'); return; }
    registrar();
    var novo = { nome: nomeLivre(), tela: '', ajuste: 'ajustar' }, pai = paiDe(no);
    if (pai && pai.dir === dir) {   // mesma direcao: entra como vizinho
      var i = pai.partes.indexOf(no), metade = pai.tam[i] / 2;
      pai.tam.splice(i, 1, metade, metade);
      pai.partes.splice(i + 1, 0, novo);
    } else {
      var grupo = { dir: dir, tam: [50, 50], partes: [no, novo] };
      if (pai) pai.partes[pai.partes.indexOf(no)] = grupo; else q.raiz = grupo;
    }
    selecionado = novo.nome;
    tudo();
  }
  function remover(no) {
    var pai = paiDe(no);
    if (!pai) return;
    registrar();
    var i = pai.partes.indexOf(no), livre = pai.tam[i];
    pai.partes.splice(i, 1);
    pai.tam.splice(i, 1);
    if (pai.partes.length > 1) pai.tam[i ? i - 1 : 0] += livre;   // o vizinho fica com o espaco
    else {   // sobrou um: ele ocupa o lugar do grupo
      var avo = paiDe(pai), resto = pai.partes[0];
      if (!avo) q.raiz = resto;
      else {
        var k = avo.partes.indexOf(pai), espaco = avo.tam[k], junta = resto.partes && resto.dir === avo.dir;
        Array.prototype.splice.apply(avo.partes, [k, 1].concat(junta ? resto.partes : [resto]));
        Array.prototype.splice.apply(avo.tam, [k, 1].concat(junta ? resto.tam.map(function (t) { return t * espaco / 100; }) : [espaco]));
      }
    }
    selecionado = null;
    tudo();
  }

  // --------------------------------------------------------------- modelos
  // L = linhas, C = colunas; texto = nome do quadro
  var MODELOS = [
    ['Cabeçalho, meio e rodapé', { L: [[12, 'Superior'], [78, 'Meio'], [10, 'Inferior']] }],
    ['Cabeçalho e meio', { L: [[12, 'Superior'], [88, 'Meio']] }],
    ['Menu lateral', { C: [[18, 'Menu'], [82, 'Meio']] }],
    ['Cabeçalho e menu', { L: [[12, 'Superior'], [88, { C: [[18, 'Menu'], [82, 'Meio']] }]] }],
    ['Cabeçalho, menu e rodapé', { L: [[12, 'Superior'], [78, { C: [[18, 'Menu'], [82, 'Meio']] }], [10, 'Inferior']] }],
    ['Lado a lado', { C: [[50, 'Esquerda'], [50, 'Direita']] }],
    ['Quatro telas', { L: [[50, { C: [[50, 'Quadro1'], [50, 'Quadro2']] }], [50, { C: [[50, 'Quadro3'], [50, 'Quadro4']] }]] }],
    ['Principal e duas', { C: [[66, 'Meio'], [34, { L: [[50, 'Quadro1'], [50, 'Quadro2']] }]] }]
  ];
  function expandir(m) {
    if (typeof m === 'string') return { nome: m, tela: '', ajuste: 'ajustar' };
    var lista = m.L || m.C;
    return { dir: m.L ? 'linhas' : 'colunas', tam: lista.map(function (p) { return p[0]; }), partes: lista.map(function (p) { return expandir(p[1]); }) };
  }
  function desenhoModelo(no) {
    var e = criar('span', { 'class': 'qd-m ' + (no.dir || 'folha') });
    (no.partes || []).forEach(function (p, i) { var f = desenhoModelo(p); f.style.flex = no.tam[i] + ' 1 0px'; e.appendChild(f); });
    return e;
  }
  function aplicarModelo(m) {
    var antigos = folhas(q.raiz), raiz = expandir(m), novos = folhas(raiz), usados = [];
    registrar();
    // aproveita as telas ja escolhidas: primeiro pelo nome do quadro, depois pela ordem
    novos.forEach(function (n) {
      var a = antigos.filter(function (x) { return x.nome === n.nome; })[0];
      if (a) { n.tela = a.tela; n.ajuste = a.ajuste; usados.push(a); }
    });
    var sobras = antigos.filter(function (a) { return usados.indexOf(a) < 0 && a.tela; });
    novos.forEach(function (n) { if (!n.tela && sobras.length) { var a = sobras.shift(); n.tela = a.tela; n.ajuste = a.ajuste; } });
    q.raiz = raiz;
    selecionado = null;
    tudo();
  }
  MODELOS.forEach(function (m) {
    var b = criar('button', { type: 'button' });
    b.appendChild(desenhoModelo(expandir(m[1])));
    b.appendChild(criar('span', {}, m[0]));
    b.addEventListener('click', function () { aplicarModelo(m[1]); });
    document.getElementById('modelos').appendChild(b);
  });

  // ------------------------------------------------- painel de propriedades
  var serie = 0;
  function linha(rotulo, controle, alerta) {
    var l = criar('div', { 'class': 'p' }), id = 'qp-' + (++serie), c = criar('div', { 'class': 'ctl' });
    (controle.matches('input,select') ? controle : controle.querySelector('input,select')).id = id;
    c.appendChild(controle);
    l.appendChild(criar('label', { 'for': id }, rotulo));
    l.appendChild(c);
    if (alerta) l.appendChild(criar('div', { 'class': 'alerta' }, alerta));
    return l;
  }
  function chave(rotulo, campo) {
    var c = criar('label', { 'class': 'chave' }), e = criar('input', { type: 'checkbox' });
    e.checked = !!q[campo];
    e.addEventListener('change', function () { registrar(); q[campo] = e.checked; });
    c.appendChild(e); c.appendChild(criar('span'));
    var l = linha(rotulo, c);
    l.className = 'p p-bool';
    return l;
  }
  function lista(opcoes, valor, aoMudar) {
    var s = criar('select');
    opcoes.forEach(function (o) { var op = criar('option', { value: o[0] }, o[1]); op.selected = o[0] === valor; s.appendChild(op); });
    s.addEventListener('change', function () { registrar(); aoMudar(s.value); });
    return s;
  }
  function numero(valor, min, max, passo, aoMudar) {
    var e = criar('input', { type: 'number', min: min, max: max, step: passo, 'class': 'num' });
    e.value = valor;
    e.addEventListener('change', function () {
      var n = parseFloat(e.value);
      if (isNaN(n)) { e.value = valor; return; }
      registrar();
      aoMudar(Math.max(min, Math.min(max, n)));
    });
    return e;
  }
  function secao(titulo, filhos) {
    var d = criar('details', { 'class': 'grupo', open: '' }), s = criar('summary'), c = criar('div', { 'class': 'grupo-corpo' });
    var seta = icone('i-seta');
    seta.setAttribute('class', 'ic seta');
    s.appendChild(seta); s.appendChild(document.createTextNode(titulo));
    filhos.forEach(function (f) { c.appendChild(f); });
    d.appendChild(s); d.appendChild(c);
    return d;
  }
  function cabecalho(tipo, conteudo) {
    var c = criar('div', { 'class': 'insp-cabeca' }), ic = criar('span', { 'class': 'insp-icone' }), t = criar('div', { 'class': 'insp-txt' });
    ic.appendChild(icone('i-quadros'));
    t.appendChild(criar('div', { 'class': 'insp-tipo' }, tipo));
    t.appendChild(conteudo);
    c.appendChild(ic); c.appendChild(t);
    return c;
  }
  function painel() {
    props.innerHTML = '';
    var no = achar(selecionado);
    if (no) painelQuadro(no); else painelGeral();
  }
  function painelGeral() {
    props.appendChild(cabecalho('Tela dividida em quadros', criar('div', { 'class': 'insp-nome' }, dados.tela.nome)));
    var usados = dados.eventos.tela.filter(function (e) { return (scripts[e] || '').trim(); });
    var b = criar('button', { 'class': 'botao-script' + (usados.length ? ' com-script' : ''), type: 'button' });
    b.appendChild(icone('i-codigo'));
    var txt = criar('span');
    txt.appendChild(criar('b', {}, 'Script da tela'));
    txt.appendChild(criar('i', {}, usados.length ? usados.join(', ') : 'Nenhum evento programado'));
    b.appendChild(txt);
    b.addEventListener('click', function () {
      EditorScript.abrir({ titulo: 'Tela ' + dados.tela.nome, lista: dados.eventos.tela, scripts: scripts, inicial: usados[0] || dados.eventos.tela[0],
        parametros: dados.eventos.parametros, contexto: { tela: dados.tela, itens: [], tags: dados.tags, telas: dados.todas_telas, dono: null } },
        function (novos) { registrar(); scripts = novos; painel(); });
    });
    props.appendChild(b);
    var arvore = criar('ul', { 'class': 'arvore' });
    folhas(q.raiz).forEach(function (f) {
      var li = criar('li'), item = criar('button', { type: 'button' });
      item.appendChild(icone('i-tela'));
      item.appendChild(criar('span', {}, f.nome));
      item.appendChild(criar('small', {}, f.tela || 'sem tela'));
      item.addEventListener('click', function () { selecionar(f.nome); });
      li.appendChild(item); arvore.appendChild(li);
    });
    props.appendChild(secao('Quadros', [arvore]));
    props.appendChild(secao('Divisórias e abas', [
      linha('Espessura (px)', numero(q.borda, 0, 20, 1, function (n) { q.borda = Math.round(n); tudo(); })),
      chave('Operador pode arrastar', 'arrastar'),
      chave('Esconder as abas do topo', 'esconder_abas'),
      criar('p', { 'class': 'dica-insp' }, 'Com as abas escondidas, troque de tela com botões de Navegação dentro dos quadros.')
    ]));
    if (!dados.telas.length) props.appendChild(criar('div', { 'class': 'alerta bloco' }, 'O projeto ainda não tem telas comuns. Crie as telas que vão aparecer nos quadros.'));
  }
  function campoTamanho(pai, i) {
    return linha(pai.dir === 'linhas' ? 'Altura (%)' : 'Largura (%)', numero(Math.round(pai.tam[i] * 100) / 100, 3, 97, 0.5, function (n) {
      var fator = (100 - n) / (100 - pai.tam[i]);   // os vizinhos dividem o que sobra
      pai.tam = pai.tam.map(function (t, k) { return k === i ? n : t * fator; });
      tudo();
    }));
  }
  function painelQuadro(no) {
    var caixa = criar('div', { 'class': 'insp-nome-campo' });
    var nome = criar('input', { type: 'text', maxlength: '40', 'class': 'insp-nome', spellcheck: 'false', 'aria-label': 'Nome do quadro',
      title: 'Nome do quadro (usado pelos botões de Navegação e pelos scripts)' });
    var erro = criar('div', { 'class': 'alerta' });
    nome.value = no.nome;
    nome.addEventListener('change', function () {
      var novo = nome.value.trim();
      var repetido = folhas(q.raiz).some(function (f) { return f !== no && f.nome.toLowerCase() === novo.toLowerCase(); });
      if (!NOME.test(novo) || repetido) {
        erro.textContent = repetido ? 'Já existe um quadro com este nome.' : 'Use letras, números e _, começando por letra.';
        nome.value = no.nome;
        return;
      }
      if (novo === no.nome) return;
      registrar();
      no.nome = selecionado = novo;
      tudo();
    });
    caixa.appendChild(nome); caixa.appendChild(erro);
    props.appendChild(cabecalho('Quadro', caixa));

    var opcoes = [['', '(nenhuma)']].concat(dados.telas.map(function (t) { return [t.nome, t.nome]; }));
    var falta = no.tela && !telas[no.tela];
    if (falta) opcoes.push([no.tela, no.tela + ' (não disponível)']);
    var filhos = [
      linha('Tela', lista(opcoes, no.tela, function (v) { no.tela = v; tudo(); }),
        falta ? 'Esta tela não existe, é dividida em quadros ou é janela de uma classe.' : ''),
      linha('Ajuste', lista([['ajustar', 'Manter proporção'], ['esticar', 'Preencher o quadro'], ['original', 'Tamanho original, com rolagem']],
        no.ajuste, function (v) { no.ajuste = v; tudo(); }))
    ];
    if (telas[no.tela]) {
      var abrir = criar('a', { 'class': 'btn mini', href: dados.url_telas[no.tela] });
      abrir.appendChild(icone('i-editar'));
      abrir.appendChild(document.createTextNode('Editar ' + no.tela));
      sair(abrir);
      filhos.push(abrir);
    }
    props.appendChild(secao('Conteúdo', filhos));

    // altura e largura: do quadro e do grupo onde ele esta
    var tamanhos = [], direcoes = {};
    for (var filho = no, pai = paiDe(no); pai; filho = pai, pai = paiDe(pai)) {
      if (direcoes[pai.dir]) continue;
      direcoes[pai.dir] = 1;
      tamanhos.push(campoTamanho(pai, pai.partes.indexOf(filho)));
    }
    if (tamanhos.length) props.appendChild(secao('Tamanho', tamanhos));
    var acoes = criar('div', { 'class': 'qd-acoes' });
    acoes.appendChild(botao('i-dividir-linhas', 'Dividir em linhas', function () { dividir(no, 'linhas'); }));
    acoes.appendChild(botao('i-dividir-colunas', 'Dividir em colunas', function () { dividir(no, 'colunas'); }));
    if (paiDe(no)) acoes.appendChild(botao('i-lixo', 'Remover quadro', function () { remover(no); }, 'perigo'));
    props.appendChild(secao('Divisão', [acoes]));
  }

  // --------------------------------------------------------- salvar e teclado
  function salvar() {
    estadoSalvo.textContent = 'Salvando...'; estadoSalvo.className = '';
    var enviado = foto();
    return fetch(dados.url_salvar, {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': window.CSRF },
      body: JSON.stringify({ quadros: q, scripts: scripts })
    }).then(function (r) { return r.json(); }).then(function (r) {
      if (!r.ok) throw new Error(r.erro || 'erro');
      if (foto() === enviado) { sujo = false; estadoSalvo.textContent = 'Salvo'; } else marcarSujo();
      return true;
    }).catch(function (e) { avisar('Falha ao salvar: ' + e.message); return false; });
  }
  function sair(link) {   // links que saem do editor salvam antes
    link.addEventListener('click', function (ev) {
      if (!sujo) return;
      ev.preventDefault();
      salvar().then(function (ok) { if (ok) location.href = link.href; });
    });
  }
  ['executar', 'propriedades-tela', 'voltar'].forEach(function (id) { sair(document.getElementById(id)); });
  document.getElementById('salvar').addEventListener('click', salvar);
  document.getElementById('desfazer').addEventListener('click', desfazer);
  document.querySelector('.qd-area').addEventListener('click', function () { selecionar(null); });
  document.addEventListener('keydown', function (ev) {
    var ctrl = ev.ctrlKey || ev.metaKey, t = ev.key.toLowerCase();
    if (ctrl && t === 's') { ev.preventDefault(); salvar(); return; }
    if (ev.key === 'F1') { ev.preventDefault(); window.open(document.getElementById('ajuda').href, '_blank'); return; }
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(ev.target.tagName) || EditorScript.aberto()) return;
    if (ctrl && t === 'z') { ev.preventDefault(); desfazer(); }
    else if (ev.key === 'Escape') selecionar(null);
    else if (ev.key === 'Delete' && achar(selecionado)) { ev.preventDefault(); remover(achar(selecionado)); }
  });
  window.addEventListener('beforeunload', function (ev) { if (sujo) { ev.preventDefault(); ev.returnValue = ''; } });
  window.addEventListener('resize', ajustarMiniaturas);

  Widgets.injetarEstilo();
  tudo();
})();
