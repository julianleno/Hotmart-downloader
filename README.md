# 🎓 Hotmart Course Downloader (Ultra 2026)

Baixador completo e automatizado de cursos da **Hotmart Club** com integração de **Extensão de Navegador** + **Script Python FFMPEG** de alta performance.

---

## ⚡ Recursos Principais

- 🚀 **Extensão com Auto-Piloto:** Cataloga todos os módulos, aulas, descrições e fluxos de vídeo (`.m3u8`) sem necessidade de copiar links manualmente.
- 📊 **Progresso em Tempo Real:** Barra de download interativa no terminal mostrando `%`, `MB baixados`, `tempo decorrido / total` e `velocidade (ex: 7.2x)`.
- 📝 **Descrições em `.txt` Formatadas:** Converte automaticamente o texto da aula da Hotmart em arquivos `descricao.txt` com tópicos (`•`), parágrafos e links limpos.
- ☑️ **Filtro de Módulos (Checkboxes):** Selecione ou desmarque módulos diretamente na extensão para ignorar o que não quiser baixar.
- 📁 **Organização Impecável:** Cria pastas com os **nomes reais dos módulos e aulas** sem caracteres inválidos ou números colados.
- 📎 **Download de Materiais e Anexos:** Baixa PDFs, anexos embutidos e arquivos compartilhados no Google Drive.
- 📋 **Relatório Final de Auditoria:** Resumo pós-download listando todas as aulas concluídas e detalhando o motivo exato de qualquer eventual falha.
- ⏭️ **Download Inteligente (Resume):** Pula automaticamente aulas e vídeos já baixados anteriormente.

---

## 🛠️ Requisitos

1. **Python 3.8+**
2. **FFMPEG** instalado no sistema:
   - **macOS:** `brew install ffmpeg`
   - **Linux (Ubuntu/Debian):** `sudo apt update && sudo apt install ffmpeg`
   - **Windows:** Instale via `winget install Gyan.FFmpeg` ou baixe em [ffmpeg.org](https://ffmpeg.org/download.html).

---

## 🚀 Passo a Passo de Instalação e Uso

### 1. Instale as Dependências do Python
No terminal, dentro da pasta do projeto, execute:
```bash
pip install -r requirements.txt
```

---

### 2. Instale a Extensão no Navegador (Chrome, Vivaldi, Brave, Edge, Opera)

1. Abra seu navegador e acesse a página de extensões:
   - No Chrome: `chrome://extensions/`
   - No Vivaldi: `vivaldi://extensions/`
   - No Brave: `brave://extensions/`
   - No Edge: `edge://extensions/`
2. Ative a chave **"Modo do desenvolvedor"** (no canto superior direito).
3. Clique em **"Carregar sem compactação"** (ou *"Load unpacked"*).
4. Selecione a pasta **`extensao_hotmart`** deste projeto.

---

### 3. Catalogando o Curso na Hotmart

1. Acesse o curso desejado na Hotmart (ex: `https://hotmart.com/pt-BR/club/...`).
2. Abra o popup da extensão e siga os 3 passos:
   - **Passo 1:** Clique em **`🔍 1. Escanear Grade`** *(a extensão catalogará todos os módulos e aulas com os nomes reais)*.
   - *(Opcional)* **Desmarque a caixinha `[ ]`** de qualquer módulo que você deseje ignorar.
   - **Passo 2:** Clique em **`🤖 2. Coletar Vídeos (Auto)`** *(o robô passará pelas aulas capturando os fluxos de vídeo e as descrições)*.
   - **Passo 3:** Clique em **`💾 3. SALVAR CURSO.JSON`** *(salve o arquivo `curso.json` diretamente na pasta do projeto)*.

---

### 4. Executando o Download no Terminal

Com o arquivo `curso.json` na pasta do projeto, execute:

```bash
python3 hotmark.py
```

O script iniciará o download em lote automaticamente:

```text
=================================================================
   🚀 INICIANDO DOWNLOAD COMPLETO DO CURSO EM LOTE
   Curso: Nome_do_Curso
   Módulos: 5 | Total de Aulas: 28
=================================================================

📁 [1/5] MÓDULO: Fundamentos do OSINT (4 aulas)
  🎬 [1/28] IMPORTANTE! 🚨
      [DESCRIÇÃO] ✓ Salva: descricao.txt
      ⏳ Progresso: [████████████████████] 100% | 45.2 MB | 08:30 / 08:30 (6.8x)
      [SUCESSO] ✓ Vídeo salvo: IMPORTANTE! 🚨.mp4 (45.2 MB) [100%]
```

---

## 📂 Estrutura de Pastas Gerada

```text
Cursos/
└── Nome_do_Curso/
    ├── 01_Fundamentos_do_OSINT/
    │   ├── 01_Boas_Vindas/
    │   │   ├── Boas_Vindas.mp4
    │   │   ├── descricao.txt
    │   │   └── Materiais/
    │   │       └── apostila.pdf
    │   └── 02_Instalacao_das_Ferramentas/
    │       ├── Instalacao_das_Ferramentas.mp4
    │       └── descricao.txt
    └── 02_Operacoes_Avancadas/
        └── ...
```

---

## ❓ Perguntas Frequentes & Solução de Problemas

### 1. Erro 403 Forbidden no FFMPEG?
* Os tokens de vídeo da CDN da Hotmart expiram após algum tempo. Caso ocorra erro 403, basta abrir a extensão, clicar em **"Limpar Dados"**, escanear novamente e gerar um novo `curso.json`. O script baixará apenas as aulas restantes.

### 2. O comando FFMPEG não é reconhecido?
* Verifique se o FFMPEG está instalado executando `ffmpeg -version` no terminal. Se não estiver, instale conforme a seção de requisitos.

---

Projeto desenvolvido para fins educacionais e de estudo. Utilize com responsabilidade e apenas para conteúdos dos quais possua acesso legítimo.
