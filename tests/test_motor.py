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
    monkeypatch.setattr(painel_motor, 'anexos_pela_api', lambda *a, **k: [])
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


def test_nome_de_curso_perigoso_fica_dentro_da_raiz(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    c = curso(); c['courseName'] = '..'
    m.carregar_curso(c)
    assert os.path.dirname(os.path.abspath(m.base)) == os.path.abspath(m.raiz)


def test_avisa_quando_termina(tmp_path, monkeypatch):
    avisos = []
    monkeypatch.setattr(painel_motor, 'notificar', lambda titulo, texto: avisos.append(titulo))
    m = novo_motor(tmp_path, monkeypatch, lambda url, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    m.carregar_curso(curso())
    m.rodar()
    assert esperar(lambda: avisos == ['Download concluído'])


def test_avisa_quando_login_vence(tmp_path, monkeypatch):
    avisos = []
    monkeypatch.setattr(painel_motor, 'notificar', lambda titulo, texto: avisos.append(titulo))
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso(exp=time.time() - 60))
    m.rodar()
    assert avisos == ['Login da Hotmart vencido']


def test_atualizar_login_retoma(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
    m = novo_motor(tmp_path, monkeypatch, lambda url, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    m.carregar_curso(curso(exp=time.time() - 60))
    m.rodar()
    assert m.estado()['token_vencido'] is True
    m.atualizar_login(token(time.time() + 3600))
    assert m.estado()['token_vencido'] is False
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 3)
    with open(os.path.join(m.base, 'curso.json'), encoding='utf-8') as f:
        assert json.load(f)['token'] == m.data['token']


def test_definir_modos(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.definir_modos(turbo_aulas=9, leve_kbps=50)
    assert m.config['modos'] == {'turbo_aulas': 6, 'leve_kbps': 128}
    assert m.estado()['modos'] == {'turbo_aulas': 6, 'leve_kbps': 128}


def test_abrir_pasta_e_video(tmp_path, monkeypatch):
    abertos = []
    monkeypatch.setattr(painel_motor.os, 'startfile', lambda p: abertos.append(p), raising=False)
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    pasta = m.aulas[0]['pasta']; os.makedirs(pasta); grava(os.path.join(pasta, 'A0.mp4'))
    assert m.abrir(0, 'video') is True and abertos[-1].endswith('A0.mp4')
    assert m.abrir(0, 'pasta') is True and abertos[-1] == pasta
    assert m.abrir(1, 'video') is False
    assert m.abrir(99, 'pasta') is False


def test_curso_so_com_produto_monta_pela_api(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'curso_pela_api', lambda s, pid, club: [
        {'name': 'Mod', 'order': 1, 'lessons': [{'title': 'A0', 'hash': 'h0', 'order': 1,
                                                 'url': f'https://hotmart.com/pt-BR/club/{club}/products/{pid}/content/h0'}]}])
    descricoes = []
    monkeypatch.setattr(painel_motor, 'descricao_pela_api', lambda s, pid, h: '<p>desc</p>')
    monkeypatch.setattr(painel_motor, 'salvar_descricao', lambda pasta, html: descricoes.append(html))
    m = novo_motor(tmp_path, monkeypatch, lambda url, saida, modo, p: (grava(saida), (True, 'OK'))[1])
    m.carregar_curso({'courseName': 'meu-clube', 'subdomain': 'meu-clube', 'productId': '123',
                      'token': token(time.time() + 3600)})
    assert [a['titulo'] for a in m.aulas] == ['A0']
    m.rodar()
    assert esperar(lambda: m.estado()['contagem']['baixada'] == 1)
    assert descricoes == ['<p>desc</p>']


def test_curso_pela_api_falhou(tmp_path, monkeypatch):
    monkeypatch.setattr(painel_motor, 'curso_pela_api', lambda *a: None)
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    import pytest
    with pytest.raises(ValueError):
        m.carregar_curso({'courseName': 'c', 'subdomain': 'c', 'productId': '1', 'token': token(time.time() + 60)})


def test_reaproveita_video_com_nome_antigo(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    c = curso()
    c['modules'][0]['lessons'][1]['title'] = 'A1 Disponível até 04022027 às'
    m.carregar_curso(c)
    velha = m.aulas[1]['pasta']
    os.makedirs(velha); grava(os.path.join(velha, 'A1 Disponível até 04022027 às.mp4'))
    c['modules'][0]['lessons'][1]['title'] = 'A1'  # nome limpo, como vem da API
    m.carregar_curso(c)
    a = m.aulas[1]
    assert a['status'] == 'baixada'
    assert os.path.isfile(os.path.join(a['pasta'], 'A1.mp4')) and not os.path.exists(velha)


def test_trocar_pasta_move_o_curso(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    pasta = m.aulas[0]['pasta']; os.makedirs(pasta); grava(os.path.join(pasta, 'A0.mp4'))
    nova = str(tmp_path / 'Outro HD' / 'Cursos')
    m.definir_pasta(nova, mover=True)
    assert m.raiz == nova and m.config['pasta'] == nova
    assert m.estado()['contagem']['baixada'] == 1 and m.aulas[0]['pasta'].startswith(nova)
    assert not os.path.exists(pasta)
    assert m.config['ultimo_curso'].startswith(nova)


def test_trocar_pasta_sem_mover(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    pasta = m.aulas[0]['pasta']; os.makedirs(pasta); grava(os.path.join(pasta, 'A0.mp4'))
    m.definir_pasta(str(tmp_path / 'Nova'), mover=False)
    assert os.path.exists(pasta) and m.estado()['contagem']['baixada'] == 0
    assert os.path.isfile(m.config['ultimo_curso'])


def test_pasta_relativa_recusada(tmp_path, monkeypatch):
    import pytest
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    with pytest.raises(ValueError):
        m.definir_pasta('relativa/x')


def test_motor_usa_pasta_salva(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg.json'
    cfg.write_text(json.dumps({'pasta': str(tmp_path / 'Salva')}), encoding='utf-8')
    m = Motor(raiz=str(tmp_path / 'Padrao'), config_path=str(cfg), relogio_segundos=None)
    assert m.raiz == str(tmp_path / 'Salva') and m.estado()['pasta'] == m.raiz


def test_aula_com_varios_videos_baixa_todos(tmp_path, monkeypatch):
    feitos = []

    def baixar(url, saida, modo, p):
        feitos.append((url, os.path.basename(saida)))
        if url.endswith('v2') and len(feitos) == 1:
            return False, 'caiu'  # 1ª tentativa do extra falha; a 2ª pula o que já existe
        grava(saida)
        return True, 'OK'

    m = novo_motor(tmp_path, monkeypatch, baixar)
    monkeypatch.setattr(painel_motor, 'links_video_novos', lambda s, p, h: ['u/v1', 'u/v2', 'u/v3'])
    c = curso()
    c['modules'][0]['lessons'] = c['modules'][0]['lessons'][:1]
    m.carregar_curso(c)
    m.rodar()
    assert esperar(lambda: not m.estado()['rodando'])
    # extras antes do principal: A0.mp4 só existe quando a aula inteira terminou
    assert feitos == [('u/v2', 'A0 (2).mp4'),
                      ('u/v2', 'A0 (2).mp4'), ('u/v3', 'A0 (3).mp4'), ('u/v1', 'A0.mp4')]
    assert sorted(os.listdir(m.aulas[0]['pasta'])) == ['A0 (2).mp4', 'A0 (3).mp4', 'A0.mp4']
    assert m.estado()['aulas'][0]['status'] == 'baixada'


def test_nao_reaproveita_video_de_outra_aula_com_nome_parecido(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    c = curso()
    c['modules'][0]['lessons'][1]['title'] = 'A1 2'
    m.carregar_curso(c)
    outra = m.aulas[1]['pasta']
    os.makedirs(outra); grava(os.path.join(outra, 'A1 2.mp4'))
    c['modules'][0]['lessons'][1]['title'] = 'A1'  # "Live" não pode roubar o vídeo da "Live 2"
    m.carregar_curso(c)
    assert m.aulas[1]['status'] == 'falta' and os.path.isfile(os.path.join(outra, 'A1 2.mp4'))


def test_pasta_dentro_do_curso_ou_de_rede_recusada(tmp_path, monkeypatch):
    import pytest
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    raiz = m.raiz
    for ruim in [os.path.join(m.base, 'sub'), r'\servidor\share\x']:
        with pytest.raises(ValueError):
            m.definir_pasta(ruim)
        assert m.raiz == raiz and m.config.get('pasta') in (None, raiz)


def test_pasta_nao_muda_se_mover_falhar(tmp_path, monkeypatch):
    import pytest
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    m.carregar_curso(curso())
    os.makedirs(m.base, exist_ok=True)
    raiz = m.raiz

    def falha(*a):
        raise OSError('disco cheio')
    monkeypatch.setattr(painel_motor.shutil, 'move', falha)
    with pytest.raises(OSError):
        m.definir_pasta(str(tmp_path / 'Nova'))
    assert m.raiz == raiz and m.config.get('pasta') in (None, raiz) and not m.movendo


def test_trocas_de_modo_seguidas_nao_baixam_a_mesma_aula_duas_vezes(tmp_path, monkeypatch):
    ativos, dobrou, trava = set(), [], threading.Lock()
    liberar = threading.Event()

    def baixar(url, saida, modo, p):
        with trava:
            if saida in ativos:
                dobrou.append(saida)
            ativos.add(saida)
        try:
            while not liberar.is_set():
                if painel_motor._PARADO.is_set() and m._local.rodada.parar.is_set():
                    return False, 'pausado'
                time.sleep(0.005)
            grava(saida)
            return True, 'OK'
        finally:
            with trava:
                ativos.discard(saida)

    m = novo_motor(tmp_path, monkeypatch, baixar)
    m.config['modos']['turbo_aulas'] = 3
    m.carregar_curso(curso())
    m.definir_turbo(True)
    m.rodar()
    esperar(lambda: len(ativos) == 3)

    def mexe():
        for i in range(5):
            m.definir_modos(2 + i % 2, 1024)
    ts = [threading.Thread(target=mexe) for _ in range(3)]
    [t.start() for t in ts]; [t.join() for t in ts]
    liberar.set()
    assert esperar(lambda: not m.estado()['rodando'], 15)
    assert dobrou == [] and m.estado()['contagem']['baixada'] == 3


def test_reaproveita_pasta_com_titulo_longo_inteiro(tmp_path, monkeypatch):
    # Antes o título longo não era cortado: a aula já baixada com o nome inteiro não baixa de novo
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    c = curso()
    longo = 'Como precificar ' + 'x' * 70
    c['modules'][0]['lessons'][1]['title'] = longo
    m.carregar_curso(c)
    velha = os.path.join(os.path.dirname(m.aulas[1]['pasta']), '02_' + longo)
    os.makedirs(velha, exist_ok=True); grava(os.path.join(velha, longo + '.mp4'))
    m.carregar_curso(c)
    a = m.aulas[1]
    assert a['status'] == 'baixada' and not os.path.exists(velha)
    assert os.path.isfile(os.path.join(a['pasta'], a['titulo'] + '.mp4'))


YTDLP_FALSO = r'''
import sys
saida, jeito = sys.argv[1], sys.argv[2]
if jeito == 'ok':
    print('[download]  50.0% of 10MiB at 2.00MiB/s', flush=True)
    open(saida, 'wb').write(b'x' * 20000)
    print('[download] 100.0% of 10MiB at 2.00MiB/s', flush=True)
elif jeito == '403':
    print('ERROR: unable to download: HTTP Error 403: Forbidden'); sys.exit(1)
else:
    print('ERROR: falhou em https://cdn/segredo?token=abc'); sys.exit(1)
'''


def ytdlp_falso(tmp_path, monkeypatch, jeito):
    monkeypatch.setattr(painel_motor, 'comando_ytdlp', lambda url, saida, *a: [sys.executable, '-c', YTDLP_FALSO, saida, jeito])
    m = Motor(raiz=str(tmp_path), config_path=str(tmp_path / 'cfg.json'), relogio_segundos=None)
    m._local.rodada = painel_motor._Rodada(None, 1)
    return m


def test_ytdlp_de_verdade_baixa_e_mostra_progresso(tmp_path, monkeypatch):
    m = ytdlp_falso(tmp_path, monkeypatch, 'ok')
    progresso = []
    saida = str(tmp_path / 'Aula.mp4')
    assert m._baixar_ytdlp('https://m3u8', saida, 'leve', lambda pct, vel: progresso.append((pct, vel))) == (True, 'OK')
    assert progresso == [(50.0, 2 * 1024 ** 2), (100.0, 2 * 1024 ** 2)]
    assert not m._processos  # processo saiu da lista que o pausar mata


def test_ytdlp_erros_viram_motivo_sem_link(tmp_path, monkeypatch):
    m = ytdlp_falso(tmp_path, monkeypatch, '403')
    assert m._baixar_ytdlp('u', str(tmp_path / 'A.mp4'), 'turbo', lambda *a: None) == (False, '403 (link recusado)')
    m = ytdlp_falso(tmp_path, monkeypatch, 'erro')
    ok, motivo = m._baixar_ytdlp('u', str(tmp_path / 'A.mp4'), 'turbo', lambda *a: None)
    assert not ok and 'segredo' not in motivo and '<link>' in motivo


def test_ytdlp_nao_comeca_se_ja_pausou(tmp_path, monkeypatch):
    m = ytdlp_falso(tmp_path, monkeypatch, 'ok')
    m._local.rodada.parar.set()
    assert m._baixar_ytdlp('u', str(tmp_path / 'A.mp4'), 'leve', lambda *a: None) == (False, 'pausado')
    assert not (tmp_path / 'A.mp4').exists()


def dois_cursos(tmp_path, monkeypatch):
    m = novo_motor(tmp_path, monkeypatch, lambda *a: (True, 'OK'))
    a, b = curso(), curso()
    a['courseName'], b['courseName'] = 'Curso A', 'Curso B'
    m.carregar_curso(a)
    pasta = m.aulas[0]['pasta']
    os.makedirs(pasta); grava(os.path.join(pasta, m.aulas[0]['titulo'] + '.mp4'))
    m.carregar_curso(b)  # B fica ativo
    return m


def test_vitrine_lista_os_cursos_da_pasta(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    v = m.cursos()
    assert [(c['pasta'], c['feitas'], c['total'], c['ativo']) for c in v] == [('Curso A', 1, 3, False), ('Curso B', 0, 3, True)]
    assert v[0]['modulos'] == [33] and v[0]['nome'] == 'Curso A'
    assert m.estado()['pasta_curso'] == 'Curso B'


def test_ver_curso_nao_pausa_nem_renomeia(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    velha = os.path.join(tmp_path, 'Cursos', 'Curso A', '01_Mod', '02_A1 Disponível até 04022027 às')
    os.makedirs(velha); grava(os.path.join(velha, 'x.mp4'))
    m.rodando = True  # finge que está baixando
    r = m.ver_curso('Curso A')
    assert m.rodando and os.path.isdir(velha)
    assert r['curso'] == 'Curso A' and r['contagem'] == {'baixada': 1, 'falta': 2}
    assert [a['status'] for a in r['aulas']] == ['baixada', 'falta', 'falta']


def test_baixar_outro_curso_troca_o_ativo(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    m.baixar_curso('Curso A')
    assert esperar(lambda: not m.rodando)
    assert m.estado()['pasta_curso'] == 'Curso A' and m.estado()['contagem']['baixada'] == 3
    assert m.config['ultimo_curso'].endswith(os.path.join('Curso A', 'curso.json'))
    assert [c['feitas'] for c in m.cursos()] == [3, 0]


def test_baixar_o_curso_ativo_so_roda(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    aulas = m.aulas
    m.baixar_curso('Curso B')
    assert esperar(lambda: not m.rodando)
    assert m.aulas is aulas and m.estado()['contagem']['baixada'] == 3


def test_pasta_de_curso_invalida_recusada(tmp_path, monkeypatch):
    import pytest
    m = dois_cursos(tmp_path, monkeypatch)
    for ruim in ('..', 'a/b', 'a\b', 'nao-existe', ''):
        with pytest.raises(ValueError):
            m.ver_curso(ruim)
        with pytest.raises(ValueError):
            m.baixar_curso(ruim)


def test_curso_json_quebrado_fica_fora_da_vitrine(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    quebrado = tmp_path / 'Cursos' / 'Quebrado'
    quebrado.mkdir()
    (quebrado / 'curso.json').write_text('{nao e json', encoding='utf-8')
    (tmp_path / 'Cursos' / 'Sem json').mkdir()
    assert [c['pasta'] for c in m.cursos()] == ['Curso A', 'Curso B']


def test_curso_json_com_tipos_estranhos_nao_derruba_a_vitrine(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    estranho = tmp_path / 'Cursos' / 'Estranho'
    estranho.mkdir()
    (estranho / 'curso.json').write_text(json.dumps({'courseName': 2024, 'modules': [
        {'name': ['lista'], 'lessons': [{'title': 'X', 'hash': 'h', 'url': 'u'}]}]}), encoding='utf-8')
    v = m.cursos()
    assert sorted(c['pasta'] for c in v) == ['Curso A', 'Curso B', 'Estranho']
    assert [c['nome'] for c in v if c['pasta'] == 'Estranho'] == ['2024']


def test_pasta_fora_da_raiz_recusada(tmp_path, monkeypatch):
    import pytest
    m = dois_cursos(tmp_path, monkeypatch)
    drive = os.path.splitdrive(str(tmp_path))[0] or 'C:'
    for ruim in (drive, drive + 'Cursos', '.'):
        with pytest.raises(ValueError):
            m.ver_curso(ruim)


def test_trocar_pasta_leva_todos_os_cursos(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)
    nova = tmp_path / 'Nova'
    m.definir_pasta(str(nova))
    assert sorted(c['pasta'] for c in m.cursos()) == ['Curso A', 'Curso B']
    assert (nova / 'Curso A' / 'curso.json').is_file() and not (tmp_path / 'Cursos' / 'Curso A').exists()


def test_trabalhador_antigo_continua_com_a_pasta_e_o_login_do_curso_dele(tmp_path, monkeypatch):
    m = dois_cursos(tmp_path, monkeypatch)  # B ativo, A com 1 aula baixada
    solta, entrou, usados = threading.Event(), threading.Event(), []

    def descricao(session, produto, h):  # a rede demora: o pausar() desiste de esperar (2 s)
        entrou.set(); solta.wait(10)
        return ''
    monkeypatch.setattr(painel_motor, 'descricao_pela_api', descricao)
    monkeypatch.setattr(painel_motor, 'baixar_materiais_da_aula',
                        lambda pasta, lesson, session, base: usados.append((base, session.headers.get('authorization'))))
    m.rodar()
    assert entrou.wait(5)
    base_b, login_b = m.base, m.session.headers['authorization']
    m.data['token'] = token(time.time() + 7200)  # o curso A vai abrir com outro login
    troca = threading.Thread(target=m.baixar_curso, args=('Curso A',))
    troca.start()
    assert esperar(lambda: m.base != base_b, 8)
    solta.set(); troca.join(10)
    assert esperar(lambda: len(usados) >= 2)
    base_a, login_a = m.base, m.session.headers['authorization']
    assert (base_b, login_b) in usados and set(usados) <= {(base_b, login_b), (base_a, login_a)}
    m.pausar()
