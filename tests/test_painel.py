import json
import os
import sys
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from painel import criar_servidor


class MotorFalso:
    def __init__(self):
        self.chamadas = []

    def __getattr__(self, nome):
        return lambda *a: self.chamadas.append((nome, a))

    def estado(self):
        return {'curso': None, 'rodando': False, 'aulas': []}


def servidor():
    motor = MotorFalso()
    srv = criar_servidor(motor, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return motor, srv, srv.server_address[1]


def pedir(porta, caminho, origin=None, corpo=None):
    req = urllib.request.Request(f'http://127.0.0.1:{porta}{caminho}', data=corpo,
                                 method='POST' if corpo is not None else 'GET')
    if origin:
        req.add_header('Origin', origin)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_origin_estranho_recusado():
    motor, srv, porta = servidor()
    assert pedir(porta, '/rodar', 'https://site.com', b'{}')[0] == 403
    assert pedir(porta, '/rodar', None, b'{}')[0] == 403
    assert motor.chamadas == []
    srv.shutdown()


def test_extensao_aceita():
    motor, srv, porta = servidor()
    assert pedir(porta, '/curso', 'chrome-extension://abc', b'{"courseName": "X"}')[0] == 200
    assert motor.chamadas == [('carregar_curso', ({'courseName': 'X'},))]
    srv.shutdown()


def test_pagina_aceita_comandos():
    motor, srv, porta = servidor()
    assert pedir(porta, '/turbo', f'http://127.0.0.1:{porta}', b'{"ligado": true}')[0] == 200
    assert motor.chamadas == [('definir_turbo', (True,))]
    srv.shutdown()


def test_estado_json():
    motor, srv, porta = servidor()
    status, corpo = pedir(porta, '/estado')
    assert status == 200 and json.loads(corpo)['rodando'] is False
    status, corpo = pedir(porta, '/')
    assert status == 200 and b'<title>' in corpo
    srv.shutdown()


def test_erro_na_acao_responde_500():
    class Quebra(MotorFalso):
        def carregar_curso(self, corpo):
            raise ValueError('curso inválido')
    motor = Quebra()
    srv = criar_servidor(motor, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    porta = srv.server_address[1]
    status, corpo = pedir(porta, '/curso', 'chrome-extension://abc', b'[1, 2]')
    assert status == 500 and 'curso inválido' in json.loads(corpo)['erro']
    srv.shutdown()


def test_content_length_negativo():
    import http.client
    motor, srv, porta = servidor()
    c = http.client.HTTPConnection('127.0.0.1', porta, timeout=3)
    c.putrequest('POST', '/rodar')
    c.putheader('Origin', 'chrome-extension://abc')
    c.putheader('Content-Length', '-1')
    c.endheaders()
    assert c.getresponse().status == 400 and motor.chamadas == []
    srv.shutdown()


def test_preflight_so_para_extensao():
    import http.client
    motor, srv, porta = servidor()
    for origin, esperado in (('chrome-extension://abc', 204), ('https://site.com', 403)):
        c = http.client.HTTPConnection('127.0.0.1', porta, timeout=3)
        c.request('OPTIONS', '/curso', headers={'Origin': origin})
        r = c.getresponse()
        assert r.status == esperado
        assert (r.getheader('Access-Control-Allow-Origin') == origin) == (esperado == 204)
    srv.shutdown()


def test_pedidos_estranhos():
    import http.client
    motor, srv, porta = servidor()
    ext = 'chrome-extension://abc'
    assert pedir(porta, '/nada')[0] == 404
    assert pedir(porta, '/nada', ext, b'{}')[0] == 404
    assert pedir(porta, '/rodar', ext, b'{nao e json')[0] == 400
    c = http.client.HTTPConnection('127.0.0.1', porta, timeout=3)
    c.request('GET', '/estado', headers={'Host': 'site-malicioso.com'})  # DNS rebinding
    assert c.getresponse().status == 403
    c = http.client.HTTPConnection('127.0.0.1', porta, timeout=3)
    c.putrequest('POST', '/curso')
    c.putheader('Origin', ext)
    c.putheader('Content-Length', str(30 * 1024 * 1024))
    c.endheaders()
    assert c.getresponse().status == 413
    assert motor.chamadas == []
    srv.shutdown()


def test_acoes_chegam_no_motor_com_os_valores():
    motor, srv, porta = servidor()
    ext = 'chrome-extension://abc'
    pedir(porta, '/auto', ext, b'{"ativo": false, "inicio": 22, "fim": 6}')
    pedir(porta, '/modos', ext, b'{"turbo_aulas": 4, "leve_kbps": 512}')
    pedir(porta, '/abrir', ext, b'{"indice": 3, "tipo": "video"}')
    pedir(porta, '/pasta', ext, b'{"pasta": "D:/Cursos", "mover": false}')
    pedir(porta, '/login', ext, b'{"token": "t"}')
    assert motor.chamadas == [('definir_auto', (False, 22, 6)), ('definir_modos', (4, 512)),
                              ('abrir', (3, 'video')), ('definir_pasta', ('D:/Cursos', False)),
                              ('atualizar_login', ('t',))]
    srv.shutdown()


def test_ponta_a_ponta_com_motor_de_verdade(tmp_path, monkeypatch):
    import time
    import painel_motor
    from painel_motor import Motor
    monkeypatch.setattr(painel_motor, 'links_video_novos', lambda s, p, h: [f'https://novo/{h}.m3u8'])
    monkeypatch.setattr(painel_motor, 'anexos_pela_api', lambda *a: [])
    monkeypatch.setattr(painel_motor, 'descricao_pela_api', lambda *a: '<p>Descrição</p>')
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula', lambda *a: False)

    def baixar(url, saida, modo, progresso):
        progresso(50.0)
        with open(saida, 'wb') as f:
            f.write(b'x' * 20000)
        return True, 'OK'
    motor = Motor(raiz=str(tmp_path / 'Cursos'), baixar_video=baixar, config_path=str(tmp_path / 'cfg.json'),
                  relogio_segundos=None)
    srv = criar_servidor(motor, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    porta, ext = srv.server_address[1], 'chrome-extension://abc'
    curso = {'courseName': 'Curso E2E', 'token': '', 'modules': [{'name': 'Mod', 'lessons': [
        {'title': f'Aula {i}', 'hash': f'h{i}', 'url': 'https://hotmart.com/club/x/products/9/content/h'} for i in range(3)]}]}
    assert pedir(porta, '/curso', ext, json.dumps(curso).encode())[0] == 200
    assert pedir(porta, '/rodar', f'http://127.0.0.1:{porta}', b'{}')[0] == 200
    fim = time.time() + 5
    while time.time() < fim and json.loads(pedir(porta, '/estado')[1])['contagem']['baixada'] < 3:
        time.sleep(0.05)
    estado = json.loads(pedir(porta, '/estado')[1])
    assert estado['contagem'] == {'baixada': 3, 'baixando': 0, 'falhou': 0, 'falta': 0}
    assert (tmp_path / 'Cursos' / 'Curso E2E' / '01_Mod' / '02_Aula 1' / 'descricao.txt').read_text(encoding='utf-8') == 'Descrição'
    srv.shutdown()


def test_rotas_da_vitrine():
    class ComCursos(MotorFalso):
        def cursos(self):
            return [{'pasta': 'A'}]
    motor = ComCursos()
    srv = criar_servidor(motor, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    porta, ext = srv.server_address[1], 'chrome-extension://abc'
    status, corpo = pedir(porta, '/cursos')
    assert status == 200 and json.loads(corpo) == [{'pasta': 'A'}]
    pedir(porta, '/ver_curso', ext, b'{"pasta": "A"}')
    pedir(porta, '/baixar_curso', ext, b'{"pasta": "A"}')
    assert motor.chamadas == [('ver_curso', ('A',)), ('baixar_curso', ('A',))]
    srv.shutdown()


def test_nome_antigo_sumiu():
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    arquivos = ['painel.py', 'painel_motor.py', 'hotmark.py'] + [
        os.path.join('extensao_hotmart', f) for f in os.listdir(os.path.join(raiz, 'extensao_hotmart')) if '.' in f]
    com_nome_antigo = [f for f in arquivos if f.endswith(('.py', '.js', '.json', '.html', '.css'))
                       and any('Hot Downloader' in linha and 'ATALHO_ANTIGO' not in linha
                               for linha in open(os.path.join(raiz, f), encoding='utf-8'))]
    assert com_nome_antigo == []


def test_desinstalar_apaga_atalho_novo_e_antigo(tmp_path, monkeypatch):
    import painel
    monkeypatch.setattr(painel, '_pasta_inicializar', lambda: str(tmp_path))
    for nome in ('Baixai.lnk', 'Hot Downloader.lnk'):
        (tmp_path / nome).write_bytes(b'x')
    painel.desinstalar()
    assert list(tmp_path.iterdir()) == []


def test_pagina_nova():
    from painel import PAGINA
    assert '<title>Baixai</title>' in PAGINA and 'id="grade"' in PAGINA
    for p in ('aqua', 'y2k', 'ps2', 'colina'):
        assert f'data-p="{p}"' in PAGINA
    for rota in ('/cursos', '/ver_curso', '/baixar_curso', '/estado', '/abrir', '/turbo', '/pasta'):
        assert f"'{rota}'" in PAGINA


def test_script_da_pagina_compila(tmp_path):
    import re
    import shutil
    import subprocess
    import pytest
    from painel import PAGINA
    if not shutil.which('node'):
        pytest.skip('sem node')
    js = tmp_path / 'pagina.js'
    js.write_text('\n'.join(re.findall(r'<script>(.*?)</script>', PAGINA, re.S)), encoding='utf-8')
    r = subprocess.run(['node', '--check', str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
