/* Biblioteca de itens de tela, compartilhada pelo editor e pelo supervisorio gerado.
 *
 * Cada tipo define:
 *   nome, icone      rotulo e simbolo na paleta do editor
 *   padrao           propriedades iniciais (inclui w/h)
 *   props            campos do painel de propriedades do editor
 *   criar(item, ctx) devolve o elemento (ctx = null no editor)
 *   atualizar(el, item, estado)  estado = {v, q} da tag do item (ou undefined)
 *
 *   tags             (opcional) campos que guardam tags, quando o item usa mais de uma
 * Tipos de campo: texto, numero, cor, corop (cor opcional), bool, tag, tela, imagem, select
 */
(function (global) {
  'use strict';

  var FONTE = '"Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';

  function el(tag, estilo, texto) {
    var e = document.createElement(tag);
    if (estilo) e.style.cssText = estilo;
    if (texto !== undefined) e.textContent = texto;
    return e;
  }

  function ligado(v) {
    return v === true || (typeof v === 'number' && v !== 0);
  }

  function formatar(v, casas) {
    if (v === null || v === undefined) return '---';
    if (typeof v === 'boolean') return v ? '1' : '0';
    var n = Number(v);
    if (isNaN(n)) return String(v);
    casas = Math.max(0, Math.min(6, parseInt(casas, 10) || 0));
    return n.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
  }

  function falha(elemento, estado) {
    var ruim = !!estado && estado.q === 'erro';
    elemento.style.outline = ruim ? '2px dashed #f85149' : '';
    elemento.title = ruim ? 'Falha de comunicacao' : '';
    return ruim;
  }

  var ALINHAMENTOS = [['left', 'Esquerda'], ['center', 'Centro'], ['right', 'Direita']];
  var JUSTIFICAR = { left: 'flex-start', center: 'center', right: 'flex-end' };

  var TIPOS = {};

  TIPOS.texto = {
    nome: 'Texto', icone: 'T',
    padrao: { w: 180, h: 36, texto: 'Texto', cor: '#e6edf3', fundo: '', tamanho: 18, negrito: false, alinhamento: 'left' },
    props: [
      { c: 'texto', r: 'Texto', t: 'texto' },
      { c: 'tamanho', r: 'Tamanho da fonte', t: 'numero' },
      { c: 'negrito', r: 'Negrito', t: 'bool' },
      { c: 'alinhamento', r: 'Alinhamento', t: 'select', ops: ALINHAMENTOS },
      { c: 'cor', r: 'Cor do texto', t: 'cor' },
      { c: 'fundo', r: 'Cor de fundo', t: 'corop' }
    ],
    criar: function (item) {
      return el('div',
        'width:100%;height:100%;display:flex;align-items:center;padding:0 6px;box-sizing:border-box;overflow:hidden;white-space:pre;' +
        'justify-content:' + (JUSTIFICAR[item.alinhamento] || 'flex-start') + ';' +
        'color:' + item.cor + ';background:' + (item.fundo || 'transparent') + ';' +
        'font:' + (item.negrito ? '700 ' : '400 ') + item.tamanho + 'px ' + FONTE + ';',
        item.texto);
    },
    atualizar: function () {}
  };

  TIPOS.valor = {
    nome: 'Valor', icone: '123',
    padrao: { w: 140, h: 44, tag: '', casas: 1, unidade: '', cor: '#3fb950', fundo: '#0d1117', tamanho: 22, alinhamento: 'right' },
    props: [
      { c: 'tag', r: 'Tag', t: 'tag' },
      { c: 'casas', r: 'Casas decimais', t: 'numero' },
      { c: 'unidade', r: 'Unidade', t: 'texto' },
      { c: 'tamanho', r: 'Tamanho da fonte', t: 'numero' },
      { c: 'alinhamento', r: 'Alinhamento', t: 'select', ops: ALINHAMENTOS },
      { c: 'cor', r: 'Cor do texto', t: 'cor' },
      { c: 'fundo', r: 'Cor de fundo', t: 'corop' }
    ],
    criar: function (item) {
      return el('div',
        'width:100%;height:100%;display:flex;align-items:center;padding:0 10px;box-sizing:border-box;overflow:hidden;white-space:nowrap;' +
        'border-radius:4px;font-variant-numeric:tabular-nums;' +
        'justify-content:' + (JUSTIFICAR[item.alinhamento] || 'flex-end') + ';' +
        'color:' + item.cor + ';background:' + (item.fundo || 'transparent') + ';' +
        'font:600 ' + item.tamanho + 'px ' + FONTE + ';',
        '###' + (item.unidade ? ' ' + item.unidade : ''));
    },
    atualizar: function (e, item, estado) {
      if (!estado) return;
      var ruim = falha(e, estado);
      e.textContent = (ruim ? '???' : formatar(estado.v, item.casas)) + (item.unidade ? ' ' + item.unidade : '');
    }
  };

  TIPOS.lampada = {
    nome: 'Lâmpada', icone: '●',
    padrao: { w: 48, h: 48, tag: '', cor_ligado: '#3fb950', cor_desligado: '#30363d', formato: 'circulo', invertido: false },
    props: [
      { c: 'tag', r: 'Tag', t: 'tag' },
      { c: 'formato', r: 'Formato', t: 'select', ops: [['circulo', 'Circulo'], ['quadrado', 'Quadrado']] },
      { c: 'cor_ligado', r: 'Cor ligado', t: 'cor' },
      { c: 'cor_desligado', r: 'Cor desligado', t: 'cor' },
      { c: 'invertido', r: 'Inverter estado', t: 'bool' }
    ],
    criar: function (item) {
      return el('div',
        'width:100%;height:100%;box-sizing:border-box;border:2px solid rgba(255,255,255,.25);' +
        'border-radius:' + (item.formato === 'quadrado' ? '6px' : '50%') + ';' +
        'background:' + item.cor_desligado + ';transition:background .15s, box-shadow .15s;');
    },
    atualizar: function (e, item, estado) {
      if (!estado) return;
      falha(e, estado);
      var aceso = ligado(estado.v) !== !!item.invertido && estado.q === 'ok';
      e.style.background = aceso ? item.cor_ligado : item.cor_desligado;
      e.style.boxShadow = aceso ? '0 0 14px ' + item.cor_ligado : 'none';
    }
  };

  var ESTILO_BOTAO = 'width:100%;height:100%;box-sizing:border-box;border:1px solid rgba(255,255,255,.2);border-radius:6px;' +
    'cursor:pointer;padding:0 8px;overflow:hidden;white-space:nowrap;user-select:none;';

  TIPOS.botao = {
    nome: 'Botão', icone: '▣',
    padrao: { w: 130, h: 44, tag: '', texto: 'Ligar', acao: 'alternar', valor: 1, cor: '#1f6feb', cor_ativo: '#238636', cor_texto: '#ffffff', tamanho: 16 },
    props: [
      { c: 'tag', r: 'Tag', t: 'tag' },
      { c: 'texto', r: 'Texto', t: 'texto' },
      { c: 'acao', r: 'Acao', t: 'select', ops: [
        ['alternar', 'Alternar (liga/desliga)'], ['ligar', 'Ligar (escreve 1)'], ['desligar', 'Desligar (escreve 0)'],
        ['pulso', 'Pulso (1 enquanto pressionado)'], ['valor', 'Escrever valor fixo']] },
      { c: 'valor', r: 'Valor fixo', t: 'numero' },
      { c: 'tamanho', r: 'Tamanho da fonte', t: 'numero' },
      { c: 'cor', r: 'Cor', t: 'cor' },
      { c: 'cor_ativo', r: 'Cor com tag ligada', t: 'cor' },
      { c: 'cor_texto', r: 'Cor do texto', t: 'cor' }
    ],
    criar: function (item, ctx) {
      var b = el('button', ESTILO_BOTAO + 'background:' + item.cor + ';color:' + item.cor_texto + ';font:600 ' + item.tamanho + 'px ' + FONTE + ';', item.texto);
      b.type = 'button';
      b._valor = null;
      if (!ctx || !item.tag) return b;
      if (item.acao === 'pulso') {
        var solto = true;
        var apertar = function (ev) { ev.preventDefault(); solto = false; ctx.escrever(item.tag, true); };
        var soltar = function () { if (!solto) { solto = true; ctx.escrever(item.tag, false); } };
        b.addEventListener('mousedown', apertar);
        b.addEventListener('touchstart', apertar);
        ['mouseup', 'mouseleave', 'touchend', 'touchcancel', 'blur'].forEach(function (n) { b.addEventListener(n, soltar); });
      } else {
        b.addEventListener('click', function () {
          if (item.acao === 'ligar') ctx.escrever(item.tag, true);
          else if (item.acao === 'desligar') ctx.escrever(item.tag, false);
          else if (item.acao === 'valor') ctx.escrever(item.tag, item.valor);
          else ctx.escrever(item.tag, !ligado(b._valor));
        });
      }
      return b;
    },
    atualizar: function (e, item, estado) {
      if (!estado) return;
      falha(e, estado);
      e._valor = estado.v;
      e.style.background = (ligado(estado.v) && item.acao !== 'valor') ? item.cor_ativo : item.cor;
    }
  };

  TIPOS.entrada = {
    nome: 'Entrada', icone: '✎',
    padrao: { w: 140, h: 40, tag: '', casas: 1, minimo: 0, maximo: 0, cor: '#e6edf3', fundo: '#161b22', tamanho: 18 },
    props: [
      { c: 'tag', r: 'Tag', t: 'tag' },
      { c: 'casas', r: 'Casas decimais', t: 'numero' },
      { c: 'minimo', r: 'Minimo', t: 'numero' },
      { c: 'maximo', r: 'Maximo (0/0 = sem limite)', t: 'numero' },
      { c: 'tamanho', r: 'Tamanho da fonte', t: 'numero' },
      { c: 'cor', r: 'Cor do texto', t: 'cor' },
      { c: 'fundo', r: 'Cor de fundo', t: 'cor' }
    ],
    criar: function (item, ctx) {
      var i = el('input',
        'width:100%;height:100%;box-sizing:border-box;border:1px solid #58a6ff;border-radius:4px;padding:0 8px;text-align:right;outline:none;' +
        'color:' + item.cor + ';background:' + item.fundo + ';font:600 ' + item.tamanho + 'px ' + FONTE + ';');
      i.type = 'text';
      i.inputMode = 'decimal';
      i.value = '###';
      if (!ctx) { i.readOnly = true; return i; }
      i.addEventListener('focus', function () { i.select(); });
      i.addEventListener('keydown', function (ev) {
        if (ev.key === 'Escape') { i._cancelar = true; i.blur(); }
        if (ev.key !== 'Enter') return;
        var n = parseFloat(String(i.value).replace(/\./g, '').replace(',', '.'));
        if (i.value.indexOf(',') < 0) n = parseFloat(i.value);
        var limitado = Number(item.maximo) > Number(item.minimo);
        if (isNaN(n) || (limitado && (n < Number(item.minimo) || n > Number(item.maximo)))) {
          i.style.borderColor = '#f85149';
          return;
        }
        i.style.borderColor = '#58a6ff';
        if (ctx.entrada) ctx.entrada(item, n);
        else if (item.tag) ctx.escrever(item.tag, n);
        i.blur();
      });
      i.addEventListener('blur', function () { i.style.borderColor = '#58a6ff'; });
      return i;
    },
    atualizar: function (e, item, estado) {
      if (!estado || document.activeElement === e) return;
      var ruim = falha(e, estado);
      e.value = ruim ? '???' : formatar(estado.v, item.casas);
    }
  };

  TIPOS.barra = {
    nome: 'Barra / nível', icone: '▐',
    padrao: { w: 60, h: 200, tag: '', minimo: 0, maximo: 100, orientacao: 'vertical', cor: '#58a6ff', fundo: '#161b22', mostrar_valor: true, casas: 0, unidade: '' },
    props: [
      { c: 'tag', r: 'Tag', t: 'tag' },
      { c: 'minimo', r: 'Minimo', t: 'numero' },
      { c: 'maximo', r: 'Maximo', t: 'numero' },
      { c: 'orientacao', r: 'Orientacao', t: 'select', ops: [['vertical', 'Vertical'], ['horizontal', 'Horizontal']] },
      { c: 'mostrar_valor', r: 'Mostrar valor', t: 'bool' },
      { c: 'casas', r: 'Casas decimais', t: 'numero' },
      { c: 'unidade', r: 'Unidade', t: 'texto' },
      { c: 'cor', r: 'Cor da barra', t: 'cor' },
      { c: 'fundo', r: 'Cor de fundo', t: 'cor' }
    ],
    criar: function (item) {
      var caixa = el('div', 'width:100%;height:100%;box-sizing:border-box;position:relative;overflow:hidden;border:1px solid rgba(255,255,255,.25);border-radius:4px;background:' + item.fundo + ';');
      var vertical = item.orientacao !== 'horizontal';
      var nivel = el('div', 'position:absolute;left:0;bottom:0;background:' + item.cor + ';transition:width .3s, height .3s;' +
        (vertical ? 'width:100%;height:40%;' : 'height:100%;width:40%;'));
      var rotulo = el('div', 'position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#fff;text-shadow:0 0 3px #000,0 0 3px #000;font:600 14px ' + FONTE + ';',
        item.mostrar_valor ? '###' : '');
      caixa.appendChild(nivel);
      caixa.appendChild(rotulo);
      caixa._nivel = nivel;
      caixa._rotulo = rotulo;
      return caixa;
    },
    atualizar: function (e, item, estado) {
      if (!estado) return;
      var ruim = falha(e, estado);
      var faixa = Number(item.maximo) - Number(item.minimo);
      var pct = (ruim || !faixa) ? 0 : (Number(estado.v) - Number(item.minimo)) / faixa * 100;
      pct = Math.max(0, Math.min(100, pct || 0));
      if (item.orientacao === 'horizontal') e._nivel.style.width = pct + '%';
      else e._nivel.style.height = pct + '%';
      if (item.mostrar_valor) e._rotulo.textContent = (ruim ? '???' : formatar(estado.v, item.casas)) + (item.unidade ? ' ' + item.unidade : '');
    }
  };

  TIPOS.retangulo = {
    nome: 'Retângulo', icone: '▭',
    padrao: { w: 200, h: 120, fundo: '#21262d', borda: '#484f58', espessura: 1, raio: 6, tag: '', cor_ativo: '#238636' },
    props: [
      { c: 'fundo', r: 'Cor de fundo', t: 'corop' },
      { c: 'borda', r: 'Cor da borda', t: 'cor' },
      { c: 'espessura', r: 'Espessura da borda', t: 'numero' },
      { c: 'raio', r: 'Raio dos cantos', t: 'numero' },
      { c: 'tag', r: 'Tag (opcional)', t: 'tag' },
      { c: 'cor_ativo', r: 'Cor com tag ligada', t: 'cor' }
    ],
    criar: function (item) {
      return el('div', 'width:100%;height:100%;box-sizing:border-box;background:' + (item.fundo || 'transparent') + ';' +
        'border:' + (Number(item.espessura) || 0) + 'px solid ' + item.borda + ';border-radius:' + (Number(item.raio) || 0) + 'px;transition:background .15s;');
    },
    atualizar: function (e, item, estado) {
      if (!estado || !item.tag) return;
      e.style.background = (estado.q === 'ok' && ligado(estado.v)) ? item.cor_ativo : (item.fundo || 'transparent');
    }
  };

  function urlImagem(nome) {
    return nome ? (global.IMAGENS_BASE || 'imagens/') + encodeURIComponent(nome) : '';
  }

  TIPOS.imagem = {
    nome: 'Imagem', icone: '▨',
    padrao: { w: 120, h: 120, imagem: '', ajuste: 'contain', tag: '', imagem_ligado: '', invertido: false },
    props: [
      { c: 'imagem', r: 'Imagem', t: 'imagem' },
      { c: 'ajuste', r: 'Ajuste', t: 'select', ops: [['contain', 'Ajustar (manter proporcao)'], ['cover', 'Preencher (pode cortar)'], ['fill', 'Esticar']] },
      { c: 'tag', r: 'Tag (opcional)', t: 'tag' },
      { c: 'imagem_ligado', r: 'Imagem com tag ligada', t: 'imagem' },
      { c: 'invertido', r: 'Inverter estado', t: 'bool' }
    ],
    criar: function (item, ctx) {
      if (!item.imagem) {
        var vazio = el('div', 'width:100%;height:100%;box-sizing:border-box;display:flex;align-items:center;justify-content:center;' +
          'font:12px ' + FONTE + ';color:#8b949e;' + (ctx ? '' : 'border:1px dashed #484f58;'), ctx ? '' : 'Imagem');
        vazio._img = null;
        return vazio;
      }
      var img = el('img', 'width:100%;height:100%;display:block;object-fit:' + (item.ajuste || 'contain') + ';user-select:none;');
      img.src = urlImagem(item.imagem);
      img.alt = '';
      img.draggable = false;
      img._img = img;
      return img;
    },
    atualizar: function (e, item, estado) {
      if (!estado || !e._img || !item.imagem_ligado) return;
      var ligadoAgora = estado.q === 'ok' && ligado(estado.v) !== !!item.invertido;
      var src = urlImagem(ligadoAgora ? item.imagem_ligado : item.imagem);
      if (e.getAttribute('src') !== src) e.src = src;
    }
  };

  TIPOS.navegacao = {
    nome: 'Navegação', icone: '→',
    padrao: { w: 150, h: 44, modo: 'trocar', tela: '', quadro: '', texto: 'Abrir tela', cor: '#30363d', cor_texto: '#e6edf3', tamanho: 16 },
    props: [
      { c: 'modo', r: 'Ação', t: 'select', ops: [['trocar', 'Trocar de tela'], ['janela', 'Abrir como janela (popup)'], ['fechar', 'Fechar esta janela']] },
      { c: 'tela', r: 'Tela de destino', t: 'tela' },
      { c: 'quadro', r: 'Abrir no quadro', t: 'quadro' },
      { c: 'texto', r: 'Texto', t: 'texto' },
      { c: 'tamanho', r: 'Tamanho da fonte', t: 'numero' },
      { c: 'cor', r: 'Cor', t: 'cor' },
      { c: 'cor_texto', r: 'Cor do texto', t: 'cor' }
    ],
    criar: function (item, ctx) {
      var b = el('button', ESTILO_BOTAO + 'background:' + item.cor + ';color:' + item.cor_texto + ';font:600 ' + item.tamanho + 'px ' + FONTE + ';', item.texto);
      b.type = 'button';
      if (ctx && (item.tela || item.modo === 'fechar')) b.addEventListener('click', function () { ctx.navegar(item.tela, item.modo, item.quadro); });
      return b;
    },
    atualizar: function () {}
  };


  /* ---------------- grafico de tendencia ---------------- */
  /* historico de todas as tags desde que a pagina abriu: nome -> [[ms, valor|null], ...] */
  var HIST = {};
  var HIST_MAX_MS = 31 * 24 * 3600 * 1000, HIST_MAX_PONTOS = 20000;
  var HIST_COBERTO = {};  /* tag -> desde quando (ms) o historico do banco ja foi carregado */

  /* tags que ainda nao tem historico do banco desde 'inicio' */
  function precisaHistorico(tags, inicio) {
    return tags.filter(function (t) { return !(HIST_COBERTO[t] <= inicio); });
  }

  /* junta os pontos vindos do banco ({tag: [[ms, v], ...]}) antes dos pontos ao vivo */
  function mesclarHistorico(dados, inicio, pedidas) {
    (pedidas || Object.keys(dados)).forEach(function (tag) {
      var vivos = HIST[tag] || [];
      var limite = vivos.length ? vivos[0][0] : Infinity;
      var antigos = vivos.length && HIST_COBERTO[tag] !== undefined ? vivos.filter(function (p) { return p[0] < inicio; }) : [];
      var recentes = vivos.filter(function (p) { return p[0] >= inicio; });
      if (recentes.length) limite = recentes[0][0];
      var banco = (dados[tag] || []).filter(function (p) { return p[0] >= inicio && p[0] < limite - 500; });
      HIST[tag] = antigos.concat(banco, recentes);
      HIST_COBERTO[tag] = Math.min(inicio, HIST_COBERTO[tag] === undefined ? Infinity : HIST_COBERTO[tag]);
    });
  }

  function registrar(valores, agora) {
    agora = agora || Date.now();
    for (var nome in valores) {
      var est = valores[nome], v = null;
      if (est && est.q === 'ok') {
        if (typeof est.v === 'boolean') v = est.v ? 1 : 0;
        else if (typeof est.v === 'number' && isFinite(est.v)) v = est.v;
        else continue;  // texto: nao vai para o grafico
      }
      var s = HIST[nome] || (HIST[nome] = []);
      s.push([agora, v]);
      var corte = 0;
      while (corte < s.length && (s[corte][0] < agora - HIST_MAX_MS || s.length - corte > HIST_MAX_PONTOS)) corte++;
      if (corte) s.splice(0, corte);
    }
  }

  var PENAS = ['tag', 'tag2', 'tag3', 'tag4'];
  var CORES_PENAS = ['cor', 'cor2', 'cor3', 'cor4'];

  function hora(ms) {
    var d = new Date(ms);
    return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2) + ':' + ('0' + d.getSeconds()).slice(-2);
  }

  function desenharGrafico(e, item, demo) {
    var cv = e._canvas, w = Math.max(60, Number(item.w) || 300), h = Math.max(50, Number(item.h) || 200);
    var dpr = global.devicePixelRatio || 1;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
    var g = cv.getContext('2d');
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    g.fillStyle = item.fundo || '#0d1117';
    g.fillRect(0, 0, w, h);

    var janela = Math.max(5, Number(item.janela) || 60) * 1000, agora = Date.now(), inicio = agora - janela;
    var penas = [];
    PENAS.forEach(function (c, i) {
      if (!item[c]) return;
      var pontos;
      if (demo) {
        pontos = [];
        for (var k = 0; k <= 60; k++) pontos.push([inicio + janela * k / 60, 50 + 30 * Math.sin(k / 8 + i * 1.3) + i * 8]);
      } else {
        pontos = (HIST[item[c]] || []).filter(function (p) { return p[0] >= inicio - janela * 0.05; });
      }
      penas.push({ nome: item[c], cor: item[CORES_PENAS[i]] || '#58a6ff', pontos: pontos });
    });

    // escala vertical
    var min = Number(item.minimo), max = Number(item.maximo);
    if (item.escala_auto || demo) {
      var lo = Infinity, hi = -Infinity;
      penas.forEach(function (p) { p.pontos.forEach(function (q) { if (q[1] !== null) { lo = Math.min(lo, q[1]); hi = Math.max(hi, q[1]); } }); });
      if (lo === Infinity) { lo = isFinite(min) ? min : 0; hi = isFinite(max) && max > lo ? max : lo + 1; }
      var folga = (hi - lo) * 0.08 || Math.abs(hi) * 0.1 || 1;
      min = lo - folga; max = hi + folga;
    }
    if (!(max > min)) { max = (isFinite(min) ? min : 0) + 1; min = max - 1; }

    var fonte = '11px ' + FONTE, cor = item.cor_texto || '#8b949e';
    var topo = item.titulo ? 26 : 10, legenda = penas.length ? 20 : 0;
    var esq = 52, dir = 10, base = 18 + legenda;
    var aw = w - esq - dir, ah = h - topo - base;
    if (aw < 20 || ah < 20) return;
    if (item.titulo) {
      g.fillStyle = item.cor_texto || '#e6edf3'; g.font = '600 13px ' + FONTE; g.textBaseline = 'middle'; g.textAlign = 'left';
      g.fillText(item.titulo, 8, 13);
    }
    // grade e eixos
    g.font = fonte; g.lineWidth = 1;
    var divisoes = Math.max(2, Math.min(8, Math.floor(ah / 32)));
    for (var i = 0; i <= divisoes; i++) {
      var y = Math.round(topo + ah - ah * i / divisoes) + 0.5;
      g.strokeStyle = 'rgba(255,255,255,' + (i === 0 ? '.25' : '.08') + ')';
      g.beginPath(); g.moveTo(esq, y); g.lineTo(esq + aw, y); g.stroke();
      g.fillStyle = cor; g.textAlign = 'right'; g.textBaseline = 'middle';
      g.fillText(formatar(min + (max - min) * i / divisoes, item.casas), esq - 5, y);
    }
    var colunas = Math.max(1, Math.min(6, Math.floor(aw / 80)));
    for (var j = 0; j <= colunas; j++) {
      var x = Math.round(esq + aw * j / colunas) + 0.5;
      g.strokeStyle = 'rgba(255,255,255,.08)';
      g.beginPath(); g.moveTo(x, topo); g.lineTo(x, topo + ah); g.stroke();
      g.fillStyle = cor; g.textBaseline = 'top';
      g.textAlign = j === 0 ? 'left' : (j === colunas ? 'right' : 'center');
      g.fillText(hora(inicio + janela * j / colunas), x, topo + ah + 4);
    }
    // penas
    g.save();
    g.beginPath(); g.rect(esq, topo, aw, ah); g.clip();
    penas.forEach(function (p) {
      g.strokeStyle = p.cor; g.lineWidth = Number(item.espessura) || 2; g.lineJoin = 'round';
      if (demo) g.setLineDash([5, 4]); else g.setLineDash([]);
      g.beginPath();
      var aberto = false;
      p.pontos.forEach(function (q) {
        if (q[1] === null) { aberto = false; return; }
        var px = esq + (q[0] - inicio) / janela * aw, py = topo + ah - (q[1] - min) / (max - min) * ah;
        if (aberto) g.lineTo(px, py); else { g.moveTo(px, py); aberto = true; }
      });
      g.stroke();
    });
    g.restore();
    g.setLineDash([]);
    // legenda com o valor atual
    var lx = esq, ly = h - legenda / 2 - 1;
    g.textBaseline = 'middle'; g.textAlign = 'left'; g.font = fonte;
    penas.forEach(function (p) {
      var ult = p.pontos.length ? p.pontos[p.pontos.length - 1][1] : null;
      var texto = p.nome + ': ' + (demo ? '---' : (ult === null ? '???' : formatar(ult, item.casas) + (item.unidade ? ' ' + item.unidade : '')));
      g.fillStyle = p.cor; g.fillRect(lx, ly - 4, 10, 8);
      g.fillStyle = item.cor_texto || '#e6edf3'; g.fillText(texto, lx + 14, ly);
      lx += 14 + g.measureText(texto).width + 16;
    });
  }

  TIPOS.grafico = {
    nome: 'Gráfico', icone: '📈',
    tags: PENAS,
    padrao: { w: 480, h: 260, titulo: 'Tendência', tag: '', cor: '#58a6ff', tag2: '', cor2: '#3fb950', tag3: '', cor3: '#d29922',
              tag4: '', cor4: '#f778ba', janela: 60, escala_auto: true, minimo: 0, maximo: 100, casas: 1, unidade: '',
              espessura: 2, fundo: '#0d1117', cor_texto: '#8b949e', usar_banco: true },
    props: [
      { c: 'titulo', r: 'Titulo', t: 'texto' },
      { c: 'tag', r: 'Pena 1 - tag', t: 'tag' },
      { c: 'cor', r: 'Pena 1 - cor', t: 'cor' },
      { c: 'tag2', r: 'Pena 2 - tag', t: 'tag' },
      { c: 'cor2', r: 'Pena 2 - cor', t: 'cor' },
      { c: 'tag3', r: 'Pena 3 - tag', t: 'tag' },
      { c: 'cor3', r: 'Pena 3 - cor', t: 'cor' },
      { c: 'tag4', r: 'Pena 4 - tag', t: 'tag' },
      { c: 'cor4', r: 'Pena 4 - cor', t: 'cor' },
      { c: 'janela', r: 'Janela de tempo (s)', t: 'numero' },
      { c: 'usar_banco', r: 'Carregar historico do banco de dados', t: 'bool' },
      { c: 'escala_auto', r: 'Escala automatica', t: 'bool' },
      { c: 'minimo', r: 'Minimo (escala fixa)', t: 'numero' },
      { c: 'maximo', r: 'Maximo (escala fixa)', t: 'numero' },
      { c: 'casas', r: 'Casas decimais', t: 'numero' },
      { c: 'unidade', r: 'Unidade', t: 'texto' },
      { c: 'espessura', r: 'Espessura da linha', t: 'numero' },
      { c: 'fundo', r: 'Cor de fundo', t: 'cor' },
      { c: 'cor_texto', r: 'Cor do texto/eixos', t: 'cor' }
    ],
    criar: function (item, ctx) {
      var caixa = el('div', 'width:100%;height:100%;box-sizing:border-box;border:1px solid rgba(255,255,255,.18);border-radius:4px;overflow:hidden;');
      var cv = el('canvas', 'width:100%;height:100%;display:block;');
      caixa.appendChild(cv);
      caixa._canvas = cv;
      caixa._demo = !ctx;
      desenharGrafico(caixa, item, !ctx);
      if (ctx && ctx.historico && item.usar_banco !== false) {
        var penas = PENAS.map(function (c) { return item[c]; }).filter(Boolean);
        if (penas.length) {
          ctx.historico(penas, Math.max(5, Number(item.janela) || 60)).then(function (mudou) {
            if (mudou) desenharGrafico(caixa, item, false);
          });
        }
      }
      return caixa;
    },
    atualizar: function (e, item) { desenharGrafico(e, item, e._demo); }
  };

  /* ---------------- forma geometrica (vetorial) ---------------- */
  var SVGNS = 'http://www.w3.org/2000/svg';
  var FORMAS = {
    elipse: '<ellipse cx="50" cy="50" rx="50" ry="50"/>',
    triangulo: '<polygon points="50,0 100,100 0,100"/>',
    losango: '<polygon points="50,0 100,50 50,100 0,50"/>',
    valvula: '<path d="M0 0 L50 50 L0 100 Z M100 0 L50 50 L100 100 Z"/>',
    hexagono: '<polygon points="25,0 75,0 100,50 75,100 25,100 0,50"/>',
    trapezio: '<polygon points="20,0 80,0 100,100 0,100"/>',
    semicirculo: '<path d="M0 100 A50 100 0 0 1 100 100 Z"/>',
    seta: '<polygon points="0,30 60,30 60,0 100,50 60,100 60,70 0,70"/>',
    linha: '<path d="M0 50 L100 50"/>'
  };
  var NOMES_FORMAS = [['elipse', 'Círculo / elipse'], ['triangulo', 'Triângulo'], ['losango', 'Losango'],
    ['valvula', 'Válvula (gravata)'], ['hexagono', 'Hexágono'], ['trapezio', 'Trapézio'], ['semicirculo', 'Semicírculo (atuador)'],
    ['seta', 'Seta'], ['linha', 'Linha']];
  TIPOS.forma = {
    nome: 'Forma', icone: '◆',
    padrao: { w: 80, h: 80, formato: 'valvula', fundo: '#8f9aa8', borda: '#dbe1e8', espessura: 2, rotacao: 0, tag: '', cor_ativo: '#2f9e68' },
    props: [
      { c: 'formato', r: 'Formato', t: 'select', ops: NOMES_FORMAS },
      { c: 'fundo', r: 'Cor de fundo', t: 'corop' },
      { c: 'borda', r: 'Cor da borda', t: 'cor' },
      { c: 'espessura', r: 'Espessura da borda', t: 'numero' },
      { c: 'rotacao', r: 'Rotação (graus)', t: 'numero' },
      { c: 'tag', r: 'Tag (opcional)', t: 'tag' },
      { c: 'cor_ativo', r: 'Cor com tag ligada', t: 'cor' }
    ],
    criar: function (item) {
      var svg = document.createElementNS(SVGNS, 'svg');
      svg.setAttribute('viewBox', '0 0 100 100');
      svg.setAttribute('preserveAspectRatio', 'none');
      svg.style.cssText = 'width:100%;height:100%;display:block;overflow:visible;' +
        (Number(item.rotacao) ? 'transform:rotate(' + Number(item.rotacao) + 'deg);' : '');
      var g = document.createElementNS(SVGNS, 'g');
      g.innerHTML = FORMAS[item.formato] || FORMAS.elipse;
      var linha = item.formato === 'linha';
      g.setAttribute('fill', linha ? 'none' : (item.fundo || 'none'));
      g.setAttribute('stroke', item.borda || 'none');
      g.setAttribute('stroke-width', Number(item.espessura) || (linha ? 2 : 0));
      g.setAttribute('stroke-linejoin', 'round');
      Array.prototype.forEach.call(g.children, function (f) { f.setAttribute('vector-effect', 'non-scaling-stroke'); });
      g.style.transition = 'fill .15s';
      svg.appendChild(g);
      svg._forma = g;
      return svg;
    },
    atualizar: function (e, item, estado) {
      if (!estado || !item.tag || item.formato === 'linha') return;
      e._forma.setAttribute('fill', (estado.q === 'ok' && ligado(estado.v)) ? item.cor_ativo : (item.fundo || 'none'));
    }
  };

  /* ---------------- classes de objetos ----------------
   * classe = {nome, largura, altura, propriedades:[{nome, tipo, padrao}], itens:[peca + animacoes]}
   * instancia (tipo 'objeto') = {classe, tag_<prop>: tag ligada, val_<prop>: valor fixo}
   * Na classe, o campo 'tag' de uma peca guarda o NOME DE UMA PROPRIEDADE da classe. */
  var CLASSES = {};
  var TIPOS_PECA = ['forma', 'retangulo', 'lampada', 'texto', 'valor', 'barra', 'imagem'];
  var ESPECIAIS = [['_visivel', 'Visível', 'bool'], ['_piscar', 'Piscar', 'bool'], ['_girar', 'Girar sem parar', 'bool'],
    ['_rotacao', 'Rotação (graus)', 'numero'], ['_opacidade', 'Opacidade (0 a 1)', 'numero'],
    ['_mover_x', 'Deslocar X (px)', 'numero'], ['_mover_y', 'Deslocar Y (px)', 'numero']];
  var OPERADORES = [['ligado', 'estiver ligada / verdadeira'], ['desligado', 'estiver desligada / falsa'],
    ['=', '= (igual a)'], ['!=', '≠ (diferente de)'], ['>', '>'], ['>=', '≥'], ['<', '<'], ['<=', '≤'], ['falha', 'estiver sem comunicação']];

  var estiloInjetado = false;
  function injetarEstilo() {
    if (estiloInjetado || !document.head) return;
    estiloInjetado = true;
    var s = document.createElement('style');
    s.textContent = '@keyframes sv-piscar{50%{opacity:0}}@keyframes sv-girar{to{transform:rotate(360deg)}}';
    document.head.appendChild(s);
  }
  function verdade(v) {
    if (typeof v === 'string') return ['1', 'true', 'sim', 'verdadeiro', 'ligado', 'on'].indexOf(v.trim().toLowerCase()) >= 0;
    return ligado(v);
  }
  function converter(valor, tipo) {
    if (tipo === 'bool') return verdade(valor);
    if (tipo === 'numero') { var n = parseFloat(valor); return isNaN(n) ? 0 : n; }
    return valor === undefined || valor === null ? '' : String(valor);
  }
  function tipoDoCampo(peca, attr) {
    for (var i = 0; i < ESPECIAIS.length; i++) if (ESPECIAIS[i][0] === attr) return ESPECIAIS[i][2];
    var def = TIPOS[peca.tipo];
    var p = def && def.props.filter(function (x) { return x.c === attr; })[0];
    return !p ? 'texto' : (p.t === 'bool' ? 'bool' : p.t === 'numero' ? 'numero' : 'texto');
  }
  function testar(regra, est) {
    var e = est[regra.prop];
    if (!e) return false;
    if (regra.op === 'falha') return e.q !== 'ok';
    if (e.q !== 'ok') return false;
    var v = e.v;
    if (regra.op === 'ligado') return verdade(v);
    if (regra.op === 'desligado') return !verdade(v);
    var a = typeof v === 'boolean' ? (v ? 1 : 0) : v, b = regra.valor;
    var na = parseFloat(a), nb = parseFloat(b);
    var numerico = !isNaN(na) && !isNaN(nb) && String(b).trim() !== '';
    if (regra.op === '=') return numerico ? na === nb : String(a) === String(b);
    if (regra.op === '!=') return numerico ? na !== nb : String(a) !== String(b);
    if (!numerico) return false;
    return regra.op === '>' ? na > nb : regra.op === '>=' ? na >= nb : regra.op === '<' ? na < nb : regra.op === '<=' ? na <= nb : false;
  }
  /* valor de cada propriedade da instancia: {nome: {v, q}}. valores = mapa das tags (null = editor/sem dados) */
  function estadosObjeto(item, cls, valores) {
    var est = {};
    (cls.propriedades || []).forEach(function (p) {
      var tag = item['tag_' + p.nome];
      if (tag) {
        est[p.nome] = valores ? (valores[tag] || { v: null, q: 'erro' }) : { v: converter(p.padrao, p.tipo), q: 'ok' };
      } else {
        var v = item['val_' + p.nome];
        est[p.nome] = { v: converter(v === undefined || (v === '' && p.tipo !== 'texto') ? p.padrao : v, p.tipo), q: 'ok' };
      }
    });
    return est;
  }
  /* aplica as animacoes de uma peca: devolve a peca com as propriedades alteradas e os efeitos especiais */
  function pecaEfetiva(peca, est) {
    var ef = {}, k;
    for (k in peca) if (k !== 'animacoes') ef[k] = peca[k];
    var esp = { visivel: true, piscar: false, girar: false, rotacao: 0, opacidade: 1, mover_x: 0, mover_y: 0 };
    (peca.animacoes || []).forEach(function (r) {
      if (!r || !r.attr || !testar(r, est)) return;
      var valor = converter(r.res, tipoDoCampo(peca, r.attr));
      if (r.attr.charAt(0) === '_') esp[r.attr.slice(1)] = valor; else ef[r.attr] = valor;
    });
    // {propriedade} ou {propriedade:casas} nos textos
    for (k in ef) {
      if (typeof ef[k] !== 'string' || ef[k].indexOf('{') < 0 || k === 'tag' || k === 'tipo') continue;
      ef[k] = ef[k].replace(/\{([A-Za-z_][A-Za-z0-9_]*)(?::(\d))?\}/g, function (todo, nome, casas) {
        var e = est[nome];
        if (!e) return todo;
        if (e.q !== 'ok') return '???';
        if (typeof e.v === 'number') return formatar(e.v, casas !== undefined ? casas : (Number.isInteger(e.v) ? 0 : 1));
        if (typeof e.v === 'boolean') return e.v ? '1' : '0';
        return String(e.v === null ? '' : e.v);
      });
    }
    return { peca: ef, esp: esp };
  }
  function estiloPeca(caixa, ef) {
    var p = ef.peca, e = ef.esp;
    var transf = [];
    if (e.mover_x || e.mover_y) transf.push('translate(' + (Number(e.mover_x) || 0) + 'px,' + (Number(e.mover_y) || 0) + 'px)');
    if (Number(e.rotacao)) transf.push('rotate(' + Number(e.rotacao) + 'deg)');
    caixa.style.cssText = 'position:absolute;left:' + p.x + 'px;top:' + p.y + 'px;width:' + p.w + 'px;height:' + p.h + 'px;' +
      'display:' + (e.visivel ? 'block' : 'none') + ';opacity:' + Math.max(0, Math.min(1, Number(e.opacidade))) + ';' +
      (transf.length ? 'transform:' + transf.join(' ') + ';' : '') + 'transition:transform .3s;';
    var anim = [];
    if (e.piscar) anim.push('sv-piscar 1s steps(1) infinite');
    caixa.style.animation = anim.join(',');
    var giro = caixa.firstChild;
    if (giro) giro.style.animation = e.girar ? 'sv-girar 2s linear infinite' : '';
  }
  /* desenha (ou redesenha so o que mudou) as pecas de um objeto. ctx: contexto de execucao ou null */
  function desenharPecas(raiz, cls, est, ctx) {
    injetarEstilo();
    var chaves = raiz._chaves || (raiz._chaves = []);
    (cls.itens || []).forEach(function (peca, i) {
      if (!TIPOS[peca.tipo]) return;
      var ef = pecaEfetiva(normalizarCom(peca), est);
      var chave = JSON.stringify(ef);
      var caixa = raiz._inner.children[i];
      if (chaves[i] !== chave) {
        chaves[i] = chave;
        var giro = el('div', 'width:100%;height:100%;');
        var e = TIPOS[peca.tipo].criar(ef.peca, ctx ? {} : null);
        giro.appendChild(e);
        var nova = el('div');
        nova.appendChild(giro);
        nova._el = e;
        estiloPeca(nova, ef);
        if (caixa) raiz._inner.replaceChild(nova, caixa); else raiz._inner.appendChild(nova);
        caixa = nova;
      }
      var pt = ef.peca.tag;
      if (pt && est[pt]) TIPOS[peca.tipo].atualizar(caixa._el, ef.peca, est[pt]);
    });
  }
  function normalizarCom(peca) {
    var def = TIPOS[peca.tipo];
    for (var k in def.padrao) if (!(k in peca)) peca[k] = def.padrao[k];
    return peca;
  }
  /* uma classe desenhada no tamanho original, com valores de simulacao (usado no editor de classes) */
  function montarClasse(cls, simulacao) {
    var raiz = el('div', 'position:relative;width:' + cls.largura + 'px;height:' + cls.altura + 'px;');
    raiz._inner = raiz;
    var est = {};
    (cls.propriedades || []).forEach(function (p) {
      var s = simulacao && simulacao[p.nome];
      est[p.nome] = s && s.q ? s : { v: converter(s !== undefined ? s : p.padrao, p.tipo), q: 'ok' };
    });
    desenharPecas(raiz, cls, est, null);
    return raiz;
  }

  TIPOS.objeto = {
    nome: 'Objeto', icone: '⬡', interno: true,
    padrao: { w: 80, h: 80, classe: '' },
    props: [],
    criar: function (item, ctx) {
      var cls = CLASSES[item.classe];
      if (!cls) {
        return el('div', 'width:100%;height:100%;box-sizing:border-box;border:1px dashed #e5534b;color:#ff8a80;display:flex;' +
          'align-items:center;justify-content:center;text-align:center;font:12px ' + FONTE + ';', 'Classe ' + (item.classe || '?') + ' inexistente');
      }
      var raiz = el('div', 'width:100%;height:100%;position:relative;');
      var inner = el('div', 'position:absolute;left:0;top:0;width:' + cls.largura + 'px;height:' + cls.altura + 'px;transform-origin:0 0;' +
        'transform:scale(' + (item.w / cls.largura) + ',' + (item.h / cls.altura) + ');');
      raiz.appendChild(inner);
      raiz._inner = inner;
      raiz._ctx = ctx;
      desenharPecas(raiz, cls, estadosObjeto(item, cls, null), ctx);
      return raiz;
    },
    atualizar: function () {},
    atualizarValores: function (raiz, item, valores) {
      var cls = CLASSES[item.classe];
      if (!cls || !raiz._inner) return;
      var est = estadosObjeto(item, cls, valores);
      var ruim = Object.keys(est).some(function (n) { return item['tag_' + n] && est[n].q !== 'ok'; });
      raiz.style.outline = ruim ? '2px dashed #f85149' : '';
      raiz.title = ruim ? 'Falha de comunicacao' : '';
      desenharPecas(raiz, cls, est, raiz._ctx);
    }
  };

  /* nomes das tags que o item usa (o grafico usa ate 4) */
  function tagsDoItem(item) {
    if (item.tipo === 'objeto') {
      return Object.keys(item).filter(function (k) { return k.indexOf('tag_') === 0 && item[k]; }).map(function (k) { return item[k]; });
    }
    var def = TIPOS[item.tipo], campos = (def && def.tags) || ['tag'];
    return campos.map(function (c) { return item[c]; }).filter(Boolean);
  }

  global.Widgets = {
    tipos: TIPOS,
    registrar: registrar,
    precisaHistorico: precisaHistorico,
    mesclarHistorico: mesclarHistorico,
    tagsDoItem: tagsDoItem,
    classes: CLASSES,
    /* registra as classes do projeto (lista vinda do servidor) */
    definirClasses: function (lista) {
      for (var k in CLASSES) delete CLASSES[k];
      (lista || []).forEach(function (c) { CLASSES[c.nome] = c; });
    },
    TIPOS_PECA: TIPOS_PECA, ESPECIAIS: ESPECIAIS, OPERADORES: OPERADORES,
    montarClasse: montarClasse,
    /* uma peca de classe com as animacoes aplicadas (editor de classes): {peca, esp} */
    pecaEfetiva: function (peca, propriedades, simulacao) {
      var est = {};
      (propriedades || []).forEach(function (p) {
        var s = simulacao && simulacao[p.nome];
        est[p.nome] = s && s.q ? s : { v: converter(s !== undefined ? s : p.padrao, p.tipo), q: 'ok' };
      });
      var ef = pecaEfetiva(normalizarCom(peca), est);
      ef.estado = ef.peca.tag ? est[ef.peca.tag] : undefined;
      return ef;
    },
    injetarEstilo: injetarEstilo,
    tipoDoCampo: tipoDoCampo,
    /* nova instancia de uma classe, com o tamanho e os valores padrao dela */
    novoObjeto: function (nomeClasse) {
      var cls = CLASSES[nomeClasse];
      var item = { tipo: 'objeto', classe: nomeClasse, w: cls ? cls.largura : 80, h: cls ? cls.altura : 80 };
      ((cls && cls.propriedades) || []).forEach(function (p) { item['tag_' + p.nome] = ''; item['val_' + p.nome] = p.padrao; });
      return item;
    },
    usaTags: function (item) { return tagsDoItem(item).length > 0; },
    urlImagem: urlImagem,
    /* imagem de fundo da tela no palco (editor e execucao) */
    fundoTela: function (palco, tela) {
      var ajustes = { cobrir: 'cover', ajustar: 'contain', esticar: '100% 100%', centro: 'auto' };
      palco.style.backgroundColor = tela.fundo;
      palco.style.backgroundImage = tela.fundo_imagem ? 'url("' + urlImagem(tela.fundo_imagem) + '")' : '';
      palco.style.backgroundSize = ajustes[tela.fundo_ajuste] || 'cover';
      palco.style.backgroundRepeat = 'no-repeat';
      palco.style.backgroundPosition = 'center';
    },
    /* tela dentro de um espaco (quadro ou janela): {sx, sy, x, y} */
    encaixar: function (largura, altura, espacoL, espacoA, ajuste) {
      var sx = espacoL / largura, sy = espacoA / altura;
      if (ajuste === 'original') sx = sy = 1;
      else if (ajuste !== 'esticar') sx = sy = Math.min(sx, sy);
      if (!isFinite(sx) || sx <= 0) sx = 1;
      if (!isFinite(sy) || sy <= 0) sy = 1;
      return { sx: sx, sy: sy, x: Math.max(0, (espacoL - largura * sx) / 2), y: Math.max(0, (espacoA - altura * sy) / 2) };
    },
    novo: function (tipo) {
      var item = JSON.parse(JSON.stringify(TIPOS[tipo].padrao));
      item.tipo = tipo;
      return item;
    },
    /* completa propriedades ausentes (itens salvos em versoes anteriores) */
    normalizar: function (item) {
      var def = TIPOS[item.tipo];
      if (!def) return null;
      for (var chave in def.padrao) if (!(chave in item)) item[chave] = def.padrao[chave];
      return item;
    },
    criar: function (item, ctx) { return TIPOS[item.tipo].criar(item, ctx || null); },
    atualizar: function (e, item, estado) { TIPOS[item.tipo].atualizar(e, item, estado); },
    /* atualiza com o mapa de todas as tags: {nome: {v, q}} */
    atualizarComValores: function (e, item, valores) {
      if (TIPOS[item.tipo].atualizarValores) { TIPOS[item.tipo].atualizarValores(e, item, valores); return; }
      TIPOS[item.tipo].atualizar(e, item, (item.tag && valores[item.tag]) || { v: null, q: 'erro' });
    }
  };
})(window);
