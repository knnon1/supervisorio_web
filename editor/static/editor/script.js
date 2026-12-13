/* Janela de edicao de scripts, usada pelo editor de telas e pelo de quadros. */
(function (global) {
  'use strict';

  function criar(tag, atributos, texto) {
    var e = document.createElement(tag);
    for (var k in atributos || {}) e.setAttribute(k, atributos[k]);
    if (texto !== undefined) e.textContent = texto;
    return e;
  }

  var dlg = null;
  /* o: {titulo, lista (eventos), scripts, inicial, parametros, contexto (para o AppBrowser)} */
  function abrir(o, aoGravar) {
    var lista = o.lista, scripts = o.scripts || {};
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
      var params = (o.parametros[evento] || []).join(', ');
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
      global.AppBrowser.abrir(o.contexto, function (texto) {
        area.focus();
        area.setRangeText(texto, inicio, fim, 'end');
      });
    };
    dlg.querySelector('.nome').textContent = o.titulo;
    dlg.querySelector('.erro').textContent = '';
    dlg.hidden = false;
    dlg._trocar(o.inicial);
  }

  global.EditorScript = { abrir: abrir, aberto: function () { return !!dlg && !dlg.hidden; } };
})(window);
