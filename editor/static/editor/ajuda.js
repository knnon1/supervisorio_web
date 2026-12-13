/* Página de Ajuda: monta os verbetes de itens e de scripts a partir das mesmas
 * definições usadas pelo editor (Widgets.tipos) e pelo AppBrowser, monta o índice
 * e faz a busca. */
(function () {
  'use strict';
  var W = window.Widgets, C = window.AppBrowser.catalogo;

  function el(tag, cls, texto) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (texto !== undefined) e.textContent = texto;
    return e;
  }
  function exemplo(txt) { var p = el('pre', 'exemplo', txt); return p; }

  // ------------------------------------------------------------- itens
  var SOBRE = {
    texto: ['Texto fixo: títulos, rótulos e legendas. Numa classe, aceita {propriedade} para mostrar valores.', null],
    valor: ['Mostra o valor numérico de uma tag com casas decimais e unidade.', 'Tag REAL Nivel, 1 casa, unidade "%"  →  73,4 %'],
    lampada: ['Indicador ligado/desligado de uma tag BOOL (ou número ≠ 0). Cor ligada e desligada configuráveis; "invertido" troca a lógica.', 'Tag BombaLigada, cor ligado #2f9e68'],
    botao: ['Botão de comando que escreve numa tag. Ações: Ligar (1), Desligar (0), Alternar, Pulso (liga e desliga) ou Escrever um valor.', 'Tag PartidaM1, ação Pulso  →  liga por um instante e volta a 0'],
    entrada: ['Campo onde o operador digita um valor e confirma com Enter para escrever na tag. Use o evento Validate para recusar valores.', 'Tag SP_Nivel, mínimo 0, máximo 100'],
    barra: ['Barra de nível/progresso proporcional ao valor da tag entre mínimo e máximo, na vertical ou horizontal.', 'Tag Nivel, mínimo 0, máximo 100, vertical'],
    retangulo: ['Retângulo para fundos, tubulações e painéis. Com tag, troca para a cor ativa quando a tag está ligada.', 'Tubulação: 400 × 12, fundo #5b6570, tag BombaLigada, cor ativa #2f9e68'],
    imagem: ['Mostra uma imagem do projeto (PNG, JPG, SVG...). Com tag, troca para a "imagem ligada" quando a tag está ligada.', 'Imagem bomba.png, imagem ligada bomba_on.png, tag BombaLigada'],
    navegacao: ['Botão que troca de tela, abre uma tela como janela (popup) ou fecha a janela atual.', 'Ação "Abrir como janela", tela Detalhe_Bomba'],
    forma: ['Desenho vetorial: elipse, triângulo, losango, válvula, hexágono, trapézio, semicírculo, seta e linha. Base para desenhar classes.', 'Formato válvula, fundo #5b6570, borda #dbe1e8, rotação 90'],
    grafico: ['Gráfico de tendência com até 4 penas (tags) e janela de tempo. Pode carregar o histórico do banco ao abrir.', 'Penas Nivel (verde) e SP (âmbar), janela 10 min, carregar histórico'],
    objeto: ['Instância de uma classe de objetos (veja Classes de objetos). Cada propriedade da classe é ligada a uma tag ou a um valor fixo.', null]
  };
  var COM_NIVEL = { botao: 1, entrada: 1, navegacao: 1, objeto: 1 };
  var TIPOS_DADO = { texto: 'texto', numero: 'número', bool: 'sim/não', cor: 'cor', corop: 'cor ou nenhuma',
    select: 'lista', tag: 'tag', imagem: 'imagem', tela: 'tela', quadro: 'quadro', classe: 'classe', penas: 'penas' };

  function nomeScript(c) { return C.apelidos[c] ? C.apelidos[c] + ' / ' + c : c; }

  function verbeteItem(tipo, def) {
    var a = el('article', 'verbete'); a.id = 'item-' + tipo;
    var sobre = SOBRE[tipo] || [def.nome, null];
    a.setAttribute('data-chaves', 'item ' + tipo + ' ' + def.nome);
    var h = el('h3'); h.appendChild(el('span', 'ic-item', def.icone || '')); h.appendChild(document.createTextNode(def.nome));
    if (W.TIPOS_PECA.indexOf(tipo) >= 0) h.appendChild(el('span', 'selo-ajuda', 'também peça de classe'));
    a.appendChild(h);
    a.appendChild(el('p', '', sobre[0]));
    if (def.props && def.props.length) {
      var t = el('table', 'tabela-ajuda props-ajuda');
      var cab = el('tr'); ['Propriedade', 'No script', 'Tipo', 'Opções'].forEach(function (x) { cab.appendChild(el('th', '', x)); });
      t.appendChild(cab);
      def.props.forEach(function (p) {
        if (p.c === '__grupo') return;
        var tr = el('tr');
        tr.appendChild(el('td', '', p.r));
        var td = el('td'); td.appendChild(el('code', '', p.c === 'tag' ? 'Value (tag)' : nomeScript(p.c))); tr.appendChild(td);
        tr.appendChild(el('td', 'fraco', TIPOS_DADO[p.t] || p.t || ''));
        var ops = (p.ops || []).filter(function (o) { return o[0] !== '__grupo'; }).map(function (o) { return Array.isArray(o) ? o[1] : o; });
        tr.appendChild(el('td', 'fraco', ops.join(', ')));
        t.appendChild(tr);
      });
      a.appendChild(t);
    }
    if (sobre[1]) a.appendChild(exemplo('Exemplo: ' + sobre[1]));
    if (COM_NIVEL[tipo]) {
      var n = el('p', 'nota-ajuda');
      n.innerHTML = 'Tem <b>Nível mínimo</b> (seção Acesso): quem não tiver o nível vê um cadeado. Veja <a href="#usuarios">Usuários e níveis de acesso</a>.';
      a.appendChild(n);
    }
    return a;
  }

  var vi = document.getElementById('v-itens');
  Object.keys(W.tipos).forEach(function (tipo) {
    var def = W.tipos[tipo];
    if (def.interno && tipo !== 'objeto') return;
    vi.appendChild(verbeteItem(tipo, def));
  });
  var ex = el('article', 'verbete'); ex.id = 'item-scripts';
  ex.setAttribute('data-chaves', 'script propriedade item mudar cor visivel');
  ex.appendChild(el('h3', '', 'Mudar propriedades dos itens por script'));
  ex.appendChild(el('p', '', 'Toda propriedade da tabela pode ser lida e alterada nos scripts pelo nome da coluna "No script". ' +
    'Os itens também têm Name, Visible, Enabled, X, Y, Width e Height.'));
  ex.appendChild(exemplo('Screen.Item("TxtStatus").Caption = "Em operação"\nScreen.Item("TxtStatus").ForegroundColor = RGB(47, 158, 104)\n' +
    'Screen.Item("Lamp1").Visible = False\nScreen.Item("Barra1").maximo = 200\nMe.Enabled = Tags["Remoto"]'));
  vi.appendChild(ex);

  // ------------------------------------------------------------- operadores e efeitos das classes
  var tOp = document.getElementById('v-operadores');
  W.OPERADORES.forEach(function (o) {
    var tr = el('tr'); tr.appendChild(el('td', '', o[1]));
    tr.appendChild(el('td', 'fraco', o[0] === 'ligado' || o[0] === 'desligado' ? 'propriedades sim/não'
      : o[0] === 'falha' ? 'tag da propriedade sem leitura boa' : 'compara com o valor da regra'));
    tOp.appendChild(tr);
  });
  var tEf = document.getElementById('v-efeitos');
  var DESC = { _visivel: 'mostra ou esconde a peça', _piscar: 'a peça pisca', _girar: 'gira continuamente (rotor, ventilador)',
    _rotacao: 'gira a peça N graus', _opacidade: '0 = invisível, 1 = normal', _mover_x: 'desloca para os lados', _mover_y: 'desloca para cima/baixo' };
  W.ESPECIAIS.forEach(function (e) {
    var tr = el('tr'); tr.appendChild(el('td', '', e[1])); tr.appendChild(el('td', 'fraco', DESC[e[0]] || '')); tEf.appendChild(tr);
  });

  // ------------------------------------------------------------- scripts
  function verbetesMembros(destino, lista, prefixo, obj) {
    var box = document.getElementById(destino);
    lista.forEach(function (m) {
      var a = el('article', 'verbete membro'); a.id = 'cmd-' + (prefixo ? prefixo + '-' : '') + m.n;
      a.setAttribute('data-chaves', (prefixo || '') + ' ' + m.n);
      var h = el('h3'); var code = el('code', 'assinatura');
      code.textContent = (m.livre ? '' : obj + '.') + m.n + (m.t === 'm' ? (m.a || '()') : (m.a || ''));
      h.appendChild(code);
      h.appendChild(el('span', 'selo-ajuda' + (m.t === 'm' ? ' metodo' : ''), m.t === 'm' ? 'método' : (m.ro ? 'propriedade · só leitura' : 'propriedade')));
      a.appendChild(h);
      a.appendChild(el('p', '', m.d));
      if (m.ex) a.appendChild(exemplo(m.ex.replace(/\{o\}/g, obj)));
      box.appendChild(a);
    });
  }
  verbetesMembros('v-aplicacao', C.aplicacao, 'app', 'Application');
  verbetesMembros('v-globais', C.globais, '', '');
  verbetesMembros('v-tag', C.tag, 'tag', 'tag');
  verbetesMembros('v-tela', C.tela, 'tela', 'Screen');
  verbetesMembros('v-item', C.item, 'item', 'Me');

  // ------------------------------------------------------------- copiar
  document.querySelectorAll('pre.exemplo').forEach(function (pre) {
    var b = el('button', 'copiar-ajuda', 'Copiar'); b.type = 'button';
    b.addEventListener('click', function () {
      var txt = pre.firstChild.nodeValue || pre.textContent;
      txt = txt.replace(/^Exemplo: /, '');
      var ok = function () { b.textContent = 'Copiado'; setTimeout(function () { b.textContent = 'Copiar'; }, 1400); };
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(txt).then(ok);
      else { var t = el('textarea'); t.value = txt; document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove(); ok(); }
    });
    pre.appendChild(b);
  });

  // ------------------------------------------------------------- índice
  var indice = document.getElementById('indice');
  var secoes = [].slice.call(document.querySelectorAll('.secao-ajuda'));
  secoes.forEach(function (s) {
    var g = el('div', 'grupo-indice'); g.setAttribute('data-secao', s.id);
    var a = el('a', 'titulo-indice', s.querySelector('h2').textContent); a.href = '#' + s.id; g.appendChild(a);
    var ul = el('ul');
    s.querySelectorAll('article.verbete').forEach(function (v) {
      var li = el('li'); li.setAttribute('data-verbete', v.id);
      var h3 = v.querySelector('h3').cloneNode(true);
      h3.querySelectorAll('.ic-item, .selo-ajuda').forEach(function (x) { x.remove(); });
      var l = el('a', '', h3.textContent.trim());
      l.href = '#' + v.id; li.appendChild(l); ul.appendChild(li);
    });
    g.appendChild(ul); indice.appendChild(g);
  });

  // marca no índice a seção visível
  var links = indice.querySelectorAll('a');
  function marcar(id) {
    links.forEach(function (l) { l.classList.toggle('ativo', l.getAttribute('href') === '#' + id); });
  }
  var alvos = [].slice.call(document.querySelectorAll('article.verbete'));
  var agendado = false;
  function espiar() {
    agendado = false;
    var atual = null;
    for (var i = 0; i < alvos.length; i++) {
      if (alvos[i].hidden) continue;
      if (alvos[i].getBoundingClientRect().top <= 120) atual = alvos[i]; else break;
    }
    if (!atual) return;
    marcar(atual.id);
    var link = indice.querySelector('a[href="#' + atual.id + '"]');
    if (link) {
      var caixa = indice.parentNode, r = link.getBoundingClientRect(), ri = caixa.getBoundingClientRect();
      if (r.top < ri.top + 60 || r.bottom > ri.bottom - 20) caixa.scrollTop += r.top - ri.top - ri.height / 2;
    }
  }
  window.addEventListener('scroll', function () { if (!agendado) { agendado = true; requestAnimationFrame(espiar); } }, { passive: true });
  espiar();

  // ------------------------------------------------------------- busca
  function normal(s) { return s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); }
  var verbetes = [].slice.call(document.querySelectorAll('article.verbete'));
  verbetes.forEach(function (v) { v._txt = normal(v.textContent + ' ' + (v.getAttribute('data-chaves') || '')); });
  var busca = document.getElementById('busca'), contagem = document.getElementById('contagem');
  function filtrar() {
    var termos = normal(busca.value.trim()).split(/\s+/).filter(Boolean);
    var n = 0;
    verbetes.forEach(function (v) {
      var ok = termos.every(function (t) { return v._txt.indexOf(t) >= 0; });
      v.hidden = !ok; if (ok) n++;
      var li = indice.querySelector('[data-verbete="' + v.id + '"]'); if (li) li.hidden = !ok;
    });
    secoes.forEach(function (s) {
      var vis = s.querySelector('article.verbete:not([hidden])');
      s.hidden = !vis;
      s.querySelectorAll('.intro-secao, .subtitulo-secao').forEach(function (x) { x.hidden = termos.length > 0; });
      indice.querySelector('[data-secao="' + s.id + '"]').hidden = !vis;
    });
    document.getElementById('nada').hidden = n > 0;
    contagem.hidden = !termos.length;
    contagem.textContent = n + (n === 1 ? ' resultado' : ' resultados');
  }
  busca.addEventListener('input', filtrar);
  busca.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape') { busca.value = ''; filtrar(); }
    if (ev.key === 'Enter') { var v = verbetes.filter(function (x) { return !x.hidden; })[0]; if (v) v.scrollIntoView({ block: 'start' }); }
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.key === '/' && document.activeElement !== busca && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) {
      ev.preventDefault(); busca.focus(); busca.select();
    }
  });
  // ?q=termo abre já filtrado
  var q = new URLSearchParams(location.search).get('q');
  if (q) { busca.value = q; filtrar(); }
  if (location.hash) { var alvo = document.getElementById(location.hash.slice(1)); if (alvo) alvo.scrollIntoView(); }
})();
