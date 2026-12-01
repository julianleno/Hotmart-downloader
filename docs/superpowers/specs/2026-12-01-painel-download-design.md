# Painel de download (rodar, pausar, continuar, modo madrugada)

## Por quê
Baixar um curso inteiro sem ficar de babá do terminal: usar a internet toda de madrugada
e, durante o dia, baixar devagar sem atrapalhar o trabalho (pouca banda, pouca CPU).
Um curso por vez.

## Objetivos
- Botões Rodar / Pausar no navegador; continuar depois (mesmo no dia seguinte) do ponto onde parou.
- Lista de aulas com estado: baixada, baixando (com %), falhou (com motivo), falta.
- Modo **Turbo** (madrugada) e modo **Leve** (dia), trocando sozinho pelo horário, com opção manual.
- Download estilo IDM: vários pedaços do mesmo vídeo ao mesmo tempo.

## Fora do escopo
- Fila de vários cursos.
- Anexos da Hotmart que dão 403 (problema separado, ainda em aberto).
- Pastas do Google Drive na descrição.

## Anti-objetivos
- Modo Leve que trave o PC ou derrube a internet de trabalho.
- Pausar e perder o progresso de um vídeo longo.
- Quebrar o `hotmark.py` de terminal, que continua funcionando como hoje.

## Abordagens consideradas
1. **Painel no navegador + yt-dlp como motor** (escolhida). Teste real: 13,8 MB/s com 8 pedaços
   contra 2,8 MB/s com 1; vídeo de 1h em 11 s. O yt-dlp já está instalado, tem limite de banda e
   retoma pelo pedaço.
2. Painel + FFmpeg atual em paralelo. Mais simples, mas cada vídeo fica lento, o limite de banda é
   impreciso e pausar recomeça o vídeo do zero.
3. Baixador próprio de pedaços. Faz o mesmo que o yt-dlp com mais código. Descartada.

## Como funciona
- `painel.py` (novo): servidor local só com a biblioteca padrão (`http.server`) em `127.0.0.1:8765`
  (a porta que o `hotmark.py` já usava para receber o curso da extensão). Uma página HTML (embutida)
  que consulta o estado a cada 2 s.
- **Sem .bat:** o painel liga sozinho com o Windows, escondido (`pythonw painel.py` na pasta
  Inicializar). Parado, não gasta nada perceptível.
- **Extensão, dois botões novos no popup:**
  - "Enviar para o painel": manda o curso coletado direto para o painel (substitui salvar o JSON e
    colar o caminho). O painel guarda em `Cursos/<curso>/curso.json` (contém o token; fora do git).
  - "Abrir painel": abre `http://127.0.0.1:8765` numa aba. Se o painel estiver desligado, o popup avisa.
- Segurança: o painel só aceita comandos vindos da própria página do painel ou da extensão
  (confere o `Origin`); outro site aberto no navegador não consegue mandar curso nem apertar botões.
- O painel também abre o último curso enviado, para continuar depois.
- Mostra até quando vale o login do JSON (data de validade do token) e avisa quando vencer.
- Motor: uma fila de aulas e N trabalhadores (threads). Para cada aula, na ordem:
  descrição e materiais (funções que já existem no `hotmark.py`), depois link novo do vídeo
  (`links_video_novos`) e download com o yt-dlp.
- Reaproveita do `hotmark.py`: `sanitize_filename`, `salvar_descricao`, `baixar_materiais_da_aula`,
  `links_video_novos`, `loga`. O cálculo das pastas de módulo e aula sai do laço principal para uma
  função própria, usada pelos dois.
- Estado de cada aula vem do disco (mp4 inteiro na pasta = baixada) + memória (progresso, falhas).
  Ao abrir de novo, tudo que não tem mp4 entra na fila de novo.

### Modos (valores ajustáveis no topo do `painel.py`)
| Modo | Aulas ao mesmo tempo | Pedaços por vídeo | Limite de banda | Prioridade no Windows |
|---|---|---|---|---|
| Turbo | 3 | 8 | sem limite | normal |
| Leve | 1 | 2 | 1 MB/s | abaixo do normal |

- Na tela: um **interruptor Turbo** (liga/desliga na hora) e uma caixa
  "Ligar Turbo sozinho das 0h às 7h" (horário editável). Turbo desligado = modo Leve.
  Se você mexer no interruptor durante a madrugada, vale a sua escolha até o fim daquele horário.
- Ao trocar de modo com download em andamento: para os vídeos em curso e reinicia com os novos
  valores; o yt-dlp continua do pedaço onde estava.

### Pausar e continuar
- Pausar mata os processos do yt-dlp **iniciados pelo painel** (nunca outros FFmpeg/yt-dlp da máquina).
- O yt-dlp deixa `.part` + `.ytdl` na pasta da aula; ao continuar, pede link novo e retoma.

### Falhas
- Cada vídeo: até 2 tentativas, sempre com link novo. Depois disso, marca "falhou" com o motivo
  e segue. Botão "Tentar falhas de novo".

## Fica para quem constrói
- Visual da página (simples e legível; tema claro/escuro do sistema).
- Porta do servidor.
- Confirmar no plano que o yt-dlp retoma com um link novo (URL diferente, mesmo vídeo);
  se não retomar, apagar o `.part` e recomeçar só aquele vídeo.
