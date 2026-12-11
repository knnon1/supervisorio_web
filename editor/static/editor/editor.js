/* Editor visual de telas: paleta, arrastar/redimensionar e painel de propriedades. */
(function () {
  'use strict';

  var dados = JSON.parse(document.getElementById('dados').textContent);
  var tela = dados.tela;
  var itens = [];
  var selecionado = null;      // id do item selecionado
  var zoom = 1;
  var sujo = false;
  var historico = [];
  var proximoId = 1;

  var palco = document.getElementById('ed-palco');
  var moldura = document.getElementById('ed-moldura');
  var area = document.getElementById('ed-area');
  var props = document.getElementById('props');
  var estadoSalvo = document.getElementById('estado-salvo');
  var caixaGrade = document.getElementById('grade');

  var eventos = dados.eventos;
  var modoClasse = dados.modo === 'classe';
  var propriedades = dados.propriedades || [];   // so no modo classe
  var simulacao = {};                             // valores de teste das propriedades (modo classe)
  Widgets.definirClasses(dados.classes || []);
  tela.scripts = tela.scripts || {};
  var PREFIXOS = { texto: 'Texto', valor: 'Valor', lampada: 'Lampada', botao: 'Botao', entrada: 'Entrada',
                   barra: 'Barra', retangulo: 'Retangulo', navegacao: 'Navegacao', imagem: 'Imagem',
                   grafico: 'Grafico', forma: 'Forma' };
  var NOME_VALIDO = /^[A-Za-z_][A-Za-z0-9_]{0,59}$/;

  (tela.itens || []).forEach(function (item) {
    if (Widgets.normalizar(item)) { item.id = 'i' + (proximoId++); itens.push(item); }
  });
  itens.forEach(function (item) { if (!item.nome) item.nome = nomeLivre(item.tipo); });

  function nomeLivre(tipo) {
    var prefixo = PREFIXOS[tipo] || (NOME_VALIDO.test(tipo || '') ? tipo : 'Item'), n = 1;
    var usados = {};
    itens.forEach(function (i) { if (i.nome) usados[i.nome] = true; });
    while (usados[prefixo + n]) n++;
    return prefixo + n;
  }
  function temScript(obj) {
    for (var k in obj || {}) if (String(obj[k]).trim()) return true;
    return false;
  }

  // ------------------------------------------------------------ utilidades
  function encaixar(v) { return caixaGrade.checked ? Math.round(v / 10) * 10 : Math.round(v); }
  function porId(id) { for (var i = 0; i < itens.length; i++) if (itens[i].id === id) return itens[i]; return null; }
  function limitar(item) {
    item.w = Math.max(4, Math.min(item.w, tela.largura));
    item.h = Math.max(4, Math.min(item.h, tela.altura));
    item.x = Math.max(0, Math.min(item.x, tela.largura - item.w));
    item.y = Math.max(0, Math.min(item.y, tela.altura - item.h));
  }
  function registrar() {
    historico.push(JSON.stringify(itens));
    if (historico.length > 60) historico.shift();
    marcarSujo();
  }
  function marcarSujo() {
    sujo = true;
    estadoSalvo.textContent = 'Alterações não salvas';
    estadoSalvo.className = 'pendente';
  }
  function desfazer() {
    if (!historico.length) return;
    itens = JSON.parse(historico.pop());
    if (!porId(selecionado)) selecionado = null;
    marcarSujo();
    desenhar();
    painel();
  }

  // --------------------------------------------------------------- desenho
  function aplicarZoom() {
    palco.style.width = tela.largura + 'px';
    palco.style.height = tela.altura + 'px';
    Widgets.fundoTela(palco, tela);
    palco.style.transform = 'scale(' + zoom + ')';
    moldura.style.width = tela.largura * zoom + 'px';
    moldura.style.height = tela.altura * zoom + 'px';
  }

  function posicionar(caixa, item) {
    caixa.style.left = item.x + 'px';
    caixa.style.top = item.y + 'px';
    caixa.style.width = item.w + 'px';
    caixa.style.height = item.h + 'px';
  }

  function montarItem(item) {
    var caixa = document.createElement('div');
    caixa.className = 'ed-item' + (item.id === selecionado ? ' sel' : '');
    caixa.dataset.id = item.id;
    posicionar(caixa, item);
    var conteudo = document.createElement('div');
    conteudo.className = 'conteudo-item';
    if (modoClasse) {
      var ef = Widgets.pecaEfetiva(item, propriedades, simulacao);
      var e = Widgets.criar(ef.peca, null);
      if (ef.estado) Widgets.atualizar(e, ef.peca, ef.estado);
      conteudo.appendChild(e);
      var esp = ef.esp, t = [];
      if (esp.mover_x || esp.mover_y) t.push('translate(' + (Number(esp.mover_x) || 0) + 'px,' + (Number(esp.mover_y) || 0) + 'px)');
      if (Number(esp.rotacao)) t.push('rotate(' + Number(esp.rotacao) + 'deg)');
      conteudo.style.transform = t.join(' ');
      conteudo.style.opacity = esp.visivel ? Math.max(0, Math.min(1, Number(esp.opacidade))) : 0.18;
      conteudo.style.animation = esp.piscar ? 'sv-piscar 1s steps(1) infinite' : '';
      e.style.animation = esp.girar ? 'sv-girar 2s linear infinite' : '';
      if (!esp.visivel) caixa.classList.add('oculto');
    } else {
      conteudo.appendChild(Widgets.criar(item, null));
    }
    var capa = document.createElement('div');
    capa.className = 'capa';
    var alca = document.createElement('div');
    alca.className = 'alca';
    caixa.appendChild(conteudo);
    caixa.appendChild(capa);
    caixa.appendChild(alca);
    return caixa;
  }

  function desenhar() {
    palco.innerHTML = '';
    itens.forEach(function (item) { palco.appendChild(montarItem(item)); });
  }

  function redesenharItem(item) {
    var antigo = palco.querySelector('[data-id="' + item.id + '"]');
    var novo = montarItem(item);
    if (antigo) palco.replaceChild(novo, antigo); else palco.appendChild(novo);
  }

  function selecionar(id) {
    selecionado = id;
    Array.prototype.forEach.call(palco.children, function (c) { c.classList.toggle('sel', c.dataset.id === id); });
    painel();
  }

  // ------------------------------------------------------ operacoes de item
  function adicionar(tipo, x, y, classe) {
    registrar();
    var item = classe ? Widgets.novoObjeto(classe) : Widgets.novo(tipo);
    item.id = 'i' + (proximoId++);
    item.nome = nomeLivre(classe || tipo);
    if (x === undefined) {
      x = (area.scrollLeft + area.clientWidth / 2 - 30) / zoom - item.w / 2;
      y = (area.scrollTop + area.clientHeight / 2 - 30) / zoom - item.h / 2;
    }
    item.x = encaixar(x);
    item.y = encaixar(y);
    limitar(item);
    itens.push(item);
    palco.appendChild(montarItem(item));
    selecionar(item.id);
  }
  function excluir() {
    if (!porId(selecionado)) return;
    registrar();
    itens = itens.filter(function (i) { return i.id !== selecionado; });
    selecionado = null;
    desenhar();
    painel();
  }
  function duplicar() {
    var item = porId(selecionado);
    if (!item) return;
    registrar();
    var copia = JSON.parse(JSON.stringify(item));
    copia.id = 'i' + (proximoId++);
    copia.nome = nomeLivre(copia.tipo === 'objeto' ? copia.classe : copia.tipo);
    copia.x += 20;
    copia.y += 20;
    limitar(copia);
    itens.push(copia);
    palco.appendChild(montarItem(copia));
    selecionar(copia.id);
  }
  function reordenar(paraFrente) {
    var item = porId(selecionado);
    if (!item) return;
    registrar();
    itens = itens.filter(function (i) { return i !== item; });
    if (paraFrente) itens.push(item); else itens.unshift(item);
    desenhar();
  }

  // ------------------------------------------------- painel de propriedades
  function criar(tag, atributos, texto) {
    var e = document.createElement(tag);
    for (var k in atributos || {}) e.setAttribute(k, atributos[k]);
    if (texto !== undefined) e.textContent = texto;
    return e;
  }

  var SVGNS = 'http://www.w3.org/2000/svg';
  function icone(id, classe) {
    var svg = document.createElementNS(SVGNS, 'svg');
    svg.setAttribute('class', 'ic' + (classe ? ' ' + classe : ''));
    svg.setAttribute('aria-hidden', 'true');
    var use = document.createElementNS(SVGNS, 'use');
    use.setAttribute('href', '#' + id);
    svg.appendChild(use);
    return svg;
  }
  function iconeItem(tipo) {
    return document.getElementById('w-' + tipo) ? 'w-' + tipo : (tipo === 'imagem' ? 'i-imagem' : 'w-retangulo');
  }

  /* linha do inspetor: rotulo a esquerda, controle a direita */
  function campo(item, def, aoMudar) {
    var linha = criar('div', { 'class': 'p' });
    var rotulo = criar('label', {}, def.r);
    var ctl = criar('div', { 'class': 'ctl' });
    var valor = item[def.c];
    var entrada;
    var alterou = false;
    var idCampo = 'p-' + def.c;
    rotulo.setAttribute('for', idCampo);
    linha.appendChild(rotulo);
    linha.appendChild(ctl);
    linha._ctl = ctl;
    function gravar(novo) {
      if (!alterou) { registrar(); alterou = true; }
      item[def.c] = novo;
      aoMudar();
    }

    if (def.t === 'bool') {
      linha.className = 'p p-bool';
      var chave = criar('label', { 'class': 'chave' });
      entrada = criar('input', { type: 'checkbox', id: idCampo });
      entrada.checked = !!valor;
      entrada.addEventListener('change', function () { gravar(entrada.checked); });
      chave.appendChild(entrada);
      chave.appendChild(criar('span'));
      ctl.appendChild(chave);
      return linha;
    }

    if (def.t === 'select' || def.t === 'tag' || def.t === 'tela' || def.t === 'imagem') {
      entrada = criar('select', { id: idCampo });
      var opcoes = def.ops || [];
      if (def.t === 'tag' && modoClasse) {
        rotulo.textContent = def.r.replace(/^Tag/, 'Propriedade');
        opcoes = [['', '(nenhuma)']].concat(propriedades.map(function (p) { return [p.nome, p.nome + '  [' + p.tipo + ']']; }));
      } else if (def.t === 'tag') {
        opcoes = [['', def.vazio || '(nenhuma)']];
        // tela usada como janela de uma classe: propriedades do objeto que abriu a janela
        var clsJanela = dados.janela_classe && Widgets.classes[dados.janela_classe];
        if (clsJanela) {
          opcoes.push(['__grupo', 'Propriedades do objeto ' + clsJanela.nome]);
          clsJanela.propriedades.forEach(function (p) { opcoes.push(['@' + p.nome, '@' + p.nome + '  [' + p.tipo + ']']); });
          opcoes.push(['__grupo', 'Tags do projeto']);
        }
        opcoes = opcoes.concat(dados.tags.map(function (t) { return [t.nome, t.nome + '  [' + t.tipo + ']']; }));
      }
      if (def.t === 'tela') opcoes = [['', '(nenhuma)']].concat(dados.telas.map(function (n) { return [n, n]; }));
      if (def.t === 'imagem') opcoes = [['', '(nenhuma)']].concat(dados.imagens.map(function (n) { return [n, n]; }));
      var existe = false, grupo = entrada;
      opcoes.forEach(function (o) {
        if (o[0] === '__grupo') { grupo = criar('optgroup', { label: o[1] }); entrada.appendChild(grupo); return; }
        var op = criar('option', { value: o[0] }, o[1]);
        if (o[0] === valor) { op.selected = true; existe = true; }
        grupo.appendChild(op);
      });
      ctl.appendChild(entrada);
      if (!existe && valor) {
        var orfa = criar('option', { value: valor }, valor + ' (inexistente)');
        orfa.selected = true;
        entrada.appendChild(orfa);
        entrada.classList.add('invalido');
        linha.appendChild(criar('div', { 'class': 'alerta' }, def.t === 'tag' ? (modoClasse || String(valor).charAt(0) === '@' ? 'Esta propriedade não existe na classe desta janela.' : 'Esta tag não existe no projeto.') :
          def.t === 'imagem' ? 'Esta imagem não existe no projeto.' : 'Esta tela não existe no projeto.'));
      }
      if (def.t === 'imagem' && !dados.imagens.length) {
        linha.appendChild(criar('div', { 'class': 'alerta' }, 'Nenhuma imagem no projeto. Importe na seção Imagens do projeto.'));
      }
      entrada.addEventListener('change', function () { gravar(entrada.value); });
      return linha;
    }

    if (def.t === 'cor' || def.t === 'corop') {
      linha.className = 'p p-cor';
      var amostra = criar('label', { 'class': 'amostra', title: 'Escolher cor' });
      entrada = criar('input', { type: 'color', id: idCampo });
      entrada.value = valor || '#000000';
      amostra.appendChild(entrada);
      var hexa = criar('input', { type: 'text', 'class': 'hexa', maxlength: '7', spellcheck: 'false', 'aria-label': def.r + ' (hexadecimal)' });
      var sem = null;
      function mostrar() {
        var vazio = !item[def.c];
        hexa.value = vazio ? '' : item[def.c];
        hexa.placeholder = vazio ? 'transparente' : '';
        amostra.classList.toggle('vazia', vazio);
        amostra.style.setProperty('--cor', vazio ? 'transparent' : item[def.c]);
      }
      entrada.addEventListener('input', function () { if (sem) sem.checked = false; gravar(entrada.value); mostrar(); });
      hexa.addEventListener('change', function () {
        var v = hexa.value.trim();
        if (/^#?[0-9a-fA-F]{6}$/.test(v)) {
          v = (v[0] === '#' ? v : '#' + v).toLowerCase();
          entrada.value = v; if (sem) sem.checked = false; gravar(v);
        } else if (!v && def.t === 'corop') { if (sem) sem.checked = true; gravar(''); }
        mostrar();
      });
      ctl.appendChild(amostra);
      ctl.appendChild(hexa);
      if (def.t === 'corop') {
        var rot = criar('label', { 'class': 'transparente', title: 'Sem cor (transparente)' });
        sem = criar('input', { type: 'checkbox' });
        sem.checked = !valor;
        sem.addEventListener('change', function () { gravar(sem.checked ? '' : entrada.value); mostrar(); });
        rot.appendChild(sem);
        rot.appendChild(document.createTextNode('nenhuma'));
        ctl.appendChild(rot);
      }
      mostrar();
      return linha;
    }

    if (def.t === 'numero') {
      entrada = criar('input', { type: 'number', step: 'any', id: idCampo, 'class': 'num' });
      entrada.value = valor;
      entrada.addEventListener('input', function () { var n = parseFloat(entrada.value); gravar(isNaN(n) ? 0 : n); });
    } else {
      entrada = criar('input', { type: 'text', id: idCampo });
      entrada.value = valor === undefined ? '' : valor;
      entrada.addEventListener('input', function () { gravar(entrada.value); });
    }
    ctl.appendChild(entrada);
    return linha;
  }

  /* agrupamento das propriedades no inspetor */
  var GRUPOS = ['Dados', 'Penas', 'Texto', 'Aparência', 'Posição e tamanho'];
  var DADOS = { acao: 1, valor: 1, minimo: 1, maximo: 1, janela: 1, escala_auto: 1, usar_banco: 1, casas: 1, unidade: 1,
                invertido: 1, imagem_ligado: 1, mostrar_valor: 1 };
  var TEXTO = { texto: 1, titulo: 1, tamanho: 1, negrito: 1, alinhamento: 1 };
  var gruposFechados = {};
  try { gruposFechados = JSON.parse(localStorage.getItem('ed-grupos-fechados') || '{}'); } catch (e) { /* sem storage */ }

  function grupoDe(item, def) {
    if (item.tipo === 'grafico' && /^(tag[234]?|cor[234]?)$/.test(def.c)) return 'Penas';
    if (def.t === 'tag' || def.t === 'tela' || DADOS[def.c]) return 'Dados';
    if (TEXTO[def.c]) return 'Texto';
    return 'Aparência';
  }

  function secao(titulo, filhos) {
    var d = criar('details', { 'class': 'grupo' });
    if (!gruposFechados[titulo]) d.open = true;
    var s = criar('summary');
    s.appendChild(icone('i-seta', 'seta'));
    s.appendChild(document.createTextNode(titulo));
    d.appendChild(s);
    var corpo = criar('div', { 'class': 'grupo-corpo' });
    filhos.forEach(function (f) { corpo.appendChild(f); });
    d.appendChild(corpo);
    d.addEventListener('toggle', function () {
      if (d.open) delete gruposFechados[titulo]; else gruposFechados[titulo] = 1;
      try { localStorage.setItem('ed-grupos-fechados', JSON.stringify(gruposFechados)); } catch (e) { /* ok */ }
    });
    return d;
  }

  // nivel de acesso dos comandos (usuarios do supervisorio)
  var TIPOS_COM_NIVEL = { botao: 1, entrada: 1, navegacao: 1, objeto: 1 };
  var NIVEIS = ['Livre (sem login)', '1 · Operador', '2', '3', '4', '5 · Supervisor', '6', '7', '8 · Manutenção', '9 · Administrador'];
  function secaoNivel(item) {
    var linha = criar('div', { 'class': 'p p-nivel' });
    linha.appendChild(criar('label', {}, 'Nível mínimo'));
    var ctl = criar('div', { 'class': 'ctl' });
    var sel = criar('select');
    NIVEIS.forEach(function (rotulo, n) {
      var o = criar('option', { value: String(n) }, n ? 'Nível ' + rotulo : rotulo);
      if ((parseInt(item.nivel, 10) || 0) === n) o.selected = true;
      sel.appendChild(o);
    });
    sel.addEventListener('change', function () {
      registrar();
      var n = parseInt(sel.value, 10) || 0;
      if (n) item.nivel = n; else delete item.nivel;

    });
    ctl.appendChild(sel);
    linha.appendChild(ctl);
    var dica = criar('p', { 'class': 'dica-insp' }, item.tipo === 'objeto'
      ? 'Quem não tiver este nível não abre a janela de comandos do objeto.'
      : item.tipo === 'navegacao' ? 'Quem não tiver este nível não usa este botão.'
      : 'Quem não tiver este nível vê o comando com cadeado; o servidor também recusa a escrita.');
    return secao('Acesso', [linha, dica]);
  }

  function urlAjuda() { var a = document.getElementById('ajuda'); return a ? a.href.split('#')[0] : '/ajuda/'; }

  function cabecalho(iconeId, tipo, conteudo) {
    var c = criar('div', { 'class': 'insp-cabeca' });
    var ic = criar('span', { 'class': 'insp-icone' });
    ic.appendChild(icone(iconeId));
    c.appendChild(ic);
    var txt = criar('div', { 'class': 'insp-txt' });
    txt.appendChild(criar('div', { 'class': 'insp-tipo' }, tipo));
    txt.appendChild(conteudo);
    c.appendChild(txt);
    return c;
  }

  function painel() {
    props.innerHTML = '';
    var item = porId(selecionado);
    if (modoClasse && !item) { painelClasse(); return; }
    if (!item) {
      props.appendChild(cabecalho('i-tela', 'Tela', criar('div', { 'class': 'insp-nome' }, tela.nome)));
      var fatos = criar('dl', { 'class': 'fatos' });
      [['Tamanho', tela.largura + ' × ' + tela.altura + ' px'], ['Itens', String(itens.length)]].forEach(function (f) {
        fatos.appendChild(criar('dt', {}, f[0])); fatos.appendChild(criar('dd', {}, f[1]));
      });
      props.appendChild(fatos);
      props.appendChild(botaoScript(tela.scripts, eventos.tela, 'Tela ' + tela.nome, null));
      if (!dados.tags.length) props.appendChild(criar('div', { 'class': 'alerta bloco' }, 'O projeto ainda não tem tags. Cadastre as tags para ligar os itens ao CLP.'));
      if (itens.length) {
        var lista = criar('ul', { 'class': 'arvore' });
        itens.slice().reverse().forEach(function (i) {
          var li = criar('li');
          var b = criar('button', { type: 'button' });
          b.appendChild(icone(iconeItem(i.tipo)));
          b.appendChild(criar('span', {}, i.nome || i.tipo));
          var tags = (Widgets.tagsDoItem ? Widgets.tagsDoItem(i) : (i.tag ? [i.tag] : []));
          if (tags.length) b.appendChild(criar('small', {}, tags.join(', ')));
          b.addEventListener('click', function () { selecionar(i.id); });
          li.appendChild(b);
          lista.appendChild(li);
        });
        props.appendChild(secao('Itens da tela', [lista]));
      } else {
        props.appendChild(criar('p', { 'class': 'sem' }, 'Tela vazia. Clique num item da paleta para adicioná-lo.'));
      }
      return;
    }
    var def = Widgets.tipos[item.tipo];
    var cls = item.tipo === 'objeto' ? Widgets.classes[item.classe] : null;
    var cab = cabecalho(iconeItem(item.tipo), cls ? 'Objeto ' + item.classe : (modoClasse ? 'Peça · ' : '') + def.nome, campoNome(item));
    var linkAjuda = criar('a', { 'class': 'insp-ajuda', href: urlAjuda() + '#' + (item.tipo === 'objeto' ? 'classe-objeto' : 'item-' + item.tipo),
      target: '_blank', rel: 'noopener', title: 'Ajuda sobre ' + (cls ? 'objetos de classe' : def.nome) });
    linkAjuda.appendChild(icone('i-ajuda'));
    cab.appendChild(linkAjuda);
    props.appendChild(cab);
    if (!modoClasse) props.appendChild(botaoScript(item.scripts || {}, item.tipo === 'entrada' ? eventos.entrada : eventos.item, item.nome, item));
    var redesenhar = function () { limitar(item); redesenharItem(item); };
    if (item.tipo === 'objeto') props.appendChild(secaoObjeto(item, cls, redesenhar));

    var porGrupo = {};
    var penas = {};
    def.props.forEach(function (p) {
      var g = grupoDe(item, p);
      if (g === 'Penas') {
        var n = (p.c.match(/\d$/) || ['1'])[0];
        var linha = campo(item, p, redesenhar);
        if (p.t === 'tag') {
          linha.querySelector('label').textContent = 'Pena ' + n;
          penas[n] = linha;
          (porGrupo[g] = porGrupo[g] || []).push(linha);
        } else if (penas[n]) {  // a cor vai na mesma linha da tag
          var amostra = linha.querySelector('.amostra');
          amostra.classList.add('compacta');
          penas[n]._ctl.insertBefore(amostra, penas[n]._ctl.firstChild);
          penas[n].classList.add('p-pena');
        }
        return;
      }
      (porGrupo[g] = porGrupo[g] || []).push(campo(item, p, redesenhar));
    });
    GRUPOS.forEach(function (g) { if (porGrupo[g]) props.appendChild(secao(g, porGrupo[g])); });
    if (!modoClasse && TIPOS_COM_NIVEL[item.tipo]) props.appendChild(secaoNivel(item));

    var grade = criar('div', { 'class': 'xywh' });
    [['x', 'X'], ['y', 'Y'], ['w', 'L'], ['h', 'A']].forEach(function (g) {
      var caixa = criar('label', { 'class': 'eixo', title: { x: 'Posição X', y: 'Posição Y', w: 'Largura', h: 'Altura' }[g[0]] });
      caixa.appendChild(criar('span', {}, g[1]));
      var n = criar('input', { type: 'number', step: '1' });
      n.value = item[g[0]];
      var alterou = false;
      n.addEventListener('input', function () {
        var v = parseFloat(n.value);
        if (isNaN(v)) return;
        if (!alterou) { registrar(); alterou = true; }
        item[g[0]] = v; redesenhar();
      });
      caixa.appendChild(n);
      grade.appendChild(caixa);
    });
    props.appendChild(secao('Posição e tamanho', [grade]));
    if (modoClasse) props.appendChild(secaoAnimacoes(item));

    var acoes = criar('div', { 'class': 'insp-acoes' });
    [['i-copiar', 'Duplicar (Ctrl+D)', duplicar], ['i-frente', 'Trazer para a frente', function () { reordenar(true); }],
     ['i-tras', 'Enviar para trás', function () { reordenar(false); }]].forEach(function (a) {
      var b = criar('button', { 'class': 'btn icone', type: 'button', title: a[1], 'aria-label': a[1] });
      b.appendChild(icone(a[0]));
      b.addEventListener('click', a[2]);
      acoes.appendChild(b);
    });
    acoes.appendChild(criar('span', { 'class': 'espaco' }));
    var apagar = criar('button', { 'class': 'btn mini perigo', type: 'button', title: 'Excluir (Del)' });
    apagar.appendChild(icone('i-lixo'));
    apagar.appendChild(document.createTextNode('Excluir'));
    apagar.addEventListener('click', excluir);
    acoes.appendChild(apagar);
    props.appendChild(acoes);
  }

  // ------------------------------------------------ classes de objetos
  /* controle de valor conforme o tipo: bool / numero / texto / cor / select / imagem */
  function controleValor(tipo, valor, aoMudar, opcoes) {
    var e;
    if (tipo === 'bool') {
      e = criar('select');
      [['true', 'Sim / ligado'], ['false', 'Não / desligado']].forEach(function (o) {
        var op = criar('option', { value: o[0] }, o[1]);
        op.selected = String(valor === true || valor === 'true' || valor === 1 || valor === '1') === o[0];
        e.appendChild(op);
      });
      e.addEventListener('change', function () { aoMudar(e.value === 'true'); });
      return e;
    }
    if (tipo === 'select' || tipo === 'imagem') {
      e = criar('select');
      (opcoes || []).forEach(function (o) {
        var op = criar('option', { value: o[0] }, o[1]);
        op.selected = String(valor) === String(o[0]);
        e.appendChild(op);
      });
      e.addEventListener('change', function () { aoMudar(e.value); });
      return e;
    }
    if (tipo === 'cor') {
      var caixa = criar('span', { 'class': 'ctl' });
      var amostra = criar('label', { 'class': 'amostra compacta' });
      var c = criar('input', { type: 'color' });
      c.value = /^#[0-9a-f]{6}$/i.test(valor) ? valor : '#000000';
      amostra.style.setProperty('--cor', valor || 'transparent');
      amostra.appendChild(c);
      var hexa = criar('input', { type: 'text', 'class': 'hexa', maxlength: '7', spellcheck: 'false' });
      hexa.value = valor || '';
      hexa.placeholder = 'transparente';
      c.addEventListener('input', function () { hexa.value = c.value; amostra.style.setProperty('--cor', c.value); aoMudar(c.value); });
      hexa.addEventListener('change', function () {
        var v = hexa.value.trim();
        if (v && !/^#?[0-9a-fA-F]{6}$/.test(v)) { hexa.value = valor || ''; return; }
        if (v && v[0] !== '#') v = '#' + v;
        v = v.toLowerCase(); hexa.value = v; valor = v;
        if (v) c.value = v;
        amostra.style.setProperty('--cor', v || 'transparent');
        aoMudar(v);
      });
      caixa.appendChild(amostra);
      caixa.appendChild(hexa);
      return caixa;
    }
    e = criar('input', { type: tipo === 'numero' ? 'number' : 'text', step: 'any' });
    if (tipo === 'numero') e.className = 'num';
    e.value = valor === undefined || valor === null ? '' : valor;
    e.addEventListener('input', function () { aoMudar(tipo === 'numero' ? (parseFloat(e.value) || 0) : e.value); });
    return e;
  }
  function linhaRotulo(texto, controle, classe) {
    var l = criar('div', { 'class': 'p' + (classe ? ' ' + classe : '') });
    l.appendChild(criar('label', {}, texto));
    var ctl = criar('div', { 'class': 'ctl' });
    ctl.appendChild(controle);
    l.appendChild(ctl);
    return l;
  }
  function desenharTudoClasse() { desenhar(); }

  /* painel do modo classe sem peca selecionada: propriedades, simulacao e lista de pecas */
  function painelClasse() {
    props.appendChild(cabecalho('i-classe', 'Classe de objeto', criar('div', { 'class': 'insp-nome' }, tela.nome)));
    var fatos = criar('dl', { 'class': 'fatos' });
    [['Tamanho', tela.largura + ' × ' + tela.altura + ' px'], ['Peças', String(itens.length)],
     ['Usos nas telas', String(dados.instancias || 0)]].forEach(function (f) {
      fatos.appendChild(criar('dt', {}, f[0])); fatos.appendChild(criar('dd', {}, f[1]));
    });
    props.appendChild(fatos);

    // propriedades
    var lista = criar('div', { 'class': 'lista-props' });
    propriedades.forEach(function (p, i) {
      var card = criar('div', { 'class': 'prop-card' });
      var topo = criar('div', { 'class': 'prop-topo' });
      var nome = criar('input', { type: 'text', 'class': 'prop-nome', value: p.nome, spellcheck: 'false', maxlength: '40', 'aria-label': 'Nome da propriedade' });
      var tipo = criar('select', { 'aria-label': 'Tipo' });
      [['bool', 'Ligado/desl.'], ['numero', 'Número'], ['texto', 'Texto']].forEach(function (o) {
        var op = criar('option', { value: o[0] }, o[1]); op.selected = p.tipo === o[0]; tipo.appendChild(op);
      });
      var apagar = criar('button', { type: 'button', 'class': 'btn icone mini-icone', title: 'Remover propriedade' });
      apagar.appendChild(icone('i-lixo'));
      topo.appendChild(nome); topo.appendChild(tipo); topo.appendChild(apagar);
      card.appendChild(topo);
      card.appendChild(linhaRotulo('Valor padrão', controleValor(p.tipo, p.padrao, function (v) { marcarSujo(); p.padrao = v; desenharTudoClasse(); })));
      var aviso = criar('div', { 'class': 'alerta' });
      card.appendChild(aviso);
      nome.addEventListener('change', function () {
        var novo = nome.value.trim();
        var repetido = propriedades.some(function (o) { return o !== p && o.nome === novo; });
        if (!NOME_VALIDO.test(novo) || repetido) {
          aviso.textContent = repetido ? 'Já existe uma propriedade com este nome.' : 'Use letras, números e _, começando por letra.';
          nome.value = p.nome; return;
        }
        aviso.textContent = '';
        if (novo === p.nome) return;
        registrar();
        // renomeia nas pecas e animacoes
        itens.forEach(function (peca) {
          if (peca.tag === p.nome) peca.tag = novo;
          (peca.animacoes || []).forEach(function (a) { if (a.prop === p.nome) a.prop = novo; });
        });
        if (p.nome in simulacao) { simulacao[novo] = simulacao[p.nome]; delete simulacao[p.nome]; }
        p.nome = novo;
        desenharTudoClasse(); painel();
      });
      tipo.addEventListener('change', function () {
        registrar(); p.tipo = tipo.value;
        p.padrao = p.tipo === 'bool' ? false : p.tipo === 'numero' ? 0 : '';
        delete simulacao[p.nome];
        desenharTudoClasse(); painel();
      });
      apagar.addEventListener('click', function () {
        var usos = itens.filter(function (peca) {
          return peca.tag === p.nome || (peca.animacoes || []).some(function (a) { return a.prop === p.nome; });
        }).length;
        if (usos && !confirm('A propriedade "' + p.nome + '" é usada em ' + usos + ' peça(s). As animações dela serão removidas. Continuar?')) return;
        registrar();
        propriedades.splice(i, 1);
        itens.forEach(function (peca) {
          if (peca.tag === p.nome) peca.tag = '';
          if (peca.animacoes) peca.animacoes = peca.animacoes.filter(function (a) { return a.prop !== p.nome; });
        });
        delete simulacao[p.nome];
        desenharTudoClasse(); painel();
      });
      lista.appendChild(card);
    });
    var nova = criar('button', { type: 'button', 'class': 'btn mini adicionar' });
    nova.appendChild(icone('i-mais'));
    nova.appendChild(document.createTextNode('Nova propriedade'));
    nova.addEventListener('click', function () {
      registrar();
      var base = propriedades.length ? 'propriedade' : 'ligado', n = 1, nome = base;
      while (propriedades.some(function (o) { return o.nome === nome; })) nome = base + (++n);
      propriedades.push({ nome: nome, tipo: 'bool', padrao: false, descricao: '' });
      painel();
      var campos = props.querySelectorAll('.prop-nome');
      if (campos.length) { campos[campos.length - 1].focus(); campos[campos.length - 1].select(); }
    });
    var corpoProps = [lista, nova];
    if (!propriedades.length) corpoProps.unshift(criar('p', { 'class': 'dica-insp' },
      'Crie as propriedades do objeto (ex.: ligado, desligado, manutencao). Nas telas, cada uma é ligada a uma tag ou recebe um valor fixo.'));
    props.appendChild(secao('Propriedades da classe', corpoProps));

    // simulacao
    if (propriedades.length) {
      var sim = [];
      propriedades.forEach(function (p) {
        var atual = simulacao[p.nome];
        var falhou = atual && atual.q;
        var ctl = controleValor(p.tipo, falhou ? p.padrao : (atual !== undefined ? atual : p.padrao), function (v) { simulacao[p.nome] = v; desenharTudoClasse(); });
        sim.push(linhaRotulo(p.nome, ctl));
      });
      var restaurar = criar('button', { type: 'button', 'class': 'btn mini' }, 'Voltar aos padrões');
      restaurar.addEventListener('click', function () { simulacao = {}; desenharTudoClasse(); painel(); });
      sim.push(restaurar);
      sim.unshift(criar('p', { 'class': 'dica-insp' }, 'Mude os valores para ver as animações no desenho. Não é salvo.'));
      props.appendChild(secao('Simular', sim));
    }

    // pecas
    if (itens.length) {
      var arv = criar('ul', { 'class': 'arvore' });
      itens.slice().reverse().forEach(function (i) {
        var li = criar('li'), b = criar('button', { type: 'button' });
        b.appendChild(icone(iconeItem(i.tipo)));
        b.appendChild(criar('span', {}, i.nome || i.tipo));
        var n = (i.animacoes || []).length;
        if (n) b.appendChild(criar('small', {}, n + ' animação' + (n > 1 ? 'ões' : '')));
        b.addEventListener('click', function () { selecionar(i.id); });
        li.appendChild(b); arv.appendChild(li);
      });
      props.appendChild(secao('Peças', [arv]));
    } else {
      props.appendChild(criar('p', { 'class': 'sem' }, 'Desenhe o objeto com as peças da paleta (formas, retângulos, textos, imagens...).'));
    }
    props.appendChild(criar('p', { 'class': 'dica-insp rodape-dica' },
      'Dica: escreva {nome_da_propriedade} num texto para mostrar o valor dela, ex.: "{vazao:1} m³/h".'));
  }

  /* inspetor de um objeto (instancia de classe) na tela: liga cada propriedade a uma tag ou valor fixo */
  function secaoObjeto(item, cls, redesenhar) {
    var filhos = [];
    if (!cls) {
      filhos.push(criar('div', { 'class': 'alerta' }, 'A classe "' + item.classe + '" não existe mais no projeto.'));
      return secao('Propriedades do objeto', filhos);
    }
    if (!cls.propriedades.length) filhos.push(criar('p', { 'class': 'dica-insp' }, 'Esta classe não tem propriedades.'));
    cls.propriedades.forEach(function (p) {
      if (!('val_' + p.nome in item)) item['val_' + p.nome] = p.padrao;
      if (!('tag_' + p.nome in item)) item['tag_' + p.nome] = '';
      var bloco = criar('div', { 'class': 'prop-ligacao' });
      var linhaTag = campo(item, { c: 'tag_' + p.nome, r: p.nome, t: 'tag', vazio: '(valor fixo)' }, function () { redesenhar(); painel(); });
      linhaTag.title = p.descricao || ('Propriedade ' + p.nome + ' (' + p.tipo + ')');
      bloco.appendChild(linhaTag);
      if (!item['tag_' + p.nome]) {
        var alterou = false;
        bloco.appendChild(linhaRotulo('valor fixo', controleValor(p.tipo, item['val_' + p.nome], function (v) {
          if (!alterou) { registrar(); alterou = true; }
          item['val_' + p.nome] = v; redesenhar();
        }), 'p-fixo'));
      }
      filhos.push(bloco);
    });
    if (dados.url_classes && dados.url_classes[item.classe]) {
      var abrir = criar('a', { 'class': 'btn mini', href: dados.url_classes[item.classe] });
      abrir.appendChild(icone('i-classe'));
      abrir.appendChild(document.createTextNode('Editar a classe ' + item.classe));
      abrir.addEventListener('click', function (ev) {
        if (!sujo) return;
        ev.preventDefault();
        salvar().then(function (ok) { if (ok) location.href = abrir.href; });
      });
      filhos.push(abrir);
    }
    return secao('Propriedades de ' + item.classe, filhos);
  }

  /* regras de animacao de uma peca (modo classe) */
  function secaoAnimacoes(peca) {
    var defPeca = Widgets.tipos[peca.tipo];
    var atributos = defPeca.props.filter(function (p) { return p.t !== 'tag' && p.t !== 'tela'; })
      .map(function (p) { return [p.c, p.r, p.t, p.ops]; })
      .concat(Widgets.ESPECIAIS.map(function (e) { return [e[0], e[1], e[2]]; }));
    function infoAttr(c) { return atributos.filter(function (a) { return a[0] === c; })[0] || atributos[0]; }
    var filhos = [];
    var regras = peca.animacoes || [];
    if (!propriedades.length) {
      filhos.push(criar('p', { 'class': 'dica-insp' }, 'Crie primeiro as propriedades da classe (clique fora das peças).'));
      return secao('Animações', filhos);
    }
    regras.forEach(function (regra, i) {
      var card = criar('div', { 'class': 'regra' });
      var cab = criar('div', { 'class': 'regra-cab' });
      cab.appendChild(criar('span', { 'class': 'regra-n' }, String(i + 1)));
      cab.appendChild(criar('span', {}, 'Quando'));
      var prop = criar('select', { 'aria-label': 'Propriedade' });
      propriedades.forEach(function (p) { var op = criar('option', { value: p.nome }, p.nome); op.selected = regra.prop === p.nome; prop.appendChild(op); });
      if (!propriedades.some(function (p) { return p.nome === regra.prop; })) regra.prop = propriedades[0].nome;
      cab.appendChild(prop);
      var apagar = criar('button', { type: 'button', 'class': 'btn icone mini-icone', title: 'Remover animação' });
      apagar.appendChild(icone('i-lixo'));
      cab.appendChild(apagar);
      card.appendChild(cab);

      var cond = criar('div', { 'class': 'regra-linha' });
      var op = criar('select', { 'aria-label': 'Condição' });
      Widgets.OPERADORES.forEach(function (o) { var x = criar('option', { value: o[0] }, o[1]); x.selected = regra.op === o[0]; op.appendChild(x); });
      cond.appendChild(op);
      var comparar = criar('input', { type: 'text', 'class': 'regra-valor', placeholder: 'valor', value: regra.valor || '' });
      comparar.hidden = ['ligado', 'desligado', 'falha'].indexOf(regra.op) >= 0;
      cond.appendChild(comparar);
      card.appendChild(cond);

      var efeito = criar('div', { 'class': 'regra-linha' });
      efeito.appendChild(criar('span', { 'class': 'seta-regra' }, '→'));
      var attr = criar('select', { 'aria-label': 'O que muda' });
      var grupoProp = criar('optgroup', { label: 'Propriedade da peça' }), grupoEsp = criar('optgroup', { label: 'Efeito' });
      atributos.forEach(function (a) {
        var x = criar('option', { value: a[0] }, a[1]); x.selected = regra.attr === a[0];
        (a[0].charAt(0) === '_' ? grupoEsp : grupoProp).appendChild(x);
      });
      attr.appendChild(grupoProp); attr.appendChild(grupoEsp);
      efeito.appendChild(attr);
      card.appendChild(efeito);

      var resultado = criar('div', { 'class': 'regra-linha regra-res' });
      function montarResultado() {
        resultado.innerHTML = '';
        resultado.appendChild(criar('span', { 'class': 'seta-regra' }, '='));
        var a = infoAttr(regra.attr), t = a[2], ops = a[3];
        if (t === 'cor' || t === 'corop') t = 'cor';
        if (t === 'imagem') ops = [['', '(nenhuma)']].concat(dados.imagens.map(function (n) { return [n, n]; }));
        if (t === 'texto' && regra.attr === '_') t = 'texto';
        resultado.appendChild(controleValor(t, t === 'bool' ? (regra.res === 'true' || regra.res === true) : regra.res, function (v) {
          mudou(); regra.res = typeof v === 'boolean' ? String(v) : String(v);
        }, ops));
      }
      function padraoResultado() {
        var a = infoAttr(regra.attr);
        if (a[2] === 'bool') return 'true';
        if (a[2] === 'cor' || a[2] === 'corop') return '#2f9e68';
        if (regra.attr === '_opacidade') return '0.5';
        if (regra.attr === '_rotacao') return '90';
        if (a[2] === 'select') return a[3][0][0];
        var v = peca[regra.attr];
        return v === undefined ? '' : String(v);
      }
      card.appendChild(resultado);
      montarResultado();

      var registrado = false;
      function mudou() { if (!registrado) { registrar(); registrado = true; } setTimeout(function () { redesenharItem(peca); }, 0); }
      prop.addEventListener('change', function () { mudou(); regra.prop = prop.value; });
      op.addEventListener('change', function () {
        mudou(); regra.op = op.value;
        comparar.hidden = ['ligado', 'desligado', 'falha'].indexOf(regra.op) >= 0;
      });
      comparar.addEventListener('input', function () { mudou(); regra.valor = comparar.value; });
      attr.addEventListener('change', function () { mudou(); regra.attr = attr.value; regra.res = padraoResultado(); montarResultado(); });
      apagar.addEventListener('click', function () {
        registrar();
        regras.splice(i, 1);
        if (!regras.length) delete peca.animacoes;
        redesenharItem(peca); painel();
      });
      filhos.push(card);
    });
    var add = criar('button', { type: 'button', 'class': 'btn mini adicionar' });
    add.appendChild(icone('i-animar'));
    add.appendChild(document.createTextNode('Adicionar animação'));
    add.addEventListener('click', function () {
      registrar();
      var p0 = propriedades[0];
      var cor = atributos.filter(function (a) { return a[2] === 'cor' || a[2] === 'corop'; })[0];
      var nova = { prop: p0.nome, op: p0.tipo === 'bool' ? 'ligado' : '>', valor: p0.tipo === 'bool' ? '' : '0',
                   attr: cor ? cor[0] : '_visivel', res: cor ? '#2f9e68' : 'true' };
      peca.animacoes = regras.concat([nova]);
      redesenharItem(peca); painel();
    });
    filhos.push(add);
    if (regras.length > 1) filhos.push(criar('p', { 'class': 'dica-insp' }, 'As regras valem de cima para baixo: se duas mudarem a mesma coisa, vale a de baixo.'));
    return secao('Animações' + (regras.length ? ' (' + regras.length + ')' : ''), filhos);
  }

  function campoNome(item) {
    var linha = criar('div', { 'class': 'insp-nome-campo' });
    var entrada = criar('input', { type: 'text', maxlength: '60', 'class': 'insp-nome', title: 'Nome do item (usado nos scripts)',
                                   'aria-label': 'Nome do item', spellcheck: 'false' });
    entrada.value = item.nome || '';
    var aviso = criar('div', { 'class': 'alerta' });
    entrada.addEventListener('change', function () {
      var novo = entrada.value.trim();
      var repetido = itens.some(function (i) { return i !== item && i.nome === novo; });
      if (!NOME_VALIDO.test(novo) || repetido) {
        aviso.textContent = repetido ? 'Ja existe um item com este nome na tela.' : 'Use letras, numeros e _, comecando por letra.';
        entrada.value = item.nome;
        return;
      }
      aviso.textContent = '';
      if (novo !== item.nome) { registrar(); item.nome = novo; }
    });
    linha.appendChild(entrada);
    linha.appendChild(aviso);
    return linha;
  }

  // ------------------------------------------------------------- scripts
  function botaoScript(scripts, lista, titulo, item) {
    var usados = lista.filter(function (e) { return (scripts[e] || '').trim(); });
    var b = criar('button', { 'class': 'botao-script' + (usados.length ? ' com-script' : ''), type: 'button' });
    b.appendChild(icone('i-codigo'));
    var txt = criar('span');
    txt.appendChild(criar('b', {}, item ? 'Script do item' : 'Script da tela'));
    txt.appendChild(criar('i', {}, usados.length ? usados.join(', ') : 'Nenhum evento programado'));
    b.appendChild(txt);
    b.addEventListener('click', function () {
      editarScript(titulo, lista, scripts, usados[0] || lista[0], item, function (novos) {
        registrar();
        if (item) {
          if (temScript(novos)) item.scripts = novos; else delete item.scripts;
        } else tela.scripts = novos;
        painel();
      });
    });
    return b;
  }

  var dlg = null;
  function editarScript(titulo, lista, scripts, inicial, dono, aoGravar) {
    if (!dlg) {
      dlg = criar('div', { 'class': 'dlg-script' });
      dlg.innerHTML = '<div class="caixa"><div class="titulo"><span class="nome"></span><label>Evento <select class="evento"></select></label>' +
        '<button type="button" class="btn mini ab-abrir" title="Pesquisar itens da tela, tags e funcoes (Ctrl+Espaco)">AppBrowser</button>' +
        '<span class="espaco"></span><span class="params"></span></div>' +
        '<textarea class="codigo" spellcheck="false"></textarea><div class="erro"></div>' +
        '<div class="rodape"><span class="ajuda">Python. Disponiveis: Me, Screen, Application, Tags, MsgBox, RGB, print. Tab indenta, Shift+Tab recua, Ctrl+Enter grava.</span>' +
        '<button type="button" class="btn cancelar">Cancelar</button><button type="button" class="btn primario gravar">OK</button></div></div>';
      document.body.appendChild(dlg);
      dlg.querySelector('.cancelar').addEventListener('click', function () { dlg.hidden = true; });
      dlg.querySelector('.gravar').addEventListener('click', function () { dlg._gravar(); });
      dlg.querySelector('.evento').addEventListener('change', function (ev) { dlg._trocar(ev.target.value); });
      dlg.querySelector('.ab-abrir').addEventListener('click', function () { dlg._appbrowser(); });
      dlg.querySelector('textarea').addEventListener('keydown', function (ev) {
        if (ev.key === 'Escape') { dlg.hidden = true; return; }
        if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); dlg._gravar(); return; }
        if (ev.key === ' ' && ev.ctrlKey) { ev.preventDefault(); dlg._appbrowser(); return; }
        if (ev.key !== 'Tab') return;
        ev.preventDefault();
        var t = ev.target, i = t.selectionStart, f = t.selectionEnd, v = t.value;
        if (i === f && !ev.shiftKey) { t.setRangeText('    ', i, f, 'end'); return; }
        var ini = v.lastIndexOf('\n', i - 1) + 1, bloco = v.slice(ini, f);
        t.setRangeText(ev.shiftKey ? bloco.replace(/^ {1,4}/gm, '') : bloco.replace(/^/gm, '    '), ini, f, 'select');
      });
    }
    var buffer = {}, atual = null;
    lista.forEach(function (e) { buffer[e] = scripts[e] || ''; });
    var area = dlg.querySelector('textarea'), seletor = dlg.querySelector('.evento');
    function opcoes() {
      seletor.innerHTML = '';
      lista.forEach(function (e) {
        var op = criar('option', { value: e }, e + (buffer[e].trim() ? '  \u25cf' : ''));
        op.selected = e === atual;
        seletor.appendChild(op);
      });
    }
    dlg._trocar = function (evento) {
      if (atual) buffer[atual] = area.value;
      atual = evento;
      opcoes();
      var params = (dados.eventos.parametros[evento] || []).join(', ');
      dlg.querySelector('.params').textContent = params ? 'Parametros: ' + params : '';
      area.value = buffer[evento];
      area.focus();
    };
    dlg._gravar = function () {
      buffer[atual] = area.value;
      var novos = {};
      lista.forEach(function (e) { var c = buffer[e].replace(/\t/g, '    '); if (c.trim()) novos[e] = c; });
      dlg.hidden = true;
      aoGravar(novos);
    };
    dlg._appbrowser = function () {
      var inicio = area.selectionStart, fim = area.selectionEnd;
      AppBrowser.abrir({ tela: tela, itens: itens, tags: dados.tags, telas: dados.telas, dono: dono }, function (texto) {
        area.focus();
        area.setRangeText(texto, inicio, fim, 'end');
      });
    };
    dlg.querySelector('.nome').textContent = titulo;
    dlg.querySelector('.erro').textContent = '';
    dlg.hidden = false;
    dlg._trocar(inicial);
  }


  function atualizarGeometria(item) {
    var entradas = props.querySelectorAll('.xywh input');
    ['x', 'y', 'w', 'h'].forEach(function (k, i) { if (entradas[i]) entradas[i].value = item[k]; });
  }

  // ------------------------------------------------- mouse: mover e tamanho
  var arrasto = null;
  palco.addEventListener('mousedown', function (ev) {
    if (ev.button !== 0) return;
    var caixa = ev.target.closest('.ed-item');
    if (!caixa) { selecionar(null); return; }
    ev.preventDefault();
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    var item = porId(caixa.dataset.id);
    if (selecionado !== item.id) selecionar(item.id);
    arrasto = {
      item: item, caixa: palco.querySelector('[data-id="' + item.id + '"]'),
      modo: ev.target.classList.contains('alca') ? 'tamanho' : 'mover',
      mx: ev.clientX, my: ev.clientY, x: item.x, y: item.y, w: item.w, h: item.h, registrado: false
    };
  });
  document.addEventListener('mousemove', function (ev) {
    if (!arrasto) return;
    var dx = (ev.clientX - arrasto.mx) / zoom, dy = (ev.clientY - arrasto.my) / zoom;
    if (!arrasto.registrado) {
      if (Math.abs(dx) < 2 && Math.abs(dy) < 2) return;
      registrar();
      arrasto.registrado = true;
    }
    var item = arrasto.item;
    if (arrasto.modo === 'mover') {
      item.x = encaixar(arrasto.x + dx);
      item.y = encaixar(arrasto.y + dy);
    } else {
      item.w = Math.max(10, encaixar(arrasto.w + dx));
      item.h = Math.max(10, encaixar(arrasto.h + dy));
    }
    limitar(item);
    posicionar(arrasto.caixa, item);
    atualizarGeometria(item);
  });
  document.addEventListener('mouseup', function () {
    if (arrasto && arrasto.registrado && arrasto.modo === 'tamanho') redesenharItem(arrasto.item);
    arrasto = null;
  });

  // ---------------------------------------------------------------- paleta
  var paleta = document.getElementById('paleta');
  Object.keys(Widgets.tipos).forEach(function (tipo) {
    var def = Widgets.tipos[tipo];
    if (def.interno || (modoClasse && Widgets.TIPOS_PECA.indexOf(tipo) < 0)) return;
    var b = criar('button', { type: 'button', draggable: 'true', title: 'Adicionar ' + def.nome });
    b.appendChild(icone(iconeItem(tipo)));
    b.appendChild(criar('span', {}, def.nome));
    b.addEventListener('click', function () { adicionar(tipo); });
    b.addEventListener('dragstart', function (ev) { ev.dataTransfer.setData('text/plain', tipo); });
    paleta.appendChild(b);
  });
  var paletaClasses = document.getElementById('paleta-classes');
  if (paletaClasses) {
    Object.keys(Widgets.classes).sort().forEach(function (nome) {
      var c = Widgets.classes[nome];
      var b = criar('button', { type: 'button', draggable: 'true', title: 'Adicionar um objeto ' + nome + (c.descricao ? ' - ' + c.descricao : '') });
      var mini = criar('span', { 'class': 'mini-classe' });
      var desenho = Widgets.montarClasse(c);
      var escala = Math.min(34 / c.largura, 28 / c.altura, 1);
      desenho.style.transform = 'scale(' + escala + ')';
      desenho.style.transformOrigin = '0 0';
      mini.style.width = Math.round(c.largura * escala) + 'px';
      mini.style.height = Math.round(c.altura * escala) + 'px';
      mini.appendChild(desenho);
      b.appendChild(mini);
      b.appendChild(criar('span', {}, nome));
      b.addEventListener('click', function () { adicionar('objeto', undefined, undefined, nome); });
      b.addEventListener('dragstart', function (ev) { ev.dataTransfer.setData('text/plain', 'classe:' + nome); });
      paletaClasses.appendChild(b);
    });
    document.querySelector('.titulo-classes').hidden = !paletaClasses.children.length;
  }
  palco.addEventListener('dragover', function (ev) { ev.preventDefault(); });
  palco.addEventListener('drop', function (ev) {
    ev.preventDefault();
    var tipo = ev.dataTransfer.getData('text/plain');
    var r = palco.getBoundingClientRect();
    if (tipo.indexOf('classe:') === 0) {
      var c = Widgets.classes[tipo.slice(7)];
      if (c) adicionar('objeto', (ev.clientX - r.left) / zoom - c.largura / 2, (ev.clientY - r.top) / zoom - c.altura / 2, c.nome);
      return;
    }
    if (!Widgets.tipos[tipo] || Widgets.tipos[tipo].interno) return;
    var padrao = Widgets.tipos[tipo].padrao;
    adicionar(tipo, (ev.clientX - r.left) / zoom - padrao.w / 2, (ev.clientY - r.top) / zoom - padrao.h / 2);
  });

  // --------------------------------------------------------------- teclado
  document.addEventListener('keydown', function (ev) {
    var ctrl = ev.ctrlKey || ev.metaKey;
    if (ctrl && ev.key.toLowerCase() === 's') { ev.preventDefault(); salvar(); return; }
    if (ev.key === 'F1') { ev.preventDefault(); window.open(document.getElementById('ajuda').href, '_blank'); return; }
    var alvo = ev.target.tagName;
    if (alvo === 'INPUT' || alvo === 'SELECT' || alvo === 'TEXTAREA') return;
    if (dlg && !dlg.hidden) return;
    if (ctrl && ev.key.toLowerCase() === 'z') { ev.preventDefault(); desfazer(); return; }
    if (ctrl && ev.key.toLowerCase() === 'd') { ev.preventDefault(); duplicar(); return; }
    var item = porId(selecionado);
    if (!item) return;
    if (ev.key === 'Delete' || ev.key === 'Backspace') { ev.preventDefault(); excluir(); return; }
    if (ev.key === 'Escape') { selecionar(null); return; }
    var passo = ev.shiftKey ? 10 : 1;
    var mov = { ArrowLeft: [-passo, 0], ArrowRight: [passo, 0], ArrowUp: [0, -passo], ArrowDown: [0, passo] }[ev.key];
    if (!mov) return;
    ev.preventDefault();
    registrar();
    item.x += mov[0];
    item.y += mov[1];
    limitar(item);
    posicionar(palco.querySelector('[data-id="' + item.id + '"]'), item);
    atualizarGeometria(item);
  });

  // ---------------------------------------------------------------- salvar
  function salvar() {
    var limpos = itens.map(function (i) { var c = JSON.parse(JSON.stringify(i)); delete c.id; return c; });
    estadoSalvo.textContent = 'Salvando...';
    estadoSalvo.className = '';
    return fetch(dados.url_salvar, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': window.CSRF },
      body: JSON.stringify(modoClasse ? { itens: limpos, propriedades: propriedades } : { itens: limpos, scripts: tela.scripts })
    }).then(function (r) { return r.json(); }).then(function (r) {
      if (!r.ok) throw new Error(r.erro || 'erro');
      (r.nomes || []).forEach(function (n, i) { if (itens[i]) itens[i].nome = n; });
      if (r.propriedades) { propriedades = r.propriedades; if (!porId(selecionado)) painel(); }
      sujo = false;
      estadoSalvo.textContent = 'Salvo';
      return true;
    }).catch(function (e) {
      estadoSalvo.textContent = 'Falha ao salvar: ' + e.message;
      estadoSalvo.className = 'erro';
      return false;
    });
  }

  document.getElementById('salvar').addEventListener('click', salvar);
  document.getElementById('desfazer').addEventListener('click', desfazer);
  document.getElementById('zoom').addEventListener('change', function (ev) { zoom = parseFloat(ev.target.value) || 1; aplicarZoom(); });
  caixaGrade.addEventListener('change', function () { palco.classList.toggle('grade', caixaGrade.checked); });
  // links que saem do editor salvam antes
  ['executar', 'propriedades-tela', 'voltar'].forEach(function (id) {
    var link = document.getElementById(id);
    if (link) link.addEventListener('click', function (ev) {
      if (!sujo) return;
      ev.preventDefault();
      var destino = ev.currentTarget.href;
      salvar().then(function (ok) { if (ok) location.href = destino; });
    });
  });
  window.addEventListener('beforeunload', function (ev) { if (sujo) { ev.preventDefault(); ev.returnValue = ''; } });

  Widgets.injetarEstilo();
  if (modoClasse) {
    palco.classList.add('palco-classe');
    // classe e pequena: abre ampliada para caber na area
    var cabe = Math.min((area.clientWidth - 80) / tela.largura, (area.clientHeight - 80) / tela.altura);
    zoom = [4, 3, 2, 1.5, 1, 0.75, 0.5].filter(function (z) { return z <= cabe; })[0] || 0.5;
    document.getElementById('zoom').value = String(zoom);
  }
  aplicarZoom();
  desenhar();
  painel();
})();
