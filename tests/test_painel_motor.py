import base64
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from painel_motor import aula_baixada, comando_ytdlp, fim_do_periodo, ler_progresso, modo_atual, validade_token


def h(hora, minuto=0, dia=1):
    return datetime(2026, 12, dia, hora, minuto)


def test_modo_auto_madrugada():
    assert modo_atual(h(3), True, 0, 7, None) == 'turbo'
    assert modo_atual(h(10), True, 0, 7, None) == 'leve'


def test_modo_janela_vira_meia_noite():
    assert modo_atual(h(23), True, 22, 6, None) == 'turbo'
    assert modo_atual(h(5), True, 22, 6, None) == 'turbo'
    assert modo_atual(h(12), True, 22, 6, None) == 'leve'


def test_override_expira():
    assert modo_atual(h(3), True, 0, 7, ('leve', h(7))) == 'leve'
    assert modo_atual(h(7, 30), False, 0, 7, ('turbo', h(7))) == 'leve'
    assert modo_atual(h(10), False, 0, 7, ('turbo', h(0, dia=2))) == 'turbo'
    assert fim_do_periodo(h(3), 0, 7) == h(7)
    assert fim_do_periodo(h(10), 0, 7) == h(0, dia=2)


def test_comando_turbo_e_leve():
    t = comando_ytdlp('U', 'S.mp4', 'turbo')
    lv = comando_ytdlp('U', 'S.mp4', 'leve')
    assert t[t.index('-N') + 1] == '8' and '--limit-rate' not in t
    assert lv[lv.index('-N') + 1] == '2' and lv[lv.index('--limit-rate') + 1] == '512K'
    assert t[-1] == 'U' and lv[-1] == 'U'
    assert 'Referer:https://play.hotmart.com/' in t and 'Origin:https://play.hotmart.com' in t


def test_ler_progresso():
    assert ler_progresso('[download]  37.8% of ~ 152.76MiB at 2.77MiB/s ETA 00:35 (frag 231/609)') == 37.8
    assert ler_progresso('[info] x') is None


def test_validade_token():
    meio = base64.urlsafe_b64encode(json.dumps({'exp': 1765742340}).encode()).decode().rstrip('=')
    assert validade_token(f'aaa.{meio}.bbb') == datetime.fromtimestamp(1765742340)
    assert validade_token('lixo') is None
    assert validade_token('') is None


def test_aula_baixada_ignora_part(tmp_path):
    (tmp_path / 'T.mp4.part').write_bytes(b'x' * 20000)
    (tmp_path / 'T.mp4.ytdl').write_bytes(b'x')
    (tmp_path / 'T.parcial.mp4').write_bytes(b'x' * 20000)
    assert aula_baixada(str(tmp_path), 'T') is False
    (tmp_path / 'T.mp4').write_bytes(b'x' * 20000)
    assert aula_baixada(str(tmp_path), 'T') is True


def test_janela_com_inicio_igual_fim_e_o_dia_todo():
    assert modo_atual(h(10), True, 0, 0, None) == 'turbo'
    assert modo_atual(h(23), True, 5, 5, None) == 'turbo'


def test_limite_do_leve_ajustavel():
    lv = comando_ytdlp('U', 'S.mp4', 'leve', leve_kbps=2048)
    assert lv[lv.index('--limit-rate') + 1] == '1024K'


def test_ler_velocidade():
    from painel_motor import ler_velocidade
    assert ler_velocidade('[download]  37.8% of ~ 152.76MiB at    2.50MiB/s ETA 00:35 (frag 231/609)') == 2.5 * 1024 ** 2
    assert ler_velocidade('[download]  10% of 1GiB at  512.00KiB/s ETA 1:00') == 512 * 1024
    assert ler_velocidade('[download]  10% of 1GiB at Unknown B/s') is None


def test_estimar_eta():
    from painel_motor import estimar_eta
    assert estimar_eta(600, 1, 10) is None
    assert estimar_eta(600, 3, 9) == 1800


def test_ytdlp_url_depois_de_dois_tracos_e_sem_pedaco_faltando():
    c = comando_ytdlp('--config-locations=x', 'S.mp4', 'turbo')
    assert c[-2:] == ['--', '--config-locations=x']  # link nunca vira opção do yt-dlp
    assert '--abort-on-unavailable-fragments' in c
