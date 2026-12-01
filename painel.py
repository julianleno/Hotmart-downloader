"""Painel de download no navegador: http://127.0.0.1:8765

python painel.py               abre o painel (e o navegador)
python painel.py --instalar    liga o painel junto com o Windows, escondido
python painel.py --desinstalar desfaz o --instalar
"""
import json
import os
import subprocess
import sys
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from painel_motor import AQUI, Motor

PORTA = 8765
LIMITE_CORPO = 20 * 1024 * 1024
ATALHO = 'Painel Hotmart Downloader.lnk'

PAGINA = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Painel de download</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--txt:#1d2430;--sub:#5f6b7a;--borda:#e2e6eb;--ok:#1f9d55;--erro:#d64545;--and:#2f6fec;--turbo:#e8590c;--falta:#9aa5b1}
@media (prefers-color-scheme:dark){:root{--bg:#12161c;--card:#1b2129;--txt:#e6eaf0;--sub:#97a3b3;--borda:#2a323d;--ok:#3ccf7a;--erro:#ff6b6b;--and:#6b9bff;--turbo:#ff8a3d;--falta:#5d6875}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:920px;margin:0 auto;padding:20px 16px 60px}
h1{font-size:20px;margin:0 0 2px}
.sub{color:var(--sub);font-size:13px}
.card{background:var(--card);border:1px solid var(--borda);border-radius:12px;padding:16px;margin-top:14px}
.aviso{background:var(--erro);color:#fff;border-radius:10px;padding:12px 14px;margin-top:14px;font-weight:600}
.linha{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
button{font:inherit;font-weight:600;border:0;border-radius:9px;padding:10px 18px;cursor:pointer;background:var(--and);color:#fff}
button.sec{background:transparent;color:var(--txt);border:1px solid var(--borda)}
button:disabled{opacity:.45;cursor:default}
.turbo{display:flex;align-items:center;gap:10px;margin-left:auto;font-weight:600}
.chave{position:relative;width:46px;height:26px;flex:none}
.chave input{opacity:0;width:0;height:0}
.chave span{position:absolute;inset:0;background:var(--falta);border-radius:26px;transition:.2s;cursor:pointer}
.chave span:before{content:"";position:absolute;width:20px;height:20px;left:3px;top:3px;background:#fff;border-radius:50%;transition:.2s}
.chave input:checked+span{background:var(--turbo)}
.chave input:checked+span:before{transform:translateX(20px)}
.chave input:focus-visible+span{outline:2px solid var(--and);outline-offset:2px}
.auto{margin-top:12px;color:var(--sub);font-size:14px}
select{font:inherit;background:var(--card);color:var(--txt);border:1px solid var(--borda);border-radius:6px;padding:2px 4px}
.nums{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.num{text-align:center}
.num b{display:block;font-size:26px;line-height:1.1}
.num.ok b{color:var(--ok)}.num.and b{color:var(--and)}.num.erro b{color:var(--erro)}.num.falta b{color:var(--sub)}
.barra{height:8px;background:var(--borda);border-radius:8px;overflow:hidden;margin-top:12px}
.barra i{display:block;height:100%;background:var(--ok);transition:width .4s}
details{border-top:1px solid var(--borda)}
details:first-of-type{border-top:0}
summary{cursor:pointer;padding:10px 2px;font-weight:600;display:flex;gap:8px;align-items:center}
summary .cont{margin-left:auto;color:var(--sub);font-weight:500;font-size:13px}
.aula{display:grid;grid-template-columns:22px 1fr auto;gap:8px;padding:6px 2px 6px 6px;font-size:14px;align-items:center}
.ic{text-align:center;font-weight:700}
.st-baixada .ic{color:var(--ok)}.st-falhou .ic{color:var(--erro)}.st-baixando .ic{color:var(--and)}.st-falta .ic{color:var(--falta)}
.info{color:var(--sub);font-size:13px;text-align:right}
.st-falhou .info{color:var(--erro)}
.mini{height:5px;width:90px;background:var(--borda);border-radius:5px;overflow:hidden;display:inline-block;vertical-align:middle;margin-left:6px}
.mini i{display:block;height:100%;background:var(--and)}
.vazio{color:var(--sub);text-align:center;padding:30px 10px}
@media (max-width:560px){.nums{grid-template-columns:repeat(2,1fr)}.turbo{margin-left:0}}
</style>
</head>
<body>
<main>
  <h1 id="curso">Painel de download</h1>
  <div class="sub" id="login"></div>
  <div id="aviso"></div>

  <div class="card">
    <div class="linha">
      <button id="rodar">Rodar</button>
      <button id="pausar" class="sec">Pausar</button>
      <button id="falhas" class="sec" hidden>Tentar falhas de novo</button>
      <label class="turbo"><span id="modoTxt">Turbo</span>
        <span class="chave"><input type="checkbox" id="turbo" aria-label="Modo Turbo"><span></span></span>
      </label>
    </div>
    <div class="auto">
      <label><input type="checkbox" id="autoAtivo"> Ligar Turbo sozinho das
      <select id="ini"></select> às <select id="fim"></select></label>
      <span id="manual"></span>
    </div>
  </div>

  <div class="card">
    <div class="nums">
      <div class="num ok"><b id="nBaixada">0</b>baixadas</div>
      <div class="num and"><b id="nBaixando">0</b>baixando</div>
      <div class="num erro"><b id="nFalhou">0</b>falharam</div>
      <div class="num falta"><b id="nFalta">0</b>faltam</div>
    </div>
    <div class="barra"><i id="barra" style="width:0"></i></div>
  </div>

  <div class="card">
    <label class="sub"><input type="checkbox" id="pendentes"> Mostrar só o que falta</label>
    <div id="lista"></div>
  </div>
</main>
<script>
const $ = id => document.getElementById(id);
const ICONE = {baixada:'✓', baixando:'⏳', falhou:'✗', falta:'·'};
const abertos = new Set();
let ultimo = null, ocupado = false;

for (const s of [$('ini'), $('fim')]) for (let h = 0; h < 24; h++) s.add(new Option(h + 'h', h));

function esc(t){ return String(t).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }

async function cmd(caminho, corpo){
  ocupado = true;
  try { await fetch(caminho, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(corpo || {})}); }
  finally { ocupado = false; atualizar(); }
}

$('rodar').onclick = () => cmd('/rodar');
$('pausar').onclick = () => cmd('/pausar');
$('falhas').onclick = () => cmd('/tentar_falhas');
$('turbo').onchange = e => cmd('/turbo', {ligado: e.target.checked});
const auto = () => cmd('/auto', {ativo: $('autoAtivo').checked, inicio: +$('ini').value, fim: +$('fim').value});
$('autoAtivo').onchange = auto; $('ini').onchange = auto; $('fim').onchange = auto;
$('pendentes').onchange = () => ultimo && lista(ultimo);

function lista(e){
  if (!e.curso){ $('lista').innerHTML = '<div class="vazio">Nenhum curso ainda.<br>Na Hotmart, abra a extensão e clique em <b>Enviar para o painel</b>.</div>'; return; }
  const so = $('pendentes').checked, mods = new Map();
  for (const a of e.aulas){ if (!mods.has(a.modulo)) mods.set(a.modulo, []); mods.get(a.modulo).push(a); }
  let html = '';
  for (const [nome, aulas] of mods){
    const feitas = aulas.filter(a => a.status === 'baixada').length;
    const vis = so ? aulas.filter(a => a.status !== 'baixada') : aulas;
    if (!vis.length) continue;
    const ruim = aulas.some(a => a.status === 'falhou'), andando = aulas.some(a => a.status === 'baixando');
    const icone = feitas === aulas.length ? '✓' : ruim ? '✗' : andando ? '⏳' : '·';
    html += `<details data-m="${esc(nome)}" ${abertos.has(nome) ? 'open' : ''}><summary>${icone} ${esc(nome)}<span class="cont">${feitas}/${aulas.length}</span></summary>`;
    for (const a of vis){
      let info = '';
      if (a.status === 'baixando') info = `${a.pct.toFixed(0)}%<span class="mini"><i style="width:${a.pct}%"></i></span>`;
      else if (a.status === 'falhou') info = esc(a.motivo || 'falhou');
      else if (a.motivo) info = esc(a.motivo);
      html += `<div class="aula st-${a.status}"><span class="ic">${ICONE[a.status]}</span><span>${esc(a.titulo)}</span><span class="info">${info}</span></div>`;
    }
    html += '</details>';
  }
  $('lista').innerHTML = html || '<div class="vazio">Tudo baixado. ✓</div>';
  for (const d of $('lista').querySelectorAll('details'))
    d.ontoggle = () => d.open ? abertos.add(d.dataset.m) : abertos.delete(d.dataset.m);
}

function mostrar(e){
  ultimo = e;
  $('curso').textContent = e.curso || 'Painel de download';
  $('login').textContent = e.token_valido_ate ? 'Login válido até ' + e.token_valido_ate : '';
  $('aviso').innerHTML = e.token_vencido ? '<div class="aviso">Login vencido. Colete o curso de novo pela extensão e clique em Enviar para o painel.</div>' : '';
  const c = e.contagem || {baixada:0, baixando:0, falhou:0, falta:0};
  $('nBaixada').textContent = c.baixada; $('nBaixando').textContent = c.baixando;
  $('nFalhou').textContent = c.falhou; $('nFalta').textContent = c.falta;
  const total = c.baixada + c.baixando + c.falhou + c.falta;
  $('barra').style.width = total ? (100 * c.baixada / total) + '%' : '0';
  $('rodar').disabled = !e.curso || e.rodando || e.token_vencido;
  $('rodar').textContent = e.rodando ? 'Rodando…' : (c.baixada ? 'Continuar' : 'Rodar');
  $('pausar').disabled = !e.rodando;
  $('falhas').hidden = !c.falhou;
  if (!ocupado){
    $('turbo').checked = e.modo === 'turbo';
    const a = e.turbo_auto || {};
    $('autoAtivo').checked = !!a.ativo; $('ini').value = a.inicio ?? 0; $('fim').value = a.fim ?? 7;
  }
  $('modoTxt').textContent = e.modo === 'turbo' ? 'Turbo ligado' : 'Turbo desligado (modo leve)';
  $('manual').textContent = e.turbo_manual_ate ? ` · escolha manual até ${e.turbo_manual_ate}` : '';
  lista(e);
}

async function atualizar(){
  try { mostrar(await (await fetch('/estado')).json()); }
  catch { $('aviso').innerHTML = '<div class="aviso">O painel parou. Abra de novo com: python painel.py</div>'; }
}
atualizar(); setInterval(atualizar, 2000);
</script>
</body>
</html>
"""


def criar_servidor(motor, porta=PORTA):
    permitidas = set()

    class Handler(BaseHTTPRequestHandler):
        def _responder(self, status, corpo=b'', tipo='application/json'):
            self.send_response(status)
            self.send_header('Content-Type', f'{tipo}; charset=utf-8')
            origin = self.headers.get('Origin', '')
            if origin.startswith('chrome-extension://'):
                self.send_header('Access-Control-Allow-Origin', origin)
            self.end_headers()
            self.wfile.write(corpo)

        def _host_ok(self):
            # Bloqueia DNS rebinding: só aceita quem chamou pelo endereço local
            return self.headers.get('Host', '').split(':')[0] in ('127.0.0.1', 'localhost')

        def do_OPTIONS(self):
            if not self.headers.get('Origin', '').startswith('chrome-extension://'):
                return self._responder(403)
            self.send_response(204)
            self.send_header('Access-Control-Allow-Origin', self.headers['Origin'])
            self.send_header('Access-Control-Allow-Methods', 'GET, POST')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            self.end_headers()

        def do_GET(self):
            if not self._host_ok():
                return self._responder(403)
            if self.path == '/':
                return self._responder(200, PAGINA.encode('utf-8'), 'text/html')
            if self.path == '/estado':
                return self._responder(200, json.dumps(motor.estado(), ensure_ascii=False).encode('utf-8'))
            self._responder(404)

        def do_POST(self):
            origin = self.headers.get('Origin', '')
            if not self._host_ok() or not (origin in permitidas or origin.startswith('chrome-extension://')):
                return self._responder(403, b'{"erro": "origem recusada"}')
            tamanho = int(self.headers.get('Content-Length') or 0)
            if tamanho > LIMITE_CORPO:
                return self._responder(413)
            try:
                corpo = json.loads(self.rfile.read(tamanho) or b'{}')
            except ValueError:
                return self._responder(400, b'{"erro": "JSON invalido"}')
            acoes = {
                '/curso': lambda: motor.carregar_curso(corpo),
                '/rodar': motor.rodar,
                '/pausar': motor.pausar,
                '/tentar_falhas': motor.tentar_falhas,
                '/turbo': lambda: motor.definir_turbo(bool(corpo.get('ligado'))),
                '/auto': lambda: motor.definir_auto(corpo.get('ativo', True), corpo.get('inicio', 0), corpo.get('fim', 7)),
            }
            if self.path not in acoes:
                return self._responder(404)
            acoes[self.path]()
            self._responder(200, b'{"ok": true}')

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(('127.0.0.1', porta), Handler)
    srv.daemon_threads = True
    real = srv.server_address[1]
    permitidas.update({f'http://127.0.0.1:{real}', f'http://localhost:{real}'})
    return srv


def _painel_ja_aberto():
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{PORTA}/estado', timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def _pasta_inicializar():
    return os.path.join(os.environ['APPDATA'], 'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Startup')


def instalar():
    pythonw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    atalho = os.path.join(_pasta_inicializar(), ATALHO)
    script = os.path.join(AQUI, 'painel.py')
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:ATALHO);"
          "$s.TargetPath=$env:ALVO;$s.Arguments=$env:ARGS;$s.WorkingDirectory=$env:PASTA;$s.Save()")
    env = dict(os.environ, ATALHO=atalho, ALVO=pythonw, ARGS=f'"{script}" --sem-navegador', PASTA=AQUI)
    subprocess.run(['powershell', '-NoProfile', '-Command', ps], env=env, check=True)
    if not _painel_ja_aberto():
        subprocess.Popen([pythonw, script, '--sem-navegador'], cwd=AQUI,
                         creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))
    print(f'Pronto: o painel liga junto com o Windows e já está rodando em http://127.0.0.1:{PORTA}')


def desinstalar():
    atalho = os.path.join(_pasta_inicializar(), ATALHO)
    if os.path.exists(atalho):
        os.remove(atalho)
    print('O painel não liga mais junto com o Windows.')


def main():
    if '--instalar' in sys.argv:
        return instalar()
    if '--desinstalar' in sys.argv:
        return desinstalar()
    url = f'http://127.0.0.1:{PORTA}/'
    if _painel_ja_aberto():
        if '--sem-navegador' not in sys.argv:
            webbrowser.open(url)
        return
    motor = Motor()
    motor.carregar_ultimo()
    srv = criar_servidor(motor)
    if '--sem-navegador' not in sys.argv:
        print(f'Painel em {url}  (Ctrl+C para fechar)')
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        motor.pausar()


if __name__ == '__main__':
    main()
