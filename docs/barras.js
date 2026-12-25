// As mesmas barras atravessam a página inteira: elas pousam na vaga de cada cena e voam para a
// próxima quando a folha passa. Cada cena só diz onde cada barra deve estar.
const TINTA = [20, 18, 16];
const PAPEL = [250, 249, 244];
const VERMELHO = [211, 18, 31];
const BRASA = [255, 62, 58];
const PARTES = ['x', 'y', 'w', 'h', 'c', 'o', 'g'];
const LARGURAS = [5, 3, 8, 3, 5, 10, 3, 6, 4, 8];

const prender = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const suave = (t) => t * t * (3 - 2 * t);
const mistura = (a, b, t) => a + (b - a) * t;

/** Código de barras: 100 barras na largura da vaga; `caem` delas passam da linha do vencimento. */
export function codigo(vaga, { caem = 0, apagada = false, altura = 0.8, queda = 0.17 } = {}) {
  const larguras = Array.from({ length: 100 }, (_, i) => LARGURAS[(i * 7 + (i >> 2)) % 10]);
  const soma = larguras.reduce((a, b) => a + b);
  const escala = (vaga.w * 0.52) / soma;
  const vao = (vaga.w - soma * escala) / 99;
  const ponto = 1 / Math.min(2, devicePixelRatio || 1);
  const naGrade = (v) => Math.round(v / ponto) * ponto;
  let x = 0;
  const barras = larguras.map((l, i) => {
    const w = Math.max(ponto, naGrade(l * escala));
    const caiu = !apagada && 99 - i < caem;
    const barra = {
      x: naGrade(x), y: caiu ? vaga.h * queda : 0, w, h: vaga.h * altura,
      c: caiu ? 1 : 0, o: apagada ? 0.1 : 1, g: 0, espera: caiu ? Math.min(99 - i, 20) * 28 : 0,
    };
    x += l * escala + vao;
    return barra;
  });
  return (j) => barras[j % 100];
}

export function montarFeixe(mundo, area, cenas, { parado = false, quantas = 100 } = {}) {
  // com movimento reduzido nada voa: cada vaga fica com as próprias barras
  const grupos = parado ? cenas.length : 1;
  const nos = Array.from({ length: quantas * grupos }, () => area.appendChild(document.createElement('i')));
  const vivas = [];
  let medidas = [];
  let limiares = [];
  let formas = [];
  let relogio = [];
  let quadro = 0;
  let antes = 0;

  function medir() {
    const origem = mundo.getBoundingClientRect();
    medidas = cenas.map(({ vaga }) => {
      const r = vaga.getBoundingClientRect();
      return { x: r.left - origem.left, y: r.top - origem.top, w: r.width, h: r.height };
    });
    // o voo começa quando a folha seguinte já tomou boa parte da tela e a vaga dela está perto
    const fim = document.documentElement.scrollHeight - innerHeight;
    const tela = innerHeight;
    limiares = cenas.slice(1).map(({ vaga }, i) => {
      const topo = vaga.closest('section').getBoundingClientRect().top - origem.top;
      const m = medidas[i + 1];
      return Math.min(Math.max(8, fim - 8), Math.max(4, topo - tela * 0.42, m.y + m.h * 0.3 - tela));
    });
  }
  const formar = () => { formas = cenas.map((cena, i) => cena.forma(medidas[i])); };

  const cenaAtual = () => limiares.filter((y) => scrollY > y).length;

  /** Onde a barra j deve estar. `p` é a cena em que ela está; 1,4 é no meio do voo da 1 para a 2. */
  function alvo(j, p) {
    const i = Math.min(Math.floor(p), cenas.length - 1);
    const t = suave(p - i);
    const a = medidas[i];
    const de = formas[i](j);
    const saida = { ...de, x: a.x + de.x, y: a.y + de.y, giro: 0, voo: t };
    if (!t) return saida;
    const b = medidas[i + 1];
    const para = formas[i + 1](j);
    saida.x = mistura(saida.x, b.x + para.x, t);
    saida.y = mistura(saida.y, b.y + para.y, t);
    for (const k of ['w', 'h', 'c', 'o', 'g']) saida[k] = mistura(de[k], para[k], t);
    saida.giro = Math.sin(Math.PI * t) * (j % 2 ? 1 : -1) * (20 + ((j * 53) % 50));
    saida.espera = 0;
    return saida;
  }

  function pintar(no, v) {
    const claro = prender(v.g);
    const cor = TINTA.map((t, k) => Math.round(mistura(
      mistura(t, PAPEL[k], claro), mistura(VERMELHO[k], BRASA[k], claro), prender(v.c))));
    const w = Math.max(0, v.w);
    const h = Math.max(0, v.h);
    const giro = v.giro ? ` rotate(${v.giro.toFixed(2)}deg)` : '';
    no.style.background = `rgb(${cor})`;
    no.style.opacity = prender(v.o).toFixed(3);
    no.style.zIndex = v.c > 0.5 ? 1 : 0;
    no.style.transform = `translate(${(v.x + w / 2).toFixed(2)}px,${(v.y + h / 2).toFixed(2)}px)${giro} scale(${w.toFixed(2)},${h.toFixed(2)})`;
  }

  function assentar() {
    if (parado) {
      nos.forEach((no, n) => {
        const i = Math.floor(n / quantas);
        const f = formas[i](n % quantas);
        pintar(no, { ...f, x: medidas[i].x + f.x, y: medidas[i].y + f.y });
      });
      return;
    }
    for (let j = 0; j < quantas; j += 1) {
      const p = cenaAtual();
      const a = alvo(j, p);
      vivas[j] = { ...a, p, v: Object.fromEntries(PARTES.map((k) => [k, 0])) };
      pintar(nos[j], a);
    }
  }

  function andar(agora) {
    const dt = Math.min(0.034, Math.max(0.001, (agora - antes) / 1000));
    antes = agora;
    const cena = cenaAtual();
    let mexeu = false;
    for (let j = 0; j < quantas; j += 1) {
      const v = vivas[j];
      if (v.p !== cena) {
        const longe = cena - v.p;
        const passo = (dt * Math.max(1, Math.abs(longe))) / (0.5 + ((j * 37) % 100) / 180);
        v.p = Math.abs(longe) <= passo ? cena : v.p + Math.sign(longe) * passo;
        mexeu = true;
      }
      const a = alvo(j, v.p);
      const voando = a.voo > 0 && a.voo < 1;
      if (a.espera && relogio[j] === undefined) relogio[j] = agora + a.espera;
      if (relogio[j] > agora && !voando) { mexeu = true; continue; }
      const forca = voando ? 420 : 150;
      const freio = voando ? 38 : 15;
      let solta = false;
      for (const k of PARTES) {
        const seco = k === 'c' || k === 'o' || k === 'g';
        const falta = a[k] - v[k];
        const minimo = seco ? 0.004 : 0.05;
        if (Math.abs(falta) < minimo && Math.abs(v.v[k]) < minimo * 20) { v[k] = a[k]; v.v[k] = 0; continue; }
        v.v[k] += (falta * forca - v.v[k] * (seco ? 26 : freio)) * dt;
        v[k] += v.v[k] * dt;
        solta = true;
      }
      v.giro = Math.abs(a.giro - v.giro) < 0.1 ? a.giro : mistura(v.giro, a.giro, Math.min(1, dt * 14));
      if (solta || v.giro !== a.giro) mexeu = true;
      pintar(nos[j], v);
    }
    quadro = mexeu ? requestAnimationFrame(andar) : 0;
  }
  function acordar() {
    if (parado || quadro) return;
    antes = performance.now();
    quadro = requestAnimationFrame(andar);
  }

  /** O desenho mudou por escolha da pessoa: as barras vão até o novo lugar. */
  function mudou() {
    formar();
    relogio = [];
    if (parado) assentar();
    else acordar();
  }
  /** O papel mudou de tamanho: as barras acompanham sem balançar. */
  function remedir() {
    const eram = JSON.stringify(medidas);
    medir();
    if (eram === JSON.stringify(medidas)) return;
    formar();
    assentar();
    acordar();
  }

  medir();
  formar();
  assentar();
  addEventListener('scroll', acordar, { passive: true });
  addEventListener('resize', remedir);
  new ResizeObserver(remedir).observe(mundo);
  document.fonts?.ready.then(remedir);
  return { mudou, remedir };
}
