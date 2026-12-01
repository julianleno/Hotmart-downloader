<p align="center"><img src="assets/logo-256.png" width="112" alt="Hot Downloader"></p>

<h1 align="center">Hot Downloader</h1>

<p align="center">Baixa cursos da Hotmart Club com um painel no navegador: pausa, continua e acelera de madrugada.</p>

> **Projeto para fins educacionais.** Serve para estudar automação de navegador, streaming HLS e
> downloads paralelos. Use apenas em cursos que você comprou e tem acesso legítimo, e respeite os
> termos de uso da Hotmart e os direitos dos autores. Não redistribua o conteúdo baixado.

Baixa um curso da **Hotmart Club** para o seu computador: vídeos, descrições e materiais, organizados
em pastas por módulo e aula. Funciona em duas partes:

1. Uma **extensão de navegador** que cataloga o curso (módulos, aulas, vídeos, materiais).
2. O **painel do Hot Downloader** no navegador (ou o script de terminal) que faz o download.

Fork de [markssants/Baixador-de-Curso-Hotmart](https://github.com/markssants/Baixador-de-Curso-Hotmart).

---

## ⚡ O que ele faz

- **Painel no navegador** com mapa de calor de todas as aulas (fria = falta, brasa = baixando, incandescente = baixada) e Rodar, Pausar e Continuar: você para hoje e continua amanhã do ponto onde parou, inclusive no meio de um vídeo.
- **Download em pedaços paralelos** (estilo IDM) com o [yt-dlp](https://github.com/yt-dlp/yt-dlp). Teste real: 13,8 MB/s com 8 pedaços contra 2,8 MB/s com 1; um vídeo de 1 hora em 11 segundos.
- **Modo Turbo e modo Leve:**

  | Modo | Aulas ao mesmo tempo | Pedaços por vídeo | Limite de banda | Prioridade no Windows |
  |---|---|---|---|---|
  | Turbo | 3 | 8 | sem limite | normal |
  | Leve | 1 | 2 | ~1 MB/s | abaixo do normal |

  O Turbo liga sozinho de madrugada (padrão: 0h às 7h, ajustável) e você liga ou desliga na hora pelo interruptor.
- **Link novo para cada vídeo:** os links de vídeo da Hotmart vencem em ~8 minutos; o download pede um link recém-assinado antes de cada vídeo.
- **Descrições** em `descricao.txt` e **materiais**: anexos, PDFs, Google Drive e Google Docs/Planilhas/Apresentações públicos (exportados como PDF/XLSX).
- **Pula o que já baixou:** só conta como baixado o vídeo inteiro; download interrompido continua de onde parou.

---

## 🛠️ Requisitos

- **Python 3.10+**
- **FFmpeg** no PATH (`ffmpeg -version` deve funcionar)
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`
- **Navegador Chromium** (Chrome, Edge, Brave, Vivaldi, Opera)

```bash
pip install -r requirements.txt
```

---

## 🚀 Como usar

### 1. Instale a extensão

1. Abra a página de extensões do navegador (`chrome://extensions/`, `edge://extensions/`, `vivaldi://extensions/`…).
2. Ligue o **Modo do desenvolvedor**.
3. Clique em **Carregar sem compactação** e escolha a pasta `extensao_hotmart`.

### 2. Ligue o painel (uma vez só)

```bash
python painel.py --instalar
```

O painel passa a ligar escondido junto com o Windows, em `http://127.0.0.1:8765`. Parado, não gasta
nada perceptível. Para desfazer: `python painel.py --desinstalar`. Para abrir só agora, sem instalar:
`python painel.py`.

> O `--instalar` usa a pasta Inicializar do Windows. Em macOS/Linux, rode `python painel.py` quando for usar.

### 3. Colete o curso

1. Abra o curso na Hotmart.
2. No popup da extensão:
   - **🔍 1. Escanear Grade** — cataloga módulos e aulas. Desmarque os módulos que não quiser.
   - **🤖 2. Coletar Vídeos (Auto)** — o robô passa pelas aulas coletando vídeos, descrições e materiais. Deixe a aba aberta até terminar.
   - **3. Enviar para o painel** — manda o curso direto para o painel.
   - **Abrir painel** — abre o painel numa aba.

### 4. Baixe pelo painel

- **Rodar / Continuar:** começa ou continua de onde parou.
- **Pausar:** para na hora; o vídeo em andamento continua do mesmo ponto quando você rodar de novo.
- **Interruptor Turbo:** liga ou desliga o modo Turbo. A escolha manual vale até a próxima virada do horário automático.
- **Ligar Turbo sozinho das __h às __h:** horário automático do Turbo.
- **Tentar falhas de novo:** aparece quando alguma aula falhou; o motivo fica ao lado da aula.
- **Login válido até …:** o login coletado pela extensão vence depois de alguns dias. Quando vencer, o painel para e avisa; colete o curso de novo e clique em **Enviar para o painel**. O que já baixou continua lá.

---

## 💻 Modo terminal (alternativo)

No popup, use **Salvar curso.json** e rode:

```bash
python hotmark.py "caminho/para/curso.json"
```

Baixa um vídeo por vez com o FFmpeg, mostrando o progresso no terminal, e pula o que já existe.

---

## 📂 Pastas geradas

```text
Cursos/
└── Nome_do_Curso/
    ├── curso.json                 ← curso enviado ao painel (contém seu login: não compartilhe)
    ├── log.txt
    ├── 01_Primeiro Modulo/
    │   ├── 01_Boas Vindas/
    │   │   ├── Boas Vindas.mp4
    │   │   ├── descricao.txt
    │   │   └── Materiais/
    │   │       └── apostila.pdf
    │   └── 02_Segunda Aula/
    └── 02_Segundo Modulo/
```

---

## 🧪 Testes

```bash
python -m pytest tests -q
```

---

## ❓ Problemas comuns

**O painel avisa que o login venceu.** O login coletado pela extensão vale alguns dias. Colete o curso de novo e clique em **Enviar para o painel**; o que já baixou continua salvo.

**Aula falhou com "não consegui pedir o link do vídeo".** A internet caiu no meio do download. Quando voltar, clique em **Tentar falhas de novo**.

**Download pelo painel e pelo terminal ao mesmo tempo.** Use um só: os dois gravam nas mesmas pastas.

**"Painel desligado" na extensão.** Rode `python painel.py --instalar` (ou `python painel.py`).

**`ffmpeg` não reconhecido.** Instale o FFmpeg e confira com `ffmpeg -version`.

### Limitações conhecidas

- Anexos hospedados na própria Hotmart que exigem o login da página podem não baixar (a API recusa o login coletado com 403).
- Pastas do Google Drive na descrição não são baixadas; arquivos privados do Google Docs são pulados.
- Aula com mais de um vídeo: só o primeiro é baixado.

---

## 🔒 Segurança

- O painel só escuta em `127.0.0.1` e só aceita comandos da própria página e da extensão; outros sites abertos no navegador não conseguem controlá-lo.
- `curso.json` e `painel_config.json` contêm ou apontam para o seu login e ficam fora do git (`.gitignore`). Nunca publique esses arquivos.
