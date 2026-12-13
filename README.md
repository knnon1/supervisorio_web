# Supervisório Web

Editor para criar supervisórios SCADA que rodam no navegador. Você desenha as telas, liga os itens às tags do CLP, escreve scripts e gera um **pacote ZIP só de execução** para o computador da operação.

Tudo funciona **offline**: não usa CDN, fontes nem serviços externos.

## O que dá para fazer

- **Conexões com CLPs**:
  - Rockwell (ControlLogix, CompactLogix e Micro800; SLC 500 e MicroLogix)
  - Siemens S7 (300/400/1200/1500, também via MPI com adaptador Ethernet ou cabo PC Adapter)
  - Mitsubishi MELSEC (MC 3E / SLMP)
  - Omron FINS (TCP e UDP)
  - CODESYS / Modbus TCP
  - OPC UA
  - Simulador, para testar sem CLP
- **Editor de telas** com paleta de itens:
  - texto, valor, lâmpada, botão, entrada, barra
  - retângulo, imagem, forma (válvula, seta, linha…)
  - navegação, gráfico de tendência
  - objetos de classe
- **Classes de objetos** (Motor, Válvula, Bomba…):
  - desenho reutilizável, com animações por peça
  - janela de comandos (popup) que abre ao clicar no objeto
- **Scripts em Python no estilo do Elipse E3**, em três lugares:
  - eventos de tela (`OnShow`, `OnHide`…)
  - eventos de item (`Click`, `Validate`…)
  - eventos de tag e de projeto
  - O AppBrowser mostra todos os comandos com exemplos.
- **Usuários com níveis de acesso de 1 a 9**:
  - login no supervisório e cadeado nos comandos e telas restritos
  - o servidor confere o nível antes de escrever no CLP
- **Histórico em PostgreSQL** (opcional) para os gráficos de tendência.
- **Importar e exportar tags**: lê listas do Studio 5000, RSLogix 500, TIA Portal e STEP 7, e direto de CLPs Logix.
- **Tela dividida em quadros**: cabeçalho, menu, área principal e rodapé, cada um com sua tela.
- **Importar e exportar telas** (`.svtela`) e o projeto inteiro (`.svbase`).
- **Ajuda embutida** (tecla F1): dicionário de itens, classes, comandos de script, usuários e solução de problemas.

## Como rodar o editor

Requisitos: **Python 3.9 ou mais novo**.

```powershell
git clone https://github.com/knnon1/supervisorio_web.git
cd supervisorio_web
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000 --noreload
```

Depois, abra http://127.0.0.1:8000/.

No Windows também dá para usar o `iniciar_editor.bat`: ele aplica as migrações, abre o navegador e sobe o editor.

O banco `projetos.sqlite3` é criado na primeira execução. Ele guarda os seus projetos e **não vai para o repositório**.

### Dependências

| Pacote | Para quê |
|---|---|
| `Django` | o editor |
| `pycomm3` | CLPs Rockwell |
| `python-snap7` | CLPs Siemens S7 |
| `asyncua` | OPC UA |
| `pg8000` | opcional, histórico em PostgreSQL |

## Fluxo de trabalho

1. **Projeto**: crie um projeto novo, ou abra um arquivo base `.svbase`.
2. **Conexões**: cadastre o CLP e use *Testar*.
3. **Tags**: informe nome, conexão, endereço no CLP e tipo de dado.
4. **Telas**: monte a tela pela paleta e ligue cada item a uma tag.
5. **Executar**: roda o projeto dentro do editor para testar.
6. **Gerar ZIP**: gera o pacote do supervisório para o computador da operação.
   - O ZIP **não contém o editor**.
   - No destino ele precisa apenas de Python, porque os drivers vão dentro do pacote.

## Exemplos

A pasta [`exemplos/`](exemplos) tem telas prontas para importar em *Telas → Importar tela*:

| Arquivo | Mostra |
|---|---|
| `Tela_Exemplo.svtela` | itens básicos ligados a tags |
| `Tela_Valvulas.svtela` | classe Válvula com animações |
| `Tela_Motores.svtela` | classe Motor com janela de comandos (liga, desliga, manutenção) |
| `Tela_Quadros.svtela` | tela dividida em quadros: cabeçalho, menu, área principal que troca e rodapé (usa as tags de `ETA/tags_eta.json`) |
| `Tela_Demonstracao.svtela` | todos os tipos de item e vários scripts |

### Projeto completo: ETA (estação de tratamento de água)

A pasta [`exemplos/ETA/`](exemplos/ETA) tem 6 telas de um projeto realista, todas com o mesmo cabeçalho e menu de navegação:

| Tela | Conteúdo |
|---|---|
| Visão geral | sinóptico com tanques, bombas e válvulas (objetos de classe), filtro, indicadores e resumo de alarmes |
| Bombeamento | as três bombas com comandos, partida sequencial e parada geral por script, e o modo manual/automático |
| Qualidade | pH, turbidez e cloro com faixas, dosadora de cloro com `Validate` e verificação por script |
| Tendências | gráficos de níveis e do recalque, com botões de período que mudam o gráfico por script |
| Alarmes | lista de alarmes com linha que muda de cor, resumo, reconhecimento e simulação de falhas |
| Ajustes | setpoints com validação de faixa; exige nível 5 e o botão "Restaurar valores padrão" exige nível 8 |

Para usar:
1. Crie uma conexão **Simulador** chamada `simulador`.
2. Em *Tags → Importar tags*, envie o [`tags_eta.json`](exemplos/ETA/tags_eta.json) para criar as 32 tags.
3. Importe os 6 arquivos `.svtela`, na ordem.

O script [`gerar_eta.py`](exemplos/ETA/gerar_eta.py) gera tudo de novo se você quiser alterar o desenho.

### Tela de demonstração

A `Tela_Demonstracao` usa 8 tags de uma conexão do tipo Simulador. Crie-as no projeto antes de importar:

| Tag | Tipo | Endereço no Simulador |
|---|---|---|
| Demo_Nivel | REAL | `seno:10:90:40` |
| Demo_Temp | REAL | `rampa:20:80:60` |
| Demo_Vazao | REAL | `aleatorio:12:18` |
| Demo_Alarme | BOOL | `pulso:8` |
| Demo_Bomba | BOOL | (vazio) |
| Demo_Valvula | BOOL | (vazio) |
| Demo_SP | INT | (vazio) |
| Demo_Modo | INT | (vazio) |

## Estrutura

```
config/         configuração do Django
editor/         app do editor: modelos, telas, formulários, exportador (servicos.py)
nucleo/         drivers, motor de leitura, scripts e controle de acesso
                (usado pelo editor e copiado para o ZIP)
runtime_base/   servidor e páginas do supervisório gerado
                (web/widgets.js é compartilhado com o editor)
exemplos/       telas de exemplo (.svtela)
```

## Documentação

- [`LEIAME.md`](LEIAME.md) traz os detalhes:
  - endereços de tag de cada CLP
  - banco de dados e histórico
  - classes e janelas
  - usuários
  - scripts
- No editor, a **Ajuda** (botão no canto superior direito ou F1) funciona como um dicionário pesquisável de itens, classes e comandos, com exemplos.

## Segurança

- O editor foi feito para uso **local** (127.0.0.1).
- Se for expor o editor na rede, troque o `SECRET_KEY` em `config/settings.py`.
- As senhas dos usuários do supervisório são guardadas como hash PBKDF2. O ZIP gerado nunca leva a senha em texto.
