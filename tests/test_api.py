import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hotmark


class Resposta:
    def __init__(self, status, corpo):
        self.status_code, self._corpo = status, corpo

    def json(self):
        return self._corpo


class SessaoFalsa:
    def __init__(self, respostas):
        self.respostas, self.pedidos = respostas, []
        self.headers = {'user-agent': 'x'}

    def get(self, url, headers=None, timeout=None):
        self.pedidos.append((url, headers))
        for trecho, resp in self.respostas.items():
            if trecho in url:
                return resp
        return Resposta(404, {})


NAV = {'modules': [
    {'name': 'Boas vindas', 'locked': False, 'pages': [
        {'name': 'Comece por aqui!', 'hash': 'h1', 'hasPlayerMedia': True, 'locked': False},
        {'name': 'Texto de abertura', 'hash': 'h2', 'hasPlayerMedia': False, 'locked': False}]},
    {'name': 'Bloqueado', 'locked': True, 'pages': [{'name': 'X', 'hash': 'h3', 'hasPlayerMedia': True, 'locked': True}]},
]}


def test_curso_pela_api_monta_a_grade():
    s = SessaoFalsa({'/v1/navigation': Resposta(200, NAV)})
    mods = hotmark.curso_pela_api(s, '123', 'meu-clube')
    assert [m['name'] for m in mods] == ['Boas vindas']  # módulo bloqueado fica de fora
    a1, a2 = mods[0]['lessons']
    assert a1['title'] == 'Comece por aqui!' and a1['hash'] == 'h1' and not a1.get('noVideo')
    assert a1['url'] == 'https://hotmart.com/pt-BR/club/meu-clube/products/123/content/h1'
    assert a2['noVideo'] is True
    assert s.pedidos[0][1] == {'x-product-id': '123'}


def test_curso_pela_api_sem_resposta():
    assert hotmark.curso_pela_api(SessaoFalsa({}), '123', 'c') is None


def test_descricao_pela_api():
    s = SessaoFalsa({'/v2/web/lessons/h1': Resposta(200, {'content': '<p>Oi</p>'})})
    assert hotmark.descricao_pela_api(s, '123', 'h1') == '<p>Oi</p>'
    assert hotmark.descricao_pela_api(SessaoFalsa({}), '123', 'h1') == ''
