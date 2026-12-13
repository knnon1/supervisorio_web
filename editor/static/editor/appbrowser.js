/* AppBrowser do editor de scripts (inspirado no AppBrowser do Elipse E3):
 * arvore de objetos com pesquisa, propriedades e metodos do objeto escolhido,
 * descricao com exemplo e "Colar" da expressao no script. */
(function (global) {
  'use strict';

  // nomes do E3 para propriedades dos itens (o servidor aceita os dois nomes)
  var APELIDOS = { texto: 'Caption', cor: 'ForegroundColor', fundo: 'BackgroundColor' };

  var APLICACAO = [
    { n: 'GetObject', t: 'm', a: '("Tag")', d: 'Retorna o objeto de uma tag. Use .Value para ler ou escrever, .Good para saber se a comunicacao esta boa.',
      ex: 'tag = Application.GetObject("Nivel")\nif tag.Good and tag.Value > 80:\n    MsgBox("Nivel alto")' },
    { n: 'GetValue', t: 'm', a: '("Tag")', d: 'Le o valor atual de uma tag.', ex: 'nivel = Application.GetValue("Nivel")' },
    { n: 'SetValue', t: 'm', a: '("Tag", valor)', d: 'Escreve um valor na tag (vai para a fila de escrita do CLP).', ex: 'Application.SetValue("SP", 50)' },
    { n: 'ToggleValue', t: 'm', a: '("Tag")', d: 'Alterna a tag entre dois valores (padrao True/False).', ex: 'Application.ToggleValue("Bomba")' },
    { n: 'OpenScreen', t: 'm', a: '("Tela", Arg)', d: 'Abre uma tela no navegador que gerou o evento. Arg chega no evento OnPreShow da tela aberta. Numa tela dividida, abre no quadro onde o script esta. So em scripts de tela ou de item.',
      ex: 'Application.OpenScreen("Detalhe", "Bomba 1")' },
    { n: 'GetFrame', t: 'm', a: '("Quadro")', d: 'Quadro de uma tela dividida. Use .OpenScreen("Tela", Arg) para trocar a tela dele. GetFrame("_tudo") e a janela inteira. So em scripts de tela ou de item.',
      ex: 'Application.GetFrame("Meio").OpenScreen("Detalhe", "Bomba 1")' },
    { n: 'ShowPopup', t: 'm', a: '("Tela", Objeto)', d: 'Abre a tela como janela (popup) sobre a tela atual. Se Objeto for um objeto de classe (ex.: Me), os itens da janela que usam @propriedade agem sobre ele.',
      ex: 'Application.ShowPopup("Motor_Comandos", Me)' },
    { n: 'ClosePopup', t: 'm', a: '()', d: 'Fecha a janela (popup) aberta.', ex: 'Application.ClosePopup()' },
    { n: 'User', t: 'p', ro: true, d: 'Usuario que entrou no navegador que disparou o script ("" = ninguem entrou). Em scripts de tag e de projeto e sempre "".',
      ex: 'Application.Trace("Comando de", Application.User)' },
    { n: 'UserLevel', t: 'p', ro: true, d: 'Nivel de acesso (0 a 9) do usuario que entrou no navegador; 0 = sem login.',
      ex: 'if Application.UserLevel < 5:\n    MsgBox("Somente supervisor")' },
    { n: 'HasAccess', t: 'm', a: '(nivel)', d: 'True se o usuario do navegador tem pelo menos este nivel.',
      ex: 'if Application.HasAccess(5):\n    Tags["SP"] = 80\nelse:\n    Application.Login()' },
    { n: 'Login', t: 'm', a: '()', d: 'Abre a janela de login (usuario e senha) no navegador. So em scripts de tela ou de item.', ex: 'Application.Login()' },
    { n: 'Logout', t: 'm', a: '()', d: 'Encerra a sessao do usuario no navegador. So em scripts de tela ou de item.', ex: 'Application.Logout()' },
    { n: 'Trace', t: 'm', a: '("texto")', d: 'Escreve uma linha no log (janela do servidor).', ex: 'Application.Trace("Valor:", Tags["Nivel"])' },
    { n: 'IsWebViewer', t: 'm', a: '()', d: 'True quando o script foi disparado por um navegador (tela ou item); False em scripts de tag e de projeto.', ex: 'if Application.IsWebViewer():\n    MsgBox("ok")' },
    { n: 'GetComputerName', t: 'm', a: '()', d: 'Nome do computador onde o servidor do supervisorio esta rodando.', ex: 'Application.Trace(Application.GetComputerName())' },
    { n: 'GetDatabase', t: 'm', a: '(nome)', d: 'Banco de dados configurado no projeto (secao Banco de dados). Metodos: Query(sql, *param) -> lista de dicts; QueryValue(sql, *param) -> primeiro valor; Execute(sql, *param) -> linhas afetadas; GetHistory(tag, minutos) -> [(data_hora, valor)]. Use %s nos parametros (nunca monte o SQL juntando textos).', ex: 'db = Application.GetDatabase("Banco1")\nmedia = db.QueryValue("SELECT avg(valor) FROM historico WHERE tag = %s AND data_hora > now() - interval \'1 hour\'", "Nivel")\nMsgBox(f"Media da ultima hora: {media:.1f}")' }
  ];

  var GLOBAIS = [
    { n: 'MsgBox', t: 'm', a: '("texto")', d: 'Mostra uma mensagem no navegador que gerou o evento. Nao pausa o script. Em scripts de tag/projeto vai para o log.', ex: 'MsgBox("Operacao concluida")', livre: true },
    { n: 'RGB', t: 'm', a: '(r, g, b)', d: 'Monta uma cor (#rrggbb) para as propriedades de cor.', ex: 'Screen.Item("Texto1").BackgroundColor = RGB(255, 0, 0)', livre: true },
    { n: 'Tags', t: 'p', a: '["Tag"]', d: 'Atalho para ler e escrever tags: Tags["Nivel"] le, Tags["SP"] = 50 escreve.', ex: 'Tags["SP"] = Tags["SP"] + 1', livre: true },
    { n: 'print', t: 'm', a: '("texto")', d: 'Escreve no log (janela do servidor).', ex: 'print("Nivel mudou para", Value)', livre: true }
  ];

  var TAG = [
    { n: 'Value', t: 'p', d: 'Valor atual da tag. Atribuir um valor escreve no CLP (o valor novo aparece na proxima leitura).', ex: '{o}.Value = 10' },
    { n: 'Good', t: 'p', ro: true, d: 'True quando a ultima leitura teve sucesso.', ex: 'if {o}.Good:\n    print({o}.Value)' },
    { n: 'Quality', t: 'p', ro: true, d: 'Qualidade no padrao OPC: 192 = boa, 0 = ruim.', ex: 'q = {o}.Quality' },
    { n: 'Name', t: 'p', ro: true, d: 'Nome da tag.', ex: 'print({o}.Name)' }
  ];

  var TELA = [
    { n: 'Item', t: 'm', a: '("Nome")', d: 'Retorna um item da tela pelo nome.', ex: '{o}.Item("Botao1").Visible = False' },
    { n: 'Name', t: 'p', ro: true, d: 'Nome da tela.', ex: 'MsgBox({o}.Name)' },
    { n: 'Count', t: 'p', ro: true, d: 'Quantidade de itens na tela.', ex: 'print({o}.Count)' }
  ];

  var COMUNS_ITEM = [
    { n: 'Name', t: 'p', ro: true, d: 'Nome do item (o mesmo do campo Nome nas propriedades).', ex: 'MsgBox({o}.Name)' },
    { n: 'Visible', t: 'p', d: 'Mostra (True) ou esconde (False) o item.', ex: '{o}.Visible = False' },
    { n: 'Enabled', t: 'p', d: 'Habilita (True) ou desabilita (False) o clique no item.', ex: '{o}.Enabled = False' },
    { n: 'X', t: 'p', d: 'Posicao horizontal em pixels.', ex: '{o}.X = {o}.X + 10' },
    { n: 'Y', t: 'p', d: 'Posicao vertical em pixels.', ex: '{o}.Y = 100' },
    { n: 'Width', t: 'p', d: 'Largura em pixels.', ex: '{o}.Width = 200' },
    { n: 'Height', t: 'p', d: 'Altura em pixels.', ex: '{o}.Height = 40' },
    { n: 'Screen', t: 'p', ro: true, d: 'Tela onde o item esta.', ex: 'MsgBox({o}.Screen.Name)' }
  ];

  function el(tag, cls, texto) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (texto !== undefined) e.textContent = texto;
    return e;
  }

  function aspas(s) { return '"' + String(s).replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"'; }

  function membrosDoItem(item) {
    var def = global.Widgets.tipos[item.tipo] || { props: [], nome: item.tipo };
    var lista = COMUNS_ITEM.slice();
    if (def.props.some(function (p) { return p.c === 'tag'; })) {
      lista.splice(1, 0, { n: 'Value', t: 'p', d: 'Valor da tag ligada ao item' + (item.tag ? ' (' + item.tag + ')' : ' (nenhuma no momento)') + '. Atribuir escreve no CLP.', ex: '{o}.Value = 1' });
    }
    def.props.forEach(function (p) {
      if (p.c === 'tag') return;
      var nome = APELIDOS[p.c] || p.c;
      var desc = p.r + (APELIDOS[p.c] ? ' (tambem aceita .' + p.c + ')' : '') + '.';
      var exemplo = p.t === 'cor' || p.t === 'corop' ? '{o}.' + nome + ' = RGB(255, 0, 0)'
        : p.t === 'bool' ? '{o}.' + nome + ' = True'
        : p.t === 'numero' ? '{o}.' + nome + ' = 10'
        : p.t === 'imagem' ? '{o}.' + nome + ' = "bomba_ligada.png"  # nome de uma imagem do projeto'
        : '{o}.' + nome + ' = "novo texto"';
      lista.push({ n: nome, t: 'p', d: desc + ' Valor atual: ' + JSON.stringify(item[p.c]), ex: exemplo });
    });
    return lista;
  }

  /* Monta a arvore. ctx: {tela, itens, tags, telas, dono} (dono = item do script ou null = tela) */
  function montarArvore(ctx) {
    var raizTela = { nome: 'Tela ' + ctx.tela.nome + (ctx.dono ? '' : ' (Me)'), icone: '▦', expr: ctx.dono ? 'Screen' : 'Me',
      membros: TELA, filhos: [], aberto: true };
    ctx.itens.forEach(function (item) {
      var def = global.Widgets.tipos[item.tipo] || { nome: item.tipo, icone: '?' };
      var eu = ctx.dono && ctx.dono === item;
      raizTela.filhos.push({ nome: item.nome + (eu ? ' (Me)' : ''), detalhe: def.nome, icone: def.icone,
        expr: eu ? 'Me' : 'Screen.Item(' + aspas(item.nome) + ')', membros: membrosDoItem(item) });
    });
    var telas = { nome: 'Telas do projeto', icone: '▤', expr: 'Application', membros: [], filhos: [] };
    ctx.telas.forEach(function (n) {
      telas.filhos.push({ nome: n, icone: '▦', expr: 'Application',
        membros: [{ n: 'OpenScreen', t: 'm', a: '(' + aspas(n) + ')', d: 'Abre a tela "' + n + '".', ex: 'Application.OpenScreen(' + aspas(n) + ')' }] });
    });
    var tags = { nome: 'Tags', icone: '⌁', expr: 'Tags', membros: [], filhos: [], aberto: true };
    ctx.tags.forEach(function (t) {
      tags.filhos.push({ nome: t.nome, detalhe: t.tipo + (t.descricao ? ' - ' + t.descricao : ''), icone: '∿',
        expr: 'Application.GetObject(' + aspas(t.nome) + ')', membros: TAG,
        atalho: 'Tags[' + aspas(t.nome) + ']' });
    });
    return [
      { nome: 'Application', icone: '▣', expr: 'Application', membros: APLICACAO, aberto: true, filhos: [raizTela, telas] },
      tags,
      { nome: 'Funcoes globais', icone: 'ƒ', expr: '', membros: GLOBAIS, filhos: [] }
    ];
  }

  function expressao(no, m) {
    if (m.livre) return m.n + (m.a || '');
    if (no.atalho && m.n === 'Value') return no.atalho;
    return (no.expr ? no.expr + '.' : '') + m.n + (m.t === 'm' ? (m.a || '()') : '');
  }

  var janela = null;

  function abrir(ctx, aoColar) {
    if (!janela) {
      janela = el('div', 'appbrowser');
      janela.innerHTML =
        '<div class="ab-caixa">' +
        '<div class="ab-topo"><b>AppBrowser</b><input type="search" class="ab-busca" placeholder="Pesquisar itens, tags, telas..."><span class="ab-espaco"></span><button type="button" class="ab-fechar" title="Fechar">✕</button></div>' +
        '<div class="ab-corpo"><div class="ab-arvore"></div><div class="ab-membros"></div><div class="ab-ajuda"></div></div>' +
        '<div class="ab-rodape"><textarea class="ab-expr" spellcheck="false" rows="2"></textarea>' +
        '<div class="ab-botoes"><button type="button" class="btn primario ab-colar">Colar</button><button type="button" class="btn ab-cancelar">Cancelar</button></div></div>' +
        '</div>';
      document.body.appendChild(janela);
      janela.querySelector('.ab-fechar').addEventListener('click', fechar);
      janela.querySelector('.ab-cancelar').addEventListener('click', fechar);
      janela.querySelector('.ab-colar').addEventListener('click', function () { colar(); });
      janela.querySelector('.ab-busca').addEventListener('input', function () { desenharArvore(); });
      janela.addEventListener('keydown', function (ev) {
        if (ev.key === 'Escape') { ev.stopPropagation(); fechar(); }
        if (ev.key === 'Enter' && ev.target.classList.contains('ab-expr') && !ev.shiftKey) { ev.preventDefault(); colar(); }
      });
    }
    var estado = { arvore: montarArvore(ctx), no: null, membro: null };
    janela._estado = estado;
    janela._aoColar = aoColar;
    janela.querySelector('.ab-busca').value = '';
    janela.querySelector('.ab-expr').value = '';
    janela.hidden = false;
    // comeca no proprio item do script (ou na tela)
    var inicial = estado.arvore[0].filhos[0];
    if (ctx.dono) inicial.filhos.forEach(function (f) { if (f.expr === 'Me') inicial = f; });
    selecionarNo(inicial);
    janela.querySelector('.ab-busca').focus();
  }

  function fechar() { if (janela) janela.hidden = true; }

  function colar() {
    var texto = janela.querySelector('.ab-expr').value;
    fechar();
    if (texto && janela._aoColar) janela._aoColar(texto);
  }

  function desenharArvore() {
    var estado = janela._estado;
    var caixa = janela.querySelector('.ab-arvore');
    var filtro = janela.querySelector('.ab-busca').value.trim().toLowerCase();
    caixa.innerHTML = '';
    function linha(no, nivel) {
      var l = el('div', 'ab-no' + (no === estado.no ? ' sel' : ''));
      l.style.paddingLeft = (6 + nivel * 16) + 'px';
      var seta = el('span', 'ab-seta', no.filhos && no.filhos.length ? (no.aberto || filtro ? '▾' : '▸') : '');
      seta.addEventListener('click', function (ev) { ev.stopPropagation(); no.aberto = !no.aberto; desenharArvore(); });
      l.appendChild(seta);
      l.appendChild(el('span', 'ab-icone', no.icone || ''));
      l.appendChild(el('span', 'ab-nome', no.nome));
      if (no.detalhe) l.appendChild(el('span', 'ab-detalhe', no.detalhe));
      l.addEventListener('click', function () { selecionarNo(no); });
      l.addEventListener('dblclick', function () { no.aberto = !no.aberto; desenharArvore(); });
      return l;
    }
    function bate(no) {
      return (no.nome + ' ' + (no.detalhe || '')).toLowerCase().indexOf(filtro) >= 0;
    }
    function temBate(no) { return bate(no) || (no.filhos || []).some(temBate); }
    function percorrer(nos, nivel) {
      nos.forEach(function (no) {
        if (filtro && !temBate(no)) return;
        caixa.appendChild(linha(no, nivel));
        if (no.filhos && (no.aberto || filtro)) percorrer(no.filhos, nivel + 1);
      });
    }
    percorrer(estado.arvore, 0);
    if (!caixa.children.length) caixa.appendChild(el('div', 'ab-vazio', 'Nada encontrado.'));
    var sel = caixa.querySelector('.sel');
    if (sel && sel.scrollIntoView) sel.scrollIntoView({ block: 'nearest' });
  }

  function selecionarNo(no) {
    var estado = janela._estado;
    estado.no = no;
    estado.membro = null;
    desenharArvore();
    var caixa = janela.querySelector('.ab-membros');
    caixa.innerHTML = '';
    var props = no.membros.filter(function (m) { return m.t === 'p'; });
    var metodos = no.membros.filter(function (m) { return m.t === 'm'; });
    function grupo(titulo, lista) {
      if (!lista.length) return;
      caixa.appendChild(el('div', 'ab-grupo', '▾ (' + lista.length + ') ' + titulo));
      lista.forEach(function (m) {
        var l = el('div', 'ab-membro');
        l.appendChild(el('span', 'ab-tipo ' + (m.t === 'm' ? 'metodo' : 'prop'), m.t === 'm' ? '≡' : (m.ro ? '◇' : '◆')));
        l.appendChild(el('span', '', m.n));
        l.addEventListener('click', function () { selecionarMembro(m, l); });
        l.addEventListener('dblclick', function () { selecionarMembro(m, l); colar(); });
        caixa.appendChild(l);
      });
    }
    grupo('Propriedades', props);
    grupo('Metodos', metodos);
    if (!no.membros.length) caixa.appendChild(el('div', 'ab-vazio', 'Selecione um objeto filho.'));
    janela.querySelector('.ab-expr').value = no.atalho || no.expr || '';
    var ajuda = janela.querySelector('.ab-ajuda');
    ajuda.innerHTML = '';
    ajuda.appendChild(el('h3', '', no.nome.replace(' (Me)', '')));
    ajuda.appendChild(el('p', '', no.detalhe ? no.detalhe : 'Escolha uma propriedade ou metodo para ver a descricao e um exemplo.'));
    if (no.atalho) ajuda.appendChild(el('p', '', 'Atalho: ' + no.atalho + ' le e escreve o valor da tag.'));
  }

  function selecionarMembro(m, linha) {
    var estado = janela._estado, no = estado.no;
    estado.membro = m;
    Array.prototype.forEach.call(janela.querySelectorAll('.ab-membro'), function (x) { x.classList.toggle('sel', x === linha); });
    var expr = expressao(no, m);
    janela.querySelector('.ab-expr').value = expr;
    var ajuda = janela.querySelector('.ab-ajuda');
    ajuda.innerHTML = '';
    ajuda.appendChild(el('h3', '', m.n));
    ajuda.appendChild(el('p', 'ab-sub', (m.t === 'm' ? 'Metodo' : 'Propriedade') + (m.ro ? ' somente leitura' : '')));
    ajuda.appendChild(el('p', '', m.d));
    if (m.ex) {
      ajuda.appendChild(el('p', 'ab-sub', 'Exemplo:'));
      ajuda.appendChild(el('pre', '', m.ex.replace(/\{o\}/g, no.expr || 'obj')));
    }
    var ancora = APLICACAO.indexOf(m) >= 0 ? 'cmd-app-' + m.n : GLOBAIS.indexOf(m) >= 0 ? 'cmd-' + m.n
      : TAG.indexOf(m) >= 0 ? 'cmd-tag-' + m.n : TELA.indexOf(m) >= 0 ? 'cmd-tela-' + m.n
      : COMUNS_ITEM.indexOf(m) >= 0 ? 'cmd-item-' + m.n : 'itens';
    var mais = el('a', 'ab-mais', 'Abrir na Ajuda');
    mais.href = (global.URL_AJUDA || '/ajuda/') + '#' + ancora;
    mais.target = '_blank';
    mais.rel = 'noopener';
    ajuda.appendChild(mais);
  }

  global.AppBrowser = { abrir: abrir,
    /* usado tambem pela pagina de Ajuda */
    catalogo: { aplicacao: APLICACAO, globais: GLOBAIS, tag: TAG, tela: TELA, item: COMUNS_ITEM, apelidos: APELIDOS } };
})(window);
