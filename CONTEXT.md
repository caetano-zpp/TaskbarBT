# Contexto Técnico — TaskbarBT (Peripheral Battery Widget)

Este arquivo resume todas as decisões de design, arquitetura e protocolos descobertos para facilitar a continuação do desenvolvimento em outro PC.

## Objetivo do Projeto
Exibir a bateria dos periféricos sem fio diretamente na **barra de tarefas do Windows 11** usando um **widget horizontal arrastável** (em vez de ícones pequenos de `16×16` na bandeja do sistema), com um item visual por periférico.

## Arquitetura Atual
- `main.py` — ponto de entrada (`TaskbarBatteryWidget().run()`).
- `models.py` — dataclass `DeviceBattery(device_id, name, kind, percent, charging, online, source)`.
- `taskbar_widget.py` — janela Tkinter `overrideredirect(True)` + Win32 (`WS_EX_TOOLWINDOW`, `DwmSetWindowAttribute` para cantos arredondados nativos do Windows 11, `SetProcessDpiAwareness(1)`):
  - Arrastável com snap vertical automático na `Shell_TrayWnd` (salva `widget_x`, `widget_y` e `poll_interval_seconds` em `config.json`).
  - Oculta automaticamente quando há aplicativo/jogo/vídeo em tela cheia.
  - Polling em thread separada (padrão **5s**, configurável entre `3s`, `5s`, `10s`, `30s`, `60s` pelo menu de botão direito).
  - Mantém a última leitura conhecida se o dispositivo entrar em sleep (`online=False`).
- `widget_renderer.py` — renderização vetorial em Pillow com **2x supersampling** (`WIDGET_HEIGHT = 34`):
  - Ícones vetoriais para `keyboard`, `audio`, `mouse`, `gamepad` e `other`.
  - Barra colorida embaixo de cada periférico: verde (`>50%`), amarelo (`21–50%`), vermelho (`≤20%`), azul-claro (`charging=True`), cinza (`online=False`).
  - Indicador de carregamento escolhido pelo usuário (**Opção A**): raio vetorial azul-claro (`#38BDF8`) desenhado entre o ícone do periférico e a porcentagem (evitando emoji Unicode `⚡` que não existe na fonte `Segoe UI`).
- `autostart.py` — liga/desliga inicialização com o Windows via `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` apontando para `.venv\Scripts\pythonw.exe main.py`.
- `Iniciar_Sem_Janela.vbs` — lançador silencioso sem console.

## Periféricos Já Mapeados / Testados

### 1. Teclado Aula F75 (`providers/aula_f75.py`) — Funcionando
- **Conexão:** Dongle 2.4GHz Compx (`VID_3554 / PID_FA09`).
- **Interface HID:** `UsagePage = 0xFF02`, `Usage = 0x0002`, `InLen = 20`, `OutLen = 20`.
- **Protocolo:**
  - Envio (20 bytes): `13 4A 00 ... 00 [checksum]` (checksum = soma dos 19 primeiros bytes `& 0xFF`).
  - Resposta (20 bytes): `data[0] == 0x13`, `(data[1] & 0x7F) == 0x4A`, checksum em `data[19]`.
  - `data[5]` = porcentagem (`0..100`).
  - `data[6]` = estado (`0x01` na bateria, `0x10` carregando).
- **Detalhe importante:** quando o teclado está ocioso, o primeiro pacote acorda o link 2.4GHz; por isso o reader faz até 3 tentativas com `HidD_FlushQueue` e eventos overlapped novos a cada tentativa.

### 2. Periféricos Bluetooth (`providers/bluetooth_win.py`) — Funcionando
- Usa `setupapi.dll` (`SetupDiGetDevicePropertyW`) para ler `DEVPKEY_Device_BatteryLevel` (`{104EA319-6EE2-4701-BD47-8DDBF425BBE5}, 2`) em todos os dispositivos PnP presentes (exceto `ACPI\`).
- Testado com **QCY MeloBuds N70** (`kind="audio"`), removendo sufixos como `Hands-Free AG` do nome.
- **Detalhe técnico:** cada provider usa `ctypes.WinDLL(...)` próprio (nunca `ctypes.windll.*` compartilhado) para evitar conflito de `argtypes` de `GUID`.

### 3. Mouse Klaus 2602-ZJ — Sem suporte no hardware
- **2.4GHz (`VID_367B / PID_1919`):** expõe apenas interface básica de mouse HID (`OutLen=0`, `FeatLen=0`), sem canal de bateria.
- **Bluetooth (`BT5.4 Mouse`):** expõe apenas 1 serviço GATT (`0x1812` HID), sem serviço de bateria (`0x180F`).

## Próximo Passo Planejado (PC de Casa)

### Adicionar Mouse Redragon Invader Pro (M719-PRO)
1. Com o dongle 2.4GHz do **Redragon Invader Pro** conectado no PC de casa, enumerar suas interfaces HID (`VID`, `PID`, `UsagePage`, `Usage`, `InLen`, `OutLen`, `FeatLen`).
2. Testar o protocolo HID padrão de mouses sem fio Redragon/Areson/CompX (geralmente `VID_25A7`, `UsagePage 0xFF01/0xFF02`, Feature/Output Report 17 bytes `08 04 00 ... 00 49` -> resposta `09 04 ...`, com nível de bateria no byte 6 e flag de carregamento no byte 7) — ou ajustar conforme o descriptor encontrado.
3. Criar `providers/redragon.py` retornando `DeviceBattery(..., kind="mouse", ...)` e registrar em `providers/__init__.py`.
   *(O ícone vetorial de mouse já está pronto em `widget_renderer.py`.)*
