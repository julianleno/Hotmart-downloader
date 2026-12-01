"""Motor do painel de download: modos Turbo/Leve, fila de aulas e processos do yt-dlp."""
import base64
import collections
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta

from hotmark import (anexos_pela_api, baixar_materiais_da_aula, curso_pela_api, descricao_pela_api, links_video_novos, loga,
                     pasta_da_aula, salvar_descricao, sanitize_filename, sessao_hotmart)

AQUI = os.path.dirname(os.path.abspath(__file__))

# Valores dos modos. O limite do Leve é o total; o yt-dlp aplica --limit-rate por conexão.
MODOS = {
    'turbo': {'aulas': 3, 'pedacos': 8, 'prioridade_baixa': False},
    'leve': {'aulas': 1, 'pedacos': 2, 'prioridade_baixa': True},
}
MODOS_PADRAO = {'turbo_aulas': 3, 'leve_kbps': 1024}


def _na_janela(hora, inicio, fim):
    if inicio == fim:
        return True  # "das 0h às 0h" = o dia todo
    return inicio <= hora < fim if inicio < fim else (hora >= inicio or hora < fim)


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


def comando_ytdlp(url, saida, modo, leve_kbps=MODOS_PADRAO['leve_kbps']):
    m = MODOS[modo]
    cmd = [sys.executable, '-m', 'yt_dlp', '--newline', '--no-warnings', '--continue',
           '--abort-on-unavailable-fragments', '-N', str(m['pedacos'])]
    if modo == 'leve':
        cmd += ['--limit-rate', f"{max(1, leve_kbps // m['pedacos'])}K"]
    return cmd + ['--add-header', 'Referer:https://play.hotmart.com/',
                  '--add-header', 'Origin:https://play.hotmart.com', '-o', saida, '--', url]


def ler_progresso(linha):
    m = re.match(r'\[download\]\s+([\d.]+)%', linha.strip())
    return float(m.group(1)) if m else None


_UNIDADES = {'B': 1, 'KiB': 1024, 'MiB': 1024 ** 2, 'GiB': 1024 ** 3}


def ler_velocidade(linha):
    """Bytes/s de uma linha de progresso do yt-dlp ('... at 2.50MiB/s ...')."""
    m = re.search(r' at\s+([\d.]+)(B|KiB|MiB|GiB)/s', linha)
    return float(m.group(1)) * _UNIDADES[m.group(2)] if m else None


def estimar_eta(decorrido, feitas, restantes):
    """Segundos até acabar, pelo ritmo desta rodada. Só depois de 2 aulas, para não chutar."""
    return None if feitas < 2 else decorrido / feitas * restantes


def notificar(titulo, texto):
    """Aviso do Windows (toast), sem dependências: usa o WinRT pelo PowerShell."""
    if os.name != 'nt':
        return
    xml = ('<toast><visual><binding template="ToastGeneric"><text>{}</text><text>{}</text>'
           '</binding></visual></toast>').format(
        *(t.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;') for t in (titulo, texto)))
    ps = ("[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]|Out-Null;"
          "[Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom,ContentType=WindowsRuntime]|Out-Null;"
          "$x=New-Object Windows.Data.Xml.Dom.XmlDocument;$x.LoadXml($env:HD_XML);"
          r"$id='{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe';"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show("
          "[Windows.UI.Notifications.ToastNotification]::new($x))")
    try:
        subprocess.Popen(['powershell', '-NoProfile', '-WindowStyle', 'Hidden', '-Command', ps],
                         env=dict(os.environ, HD_XML=xml), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except OSError:
        pass


def _criar_job():
    """Job do Windows que mata o yt-dlp (e o ffmpeg dele) se o painel morrer."""
    if os.name != 'nt':
        return None
    import ctypes
    from ctypes import wintypes

    class Basico(ctypes.Structure):
        _fields_ = [('a', ctypes.c_int64), ('b', ctypes.c_int64), ('LimitFlags', wintypes.DWORD),
                    ('c', ctypes.c_size_t), ('d', ctypes.c_size_t), ('e', wintypes.DWORD),
                    ('f', ctypes.c_size_t), ('g', wintypes.DWORD), ('h', wintypes.DWORD)]

    class Estendido(ctypes.Structure):
        _fields_ = [('Basic', Basico), ('Io', ctypes.c_uint64 * 6), ('i', ctypes.c_size_t),
                    ('j', ctypes.c_size_t), ('k', ctypes.c_size_t), ('l', ctypes.c_size_t)]

    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    job = k32.CreateJobObjectW(None, None)
    info = Estendido()
    info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)):
        return None
    return k32, job


def validade_token(token):
    """Data de validade (campo exp) do JWT, sem verificar assinatura."""
    try:
        meio = token.split('.')[1]
        exp = json.loads(base64.urlsafe_b64decode(meio + '=' * (-len(meio) % 4)))['exp']
        return datetime.fromtimestamp(exp)
    except Exception:
        return None


def _video_pronto(arq):
    return os.path.isfile(arq) and os.path.getsize(arq) > 10240


def aula_baixada(pasta, titulo):
    return _video_pronto(os.path.join(pasta, f'{titulo}.mp4'))


_PARADO = threading.Event()
_PARADO.set()


class _Rodada:
    def __init__(self, fila, ativos, session=None, base=None):
        # login e pasta do curso desta rodada: trocar de curso no meio não mexe no que ainda está baixando
        self.parar, self.fila, self.ativos, self.session, self.base = threading.Event(), fila, ativos, session, base
        self.inicio, self.feitas = time.time(), 0


def _reaproveitar_nome_antigo(pasta, titulo, completo=''):
    """
    A coleta antiga grudava lixo no título ("…Disponível até 04022027 às"). Se a aula de mesmo número
    no módulo já tem um vídeo inteiro com outro nome, renomeia para o nome novo em vez de baixar de novo.
    Vale também para a pasta com o título inteiro (completo), de antes do título longo ser cortado.
    """
    modulo, nome = os.path.split(pasta)
    prefixo = nome.split('_', 1)[0] + '_'
    if not os.path.isdir(modulo):
        return
    for outra in os.listdir(modulo):
        velha = os.path.join(modulo, outra)
        # Só a mesma aula: mesmo número e o nome antigo começa com o nome novo (o lixo vinha no fim)
        resto = outra[len(prefixo + titulo):]
        mesma = 'Dispon' in resto or (completo != titulo and outra == prefixo + completo)
        if outra == nome or not outra.startswith(prefixo + titulo) or not mesma or not os.path.isdir(velha):
            continue
        videos = [f for f in os.listdir(velha) if f.endswith('.mp4') and not f.endswith('.parcial.mp4')
                  and os.path.getsize(os.path.join(velha, f)) > 10240]
        if len(videos) != 1:
            continue
        if not os.path.exists(pasta):
            os.rename(velha, pasta)
            os.rename(os.path.join(pasta, videos[0]), os.path.join(pasta, f'{titulo}.mp4'))
        else:
            os.replace(os.path.join(velha, videos[0]), os.path.join(pasta, f'{titulo}.mp4'))
        return


def _serial(metodo):
    """Uma ação de rodar/pausar por vez: sem isso, dois cliques seguidos criam duas rodadas na mesma aula."""
    @functools.wraps(metodo)
    def envolto(self, *a, **k):
        with self._controle:
            return metodo(self, *a, **k)
    return envolto


def _tem_video(lesson):
    return bool(lesson.get('m3u8Url')) or (bool(lesson.get('hash')) and not lesson.get('noVideo'))


def _aulas_do_curso(data, base):
    """(nome do módulo, pasta, título, lesson) de cada aula, pulando módulos desligados."""
    for mi, mod in enumerate(data.get('modules', []), 1):
        if mod.get('ignored') is True or mod.get('enabled') is False:
            continue
        for li, lesson in enumerate(mod.get('lessons', []), 1):
            pasta, titulo = pasta_da_aula(base, mod, mi, lesson, li)
            yield str(mod.get('name', f'Módulo {mi}')), pasta, titulo, lesson


def _chave(caminho):
    return os.path.normcase(os.path.abspath(caminho))


class Motor:
    """Fila de aulas de um curso, com N trabalhadores conforme o modo (Turbo/Leve)."""

    def __init__(self, raiz=os.path.join(AQUI, 'Cursos'), baixar_video=None,
                 config_path=os.path.join(AQUI, 'painel_config.json'), relogio_segundos=30):
        self.config_path = config_path
        self.baixar_video = baixar_video or self._baixar_ytdlp
        self.config = self._ler_config()
        self.raiz = self.config.get('pasta') or raiz
        self.movendo = False
        self.override = None  # (modo, expira) escolhido no interruptor
        self.data, self.base, self.aulas = None, None, []
        self.rodando, self.modo_em_uso, self.token_vencido = False, None, False
        self.session = None
        self._lock = threading.Lock()
        self._controle = threading.RLock()  # ver _serial
        self._local = threading.local()
        self._rodada = None
        self._trabalhadores = []
        self._processos = set()
        self._retomar_apos_login = False
        self._resumos = {}  # cursos fora do ativo: chave do curso.json -> (nome, aulas)
        self._job = _criar_job()
        if relogio_segundos:
            threading.Thread(target=self._relogio, args=(relogio_segundos,), daemon=True).start()

    # ---------- configuração ----------
    def _ler_config(self):
        try:
            with open(self.config_path, encoding='utf-8') as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            cfg = {}
        cfg.setdefault('auto', {'ativo': True, 'inicio': 0, 'fim': 7})
        cfg['modos'] = {**MODOS_PADRAO, **cfg.get('modos', {})}
        return cfg

    def _salvar_config(self):
        with open(self.config_path, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)

    # ---------- curso ----------
    @_serial
    def carregar_curso(self, data):
        if not data.get('modules') and data.get('productId'):
            # Coleta rápida: a extensão manda só login + produto, e a grade vem da API
            club = data.get('subdomain') or data.get('courseName', '')
            modulos = curso_pela_api(sessao_hotmart(data), str(data['productId']), club)
            if not modulos:
                raise ValueError('Não consegui pegar a grade do curso na Hotmart. Confira se o login está válido '
                                 'e se a internet está funcionando.')
            data = dict(data, modules=modulos)
        estava_rodando = self.rodando
        self.pausar()
        nome = sanitize_filename(data.get('courseName', '') or '')
        if not nome.strip(' .'):  # '..' ou vazio sairia da pasta Cursos
            nome = 'Curso_Hotmart'
        base = os.path.join(self.raiz, nome)
        os.makedirs(base, exist_ok=True)
        caminho = os.path.join(base, 'curso.json')
        with open(caminho, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        self.config['ultimo_curso'] = caminho
        self._salvar_config()
        self._montar(data, base)
        if estava_rodando:
            self.rodar()

    @_serial
    def atualizar_login(self, token):
        """Troca o login do curso por um mais novo (vindo da extensão) e retoma se parou por login vencido."""
        if not self.data or not token:
            return False
        novo, atual = validade_token(token), validade_token(self.data.get('token', ''))
        if novo is None or (atual is not None and novo <= atual):
            return False
        with self._lock:
            self.data['token'] = token
            self.token_vencido = False
            if self.session:
                self.session.headers['authorization'] = f'Bearer {token}'
            retomar, self._retomar_apos_login = self._retomar_apos_login, False
        with open(os.path.join(self.base, 'curso.json'), 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        if retomar:
            self.rodar()
        return True

    @_serial
    def definir_pasta(self, nova, mover=True):
        """Troca a pasta de download. Com mover=True, leva junto o curso já baixado (não baixa de novo)."""
        nova = os.path.normpath(str(nova or ''))
        if not os.path.isabs(nova) or nova.startswith('\\\\'):
            raise ValueError('Escolha uma pasta deste computador, por exemplo D:\\Cursos.')
        antiga = self.base
        if antiga and os.path.normcase(os.path.commonpath([nova, antiga])) == os.path.normcase(antiga):
            raise ValueError('A pasta nova não pode ficar dentro da pasta do curso.')
        estava_rodando = self.rodando
        self.movendo = True
        try:
            self.pausar()
            if any(t.is_alive() for t in self._trabalhadores):
                raise ValueError('Ainda terminando um download. Tente de novo em alguns segundos.')
            os.makedirs(nova, exist_ok=True)
            if mover:  # os outros cursos da vitrine vão junto
                for outro in os.listdir(self.raiz) if os.path.isdir(self.raiz) else []:
                    de, para = os.path.join(self.raiz, outro), os.path.join(nova, outro)
                    if (os.path.isfile(os.path.join(de, 'curso.json')) and not os.path.exists(para)
                            and not (antiga and _chave(de) == _chave(antiga))):
                        shutil.move(de, para)
                self._resumos.clear()
            if self.data:
                base = os.path.join(nova, os.path.basename(antiga))
                if mover and os.path.isdir(antiga) and not os.path.exists(base):
                    shutil.move(antiga, base)  # outro disco: copia tudo e só depois apaga a antiga
                os.makedirs(base, exist_ok=True)
                with open(os.path.join(base, 'curso.json'), 'w', encoding='utf-8') as f:
                    json.dump(self.data, f, ensure_ascii=False, indent=2)
                self.config['ultimo_curso'] = os.path.join(base, 'curso.json')
                self._montar(self.data, base)
            self.raiz = self.config['pasta'] = nova
            self._salvar_config()
        finally:
            self.movendo = False
            if estava_rodando:
                self.rodar()

    @_serial
    def definir_modos(self, turbo_aulas, leve_kbps):
        self.config['modos'] = {'turbo_aulas': min(6, max(1, int(turbo_aulas))),
                                'leve_kbps': min(20000, max(128, int(leve_kbps)))}
        self._salvar_config()
        if self.rodando:  # reinicia para aplicar já; o yt-dlp continua do pedaço onde estava
            self.pausar()
            self.rodar()

    def abrir(self, indice, tipo):
        """Abre a pasta da aula ou o vídeo baixado no programa padrão do Windows."""
        if not isinstance(indice, int) or not 0 <= indice < len(self.aulas):
            return False
        a = self.aulas[indice]
        if tipo == 'video':
            if not aula_baixada(a['pasta'], a['titulo']):
                return False
            alvo = os.path.join(a['pasta'], f"{a['titulo']}.mp4")
        else:
            alvo = a['pasta']
            if not os.path.isdir(alvo):
                return False
        os.startfile(alvo)
        return True

    def carregar_ultimo(self):
        caminho = self.config.get('ultimo_curso')
        if not caminho or not os.path.isfile(caminho):
            return False
        with open(caminho, encoding='utf-8') as f:
            self._montar(json.load(f), os.path.dirname(caminho))
        return True

    def _montar(self, data, base):
        aulas = []
        for modulo, pasta, titulo, lesson in _aulas_do_curso(data, base):
            video = _tem_video(lesson)
            if video and not aula_baixada(pasta, titulo):
                _reaproveitar_nome_antigo(pasta, titulo, sanitize_filename(lesson.get('title', '')))
            pronta = aula_baixada(pasta, titulo) if video else os.path.isdir(pasta)
            aulas.append({'modulo': modulo, 'titulo': titulo, 'pasta': pasta,
                          'lesson': lesson, 'video': video, 'pct': 0.0, 'motivo': '',
                          'status': 'baixada' if pronta else 'falta'})
        with self._lock:
            if self.base:  # o curso que deixa de ser o ativo baixou mais: o resumo antigo dele não vale
                self._resumos.pop(_chave(os.path.join(self.base, 'curso.json')), None)
            self.data, self.base, self.aulas = data, base, aulas
            self.token_vencido = False

    # ---------- vitrine ----------
    def _curso_json(self, pasta):
        pasta = str(pasta or '')
        caminho = os.path.join(self.raiz, pasta, 'curso.json')
        dentro = _chave(os.path.dirname(os.path.dirname(os.path.abspath(caminho)))) == _chave(self.raiz)
        if pasta in ('', '.', '..') or any(c in pasta for c in '/\\:') or not dentro or not os.path.isfile(caminho):
            raise ValueError('Curso não encontrado na pasta de download.')
        return caminho

    def _eh_ativo(self, caminho):
        return bool(self.base) and _chave(caminho) == _chave(os.path.join(self.base, 'curso.json'))

    def _aulas_de(self, caminho):
        """(nome, aulas) de um curso. O ativo vem da memória; os outros, do disco, sem renomear nada."""
        with self._lock:
            if self._eh_ativo(caminho):
                return (self.data.get('courseName') or os.path.basename(self.base),
                        [{'modulo': a['modulo'], 'titulo': a['titulo'], 'status': a['status']} for a in self.aulas])
        chave = _chave(caminho)
        if chave not in self._resumos:
            with open(caminho, encoding='utf-8') as f:
                data = json.load(f)
            base = os.path.dirname(caminho)
            aulas = []
            for modulo, pasta, titulo, lesson in _aulas_do_curso(data, base):
                pronta = aula_baixada(pasta, titulo) if _tem_video(lesson) else os.path.isdir(pasta)
                aulas.append({'modulo': modulo, 'titulo': titulo, 'status': 'baixada' if pronta else 'falta'})
            self._resumos[chave] = (data.get('courseName') or os.path.basename(base), aulas)
        return self._resumos[chave]

    def cursos(self):
        """Todos os cursos da pasta de download (cada um com curso.json), para a vitrine."""
        try:
            pastas = os.listdir(self.raiz)
        except OSError:
            return []
        lista = []
        for pasta in pastas:
            caminho = os.path.join(self.raiz, pasta, 'curso.json')
            if not os.path.isfile(caminho):
                continue
            try:
                nome, aulas = self._aulas_de(caminho)
                por_modulo = {}
                for a in aulas:
                    feitas, total = por_modulo.get(a['modulo'], (0, 0))
                    por_modulo[a['modulo']] = (feitas + (a['status'] == 'baixada'), total + 1)
                lista.append({'pasta': pasta, 'nome': str(nome), 'total': len(aulas), 'ativo': self._eh_ativo(caminho),
                              'feitas': sum(a['status'] == 'baixada' for a in aulas),
                              'modulos': [round(f * 100 / t) for f, t in por_modulo.values()]})
            except Exception as e:  # curso.json quebrado ou estranho fica fora, sem derrubar a vitrine
                loga(self.raiz, 'WARN', f'Curso {pasta} fora da vitrine: {e}')
        return sorted(lista, key=lambda c: c['nome'].lower())

    def ver_curso(self, pasta):
        """Aulas de qualquer curso, só para olhar: não pausa o download nem troca o curso ativo."""
        caminho = self._curso_json(pasta)
        self._resumos.pop(_chave(caminho), None)
        nome, aulas = self._aulas_de(caminho)
        feitas = sum(a['status'] == 'baixada' for a in aulas)
        return {'curso': nome, 'pasta': pasta, 'aulas': aulas,
                'contagem': {'baixada': feitas, 'falta': len(aulas) - feitas}}

    @_serial
    def baixar_curso(self, pasta):
        """Passa a baixar este curso (um por vez: o atual pausa e continua de onde parou depois)."""
        caminho = self._curso_json(pasta)
        if not self._eh_ativo(caminho):
            self.pausar()
            with open(caminho, encoding='utf-8') as f:
                data = json.load(f)
            self.config['ultimo_curso'] = caminho
            self._salvar_config()
            self._montar(data, os.path.dirname(caminho))
        self.rodar()

    # ---------- modo ----------
    def modo(self):
        a = self.config['auto']
        return modo_atual(datetime.now(), a['ativo'], a['inicio'], a['fim'], self.override)

    def definir_turbo(self, ligado):
        a = self.config['auto']
        # Com o automático ligado, a escolha vale até a próxima virada; sem ele, até mudar de novo
        expira = fim_do_periodo(datetime.now(), a['inicio'], a['fim']) if a['ativo'] else datetime.max
        self.override = ('turbo' if ligado else 'leve', expira)
        self._aplicar_modo()

    def definir_auto(self, ativo, inicio, fim):
        self.config['auto'] = {'ativo': bool(ativo), 'inicio': int(inicio) % 24, 'fim': int(fim) % 24}
        self.override = None
        self._salvar_config()
        self._aplicar_modo()

    @_serial
    def _aplicar_modo(self):
        if self.rodando and self.modo() != self.modo_em_uso:
            self.pausar()
            self.rodar()

    def _relogio(self, segundos):
        while True:
            time.sleep(segundos)
            try:
                with self._controle:
                    if self.rodando and self._token_venceu():
                        self.pausar()
                        self._login_vencido()
                    else:
                        self._aplicar_modo()
            except Exception as e:  # o relógio não pode morrer
                loga(self.base or self.raiz, 'ERROR', f'Relógio do painel: {e}')

    def _login_vencido(self):
        if not self.token_vencido:
            self.token_vencido = self._retomar_apos_login = True
            notificar('Login da Hotmart vencido',
                      'Abra qualquer aula da Hotmart com a extensão ligada para o download continuar.')

    def _token_venceu(self):
        validade = validade_token((self.data or {}).get('token', ''))
        return validade is not None and validade <= datetime.now()

    # ---------- rodar / pausar ----------
    @property
    def _parar(self):
        """Sinal de parada da rodada atual (sem rodada: já parado)."""
        return self._rodada.parar if self._rodada else _PARADO

    @_serial
    def rodar(self):
        with self._lock:
            if not self.data or self.rodando or self.movendo:
                return
            if self._token_venceu():
                self._login_vencido()
                return
            fila = collections.deque(i for i, a in enumerate(self.aulas) if a['status'] == 'falta')
            if not fila:
                return
            self.rodando, self.modo_em_uso = True, self.modo()
            self.session = sessao_hotmart(self.data)
            n = self.config['modos']['turbo_aulas'] if self.modo_em_uso == 'turbo' else MODOS['leve']['aulas']
            # Cada rodada tem sinal, fila e contador próprios: trabalhador antigo não mexe na rodada nova
            rodada = self._rodada = _Rodada(fila, n, self.session, self.base)
            self._trabalhadores = [threading.Thread(target=self._trabalhar, args=(rodada,), daemon=True) for _ in range(n)]
        for t in self._trabalhadores:
            t.start()

    @_serial
    def pausar(self):
        with self._lock:
            if self._rodada:
                self._rodada.parar.set()
            processos, trabalhadores = list(self._processos), list(self._trabalhadores)
        for p in processos:  # só os processos que o painel abriu
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        for t in trabalhadores:
            t.join(2)  # quem ainda estiver baixando materiais termina sozinho e não inicia vídeo
        with self._lock:
            self.rodando = False
            for a in self.aulas:
                if a['status'] == 'baixando':
                    a['status'] = 'falta'

    @_serial
    def tentar_falhas(self):
        with self._lock:
            for a in self.aulas:
                if a['status'] == 'falhou':
                    a['status'], a['motivo'] = 'falta', ''
        self.rodar()

    def _trabalhar(self, rodada):
        self._local.rodada = rodada
        try:
            while not rodada.parar.is_set():
                if self._token_venceu():
                    self._login_vencido()
                    rodada.parar.set()
                    break
                with self._lock:
                    if not rodada.fila:
                        break
                    aula = self.aulas[rodada.fila.popleft()]
                    aula['status'], aula['pct'] = 'baixando', 0.0
                self._baixar_aula(aula, rodada)
        finally:
            acabou = False
            with self._lock:
                rodada.ativos -= 1
                if rodada.ativos == 0 and rodada is self._rodada:
                    self.rodando = False
                    for a in self.aulas:
                        if a['status'] == 'baixando':
                            a['status'] = 'falta'
                    acabou = not rodada.parar.is_set()
                    c = collections.Counter(a['status'] for a in self.aulas)
            if acabou:
                texto = f"{c['baixada']} de {len(self.aulas)} aulas baixadas"
                notificar('Download concluído', texto + (f", {c['falhou']} falharam." if c['falhou'] else '.'))

    def _baixar_aula(self, aula, rodada):
        lesson, pasta = aula['lesson'], aula['pasta']
        product = re.search(r'/products/(\d+)/', lesson.get('url', ''))
        try:
            os.makedirs(pasta, exist_ok=True)
            if not lesson.get('description') and lesson.get('hash') and product:
                lesson['description'] = descricao_pela_api(rodada.session, product.group(1), lesson['hash'])
            if lesson.get('description'):
                salvar_descricao(pasta, lesson['description'])
            if lesson.get('hash') and product:
                # link assinado vence: pede na hora e não guarda no curso.json
                anexos = anexos_pela_api(rodada.session, product.group(1), lesson['hash'])
                lesson = {**lesson, 'attachments': anexos or lesson.get('attachments') or []}
            baixar_materiais_da_aula(pasta, lesson, rodada.session, rodada.base)
        except Exception as e:
            loga(rodada.base, 'ERROR', f'Materiais de {aula["titulo"]}: {e}')
        if rodada.parar.is_set():
            return  # pausado: a aula volta para "falta"
        if not aula['video']:
            return self._marcar(aula, 'baixada')
        saida = os.path.join(pasta, f'{aula["titulo"]}.mp4')
        motivo = ''
        for _ in range(2):
            novos = links_video_novos(rodada.session, product.group(1), lesson['hash']) if product and lesson.get('hash') else []
            if rodada.parar.is_set():
                return
            if novos is None and not lesson.get('m3u8Url'):
                motivo = 'não consegui pedir o link do vídeo (internet ou login)'
                continue
            urls = novos or [lesson.get('m3u8Url')]
            if not urls[0]:
                return self._marcar(aula, 'baixada', 'aula sem vídeo')
            # Vídeos extras antes do principal: "Título.mp4" só existe quando a aula inteira terminou
            extras = [os.path.join(pasta, f'{aula["titulo"]} ({i}).mp4') for i in range(2, len(urls) + 1)]
            ok = True
            for url, arq in zip(urls[1:] + urls[:1], extras + [saida]):
                if _video_pronto(arq):
                    continue
                ok, motivo = self.baixar_video(url, arq, self.modo_em_uso,
                                               lambda pct, vel=None: aula.update(pct=pct, vel=vel or 0))
                if rodada.parar.is_set():
                    return
                if not ok:
                    break
            if ok:
                rodada.feitas += 1
                return self._marcar(aula, 'baixada')
        loga(rodada.base, 'ERROR', f'Vídeo falhou ({aula["titulo"]}): {motivo}')
        self._marcar(aula, 'falhou', motivo)

    def _marcar(self, aula, status, motivo=''):
        with self._lock:
            aula['status'], aula['motivo'], aula['vel'] = status, motivo, 0
            if status == 'baixada':
                aula['pct'] = 100.0

    def _baixar_ytdlp(self, url, saida, modo, ao_progresso):
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        if MODOS[modo]['prioridade_baixa']:
            flags |= getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)
        rodada = getattr(self._local, 'rodada', None)
        with self._lock:  # mesmo lock do pausar(): ou vê a parada, ou entra na lista que ele mata
            if rodada is None or rodada.parar.is_set():
                return False, 'pausado'
            p = subprocess.Popen(comando_ytdlp(url, saida, modo, self.config['modos']['leve_kbps']),
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding='utf-8', errors='replace', creationflags=flags)
            self._processos.add(p)
            if self._job:
                from ctypes import wintypes
                k32, job = self._job
                k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(int(p._handle)))
        ultimas = collections.deque(maxlen=8)
        try:
            for linha in p.stdout:
                pct = ler_progresso(linha)
                if pct is not None:
                    ao_progresso(pct, ler_velocidade(linha))
                elif linha.strip():
                    ultimas.append(linha.strip())
            p.wait()
        finally:
            self._processos.discard(p)
        if p.returncode == 0 and aula_baixada(os.path.dirname(saida), os.path.basename(saida)[:-4]):
            return True, 'OK'
        if '403' in '\n'.join(ultimas):
            return False, '403 (link recusado)'
        erro = next((x for x in reversed(ultimas) if 'ERROR' in x), ultimas[-1] if ultimas else 'yt-dlp falhou')
        return False, re.sub(r'https?://\S+', '<link>', erro)[:160]

    # ---------- estado ----------
    def estado(self):
        with self._lock:
            contagem = collections.Counter(a['status'] for a in self.aulas)
            validade = validade_token((self.data or {}).get('token', ''))
            manual = self.override if self.override and datetime.now() < self.override[1] else None
            r = self._rodada
            restantes = contagem.get('falta', 0) + contagem.get('baixando', 0)
            eta = estimar_eta(time.time() - r.inicio, r.feitas, restantes) if self.rodando and r else None
            return {
                'curso': (self.data or {}).get('courseName'),
                'pasta_curso': os.path.basename(self.base) if self.base else None,
                'rodando': self.rodando,
                'modo': self.modo(),
                'turbo_auto': dict(self.config['auto']),
                'turbo_manual_ate': (None if not manual else 'sem prazo' if manual[1] == datetime.max
                                     else manual[1].strftime('%d/%m %H:%M')),
                'token_valido_ate': validade.strftime('%d/%m/%Y %H:%M') if validade else None,
                'token_vencido': self.token_vencido or self._token_venceu(),
                'contagem': {k: contagem.get(k, 0) for k in ('baixada', 'baixando', 'falhou', 'falta')},
                'velocidade': sum(x.get('vel', 0) for x in self.aulas if x['status'] == 'baixando'),
                'eta_segundos': round(eta) if eta is not None else None,
                'modos': dict(self.config['modos']),
                'pasta': self.raiz,
                'movendo': self.movendo,
                'aulas': [{'modulo': x['modulo'], 'titulo': x['titulo'], 'status': x['status'],
                           'pct': round(x['pct'], 1), 'motivo': x['motivo']} for x in self.aulas],
            }
