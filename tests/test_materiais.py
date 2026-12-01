import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hotmark


class Download:
    """Resposta do requests.get(stream=True) com o corpo em pedaços."""

    def __init__(self, corpo=b'x' * 5000, status=200, headers=None, text=''):
        self.status_code, self.corpo, self.text = status, corpo, text
        self.headers = {'Content-Type': 'application/pdf', **(headers or {})}

    def iter_content(self, chunk_size):
        yield self.corpo


def test_descricao_html_vira_texto_legivel():
    html = '<p>Oi <a href="https://x.com">site</a></p><ul><li>um</li><li>dois</li></ul>linha<br>quebrada'
    texto = hotmark.html_to_clean_text(html)
    assert 'Oi site (https://x.com)' in texto
    assert '• um' in texto and '• dois' in texto
    assert 'linha\nquebrada' in texto
    assert hotmark.html_to_clean_text('  só texto  ') == 'só texto'
    assert hotmark.html_to_clean_text('') == ''


def test_salvar_descricao_grava_txt_e_html_sem_sobrescrever(tmp_path):
    hotmark.salvar_descricao(str(tmp_path), '<p>Primeira</p>')
    hotmark.salvar_descricao(str(tmp_path), '<p>Segunda</p>')
    assert (tmp_path / 'descricao.txt').read_text(encoding='utf-8') == 'Primeira'
    assert (tmp_path / 'descricao.html').read_text(encoding='utf-8') == '<p>Primeira</p>'
    hotmark.salvar_descricao(str(tmp_path / 'nada'), '')
    assert not (tmp_path / 'nada').exists()


def test_links_na_descricao():
    assert hotmark.link_exportacao_google('https://docs.google.com/spreadsheets/d/AB-1/edit#gid=0') == (
        'https://docs.google.com/spreadsheets/d/AB-1/export?format=xlsx', 'xlsx')
    assert hotmark.link_exportacao_google('https://docs.google.com/document/d/X/edit')[1] == 'pdf'
    assert hotmark.link_exportacao_google('https://site.com/a.pdf') == (None, None)
    assert hotmark.extrair_google_drive_urls('veja https://drive.google.com/file/d/ID_1/view') == [
        ('ID_1', 'https://drive.google.com/file/d/ID_1/preview', 'https://drive.google.com/uc?export=download&id=ID_1')]
    diretos = hotmark.extrair_links_arquivos_diretos('<a href="https://s.com/Guia.PDF?v=2">x</a> https://s.com/pagina')
    assert diretos == ['https://s.com/Guia.PDF?v=2']
    assert hotmark.extrair_links_arquivos_diretos('') == []


def test_nome_real_do_anexo():
    nome = hotmark.extrair_nome_real_do_anexo
    assert nome('https://cdn/x', 'Planilha: custos?.xlsx') == 'Planilha custos.xlsx'
    r = Download(headers={'Content-Disposition': "attachment; filename*=UTF-8''Gest%C3%A3o.pdf"})
    assert nome('https://cdn/x', 'material.pdf', r) == 'Gestão.pdf'
    r = Download(headers={'Content-Disposition': 'attachment; filename="Guia final.pdf"'})
    assert nome('https://cdn/x', 'material', r) == 'Guia final.pdf'
    assert nome('https://cdn/download?filename%3DAula%25201.pdf&x=1', 'material') == 'Aula 1.pdf'
    assert nome('https://cdn/pasta/Apostila%202.pdf', 'anexo.pdf') == 'Apostila 2.pdf'
    assert nome('https://cdn/download', 'anexo_F1.pdf') == 'anexo_F1.pdf'
    assert nome('https://cdn/x', '../../fora.pdf') == '....fora.pdf'  # não sai da pasta Materiais


def test_baixar_arquivo_direto(tmp_path, monkeypatch):
    pedidos = []

    def get(url, **k):
        pedidos.append(url)
        return respostas.pop(0)
    monkeypatch.setattr(hotmark.requests, 'get', get)

    respostas = [Download()]
    assert hotmark.baixar_arquivo_direto('https://cdn/Guia.pdf', str(tmp_path / 'Guia.pdf'), str(tmp_path))
    assert (tmp_path / 'Guia.pdf').stat().st_size == 5000
    # já baixado: não pede de novo
    assert hotmark.baixar_arquivo_direto('https://cdn/Guia.pdf', str(tmp_path / 'Guia.pdf'), str(tmp_path))
    assert len(pedidos) == 1

    respostas = [Download(headers={'Content-Type': 'text/html'})]  # página de login, não o arquivo
    assert not hotmark.baixar_arquivo_direto('https://cdn/b.pdf', str(tmp_path / 'b.pdf'), str(tmp_path))
    respostas = [Download(status=404)]
    assert not hotmark.baixar_arquivo_direto('https://cdn/c.pdf', str(tmp_path / 'c.pdf'), str(tmp_path))
    assert not (tmp_path / 'b.pdf').exists() and not (tmp_path / 'c.pdf').exists()

    # Google Planilhas: troca o editor pelo link de exportação e grava .xlsx
    respostas = [Download(headers={'Content-Type': 'application/vnd.ms-excel'})]
    url = 'https://docs.google.com/spreadsheets/d/AB/edit'
    assert hotmark.baixar_arquivo_direto(url, str(tmp_path / 'Planilha.pdf'), str(tmp_path))
    assert pedidos[-1].endswith('/export?format=xlsx') and (tmp_path / 'Planilha.xlsx').exists()
    assert not [p for p in os.listdir(tmp_path) if p.endswith('.part')]


def test_baixar_google_drive_passa_pelo_aviso_de_virus(tmp_path, monkeypatch):
    aviso = Download(text='<a href="/uc?export=download&confirm=t&id=ID">Baixar mesmo assim</a>')
    pedidos = []

    class Sessao:
        def get(self, url, stream=False):
            pedidos.append(url)
            return aviso if len(pedidos) == 1 else Download(corpo=b'%PDF' * 100)
    monkeypatch.setattr(hotmark.requests, 'Session', Sessao)
    destino = tmp_path / 'g.pdf'
    assert hotmark.baixar_google_drive('ID', 'https://drive.google.com/uc?export=download&id=ID', str(destino), str(tmp_path))
    assert pedidos[1] == 'https://drive.google.com/uc?export=download&confirm=t&id=ID'
    assert destino.stat().st_size == 400


def test_materiais_da_aula_junta_drive_links_e_anexos(tmp_path, monkeypatch):
    drive, diretos = [], []
    monkeypatch.setattr(hotmark, 'baixar_google_drive', lambda fid, url, caminho, base: drive.append(fid) or True)
    monkeypatch.setattr(hotmark, 'baixar_arquivo_direto', lambda url, caminho, base, s: diretos.append(
        (url, os.path.basename(caminho))) or True)
    monkeypatch.setattr(hotmark, 'link_do_anexo', lambda s, produto, fid: f'https://cdn/{produto}/{fid}')
    aula = {
        'url': 'https://hotmart.com/club/x/products/77/content/h',
        'description': ('https://drive.google.com/file/d/D1/view e https://s.com/Guia.pdf '
                        'e https://docs.google.com/document/d/DOC/edit'),
        'attachments': [{'fileName': 'Planilha.xlsx', 'url': 'https://cdn/assinado'},
                        {'fileName': 'Sem link.pdf', 'fileMembershipId': 'F9'},
                        {'fileName': 'Sem nada.pdf'}],
    }
    assert hotmark.baixar_materiais_da_aula(str(tmp_path), aula, object(), str(tmp_path))
    assert drive == ['D1']
    assert sorted(diretos) == sorted([
        ('https://s.com/Guia.pdf', 'Guia.pdf'),
        ('https://docs.google.com/document/d/DOC', 'material_anexo.pdf'),
        ('https://cdn/assinado', 'Planilha.xlsx'),
        ('https://cdn/77/F9', 'Sem link.pdf'),
    ])
    assert (tmp_path / 'Materiais').is_dir()


def test_aula_sem_material_nao_cria_pasta(tmp_path):
    assert not hotmark.baixar_materiais_da_aula(str(tmp_path), {'description': 'só texto'}, None, str(tmp_path))
    assert not (tmp_path / 'Materiais').exists()
