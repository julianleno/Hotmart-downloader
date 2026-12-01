import base64
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import painel_motor
from painel_motor import Motor

SEGREDO = 'SEGREDO123'


def token(exp):
    meio = base64.urlsafe_b64encode(json.dumps({'exp': exp, 'x': SEGREDO}).encode()).decode().rstrip('=')
    return f'h.{meio}.s'


def curso(exp=None):
    aulas = [{'title': f'A{i}', 'hash': f'h{i}', 'url': 'https://hotmart.com/club/x/products/1/content/h',
              'm3u8Url': 'https://velho/m.m3u8'} for i in range(3)]
    return {'courseName': 'Curso T', 'subdomain': 'x', 'token': token(exp or time.time() + 3600),
            'modules': [{'name': 'Mod', 'order': 1, 'lessons': aulas}]}


def esperar(cond, seg=5):
    fim = time.time() + seg
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.02)
    return False


def novo_motor(tmp_path, monkeypatch, baixar):
    monkeypatch.setattr(painel_motor, 'links_video_novos', lambda s, p, h: [f'https://novo/{h}.m3u8'])
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula', lambda *a, **k: False)
    m = Motor(raiz=str(tmp_path / 'Cursos'), baixar_video=baixar,
              config_path=str(tmp_path / 'cfg.json'), relogio_segundos=None)
    m.config['auto']['ativo'] = False  # modo Leve fixo (1 trabalhador), independente da hora do teste
    return m


def grava(saida):
    with open(saida, 'wb') as f:
        f.write(b'x' * 20000)


def test_fila_pula_baixadas(tmp_path, monkeypatch):
    chamadas = []

    def baixar(url, saida, modo, ao_progresso):
        chamadas.append(url)
        grava(saida)
        return True, 'OK'

    m = novo_motor(tmp_path, monkeypatch, baixar)
    m.carregar_curso(curso())
    pasta = m.aulas[0]['pasta']
    os.makedirs(pasta, exist_ok=True)
    grava(os.path.join(pasta, 'A0.mp4'))
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: not m.estado()['rodando'])
    assert sorted(chamadas) == ['https://novo/h1.m3u8', 'https://novo/h2.m3u8']
    assert m.estado()['contagem']['baixada'] == 3


def test_pausar_e_continuar(tmp_path, monkeypatch):
    liberar = threading.Event()

    def baixar(url, saida, modo, ao_progresso):
        ao_progresso(10.0)
        while not liberar.is_set():
            if m._parar.is_set():
                return False, 'pausado'
            time.sleep(0.01)
        grava(saida)
        return True, 'OK'

    m = novo_motor(tmp_path, monkeypatch, baixar)
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixando'] == 1)
    m.pausar()
    e = m.estado()
    assert e['rodando'] is False and e['contagem']['baixada'] == 0 and e['contagem']['falta'] == 3
    liberar.set()
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)


def test_falha_tenta_duas_vezes(tmp_path, monkeypatch):
    chamadas = []

    def baixar(url, saida, modo, ao_progresso):
        chamadas.append(url)
        return False, '403 (link recusado)'

    m = novo_motor(tmp_path, monkeypatch, baixar)
    c = curso()
    c['modules'][0]['lessons'] = c['modules'][0]['lessons'][:1]
    m.carregar_curso(c)
    m.rodar()
    assert esperar(lambda: not m.estado()['rodando'])
    aula = m.estado()['aulas'][0]
    assert len(chamadas) == 2 and aula['status'] == 'falhou' and aula['motivo'] == '403 (link recusado)'
    m.tentar_falhas()
    assert esperar(lambda: len(chamadas) == 4 and not m.estado()['rodando'])


def test_para_quando_token_vencido(tmp_path, monkeypatch):
    chamadas = []
    m = novo_motor(tmp_path, monkeypatch, lambda *a: chamadas.append(a) or (True, 'OK'))
    m.carregar_curso(curso(exp=time.time() - 60))
    m.rodar()
    time.sleep(0.2)
    e = m.estado()
    assert chamadas == [] and e['token_vencido'] is True and e['rodando'] is False


def test_estado_sem_token(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    assert SEGREDO not in json.dumps(m.estado(), default=str)


def test_carregar_ultimo(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    m2 = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    assert m2.carregar_ultimo() is True and m2.estado()['curso'] == 'Curso T'


def test_pausar_durante_materiais_nao_inicia_video(tmp_path, monkeypatch):
    chamadas = []
    m = novo_motor(tmp_path, monkeypatch, lambda *a: chamadas.append(a) or (True, 'OK'))
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula', lambda *a, **k: time.sleep(0.5))
    m.carregar_curso(curso())
    m.rodar()
    time.sleep(0.1)
    inicio = time.time()
    m.pausar()
    assert time.time() - inicio < 3
    time.sleep(1)
    assert chamadas == []
    assert m.estado()['contagem']['falta'] == 3


def test_troca_de_modo_nao_baixa_a_mesma_aula_duas_vezes(tmp_path, monkeypatch):
    saidas = []
    m = novo_motor(tmp_path, monkeypatch, None)
    m.baixar_video = lambda url, saida, modo, p: (saidas.append(saida), grava(saida), (True, 'OK'))[2]
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula', lambda *a, **k: time.sleep(0.3))
    m.carregar_curso(curso())
    m.rodar()
    time.sleep(0.1)
    m.pausar()
    m.rodar()
    assert esperar(lambda: not m.estado()['rodando'] and m.estado()['contagem']['baixada'] == 3)
    time.sleep(0.6)
    assert len(saidas) == len(set(saidas)) == 3


def test_turbo_manual_sem_auto_nao_expira(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.definir_turbo(True)
    assert m.override[1] == painel_motor.datetime.max


def test_falha_ao_pedir_link_nao_vira_sem_video(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    monkeypatch.setattr(painel_motor, 'links_video_novos', lambda s, p, h: None)
    c = curso()
    c['modules'][0]['lessons'] = [dict(c['modules'][0]['lessons'][0], m3u8Url='')]
    m.carregar_curso(c)
    m.rodar()
    assert esperar(lambda: not m.estado()['rodando'])
    assert m.estado()['aulas'][0]['status'] == 'falhou'


def test_reenviar_curso_continua_se_estava_rodando(tmp_path, monkeypatch):
    liberar = threading.Event()

    def baixar(url, saida, modo, p):
        while not liberar.is_set():
            if m._parar.is_set():
                return False, 'pausado'
            time.sleep(0.01)
        grava(saida)
        return True, 'OK'

    m = novo_motor(tmp_path, monkeypatch, baixar)
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixando'] == 1)
    m.carregar_curso(curso())
    assert m.estado()['rodando'] is True
    liberar.set()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)
