"""Motor do painel de download: modos Turbo/Leve, fila de aulas e processos do yt-dlp."""
import base64
import collections
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta

from hotmark import (baixar_materiais_da_aula, links_video_novos, loga, pasta_da_aula,
                     salvar_descricao, sanitize_filename, sessao_hotmart)

AQUI = os.path.dirname(os.path.abspath(__file__))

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


_PARADO = threading.Event()
_PARADO.set()


class _Rodada:
    def __init__(self, fila, ativos):
        self.parar, self.fila, self.ativos = threading.Event(), fila, ativos


def _tem_video(lesson):
    return bool(lesson.get('m3u8Url')) or (bool(lesson.get('hash')) and not lesson.get('noVideo'))


class Motor:
    """Fila de aulas de um curso, com N trabalhadores conforme o modo (Turbo/Leve)."""

    def __init__(self, raiz=os.path.join(AQUI, 'Cursos'), baixar_video=None,
                 config_path=os.path.join(AQUI, 'painel_config.json'), relogio_segundos=30):
        self.raiz = raiz
        self.config_path = config_path
        self.baixar_video = baixar_video or self._baixar_ytdlp
        self.config = self._ler_config()
        self.override = None  # (modo, expira) escolhido no interruptor
        self.data, self.base, self.aulas = None, None, []
        self.rodando, self.modo_em_uso, self.token_vencido = False, None, False
        self.session = None
        self._lock = threading.Lock()
        self._local = threading.local()
        self._rodada = None
        self._trabalhadores = []
        self._processos = set()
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
        return cfg

    def _salvar_config(self):
        with open(self.config_path, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)

    # ---------- curso ----------
    def carregar_curso(self, data):
        estava_rodando = self.rodando
        self.pausar()
        base = os.path.join(self.raiz, sanitize_filename(data.get('courseName', 'Curso_Hotmart')))
        os.makedirs(base, exist_ok=True)
        caminho = os.path.join(base, 'curso.json')
        with open(caminho, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        self.config['ultimo_curso'] = caminho
        self._salvar_config()
        self._montar(data, base)
        if estava_rodando:
            self.rodar()

    def carregar_ultimo(self):
        caminho = self.config.get('ultimo_curso')
        if not caminho or not os.path.isfile(caminho):
            return False
        with open(caminho, encoding='utf-8') as f:
            self._montar(json.load(f), os.path.dirname(caminho))
        return True

    def _montar(self, data, base):
        aulas = []
        for mi, mod in enumerate(data.get('modules', []), 1):
            if mod.get('ignored') is True or mod.get('enabled') is False:
                continue
            for li, lesson in enumerate(mod.get('lessons', []), 1):
                pasta, titulo = pasta_da_aula(base, mod, mi, lesson, li)
                video = _tem_video(lesson)
                pronta = aula_baixada(pasta, titulo) if video else os.path.isdir(pasta)
                aulas.append({'modulo': mod.get('name', f'Módulo {mi}'), 'titulo': titulo, 'pasta': pasta,
                              'lesson': lesson, 'video': video, 'pct': 0.0, 'motivo': '',
                              'status': 'baixada' if pronta else 'falta'})
        with self._lock:
            self.data, self.base, self.aulas = data, base, aulas
            self.token_vencido = False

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

    def _aplicar_modo(self):
        if self.rodando and self.modo() != self.modo_em_uso:
            self.pausar()
            self.rodar()

    def _relogio(self, segundos):
        while True:
            time.sleep(segundos)
            try:
                if self.rodando and self._token_venceu():
                    self.pausar()
                    self.token_vencido = True
                else:
                    self._aplicar_modo()
            except Exception as e:  # o relógio não pode morrer
                loga(self.base or self.raiz, 'ERROR', f'Relógio do painel: {e}')

    def _token_venceu(self):
        validade = validade_token((self.data or {}).get('token', ''))
        return validade is not None and validade <= datetime.now()

    # ---------- rodar / pausar ----------
    @property
    def _parar(self):
        """Sinal de parada da rodada atual (sem rodada: já parado)."""
        return self._rodada.parar if self._rodada else _PARADO

    def rodar(self):
        with self._lock:
            if not self.data or self.rodando:
                return
            if self._token_venceu():
                self.token_vencido = True
                return
            fila = collections.deque(i for i, a in enumerate(self.aulas) if a['status'] == 'falta')
            if not fila:
                return
            self.rodando, self.modo_em_uso = True, self.modo()
            self.session = sessao_hotmart(self.data)
            n = MODOS[self.modo_em_uso]['aulas']
            # Cada rodada tem sinal, fila e contador próprios: trabalhador antigo não mexe na rodada nova
            rodada = self._rodada = _Rodada(fila, n)
            self._trabalhadores = [threading.Thread(target=self._trabalhar, args=(rodada,), daemon=True) for _ in range(n)]
        for t in self._trabalhadores:
            t.start()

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
                    self.token_vencido = True
                    rodada.parar.set()
                    break
                with self._lock:
                    if not rodada.fila:
                        break
                    aula = self.aulas[rodada.fila.popleft()]
                    aula['status'], aula['pct'] = 'baixando', 0.0
                self._baixar_aula(aula, rodada)
        finally:
            with self._lock:
                rodada.ativos -= 1
                if rodada.ativos == 0 and rodada is self._rodada:
                    self.rodando = False
                    for a in self.aulas:
                        if a['status'] == 'baixando':
                            a['status'] = 'falta'

    def _baixar_aula(self, aula, rodada):
        lesson, pasta = aula['lesson'], aula['pasta']
        try:
            os.makedirs(pasta, exist_ok=True)
            if lesson.get('description'):
                salvar_descricao(pasta, lesson['description'])
            baixar_materiais_da_aula(pasta, lesson, self.session, self.base)
        except Exception as e:
            loga(self.base, 'ERROR', f'Materiais de {aula["titulo"]}: {e}')
        if rodada.parar.is_set():
            return  # pausado: a aula volta para "falta"
        if not aula['video']:
            return self._marcar(aula, 'baixada')
        product = re.search(r'/products/(\d+)/', lesson.get('url', ''))
        saida = os.path.join(pasta, f'{aula["titulo"]}.mp4')
        motivo = ''
        for _ in range(2):
            novos = links_video_novos(self.session, product.group(1), lesson['hash']) if product and lesson.get('hash') else []
            if rodada.parar.is_set():
                return
            if novos is None and not lesson.get('m3u8Url'):
                motivo = 'não consegui pedir o link do vídeo (internet ou login)'
                continue
            url = novos[0] if novos else lesson.get('m3u8Url')
            if not url:
                return self._marcar(aula, 'baixada', 'aula sem vídeo')
            ok, motivo = self.baixar_video(url, saida, self.modo_em_uso, lambda pct: aula.update(pct=pct))
            if rodada.parar.is_set():
                return
            if ok:
                return self._marcar(aula, 'baixada')
        loga(self.base, 'ERROR', f'Vídeo falhou ({aula["titulo"]}): {motivo}')
        self._marcar(aula, 'falhou', motivo)

    def _marcar(self, aula, status, motivo=''):
        with self._lock:
            aula['status'], aula['motivo'] = status, motivo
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
            p = subprocess.Popen(comando_ytdlp(url, saida, modo), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding='utf-8', errors='replace', creationflags=flags)
            self._processos.add(p)
        ultimas = collections.deque(maxlen=8)
        try:
            for linha in p.stdout:
                pct = ler_progresso(linha)
                if pct is not None:
                    ao_progresso(pct)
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
            return {
                'curso': (self.data or {}).get('courseName'),
                'rodando': self.rodando,
                'modo': self.modo(),
                'turbo_auto': dict(self.config['auto']),
                'turbo_manual_ate': (None if not manual else 'sem prazo' if manual[1] == datetime.max
                                     else manual[1].strftime('%d/%m %H:%M')),
                'token_valido_ate': validade.strftime('%d/%m/%Y %H:%M') if validade else None,
                'token_vencido': self.token_vencido or self._token_venceu(),
                'contagem': {k: contagem.get(k, 0) for k in ('baixada', 'baixando', 'falhou', 'falta')},
                'aulas': [{'modulo': x['modulo'], 'titulo': x['titulo'], 'status': x['status'],
                           'pct': round(x['pct'], 1), 'motivo': x['motivo']} for x in self.aulas],
            }
