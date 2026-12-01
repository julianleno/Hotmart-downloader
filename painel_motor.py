"""Motor do painel de download: modos Turbo/Leve, fila de aulas e processos do yt-dlp."""
import base64
import json
import os
import re
import sys
from datetime import datetime, timedelta

# Valores dos modos. --limit-rate do yt-dlp vale por conexão: 2 x 512K ≈ 1 MB/s no Leve.
MODOS = {
    'turbo': {'aulas': 3, 'pedacos': 8, 'limite': None, 'prioridade_baixa': False},
    'leve': {'aulas': 1, 'pedacos': 2, 'limite': '512K', 'prioridade_baixa': True},
}


def _na_janela(hora, inicio, fim):
    return inicio <= hora < fim if inicio <= fim else (hora >= inicio or hora < fim)


def modo_atual(agora, auto, inicio, fim, override):
    """'turbo' ou 'leve'. A escolha manual (override = (modo, expira)) vale até expirar."""
    if override and agora < override[1]:
        return override[0]
    return 'turbo' if auto and _na_janela(agora.hour, inicio, fim) else 'leve'


def fim_do_periodo(agora, inicio, fim):
    """Próxima virada da janela do Turbo automático (hora de início ou de fim)."""
    hoje = agora.replace(minute=0, second=0, microsecond=0)
    candidatos = [hoje.replace(hour=hh) + timedelta(days=d) for d in (0, 1) for hh in (inicio, fim)]
    return min(c for c in candidatos if c > agora)


def comando_ytdlp(url, saida, modo):
    m = MODOS[modo]
    cmd = [sys.executable, '-m', 'yt_dlp', '--newline', '--no-warnings', '--continue', '-N', str(m['pedacos'])]
    if m['limite']:
        cmd += ['--limit-rate', m['limite']]
    return cmd + ['--add-header', 'Referer:https://play.hotmart.com/',
                  '--add-header', 'Origin:https://play.hotmart.com', '-o', saida, url]


def ler_progresso(linha):
    m = re.match(r'\[download\]\s+([\d.]+)%', linha.strip())
    return float(m.group(1)) if m else None


def validade_token(token):
    """Data de validade (campo exp) do JWT, sem verificar assinatura."""
    try:
        meio = token.split('.')[1]
        exp = json.loads(base64.urlsafe_b64decode(meio + '=' * (-len(meio) % 4)))['exp']
        return datetime.fromtimestamp(exp)
    except Exception:
        return None


def aula_baixada(pasta, titulo):
    arq = os.path.join(pasta, f'{titulo}.mp4')
    return os.path.isfile(arq) and os.path.getsize(arq) > 10240
