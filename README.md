# Holocron

Lê em voz alta, em português, textos que aparecem na tela enquanto você joga.
Tudo gratuito e rodando no seu PC: OCR do Windows + voz Kokoro (sem placa de vídeo).

## Como usar

1. O Holocron fica na **bandeja do sistema** (perto do relógio).
2. No jogo, aperte o **botão lateral 1** do mouse (voltar): a tela escurece um pouco.
3. **Arraste** o mouse em volta do texto e solte. A leitura começa na hora.
4. O **botão lateral 2** (avançar) para a leitura.
5. Selecionou outro texto enquanto ele lia? A leitura atual é cortada e começa a nova.
6. Para cancelar uma seleção: **Esc** ou **botão direito**.

Enquanto lê, aparece um ícone pequeno no canto inferior direito da tela.
Se não houver texto na área, toca um bipe curto.

**Menu da bandeja** (clique no ícone):
- **Pausar**: deixa de escutar os botões (eles voltam a funcionar normal no jogo) até você desmarcar.
- **Configurações**: botões de leitura e de parar, leitor, voz, velocidade e "Iniciar com o Windows".
- **Sair**.

## Instalação

Requisitos: Windows 10/11, Python 3.12 (já instalado neste PC) e o idioma
**Português (Brasil)** instalado no Windows (é ele que fornece o OCR).

1. Dê dois cliques em **`instalar.bat`**. Ele:
   - cria o ambiente virtual `.venv`;
   - instala as dependências (cerca de 250 MB);
   - baixa o modelo de voz Kokoro (cerca de 120 MB) para `modelos\`.
2. Dê dois cliques em **`Holocron.pyw`**. O ícone aparece na bandeja.

## Iniciar com o Windows

- **Pelo programa:** clique no ícone da bandeja > **Configurações** > marque
  **"Iniciar o Holocron com o Windows"** > **Salvar**.
  Isso cria o atalho `Holocron` na pasta Inicializar do Windows. Desmarque para remover.
- **Manualmente:** aperte `Win + R`, digite `shell:startup` e Enter. Na pasta que abrir, crie um
  atalho com o destino
  `D:\Holocron\.venv\Scripts\pythonw.exe "D:\Holocron\Holocron.pyw"` e o nome `Holocron`.

## Modo de tela do jogo

- **Janela sem borda (borderless) / janela:** funciona normalmente. **Recomendado.**
- **Tela cheia exclusiva:** a captura **pode sair preta** e a tela escurecida e o ícone de leitura
  podem não aparecer por cima do jogo. Se acontecer, mude o jogo para "janela sem borda".

## Configurações e registro

- As configurações ficam em `dados\config.json` (mantidas entre execuções).
- Erros vão para `dados\holocron.log`.

## Adicionar um novo leitor (motor de voz)

1. Crie `holocron\leitores\meu_leitor.py` com uma classe que herda de `Leitor`
   (`holocron\leitores\base.py`) e implementa `carregar`, `vozes`, `voz_padrao`,
   `taxa_amostragem` e `sintetizar`.
2. Registre a classe em `LEITORES`, no arquivo `holocron\leitores\__init__.py`.

Ele aparece sozinho na lista "Leitor" das configurações. O resto do programa não muda.

## Estrutura

```
Holocron.pyw            inicia sem console (usa o .venv)
instalar.bat            instalação
holocron/
  app.py                orquestra tudo
  atalhos.py            botões globais do mouse/teclado (pynput); bloqueia o clique para o jogo
  captura.py            captura de tela (mss)
  ocr.py                OCR do Windows em pt-BR + divisão em frases
  player.py             áudio em fluxo, interrompível (sounddevice)
  bandeja.py            ícone e menu da bandeja (pystray)
  inicializacao.py      atalho na pasta Inicializar
  config.py             configurações
  leitores/             motores de voz (base.py = interface, kokoro.py)
  ui/                   seleção, ícone de leitura e janela de configurações (Tkinter)
```

## Leveza

- O Kokoro usa no máximo 4 threads da CPU (metade das disponíveis, limitado a 4), deixando o resto para o jogo.
- Modelo int8 (cerca de 90 MB). A fala é gerada frase por frase e começa em menos de 1 segundo.
- Sem atividade, o programa fica parado esperando os botões.
