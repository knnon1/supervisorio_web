/* Pagina Importar tags: mostra so as opcoes do CLP escolhido e monta a lista para marcar.
   A lista pode ter dezenas de milhares de linhas, entao o DOM recebe 300 por vez. */
(function () {
  var conexao = document.getElementById('conexao');
  if (!conexao) return;

  function ajustar() {
    var tipo = conexao.options[conexao.selectedIndex].dataset.tipo;
    document.querySelectorAll('[data-familia]').forEach(function (e) {
      var outra = e.dataset.familia === 'siemens' ? 'rockwell' : 'siemens';
      e.hidden = tipo.indexOf(outra) === 0;
    });
    document.querySelectorAll('[data-tipos]').forEach(function (b) { b.hidden = b.dataset.tipos !== tipo; });
  }
  conexao.addEventListener('change', ajustar);
  ajustar();
  document.getElementById('form-ler').addEventListener('submit', function (ev) {
    var b = ev.submitter;
    if (b && b.value === 'clp') b.lastChild.textContent = 'Lendo do CLP...';
  });

  var dados = document.getElementById('dados-tags'), corpo = document.getElementById('corpo-tags');
  if (!dados || !corpo) return;
  var tags = JSON.parse(dados.textContent), PASSO = 300, visiveis = PASSO, filtradas = tags;
  var filtro = document.getElementById('filtro'), situacao = document.getElementById('situacao');
  var todas = document.getElementById('todas'), mais = document.getElementById('mais');
  var contagem = document.getElementById('contagem'), importar = document.getElementById('importar');
  var ROTULO = { nova: 'nova', igual: 'já existe, igual', existe: 'já existe, diferente', endereco: 'endereço já usado' };
  // listas grandes comecam desmarcadas: ninguem quer milhares de tags sem perceber
  var marcar = tags.length <= 200;
  tags.forEach(function (t) {
    t.marcada = marcar && (t.situacao === 'nova' || t.situacao === 'existe');
    t.busca = (t.nome + ' ' + t.simbolo + ' ' + t.endereco + ' ' + t.descricao).toLowerCase();
  });

  function celula(tr, texto, tag) {
    var td = document.createElement('td'), alvo = td;
    if (tag) { alvo = document.createElement(tag); td.appendChild(alvo); }
    alvo.textContent = texto;
    tr.appendChild(td);
    return td;
  }
  function linha(t) {
    var tr = document.createElement('tr'), td = document.createElement('td'), c = document.createElement('input');
    c.type = 'checkbox'; c.checked = t.marcada; c.setAttribute('aria-label', t.nome);
    c.addEventListener('change', function () { t.marcada = c.checked; contar(); });
    td.appendChild(c); tr.appendChild(td);
    celula(tr, t.nome, 'b').title = t.simbolo;
    celula(tr, t.endereco || '—', t.endereco ? 'code' : null);
    celula(tr, t.tipo); celula(tr, t.descricao);
    var s = celula(tr, ROTULO[t.situacao] + (t.igual ? ' por ' + t.igual : ''), 'span');
    s.firstChild.className = 'etiqueta sit-' + t.situacao;
    return tr;
  }
  function contar() {
    var n = tags.filter(function (t) { return t.marcada; }).length;
    var f = filtradas.filter(function (t) { return t.marcada; }).length;
    contagem.textContent = n + ' marcada(s) de ' + tags.length + (filtradas.length !== tags.length ? ' · ' + filtradas.length + ' no filtro' : '');
    importar.textContent = n ? 'Importar ' + n + ' tag(s)' : 'Importar';
    importar.disabled = !n;
    todas.checked = !!f && f === filtradas.length;
    todas.indeterminate = !!f && f < filtradas.length;
  }
  function desenhar() {
    corpo.textContent = '';
    var pedaco = document.createDocumentFragment();
    filtradas.slice(0, visiveis).forEach(function (t) { pedaco.appendChild(linha(t)); });
    corpo.appendChild(pedaco);
    mais.hidden = filtradas.length <= visiveis;
    mais.textContent = 'Mostrar mais (' + (filtradas.length - visiveis) + ' restantes)';
    contar();
  }
  function filtrar() {
    var partes = filtro.value.toLowerCase().split(/\s+/).filter(Boolean), s = situacao.value;
    filtradas = tags.filter(function (t) {
      if (s === 'marcada' && !t.marcada) return false;
      if (s === 'nova' && t.situacao !== 'nova') return false;
      if (s === 'existe' && t.situacao !== 'existe' && t.situacao !== 'igual') return false;
      return partes.every(function (p) { return t.busca.indexOf(p) >= 0; });
    });
    visiveis = PASSO;
    desenhar();
  }
  filtro.addEventListener('input', filtrar);
  filtro.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') ev.preventDefault(); });
  situacao.addEventListener('change', filtrar);
  mais.addEventListener('click', function () { visiveis += PASSO; desenhar(); });
  todas.addEventListener('change', function () {
    filtradas.forEach(function (t) { t.marcada = todas.checked; });
    desenhar();
  });
  document.getElementById('form-gravar').addEventListener('submit', function () {
    document.getElementById('linhas').value = JSON.stringify(tags.filter(function (t) { return t.marcada; }).map(function (t) {
      var copia = Object.assign({}, t);
      ['marcada', 'busca', 'simbolo', 'situacao', 'igual'].forEach(function (k) { delete copia[k]; });
      return copia;
    }));
  });
  desenhar();
})();
