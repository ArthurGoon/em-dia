import { codigo, montarFeixe } from './barras.js';

const $ = (seletor) => document.querySelector(seletor);
const parado = matchMedia('(prefers-reduced-motion: reduce)').matches;
const estreito = matchMedia('(max-width: 760px)');
const numero = (n, casas = 2) => n.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
const reais = (n) => `R$ ${numero(n)}`;
const MESES = 'janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro'.split(' ');
const mesLongo = (m) => `${MESES[Number(m.slice(5)) - 1]} de ${m.slice(0, 4)}`;
const mesCurto = (m) => `${MESES[Number(m.slice(5)) - 1].slice(0, 3)}/${m.slice(0, 4)}`;
const ler = (nome) => fetch(`dados/${nome}.json`).then((r) => (r.ok ? r.json() : Promise.reject(new Error(nome))));

function elemento(nome, texto = '', classe = '') {
  const no = document.createElement(nome);
  no.textContent = texto;
  if (classe) no.className = classe;
  return no;
}

/** Botões em que um só fica marcado. Devolve a função que marca. */
function escolher(grupo, itens, aoEscolher) {
  const botoes = itens.map(([valor, rotulo, extra]) => {
    const botao = elemento('button', rotulo);
    botao.type = 'button';
    if (extra) botao.append(elemento('b', extra));
    botao.addEventListener('click', () => marcar(valor, true));
    return [valor, botao];
  });
  grupo.replaceChildren(...botoes.map(([, botao]) => botao));
  function marcar(valor, tocou = false) {
    for (const [v, botao] of botoes) botao.setAttribute('aria-pressed', v === valor);
    aoEscolher(valor, tocou);
  }
  return marcar;
}

function quandoAparecer(no, fazer) {
  if (parado) return;
  const vigia = new IntersectionObserver((entradas) => {
    if (!entradas.some((e) => e.isIntersecting)) return;
    vigia.disconnect();
    fazer();
  }, { threshold: 0.7 });
  vigia.observe(no);
}

/** SQL com as palavras da linguagem em destaque, uma linha por elemento. */
function escreverSql(pre, sql) {
  pre.replaceChildren(...sql.split('\n').map((linha, i) => {
    const no = elemento('span');
    no.style.setProperty('--i', i);
    for (const parte of linha.split(/('[^']*')/)) {
      no.append(parte.startsWith("'") ? elemento('em', parte) : parte);
    }
    no.append('\n');
    return no;
  }));
}

// cada cena guarda o próprio estado e diz ao feixe onde as barras ficam
let feixe = { mudou() {}, remedir() {} };
const estado = [{ caem: 0 }, { caem: 0 }, null, null, null];
const parada = (vaga) => codigo(vaga, estado[0]);

// ---------- 1. a frase que se troca ----------

const NO = new Set('AC AP AM CE DF ES MA PA PR PI RJ RN RS TO'.split(' '));
const NA = new Set(['BA', 'PB']);
const lugar = (uf, nome) => `${NO.has(uf) ? 'no' : NA.has(uf) ? 'na' : 'em'} ${nome}`;
const CLIENTES = [['PF', 'pessoas'], ['PJ', 'empresas'], ['', 'pessoas e empresas']];
const opcao = ([valor, texto]) => new Option(texto, valor);

function carteiraEmTexto(milhoes) {
  if (milhoes >= 1e6) return `R$ ${numero(milhoes / 1e6)} trilhões`;
  if (milhoes >= 1e3) return `R$ ${numero(milhoes / 1e3, 1)} bilhões`;
  return `R$ ${numero(milhoes, 0)} milhões`;
}

function consultaDaFrase({ modalidade, cliente, uf, mes }) {
  const filtros = [`m.ano_mes = '${mes}'`];
  if (modalidade) filtros.push(`k.modalidade = '${modalidade}'`);
  if (cliente) filtros.push(`c.cliente = '${cliente}'`);
  if (uf) filtros.push(`f.uf = '${uf}'`);
  return [
    'SELECT',
    '  100.0 * SUM(f.carteira_inadimplida)',
    '  / SUM(f.carteira_ativa) AS atrasado_em_cada_100',
    'FROM fato_carteira AS f',
    'JOIN dim_mes AS m USING (data_base)',
    ...(modalidade ? ['JOIN dim_credito AS k USING (id_credito)'] : []),
    ...(cliente ? ['JOIN dim_cliente AS c USING (id_cliente)'] : []),
    `WHERE ${filtros.join('\n  AND ')}`,
  ].join('\n');
}

function linhaDigitavel(mes, carteira, taxa) {
  const t = String(taxa ?? 0).padStart(5, '0');
  const c = String(carteira).padStart(10, '0');
  $('.digitavel').textContent = `${t}.${mes.slice(0, 4)}${mes.slice(5)} ${c.slice(0, 5)}.${c.slice(5)}`;
}

function frase(dados) {
  const form = $('#frase');
  const { modalidade, cliente, uf, mes } = form.elements;
  const quais = new Map(dados.modalidades.map(([nome], i) => [nome, i]));
  modalidade.append(...dados.modalidades.map(opcao));
  cliente.append(...CLIENTES.map(opcao));
  uf.append(opcao(['', 'em todo o Brasil']), ...Object.entries(dados.estados).map(([sigla, nome]) => opcao([sigla, lugar(sigla, nome)])));
  mes.append(...[...dados.meses].reverse().map((m) => opcao([m, mesLongo(m)])));
  modalidade.value = 'Financiamentos rurais';

  const ver = $('#ver');
  const consulta = $('#consulta');
  ver.addEventListener('click', () => {
    const abrir = consulta.hidden;
    consulta.hidden = !abrir;
    ver.setAttribute('aria-expanded', abrir);
    ver.textContent = abrir ? 'Fechar a consulta' : 'Ver a consulta';
    feixe.remedir();
    if (abrir) consulta.scrollIntoView({ block: 'end', behavior: parado ? 'auto' : 'smooth' });
  });

  function responder() {
    for (const campo of [modalidade, cliente, uf, mes]) {
      campo.previousElementSibling.textContent = campo.selectedOptions[0].text;
    }
    const chave = `${quais.get(modalidade.value)}|${uf.value}|${cliente.value}`;
    const i = dados.meses.indexOf(mes.value);
    const serie = dados.series[chave];
    const taxa = serie?.[1][i] ?? null;
    const vazia = taxa === null;
    const caem = vazia ? 0 : Math.round(taxa / 100);
    const [ano, m] = mes.value.split('-').map(Number);
    $('#valor').textContent = vazia ? 'sem número' : reais(taxa / 100);
    $('#valor').classList.toggle('vazio', vazia);
    $('#carteira').textContent = vazia ? 'pequena demais' : carteiraEmTexto(serie[0][i]);
    $('#chave').textContent = vazia
      ? `Carteira abaixo de R$ ${dados.minimo_milhoes} milhões: pequena demais para comparar.`
      : '100 barras, uma para cada real. As vermelhas atrasaram.';
    $('#vaga-0').setAttribute('aria-label', vazia ? 'Sem número para esta combinação.' : `Código de barras com 100 barras. ${caem} ${caem === 1 ? 'caiu' : 'caíram'}.`);
    linhaDigitavel(mes.value, vazia ? 0 : serie[0][i], taxa);
    escreverSql($('#consulta pre'), consultaDaFrase({ modalidade: modalidade.value, cliente: cliente.value, uf: uf.value, mes: mes.value }));
    estado[0] = { caem, apagada: vazia };
    feixe.mudou();
    return [ano, m];
  }
  form.addEventListener('change', responder);
  form.addEventListener('submit', (e) => e.preventDefault());
  responder();
}

// ---------- 2. o agente ----------

const LEGENDAS = {
  estado: (v) => ({ taxa: v[1], texto: 'Tocantins é o estado que mais atrasa.' }),
};
const CONFERE = ['Só leitura', 'Só conta agregada', 'Não soma meses', 'O número saiu daqui'];

function agente(perguntas) {
  const cena = $('#agente');
  $('.conferencia').replaceChildren(...CONFERE.map((t, i) => {
    const li = elemento('li', t);
    li.style.setProperty('--i', i);
    return li;
  }));
  let espera;
  function responder(chave, tocou) {
    const p = perguntas.find((x) => x.chave === chave);
    const recusou = p.tipo === 'recusa';
    const taxa = LEGENDAS[chave]?.(p.valores).taxa ?? p.valores.find((v) => typeof v === 'number') ?? 0;
    cena.classList.toggle('recusou', recusou);
    cena.classList.remove('rodando');
    if (tocou) { void cena.offsetWidth; cena.classList.add('rodando'); }
    escreverSql($('.sql pre'), p.sql || 'Nenhuma consulta rodou.');
    $('.carimbo').textContent = recusou ? 'Sem dado' : 'Conferida';
    $('#agente-valor').textContent = recusou ? 'Não sei' : reais(taxa);
    $('#agente-texto').textContent = p.texto.split(/(?<=[.:]) /).slice(0, recusou ? 1 : 1).join(' ').replace(/:$/, '.');
    $('#vaga-1').setAttribute('aria-label', recusou ? 'Barras apagadas, sem resposta.' : `De 100 barras, ${Math.round(taxa)} caíram.`);
    clearTimeout(espera);
    if (tocou && !parado) {
      estado[1] = { caem: 0 };
      feixe.mudou();
    }
    espera = setTimeout(() => {
      estado[1] = { caem: Math.round(taxa), apagada: recusou };
      feixe.mudou();
    }, tocou && !parado ? 1300 : 0);
  }
  const marcar = escolher($('.pedidos'), perguntas.map((p) => [p.chave, p.pergunta]), responder);
  marcar(perguntas.some((p) => p.chave === 'empresas') ? 'empresas' : perguntas[0].chave);
}

// ---------- 3. o campo ----------

const TETO = 9.4;

function campo(serie) {
  const controle = $('#mes');
  const vaga = $('#vaga-2');
  const ultimo = serie.length - 1;
  controle.max = ultimo;
  for (const v of [3, 6, 9]) {
    const linha = elemento('span', `R$ ${v}`, 'regua');
    linha.style.bottom = `${(v / TETO) * 100}%`;
    vaga.append(linha);
  }
  const regra = elemento('span', '', 'regra');
  regra.append(elemento('b', 'regra contábil nova'));
  regra.style.left = `${(serie.findIndex((p) => p.mes === '2025-01') / serie.length) * 100}%`;
  vaga.append(regra);

  function ir(i) {
    const p = serie[i];
    controle.value = i;
    controle.setAttribute('aria-valuetext', `${mesLongo(p.mes)}: rural ${reais(p.rural)}, outras dívidas ${reais(p.resto)}`);
    $('#campo-mes').textContent = mesCurto(p.mes);
    $('#campo-rural').textContent = reais(p.rural);
    $('#campo-resto').textContent = reais(p.resto);
    estado[2] = i;
    feixe.mudou();
  }
  let quadro;
  const parar = () => clearInterval(quadro);
  for (const gesto of ['pointerdown', 'keydown']) controle.addEventListener(gesto, parar);
  controle.addEventListener('input', () => ir(Number(controle.value)));
  ir(ultimo);
  quandoAparecer(vaga, () => {
    let i = 11;
    ir(i);
    quadro = setInterval(() => { i += 1; ir(i); if (i >= ultimo) parar(); }, 75);
  });

  return (m) => {
    const passo = m.w / serie.length;
    return (j) => {
      const par = Math.min(j, serie.length * 2 - 1);
      const i = par >> 1;
      const rural = par % 2 === 1;
      const h = (m.h * serie[i][rural ? 'rural' : 'resto']) / TETO;
      return {
        x: i * passo + (rural ? passo * 0.42 : passo * 0.08), y: m.h - h, w: passo * (rural ? 0.44 : 0.24), h,
        c: rural ? 1 : 0, o: i <= estado[2] ? 1 : 0.1, g: 0, espera: 0,
      };
    };
  };
}

// ---------- 4. a fila dos estados ----------

function fila({ datas, nomes }) {
  const vaga = $('#vaga-3');
  const siglas = Object.keys(nomes).sort();
  const rotulos = new Map(siglas.map((uf) => {
    const no = elemento('span', uf, uf === 'TO' ? 'uf foco' : 'uf');
    vaga.append(no);
    return [uf, no];
  }));
  const valor = elemento('b', '', 'preco');
  vaga.append(valor);
  const maior = Math.max(...Object.values(datas).flat().map(([, t]) => t));
  const lugarDe = (uf) => datas[estado[3]].findIndex(([sigla]) => sigla === uf);
  const taxaDe = (uf) => datas[estado[3]][lugarDe(uf)][1];

  function arrumar() {
    const deitado = estreito.matches;
    for (const [uf, no] of rotulos) {
      const p = `${((lugarDe(uf) + (deitado ? 0 : 0.5)) / 27) * 100}%`;
      no.style.left = deitado ? 0 : p;
      no.style.top = deitado ? p : 0;
    }
    const i = lugarDe('TO');
    valor.textContent = `${i + 1}º${deitado ? '' : ' lugar'}, ${reais(taxaDe('TO'))}`;
    valor.classList.toggle('fim', i > 13);
    if (deitado) {
      valor.style.left = `calc(34px + ${(taxaDe('TO') / maior) * 48}% + 8px)`;
      valor.style.top = `${(i / 27) * 100}%`;
    } else {
      valor.style.left = `${((i + (i > 13 ? 1 : 0)) / 27) * 100}%`;
      valor.style.top = `calc(34px + ${taxaDe('TO') / maior} * (100% - 78px) + 6px)`;
    }
  }
  function mudar(data) {
    estado[3] = data;
    arrumar();
    const [primeiro, taxa] = datas[data][0];
    vaga.setAttribute('aria-label', `${mesLongo(data)}: ${nomes[primeiro]} em primeiro, com ${reais(taxa)} atrasados em cada R$ 100. Tocantins em ${lugarDe('TO') + 1}º, com ${reais(taxaDe('TO'))}.`);
    feixe.mudou();
  }
  estreito.addEventListener('change', arrumar);
  let tocada = false;
  const marcar = escolher($('.datas'), Object.keys(datas).map((d) => [d, mesCurto(d)]), (d, tocou) => { tocada ||= tocou; mudar(d); });
  const ordem = Object.keys(datas);
  marcar(parado ? ordem.at(-1) : ordem[0]);
  quandoAparecer(vaga, () => ordem.slice(1).forEach((d, i) => setTimeout(() => tocada || marcar(d), 900 + i * 1100)));

  return (m) => (j) => {
    const uf = siglas[j % 27];
    const i = lugarDe(uf);
    const parte = taxaDe(uf) / maior;
    const foco = uf === 'TO' ? 1 : 0;
    const comum = { c: foco, o: 1, g: 0, espera: 0 };
    if (estreito.matches) {
      const linha = m.h / 27;
      return { ...comum, x: 34, y: i * linha + 3, w: m.w * 0.48 * parte, h: linha - 6 };
    }
    const passo = m.w / 27;
    return { ...comum, x: i * passo + passo * 0.16, y: 34, w: passo * 0.68, h: (m.h - 78) * parte };
  };
}

// ---------- 5. a prova ----------

const ETAPAS = {
  esquema: 'Só as tabelas',
  glossario: 'Com as definições',
  metricas: 'Com as contas prontas',
  verificacao: 'Com segunda leitura',
};
const TAMANHOS = [['haiku', 'Modelo pequeno'], ['sonnet', 'Modelo médio'], ['opus', 'Modelo grande']];

const recusa = (valor) => valor === 'recusa' || valor === 'recusar';

function dito(valor) {
  if (valor === 'falha' || valor == null) return 'não chegou a uma resposta';
  return [valor].flat().map((v) => {
    if (typeof v !== 'number') return String(v);
    if (Math.abs(v) >= 1e12) return `${numero(v / 1e12)} trilhões`;
    if (Math.abs(v) >= 1e9) return `${numero(v / 1e9)} bilhões`;
    if (Math.abs(v) >= 1e6) return `${numero(v / 1e6)} milhões`;
    return numero(v, Number.isInteger(v) ? 0 : 2);
  }).join(', ');
}

function prova({ modelos, respostas, pares: pareado }) {
  const vaga = $('#vaga-4');
  const ids = TAMANHOS.flatMap(([parte, nome]) => Object.keys(modelos).filter((m) => m.includes(parte)).map((m) => [m, nome]));
  for (const m of Object.keys(modelos)) if (!ids.some(([id]) => id === m)) ids.push([m, m]);
  const atual = { modelo: '', etapa: '', aberta: null };
  const lista = () => respostas[atual.modelo];
  const errou = (r) => r[atual.etapa] && !r[atual.etapa].certo;
  const grade = (largura, n) => {
    const colunas = largura / n >= 22 ? n : Math.max(5, Math.floor(largura / 26 / 5) * 5);
    return [colunas, Math.ceil(n / colunas)];
  };
  let tocada = false;

  function detalhar() {
    const r = atual.aberta;
    const caixa = $('.detalhe');
    [...vaga.children].forEach((no, i) => no.setAttribute('aria-pressed', lista()[i] === r));
    if (!r) return caixa.replaceChildren(elemento('p', 'Cada barra é uma pergunta com resposta conhecida. Toque em uma.'));
    const d = r[atual.etapa];
    return caixa.replaceChildren(
      elemento('p', r.texto, 'pedido'),
      elemento('p', `Certo: ${recusa(r.esperado) ? 'recusar, porque a base não traz esse dado' : dito(r.esperado)}`),
      elemento('p', d.certo ? `Acertou: ${recusa(d.disse) ? 'recusou' : dito(d.disse)}`
        : recusa(d.disse) ? 'Errou: recusou, e a base tinha a resposta'
        : dito(d.disse) === dito(r.esperado) ? 'Errou: fez a conta certa e não avisou o que muda a leitura'
        : `Errou: ${dito(d.disse)}`, d.certo ? '' : 'erro'),
    );
  }
  function etapa(chave, tocou) {
    tocada ||= tocou;
    atual.etapa = chave;
    vaga.replaceChildren(...lista().map((r) => {
      const no = elemento('button');
      no.type = 'button';
      no.setAttribute('aria-label', `${errou(r) ? 'Errou' : 'Acertou'}: ${r.texto}`);
      no.addEventListener('click', () => { tocada = true; atual.aberta = r; detalhar(); });
      return no;
    }));
    const [colunas] = grade(vaga.clientWidth, lista().length);
    vaga.style.setProperty('--colunas', colunas);
    if (!atual.aberta || !errou(atual.aberta)) atual.aberta = lista().find(errou) ?? atual.aberta;
    detalhar();
    estado[4] = chave;
    feixe.mudou();
  }
  // a versão que ficou: com as contas prontas, sem a segunda leitura
  const usada = (id) => modelos[id].metricas ?? Object.values(modelos[id]).at(-1);
  const custo = (id) => usada(id).custo_por_pergunta_usd;
  const base = ids.reduce((a, [id]) => (custo(id) < custo(a) ? id : a), ids[0][0]);
  const vezes = (id) => Math.round(custo(id) / custo(base));

  function modelo(id, tocou) {
    tocada ||= tocou;
    atual.modelo = id;
    atual.aberta = null;
    const existem = Object.keys(ETAPAS).filter((e) => modelos[id][e]);
    const fica = existem.includes('metricas') ? 'metricas' : existem.at(-1);
    $('#t4').textContent = `${usada(id).total} perguntas na prova. ${usada(id).certas} certas.`;
    const marcar = escolher($('.etapas'), existem.map((e) => [e, ETAPAS[e], `${modelos[id][e].certas} de ${modelos[id][e].total}`]), etapa);
    marcar(tocou || parado ? fica : existem[0]);
    if (!tocou) {
      quandoAparecer(vaga, () => existem.slice(1, existem.indexOf(fica) + 1).forEach((e, i) => setTimeout(() => tocada || marcar(e), 1400 + i * 1300)));
    }
  }
  function ressalva() {
    const caro = ids.reduce((a, [id]) => (custo(id) > custo(a) ? id : a), ids[0][0]);
    const nomes = Object.fromEntries(ids);
    const partes = [];
    const [certas, total] = usada(base).recusas_certas ?? [];
    if (total) partes.push(`O ${nomes[base].toLowerCase()} recusou ${certas === total ? `as ${total}` : `${certas} das ${total}`} perguntas sem resposta na base.`);
    if (caro !== base) partes.push(`O ${nomes[caro].toLowerCase()} acertou ${usada(caro).certas} e custa ${vezes(caro)} vezes o preço.`);
    const pares = ids.map(([id]) => pareado?.[id]?.['metricas para verificacao']);
    if (pares.every((p) => p && p.consertou === 0)) partes.push('A segunda leitura encarecia e não consertou nenhuma resposta: ficou desligada.');
    if (ids.every(([id]) => usada(id).certas / usada(id).total > 0.9)) partes.push('A prova ficou fácil para eles, e diferenças assim cabem no acaso.');
    $('#ressalva').textContent = partes.join(' ');
  }
  const marcarModelo = escolher($('.modelos'), ids, modelo);
  if (ids.length < 2) $('.modelos').hidden = true;
  marcarModelo(base);
  ressalva();
  new ResizeObserver(() => {
    const [colunas, linhas] = grade(vaga.clientWidth, lista().length);
    vaga.style.setProperty('--colunas', colunas);
    vaga.style.setProperty('--linhas', linhas);
  }).observe(vaga);

  return (m) => {
    const perguntas = lista();
    const [colunas, linhas] = grade(m.w, perguntas.length);
    const cw = m.w / colunas;
    const ch = m.h / linhas;
    vaga.style.setProperty('--colunas', colunas);
    vaga.style.setProperty('--linhas', linhas);
    return (j) => {
      const i = j % perguntas.length;
      const caiu = errou(perguntas[i]) ? 1 : 0;
      const w = cw * (0.28 + ((i * 7) % 5) * 0.09);
      return {
        x: (i % colunas) * cw + (cw - w) / 2, y: Math.floor(i / colunas) * ch + (caiu ? ch * 0.2 : 0), w, h: ch * 0.76,
        c: caiu, o: 1, g: 1, espera: caiu ? 60 + (i % 7) * 30 : 0,
      };
    };
  };
}

// ---------- montagem ----------

const [perguntas, credito, avaliacao] = await Promise.all(['perguntas', 'credito', 'avaliacao'].map((n) => ler(n).catch(() => null)));
const formas = [parada, (vaga) => codigo(vaga, estado[1]), parada, parada, parada, (vaga) => codigo(vaga)];
function montar(i, dados, fazer) {
  try {
    if (!dados) throw new Error('arquivo de dados não chegou');
    formas[i] = fazer(dados) ?? formas[i];
  } catch (erro) {
    console.error(erro);
    $(`#vaga-${i}`).closest('.via').querySelectorAll('.so-js').forEach((no) => { no.hidden = true; });
    formas[i] = (vaga) => codigo(vaga, { apagada: true });
  }
}
montar(1, perguntas, agente);
montar(2, credito?.rural, campo);
montar(3, credito?.estados, fila);
montar(4, avaliacao, prova);

const barrasPrecisas = Math.max(100, ...Object.values(avaliacao?.respostas ?? {}).map((r) => r.length));
feixe = montarFeixe($('.mundo'), $('.feixe'), formas.map((_, i) => ({ vaga: $(`#vaga-${i}`), forma: (m) => formas[i](m) })), { parado, quantas: barrasPrecisas });

// a primeira tela já vem escrita; o arquivo grande chega depois e liga as lacunas
estado[0] = { caem: 9 };
setTimeout(() => feixe.mudou(), 350);
linhaDigitavel('2026-10', 681826, 875);
ler('frase').then(frase).catch((erro) => {
  console.error(erro);
  $('#ver').hidden = true;
});
