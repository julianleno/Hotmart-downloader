# Painel de download — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Painel no navegador para baixar um curso da Hotmart com Rodar/Pausar/Continuar, interruptor Turbo e download em pedaços paralelos (yt-dlp), recebendo o curso direto da extensão.

**Architecture:** `painel_motor.py` guarda a fila de aulas, os trabalhadores (threads) e os processos do yt-dlp; funções puras (modo, comando, progresso, token) ficam testáveis à parte. `painel.py` é um `http.server` em `127.0.0.1:8765` com a página embutida e uma API JSON. A extensão ganha dois botões que falam com esse servidor.

**Tech Stack:** Python 3.14 (biblioteca padrão + `requests` já usado), yt-dlp 2026.10.26 (já instalado), FFmpeg, extensão Chrome MV3, pytest 9.

**Spec:** `docs/superpowers/specs/2026-12-01-painel-download-design.md`

## Global Constraints

- Servidor só em `127.0.0.1`, porta `8765`.
- Turbo: 3 aulas ao mesmo tempo, 8 pedaços por vídeo (`-N 8`), sem limite, prioridade normal.
- Leve: 1 aula, `-N 2`, `--limit-rate 1M`, `BELOW_NORMAL_PRIORITY_CLASS`.
- Auto Turbo padrão: 0h às 7h, editável.
- Headers do vídeo: `Referer: https://play.hotmart.com/` e `Origin: https://play.hotmart.com`.
- Pausar mata só processos iniciados pelo painel (`taskkill /T /F /PID <pid>` do próprio Popen). Nunca matar por nome.
- `curso.json` do curso fica em `Cursos/<curso>/curso.json` (já ignorado pelo git). Nunca imprimir o token em log ou na página.
- Sem novas dependências; sem `.bat`.
- Textos da interface em pt-br com acentos.

## Review Focus

1. Login do JSON vencido: o painel mostra "Login vencido — colete o curso de novo pela extensão" e não sai marcando todas as aulas como falha em sequência (para de rodar). Teste em Task 2 (`validade_token`) e Task 3 (`test_para_quando_token_vencido`).
2. Painel reiniciado com `.part`/`.ytdl` na pasta: a aula conta como "falta" e o yt-dlp retoma. Teste em Task 2 (`test_aula_baixada_ignora_part`).
3. Janela do Auto que atravessa a meia-noite (ex.: 22h→6h) e escolha manual expirando no fim da janela. Teste em Task 2 (`test_modo_janela_vira_meia_noite`, `test_override_expira`).
4. Outro site aberto no navegador mandando POST para `127.0.0.1:8765`: recusado com 403. Teste em Task 4 (`test_origin_estranho_recusado`).
5. Mesmo nome de aula em módulos diferentes ("Comece por aqui!"): pastas iguais às que o `hotmark.py` já criou, para pular o que já baixou. Teste em Task 1 (`test_pastas_iguais_ao_hotmark`).

---

### Task 1: Verificar yt-dlp (retomada + áudio) e extrair o cálculo de pastas

**Files:**
- Modify: `hotmark.py` (laço de `executar_download_do_curso`, ~linhas 620-645)
- Test: `tests/test_pastas.py`

**Interfaces:**
- Produces: `pasta_da_aula(base_folder: str, mod: dict, m_idx: int, lesson: dict, l_idx: int) -> tuple[str, str]` em `hotmark.py`, devolvendo `(caminho_da_pasta_da_aula, titulo_sanitizado)`. Não cria pastas.

- [ ] **Step 1: Verificação manual do yt-dlp** (script no scratchpad, não vai para o repo): baixar 20 s de uma aula com `-N 8`, matar o processo, pedir link novo com `links_video_novos`, rodar de novo com o mesmo `-o`. Esperado: a saída mostra que retomou (fragmento > 1) e o mp4 final tem `ffprobe` com 1 stream de vídeo **e** 1 de áudio. Se não retomar com link novo: registrar no plano que a Task 3 apaga `.part`/`.ytdl` antes de recomeçar. Se faltar áudio: usar `-f bv*+ba/b`.
- [ ] **Step 2: Teste** `test_pastas_iguais_ao_hotmark`: para o módulo 7, aula 2 (`"Comece por aqui!"`, `order` 2) de um dict mínimo, `pasta_da_aula("Cursos/x", mod, 7, lesson, 2)` devolve `("Cursos/x/07_FIM DE ANO OURO 2024!/02_Comece por aqui!", "Comece por aqui!")` (usar `os.path.join`). Mais um caso de módulo cujo nome começa com `"03 - "`.
- [ ] **Step 3:** Rodar `python -m pytest tests/test_pastas.py -v` → FAIL (função não existe).
- [ ] **Step 4:** Mover o cálculo de pasta do laço para `pasta_da_aula` e o laço passa a chamá-la (e faz o `os.makedirs`).
- [ ] **Step 5:** `python -m pytest tests -v` → PASS. Conferir com o inventário que as 57 pastas com vídeo continuam sendo achadas.
- [ ] **Step 6:** Commit `refactor: extrai pasta_da_aula do laço de download`.

### Task 2: Funções puras do motor

**Files:**
- Create: `painel_motor.py`
- Test: `tests/test_painel_motor.py`

**Interfaces:**
- Produces:
  - `MODOS = {'turbo': {'aulas': 3, 'pedacos': 8, 'limite': None, 'prioridade_baixa': False}, 'leve': {'aulas': 1, 'pedacos': 2, 'limite': '1M', 'prioridade_baixa': True}}`
  - `modo_atual(agora: datetime, auto: bool, inicio: int, fim: int, override: tuple[str, datetime] | None) -> str` — `'turbo'`/`'leve'`; override vale enquanto `agora < expira`.
  - `fim_do_periodo(agora: datetime, inicio: int, fim: int) -> datetime` — próxima virada (início ou fim da janela); usado como `expira` do override.
  - `comando_ytdlp(url: str, saida: str, modo: str) -> list[str]` — `python -m yt_dlp --newline --no-warnings -N <pedacos> [--limit-rate X] --add-header Referer:… --add-header Origin:… -o <saida> <url>`.
  - `ler_progresso(linha: str) -> float | None` — porcentagem de uma linha `[download]  37.8% of …`.
  - `validade_token(token: str) -> datetime | None` — `exp` do JWT (base64 do meio, sem verificar assinatura).
  - `aula_baixada(pasta: str, titulo: str) -> bool` — `<titulo>.mp4` existe e > 10 KB; `.part`, `.parcial.mp4` e `.ytdl` não contam.

- [ ] **Step 1: Testes** (valores exatos):
  - `test_modo_auto_madrugada`: 03:00, auto 0–7 → `'turbo'`; 10:00 → `'leve'`.
  - `test_modo_janela_vira_meia_noite`: janela 22–6: 23:00 e 05:00 → `'turbo'`; 12:00 → `'leve'`.
  - `test_override_expira`: override `('leve', 07:00)` às 03:00 → `'leve'`; mesmo override às 07:30 com auto desligado → `'leve'` (sem auto, padrão é leve); `fim_do_periodo(03:00, 0, 7)` → 07:00 do mesmo dia; `fim_do_periodo(10:00, 0, 7)` → 00:00 do dia seguinte.
  - `test_comando_turbo_e_leve`: turbo contém `'-N','8'` e não contém `--limit-rate`; leve contém `'-N','2'` e `'--limit-rate','1M'`; ambos terminam com `url`.
  - `test_ler_progresso`: `'[download]  37.8% of ~ 152.76MiB at 2.77MiB/s'` → `37.8`; `'[info] x'` → `None`.
  - `test_validade_token`: JWT montado no teste com `exp=1765742340` → `datetime.fromtimestamp(1765742340)`; texto inválido → `None`.
  - `test_aula_baixada_ignora_part`: pasta temporária só com `T.mp4.part` e `T.mp4.ytdl` → `False`; com `T.mp4` de 20 KB → `True`.
- [ ] **Step 2:** `python -m pytest tests/test_painel_motor.py -v` → FAIL (import).
- [ ] **Step 3:** Implementar as funções em `painel_motor.py`.
- [ ] **Step 4:** `python -m pytest tests -v` → PASS.
- [ ] **Step 5:** Commit `feat: funções puras do motor do painel`.

### Task 3: Classe `Motor` (fila, trabalhadores, pausar)

**Files:**
- Modify: `painel_motor.py`
- Test: `tests/test_painel_motor.py`

**Interfaces:**
- Consumes: Task 1 `pasta_da_aula`; Task 2 inteira; do `hotmark.py`: `sanitize_filename`, `salvar_descricao`, `baixar_materiais_da_aula`, `links_video_novos`, `loga`.
- Produces: `class Motor(raiz: str = 'Cursos', baixar_video=None)` — `baixar_video(url, saida, modo, ao_progresso) -> tuple[bool, str]` é injetável (padrão: roda `comando_ytdlp` com `subprocess.Popen`, `creationflags` de prioridade baixa no Leve, registra o Popen para `pausar`). Métodos:
  - `carregar_curso(data: dict) -> None` — grava `Cursos/<curso>/curso.json` e o caminho em `painel_config.json` (raiz do projeto; adicionar ao `.gitignore`).
  - `carregar_ultimo() -> bool`
  - `rodar() -> None`, `pausar() -> None`, `tentar_falhas() -> None`
  - `definir_turbo(ligado: bool) -> None` — override até `fim_do_periodo`; se rodando, `pausar()` + `rodar()`.
  - `definir_auto(ativo: bool, inicio: int, fim: int) -> None` — salvo em `painel_config.json`.
  - `estado() -> dict` — `{'curso', 'rodando', 'modo', 'turbo_auto': {'ativo','inicio','fim'}, 'token_valido_ate', 'token_vencido', 'contagem': {'baixada','baixando','falhou','falta'}, 'aulas': [{'modulo','titulo','status','pct','motivo'}]}`.
  - Um fio de relógio a cada 30 s confere `modo_atual`; se mudou e está rodando, reinicia com o novo modo.
  - Cada vídeo: até 2 tentativas, cada uma com `links_video_novos` antes. Token vencido → `pausar()` e `estado()['token_vencido'] = True`.
- [ ] **Step 1: Testes** com `baixar_video` falso (sem rede) e `links_video_novos` trocado por monkeypatch:
  - `test_fila_pula_baixadas`: curso de 3 aulas, 1 já com mp4 → só 2 chamadas a `baixar_video`.
  - `test_pausar_e_continuar`: falso que bloqueia num `threading.Event`; `pausar()` → `estado()['rodando'] is False` e nenhuma aula marcada `baixada`; `rodar()` de novo → termina as 3.
  - `test_falha_tenta_duas_vezes`: falso que sempre falha → 2 chamadas e status `'falhou'` com motivo; `tentar_falhas()` → mais 2 chamadas.
  - `test_para_quando_token_vencido`: token com `exp` no passado → `rodar()` não chama `baixar_video` e `token_vencido` é `True`.
  - `test_estado_sem_token`: `json.dumps(estado())` não contém o token.
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Implementar `Motor`.
- [ ] **Step 4:** `python -m pytest tests -v` → PASS.
- [ ] **Step 5:** Teste real curto: `Motor` com o curso de `D:\Downloads\curso (2).json` numa raiz temporária, 1 aula curta, modo leve → mp4 com áudio e vídeo.
- [ ] **Step 6:** Commit `feat: motor do painel com fila, pausa e modos`.

### Task 4: Servidor e página do painel

**Files:**
- Create: `painel.py`
- Test: `tests/test_painel.py`

**Interfaces:**
- Consumes: `Motor` (Task 3).
- Produces (HTTP, JSON):
  - `GET /` → página; `GET /estado` → `Motor.estado()`.
  - `POST /curso` (corpo = JSON do curso), `/rodar`, `/pausar`, `/tentar_falhas`, `/turbo` (`{"ligado": bool}`), `/auto` (`{"ativo","inicio","fim"}`).
  - POST só com `Origin` ausente-e-mesma-página não vale: aceitar apenas `Origin` igual a `http://127.0.0.1:8765` ou começando com `chrome-extension://`; senão 403. CORS só para `chrome-extension://`.
  - `python painel.py --instalar` cria o atalho `pythonw painel.py` em `shell:startup` (via `WScript.Shell` pelo PowerShell) e sai; `--desinstalar` apaga.
  - Ao iniciar: `Motor.carregar_ultimo()`; se a porta já estiver ocupada por outro painel, sai sem erro.
- [ ] **Step 1: Testes** (servidor em thread, porta livre, `Motor` falso):
  - `test_origin_estranho_recusado`: POST `/rodar` com `Origin: https://site.com` → 403 e motor não chamado.
  - `test_extensao_aceita`: POST `/curso` com `Origin: chrome-extension://abc` → 200 e `carregar_curso` chamado.
  - `test_estado_json`: `GET /estado` → 200, JSON.
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Implementar `painel.py`. Página: cabeçalho com curso e "login válido até dd/mm hh:mm" (ou aviso vermelho se vencido); botões Rodar, Pausar, Tentar falhas de novo; interruptor Turbo; caixa "Ligar Turbo sozinho das [0]h às [7]h"; contadores; lista por módulo com ✓ / ⏳ % / ✗ motivo / ·. Atualiza a cada 2 s. Tema claro/escuro pelo sistema.
- [ ] **Step 4:** `python -m pytest tests -v` → PASS.
- [ ] **Step 5:** Abrir o painel de verdade (Claude in Chrome), enviar o curso por `POST /curso`, conferir a contagem (57 baixadas até agora), apertar Rodar/Pausar.
- [ ] **Step 6:** Commit `feat: painel web com rodar, pausar e turbo`.

### Task 5: Botões na extensão + inicialização com o Windows

**Files:**
- Modify: `extensao_hotmart/popup.html` (perto do botão `downloadCourseJsonBtn`, linha ~82), `extensao_hotmart/popup.js`
- Modify: `extensao_hotmart/manifest.json` — `host_permissions` + `"http://127.0.0.1:8765/*"`; versão `1.3.0`.
- Modify: `README.md` — seção curta "Painel".

**Interfaces:**
- Consumes: `POST /curso`, `GET /estado` (Task 4); o mesmo objeto de curso que `downloadCourseJsonBtn` já monta em `popup.js`.
- [ ] **Step 1:** Botão "📤 Enviar para o painel": `fetch('http://127.0.0.1:8765/curso', {method:'POST', body: jsonStr})`; sucesso → mensagem "Curso enviado ao painel"; falha de rede → "Painel desligado. Rode uma vez: python painel.py --instalar".
- [ ] **Step 2:** Botão "🖥️ Abrir painel": `GET /estado`; se responde → `chrome.tabs.create({url:'http://127.0.0.1:8765/'})`; senão a mesma mensagem de painel desligado.
- [ ] **Step 3:** Rodar `python painel.py --instalar`; conferir que o atalho existe em `shell:startup` e iniciar o painel uma vez.
- [ ] **Step 4:** Verificação manual pelo navegador: recarregar a extensão, abrir o popup numa aula da Hotmart, "Enviar para o painel" → painel mostra o curso; "Abrir painel" abre a aba.
- [ ] **Step 5:** Commit `feat: extensão envia curso e abre o painel`.
