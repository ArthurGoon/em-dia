// Fotografa a primeira tela da página e grava docs/capa.jpg e docs/cartao.jpg.
//   python3 -m http.server 8791 --bind 127.0.0.1   (dentro de docs/)
//   node ferramentas/capa.mjs [endereço]
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';

const ENDERECO = process.argv[2] ?? 'http://127.0.0.1:8791/';
const DOCS = fileURLToPath(new URL('../docs/', import.meta.url));
const ESTILO = `
  html{overflow:hidden}
  .mundo{max-width:none}
  .papel{margin:0 26px}
  .boleto{min-height:100vh;height:100vh;padding:26px 78px 24px;gap:0}
  .campos,.pe,.digitavel,.valores>p,.frase>span,.cobrado>span,.lacuna i::after,.via+.via{display:none!important}
  .oque{font-size:27px}
  .marca{font-size:50px}
  .cabeca{padding-bottom:16px}
  .miolo{grid-template-columns:1fr auto;border:0;flex:none;padding:22px 0 0}
  .campo{border:0;padding:0}
  .frase p{font-size:51px;line-height:1.2;margin:0}
  .valores{display:block}
  .cobrado{justify-content:end;height:100%;padding-left:30px}
  #valor{font-size:124px!important}
  #vaga-0{flex:1 1 0;max-height:none;margin-top:24px;height:auto}
  .assina{font-size:27px;font-weight:700;padding-top:10px}
  .papel{height:100vh;overflow:hidden}
  .pular{display:none}
`;
const preparar = (estilo) => {
  const no = document.createElement('style');
  no.textContent = estilo;
  document.head.append(no);
  document.querySelector('.frase p').innerHTML = 'De cada R$ 100 em <span class="lacuna"><i>crédito rural</i></span> de pessoas, quanto está atrasado?';
  document.querySelector('.oque').textContent = 'Agente de IA que responde sobre crédito e mostra a consulta';
  const nome = document.createElement('p');
  nome.className = 'assina';
  nome.textContent = 'Arthur Gon | github.com/ArthurGoon';
  document.querySelector('.boleto').append(nome);
  dispatchEvent(new Event('resize'));
};
const esperar = (ms) => new Promise((ok) => { setTimeout(ok, ms); });

const perfil = mkdtempSync(`${tmpdir()}/capa-`);
const chrome = spawn('google-chrome', ['--headless=new', '--disable-gpu', '--no-first-run', `--user-data-dir=${perfil}`, '--remote-debugging-port=0', 'about:blank']);
const porta = await new Promise((ok) => {
  let texto = '';
  chrome.stderr.on('data', (d) => {
    texto += d;
    const achou = texto.match(/ws:\/\/[^:]+:(\d+)/);
    if (achou) ok(achou[1]);
  });
});
const alvos = await (await fetch(`http://127.0.0.1:${porta}/json`)).json();
const canal = new WebSocket(alvos.find((a) => a.type === 'page').webSocketDebuggerUrl);
await new Promise((ok) => { canal.onopen = ok; });
const pedidos = new Map();
canal.onmessage = ({ data }) => {
  const m = JSON.parse(data);
  pedidos.get(m.id)?.(m.result);
};
const pedir = (method, params = {}) => new Promise((ok) => {
  const id = pedidos.size + 1;
  pedidos.set(id, ok);
  canal.send(JSON.stringify({ id, method, params }));
});

for (const [nome, width, height] of [['capa', 1280, 640], ['cartao', 1200, 630]]) {
  await pedir('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
  await pedir('Page.navigate', { url: ENDERECO });
  await esperar(2000);
  await pedir('Runtime.evaluate', { expression: `(${preparar})(${JSON.stringify(ESTILO)})` });
  await esperar(1500);
  const { data } = await pedir('Page.captureScreenshot', { format: 'jpeg', quality: 88 });
  writeFileSync(`${DOCS}${nome}.jpg`, Buffer.from(data, 'base64'));
}
canal.close();
chrome.kill();
await new Promise((ok) => { chrome.on('exit', ok); });
rmSync(perfil, { recursive: true, force: true, maxRetries: 5 });
