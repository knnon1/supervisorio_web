# Supervisório Web – Editor

Sistema Django para desenvolver supervisórios web (SCADA) e gerar um pacote ZIP
somente de execução. Funciona 100% offline: não usa CDN, fontes ou serviços externos.

## Como usar

1. Dê dois cliques em `iniciar_editor.bat` (ou `python manage.py runserver 127.0.0.1:8000 --noreload`).
2. Abra http://127.0.0.1:8000/ e crie um projeto.
3. **Conexões** – cadastre o CLP: Rockwell (Logix ou SLC/MicroLogix), Siemens S7, Mitsubishi MELSEC, Omron, CODESYS / Modbus TCP, OPC UA ou Simulador. Use *Testar*.
4. **Tags** – nome, conexão, endereço no CLP e tipo de dado.
5. **Telas** – crie a tela, adicione itens pela paleta e vincule cada item a uma tag.
6. **Executar no editor** – roda o projeto dentro do editor para testar.
7. **Gerar ZIP do supervisório** – pacote para o computador de operação.

Requisitos do editor: Python 3.9+, `Django`, `pycomm3`, `python-snap7` (ver `requirements.txt`).

## Arquivo base x arquivo gerado

| | Arquivo base (`.svbase` / banco `projetos.sqlite3`) | ZIP gerado |
|---|---|---|
| Conteúdo | projeto editável | servidor + telas + drivers + `projeto.dat` |
| Abre no editor | sim | **não** (a importação recusa) |
| Contém o editor | – | não |

O ZIP gerado precisa apenas de Python instalado no computador de destino: os drivers
(`pycomm3`, `snap7`) vão dentro da pasta `libs/` e o servidor usa só a biblioteca padrão.

## Endereços de tag

- **Rockwell Logix**: nome da tag – `Motor1.Ligado`, `Program:Main.Nivel`, `Vetor[3]`
- **Rockwell SLC/MicroLogix**: `N7:0`, `B3:0/1`, `F8:2`
- **Siemens S7**: `DB1.DBX0.0`, `DB1.DBW2`, `DB1.DBD4`, `M0.0`, `MW10`, `I0.1`, `Q0.0`
  (o tamanho lido vem do tipo de dado da tag; S7-1200/1500: habilitar PUT/GET e DB não otimizado)
- **Mitsubishi MELSEC** (Q, L, iQ-R, iQ-F/FX5 – protocolo MC 3E binário / SLMP via TCP):
  `D100`, `D100.5` (bit; também `D100.F`), `W1A`, `R0`, `SD10`, `TN0`/`CN3` (valor atual),
  `M10`, `X1F`, `Y20`, `B0`, `SM400`, `TS0`/`CS3` (contatos). X, Y, B, W, SB e SW são hexadecimais;
  no iQ-F marque *X/Y em octal*. Dispositivos de bit só aceitam tag BOOL. DINT/REAL ocupam 2 palavras.
  No CLP: abra uma conexão TCP "MC protocol"/"SLMP" em **código binário** na porta usada aqui
  (padrão sugerido 5007) e, para escrever com o CLP em RUN, habilite a escrita online.
- **Omron** (CS, CJ, CP, NJ, NX – FINS/TCP ou FINS/UDP, porta 9600):
  `D100`, `D100.05`, `CIO0.01` (ou `0.01`), `W10`, `H5.03`, `A100`, `E0_100` (banco EM 0),
  `T5`/`C5` (valor atual; tag BOOL lê a flag de conclusão). DINT/REAL ocupam 2 palavras (menos
  significativa primeiro). No FINS/UDP o nó é gerado automaticamente pelo último octeto do IP
  (padrão do Omron). No NJ/NX, as variáveis precisam estar mapeadas em memória CJ (ex.: `AT %D100`).
- **CODESYS / Modbus TCP**: `HR100` (holding register), `IR5` (input register), `C0` (coil),
  `DI3` (entrada discreta), `HR100.3` (bit do registrador), `%MW100` (= `HR100`) ou notação clássica `40101`.
  Deslocamentos começam em 0. DINT/REAL ocupam 2 registradores; se o valor vier absurdo, marque
  *inverter palavras* na conexão. No CODESYS, adicione um *Modbus TCP Slave Device* (ou habilite o servidor
  Modbus do CLP) e mapeie as variáveis. Os drivers Modbus, Mitsubishi e Omron são internos (biblioteca padrão), sem pacote externo.
- **OPC UA** (cliente; Kepware, CODESYS, S7-1500, Ignition, servidores de terceiros): endereço do
  servidor `opc.tcp://IP:porta` e, por tag, o NodeId – `ns=2;s=Canal1.Dispositivo1.Tag1`, `ns=3;i=1001`.
  Na tela da tag, **Procurar no servidor OPC UA** navega pelos objetos do servidor e preenche NodeId,
  nome e tipo. Na escrita o valor é convertido para o tipo do nó no servidor. Segurança: nenhuma ou
  Basic256Sha256 (assinar / assinar e criptografar); com segurança, o certificado do supervisório é
  criado em `pki/` na primeira conexão e precisa ser marcado como confiável no servidor. Usuário e senha
  são opcionais e ficam gravados **sem criptografia** no projeto e no ZIP.
  O ZIP com OPC UA leva bibliotecas compiladas (criptografia): o computador de destino precisa da
  **mesma versão do Python do editor, 64 bits, Windows** (o `iniciar.bat` já chama essa versão).
- **Siemens S7-300/400 via MPI**: o PC não fala MPI direto; é preciso um **adaptador MPI-Ethernet** com
  RFC1006/ISO-on-TCP (Helmholz NETLink PRO, Softing/Deltalogic ACCON-NetLink, IBH Link S7++,
  Process-Informatik S7-LAN, Hilscher NL-MPI...). Informe o **IP do adaptador**, a porta (102) e o
  **endereço MPI da CPU** (normalmente 2). O TSAP é calculado como tipo de conexão + endereço MPI
  (PG, MPI 2 = 01.02); se o manual do adaptador pedir outro, preencha o *TSAP remoto* (ex.: 03.02) ou
  troque o tipo para OP. Endereços de tag iguais ao Siemens Ethernet. Cabos USB/serial (PC Adapter,
  cabo PC/MPI) **não** são suportados.
- **Siemens S7-300/400 via PC Adapter (USB ou RS232)**: usa o driver da própria Siemens (S7ONLINE),
  que vem com o STEP 7 / TIA Portal / SIMATIC NET — instale-o no PC que roda o supervisório. Em
  *Set PG/PC Interface* (Painel de Controle), aponte o ponto de acesso **S7ONLINE** para
  **PC Adapter(MPI)** e ajuste a velocidade (187,5 kbit/s no MPI padrão). No editor informe o ponto de
  acesso (S7ONLINE) e o endereço MPI da CPU. Só Windows; o driver Siemens é de 64 bits, igual ao
  Python do supervisório. A comunicação com o driver segue o protocolo levantado pelo projeto
  libnodave e ainda não foi validada com cabo real.
- **Simulador**: vazio (memória, aceita escrita), `seno:min:max:periodo`, `rampa:min:max:periodo`,
  `aleatorio:min:max`, `pulso:periodo`

## Banco de dados (opcional) — PostgreSQL

Totalmente opcional: sem banco configurado o supervisório funciona igual e o ZIP não leva nada a mais.

1. No servidor PostgreSQL, crie o banco (ex.: `CREATE DATABASE supervisorio;`) e, de preferência, um
   usuário só para o supervisório com permissão de criar tabelas nesse banco.
2. No projeto, menu **Banco de dados → + Adicionar banco**: servidor, porta (5432), banco, usuário e
   senha. Clique em **Testar**: ele conecta e já cria a tabela de histórico.
3. Em cada tag que deve ir para o banco, marque **gravar histórico no banco de dados**:
   - **banda morta**: só grava quando o valor variar mais que isso (0 = qualquer mudança);
   - **gravar também a cada (s)**: grava periodicamente mesmo sem mudança (0 = só ao mudar).
   Mudanças de qualidade (falha de comunicação e volta) sempre são gravadas.

Tabela criada automaticamente (`public.historico` por padrão):
`id, data_hora (timestamptz), tag, valor (número; BOOL vira 0/1), texto, qualidade ('ok' ou 'erro')`,
com índice por tag + data_hora. Exemplo de consulta:
`SELECT data_hora, valor FROM historico WHERE tag = 'Nivel' ORDER BY data_hora DESC LIMIT 100;`

**Gráfico com histórico:** se o projeto tiver banco com histórico, o item Gráfico já abre mostrando a
janela inteira (ex.: últimas 24 h) lida do banco — tags marcadas para gravar histórico — e continua com os
valores ao vivo. Janelas longas são agrupadas pela média (no máximo ~1500 pontos por pena); trechos só
com falha de comunicação aparecem como falha na linha. Para desligar num gráfico, desmarque
*Carregar historico do banco de dados* nas propriedades dele.

A gravação é feita em lote a cada 1 s, numa thread separada. Se o banco cair, os registros ficam na
memória (até 200 mil) e são gravados quando ele voltar; o supervisório continua funcionando. O estado
do banco aparece na barra superior (🗄 nome do banco).

Nos scripts:

```python
db = Application.GetDatabase("Banco1")
linhas = db.Query("SELECT tag, valor FROM historico WHERE data_hora > now() - interval '5 minutes'")
media = db.QueryValue("SELECT avg(valor) FROM historico WHERE tag = %s", "Nivel")
db.Execute("INSERT INTO eventos (texto) VALUES (%s)", "Bomba ligada pelo operador")
pontos = db.GetHistory("Nivel", 60)   # [(data_hora, valor), ...] dos ultimos 60 minutos
```

Use sempre `%s` para os valores (nunca monte o SQL juntando textos). A biblioteca usada é a **pg8000**
(100% Python, vai dentro do ZIP); no editor instale com `pip install pg8000`. A senha do banco vai
gravada no supervisório gerado, como as demais configurações.

## Gráfico de tendência

O item **Gráfico** da paleta mostra até 4 tags (penas) ao longo do tempo. Escolha a tag e a cor de
cada pena, a janela de tempo em segundos (ex.: 60 = último minuto, 3600 = última hora) e a escala:
automática ou fixa (mínimo/máximo). A legenda mostra o valor atual de cada pena; tags BOOL aparecem
como 0/1. Sem banco de dados, o histórico é guardado só pelo navegador desde que o supervisório foi aberto e
se perde ao recarregar a página. Com banco (seção abaixo), o gráfico carrega o histórico gravado.
No editor o gráfico mostra curvas tracejadas de exemplo.

## Classes de objetos (Válvula, Motor, Bomba...)

Uma classe é um objeto desenhado uma vez e usado em várias telas, com **propriedades próprias** e
**animações por peça**. Na página do projeto, abra **Classes de objetos → Nova classe**.

1. **Desenhe** o objeto com as peças da paleta: Forma (círculo, triângulo, válvula, semicírculo,
   seta, linha...), Retângulo, Lâmpada, Texto, Valor, Barra e Imagem.
2. **Crie as propriedades** (clique fora das peças): por exemplo `ligado`, `desligado`, `manutencao`
   (ligado/desligado) e `abertura` (número). Cada uma tem um valor padrão.
3. **Anime as peças**: selecione uma peça e, em *Animações*, adicione regras do tipo
   "Quando `manutencao` estiver ligada → Cor da borda = âmbar". Cada regra mexe só na peça
   selecionada, então cada propriedade pode animar apenas um pedaço do objeto. Além das cores e
   textos da peça, há os efeitos Visível, Piscar, Girar sem parar, Rotação, Opacidade e Deslocar.
   As regras valem de cima para baixo; se duas mudarem a mesma coisa, vale a de baixo.
   A condição "estiver sem comunicação" permite mostrar falha de uma tag.
4. Em *Simular*, mude os valores das propriedades para ver as animações sem precisar do CLP.
5. Textos podem mostrar propriedades: `{abertura:0} %`, `{nome}`. Nas peças Valor, Barra e Lâmpada,
   o campo "Propriedade" liga a peça direto a uma propriedade da classe.

Nas telas, as classes aparecem na paleta em **Classes do projeto**. Cada objeto colocado liga cada
propriedade a uma **tag** ou a um **valor fixo**. Alterar a classe atualiza todos os objetos dela.

Nos scripts, as propriedades são lidas e escritas pelo nome:
`Screen.Item("XV102").manutencao = True` (se a propriedade estiver ligada a uma tag, escreve na tag).

Exemplo pronto: importe `exemplos/Tela_Valvulas.svtela` em **Telas → Importar tela**; a classe
`Valvula` vem junto. Exportar uma tela leva as classes usadas e as janelas delas; o arquivo base leva todas.

### Janela de comandos (popup) ao clicar no objeto

1. Crie uma tela pequena (ex.: 360 × 390) e, em **Propriedades da tela**, escolha
   **Janela de objeto da classe** = `Motor`. Essa tela não vira aba: ela abre como janela.
2. Nos itens dessa tela, o campo Tag oferece as **propriedades do objeto**: `@ligado`, `@falha`...
   Um botão "Ligar" com tag `@ligado` liga o motor que foi clicado: se a propriedade dele estiver
   ligada a uma tag, escreve na tag; se for valor fixo, muda o valor dele na tela.
3. Na classe, em **Nome e tamanho**, escolha **Janela ao clicar** = essa tela.

Botões de navegação também abrem janelas (Ação "Abrir como janela") e fecham ("Fechar esta janela");
Esc ou clicar fora fecha. Nos scripts: `Application.ShowPopup("Motor_Comandos", Me)` e
`Application.ClosePopup()`.

Exemplo pronto: `exemplos/Tela_Motores.svtela` traz a classe `Motor`, a janela `Motor_Comandos`
(Ligar, Desligar, Manutenção, Reconhecer falha, Fechar) e a tela `Motores` com quatro motores.

## Usuários e níveis de acesso

Em **Usuários** (menu do projeto) crie os logins do supervisório com nível de 1 a 9 (ex.: 1 Operador,
5 Supervisor, 9 Administrador). Telas (Propriedades da tela), botões, entradas, navegação e objetos
(seção **Acesso** no painel de propriedades) e tags (*nível mínimo para escrever*) podem exigir um nível.
No supervisório aparece o botão **Entrar** no topo; comandos sem acesso ficam com cadeado.

O servidor confere o nível antes de escrever no CLP e de rodar scripts de clique: uma tag só pode ser escrita
pelo navegador se algum botão/entrada escrever nela, e vale o menor nível entre esses comandos. Opcional:
**Exigir login** (sem login o navegador não recebe telas nem valores) e sair sozinho após N minutos sem operar.
O ZIP leva só o hash das senhas (PBKDF2). Scripts: `Application.User`, `Application.UserLevel`,
`Application.HasAccess(n)`, `Application.Login()`, `Application.Logout()`. Sem usuários, tudo funciona como antes.

## Ajuda

Botão **Ajuda** no topo (ou F1): dicionário pesquisável de itens, classes, janelas, comandos de script,
endereços, usuários e solução de problemas, com exemplos para copiar.

## Importar e exportar tags

Na seção **Tags**, **Importar tags** lê arquivos do software do CLP, mostra o que achou e grava só o que for marcado:

| Origem | Arquivo |
|---|---|
| Studio 5000 / RSLogix 5000 | `.L5X` (abre UDT e AOI) ou `.CSV` (sem os campos das estruturas) |
| ControlLogix / CompactLogix em rede | botão **Ler do CLP** |
| RSLogix 500 | `.CSV` de endereços e símbolos |
| TIA Portal, tabela de tags | `.xlsx`, `.xml`, `.sdf` |
| TIA Portal, DBs | fonte `.db` + `.udt` (DB sem acesso otimizado; informe o número do DB) |
| STEP 7 clássico | símbolos `.sdf` / `.asc`, fonte `.awl` dos DBs |
| Este editor | `.csv` do botão **Exportar tags** (ou `.json`, como `exemplos/ETA/tags_eta.json`) |

Tipos que o supervisório não lê (STRING, BYTE, 64 bits) são contados e deixados de fora. CLPs Siemens não
entregam os nomes pela rede, então a importação é por arquivo. O código fica em `editor/tags_arquivo.py`.

## Tela dividida em quadros

Em **Telas → Nova divisão em quadros** a janela é dividida em partes, com uma tela em cada uma (cabeçalho e
rodapé fixos e o meio trocando, por exemplo). Escolha um modelo, clique em cada quadro para definir a tela
e arraste as divisórias. Cada quadro pode ser dividido de novo em linhas ou colunas (até 16 quadros).

- **Ajuste** da tela no quadro: manter proporção, preencher ou tamanho original com rolagem.
- **Navegação → Abrir no quadro**: o quadro do próprio botão, outro quadro pelo nome ou a janela inteira.
- Por script: `Application.GetFrame("Meio").OpenScreen("Motores", Arg)`; `"_tudo"` é a janela inteira.
- Opções: espessura das divisórias, operador poder arrastá-las e esconder as abas do topo.

## Exportar e importar telas

Na seção **Telas** da página do projeto, **⬇ Exportar** salva a tela num arquivo `.svtela` com itens,
scripts, fundo e as imagens que ela usa. **⬆ Importar tela** (aceita vários arquivos) cria a tela no projeto
atual: se o nome já existir, ela vira "Nome (importada)"; imagens novas são incluídas e imagens com o mesmo
nome e conteúdo diferente são mantidas como estão. As tags **não** são copiadas: o editor avisa quais tags e
telas de destino de navegação faltam no projeto.

## Imagens

Na página do projeto, seção **Imagens**, use **+ Importar imagens** (PNG, JPG, GIF, WEBP, BMP ou SVG, até
10 MB cada, várias de uma vez). Importar outro arquivo com o mesmo nome substitui a imagem. O formato é
conferido pelo conteúdo do arquivo e o nome é ajustado para letras, números, `_` e `-`.

- Item **Imagem** (paleta do editor de telas): mostra uma imagem com ajuste (ajustar, preencher, esticar);
  opcionalmente ligado a uma tag, troca para a *imagem com tag ligada* (ex.: bomba desligada/ligada).
- **Imagem de fundo da tela**: em *Propriedades da tela*, com ajuste (preencher, ajustar, esticar, centralizada).
- Scripts podem trocar a imagem: `Me.imagem = "bomba_ligada.png"`.
- As imagens ficam no banco do editor, vão junto no arquivo base (`.svbase`) e no ZIP (`web/imagens/`).
  Excluir uma imagem em uso gera aviso em *Gerar e salvar*.

## Scripts (Python, no estilo do Elipse E3)

Scripts são trechos de Python ligados a eventos, como no E3. Rodam no servidor do supervisório
(no editor e no ZIP gerado); o navegador só recebe a lista de eventos, nunca o código.

| Onde | Eventos | Como editar |
|---|---|---|
| Item de tela | `Click`, `DblClick`, `MouseDown`, `MouseUp`; Entrada também `Validate` | editor da tela → selecione o item → *Scripts do item* |
| Tela | `OnPreShow` (`Arg`), `OnShow`, `OnHide` | editor da tela → clique no fundo → *Scripts da tela* |
| Tag | `OnRead` (`Value`), `OnValueChanged` (`Value`, `OldValue`) | editar a tag |
| Projeto | `Global`, `OnStartRunning`, `OnStopRunning` | botão *Scripts do projeto* |

Objetos: `Me` (item, tela ou tag do evento), `Screen.Item("Botao1")`, `Application.GetObject("Tag")`
(`.Value`, `.Good`), `Application.GetValue/SetValue/ToggleValue`, `Application.OpenScreen("Tela", Arg)`,
`Application.Trace(...)`, `Tags["Nivel"]` (leitura e escrita), `MsgBox("...")`, `RGB(r, g, b)`, `print`.
Propriedades de item aceitam os nomes do E3 (`Visible`, `Enabled`, `Caption`/`Text`, `ForegroundColor`,
`BackgroundColor`, `X`, `Y`, `Width`, `Height`, `Value`) e os nomes do editor (`texto`, `cor`, `fundo`...).
Cada item tem um **nome** (Botao1, Texto2...), editável no painel de propriedades.
No editor de scripts, o botão **🔍 AppBrowser** (ou Ctrl+Espaço) mostra os itens da tela, as telas,
as tags e as funções; ao escolher um objeto aparecem as propriedades e métodos dele, com descrição e
exemplo, e **Colar** insere a expressão no ponto do cursor.

```python
# Click de um botão
if Tags["Nivel"] > LIMITE:          # LIMITE definido no script Global
    MsgBox("Nível alto!")
else:
    Tags["Bomba"] = True
    Screen.Item("Status").Caption = "Bomba ligada"
    Screen.Item("Status").BackgroundColor = RGB(0, 128, 0)
```

Comportamento:
- Mudanças de propriedades feitas por script valem para o navegador que gerou o evento até a tela ser
  reaberta (como no Viewer do E3). `MsgBox` não bloqueia o script: a mensagem aparece no navegador.
- `Validate` na Entrada: `Cancel = True` impede a escrita.
- A escrita em tag entra na fila do CLP; o valor novo aparece na leitura seguinte.
- Os scripts rodam um de cada vez; um script que passe de 5 s é interrompido (laço infinito).
  Erros aparecem no aviso da tela e no log (janela do `iniciar.bat`).
- `OnValueChanged` também dispara na primeira leitura depois que o supervisório inicia.
- Erro de sintaxe é recusado ao salvar.
- **Segurança:** o script é Python completo, com acesso ao computador do servidor. Só quem edita o
  projeto escreve scripts; o navegador apenas dispara eventos já existentes.

## Estrutura

- `editor/` – app Django (modelos, telas do editor, exportador em `servicos.py`)
- `nucleo/` – drivers e motor de leitura, usados pelo editor e copiados para o ZIP
- `runtime_base/` – servidor e páginas do supervisório gerado (`widgets.js` é compartilhado com o editor)
