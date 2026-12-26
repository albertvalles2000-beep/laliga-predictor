<script>
(() => {
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  // Un solo formato de cifras en toda la página: coma decimal y «37 %» con espacio.
  const pct = p => p == null ? "–" : Math.round(100 * p) + " %";
  const L9 = (n, uno = "un") => n >= 1 && n <= 9 ? [uno, uno, "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"][n] : n;   // del uno al nueve, en letra
      const dec1 = v => v.toFixed(1).replace(".", ",");
  // Cifras con punto de miles también de cuatro dígitos («1.024»): sin useGrouping, es-ES no lo pone
  const miles = n => n.toLocaleString("es-ES", {useGrouping: "always"});
  const eur = v => v.toLocaleString("es-ES", {minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: "always"}) + " €";
  const P14 = p => p >= 0.01 ? dec1(100 * p) + " %" : p >= 0.0001 ? (100 * p).toFixed(2).replace(".", ",") + " %" : "menos del 0,01 %";
  const dataEl = document.getElementById("q-data");
  const D = dataEl ? JSON.parse(dataEl.textContent) : null;
  let db = null, assets = null;
  const ready = (window.claude && claude.use) ? Promise.all([claude.use("db").catch(() => null), claude.use("assets").catch(() => null)])
    .then(([d, a]) => { db = d; assets = a; }) : Promise.resolve();

  // ---------- cuenta atrás hasta el primer partido de la jornada
  document.querySelectorAll(".qcd[data-ko]").forEach(el => {
    const ko = Date.parse(el.dataset.ko); if (isNaN(ko)) return;
    const u = k => el.querySelector(`[data-u="${k}"]`), pad = n => String(n).padStart(2, "0");
    let iv = null;
    const tick = () => {
      let s = Math.floor((ko - Date.now()) / 1000);
      if (s <= 0) { el.querySelector(".qcd-t b").textContent = "La jornada ha empezado"; el.querySelector(".qcd-n").hidden = true; if (iv) clearInterval(iv); return; }
      const d = Math.floor(s / 86400); s -= d * 86400;
      const h = Math.floor(s / 3600); s -= h * 3600;
      const m = Math.floor(s / 60); s -= m * 60;
      u("d").textContent = d; u("h").textContent = pad(h); u("m").textContent = pad(m); u("s").textContent = pad(s);
      u("d").parentElement.hidden = d === 0;
      u("d").nextElementSibling.textContent = d === 1 ? "día" : "días";
    };
    tick(); iv = setInterval(tick, 1000);
  });

  // ---------- un solo boleto (26/12/2026): se marca en el propio boleto (tocando o deslizando por las casillas), con los signos
  // ya puestos según el reparto de dobles y triples y la barra de abajo con las apuestas y el precio. «Guardar» guarda lo de siempre
  // (misma colección, mismo formato). En la web pública las casillas no se tocan: solo se ve el reparto.
  const root = document.getElementById("q-rm");
  if (root && D) {
    const marca = !!root.querySelector(".q-save");
    const S = "1X2", P = pct;
    const QUIETO = matchMedia("(prefers-reduced-motion: reduce)");
    const rows = D.rows.slice(0, 14);
    const sel = rows.map(() => new Set());
    const pleno = {h: "", a: ""};
    const list = root.querySelector(".qp-list");
    const PRECIO = Number(root.dataset.precio) || 0.75;
    const opt = rows.map(r => {
      if (!r.p) return null;
      const o = [0, 1, 2].sort((a, b) => r.p[b] - r.p[a]);
      return {o, fijo: {s: S[o[0]], p: r.p[o[0]]}, doble: {s: [o[0], o[1]].sort().map(i => S[i]).join(""), p: r.p[o[0]] + r.p[o[1]]}, triple: {s: "1X2", p: 1}};
    });
    const idx = rows.map((_, i) => i).filter(i => opt[i]), N = idx.length;
    const plan = root.querySelector(".qp-ctl") ? root : null;
    const art = k => (k === "X" ? "la " : "el ") + k, Art = k => (k === "X" ? "La " : "El ") + k;   // el 1, la X, el 2
    let cur = null, planFrase = [], st = null;
    const firma = i => S.split("").filter(k => sel[i].has(k)).join("");
    // la frase de cada partido: la del reparto mientras el signo sea el del reparto y, si lo cambias, la de lo que has puesto
    const frase = i => {
      const r = rows[i], o = opt[i], f = firma(i);
      if (!o) return "";
      if (!f) return "Sin marcar.";
      if (cur && f === o[cur.pick[i]].s && planFrase[i]) return planFrase[i];
      const p = [...sel[i]].reduce((t, k) => t + r.p[S.indexOf(k)], 0);
      if (f.length === 1) return `${Art(f)} tiene un ${P(p)}.`;
      if (f.length === 3) return "Con los tres signos lo cubres todo.";
      const fuera = S.split("").find(k => !sel[i].has(k));
      return `Cubres un ${P(p)}. Queda fuera ${art(fuera)} (${P(r.p[S.indexOf(fuera)])}).`;
    };
    const nombre = r => { const n = `${esc(r.local)} – ${esc(r.visitante)}`; return r.link ? `<a href="${esc(r.link)}" target="_top">${n}</a>` : n; };
    const fila = i => {
      const r = rows[i];
      const bx = S.split("").map((k, j) => {
        const ps = `<i>${k}</i>` + (r.p ? `<small>${pct(r.p[j])}</small>` : "");
        return marca ? `<button type="button" class="qb" data-i="${i}" data-k="${k}" aria-pressed="false" aria-label="${esc(r.local)} – ${esc(r.visitante)}: ${k}">${ps}</button>`
          : `<span class="qb ro" data-k="${k}">${ps}</span>`;
      }).join("");
      return `<div class="qp-r" data-i="${i}"><span class="qn">${r.n}</span><span class="pt">${nombre(r)}</span>`
        + `<span class="qp-bx">${bx}${D.cerrada ? '<span class="qres"></span>' : ""}</span><span class="why"></span></div>`;
    };
    // el Pleno al 15: cuatro casillas por equipo (0, 1, 2 o M), una sola por lado; en la web pública, sin casillas
    const filaPleno = () => {
      const r = D.rows[14]; if (!r) return "";
      const lado = (s, eq) => `<span class="qp-pll"><span>${esc(eq)}</span><span class="qp-bx">` + ["0", "1", "2", "M"].map(v =>
        `<button type="button" class="qb" data-s="${s}" data-v="${v}" aria-pressed="false" aria-label="${esc(r.local)} – ${esc(r.visitante)}, goles de ${esc(eq)}: ${v}"><i>${v}</i></button>`).join("") + "</span></span>";
      return `<div class="qp-r pleno"><span class="qn">P15</span><span class="pt">${nombre(r)}${D.pl ? `<small>Lo más probable: ${esc(D.pl[0])} (${pct(D.pl[1])})</small>` : ""}</span>`
        + (marca ? `<span class="qp-pl">${lado("h", r.local)}${lado("a", r.visitante)}</span>` : "") + "</div>";
    };
    list.innerHTML = rows.map((_, i) => fila(i)).join("") + filaPleno();
    const refrescaFila = i => {
      const el = list.querySelector(`.qp-r[data-i="${i}"]`); if (!el) return;
      el.querySelectorAll(".qb[data-k]").forEach(b => { const on = sel[i].has(b.dataset.k);
        if (marca) b.setAttribute("aria-pressed", String(on)); else b.classList.toggle("on", on); });
      el.querySelector(".why").textContent = frase(i);
    };
    const refrescaPleno = () => list.querySelectorAll(".qb[data-s]").forEach(b => b.setAttribute("aria-pressed", String(pleno[b.dataset.s] === b.dataset.v)));
    const refresca = () => { rows.forEach((_, i) => refrescaFila(i)); refrescaPleno(); analyse(); };

    // ---- la barra: apuestas, partidos que faltan y el precio, que cuenta hasta su valor
    const bar = root.querySelector(".qp-bar");
    let visto = 0, anim = 0;
    const precio = v => {
      const el = bar.querySelector(".qp-eu"), desde = visto, t0 = performance.now();
      cancelAnimationFrame(anim);
      if (QUIETO.matches || desde === v) { visto = v; el.textContent = eur(v); return; }
      const paso = t => { const k = Math.min(1, Math.max(0, (t - t0) / 260)); visto = desde + (v - desde) * (1 - (1 - k) ** 3);
        el.textContent = eur(visto); if (k < 1) anim = requestAnimationFrame(paso); };
      paso(t0);
    };
    const pintaBarra = () => {
      if (!bar) return;
      const filled = sel.filter(s => s.size).length, faltan = rows.length - filled;
      const bets = sel.reduce((t, s) => t * Math.max(1, s.size), 1), coste = filled ? bets * PRECIO : 0;
      bar.querySelector(".qp-ap").textContent = filled ? `${miles(bets)} apuesta${bets !== 1 ? "s" : ""}` : "Marca el primer partido";
      bar.querySelector(".qp-fa").textContent = !filled ? "" : !faltan ? "Boleto completo" : faltan === 1 ? "Falta un partido" : `Faltan ${L9(faltan)} partidos`;
      // marcando a mano no hay tope que frene el precio: desde 1.000 € se avisa
      bar.querySelector(".q-caro").hidden = !(marca && coste >= 1000);
      precio(coste);
    };

    // ---- análisis inmediato de lo marcado (solo con «Guardar»)
    const out = root.querySelector(".q-out"), msg = root.querySelector(".q-msg");
    const pois = ps => { let d = [1]; ps.forEach(p => { const n = new Array(d.length + 1).fill(0);
      d.forEach((v, k) => { n[k] += v * (1 - p); n[k + 1] += v * p; }); d = n; }); return d; };
    // las cuatro cifras de debajo del boleto, siempre las de lo que hay marcado (no las del reparto)
    const pintaSuma = () => {
      const el = root.querySelector(".qp-sum"); if (!el) return;
      const ps = idx.map(i => [...sel[i]].reduce((t, k) => t + rows[i].p[S.indexOf(k)], 0)), lleno = sel.every(s => s.size);
      const dist = pois(ps), ge = k => lleno ? P14(dist.slice(k).reduce((a, b) => a + b, 0)) : "–";
      el.innerHTML = `<div><b>${ge(N)}</b><span>Probabilidad de 14</span></div>
          <div><b>${ge(N - 1)}</b><span>13 o más</span></div><div><b>${ge(N - 2)}</b><span>12 o más</span></div>
          <div><b>${dec1(ps.reduce((a, b) => a + b, 0))}</b><span>Aciertos esperados de ${N}</span></div>`;
    };
    function analyse() {
      pintaBarra(); pintaSuma();
      if (!marca) return;
      const filled = sel.filter(s => s.size).length;
      const ps = rows.map((r, i) => r.p && sel[i].size ? [...sel[i]].reduce((t, k) => t + r.p["1X2".indexOf(k)], 0) : null);
      const valid = ps.filter(p => p != null), exp = valid.reduce((a, b) => a + b, 0);
      const contra = rows.map((r, i) => ({r, i, p: ps[i]})).filter(x => x.p != null && x.p < 0.30);
      const dist = valid.length === 14 ? pois(valid) : null;
      const played = rows.filter(r => r.real).length;
      if (!filled) { out.innerHTML = ""; list.querySelectorAll(".qres").forEach(td => { td.innerHTML = ""; }); return; }
      let html = N && !root.querySelector(".qp-sum") ? `<div class="stat-row mini">
        <div class="stat"><span class="v">${dec1(exp)}</span><span class="l">aciertos esperados según el análisis</span></div>
        <div class="stat"><span class="v">${dist ? P14(dist[14]) : "–"}</span><span class="l">probabilidad de 14</span></div></div>` : "";
      html += contra.length ? `<p class="an-p"><b>Contra el análisis</b> (tu signo tiene menos de un 30 %): ${contra.map(x => `${x.r.n} ${esc(x.r.local)} (${[...sel[x.i]].join("")}: ${pct(x.p)})`).join(" · ")}.</p>`
        : (N ? "<p class='an-p'>Ningún signo va claramente contra el análisis.</p>" : "");
      if (played) {
        const res = rows.map((r, i) => ({r, i, hit: r.real && sel[i].size ? sel[i].has(r.real) : null, preal: r.p && r.real ? r.p["1X2".indexOf(r.real)] : null}));
        const hits = res.filter(x => x.hit).length, judged = res.filter(x => x.hit !== null).length;
        const evit = res.filter(x => x.hit === false && x.preal >= 0.40), sorp = res.filter(x => x.hit === false && x.preal != null && x.preal < 0.20);
        const away = res.filter(x => x.hit !== null && ps[x.i] != null && ps[x.i] < 0.35);
        html += `<p class="an-p"><b>${hits} acierto${hits !== 1 ? "s" : ""} de ${judged}</b> partido${judged !== 1 ? "s" : ""} jugado${judged !== 1 ? "s" : ""}${N ? ` (esperábamos ${dec1(res.filter(x => x.hit !== null).reduce((t, x) => t + (ps[x.i] || 0), 0))} en esos partidos)` : ""}.</p>`;
        if (N) html += `
          <p class="an-p">Fallos evitables (el resultado tenía un 40 % o más y no lo cubriste): ${evit.map(x => `${x.r.n} ${esc(x.r.local)} (salió ${x.r.real}, ${pct(x.preal)})`).join(" · ") || "ninguno"}.</p>
          <p class="an-p">Sorpresas (el resultado tenía menos de un 20 %): ${sorp.map(x => `${x.r.n} (${x.r.real}, ${pct(x.preal)})`).join(" · ") || "ninguna"}.</p>
          <p class="an-p">Te separaste del análisis (signo con menos de un 35 %) en ${L9(away.length)} partido${away.length !== 1 ? "s" : ""}${away.length ? `: acertaste ${L9(away.filter(x => x.hit).length, "uno")}` : ""}.</p>`;
        list.querySelectorAll(".qres").forEach(td => { const x = res[+td.closest(".qp-r").dataset.i];
          td.innerHTML = x.r.real ? `<span class="${x.hit ? "res-win" : x.hit === false ? "res-lose" : "nd"}">${x.r.real}</span>` : ""; });
        if (D.pleno_real) html += `<p class="an-p">Pleno al 15: salió <b>${esc(D.pleno_real)}</b>${pleno.h && pleno.a ? ` · tú: ${pleno.h}-${pleno.a} ${D.pleno_real === pleno.h + "-" + pleno.a ? "✓" : "✗"}` : ""}.</p>`;
      }
      out.innerHTML = html;
    }

    // ---- repartidor de dobles y triples
    let render = null, cabe = null;
    if (plan) {
      const MAX = Number(plan.dataset.max) || Infinity;   // tope de apuestas del reparto
      const nAp = (d, t) => 2 ** d * 3 ** t;
      cabe = (d, t) => d >= 0 && t >= 0 && d + t <= N && nAp(d, t) <= MAX;
      const KINDS = [["fijo", 0, 0], ["doble", 1, 0], ["triple", 0, 1]];
      // El reparto que más probabilidad da de acertar los 14 con exactamente nd dobles y nt triples (se prueban todos).
      function best(nd, nt) {
        let f = Array.from({length: nd + 1}, () => new Array(nt + 1).fill(-Infinity)); f[0][0] = 0;
        const back = [];
        idx.forEach(i => {
          const g = Array.from({length: nd + 1}, () => new Array(nt + 1).fill(-Infinity));
          const b = Array.from({length: nd + 1}, () => new Array(nt + 1).fill(null));
          for (let d = 0; d <= nd; d++) for (let t = 0; t <= nt; t++) {
            if (f[d][t] === -Infinity) continue;
            KINDS.forEach(([k, dd, tt]) => {
              const x = d + dd, y = t + tt; if (x > nd || y > nt) return;
              const v = f[d][t] + Math.log(Math.max(opt[i][k].p, 1e-12));
              if (v > g[x][y] + 1e-12) { g[x][y] = v; b[x][y] = [k, d, t]; }
            });
          }
          back.push(b); f = g;
        });
        if (f[nd][nt] === -Infinity) return null;
        const pick = rows.map(() => "fijo"); let d = nd, t = nt;
        for (let k = idx.length - 1; k >= 0; k--) { const [kind, pd, pt] = back[k][d][t]; pick[idx[k]] = kind; d = pd; t = pt; }
        return {pick, p14: Math.exp(f[nd][nt])};
      }
      const KEY = "q-plan-" + D.fecha;
      st = {d: Math.min(Number(plan.dataset.d) || 0, N), t: Number(plan.dataset.t) || 0};
      if (!cabe(st.d, st.t)) st = {d: 0, t: 0};
      try { const v = JSON.parse(localStorage.getItem(KEY) || "null");
        if (v && Number.isInteger(v.d) && Number.isInteger(v.t) && cabe(v.d, v.t)) st = {d: v.d, t: v.t}; } catch (_) {}
      const alt = plan.querySelector(".qp-alt");
      const tope = plan.querySelector(".qp-max");
      // `marcar`: vuelve a poner los signos según el reparto (al deshacer no: se recuperan los que había)
      render = marcar => {
        plan.querySelector('.stp[data-k="d"] b').textContent = st.d;
        plan.querySelector('.stp[data-k="t"] b').textContent = st.t;
        plan.querySelectorAll(".stp").forEach(x => { const k = x.dataset.k;
          x.querySelector('[data-v="-1"]').disabled = st[k] <= 0;
          x.querySelector('[data-v="1"]').disabled = !cabe(st.d + (k === "d"), st.t + (k === "t")); });
        // el aviso del tope sale cuando es el tope (y no los 14 partidos) lo que impide añadir otro
        if (tope) tope.hidden = !(st.d + st.t < N && nAp(st.d, st.t + 1) > MAX);
        cur = best(st.d, st.t); if (!cur) return;
        const ap = nAp(st.d, st.t);
        // ¿hay un reparto mejor por el mismo dinero o menos?
        let mejor = null;
        for (let d = 0; d <= N; d++) for (let t = 0; d + t <= N; t++) {
          if ((d === st.d && t === st.t) || 2 ** d * 3 ** t > ap) continue;
          const b = best(d, t); if (b && b.p14 > cur.p14 * 1.03 && (!mejor || b.p14 > mejor.p14)) mejor = {...b, d, t};   // nunca pasa del tope: cuesta lo mismo o menos
        }
        const nom = (d, t) => [d ? `${d} doble${d !== 1 ? "s" : ""}` : "", t ? `${t} triple${t !== 1 ? "s" : ""}` : ""].filter(Boolean).join(" y ") || "todo fijos";
        alt.hidden = !mejor;
        if (mejor) alt.innerHTML = `Por el mismo dinero o menos rinde más <b>${nom(mejor.d, mejor.t)}</b> (${miles(2 ** mejor.d * 3 ** mejor.t)} apuestas): la probabilidad de 14 pasa del ${P14(cur.p14)} al ${P14(mejor.p14)}. <button type="button" class="qp-go pp-btn">Usar ese reparto</button>`;
        // siguiente candidato a doble entre los fijos
        const nxt = cabe(st.d + 1, st.t) ? best(st.d + 1, st.t) : null;
        const sig = nxt ? idx.find(i => nxt.pick[i] === "doble" && cur.pick[i] === "fijo") : null;
        planFrase = rows.map((r, i) => {
          const o = opt[i]; if (!o) return "";
          const k = cur.pick[i], fuera = S[o.o[2]], pf = r.p[o.o[2]];
          return k === "triple" ? `Partido abierto: ningún signo pasa del ${P(r.p[o.o[0]])}. Con un doble quedaría fuera ${art(fuera)}, que aún tiene un ${P(pf)}.`
            : k === "doble" ? `Cubre un ${P(o.doble.p)}. Queda fuera ${art(fuera)} (${P(pf)}).`
            : `${Art(o.fijo.s)} tiene un ${P(o.fijo.p)}.` + (sig === i ? " Si añades un doble, va aquí." : "");
        });
        if (marcar) rows.forEach((_, i) => { if (opt[i]) sel[i] = new Set(opt[i][cur.pick[i]].s.split("")); });
        const rep = root.querySelector(".qm-r"); if (rep && marcar) rep.hidden = false;
        refresca();
        try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (_) {}
      };
    }

    // ---- deshacer: cada cambio tuyo guarda cómo estaba antes (cargar una quiniela guardada no cuenta)
    const H = [], undo = root.querySelector(".q-undo");
    const foto = () => ({sel: sel.map(s => [...s]), pleno: {...pleno}, st: st && {...st}});
    const apunta = f => { H.push(f || foto()); if (undo) undo.disabled = false; };
    const vuelve = f => {
      f.sel.forEach((a, i) => { sel[i] = new Set(a); }); Object.assign(pleno, f.pleno);
      if (render && f.st && (f.st.d !== st.d || f.st.t !== st.t)) { st = {...f.st}; render(false); } else refresca();
    };
    const mueve = n => { if (!cabe(n.d, n.t)) return; if (marca) apunta(); st = n; render(true); };
    if (plan) plan.addEventListener("click", ev => {
      const b = ev.target.closest(".stp button");
      if (b) { const k = b.closest(".stp").dataset.k, v = Number(b.dataset.v); mueve({...st, [k]: st[k] + v}); return; }
      if (ev.target.closest(".qp-go")) {
        const t_ = root.querySelector(".qp-alt b").textContent, m = t_.match(/(\d+) doble/), t = t_.match(/(\d+) triple/);
        mueve({d: m ? Number(m[1]) : 0, t: t ? Number(t[1]) : 0}); }
    });
    if (render) render(true); else refresca();

    // ---- carga: primero el reparto (arriba), luego la quiniela que ya viene en la página y por último la guardada en la base
    const carga = d => {
      ((d.columnas && d.columnas[0]) || []).forEach((c, i) => { if (i < 14) sel[i] = new Set(String(c).split("").filter(k => S.includes(k))); });
      const [h, a] = String(d.pleno || "").split("-"); pleno.h = h || ""; pleno.a = a || "";
      const rep = root.querySelector(".qm-r"); if (rep) rep.hidden = true;   // los signos ya no son los del reparto, son los tuyos
      refresca();
    };
    if (marca) {
      if (D.mia) carga(D.mia);
      // deslizar el dedo (o el ratón) por las casillas de un partido las marca todas
      let ar = null, arrastrado = -1e9;
      list.addEventListener("pointerdown", ev => { const b = ev.target.closest("button.qb[data-k]"); if (!b || ev.button) return;
        ar = {i: +b.dataset.i, k: b.dataset.k, x: ev.clientX, antes: null}; });
      addEventListener("pointermove", ev => {
        if (!ar || (!ar.antes && Math.abs(ev.clientX - ar.x) < 14)) return;
        if (!ar.antes) { ar.antes = foto(); sel[ar.i].add(ar.k); }
        const b = document.elementFromPoint(ev.clientX, ev.clientY)?.closest?.("button.qb[data-k]");
        if (b && +b.dataset.i === ar.i) sel[ar.i].add(b.dataset.k);
        refrescaFila(ar.i); analyse();
      });
      addEventListener("pointerup", () => { if (ar && ar.antes) { arrastrado = performance.now();
        if (ar.antes.sel[ar.i].length !== sel[ar.i].size) apunta(ar.antes); } ar = null; });
      addEventListener("pointercancel", () => { if (ar && ar.antes) vuelve(ar.antes); ar = null; });
      list.addEventListener("click", ev => { const b = ev.target.closest("button.qb"); if (!b || performance.now() - arrastrado < 80) return;
        apunta();
        if (b.dataset.s) { pleno[b.dataset.s] = pleno[b.dataset.s] === b.dataset.v ? "" : b.dataset.v; refrescaPleno(); analyse(); return; }
        const i = +b.dataset.i, s = sel[i]; s.has(b.dataset.k) ? s.delete(b.dataset.k) : s.add(b.dataset.k); refrescaFila(i); analyse(); });
      undo.addEventListener("click", () => { const f = H.pop(); if (f) vuelve(f); undo.disabled = !H.length; });

      // empezada o jugada: el botón del pie cambia el mismo boleto entre los resultados y la vista de marcar
      const cambia = root.querySelector(".qp-cambia");
      let etiqueta = cambia ? cambia.textContent : "";
      if (cambia) cambia.addEventListener("click", () => {
        const qm = root.querySelector(".qm"), ticket = root.querySelector(".ticket"), marcar = qm.hidden;
        qm.hidden = !marcar; root.querySelector(".qimp").hidden = marcar; root.querySelector(".q-bajo").hidden = !marcar;
        ticket.classList.toggle("marcando", marcar);
        cambia.textContent = marcar ? "Ver los resultados" : etiqueta;
        ticket.scrollIntoView({block: "start"});
      });

      root.querySelector(".q-save").addEventListener("click", async () => {
        await ready;
        if (!db) { msg.textContent = "Ahora mismo no se puede guardar desde aquí."; return; }
        const columnas = [sel.map(s => ["1", "X", "2"].filter(k => s.has(k)).join(""))];
        if (columnas[0].some(c => !c)) { msg.textContent = "Faltan partidos por marcar."; return; }
        try {
          await db.collection("quinielas").doc(D.fecha).set({fecha: D.fecha, columnas, pleno: pleno.h && pleno.a ? `${pleno.h}-${pleno.a}` : "", t: new Date().toISOString()});
          msg.textContent = "Guardada. Tras la jornada se añade el comentario.";
          etiqueta = "Cambiar mi quiniela";
        } catch (e) { msg.textContent = "No se pudo guardar. Prueba otra vez."; }
      });
      ready.then(async () => {   // cargar la quiniela ya guardada de esta jornada
        if (!db) return;
        try {
          const snap = await db.collection("quinielas").doc(D.fecha).get();
          if (snap.exists) {
            carga(snap.data()); H.length = 0; undo.disabled = true;
            msg.textContent = "Tu quiniela guardada de esta jornada.";
            if (cambia) { etiqueta = "Cambiar mi quiniela"; if (root.querySelector(".qm").hidden) cambia.textContent = etiqueta; }
          }
        } catch (_) {}
      });
    }

    // el botón de subir (abajo a la derecha) se aparta cuando caería encima de la barra
    if (bar) {
      let pend = 0;
      const aparta = () => { pend = 0; const b = document.querySelector(".lab-top"); if (!b) return;
        const r = bar.getBoundingClientRect(), pisa = r.height && r.top < innerHeight - 18 && r.bottom > innerHeight - 62;
        b.style.bottom = pisa ? Math.round(innerHeight - r.top + 10) + "px" : ""; };
      const pide = () => { if (!pend) pend = requestAnimationFrame(aparta); };
      addEventListener("scroll", pide, {passive: true}); addEventListener("resize", pide); root.addEventListener("click", pide); pide();
    }
  }

  // ---------- foto del boleto o texto: lista de lo subido con su estado y botón para leerlo ya
  const up = document.getElementById("q-up");
  if (up) {
    const m = up.querySelector(".q-msg"), list = up.querySelector(".q-ups"), readBtn = up.querySelector(".q-read");
    const TRIG = up.dataset.trigger, SERVER = "Claude Code Remote";
    const fmt = t => { try { return new Date(t).toLocaleString("es-ES", {weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"}); } catch (_) { return ""; } };
    let items = {fotos: [], textos: []}, pendientes = 0, mcp = null;
    const KEY = "q-read-pulsado";
    const pulsado = () => { try { const t = Number(localStorage.getItem(KEY)) || 0; return Date.now() - t < 20 * 60 * 1000 ? t : 0; } catch (_) { return 0; } };
    function render() {
      const all = [...items.fotos.map(d => ({...d, kind: "foto"})), ...items.textos.map(d => ({...d, kind: "texto"}))]
        .filter(d => !(D && D.fecha) || d.fecha === D.fecha)   // solo lo subido para la jornada en juego
        .sort((a, b) => String(b.t || "").localeCompare(String(a.t || ""))).slice(0, 5);
      pendientes = all.filter(d => !d.estado).length;
      list.textContent = "";
      all.forEach(d => {
        const row = document.createElement("div"); row.className = "q-up1";
        if (d.kind === "foto" && String(d.url || "").startsWith("/_blob/")) {
          const im = document.createElement("img"); im.src = d.url; im.alt = "Foto de la quiniela"; im.loading = "lazy"; row.append(im);
        } else { const ic = document.createElement("span"); ic.className = "q-ic"; ic.textContent = "Aa"; row.append(ic); }
        const tx = document.createElement("div"), b = document.createElement("b"), sm = document.createElement("small");
        b.textContent = (d.kind === "foto" ? "Foto de la quiniela" : "Signos en texto") + " · " + fmt(d.t);
        sm.textContent = d.resumen ? d.resumen : (d.estado ? "" : (pulsado() ? "Leyendo… aparecerá aquí en unos minutos." :
          (mcp ? "Subido. Pulsa «Leer mi quiniela ahora» o espera a la próxima revisión." : "Subido ✓. Se lee en la próxima revisión automática (cada 2 horas).")));
        tx.append(b, sm); row.append(tx);
        const st = document.createElement("span");
        st.className = "q-st " + (d.estado === "leida" ? "ok" : d.estado === "error" ? "err" : "pend");
        st.textContent = d.estado === "leida" ? "Leído ✓" : d.estado === "error" ? "Revisar" : "Pendiente";
        row.append(st); list.append(row);
      });
      if (readBtn) {
        readBtn.hidden = !(mcp && pendientes);
        readBtn.disabled = !!pulsado();
        readBtn.textContent = pulsado() ? "Leyendo tu quiniela…" : "Leer mi quiniela ahora";
      }
    }
    ready.then(() => {
      if (!db) return;
      ["fotos", "textos"].forEach(c => {
        try {
          db.collection(c).orderBy("t", "desc").limit(5).onSnapshot(snap => {
            items[c] = snap.docs.map(x => x.data()); render();
          }, () => {});
        } catch (_) {}
      });
    });
    if (window.claude && claude.use) claude.use("mcp").then(ns => { mcp = ns; render(); }).catch(() => {});
    if (readBtn) readBtn.addEventListener("click", async () => {
      if (!mcp) return;
      readBtn.disabled = true; m.textContent = "Enviando…";
      try {
        await mcp.callTool(SERVER, "fire_trigger", {trigger_id: TRIG, text: "Boleto subido en la pestaña Quiniela. Pulsado el " + new Date().toLocaleString("es-ES") + "."});
        try { localStorage.setItem(KEY, String(Date.now())); } catch (_) {}
        m.textContent = "Leyendo tu quiniela… en unos minutos aparece aquí como «Leído» y en la jornada.";
      } catch (err) {
        const c = err && err.code;
        m.textContent = c === "server_not_connected" || c === "needs_reauth" ? "Conecta «Claude Code Remote» en Ajustes → Conectores de claude.ai y vuelve a pulsar." :
          (c === "approval_required" || c === "consent_required" || c === "not_in_manifest") ? "Hace falta tu permiso: pulsa otra vez y acepta el aviso de claude.ai." :
          "No se pudo lanzar ahora. Se leerá solo en la próxima revisión (cada 2 horas).";
      }
      render();
    });
    up.querySelector("input[type=file]").addEventListener("change", async ev => {
      const f = ev.target.files && ev.target.files[0]; if (!f) return;
      await ready;
      if (!assets || !db) { m.textContent = "Ahora mismo no se puede subir la foto desde aquí."; return; }
      m.textContent = "Subiendo…";
      try {
        const a = await assets.upload(f);
        await db.collection("fotos").add({id: a.id, url: a.url, fecha: (D && D.fecha) || "", t: new Date().toISOString()});
        m.textContent = mcp ? "Foto subida ✓. Ahora pulsa «Leer mi quiniela ahora»." : "Foto subida ✓. Se leerá en la próxima revisión (cada 2 horas).";
      } catch (e) { m.textContent = "No se pudo subir. Prueba otra vez."; }
      ev.target.value = "";
    });
    up.querySelector(".q-send").addEventListener("click", async () => {
      const ta = up.querySelector("textarea"), t = ta.value.trim(); if (!t) return;
      await ready;
      if (!db) { m.textContent = "Ahora mismo no se puede guardar desde aquí."; return; }
      try { await db.collection("textos").add({texto: t, fecha: (D && D.fecha) || "", t: new Date().toISOString()});
        ta.value = ""; m.textContent = mcp ? "Recibido ✓. Pulsa «Leer mi quiniela ahora»." : "Recibido ✓. Se leerá en la próxima revisión (cada 2 horas)."; }
      catch (e) { m.textContent = "No se pudo guardar. Prueba otra vez."; }
    });
  }
})();
</script>
