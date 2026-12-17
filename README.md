# Peripheral Battery Widget (Windows 11)

Widget leve e arrastável para a barra de tarefas do Windows 11 que exibe em tempo real a bateria dos seus periféricos sem fio (com ícones vetoriais, barra colorida e indicador de carregamento).

## Recursos

- **Widget horizontal na taskbar:** pílula escura com cantos arredondados nativos do Windows 11, ícones vetoriais (teclado, fone, mouse, controle) e porcentagem em tempo real.
- **Arrastável com snap:** clique e arraste para posicionar onde quiser na barra de tarefas (a posição é salva automaticamente em `config.json`).
- **Modo tela cheia:** oculta automaticamente durante jogos ou vídeos em tela cheia e volta ao sair.
- **Periféricos suportados:**
  - **Aula F75 (dongle 2.4GHz):** leitura direta via protocolo USB HID (`VID_3554 / PID_FA09`).
  - **Periféricos Bluetooth:** detecção automática de qualquer fone, mouse, teclado ou controle que exponha nível de bateria via Windows (`DEVPKEY_Device_BatteryLevel`).
- **Menu com botão direito:** atualização manual, intervalo configurável (`3s`–`60s`), atalhos de posição e opção **Iniciar com o Windows**.

## Como usar

### Requisitos
- Windows 10/11
- Python 3.10+

### Instalação
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### Executar
- **Sem janela de terminal:** dê dois cliques em `Iniciar_Sem_Janela.vbs`
- **Pelo terminal:**
  ```powershell
  .\.venv\Scripts\python.exe main.py
  ```

## Estrutura do projeto

- `main.py` — ponto de entrada
- `taskbar_widget.py` — janela flutuante Win32/Tkinter, drag & snap, menu de contexto e detecção de tela cheia
- `widget_renderer.py` — renderização vetorial (2x supersampling) dos ícones, porcentagens e indicador de carregamento
- `providers/aula_f75.py` — leitura HID 2.4GHz do teclado Aula F75
- `providers/bluetooth_win.py` — leitura nativa de bateria Bluetooth via Win32 SetupAPI
- `autostart.py` — integração com inicialização do Windows (`HKCU\...\Run`)
- `Iniciar_Sem_Janela.vbs` — lançador silencioso via `pythonw.exe`
