# Baixai: vitrine de cursos e visual novo — plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O painel abre numa vitrine com todos os cursos da pasta de download, baixa um por vez, e passa a se chamar Baixai com o visual do protótipo aprovado.

**Architecture:**
- O `Motor` continua com um curso ativo e ganha três leituras e uma ação: `cursos()`, `ver_curso(pasta)`, `estado()['pasta_curso']` e `baixar_curso(pasta)`.
- Cursos inativos são lidos sem efeito colateral (nada é renomeado) e ficam em cache.
- A página embutida em `painel.py` é trocada pelo protótipo ligado à API real.

**Tech Stack:** Python 3 stdlib + requests (já usados), HTML/JS embutido, Pillow só para gerar os ícones (script fora do repo).

**Spec:** `docs/superpowers/specs/2026-12-01-baixai-vitrine-design.md`

**Protótipo:** https://claude.ai/artifact/GsK98EQnpHb6MAogTQjhGh (a fonte local está no scratchpad, `baixai-mock.html`)

## Global Constraints
- O nome é "Baixai" e "Hot Downloader" não aparece em nenhum arquivo publicado (o README pode citar o nome antigo uma vez).
- Atalho de inicialização: `Baixai.lnk`. `Hot Downloader.lnk` é apagado no `--instalar` e no `--desinstalar`.
- Papéis de parede: aqua (padrão), y2k, ps2 e colina, guardados no `localStorage` do navegador (com try/catch).
- Rotas novas seguem as regras atuais: GET exige Host local; POST exige Host local e origem permitida.
- Um curso baixa por vez. Ver outro curso nunca pausa o download.

## Review Focus
- Pasta de curso com `..`, barra ou nome inexistente em `/ver_curso` e `/baixar_curso` → erro 500 com mensagem, nada lido fora da raiz (teste na Task 1).
- `curso.json` corrompido numa pasta → a vitrine ignora esse curso e mostra os outros (teste na Task 1).
- `cursos()` não renomeia pastas de cursos inativos (o `_reaproveitar_nome_antigo` só roda no curso ativo) (teste na Task 1).
- `baixar_curso` do curso que já está ativo → só roda, sem recarregar (teste na Task 1).
- Script da página quebrado passaria despercebido → teste roda `node --check` no `<script>` da `PAGINA` quando houver node (Task 3).

---

### Task 1: Motor e rotas da vitrine

**Files:** Modify `painel_motor.py`, `painel.py` (rotas). Test `tests/test_motor.py`, `tests/test_painel.py`.

**Interfaces (produz):**
- `Motor.cursos() -> list[dict]`, com cada item `{'pasta': str (nome da pasta), 'nome': str, 'feitas': int, 'total': int, 'modulos': list[int] (0-100 por módulo), 'ativo': bool}`, em ordem alfabética de `nome`.
- `Motor.ver_curso(pasta: str) -> dict`, com `{'curso', 'pasta', 'contagem': {'baixada','falta'}, 'aulas': [{'modulo','titulo','status'}]}`.
- `Motor.baixar_curso(pasta: str) -> None`: pausa, carrega aquele `curso.json` (como `carregar_ultimo`, salvando `ultimo_curso`) e roda. Se já é o ativo, só roda.
- `estado()['pasta_curso']`: basename de `self.base`, ou `None`.
- Rotas: `GET /cursos -> list`, `POST /ver_curso {pasta}`, `POST /baixar_curso {pasta}`.

- [ ] **Step 1: escrever os testes que falham (RED)**
  - `test_vitrine_lista_os_cursos_da_pasta`: dois cursos carregados, um com 1 vídeo gravado. `cursos()` traz os dois com `feitas`/`total` certos e `ativo` só no último.
  - `test_ver_curso_nao_pausa_nem_renomeia`: rodando; `ver_curso` de outro curso não muda `rodando` e não renomeia uma pasta antiga "…Disponível até…".
  - `test_baixar_outro_curso_troca_o_ativo`.
  - `test_pasta_de_curso_invalida_recusada`: `'..'`, `'a/b'` e `'nao-existe'` levantam ValueError.
  - `test_curso_json_quebrado_fica_fora_da_vitrine`.
  - Em `test_painel.py`, `test_rotas_da_vitrine`: GET `/cursos`, POST `/ver_curso` e `/baixar_curso` chegam ao motor.
- [ ] **Step 2:** `python -m pytest tests -q` → os testes novos falham.
- [ ] **Step 3:** implementar.
  - `_curso_json(pasta)` valida: sem separador nem `..`, arquivo existe.
  - `_resumo(caminho)` monta as aulas com `pasta_da_aula` + `aula_baixada` (mesmo filtro de módulos de `_montar`), sem `_reaproveitar_nome_antigo`.
  - Cache `self._resumos` por caminho; a entrada é descartada quando o curso deixa de ser ativo.
- [ ] **Step 4:** a suíte inteira passa.
- [ ] **Step 5:** commit `feat: vitrine com todos os cursos, um baixando por vez`.

### Task 2: Nome Baixai, logo e ícones

**Files:**
- Modify: `painel.py` (docstring, `ATALHO`, `instalar`/`desinstalar`, título da janela de pasta), `extensao_hotmart/{manifest.json,popup.html,popup.js,popup.css,background.js}`, `README.md`.
- Replace: `assets/logo.svg`, `assets/logo-256.png`, `extensao_hotmart/icons/icon-{16,48,128}.png`.
- Test: `tests/test_painel.py`.

- [ ] **Step 1 (RED):** `test_nome_antigo_sumiu` (nenhum arquivo de `painel.py`, `painel_motor.py` ou `extensao_hotmart/` contém "Hot Downloader") e `test_desinstalar_apaga_atalho_antigo` (monkeypatch em `_pasta_inicializar` → tmp com os dois `.lnk`; `desinstalar()` apaga ambos).
- [ ] **Step 2:** rodar e ver falhar.
- [ ] **Step 3:** trocar o nome em todos os arquivos.
  - `ATALHO = 'Baixai.lnk'` e `ATALHO_ANTIGO = 'Hot Downloader.lnk'`.
  - O popup troca a paleta de calor pela do protótipo: cromo Platinum, laranja `#FF7A1A`, LCD verde `#8CFF9E`.
  - O logo é o marcador laranja com seta do protótipo.
  - Os PNGs são gerados com Pillow por um script no scratchpad.
- [ ] **Step 4:** a suíte passa; `node --check` nos `.js` da extensão.
- [ ] **Step 5:** commit `feat: o app agora se chama Baixai, com logo novo`.

### Task 3: Página nova

**Files:** Modify `painel.py` (`PAGINA`). Test `tests/test_painel.py`.

- [ ] **Step 1 (RED):** `test_pagina_nova` (a `PAGINA` tem `<title>Baixai</title>`, `id="grade"`, os 4 `data-p` dos papéis de parede) e `test_script_da_pagina_compila` (extrai o `<script>` e roda `node --check`; pula se não houver node).
- [ ] **Step 2:** rodar e ver falhar.
- [ ] **Step 3:** portar o protótipo para a `PAGINA` ligada à API.
  - **Vitrine:** usa `/cursos`; o cartão do ativo usa `/estado` para a velocidade e o tempo restante.
  - **Botões:** Abrir chama `/ver_curso` (ou usa `/estado` se for o ativo); "Baixar este" mostra a confirmação e depois chama `/baixar_curso`.
  - **Tela do curso ativo:** Pausar/Continuar, Tentar falhas, o terminal com as aulas `baixando` e a tabela por módulo com Assistir/Abrir pasta (`/abrir`).
  - **Ajustes:** pasta, Turbo automático e velocidade (as mesmas chamadas de hoje).
  - **Avisos:** login vencido e painel parado.
  - **Papel de parede** no menu.
  - **Vazio:** sem cursos, a vitrine mostra só o LEIA-ME.
- [ ] **Step 4:** a suíte passa. Abrir o painel real (`python painel.py`) e conferir a vitrine com o curso do dono.
- [ ] **Step 5:** commit `feat: painel novo com vitrine, janelas retrô e papéis de parede`, depois push para `meu`.
