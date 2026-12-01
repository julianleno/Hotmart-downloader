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
