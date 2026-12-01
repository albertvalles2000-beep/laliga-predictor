<script>
(() => {
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const pct = p => p == null ? "–" : p >= .85 ? "casi seguro" : p >= .7 ? "muy probable" : p >= .55 ? "probable" : p >= .45 ? "igualado" : p >= .3 ? "poco probable" : p >= .15 ? "improbable" : "muy improbable";
  const lvl = p => p == null ? "" : p >= .55 ? "alta" : p >= .3 ? "media" : "baja";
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
      ${["1", "X", "2"].map((k, j) => `<td><button type="button" class="qb" data-i="${i}" data-k="${k}" aria-pressed="false">${k}<small>${lvl(r.p ? r.p[j] : null)}</small></button></td>`).join("")}
      <td class="qres" data-i="${i}"></td></tr>`).join("");
    const pl = D.rows[14];
    const plBox = form.querySelector(".q-pleno");
    if (pl && plBox) {
      const opt = ["", "0", "1", "2", "M"].map(v => `<option value="${v}">${v || "–"}</option>`).join("");
      plBox.innerHTML = `<b>Pleno al 15</b>: ${esc(pl.local)} <select data-s="h" aria-label="Goles del local">${opt}</select>
        – <select data-s="a" aria-label="Goles del visitante">${opt}</select> ${esc(pl.visitante)}`;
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
      const bets = sel.reduce((t, s) => t * Math.max(1, s.size), 1);
      const contra = rows.map((r, i) => ({r, i, p: ps[i]})).filter(x => x.p != null && x.p < 0.30);
      const dist = valid.length === 14 ? pois(valid) : null;
      const played = rows.filter(r => r.real).length;
      let html = `<div class="stat-row mini">
        <div class="stat"><span class="v">${filled}/14</span><span class="l">partidos marcados · ${bets} apuesta${bets !== 1 ? "s" : ""}</span></div>
        <div class="stat"><span class="v">${Math.round(exp)}</span><span class="l">aciertos que cabe esperar según el análisis</span></div>
        <div class="stat"><span class="v">${dist ? (dist[14] < 0.001 ? "Casi imposible" : dist[14] < 0.01 ? "Muy difícil" : "Difícil") : "–"}</span><span class="l">acertar los 14</span></div></div>`;
      html += contra.length ? `<p class="an-p"><b>Contra el análisis</b> (signos que el análisis veía poco probables): ${contra.map(x => `${x.r.n} ${esc(x.r.local)} (${[...sel[x.i]].join("")}: ${pct(x.p)})`).join(" · ")}.</p>`
        : (filled ? "<p class='an-p'>Ningún signo va claramente contra el análisis.</p>" : "");
      if (played) {
        const res = rows.map((r, i) => ({r, i, hit: r.real && sel[i].size ? sel[i].has(r.real) : null, preal: r.p && r.real ? r.p["1X2".indexOf(r.real)] : null}));
        const hits = res.filter(x => x.hit).length, judged = res.filter(x => x.hit !== null).length;
        const evit = res.filter(x => x.hit === false && x.preal >= 0.40), sorp = res.filter(x => x.hit === false && x.preal != null && x.preal < 0.20);
        const away = res.filter(x => x.hit !== null && ps[x.i] != null && ps[x.i] < 0.35);
        html += `<p class="an-p"><b>${hits} aciertos de ${judged}</b> partidos jugados (lo normal era acertar unos ${Math.round(res.filter(x => x.hit !== null).reduce((t, x) => t + (ps[x.i] || 0), 0))}).</p>
          <p class="an-p">Fallos evitables (salió algo bastante probable que no cubriste): ${evit.map(x => `${x.r.n} ${esc(x.r.local)} (salió ${x.r.real}, ${pct(x.preal)})`).join(" · ") || "ninguno"}.</p>
          <p class="an-p">Sorpresas (salió algo que veíamos improbable): ${sorp.map(x => `${x.r.n} (${x.r.real}, ${pct(x.preal)})`).join(" · ") || "ninguna"}.</p>
          <p class="an-p">Te separaste del análisis (signos que veía poco probables) en ${away.length} partido${away.length !== 1 ? "s" : ""}${away.length ? `: acertaste ${away.filter(x => x.hit).length}` : ""}.</p>`;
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
      if (!db) { msg.textContent = "No se puede guardar desde aquí. Mándame los signos en el chat."; return; }
      const columnas = [sel.map(s => ["1", "X", "2"].filter(k => s.has(k)).join(""))];
      if (columnas[0].some(c => !c)) { msg.textContent = "Faltan partidos por marcar."; return; }
      try {
        await db.collection("quinielas").doc(D.fecha).set({fecha: D.fecha, columnas, pleno: pleno.h && pleno.a ? `${pleno.h}-${pleno.a}` : "", t: new Date().toISOString()});
        msg.textContent = "Guardada. El análisis de arriba es inmediato; tras la jornada añadiré mi comentario.";
      } catch (e) { msg.textContent = "No se pudo guardar. Mándame los signos en el chat."; }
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
    analyse();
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
        .sort((a, b) => String(b.t || "").localeCompare(String(a.t || ""))).slice(0, 5);
      pendientes = all.filter(d => !d.estado).length;
      list.textContent = "";
      all.forEach(d => {
        const row = document.createElement("div"); row.className = "q-up1";
        if (d.kind === "foto" && String(d.url || "").startsWith("/_blob/")) {
          const im = document.createElement("img"); im.src = d.url; im.alt = "Foto del boleto"; im.loading = "lazy"; row.append(im);
        } else { const ic = document.createElement("span"); ic.className = "q-ic"; ic.textContent = "Aa"; row.append(ic); }
        const tx = document.createElement("div"), b = document.createElement("b"), sm = document.createElement("small");
        b.textContent = (d.kind === "foto" ? "Foto del boleto" : "Signos en texto") + " · " + fmt(d.t);
        sm.textContent = d.resumen ? d.resumen : (d.estado ? "" : (pulsado() ? "Leyendo… aparecerá aquí en unos minutos." :
          (mcp ? "Subido. Pulsa «Leer mi boleto ahora» o espera a la próxima revisión." : "Subido ✓. Se lee en la próxima revisión automática (cada 2 horas).")));
        tx.append(b, sm); row.append(tx);
        const st = document.createElement("span");
        st.className = "q-st " + (d.estado === "leida" ? "ok" : d.estado === "error" ? "err" : "pend");
        st.textContent = d.estado === "leida" ? "Leído ✓" : d.estado === "error" ? "Revisar" : "Pendiente";
        row.append(st); list.append(row);
      });
      if (readBtn) {
        readBtn.hidden = !(mcp && pendientes);
        readBtn.disabled = !!pulsado();
        readBtn.textContent = pulsado() ? "Leyendo tu boleto…" : "Leer mi boleto ahora";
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
        m.textContent = "Leyendo tu boleto… en unos minutos aparece aquí como «Leído» y en el boleto de la jornada.";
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
      if (!assets || !db) { m.textContent = "Desde aquí no se puede subir (hace falta ser el dueño de la página). Mándame la foto en el chat."; return; }
      m.textContent = "Subiendo…";
      try {
        const a = await assets.upload(f);
        await db.collection("fotos").add({id: a.id, url: a.url, fecha: (D && D.fecha) || "", t: new Date().toISOString()});
        m.textContent = mcp ? "Foto subida ✓. Ahora pulsa «Leer mi boleto ahora»." : "Foto subida ✓. Se leerá en la próxima revisión (cada 2 horas).";
      } catch (e) { m.textContent = "No se pudo subir. Mándame la foto en el chat."; }
      ev.target.value = "";
    });
    up.querySelector(".q-send").addEventListener("click", async () => {
      const ta = up.querySelector("textarea"), t = ta.value.trim(); if (!t) return;
      await ready;
      if (!db) { m.textContent = "Desde aquí no se puede guardar. Pégamelo en el chat."; return; }
      try { await db.collection("textos").add({texto: t, fecha: (D && D.fecha) || "", t: new Date().toISOString()});
        ta.value = ""; m.textContent = mcp ? "Recibido ✓. Pulsa «Leer mi boleto ahora»." : "Recibido ✓. Se leerá en la próxima revisión (cada 2 horas)."; }
      catch (e) { m.textContent = "No se pudo guardar. Pégamelo en el chat."; }
    });
  }
})();
</script>
