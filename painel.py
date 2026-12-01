"""Baixai — painel de download no navegador: http://127.0.0.1:8765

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

from hotmark import loga
from painel_motor import AQUI, Motor

PORTA = 8765
LIMITE_CORPO = 20 * 1024 * 1024
ATALHO = 'Baixai.lnk'
ATALHO_ANTIGO = 'Hot Downloader.lnk'  # nome de antes do Baixai

PAGINA = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Baixai</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Cdefs%3E%3ClinearGradient id='c' x1='0' y1='1' x2='0' y2='0'%3E%3Cstop offset='0' stop-color='%23B91C1C'/%3E%3Cstop offset='.45' stop-color='%23F25C05'/%3E%3Cstop offset='1' stop-color='%23FFB020'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='64' height='64' rx='15' fill='%2316110E'/%3E%3Cpath fill='url(%23c)' d='M33 5c2 9 9 14 13 20 4 5 6 10 6 15 0 11-9 19-20 19S12 51 12 40c0-7 3-12 8-17 0 5 2 8 5 10-1-11 3-20 8-28z'/%3E%3Cpath fill='none' stroke='%23FFE9B0' stroke-width='5.5' stroke-linecap='round' stroke-linejoin='round' d='M32 28v19M23.5 39.5 32 48l8.5-8.5'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Onest:wght@400;500;600&family=Unbounded:wght@500;700&display=swap" rel="stylesheet">
<style>
:root{
  --carvao:#16110E; --fuligem:#211915; --frio:#3A2C25; --cinza:#B5A397; --osso:#F7EEE7;
  --rubro:#B91C1C; --laranja:#F25C05; --ambar:#FFB020; --incandescente:#FFE9B0; --falha:#E5487A;
  --linha:#2E231E; --foco:#FFB020;
  --display:"Unbounded","Segoe UI",system-ui,sans-serif;
  --texto:"Onest","Segoe UI",system-ui,sans-serif;
}
@media (prefers-color-scheme:light){
  :root{--carvao:#EFEDEB; --fuligem:#FFFFFF; --frio:#D9D1CB; --cinza:#6B5D54; --osso:#1F1712;
        --linha:#E2DCD7; --incandescente:#FFB020; --foco:#B91C1C}
}
*{box-sizing:border-box}
html{background:var(--carvao)}
body{margin:0;background:var(--carvao);color:var(--osso);font:16px/1.5 var(--texto)}
main{max-width:980px;margin:0 auto;padding:22px 20px 80px}
button,select,input{font:inherit;color:inherit}
:focus-visible{outline:2px solid var(--foco);outline-offset:3px;border-radius:6px}

/* topo */
.topo{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
.marca{display:flex;align-items:center;gap:10px}
.marca svg{width:34px;height:34px;flex:none}
.nome{font:700 17px/1 var(--display);letter-spacing:-.01em}
.login{color:var(--cinza);font-size:14px}
.aviso{margin-top:18px;padding:14px 16px;border-radius:12px;background:color-mix(in srgb,var(--falha) 18%,transparent);border:1px solid var(--falha);font-weight:500}

/* curso + mapa de calor */
.curso{margin-top:34px}
h1{font:700 clamp(24px,4.2vw,40px)/1.1 var(--display);letter-spacing:-.02em;margin:0;max-width:22ch;text-wrap:balance;overflow-wrap:anywhere}
.resumo{margin:12px 0 0;color:var(--cinza);font-size:17px}
.resumo b{font:700 22px/1 var(--display);color:var(--osso)}
.ritmo{display:block;margin-top:6px;font-size:15px;color:var(--cinza)}
.ritmo strong{color:var(--ambar);font-weight:600}
.mapa{margin-top:22px;padding:18px;background:var(--fuligem);border:1px solid var(--linha);border-radius:16px;display:grid;grid-template-columns:minmax(0,1fr);gap:9px;transition:box-shadow .6s}
body.turbo .mapa{box-shadow:0 0 0 1px color-mix(in srgb,var(--laranja) 55%,transparent),0 18px 60px -30px var(--laranja)}
.modulo{display:grid;grid-template-columns:minmax(120px,210px) minmax(0,1fr);gap:14px;align-items:center;cursor:pointer}
.modulo span{font-size:13px;color:var(--cinza);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.modulo:hover span{color:var(--osso)}
.celulas{display:flex;flex-wrap:wrap;gap:4px;min-width:0}
.c{width:15px;height:15px;border-radius:4px;background:var(--frio);transition:background-color .8s,box-shadow .8s}
.c.baixando{background:var(--rubro);box-shadow:0 0 0 2px var(--laranja);animation:brasa 1.4s ease-in-out infinite}
.c.baixada{background:linear-gradient(160deg,#FFE9B0,var(--ambar) 70%);box-shadow:0 0 8px -2px color-mix(in srgb,var(--ambar) 70%,transparent)}
.c.falhou{background:transparent;box-shadow:inset 0 0 0 2px var(--falha)}
@keyframes brasa{50%{background:var(--laranja);box-shadow:0 0 0 2px var(--ambar),0 0 12px var(--laranja)}}
.legenda{display:flex;flex-wrap:wrap;gap:8px 22px;margin:14px 0 0;padding:0;list-style:none;color:var(--cinza);font-size:14px}
.legenda li{display:flex;align-items:center;gap:8px}
.legenda b{color:var(--osso);font-weight:600}

/* controle */
.controle{margin-top:30px;display:flex;flex-wrap:wrap;align-items:center;gap:12px 14px}
.btn{display:inline-flex;align-items:center;gap:9px;min-height:46px;padding:0 20px;border-radius:12px;border:1px solid var(--linha);background:var(--fuligem);font-weight:600;cursor:pointer;transition:transform .15s,background-color .2s}
.btn svg{width:18px;height:18px}
.btn:active{transform:scale(.97)}
.btn:disabled{opacity:.4;cursor:default;transform:none}
.btn.quente{border:0;color:#1A0E07;background:linear-gradient(135deg,var(--ambar),var(--laranja))}
.turbo-box{margin-left:auto;display:flex;align-items:center;gap:14px}
.turbo-txt{text-align:right}
.turbo-txt strong{display:block;font:700 15px/1.2 var(--display)}
.turbo-txt small{color:var(--cinza);font-size:13px}
.chave{position:relative;width:62px;height:34px;flex:none;cursor:pointer}
.chave input{position:absolute;opacity:0;inset:0;margin:0;cursor:pointer}
.chave i{position:absolute;inset:0;border-radius:34px;background:var(--frio);transition:background .3s}
.chave i:before{content:"";position:absolute;width:26px;height:26px;left:4px;top:4px;border-radius:50%;background:var(--osso);transition:transform .3s cubic-bezier(.3,1.4,.5,1)}
.chave input:checked+i{background:linear-gradient(90deg,var(--rubro),var(--laranja),var(--ambar))}
.chave input:checked+i:before{transform:translateX(28px);background:#FFF6E5}
.chave input:focus-visible+i{outline:2px solid var(--foco);outline-offset:3px}
.auto{flex-basis:100%;color:var(--cinza);font-size:14px;display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.auto select{background:var(--fuligem);border:1px solid var(--linha);border-radius:8px;padding:3px 6px}
.auto input{accent-color:var(--laranja);width:16px;height:16px}
.ajustes{flex-basis:100%;border:0;color:var(--cinza);font-size:14px}
.ajustes summary{padding:4px 0;font-weight:500;color:var(--cinza)}
.ajustes summary:hover{color:var(--osso)}
.ajustes .campos{display:flex;flex-wrap:wrap;gap:10px 28px;padding:10px 0 4px}
.ajustes label{display:flex;align-items:center;gap:8px}
.ajustes select{background:var(--fuligem);border:1px solid var(--linha);border-radius:8px;padding:3px 6px}
.pasta{flex-basis:100%;display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px}
.pasta code{font:13px/1.4 var(--texto);color:var(--osso);background:var(--fuligem);border:1px solid var(--linha);border-radius:8px;padding:5px 10px;overflow-wrap:anywhere}
.btn.mini{min-height:34px;padding:0 14px;font-size:14px}
.pasta input{accent-color:var(--laranja);width:16px;height:16px}

/* agora */
.agora{margin-top:30px}
h2{font:600 13px/1 var(--texto);color:var(--cinza);margin:0 0 12px;letter-spacing:.01em}
.item{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 16px;padding:12px 0;border-top:1px solid var(--linha)}
.item .t{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.item .m{color:var(--cinza);font-size:13px}
.item .p{font:700 15px/1.4 var(--display);grid-row:span 2;align-self:center}
.trilho{grid-column:1/-1;height:6px;border-radius:6px;background:var(--frio);overflow:hidden}
.trilho i{display:block;height:100%;border-radius:6px;background:linear-gradient(90deg,var(--rubro),var(--laranja),var(--ambar));transition:width .8s}

/* lista */
.aulas{margin-top:34px}
.filtro{display:flex;align-items:center;gap:8px;color:var(--cinza);font-size:14px;margin-bottom:6px}
.filtro input{accent-color:var(--laranja);width:16px;height:16px}
details{border-top:1px solid var(--linha)}
summary{cursor:pointer;padding:13px 2px;display:flex;gap:10px;align-items:center;font-weight:600;list-style:none}
summary::-webkit-details-marker{display:none}
summary .n{margin-left:auto;color:var(--cinza);font-weight:500;font-size:14px;font-variant-numeric:tabular-nums}
summary svg{width:14px;height:14px;transition:transform .2s;flex:none;color:var(--cinza)}
details[open] summary svg{transform:rotate(90deg)}
.aula{display:grid;grid-template-columns:20px minmax(0,1fr) auto auto;gap:10px;padding:7px 2px 7px 24px;font-size:15px;align-items:center}
.aula svg{width:16px;height:16px}
.aula .info{color:var(--cinza);font-size:13px;text-align:right}
.acoes{display:flex;gap:2px}
.acao{display:grid;place-items:center;width:34px;height:34px;border:0;border-radius:8px;background:transparent;color:var(--cinza);cursor:pointer}
.acao:hover{background:var(--fuligem);color:var(--ambar)}
.acao svg{width:17px;height:17px}
.ok svg{color:var(--ambar)} .erro svg,.erro .info{color:var(--falha)} .vai svg{color:var(--laranja)} .espera svg{color:var(--frio)}
.vazio{color:var(--cinza);padding:28px 0}
.vazio ol{margin:14px 0 0;padding-left:22px;color:var(--osso)}
.vazio li{margin:6px 0}

/* um único momento: a chama acende quando o Turbo liga */
body.acendeu .marca svg{animation:acende .9s cubic-bezier(.3,1.5,.5,1)}
@keyframes acende{35%{transform:scale(1.35) rotate(-6deg);filter:drop-shadow(0 0 12px var(--laranja))}}

@media (max-width:640px){
  .modulo{grid-template-columns:minmax(0,1fr);gap:6px}
  .aula{padding-left:4px}
  .aula .info{max-width:40vw}
  .turbo-box{margin-left:0;width:100%;justify-content:space-between}
  .turbo-txt{text-align:left}
}
@media (prefers-reduced-motion:reduce){
  *,*:before{animation:none!important;transition:none!important}
}
</style>
</head>
<body>
<main>
  <header class="topo">
    <div class="marca">
      <svg viewBox="0 0 64 64" aria-hidden="true"><defs><linearGradient id="calor" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#B91C1C"/><stop offset=".45" stop-color="#F25C05"/><stop offset="1" stop-color="#FFB020"/></linearGradient></defs><rect width="64" height="64" rx="15" fill="#16110E"/><path fill="url(#calor)" d="M33 5c2 9 9 14 13 20 4 5 6 10 6 15 0 11-9 19-20 19S12 51 12 40c0-7 3-12 8-17 0 5 2 8 5 10-1-11 3-20 8-28z"/><path fill="none" stroke="#FFE9B0" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round" d="M32 28v19M23.5 39.5 32 48l8.5-8.5"/></svg>
      <span class="nome">Baixai</span>
    </div>
    <div class="login" id="login"></div>
  </header>
  <div id="aviso"></div>

  <section class="curso">
    <h1 id="curso">Baixai</h1>
    <p class="resumo" id="resumo"></p>
    <div class="mapa" id="mapa" aria-hidden="true" hidden></div>
    <ul class="legenda" id="legenda" hidden>
      <li><i class="c baixada"></i><span><b id="nBaixada">0</b> baixadas</span></li>
      <li><i class="c baixando"></i><span><b id="nBaixando">0</b> baixando</span></li>
      <li><i class="c falhou"></i><span><b id="nFalhou">0</b> falharam</span></li>
      <li><i class="c"></i><span><b id="nFalta">0</b> faltam</span></li>
    </ul>
  </section>

  <section class="controle" id="controle" hidden>
    <button class="btn quente" id="rodar"><svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15a1 1 0 0 0 1.5.86l12.5-7.5a1 1 0 0 0 0-1.72L8.5 3.64A1 1 0 0 0 7 4.5z"/></svg><span>Rodar</span></button>
    <button class="btn" id="pausar"><svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="6" y="4" width="4.5" height="16" rx="1.2"/><rect x="13.5" y="4" width="4.5" height="16" rx="1.2"/></svg>Pausar</button>
    <button class="btn" id="falhas" hidden><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/></svg>Tentar falhas de novo</button>
    <div class="turbo-box">
      <div class="turbo-txt"><strong id="modoTitulo">Turbo</strong><small id="modoSub"></small></div>
      <label class="chave"><input type="checkbox" id="turbo" role="switch" aria-label="Modo Turbo"><i></i></label>
    </div>
    <div class="auto">
      <input type="checkbox" id="autoAtivo"><label for="autoAtivo">Ligar o Turbo sozinho das</label>
      <select id="ini" aria-label="Início do Turbo automático"></select> às
      <select id="fim" aria-label="Fim do Turbo automático"></select>
      <span id="manual"></span>
    </div>
    <details class="ajustes">
      <summary>Ajustes</summary>
      <div class="campos">
        <label>Turbo baixa <select id="turboAulas" aria-label="Aulas ao mesmo tempo no Turbo"></select> aulas ao mesmo tempo</label>
        <label>Modo leve usa até <select id="leveKbps" aria-label="Limite de banda do modo leve">
          <option value="256">256 KB/s</option><option value="512">512 KB/s</option><option value="1024">1 MB/s</option>
          <option value="2048">2 MB/s</option><option value="5120">5 MB/s</option><option value="10240">10 MB/s</option>
        </select></label>
        <div class="pasta">
          <span>Pasta de download</span>
          <code id="pastaAtual"></code>
          <button class="btn mini" id="escolherPasta">Escolher pasta</button>
          <label><input type="checkbox" id="moverPasta" checked> Levar junto o que já baixou</label>
        </div>
      </div>
    </details>
  </section>

  <section class="agora" id="agora" hidden>
    <h2>Baixando agora</h2>
    <div id="agoraLista"></div>
  </section>

  <section class="aulas" id="aulas" hidden>
    <label class="filtro"><input type="checkbox" id="pendentes"> Mostrar só o que falta</label>
    <div id="lista"></div>
  </section>

  <div class="vazio" id="vazio" hidden>
    <p>Nenhum curso por aqui ainda. Para trazer um:</p>
    <ol>
      <li>Abra o curso na Hotmart.</li>
      <li>Na extensão, clique em <b>Escanear grade</b> e depois em <b>Coletar vídeos</b>.</li>
      <li>Clique em <b>Enviar para o painel</b>.</li>
    </ol>
  </div>
</main>
<script>
const $ = id => document.getElementById(id);
const ICONE = {
  baixada:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
  baixando:'<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12.5 2c.6 3.4 3.2 5.2 4.7 7.4 1.4 2 2.1 3.8 2.1 5.7C19.3 19 16 22 12 22s-7.3-3-7.3-6.9c0-2.6 1.2-4.5 3-6.3 0 1.9.8 3 1.9 3.7-.4-4.2 1.1-7.5 2.9-10.5z"/></svg>',
  falhou:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>',
  falta:'<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="12" r="4"/></svg>'
};
const CLASSE = {baixada:'ok', baixando:'vai', falhou:'erro', falta:'espera'};
const SETA = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7"/></svg>';
const abertos = new Set();
let ultimo = null, ocupado = false, turboAntes = null;

for (const s of [$('ini'), $('fim')]) for (let h = 0; h < 24; h++) s.add(new Option(h + 'h', h));
for (let n = 1; n <= 6; n++) $('turboAulas').add(new Option(n, n));
const modos = () => cmd('/modos', {turbo_aulas: +$('turboAulas').value, leve_kbps: +$('leveKbps').value});
$('turboAulas').onchange = modos; $('leveKbps').onchange = modos;
$('escolherPasta').onclick = async () => {
  const b = $('escolherPasta'), antes = b.textContent;
  b.disabled = true; b.textContent = 'Escolha na janela que abriu';
  ocupado = true;
  try {
    const r = await (await fetch('/escolher_pasta', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'})).json();
    if (r.pasta) {
      b.textContent = $('moverPasta').checked ? 'Movendo os arquivos…' : 'Trocando…';
      const t = await fetch('/pasta', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({pasta: r.pasta, mover: $('moverPasta').checked})});
      if (!t.ok) $('aviso').innerHTML = `<div class="aviso">${esc((await t.json()).erro || 'Não deu para trocar a pasta.')}</div>`;
    }
  } finally { b.disabled = false; b.textContent = antes; ocupado = false; atualizar(); }
};
const ABRIR = {
  video:'<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>',
  pasta:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H10l2 2.5h6.5A2.5 2.5 0 0 1 21 10v7.5a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/></svg>'
};
const fmtVel = b => b >= 1048576 ? (b / 1048576).toFixed(1).replace('.', ',') + ' MB/s' : Math.round(b / 1024) + ' KB/s';
const fmtTempo = s => s < 3600 ? Math.max(1, Math.round(s / 60)) + ' min' : Math.floor(s / 3600) + 'h' + String(Math.round(s % 3600 / 60)).padStart(2, '0');
const esc = t => String(t).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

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

// "formacao-donos-de-grafica" (slug da Hotmart) -> "Formacao donos de grafica"
const nomeBonito = n => /\s/.test(n) ? n : n.replace(/[-_]+/g, ' ').replace(/^./, c => c.toUpperCase());

function porModulo(aulas){
  const mods = new Map();
  aulas.forEach((a, i) => { a.i = i; if (!mods.has(a.modulo)) mods.set(a.modulo, []); mods.get(a.modulo).push(a); });
  return mods;
}

function mapa(mods){
  let html = '';
  for (const [nome, aulas] of mods)
    html += `<div class="modulo" data-m="${esc(nome)}"><span>${esc(nome)}</span><div class="celulas">${
      aulas.map(a => `<i class="c ${a.status}" title="${esc(a.titulo)}"></i>`).join('')}</div></div>`;
  $('mapa').innerHTML = html;
  for (const linha of $('mapa').querySelectorAll('.modulo')) linha.onclick = () => {
    abertos.add(linha.dataset.m); lista(ultimo);
    const alvo = [...$('lista').querySelectorAll('details')].find(d => d.dataset.m === linha.dataset.m);
    if (alvo) alvo.scrollIntoView({behavior:'smooth', block:'start'});
  };
}

function lista(e){
  const so = $('pendentes').checked;
  let html = '';
  for (const [nome, aulas] of porModulo(e.aulas)){
    const feitas = aulas.filter(a => a.status === 'baixada').length;
    const vis = so ? aulas.filter(a => a.status !== 'baixada') : aulas;
    if (!vis.length) continue;
    html += `<details data-m="${esc(nome)}" ${abertos.has(nome) ? 'open' : ''}><summary>${SETA}${esc(nome)}<span class="n">${feitas} de ${aulas.length}</span></summary>`;
    for (const a of vis){
      let info = '';
      if (a.status === 'baixando') info = `${a.pct.toFixed(0)}%`;
      else if (a.motivo) info = esc(a.motivo);
      let acoes = '';
      if (a.status === 'baixada') acoes += `<button class="acao" data-i="${a.i}" data-t="video" aria-label="Assistir ${esc(a.titulo)}" title="Assistir">${ABRIR.video}</button>`;
      if (a.status !== 'falta') acoes += `<button class="acao" data-i="${a.i}" data-t="pasta" aria-label="Abrir a pasta de ${esc(a.titulo)}" title="Abrir a pasta">${ABRIR.pasta}</button>`;
      html += `<div class="aula ${CLASSE[a.status]}" title="${{baixada:'Baixada',baixando:'Baixando',falhou:'Falhou',falta:'Falta'}[a.status]}">${ICONE[a.status]}<span>${esc(a.titulo)}</span><span class="info">${info}</span><span class="acoes">${acoes}</span></div>`;
    }
    html += '</details>';
  }
  $('lista').innerHTML = html || '<p class="vazio">Tudo baixado.</p>';
  for (const d of $('lista').querySelectorAll('details'))
    d.ontoggle = () => d.open ? abertos.add(d.dataset.m) : abertos.delete(d.dataset.m);
  for (const b of $('lista').querySelectorAll('.acao'))
    b.onclick = () => fetch('/abrir', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({indice: +b.dataset.i, tipo: b.dataset.t})});
}

function agora(e){
  const vivas = e.aulas.filter(a => a.status === 'baixando');
  $('agora').hidden = !vivas.length;
  $('agoraLista').innerHTML = vivas.map(a => `<div class="item"><span class="t">${esc(a.titulo)}</span><span class="p">${a.pct.toFixed(0)}%</span><span class="m">${esc(a.modulo)}</span><div class="trilho"><i style="width:${a.pct}%"></i></div></div>`).join('');
}

function mostrar(e){
  ultimo = e;
  const tem = !!e.curso, c = e.contagem || {baixada:0, baixando:0, falhou:0, falta:0};
  const total = c.baixada + c.baixando + c.falhou + c.falta;
  for (const id of ['mapa','legenda','controle','aulas']) $(id).hidden = !tem;
  $('vazio').hidden = tem;
  $('curso').textContent = e.curso ? nomeBonito(e.curso) : 'Bora baixar um curso';
  $('login').textContent = e.token_valido_ate ? 'Login válido até ' + e.token_valido_ate : '';
  $('aviso').innerHTML = e.token_vencido ? '<div class="aviso">O login da Hotmart venceu. Abra qualquer aula da Hotmart com a extensão ligada: o login novo chega sozinho e o download continua. O que já baixou continua salvo.</div>' : '';
  let ritmo = '';
  if (e.rodando && e.velocidade) ritmo = `<span class="ritmo">Baixando a <strong>${fmtVel(e.velocidade)}</strong>${e.eta_segundos ? `, termina em cerca de <strong>${fmtTempo(e.eta_segundos)}</strong>` : ''}</span>`;
  $('resumo').innerHTML = tem ? `<b>${c.baixada}</b> de <b>${total}</b> aulas baixadas${ritmo}` : '';
  for (const [id, k] of [['nBaixada','baixada'],['nBaixando','baixando'],['nFalhou','falhou'],['nFalta','falta']]) $(id).textContent = c[k];
  $('rodar').disabled = !tem || e.rodando || e.token_vencido;
  $('rodar').querySelector('span').textContent = e.rodando ? 'Rodando' : (c.baixada ? 'Continuar' : 'Rodar');
  $('pausar').disabled = !e.rodando;
  $('falhas').hidden = !c.falhou;
  const turbo = e.modo === 'turbo';
  document.body.classList.toggle('turbo', turbo);
  if (turboAntes === false && turbo){ document.body.classList.remove('acendeu'); void document.body.offsetWidth; document.body.classList.add('acendeu'); }
  turboAntes = turbo;
  $('modoTitulo').textContent = turbo ? 'Turbo ligado' : 'Turbo desligado';
  const md = e.modos || {turbo_aulas: 3, leve_kbps: 1024};
  $('modoSub').textContent = turbo ? `${md.turbo_aulas} ${md.turbo_aulas > 1 ? 'aulas' : 'aula'} por vez, sem limite de banda`
                                   : `1 aula por vez, até ${fmtVel(md.leve_kbps * 1024).replace(',0', '')}, sem pesar no PC`;
  if (!ocupado){
    $('turbo').checked = turbo;
    const a = e.turbo_auto || {};
    $('autoAtivo').checked = !!a.ativo; $('ini').value = a.inicio ?? 0; $('fim').value = a.fim ?? 7;
    const m = e.modos || {};
    if (document.activeElement !== $('turboAulas')) $('turboAulas').value = m.turbo_aulas ?? 3;
    if (document.activeElement !== $('leveKbps')) $('leveKbps').value = m.leve_kbps ?? 1024;
  }
  if (e.pasta) $('pastaAtual').textContent = e.pasta;
  $('manual').textContent = e.turbo_manual_ate ? (e.turbo_manual_ate === 'sem prazo' ? '(sua escolha manual vale até você mudar)' : `(sua escolha manual vale até ${e.turbo_manual_ate})`) : '';
  if (tem){ const mods = porModulo(e.aulas); mapa(mods); lista(e); agora(e); }
}

async function atualizar(){
  try { mostrar(await (await fetch('/estado')).json()); }
  catch { $('aviso').innerHTML = '<div class="aviso">O painel parou de responder. Abra de novo com: python painel.py</div>'; }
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
            if self.path == '/cursos':
                return self._responder(200, json.dumps(motor.cursos(), ensure_ascii=False).encode('utf-8'))
            self._responder(404)

        def do_POST(self):
            origin = self.headers.get('Origin', '')
            if not self._host_ok() or not (origin in permitidas or origin.startswith('chrome-extension://')):
                return self._responder(403, b'{"erro": "origem recusada"}')
            try:
                tamanho = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                tamanho = -1
            if tamanho < 0:
                return self._responder(400, b'{"erro": "Content-Length invalido"}')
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
                '/modos': lambda: motor.definir_modos(corpo.get('turbo_aulas', 3), corpo.get('leve_kbps', 1024)),
                '/login': lambda: motor.atualizar_login(corpo.get('token', '')),
                '/abrir': lambda: motor.abrir(corpo.get('indice'), corpo.get('tipo', 'pasta')),
                '/pasta': lambda: motor.definir_pasta(corpo.get('pasta', ''), bool(corpo.get('mover', True))),
                '/escolher_pasta': lambda: {'pasta': escolher_pasta(motor.raiz)},
                '/ver_curso': lambda: motor.ver_curso(corpo.get('pasta', '')),
                '/baixar_curso': lambda: motor.baixar_curso(corpo.get('pasta', '')),
            }
            if self.path not in acoes:
                return self._responder(404)
            try:
                resultado = acoes[self.path]()
            except Exception as e:  # responde o erro em vez de derrubar a conexão
                return self._responder(500, json.dumps({'erro': str(e)}, ensure_ascii=False).encode('utf-8'))
            resposta = resultado if isinstance(resultado, dict) else {'ok': resultado is not False}
            self._responder(200, json.dumps(resposta, ensure_ascii=False).encode('utf-8'))

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(('127.0.0.1', porta), Handler)
    srv.daemon_threads = True
    real = srv.server_address[1]
    permitidas.update({f'http://127.0.0.1:{real}', f'http://localhost:{real}'})
    return srv


def escolher_pasta(inicial):
    """Abre a janela de escolher pasta do Windows (num processo à parte) e devolve a escolhida ('' se cancelou)."""
    python = os.path.join(os.path.dirname(sys.executable), 'python.exe')
    codigo = ("import sys, tkinter; from tkinter import filedialog; r = tkinter.Tk(); r.withdraw(); "
              "r.attributes('-topmost', True); "
              "print(filedialog.askdirectory(initialdir=sys.argv[1], title='Pasta de download do Baixai') or '')")
    r = subprocess.run([python if os.path.isfile(python) else sys.executable, '-c', codigo, inicial],
                       capture_output=True, text=True, encoding='utf-8', timeout=900,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    escolhida = r.stdout.strip()
    return os.path.normpath(escolhida) if escolhida else ''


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
    _apagar_atalho_antigo()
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


def _apagar_atalho_antigo():
    antigo = os.path.join(_pasta_inicializar(), ATALHO_ANTIGO)
    if os.path.exists(antigo):
        os.remove(antigo)


def desinstalar():
    _apagar_atalho_antigo()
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
    try:
        srv = criar_servidor(motor)
    except OSError as e:
        loga(AQUI, 'ERROR', f'Painel não abriu a porta {PORTA}: {e}')
        print(f'A porta {PORTA} está ocupada por outro programa. Feche-o e abra o painel de novo.')
        return
    if '--sem-navegador' not in sys.argv:
        print(f'Painel em {url}  (Ctrl+C para fechar)')
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        motor.pausar()


if __name__ == '__main__':
    main()
