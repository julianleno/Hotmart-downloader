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


def test_anexos_pela_api_pede_link_sem_cabecalho_club():
    s = SessaoFalsa({
        '/v1/pages/h1/complementary-content': Resposta(200, {'attachments': [
            {'fileMembershipId': 'b', 'fileName': 'Planilha.xlsx', 'fileOrder': 2},
            {'fileMembershipId': 'a', 'fileName': 'Guia.pdf', 'fileOrder': 1}]}),
        '/rest/v3/attachment/a/download': Resposta(200, {'directDownloadUrl': 'https://cdn/Guia.pdf'}),
        '/rest/v3/attachment/b/download': Resposta(403, {}),
    })
    anexos = hotmark.anexos_pela_api(s, '123', 'h1')
    assert anexos == [{'fileName': 'Guia.pdf', 'fileMembershipId': 'a', 'url': 'https://cdn/Guia.pdf'},
                      {'fileName': 'Planilha.xlsx', 'fileMembershipId': 'b', 'url': ''}]
    url, headers = s.pedidos[1]
    assert url == 'https://api-club-hot-club-api.cb.hotmart.com/rest/v3/attachment/a/download'
    assert headers == {'club': None, 'x-product-id': '123'}  # com 'club' a Hotmart devolve 403


def test_anexos_pela_api_sem_resposta():
    assert hotmark.anexos_pela_api(SessaoFalsa({}), '123', 'h1') == []


def test_links_video_novos_sem_link_na_midia_e_falha(monkeypatch):
    class R:
        status_code, text = 200, '<html>desafio anti-robô</html>'

        def json(self):
            return {'medias': [{'type': 'VIDEO', 'url': 'https://player/x'}]}
    monkeypatch.setattr(hotmark.requests, 'get', lambda *a, **k: R())
    assert hotmark.links_video_novos(SessaoFalsa({}), '1', 'h') is None  # não é "aula sem vídeo"


def test_anexo_cortado_nao_fica_como_baixado(tmp_path, monkeypatch):
    class R:
        status_code, headers = 200, {'Content-Type': 'application/pdf', 'Content-Length': '5000'}

        def iter_content(self, chunk_size):
            yield b'x' * 2000
            raise ConnectionError('caiu')
    monkeypatch.setattr(hotmark.requests, 'get', lambda *a, **k: R())
    destino = tmp_path / 'Guia.pdf'
    assert not hotmark.baixar_arquivo_direto('https://cdn/Guia.pdf', str(destino), str(tmp_path))
    assert not destino.exists()


def test_anexo_comprimido_nao_passa_por_cortado(tmp_path, monkeypatch):
    class R:  # Content-Length é do gzip; o requests entrega descomprimido
        status_code, headers = 200, {'Content-Type': 'text/csv', 'Content-Length': '100', 'Content-Encoding': 'gzip'}

        def iter_content(self, chunk_size):
            yield b'x' * 5000
    monkeypatch.setattr(hotmark.requests, 'get', lambda *a, **k: R())
    destino = tmp_path / 'lista.csv'
    assert hotmark.baixar_arquivo_direto('https://cdn/lista.csv', str(destino), str(tmp_path))
    assert destino.stat().st_size == 5000


def test_modo_terminal_pega_descricao_e_anexos_pela_api(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    anexos = [{'fileName': 'Guia.pdf', 'url': 'https://cdn/Guia.pdf'}]
    monkeypatch.setattr(hotmark, 'descricao_pela_api', lambda s, p, h: '<p>Oi</p>')
    monkeypatch.setattr(hotmark, 'anexos_pela_api', lambda s, p, h: anexos)
    monkeypatch.setattr(hotmark, 'links_video_novos', lambda s, p, h: [])
    monkeypatch.setattr(hotmark.time, 'sleep', lambda s: None)
    monkeypatch.setattr(hotmark.requests.Session, 'get', lambda *a, **k: (_ for _ in ()).throw(OSError('sem rede')))
    vistos = []
    monkeypatch.setattr(hotmark, 'baixar_materiais_da_aula', lambda pasta, lesson, s, b: vistos.append(lesson.get('attachments')))
    hotmark.executar_download_do_curso({'courseName': 'C', 'modules': [{'name': 'M', 'lessons': [
        {'title': 'A', 'hash': 'h', 'url': 'https://hotmart.com/club/x/products/1/content/h'}]}]})
    assert vistos == [anexos]
    assert (tmp_path / 'Cursos' / 'C' / '01_M' / '01_A' / 'descricao.txt').read_text(encoding='utf-8') == 'Oi'
