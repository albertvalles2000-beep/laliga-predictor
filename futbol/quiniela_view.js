<script>
(() => {
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  // Un solo formato de cifras en toda la página: coma decimal y «37 %» con espacio.
  const pct = p => p == null ? "–" : Math.round(100 * p) + " %";
  const dec1 = v => v.toFixed(1).replace(".", ",");
  const P14 = p => p >= 0.01 ? dec1(100 * p) + " %" : p >= 0.0001 ? (100 * p).toFixed(2).replace(".", ",") + " %" : "menos del 0,01 %";
  const dataEl = document.getElementById("q-data");
  const D = dataEl ? JSON.parse(dataEl.textContent) : null;
  let db = null, assets = null;
  const ready = (window.claude && claude.use) ? Promise.all([claude.use("db").catch(() => null), claude.use("assets").catch(() => null)])
    .then(([d, a]) => { db = d; assets = a; }) : Promise.resolve();

  // ---------- formulario: 14 partidos con 1 / X / 2 (varios = doble o triple) y Pleno al 15
  const form = document.getElementById("q-form");
  if (form && D) {
    const sel = D.rows.slice(0, 14).map(() => new Set());
    const pleno = {h: "", a: ""};
    const tbody = form.querySelector("tbody");
    tbody.innerHTML = D.rows.slice(0, 14).map((r, i) => `<tr><td>${r.n}</td><td class="l">${r.link ? `<a href="${esc(r.link)}" target="_top">${esc(r.local)} – ${esc(r.visitante)}</a>` : `${esc(r.local)} – ${esc(r.visitante)}`}</td>
      ${["1", "X", "2"].map((k, j) => `<td><button type="button" class="qb" data-i="${i}" data-k="${k}" aria-pressed="false">${k}<small>${pct(r.p ? r.p[j] : null)}</small></button></td>`).join("")}
      <td class="qres" data-i="${i}"></td></tr>`).join("");
    const pl = D.rows[14];
    const plBox = form.querySelector(".q-pleno");
    if (pl && plBox) {
      const opt = ["", "0", "1", "2", "M"].map(v => `<option value="${v}">${v || "–"}</option>`).join("");
      plBox.innerHTML = `<b>Pleno al 15</b><span class="q-pn"><span class="q-pt">${esc(pl.local)}</span> <select data-s="h" aria-label="Goles del local">${opt}</select>
        – <select data-s="a" aria-label="Goles del visitante">${opt}</select> <span class="q-pt">${esc(pl.visitante)}</span></span>`;
      plBox.querySelectorAll("select").forEach(s => s.addEventListener("change", () => { pleno[s.dataset.s] = s.value; analyse(); }));
    }
    const out = form.querySelector(".q-out");
    const pois = ps => { let d = [1]; ps.forEach(p => { const n = new Array(d.length + 1).fill(0);
      d.forEach((v, k) => { n[k] += v * (1 - p); n[k + 1] += v * p; }); d = n; }); return d; };
    function analyse() {
      tbody.querySelectorAll(".qb").forEach(b => b.setAttribute("aria-pressed", String(sel[+b.dataset.i].has(b.dataset.k))));
      const rows = D.rows.slice(0, 14), filled = sel.filter(s => s.size).length;
      const ps = rows.map((r, i) => r.p && sel[i].size ? [...sel[i]].reduce((t, k) => t + r.p["1X2".indexOf(k)], 0) : null);
      const valid = ps.filter(p => p != null), exp = valid.reduce((a, b) => a + b, 0);
      const bets = filled ? sel.reduce((t, s) => t * Math.max(1, s.size), 1) : 0;
      const contra = rows.map((r, i) => ({r, i, p: ps[i]})).filter(x => x.p != null && x.p < 0.30);
      const dist = valid.length === 14 ? pois(valid) : null;
      const played = rows.filter(r => r.real).length;
      if (!filled) { out.innerHTML = `<p class="an-p">Marca tus signos y aquí verás cuántas apuestas son y cómo va.</p>`; return; }
      let html = `<div class="stat-row mini">
        <div class="stat"><span class="v">${filled}/14</span><span class="l">partidos marcados · ${bets} apuesta${bets !== 1 ? "s" : ""}</span></div>
        <div class="stat"><span class="v">${dec1(exp)}</span><span class="l">aciertos esperados según el análisis</span></div>
        <div class="stat"><span class="v">${dist ? P14(dist[14]) : "–"}</span><span class="l">probabilidad de 14</span></div></div>`;
      html += contra.length ? `<p class="an-p"><b>Contra el análisis</b> (tu signo tiene menos de un 30 %): ${contra.map(x => `${x.r.n} ${esc(x.r.local)} (${[...sel[x.i]].join("")}: ${pct(x.p)})`).join(" · ")}.</p>`
        : (filled ? "<p class='an-p'>Ningún signo va claramente contra el análisis.</p>" : "");
      if (played && filled > 0) {
        const res = rows.map((r, i) => ({r, i, hit: r.real && sel[i].size ? sel[i].has(r.real) : null, preal: r.p && r.real ? r.p["1X2".indexOf(r.real)] : null}));
        const hits = res.filter(x => x.hit).length, judged = res.filter(x => x.hit !== null).length;
        const evit = res.filter(x => x.hit === false && x.preal >= 0.40), sorp = res.filter(x => x.hit === false && x.preal != null && x.preal < 0.20);
        const away = res.filter(x => x.hit !== null && ps[x.i] != null && ps[x.i] < 0.35);
        html += `<p class="an-p"><b>${hits} acierto${hits !== 1 ? "s" : ""} de ${judged}</b> partido${judged !== 1 ? "s" : ""} jugado${judged !== 1 ? "s" : ""} (esperábamos ${dec1(res.filter(x => x.hit !== null).reduce((t, x) => t + (ps[x.i] || 0), 0))} en esos partidos).</p>
          <p class="an-p">Fallos evitables (el resultado tenía un 40 % o más y no lo cubriste): ${evit.map(x => `${x.r.n} ${esc(x.r.local)} (salió ${x.r.real}, ${pct(x.preal)})`).join(" · ") || "ninguno"}.</p>
          <p class="an-p">Sorpresas (el resultado tenía menos de un 20 %): ${sorp.map(x => `${x.r.n} (${x.r.real}, ${pct(x.preal)})`).join(" · ") || "ninguna"}.</p>
          <p class="an-p">Te separaste del análisis (signo con menos de un 35 %) en ${away.length} partido${away.length !== 1 ? "s" : ""}${away.length ? `: acertaste ${away.filter(x => x.hit).length}` : ""}.</p>`;
        tbody.querySelectorAll(".qres").forEach(td => { const x = res[+td.dataset.i];
          td.innerHTML = x.r.real ? `<span class="${x.hit ? "res-win" : x.hit === false ? "res-lose" : "nd"}">${x.r.real}</span>` : ""; });
        if (D.pleno_real) html += `<p class="an-p">Pleno al 15: salió <b>${esc(D.pleno_real)}</b>${pleno.h && pleno.a ? ` · tú: ${pleno.h}-${pleno.a} ${D.pleno_real === pleno.h + "-" + pleno.a ? "✓" : "✗"}` : ""}.</p>`;
      }
      out.innerHTML = html;
    }
    tbody.addEventListener("click", ev => { const b = ev.target.closest(".qb"); if (!b) return;
      const s = sel[+b.dataset.i]; s.has(b.dataset.k) ? s.delete(b.dataset.k) : s.add(b.dataset.k); analyse(); });
    const msg = form.querySelector(".q-msg");
    form.querySelector(".q-save").addEventListener("click", async () => {
      await ready;
      if (!db) { msg.textContent = "Ahora mismo no se puede guardar desde aquí."; return; }
      const columnas = [sel.map(s => ["1", "X", "2"].filter(k => s.has(k)).join(""))];
      if (columnas[0].some(c => !c)) { msg.textContent = "Faltan partidos por marcar."; return; }
      try {
        await db.collection("quinielas").doc(D.fecha).set({fecha: D.fecha, columnas, pleno: pleno.h && pleno.a ? `${pleno.h}-${pleno.a}` : "", t: new Date().toISOString()});
        msg.textContent = "Guardada. El análisis de arriba es inmediato; tras la jornada se añade el comentario.";
      } catch (e) { msg.textContent = "No se pudo guardar. Prueba otra vez."; }
    });
    ready.then(async () => {   // cargar la quiniela ya guardada de esta jornada
      if (!db) return;
      try {
        const snap = await db.collection("quinielas").doc(D.fecha).get();
        if (snap.exists) {
          const d = snap.data(); (d.columnas && d.columnas[0] || []).forEach((c, i) => { sel[i] = new Set(String(c).split("")); });
          if (d.pleno) { const [h, a] = String(d.pleno).split("-"); pleno.h = h; pleno.a = a;
            plBox && plBox.querySelectorAll("select").forEach(s => { s.value = pleno[s.dataset.s] || ""; }); }
          msg.textContent = "Tu quiniela guardada de esta jornada."; analyse();
        }
      } catch (_) {}
    });
    document.addEventListener("q-plan", ev => {   // reparto elegido en «Reparte dobles y triples»
      ev.detail.forEach((c, i) => { if (i < 14 && c) sel[i] = new Set(c.split("")); });
      analyse(); msg.textContent = "Reparto copiado. Revísalo y pulsa «Guardar mi quiniela».";
      form.scrollIntoView({behavior: "smooth", block: "start"});
    });
    analyse();
  }

  // ---------- «Reparte dobles y triples» y «Marca tu quiniela» son de una jornada: solo se ven con ella en pantalla
  const propias = [...document.querySelectorAll(".q-own[data-jd]")], jds = [...document.querySelectorAll("#jornadas .jd")];
  if (propias.length && jds.length) {
    const sync = () => { const v = (jds.find(b => !b.hidden) || {dataset: {}}).dataset.jd;
      propias.forEach(s => { s.hidden = jds.some(b => b.dataset.jd === s.dataset.jd) && s.dataset.jd !== v; }); };
    const mo = new MutationObserver(sync);
    jds.forEach(b => mo.observe(b, {attributes: true, attributeFilter: ["hidden"]}));
    sync();
  }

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

  // ---------- repartidor de dobles y triples
  const plan = document.getElementById("q-plan");
  if (plan && D) {
    const PRECIO = Number(plan.dataset.precio) || 0.75, S = "1X2";
    const MAX = Number(plan.dataset.max) || Infinity;   // tope de apuestas del reparto
    const nAp = (d, t) => 2 ** d * 3 ** t, cabe = (d, t) => d >= 0 && t >= 0 && d + t <= N && nAp(d, t) <= MAX;
    const P = pct;
    const eur = v => v.toLocaleString("es-ES", {minimumFractionDigits: 2, maximumFractionDigits: 2}) + " €";
    const rows = D.rows.slice(0, 14);
    const opt = rows.map(r => {
      if (!r.p) return null;
      const o = [0, 1, 2].sort((a, b) => r.p[b] - r.p[a]);
      return {o, fijo: {s: S[o[0]], p: r.p[o[0]]}, doble: {s: [o[0], o[1]].sort().map(i => S[i]).join(""), p: r.p[o[0]] + r.p[o[1]]}, triple: {s: "1X2", p: 1}};
    });
    const idx = rows.map((_, i) => i).filter(i => opt[i]), N = idx.length;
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
    const pois = ps => { let d = [1]; ps.forEach(p => { const n = new Array(d.length + 1).fill(0);
      d.forEach((v, k) => { n[k] += v * (1 - p); n[k + 1] += v * p; }); d = n; }); return d; };
    const KEY = "q-plan-" + D.fecha;
    let st = {d: Math.min(Number(plan.dataset.d) || 0, N), t: Number(plan.dataset.t) || 0};
    if (!cabe(st.d, st.t)) st = {d: 0, t: 0};
    try { const v = JSON.parse(localStorage.getItem(KEY) || "null");
      if (v && Number.isInteger(v.d) && Number.isInteger(v.t) && cabe(v.d, v.t)) st = {d: v.d, t: v.t}; } catch (_) {}
    let cur = null;
    const list = plan.querySelector(".qp-list"), sum = plan.querySelector(".qp-sum"), cost = plan.querySelector(".qp-cost"), alt = plan.querySelector(".qp-alt");
    const tope = plan.querySelector(".qp-max");
    const jd = document.querySelector(`.jd[data-jd="${D.fecha}"]`);
    function render() {
      plan.querySelector('.stp[data-k="d"] b').textContent = st.d;
      plan.querySelector('.stp[data-k="t"] b').textContent = st.t;
      plan.querySelectorAll(".stp").forEach(x => { const k = x.dataset.k;
        x.querySelector('[data-v="-1"]').disabled = st[k] <= 0;
        x.querySelector('[data-v="1"]').disabled = !cabe(st.d + (k === "d"), st.t + (k === "t")); });
      // el aviso del tope sale cuando es el tope (y no los 14 partidos) lo que impide añadir otro
      if (tope) tope.hidden = !(st.d + st.t < N && nAp(st.d, st.t + 1) > MAX);
      cur = best(st.d, st.t); if (!cur) return;
      const ap = nAp(st.d, st.t);
      cost.innerHTML = `<b>${ap.toLocaleString("es-ES")}</b> apuesta${ap !== 1 ? "s" : ""} · <b>${eur(ap * PRECIO)}</b> <small>(${eur(PRECIO)} cada una)</small>`;
      const ps = idx.map(i => opt[i][cur.pick[i]].p), dist = pois(ps);
      const ge = k => dist.slice(k).reduce((a, b) => a + b, 0);
      sum.innerHTML = `<div><b>${P14(cur.p14)}</b><span>Probabilidad de 14</span></div>
        <div><b>${P14(ge(N - 1))}</b><span>13 o más</span></div><div><b>${P14(ge(N - 2))}</b><span>12 o más</span></div>
        <div><b>${dec1(ps.reduce((a, b) => a + b, 0))}</b><span>Aciertos esperados de ${N}</span></div>`;
      // ¿hay un reparto mejor por el mismo dinero o menos?
      let mejor = null;
      for (let d = 0; d <= N; d++) for (let t = 0; d + t <= N; t++) {
        if ((d === st.d && t === st.t) || 2 ** d * 3 ** t > ap) continue;
        const b = best(d, t); if (b && b.p14 > cur.p14 * 1.03 && (!mejor || b.p14 > mejor.p14)) mejor = {...b, d, t};   // nunca pasa del tope: cuesta lo mismo o menos
      }
      const nom = (d, t) => [d ? `${d} doble${d !== 1 ? "s" : ""}` : "", t ? `${t} triple${t !== 1 ? "s" : ""}` : ""].filter(Boolean).join(" y ") || "todo fijos";
      alt.hidden = !mejor;
      if (mejor) alt.innerHTML = `Por el mismo dinero o menos rinde más <b>${nom(mejor.d, mejor.t)}</b> (${(2 ** mejor.d * 3 ** mejor.t).toLocaleString("es-ES")} apuestas): la probabilidad de 14 pasa del ${P14(cur.p14)} al ${P14(mejor.p14)}. <button type="button" class="qp-go pp-btn">Usar ese reparto</button>`;
      // siguiente candidato a doble entre los fijos
      const nxt = cabe(st.d + 1, st.t) ? best(st.d + 1, st.t) : null;
      const sig = nxt ? idx.find(i => nxt.pick[i] === "doble" && cur.pick[i] === "fijo") : null;
      list.innerHTML = rows.map((r, i) => {
        const o = opt[i], k = cur.pick[i];
        if (!o) return `<div class="qp-r"><span class="qn">${r.n}</span><span class="pt">${esc(r.local)} – ${esc(r.visitante)}</span><span class="sg">?</span><span class="why">Sin probabilidades: decide tú.</span></div>`;
        const fuera = S[o.o[2]], pf = r.p[o.o[2]];
        const why = k === "triple" ? `Partido abierto: ningún signo pasa del ${P(r.p[o.o[0]])}. Con un doble quedaría fuera el ${fuera}, que aún tiene un ${P(pf)}.`
          : k === "doble" ? `Cubre un ${P(o.doble.p)}. Queda fuera el ${fuera} (${P(pf)}).`
          : `El ${o.fijo.s} tiene un ${P(o.fijo.p)}.` + (sig === i ? " Si añades un doble, va aquí." : "");
        return `<div class="qp-r ${k}"><span class="qn">${r.n}</span><span class="pt">${esc(r.local)} – ${esc(r.visitante)}</span><span class="sg ${k}">${o[k].s}</span><span class="why">${why}</span></div>`;
      }).join("");
      // el pronóstico del boleto de la jornada sigue al reparto elegido
      if (jd) {
        jd.querySelectorAll(".pr[data-n]").forEach(el => { const i = Number(el.dataset.n) - 1; const o = opt[i]; if (!o) return;
          const x = o[cur.pick[i]]; el.querySelector("b").textContent = x.s; el.querySelector("small").textContent = pct(x.p);
          el.title = `Pronóstico: ${pct(x.p)} de acertarlo`; });
        const tk = jd.querySelector(".tk-pr[data-pr]");
        if (tk) { const pl = (tk.textContent.match(/ · Pleno al 15: .*$/) || [""])[0];
          tk.innerHTML = `<b>Nuestro pronóstico</b> · ${esc(nom(st.d, st.t))} (${ap.toLocaleString("es-ES")} apuestas) · aciertos esperados ${dec1(ps.reduce((a, b) => a + b, 0))} de ${N} · 12 o más: ${P14(ge(N - 2))}${esc(pl)}`; }
      }
      try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (_) {}
    }
    plan.addEventListener("click", ev => {
      const b = ev.target.closest(".stp button");
      if (b) { const k = b.closest(".stp").dataset.k, v = Number(b.dataset.v);
        const n = {...st, [k]: st[k] + v}; if (cabe(n.d, n.t)) { st = n; render(); } return; }
      if (ev.target.closest(".qp-go")) {
        const m = alt.querySelector("b").textContent.match(/(\d+) doble/), t = alt.querySelector("b").textContent.match(/(\d+) triple/);
        const n = {d: m ? Number(m[1]) : 0, t: t ? Number(t[1]) : 0}; if (cabe(n.d, n.t)) { st = n; render(); } return; }
      if (ev.target.closest(".q-use") && cur)
        document.dispatchEvent(new CustomEvent("q-plan", {detail: rows.map((_, i) => opt[i] ? opt[i][cur.pick[i]].s : "")}));
    });
    render();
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
