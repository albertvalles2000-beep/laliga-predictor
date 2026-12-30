"""El acabado de la web (26/12/2026, elegido con el boceto delante: «me mola, métele»): la misma web, con otro remate.

Rectas, líneas en lugar de tarjetas, una sola foto limpia por pantalla (nunca con texto encima) y los rótulos pequeños en
letra normal. Nada de sombras que flotan, círculos con escudo, degradados sobre las fotos ni pastillas: «se ve muy IA».
Va al final del cuerpo de cada página (`tema.aplicar`), detrás de los estilos propios de cada bloque, para que mande.
La Quiniela no lo lleva (sus colores oficiales).

`CHICOS` y `GRANDES` son los rótulos pequeños que iban en mayúsculas separadas: pasan a letra normal; los de menos de
12,5 px suben a 13 (en minúscula ocupan lo mismo). Un rótulo nuevo se escribe ya así y no hace falta apuntarlo.
"""
CHICOS = """.ab-ch>span, .af-cn, .af-gr>th, .af-lead>h4, .af-md, .af-nb>small, .af-sub, .af-tg, .bj-lg, .bjap>small, .bjv>small,
.cd-k, .chip, .cj-bar>small, .cj-h, .cj-sm>span, .cj-tag, .cj-wv>b, .cmp-r>small, .cp-c, .cpa-go, .cpl-tras,
.cut>span, .dl-r, .ee-c3-l, .ee-c3-l>em, .ee-c3>small, .ee-mo-l, .ek-c, .eqc-seg>button, .es-pp>span, .es-tag,
.eyebrow, .fc-club>em, .fc-tag, .fd-bl>h4, .fd-lados>span, .fe-st-s>h5, .fh-cd, .fh-derbi, .fh-fin, .fh-j, .fh-p>em,
.gl-k, .gl-n>small, .go-tab, .go-tab>i, .gr-h>span, .grp, .gs-more, .h2x-cr, .h2x-s>span, .hjb-b3>span, .hjb-hb>small,
.hjb-k, .hjb-ph>h5, .ho-g, .hs-cx-d>small, .hs-ft>small, .hs-mr>small, .hs-tk-a>span, .hs-tk-s>span, .hs-tk-t,
.ix-nav>button, .j5-go, .j5-tt>span, .jnow, .jx-gk-t, .jx-kt, .jx-per>h4, .kp-l, .lc-k>span, .lc-p>h5, .lc-rl,
.lc-tk-t, .lcl-x>span, .ld-t>small, .ld-v>small, .ldr-more, .lx-base, .lx-tag, .mjp-tx>small, .mk-cap, .mk-chip,
.mk-group>h4, .mk-hh, .mk-o>small, .mk-ver, .more, .more>span, .mq-tit, .mv-i>th, .nw-t, .nwm-c, .ph-lab>span,
.pj-lab, .pk-m>small, .pk-todas, .pl-bj-t, .pn-e, .pq-br>small, .pq-lab, .pq-t, .pq-tg, .pz-h>span, .q-lnk, .qt-bj,
.qt-d>b, .qt-h>span, .qt-k, .qt-v>small, .quin-h>span, .rc-cu, .rc-mi>summary, .rc-mt>b, .rc-o, .rc-t, .rcd-k,
.rng>span, .sc-cat, .st-pl-tx>small, .tb-hd>span, .tl-b, .tm-nx-l, .tz-lc, .tz-ll, .vc-cn, .vc-tt>small, .vc-ytn,
.vst-k, .xg-k"""
GRANDES = """.af-sel>button, .an-h, .cl-tabs>button, .cpa-b>button, .cr-fl, .dl-h>b, .eq-lk, .eqc-chips>button, .fe-st-btn,
.ho-seg>button, .hs-go, .j5k-d>small, .jf-h, .just>span, .jx-e>b, .lgb>h3, .lu-cb-t, .lx-vg>b, .mk-sub, .pgo, .pk-btn,
.qt-tab, .quin-f>span, .re-c, .rg-ma, .rg-me, .seg-tabs>button, .st-nav>a, .st-q>button, .tx-btn"""

CSS_ACABADO = """
/* ---- acabado (26/12/2026, futbol/acabado.py) ---- */
:root { --fondo: #dde5ec; --raya: #d5dee6; }
html { background: var(--fondo) !important; }
html body :is(CHICOS) { text-transform: none !important; letter-spacing: 0 !important; font-size: 13px !important; }
html body :is(.lgx-l, .pc-leg span, GRANDES), html body th { text-transform: none !important; letter-spacing: 0 !important; }
html body :is(.cm-gp h4, .tk-tp, .jp-eq a, .jp-eq span, .jp-ch span, .jp-nt span, .j30-lab, .j30-u, .jp-k1 span, .jp-mf, .jp-tag, .jp-rc-y span, .fd-socio small, .fd-sqr span, .fd-lh div, .fd-tg, .fe-vs-r small, .en-h4, .ch, .tm-c .m,
  .j5-l span, .j5-l b, .potd .pl, .rc.up h5, .rc.dn h5, .eqc-lider small, .eqc-lider .v span, .pc-tv em, .fxs .tm.pc, div.h > :is(.nm, em, .c), a.hl span, .nw) { text-transform: none !important; letter-spacing: 0 !important; }
html body :is(.jp-eq a, .jp-eq span) { font-size: 15px !important; } html body :is(.jp-ch span, .j30-lab, .jp-k1 span, .jp-mf, .fd-socio small, .en-h4, .potd .pl, .rc.up h5, .rc.dn h5) { font-size: 13px !important; }
html body :is(.ph-pl small, .ph-pr small, .ph-lab span, .st-pl-tx small) { text-transform: none !important; letter-spacing: 0 !important; font-size: 13px !important; }
/* sin sombras que floten */
html body :is(.panel, .box, .mc, .cd, .tb, .gsb, .gl, .ph-hero, .ptpick, .quin, .jf, .bj-c, .tile, .mv-i, .j5k, .potd, .st-pl, .tu-sel, .tu-on, .tu-eqv, .st-nav, .rcd-c, .axc, .fc-card, .tm-c,
  .tm-h, .pl-in, .pl-bj, .tx-muro-list, .tx-fold-b, .lc-box, .ix-w, .mjp, .vcard, .es-c, .cj-ch, .cj-dms, .kp, .kp1, .dl-card, .af-lead, .apm, .rc-r, .rc-card, .pq-idea, .pq-card, .pq-tor,
  .sc-card, .combo, .cm-ch, .cm-pa, .mk-sbox, .qt-card, .qt-heir, .ee-mo, .verdict, .pz-m, .fe-st-ph, .ld-cr, .ct-cara) { box-shadow: none !important; }
html body :is(.es-grid .es-c, .en-k4 div, .ee-mos .ee-mo, .jp-h, .jp-ph, .jp-nav, .jp-rc-c, .lc-box) { box-shadow: none !important; }
/* títulos sueltos */
html body .pt-h { font-size: 40px !important; line-height: 1 !important; margin: 0 0 16px !important; } html body .pt-h::after { display: none !important; }

/* ---- Portada ---- */
html body .lgsel { gap: 0; }
html body .lgsel button { border: 0 !important; border-right: 1px solid var(--fondo) !important; padding: 14px 20px 12px !important; transform: none !important; background: #fff; box-shadow: none; }
html body .lgsel button[aria-pressed="true"] { background: #12263a !important; box-shadow: inset 0 -5px 0 #f0b23e !important; }
/* el próximo partido: los nombres y la cuenta atrás sobre azul liso, y al lado la foto de su estadio cortada en diagonal */
html body .cd { position: relative; display: grid; grid-template-columns: minmax(0, 1fr); align-content: space-between; gap: 26px !important; min-height: 330px; padding: 30px 54% 28px 34px !important;
  background: #12263a !important; border: 0 !important; overflow: hidden; transform: none !important; }
html body .cd[hidden] { display: none; }
html body .cd.sf { padding-right: 34px !important; min-height: 0; }
.cd-ph { position: absolute; inset: 0 0 0 auto; width: 57%; background: var(--ft) var(--bp, center) / var(--bs, cover) no-repeat; clip-path: polygon(15% 0, 100% 0, 100% 100%, 0 100%); transition: opacity .2s; }
.cd:not(.sf)::after { content: ""; position: absolute; inset: 0 0 0 auto; width: 57%; background: #f0b23e; clip-path: polygon(14.2% 0, 15.2% 0, 1% 100%, 0 100%); }
html body .cd-k { font: 600 17px var(--body) !important; } html body .cd-k::before { display: none; }
html body .cd-b { gap: 12px !important; }
html body .cd-m { display: grid !important; grid-template-columns: 54px auto; justify-content: start; gap: 16px !important; font-size: 56px !important; line-height: 1 !important; }
html body .cd-m > i { display: none; } html body .cd-m > .crl:last-child, html body .cd-m > .cr:last-child { grid-column: 1; grid-row: 2; }
html body .cd-m .cr { width: 54px !important; height: 54px !important; --s: 54px !important; filter: none !important; transform: none !important; }
html body .cd-w { font-size: 17px !important; color: #dbe3ec !important; }
html body .cd-t { gap: 26px !important; }
html body .cd-t span { min-width: 0 !important; padding: 0 !important; background: none !important; border: 0 !important; justify-items: start !important; }
html body .cd-t b { font-size: 40px !important; text-shadow: none !important; } html body .cd-t b i { background: none !important; box-shadow: none !important; border: 0 !important; }
html body .cd-t b i::before, html body .cd-t b i::after { display: none !important; }
html body .cd-t small { font: 500 14px var(--body) !important; color: #b9c6d3 !important; text-transform: none; letter-spacing: 0; }
/* próximos partidos: una sola hoja con líneas; arriba la hora, un equipo debajo del otro y su porcentaje al lado */
html body .pgrid { gap: 0 !important; background: #fff; }
html body .pgrid .mc { display: block !important; padding: 20px !important; background: #fff; border: 0 !important; border-right: 1px solid var(--raya) !important; border-bottom: 1px solid var(--raya) !important; transform: none !important; }
html body .pgrid .mc:hover { background: #f3f6f9; }
html body .mc .mc-top { display: flex; flex-wrap: nowrap; align-items: baseline; min-height: 0 !important; padding: 0 0 12px !important; margin: 0 0 14px; background: none !important; color: #12263a !important; border-bottom: 3px solid #12263a; }
html body .mc .mc-top > span:first-child { flex: 1 1 0 !important; display: flex; align-items: baseline; justify-content: space-between; gap: 8px; min-width: 0; overflow: hidden; white-space: nowrap; font: 500 14.5px var(--body) !important; letter-spacing: 0; text-transform: none; }
.mc-h { font: 400 30px/1 var(--titular); }
html body .mc .mc-top .dl { color: #505c69; }
html body .mc .mc-o { transform: none; font: 700 12.5px var(--body); letter-spacing: 0; text-transform: none; }
html body .mc .mc-b, html body .mc .mc-t, html body .mc .mc-p { display: contents; }
html body .mc .mc-g { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 12px 10px; align-items: center; }
html body .mc .mc-t em { display: none; }
html body .mc .mc-t > span { grid-column: 1; display: grid; grid-template-columns: 34px minmax(0, 1fr); gap: 11px; align-items: center; justify-items: start; }
html body .mc .mc-t > span:first-child { grid-row: 1; } html body .mc .mc-t > span:last-child { grid-row: 2; }
html body .mc .mc-t .crx, html body .mc .mc-t .cr { --s: 34px !important; width: 34px !important; height: 34px !important; transform: none !important; }
html body .mc .mc-t b { font: 400 21px/1.15 var(--titular) !important; letter-spacing: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
html body .mc .mc-p > span { grid-column: 2; display: block; text-align: right; }
html body .mc .mc-p > span:first-child { grid-row: 1; } html body .mc .mc-p > span:last-child { grid-row: 2; }
html body .mc .mc-p > span:nth-child(2) { grid-column: 1 / -1; grid-row: 3; display: flex; justify-content: space-between; align-items: center; padding-left: 45px; }
html body .mc .mc-p small { font: 400 15px var(--body) !important; color: #505c69; text-transform: none; letter-spacing: 0; }
html body .mc .mc-p .pc { font: 400 20px/1 var(--titular) !important; color: #6b7785 !important; padding: 0 !important; background: none !important; box-shadow: none !important; font-variant-numeric: tabular-nums; }
html body .mc .mc-p > span:nth-child(2) .pc { font-size: 17px !important; }
html body .mc .mc-p .pc.fav { color: #12263a !important; box-shadow: 0 4px 0 #f0b23e !important; }
html body .mc .mc-p > span:nth-child(2) .pc.fav { font-size: 20px !important; }
.mc-pie { display: flex; flex-wrap: wrap; gap: 2px 10px; margin-top: 14px; font: 500 13.5px var(--body); color: #505c69; } .mc-pie .mc-tv { font: 700 13.5px var(--body); color: #12263a; }
.mc.fin .mc-pie .mc-tv { display: none; }
/* goleador */
html body .gsb { border-top: 0; }
html body .gl { background: #12263a !important; padding: 26px 34px !important; grid-template-columns: auto minmax(0, 1fr) auto; gap: 30px; }
html body .gl .wm { opacity: 1 !important; position: static !important; transform: none !important; width: 96px !important; height: 96px !important; --s: 96px !important; order: 3; }
html body .gl-n { grid-column: 1; grid-row: 1; font: 400 118px/.92 var(--titular) !important; text-shadow: none !important; } html body .gl-p { grid-row: 1; }
html body .gl-n small { font: 500 16px var(--body) !important; opacity: 1; }
html body .gl-p b { font-size: 44px !important; line-height: 1.1 !important; text-shadow: none !important; } html body .gl-p small, html body .gl-t, html body .gl-k { font-size: 16px !important; opacity: 1 !important; }
/* partido de la jornada: la foto limpia arriba y los nombres sobre azul liso */
html body .ph-ov { background: linear-gradient(0deg, #12263a 0 var(--az, 292px), transparent var(--az, 292px)) !important; }
html body .ph-ov b, html body .ph-ov .ph-t .cr { text-shadow: none !important; filter: none !important; } html body .ph-lab { background: #12263a !important; }
html body .ph-img.ft::after { display: none !important; }
@media (min-width: 861px) {   /* en Jornada el bloque es bajo: la foto al lado, con el mismo corte que el próximo partido */
  html body .jd .ph-img.ft { background: #1b3550; min-height: 340px; } html body .jd .ph-lab { background: none !important; } html body .jd .ph-ov { background: none !important; padding: 24px 28px 46px !important; } html body .jd .ph-st { left: 28px; bottom: 16px; font: 500 14px var(--body); text-transform: none; letter-spacing: 0; color: #c9d6e2; }
  html body .jd .ph-img.ft::before { inset: 0 0 0 auto; width: 52%; background-size: var(--bsm, cover); background-position: var(--bpm, center); clip-path: polygon(15% 0, 100% 0, 100% 100%, 0 100%); }
  html body .jd .ph-img.ft::after { display: block !important; inset: 0 0 0 auto; width: 52%; background: #f0b23e !important; clip-path: polygon(14.2% 0, 15.2% 0, 1% 100%, 0 100%); z-index: -1; }
  html body .jd .ph-hero { border-bottom: 0 !important; } html body .jd .ph-ov > .ph-pr { width: 46%; min-width: 0; } html body .jd .ph-t b { font-size: clamp(26px, 3vw, 40px) !important; } html body .jd .ph-lab { max-width: 50%; }
}
@media (max-width: 860px) {   /* en el móvil, la foto encima con el corte en diagonal y todo el texto debajo */
  html body .ph-img.ft { background: #12263a; min-height: 0; } html body .jd .ph-img.ft { background: #1b3550; } html body .ph-img.ft .ph-ov { background: none !important; padding: 194px 18px 24px !important; }
  html body .ph-img.ft::before { inset: 0 0 auto; height: 184px; background-size: var(--bs, cover); background-position: var(--bp, center); clip-path: polygon(0 0, 100% 0, 100% 82%, 0 100%); }
  html body .ph-img.ft::after { display: block !important; inset: 0 0 auto; height: 184px; background: #f0b23e !important; clip-path: polygon(0 97%, 100% 79%, 100% 82%, 0 100%); }
  html body .ph-img.ft .ph-lab { background: none !important; } html body .ph-ov > .ph-pr { width: 100% !important; max-width: none !important; } html body .ph-img.ft .ph-st { display: none; }
}
html body .tb { border-top: 0 !important; }

html body :is(.potd, .ptpick) { background: #1b3550 !important; } html body .ld-top { background: #12263a !important; }
/* ---- Equipos: la foto, limpia ---- */
html body .tm-c .ph::after { display: none; } html body .tm-c .bd > .cr { filter: none; }
/* cabecera de equipo: como la del partido, la foto arriba y los datos debajo sobre azul liso */
html body .tm-h { background: #12263a !important; } html body .tm-h.ft { padding: 262px 30px 26px !important; gap: 22px; } html body .tm-h.ft::before { inset: 0 0 auto; height: 236px; } html body .tm-h.ft::after { display: none; }
html body .tm-h.ft h2, html body .tm-h.ft p { text-shadow: none; } html body .tm-h .tm-meta { font-size: 16px; } html body .tm-h.ft > .crx, html body .tm-h.ft > .cr { --s: 96px !important; width: 96px; height: 96px; filter: none; }
html body .tm-h.ft .tm-nx { background: none; border: 0; border-left: 1px solid #3a536c; padding: 2px 0 2px 24px; } html body .tm-h.ft .tm-nx:hover { background: none; }

/* ---- ficha del partido: la foto limpia arriba y, debajo, el marcador sobre azul liso ---- */
html body .fh { background: #12263a; }
html body .fh-ph { bottom: auto !important; height: 236px; } html body .fh-ph::after { display: none !important; }
html body .fh-in { padding: 254px 34px 30px !important; gap: 16px !important; } html body .fh-row { min-height: 0 !important; }
html body .fh-t { gap: 20px; } html body .fh-t .crx { --s: 104px !important; filter: none !important; }
html body .fh-n b { font-size: 46px !important; text-shadow: none !important; white-space: nowrap; overflow-wrap: normal !important; }
html body .fh-co, html body .fh-ps { font-size: 16px !important; } html body .fh-c small { background: none; font: 500 16px var(--body); }
html body .fh-c .mvs { font-size: 92px; text-shadow: none; } html body .fh-tz, html body .fh-lu { text-shadow: none; font-size: 14px !important; }
html body .fh-j, html body .fh-derbi { background: none !important; color: #f0b23e !important; transform: none !important; padding: 0 !important; font: 600 16px var(--body) !important; }
html body .fh-ic { display: none; }
html body .fh-ph:not(.ft) { display: none; } html body .fh:has(> .fh-ph:not(.ft)) .fh-in { padding-top: 26px !important; }   /* sin foto del estadio: solo el marcador */
html body .lc-hd { background: #12263a !important; } html body .lc-hd::before, html body .lc-hd::after { display: none !important; } html body .lc-cd { text-transform: none; letter-spacing: 0; font-size: 13px; }
html body .fh-bot { grid-template-columns: minmax(0, 1fr) !important; gap: 20px !important; }
/* el 1 X 2, una sola barra: cada parte mide lo que vale */
html body .fh-p3 { display: flex; gap: 4px; } html body .fh-p { flex: var(--w, 1) 1 0; min-width: 104px; background: #2a4764 !important; box-shadow: none !important; padding: 10px 14px 9px !important; }
html body .fh-p, html body .fh-p * { color: #fff !important; } html body .fh-p.fav { background: #f0b23e !important; } html body .fh-p.fav, html body .fh-p.fav * { color: #12263a !important; }
html body .fh-p b { font-size: 36px !important; } html body .fh-p > span { font-size: 15px !important; } html body .fh-p > span .cr { display: none; }
html body .fh-cx { background: none !important; backdrop-filter: none; grid-auto-columns: auto !important; justify-content: start; gap: 40px; } html body .fh-cx > div { border: 0 !important; padding: 0 !important; }
html body .fh-cx .fe-ic { display: none; } html body .fh-cx b { font-size: 22px; } html body .fh-cx small { font-size: 14.5px; }
/* pestañas e índice */
html body .fnav .fmini, html body .an-cab .an-banda { background: #12263a !important; }
html body .fnav { background: #fff !important; } html body .fnav > button { font-size: 17px !important; min-height: 54px; }
html body .ix-w { background: #fff !important; border-top: 1px solid var(--raya); }
html body .ix-nav button { color: #505c69 !important; font: 500 15px var(--body) !important; padding: 0 12px !important; } html body .ix-nav button.on { color: #12263a !important; font-weight: 700 !important; } html body .ix-nav button:hover { background: #f1f4f8; }
html body nav.st-nav { background: #fff; border: 0; } html body nav.st-nav a { color: #505c69 !important; font: 500 15px var(--body); } html body nav.st-nav a:hover { color: #12263a !important; background: #f1f4f8; } html body nav.st-nav a.on { color: #12263a !important; font-weight: 700; }
html body nav.jp-nav { background: #fff !important; border: 0; } html body nav.jp-nav button { color: #505c69 !important; font: 500 15px var(--body) !important; text-transform: none !important; letter-spacing: 0 !important; } html body nav.jp-nav button:hover { color: #12263a !important; background: #f1f4f8; } html body nav.jp-nav button.on { color: #12263a !important; font-weight: 700 !important; }
/* cabecera de jugador: el escudo, sin círculo */
html body header.jp-h, html body .jp-sx, html body .jp-rc-hoy .jp-rc-c, html body .eqc-lider { background: #12263a !important; } html body a.jp-ph { background: none !important; border: 0 !important; border-radius: 0 !important; }
/* bloques */
html body .detail .panel { padding: 26px 28px; } html body .detail .panel > h3:first-child { font-size: 27px !important; margin-bottom: 18px !important; }
html body .rc-r { padding: 16px 0 16px 18px !important; } html body .rc-r > b { font-size: 22px; } html body .rc-done .rc-cu b { font-size: 26px !important; }
html body .bjc { background: none !important; padding: 13px 0 !important; border-bottom: 1px solid var(--raya); } html body .bjc:last-child { border-bottom: 0; }
html body .bjv { background: none !important; box-shadow: none !important; border: 0 !important; padding: 0 !important; display: flex !important; gap: 6px; align-items: baseline; margin-top: 5px; } html body .bjv small { font-size: 13.5px !important; } html body .bjv b { font-size: 14.5px !important; }
html body .ejh-l { gap: 0 !important; } html body .ejh-l li { background: none !important; border: 0 !important; border-bottom: 1px solid var(--raya) !important; padding: 14px 0 !important; } html body .ejh-l li:last-child { border-bottom: 0 !important; } html body .ejh-l p { font-size: 16.5px !important; }

/* ---- Jornada: filas más altas y los porcentajes como cifras ---- */
html body .fxs > .fx .tq > .cr { width: 40px !important; height: 40px !important; --s: 40px !important; } html body .fxs > .fx .nm b { font-size: 21px; }
html body .fxs > .fx .tm { font: 400 21px var(--titular); background: none; } html body .fxs > .fx .tm.pc { font: 500 14px var(--body); } html body .fxs > .fx .ox { gap: 12px; }
html body .fxs > .fx .ox .o { font: 400 19px/1.1 var(--titular); background: none !important; color: #6b7785; padding: 4px 0 7px; box-shadow: none; } html body .fxs > .fx .ox .o small { font-size: 12px; }
html body .fxs > .fx .ox .o.on { color: #12263a; box-shadow: inset 0 -4px 0 #f0b23e !important; } html body .fxs > .fx .ox .o.on small { color: #12263a; }
@media (min-width: 761px) { html body .fxs > .fx { min-height: 78px !important; grid-template-columns: 74px minmax(0, 1fr) 190px minmax(0, 1fr) !important; } }

@media (max-width: 1100px) { html body .fh-n b { font-size: 34px !important; } html body .fh-t .crx { --s: 84px !important; } html body .fh-c .mvs { font-size: 72px; } }
@media (max-width: 760px) {
  html body .mc .dl .dlg { display: none; } html body .mc .dl .dsh { display: inline; }
  html body .pt-h { font-size: 32px !important; } html body .lgsel button { padding: 11px 12px 9px !important; }
  html body .cd { padding: 236px 20px 24px !important; min-height: 0; gap: 20px !important; } html body .cd.sf { padding: 24px 20px !important; }
  .cd-ph { width: 100%; bottom: auto; height: 222px; background-size: var(--bsm, cover); background-position: var(--bpm, center); clip-path: polygon(0 0, 100% 0, 100% 82%, 0 100%); }
  .cd:not(.sf)::after { width: 100%; bottom: auto; height: 222px; clip-path: polygon(0 97.5%, 100% 79.5%, 100% 82%, 0 100%); }
  html body .cd-m { font-size: 46px !important; grid-template-columns: 46px auto; } html body .cd-m .cr { width: 46px !important; height: 46px !important; --s: 46px !important; }
  html body .cd-t { justify-content: space-between; gap: 10px !important; } html body .cd-t span { flex: none !important; } html body .cd-t b { font-size: 36px !important; }
  html body .gl { padding: 20px !important; gap: 16px; } html body .gl-n { font-size: 84px !important; } html body .gl-p b { font-size: 30px !important; } html body .gl .wm { display: none; }
  html body .ph-st { display: none; }
  html body .tm-h.ft { padding: 196px 16px 20px !important; gap: 14px; } html body .tm-h.ft::before { height: 178px; } html body .tm-h.ft > .crx, html body .tm-h.ft > .cr { --s: 72px !important; width: 72px; height: 72px; } html body .tm-h.ft .tm-nx { border-left: 0; border-top: 1px solid #3a536c; padding: 14px 0 0; }
  html body .fh-ph { height: 196px; } html body .fh-in { padding: 208px 16px 44px !important; } html body .fh-t { gap: 8px; } html body .fh-t .crx { --s: 76px !important; }
  html body .fh-n b { font-size: 26px !important; } html body .fh-c .mvs { font-size: 50px; } html body .fh-c small { max-width: 130px; font-size: 12px !important; } html body .fh-tz { font-size: 12px !important; }
  html body .fh-top { gap: 4px 14px; } html body .fh-j, html body .fh-derbi { font-size: 14px !important; }
  html body .fh-p { min-width: 74px; padding: 8px 10px !important; } html body .fh-p b { font-size: 28px !important; } html body .fh-p > span { font-size: 13px !important; }
  html body .fh-cx { gap: 22px; } html body .fh-cx > div { align-items: start; text-align: left; } html body .fh-cx b { font-size: 18px; } html body .fh-cx small { font-size: 12.5px; }
  html body .fnav > button { font-size: 15px !important; } html body .detail .panel { padding: 20px 18px; }
  html body .fxs > .fx .tq > .cr { width: 28px !important; height: 28px !important; --s: 28px !important; } html body .fxs > .fx .nm b, html body .fxs > .fx .tm { font-size: 16px; } html body .fxs > .fx .ox .o { font-size: 17px; }
}
/* ---- segunda pasada (26/12/2026): lo que quedaba con sombra, en mayúsculas pequeñas o a media anchura ---- */
html body :is(.pj-grid .pj, .pl-in .pgrid .mc, .mc-p em.pc.fav, li a > span.pj, .en-ps .en-p, .lab-sh, .eqc-ctrls .eqc-seg button, .ld-grid .ld, .cp-g .cp, .how > div, .ill .n, .lf-idl, .vcard .vc-pl, .pc-pitch, .pc-ig, .pz-b, .fut-n) { box-shadow: none !important; }
html body .pj-grid { gap: 0 24px !important; } html body .pj-grid .pj { border: 0 !important; border-top: 1px solid var(--raya) !important; background: none !important; } html body .pj-grid .pj:hover { background: #f1f4f8 !important; }
html body .ld-grid { gap: 0 28px !important; } html body .ld-grid .ld { border: 0 !important; border-top: 1px solid var(--raya) !important; background: none !important; padding-inline: 0 !important; }
html body .cp-g { gap: 0 28px !important; } html body .cp-g .cp { border: 0 !important; border-top: 3px solid #12263a !important; background: none !important; padding-inline: 0 !important; } html body .cp-g .cp.cp-si { border-top-color: #2f7d4f !important; }
html body .tiles .tile { background: #12263a !important; }
html body :is(.fut-ll .fl-r > small, .fe-gb h4, .j5-n small, .bjt h5, .bjt h5 span, .cf small, .ee-k3 small, .jp-sx-k span, .jp-sx-h small, .lf-fo h4, .tx-two h4, .lf-idl small, .arb-h small, .ptpick > .k, .tx .top > div > small, .top > div > small, .arb-e b, .pc-tm b) { text-transform: none !important; letter-spacing: 0 !important; }
html body :is(.fut-ll .fl-r > small, .cf small, .ee-k3 small, .jp-sx-k span, .jp-sx-h small, .lf-idl small, .arb-h small, .ptpick > .k, .top > div > small) { font-size: 13px !important; } html body :is(.fe-gb h4, .bjt h5, .lf-fo h4, .tx-two h4) { font-size: 15px !important; }
html body .detail .note a { color: #12263a; font-weight: 700; text-decoration: none; box-shadow: inset 0 -2px 0 #f0b23e; } html body .detail .note a:hover { background: #fbf0d8; }
html body .lc-rl { position: static !important; display: block; margin-top: 2px; font: 700 13px/1.2 var(--cond, "Roboto Condensed"), sans-serif !important; color: #f0b23e !important; }
html body .tm-sh { text-transform: none !important; letter-spacing: 0 !important; font-size: 15px !important; } html body .jp-nav { -webkit-mask-image: none !important; mask-image: none !important; }
html body .detail :is(.h2x-b, .h2x-bar, .h2x-l) { max-width: none !important; }
@media (min-width: 861px) { html body .detail .fut-bj { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 40px; align-items: start; } .fut-bj > :not(.bjt) { grid-column: 1 / -1; } .fut-bj:not(:has(> .bjt ~ .bjt)) > .bjt { grid-column: 1 / -1; } .fut-bj:not(:has(> .bjt ~ .bjt)) > .bjt > ul { grid-template-columns: 1fr 1fr; gap: 0 40px; }
  .detail[id^="f-"] .ax:has(> .ax-rec) { grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); } .detail[id^="f-"] .ax:has(> .ax-rec) > * { grid-column: 1 / -1; } .detail[id^="f-"] .ax > .axc:has(+ .ax-rec), .detail[id^="f-"] .ax > .ax-rec { grid-column: auto !important; }
  .detail[id^="f-"] .ax > .axc:has(+ .ax-rec) .kp-row { grid-template-columns: 1fr 1fr !important; } }
@media (max-width: 760px) { html body .mban .mc > :last-child { max-width: 112px; margin-inline: auto; white-space: normal; text-align: center; } html body .fh-n b { white-space: normal; font-size: clamp(20px, 6.4vw, 26px) !important; } }
/* ---- tableta (30/12/2026): «Cómo llegan» sin cajas estrujadas ni rivales cortados, los dos equipos a la misma altura y
   las cinco barras de la ficha de equipo en una fila ---- */
@media (min-width: 761px) {
  html body .ax-hero .kp-row:has(> :nth-child(5):last-child) { grid-template-columns: repeat(5, minmax(0, 1fr)) !important; }
  html body .ax-hero .kp-row:has(> :nth-child(5):last-child) > * { grid-column: auto !important; }
}
@media (min-width: 761px) and (max-width: 1060px) {
  html body .estado .es-t { grid-template-columns: minmax(0, 1fr) minmax(0, 2.1fr); }
  html body .estado .es-e { flex-wrap: wrap; justify-content: center; align-content: center; text-align: center; }
  html body .es-l li { grid-template-columns: 20px 14px 60px minmax(0, 1fr) 36px 34px !important; column-gap: 6px !important; }
  html body .es-l .ek-c { font-size: 12px; hyphens: none; }
  html body .ld-grid:has(> :nth-child(4):last-child) { grid-template-columns: 1fr 1fr; }
  html body .ax .es-grid:has(> :nth-child(3):last-child) { grid-template-columns: repeat(3, minmax(0, 1fr)) !important; }
  html body .fh-row { align-items: start !important; } html body .fh-t { align-items: flex-start !important; }
}
html body .ph-mid::before { text-shadow: none !important; }
/* sombras que quedaban, y el subrayado de los nombres en ámbar como en el resto de textos */
html body :is(.fh-in, .fh-in *) { text-shadow: none !important; }
html body .ax .cx-c { box-shadow: inset 4px 0 0 var(--accent, #f0b23e) !important; } html body .ax .lx-chip { box-shadow: inset 3px 0 0 #f0b23e !important; }
html body .cj-win { box-shadow: inset 4px 0 0 #f0b23e !important; } html body :is(.ax-fallar, .cj-pin, .pq-tg.l) { box-shadow: none !important; }
html body a.eq-lk.af-k { text-decoration-color: #f0b23e !important; text-decoration-thickness: 2px !important; text-underline-offset: 3px; }
@media (max-width: 400px) { html body .mc .mc-t b { white-space: normal !important; line-height: 1.05 !important; font-size: 19px !important; }
  html body li a > .tn > span { white-space: normal !important; line-height: 1.1; } }   /* «Real Sociedad» entero en el móvil */
/* cabecera del partido: la fecha no pisa los nombres largos, y el árbitro solo, a la izquierda como el resto */
html body .fh-bot.solo .fh-cx { justify-self: start !important; }
@media (min-width: 761px) and (max-width: 1060px) {
  html body .fh-c small { max-width: 172px; white-space: normal; text-align: center; line-height: 1.3; }
  html body .fh-t > .cr, html body .fh-t > .crx { --s: 66px !important; width: 66px !important; height: 66px !important; }
  html body .fh-t { gap: 14px !important; }
}
@media (max-width: 400px) { html body .fh-c small { max-width: 100px !important; } html body .fh-n b { font-size: 22px !important; } }
@media (min-width: 761px) { html body .arb-c:has(> :nth-child(5):last-child) { grid-template-columns: repeat(5, minmax(0, 1fr)) !important; } }
@media (max-width: 400px) { html body .arb-c { grid-template-columns: 1fr 1fr !important; } }
html body .tx-muro-list .nm { justify-items: start !important; } html body .tx-muro-list .nm small { justify-self: start !important; text-align: left; }   /* el club, debajo del nombre y no centrado */
@media (min-width: 761px) and (max-width: 1060px) { html body .rcd-g:has(> :nth-child(4):last-child) { grid-template-columns: 1fr 1fr !important; } }
/* la fila de Jornada en tableta: la de ordenador, en una línea (las áreas del móvil la dejaban amontonada a la izquierda) */
@media (min-width: 761px) and (max-width: 960px) {
  html body .fxs > .fx { grid-template-areas: "tm h m a" !important; row-gap: 0 !important; }
  html body .fxs > .fx .tm { grid-area: tm !important; } html body .fxs > .fx .mid { width: auto; }
  html body .fxs > .fx .tq { flex-direction: row !important; align-items: center; } html body .fxs > .fx .tq.h { justify-content: flex-end; } html body .fxs > .fx .tq.a { justify-content: flex-start; }
  html body .fxs > .fx .tq.h .nm { text-align: right; justify-items: end; align-items: flex-end; } html body .fxs > .fx .tq.a .nm { text-align: left; justify-items: start; align-items: flex-start; }
}
@media (min-width: 761px) and (max-width: 1060px) { html body .fxs > .fx .nm b { font-size: 18px; white-space: normal; line-height: 1.05; } }
""".replace("CHICOS", CHICOS).replace("GRANDES", GRANDES)
