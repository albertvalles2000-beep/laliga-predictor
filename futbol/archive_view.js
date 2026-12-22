<script>
(() => {
  // Archivo: índice y temporadas se cargan solo cuando hacen falta (archivo/*.json junto al panel)
  const INT = !!window.LAB_INTERNO;   // la versión pública no enseña recuentos de aciertos ni la lista de pronósticos
  const d1 = x => Number(x).toFixed(1).replace(".", ",");   // un decimal, con coma
  const cache = {};
  const load = name => (cache[name] = cache[name] || fetch("archivo/" + name + ".json").then(r => {
    if (!r.ok) throw new Error(r.status); return r.json(); }));
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const pct = p => p == null ? "–" : Math.round(100 * p) + "\u202f%";   // «53 %», como en el resto del panel
  const fd = d => { const [y, m, dd] = d.split("-"); return `${dd}/${m}/${y}`; };
  const slug = id => "p-" + id.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^A-Za-z0-9]+/g, "-").replace(/^-+|-+$/g, "").toLowerCase();
  const norm = s => String(s).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const ALIAS = {"barca": "barcelona", "madrid": "real madrid", "atleti": "atletico", "betis": "real betis", "sevilla": "sevilla",
    "real": "real", "athletic": "athletic", "bilbao": "athletic", "depor": "deportivo", "celta": "celta", "rayo": "rayo"};

  // ---------- lectura global: cómo esperábamos el partido y cómo fue
  function reading(m, H, A) {
    const out = [], [fh, fa] = m.s, st = m.st, e = m.e, p = m.p;
    const icon = v => v === 2 ? "✓" : v === 1 ? "≈" : "✗";
    if (p && p[0] != null && fh != null) {
      const real = fh > fa ? 0 : fh === fa ? 1 : 2, fav = p.indexOf(Math.max(...p));
      const nm = [H, "el empate", A], pr = p[real];
      let v, t;
      if (real === fav) { v = 2; t = `Dábamos como más probable ${fav === 1 ? "el empate" : "que ganara el " + nm[fav]} (${pct(p[fav])}) y así fue.`; }
      else if (pr >= 0.25) { v = 1; t = `Esperábamos ${fav === 1 ? "un empate" : "que ganara el " + nm[fav]} (${pct(p[fav])}); acabó ${real === 1 ? "en empate" : "ganando el " + nm[real]}, al que dábamos un ${pct(pr)}: resultado posible, no una sorpresa.`; }
      else { v = 0; t = `Sorpresa: esperábamos ${fav === 1 ? "un empate" : "que ganara el " + nm[fav]} (${pct(p[fav])}) y ${real === 1 ? "acabó en empate" : "ganó el " + nm[real]}, al que solo dábamos un ${pct(pr)}.`; }
      out.push({k: "Resultado", v, t});
    }
    if (m.lam && m.lam[0] != null && fh != null) {
      const ex = m.lam[0] + m.lam[1], real = fh + fa, d = real - ex;
      const v = Math.abs(d) <= 1.2 ? 2 : Math.abs(d) <= 2.2 ? 1 : 0;
      out.push({k: "Goles", v, t: `Esperábamos un partido de unos ${d1(ex)} goles (${d1(m.lam[0])}–${d1(m.lam[1])}); hubo ${real}` +
        (v === 2 ? ", en línea con lo previsto." : d > 0 ? ": bastante más abierto de lo previsto." : ": bastante más cerrado de lo previsto.")});
    }
    const sh = (st && st[0] != null && st[1] != null && e[0] != null) ? [e[0] / (e[0] + e[1]), st[0] / Math.max(1, st[0] + st[1])] : null;
    if (sh) {
      const [es, rs] = sh, side = x => x > 0.55 ? H : x < 0.45 ? A : null;
      const same = side(es) === side(rs), d = Math.abs(es - rs);
      const v = same && d < 0.12 ? 2 : (d < 0.2 ? 1 : 0);
      const desc = x => side(x) ? `dominio del ${side(x)} (${Math.round(100 * Math.max(x, 1 - x))}\u202f% de los tiros)` : "un partido repartido";
      out.push({k: "Guion", v, t: `Esperábamos ${desc(es)}; fue ${desc(rs)}: ${st[0]}–${st[1]} en tiros.`});
    }
    const tot = (a, b) => (a == null || b == null) ? null : a + b;
    const cmp = (k, real, ex, more, less, tol) => {
      if (real == null || ex == null) return;
      const d = real - ex, rel = Math.abs(d) / Math.max(ex, 1);
      const v = Math.abs(d) <= tol || rel <= 0.2 ? 2 : rel <= 0.4 ? 1 : 0;
      out.push({k, v, t: `Esperábamos ${d1(ex)}; hubo ${real}` + (v === 2 ? "." : d > 0 ? ` (${more}).` : ` (${less}).`)});
    };
    if (st) {
      cmp("Ocasiones (tiros a puerta)", tot(st[2], st[3]), tot(e[2], e[3]), "más ocasiones claras de lo previsto", "menos ocasiones claras de lo previsto", 1.5);
      cmp("Córners", tot(st[4], st[5]), tot(e[4], e[5]), "más córners de lo previsto", "menos córners de lo previsto", 1.5);
      cmp("Tarjetas", tot(st[6], st[7]), tot(e[6], e[7]), "más bronco de lo previsto", "más limpio de lo previsto", 1.2);
      cmp("Faltas", tot(st[8], st[9]), e[8], "más cortado de lo previsto", "más fluido de lo previsto", 3);
    }
    const score = out.length ? out.reduce((s, x) => s + x.v, 0) / (2 * out.length) : null;
    const verdict = score == null ? "" : `Se cumplieron ${out.filter(x => x.v === 2).length} de ${out.length} puntos de la lectura previa`;
    return {items: out, score, verdict, icon};
  }

  // ---------- render de un partido del archivo
  function pronHtml(m, pn) {
    if (!m.pq || !m.pq.length || !pn) return "";
    const items = m.pq.map(r => { const [g, n, t] = pn[r[0]].split("|");
      return {g, n, t, txt: r[1], p: r[2] / 100, h: r[3], moda: r[4], lo50: r[5], hi50: r[6], real: r[7]}; });
    const valid = items.filter(x => x.h !== 2), ok = valid.filter(x => x.h === 1).length;
    const exp = valid.reduce((s, x) => s + x.p, 0);
    const rng = items.filter(x => x.t === "rango"), rok = rng.filter(x => x.h === 1).length;
    const row = x => `<li class="arq"><span class="${x.h === 2 ? "nd" : x.h ? "res-win" : "res-lose"}">${x.h === 2 ? "·" : x.h ? "✓" : "✗"}</span>
      <div><b>${esc(x.n)}</b>: ${x.t === "rango" ? `lo esperado <b>${x.moda}</b> · lo normal ${x.lo50}–${x.hi50} · margen amplio ${esc(x.txt)}` : esc(x.txt)}
      <span class="nd">(${pct(x.p)})${x.t === "rango" && x.real != null ? ` · hubo <b>${x.real}</b>` : ""}</span></div></li>`;
    const groups = {};
    items.forEach(x => (groups[x.g] = groups[x.g] || []).push(x));
    const body = f => Object.entries(groups).map(([g, xs]) => {
      const ys = xs.filter(x => f === "all" || (f === "ok" ? x.h === 1 : x.h === 0));
      if (!ys.length) return "";
      return `<details${f !== "all" || g === "Goles" || g === "Resultado" ? " open" : ""}><summary>${esc(g)} <span class="nd">${xs.filter(x => x.h === 1).length}/${xs.filter(x => x.h !== 2).length} acertados</span></summary><ul class="news">${ys.map(row).join("")}</ul></details>`;
    }).join("") || `<p class="note">Ninguno en este filtro.</p>`;
    return {head: `<div class="stat-row mini">
        <div class="stat"><span class="v">${ok}/${valid.length}</span><span class="l">pronósticos acertados · esperábamos ${exp.toFixed(0)}${items.length > valid.length ? ` · ${items.length - valid.length} sin dato para resolver` : ""}</span></div>
        <div class="stat"><span class="v">${rok}/${rng.filter(x => x.h !== 2).length}</span><span class="l">estadísticas dentro del margen amplio</span></div></div>`, body, n: items.length};
  }

  // el «Volver» de la ficha del archivo (sin origen, este; con origen lo reescribe show(): LabVuelta)
  const atras = () => INT ? '<a class="back" href="#archivo-sec"><i class="fl">←</i> Archivo</a>' : '<a class="back" href="#inicio"><i class="fl">←</i> Todos los partidos</a>';
  function render(el, mid, m, info, sel, opts = {}, pn = null) {
    const [id, date, season, md, H, A] = info;
    const R = reading(m, H, A), st = m.st || [], e = m.e || [];
    const fmt = (a, b) => (a == null || b == null) ? "–" : `${a} – ${b}`;
    const dec = s => String(s).replace(/(\d)\.(\d)/g, "$1,$2");      // los decimales, con coma
    const fmt1 = (a, b) => (a == null || b == null) ? "–" : dec(`${a.toFixed(1)} – ${b.toFixed(1)}`);
    const rows = m.r.map(([i, p, r]) => ({lab: sel[i][0], grp: sel[i][1], p: p / 100, r}));
    const hit = x => x.r !== 2 && ((x.p >= 0.5 && x.r === 1) || (x.p < 0.5 && x.r === 0));
    const valid = rows.filter(x => x.r !== 2);
    const prob = valid.filter(x => x.p >= 0.5), probOk = prob.filter(x => x.r === 1).length;
    const expOk = prob.reduce((s, x) => s + x.p, 0);
    const surpr = valid.filter(x => x.p < 0.25 && x.r === 1), big = valid.filter(x => x.p >= 0.75 && x.r === 0);
    const buckets = [[0.9, 1.01], [0.75, 0.9], [0.6, 0.75], [0.5, 0.6]].map(([a, b]) => {
      const g = valid.filter(x => x.p >= a && x.p < b);
      return `<tr><td class="l">${Math.round(100 * a)}–${Math.min(100, Math.round(100 * b))}\u202f%</td><td>${g.length}</td><td>${g.filter(x => x.r === 1).length}</td><td>${d1(g.reduce((s, x) => s + x.p, 0))}</td></tr>`;
    }).join("");
    const head = opts.header === false ? "" : `${atras()}
      <div class="dhead"><span class="eyebrow">${fd(date)} · ${esc(season)} · Jornada ${md ?? "–"}${m.ref ? " · " + esc(m.ref) : ""}</span>
      <h2 class="dtitle">${esc(H)} <span class="vs">${fmt(m.s[0], m.s[1])}</span> ${esc(A)}</h2>
      <p class="note">${m.s[2] != null ? `Descanso ${m.s[2]}–${m.s[3]} · ` : ""}${m.src === "live" ? "Pronóstico en vivo, emitido antes del partido." :
        "Simulación: lo que el modelo habría dicho con la información disponible antes del partido (sin cuotas de cierre ni previa del analista)."}
      ${info[8] ? ` <a href="#${slug(mid)}-final">Ver previa, tesis y crónica del analista →</a>` : ""}</p>
      ${m.v ? `<a class="vcard vc-ar" href="${esc(m.v[0])}" target="_blank" rel="noopener"><span class="vc-ph"></span>
        <span class="vc-mk"><em>${esc(H)}</em><b>${m.s[0] ?? "–"}<i></i>${m.s[1] ?? "–"}</b><em>${esc(A)}</em></span>
        <span class="vc-pl"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 4l10 6-10 6z"/></svg></span>
        <span class="vc-tt"><small>${m.v[1] ? "Vídeo oficial" : "Canal oficial"}<span class="vc-cn"> · LaLiga</span></small><b>${m.v[1] ? "Ver el resumen" : "Buscar el resumen"}</b></span>
        <span class="vc-yt"><span class="vc-ytn">YouTube</span> <svg class="vc-sal" viewBox="0 0 20 20" aria-hidden="true"><path d="M8 4H4v12h12v-4M11 3h6v6M17 3l-8 8"/></svg></span></a>` : ""}</div>`;
    el.innerHTML = `${head}
      <div class="dgrid"><div class="dcol">
        <div class="panel"><h3>Cómo esperábamos el partido y cómo fue</h3>
          ${INT && R.verdict ? `<p class="verdict v${R.score >= 0.75 ? 2 : R.score >= 0.5 ? 1 : 0}"><b>${R.verdict}</b> (≈ cuenta como medio punto)</p>` : ""}
          <ul class="reading">${R.items.map(x => `<li class="v${x.v}"><span class="ri">${R.icon(x.v)}</span><div><b>${esc(x.k)}</b><p>${dec(esc(x.t))}</p></div></li>`).join("")}</ul>
          <p class="note">1X2 previo: 1 ${pct(m.p[0])} · X ${pct(m.p[1])} · 2 ${pct(m.p[2])}</p></div>
        <div class="panel"><h3>Lo que pasó frente a lo esperado</h3><div class="tbl-wrap"><table><thead><tr><th class="l"></th><th>Real</th><th>Esperado</th></tr></thead><tbody>
          <tr><td class="l">Goles</td><td>${fmt(m.s[0], m.s[1])}</td><td>${m.lam && m.lam[0] != null ? fmt1(m.lam[0], m.lam[1]) : "–"}</td></tr>
          ${m.pos ? `<tr><td class="l">Posesión</td><td>${fmt(Math.round(m.pos[0]), Math.abs(m.pos[0] + m.pos[1] - 100) < 1.5 ? 100 - Math.round(m.pos[0]) : Math.round(m.pos[1]))}\u202f%</td><td></td></tr>` : ""}
          <tr><td class="l">Tiros</td><td>${fmt(st[0], st[1])}</td><td>${fmt1(e[0], e[1])}</td></tr>
          <tr><td class="l">Tiros a puerta</td><td>${fmt(st[2], st[3])}</td><td>${fmt1(e[2], e[3])}</td></tr>
          <tr><td class="l">Córners</td><td>${fmt(st[4], st[5])}</td><td>${fmt1(e[4], e[5])}</td></tr>
          <tr><td class="l">Tarjetas</td><td>${fmt(st[6], st[7])}</td><td>${fmt1(e[6], e[7])}</td></tr>
          <tr><td class="l">Faltas</td><td>${fmt(st[8], st[9])}</td><td>${e[8] != null ? dec(e[8].toFixed(1)) + " en total" : "–"}</td></tr>
        </tbody></table></div></div>
      </div>${INT ? `<div class="dcol">
        ${(() => { const P = pronHtml(m, pn); return P ? `<div class="panel"><h3>Los ${P.n} pronósticos</h3>${P.head}
          <div class="pf pq-f" role="group" aria-label="Filtrar pronósticos">${[["all", "Todos"], ["ok", "Acertados"], ["ko", "Fallados"]].map(([k, l], i) =>
            `<button type="button" data-f="${k}" aria-pressed="${i === 0}">${l}</button>`).join("")}</div>
          <div class="pql">${P.body("all")}</div>
          <p class="note">Una predicción por estadística (su rango) y por mercado (su opción más probable). El «margen amplio» es el rango con ~80-90 % de probabilidad; «lo normal», el 50 % central.</p></div>` : ""; })()}
        <details class="panel"><summary>Las ${valid.length} selecciones sueltas (cada línea por separado)</summary>
          <div class="stat-row mini">
            <div class="stat"><span class="v">${probOk}/${prob.length}</span><span class="l">de lo que dábamos como probable (≥50%) se cumplió · esperábamos ${expOk.toFixed(0)}</span></div>
            <div class="stat"><span class="v">${surpr.length}</span><span class="l">sorpresas (le dábamos menos del 25% y pasó)</span></div>
            <div class="stat"><span class="v">${big.length}</span><span class="l">fallos gordos (más del 75% y no pasó)</span></div>
          </div>
          <div class="tbl-wrap"><table><thead><tr><th class="l">Prob.</th><th>Total</th><th>Pasaron</th><th>Esperadas</th></tr></thead><tbody>${buckets}</tbody></table></div>
          <div class="pf" role="group" aria-label="Filtrar predicciones">
            ${[["all", "Todas"], ["ok", "Acertadas"], ["ko", "Falladas"], ["sur", "Sorpresas"], ["big", "Fallos gordos"]].map(([k, l], i) =>
              `<button type="button" data-f="${k}" aria-pressed="${i === 0}">${l}</button>`).join("")}
          </div>
          <div class="pl"></div>
        </details>
      </div>` : ""}</div>`;
    const list = el.querySelector(".pl");
    if (!list) return;
    const draw = f => {
      const keep = x => f === "all" ? true : f === "ok" ? hit(x) : f === "ko" ? (x.r !== 2 && !hit(x)) :
        f === "sur" ? (x.p < 0.25 && x.r === 1) : (x.p >= 0.75 && x.r === 0);
      const groups = {};
      rows.filter(keep).forEach(x => (groups[x.grp] = groups[x.grp] || []).push(x));
      const names = Object.keys(groups);
      list.innerHTML = names.length ? names.map(g => {
        const xs = groups[g].sort((a, b) => b.p - a.p), ok = xs.filter(hit).length;
        return `<details${f !== "all" ? " open" : ""}><summary>${esc(g)} <span class="nd">${ok}/${xs.filter(x => x.r !== 2).length} acertadas</span></summary><ul class="news">` +
          xs.map(x => `<li><span class="${x.r === 2 ? "nd" : hit(x) ? "res-win" : "res-lose"}">${x.r === 2 ? "↺" : hit(x) ? "✓" : "✗"}</span> ${esc(x.lab)} ` +
            `<span class="nd">(${pct(x.p)} · ${x.r === 1 ? "pasó" : x.r === 0 ? "no pasó" : "nula"})</span></li>`).join("") + `</ul></details>`;
      }).join("") : `<p class="note">Ninguna en este filtro.</p>`;
    };
    el.querySelectorAll(".pf:not(.pq-f) button").forEach(b => b.addEventListener("click", () => {
      el.querySelectorAll(".pf:not(.pq-f) button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); draw(b.dataset.f); }));
    const P = pronHtml(m, pn), pql = el.querySelector(".pql");
    if (P && pql) el.querySelectorAll(".pq-f button").forEach(b => b.addEventListener("click", () => {
      el.querySelectorAll(".pq-f button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); pql.innerHTML = P.body(b.dataset.f); }));
    draw("all");
  }

  async function open(mid, el, opts) {
    const turno = el._t = (el._t || 0) + 1;   // si mientras carga se abre otra cosa, esta ya no pinta (22/12/2026)
    el.innerHTML = `<p class="note">Cargando…</p>`;
    const aviso = txt => { el.innerHTML = `${opts.header === false ? "" : atras()}<p class="note">${txt}</p>`; if (window.LabVuelta) window.LabVuelta(el); };
    try {
      const idx = await load("indice"), info = idx.m.find(x => x[0] === mid);
      if (!info) { aviso("Partido no encontrado en el archivo."); return; }
      const season = await load(info[2]), m = season[mid];
      if (el._t !== turno) return;
      if (!m) { aviso("Este partido aún no tiene predicciones liquidadas."); return; }
      render(el, mid, m, info, idx.sel, opts, idx.pn);
      if (window.LabVuelta) window.LabVuelta(el);
    } catch (err) {
      aviso(`No se pudo cargar el archivo (${esc(err.message || err)}).`);
    }
  }
  window.LabArchive = {open};

  // ---------- buscador
  const q = document.getElementById("arch-q"), ss = document.getElementById("arch-season"), list = document.getElementById("arch-list");
  if (!q) return;
  let idx = null;
  const ensure = async () => { if (!idx) { list.innerHTML = `<p class="note">Cargando archivo…</p>`; idx = await load("indice"); fill(); } return idx; };
  const fill = () => {
    if (ss.options.length > 1) return;
    [...new Set(idx.m.map(x => x[2]))].forEach(s => { const o = document.createElement("option"); o.value = s; o.textContent = s; ss.appendChild(o); });
  };
  const search = async () => {
    await ensure().catch(err => { list.innerHTML = `<p class="note">No se pudo cargar el archivo (${esc(err.message)}).</p>`; });
    if (!idx) return;
    const words = norm(q.value).split(/\s+/).filter(Boolean).map(w => ALIAS[w] || w);
    const season = ss.value;
    let res = idx.m.filter(x => (!season || x[2] === season) &&
      words.every(w => norm(x[4]).includes(w) || norm(x[5]).includes(w) || x[1].includes(w) || fd(x[1]).includes(w)));
    const n = res.length; res = res.slice(0, 60);
    list.innerHTML = res.length ? res.map(x => `<a class="mrow done" href="#a/${encodeURIComponent(x[0])}">
      <span class="mt">${fd(x[1]).slice(0, 5)}<small>${x[1].slice(0, 4)} · J${x[3] ?? "–"}</small></span>
      <span class="mteams"><b>${esc(x[4])}</b><b>${esc(x[5])}</b></span>
      <span class="mscore">${x[6] ?? "–"}-${x[7] ?? "–"}</span>
      <span class="mpick"><span class="rk">${x[8] ? "Pronóstico en vivo y previa" : "Simulación previa al partido"}</span></span>
      <span class="mgo" aria-hidden="true">›</span></a>`).join("") + (n > 60 ? `<p class="note">${n} partidos: se muestran los 60 más recientes. Afina la búsqueda.</p>` : "")
      : `<p class="note">Ningún partido coincide.</p>`;
  };
  let t = null;
  q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(search, 200); });
  q.addEventListener("focus", () => ensure().catch(() => {}), {once: true});
  ss.addEventListener("change", search);
})();
</script>
