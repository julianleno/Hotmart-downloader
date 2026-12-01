# Baixai: novo nome, vitrine de cursos e visual anos 90/2000

## Por quê
- "Hot Downloader" com uma chama no ícone parecia nome de app adulto e ficava perto demais da marca Hotmart.
- O painel só mostrava o último curso enviado. Com mais de um curso (ou depois de usar o modo terminal) ele abria vazio ("0 cursos").
- O dono quer uma tela inicial bonita e organizada, com cara de desktop retrô que ele curte.

## O que muda
1. **Nome: Baixai** (irmão do Cortai, "baixa aí"). Aparece no painel, na extensão (nome, popup e título), no README, nos avisos do Windows, na janela de escolher pasta e no atalho de inicialização. Ao instalar, o atalho antigo `Hot Downloader.lnk` é apagado.
2. **Vitrine "Seus cursos"** é a tela inicial: um cartão por curso encontrado em `<pasta de download>/*/curso.json`, com o nome, aulas baixadas/total, um bloco por módulo e o estado (baixando, pausado ou completo).
3. **Um curso baixa por vez** (abordagem A). "Baixar este" em outro curso pede confirmação no próprio cartão, pausa o atual e começa o escolhido. "Abrir" leva à tela do curso, que é a tela de hoje reorganizada.
4. **Visual** igual ao protótipo aprovado (https://claude.ai/artifact/GsK98EQnpHb6MAogTQjhGh):
   - janelas cinza com relevo (Mac OS 9) e aba amarela do BeOS no curso ativo
   - visor LCD verde (Winamp) para o placar
   - barra de progresso listrada que anda
   - "Baixando agora" como terminal CRT de Linux
   - papel de parede anos 2000 (céu e morros no claro, aurora no escuro)
   - barra de menu no topo com o Turbo e o relógio
   - Ajustes viram a janela "Painel de controle"
5. **Logo novo:** um marcador de página laranja com uma seta para baixo, com brilho e sombra. Substitui `assets/logo.svg`, `assets/logo-256.png` e os ícones da extensão.

## Fora do escopo
- **Fila de cursos (abordagem B):** fica para um update.
- **Popup da extensão:** troca de nome e de cores, sem redesenho.
- **Motor de download:** continua igual.

## Decisões do construtor
- **Contagem da vitrine:** sai do mesmo teste de "aula baixada" do motor (vídeo > 10 KB). Para não ler o disco a cada 2 s, fica guardada e só é recalculada quando um curso é carregado ou termina.
- **Curso sem `curso.json`:** pastas sem esse arquivo não aparecem (o terminal não grava `curso.json`). Basta enviar o curso pela extensão uma vez.
- **Rotas:** `/cursos` (lista) e `/abrir_curso` (troca o curso ativo). Os mesmos cuidados de origem e Host das rotas atuais valem para elas.
- **Página:** continua embutida no `painel.py`, sem nada para instalar. As fontes vêm do Google Fonts; sem internet, cai na fonte do sistema.
