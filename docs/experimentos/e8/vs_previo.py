"""¿El once probable de PitchAPI es el once del partido anterior? (python -I)"""
import json,sys,glob
B=sys.argv[1]
def lu(f): return json.load(open(f))['data']
snaps={}
for f in sorted(glob.glob(f'{B}/datos/recolector/2026-*/*.json')):
    r=json.load(open(f)); snaps.setdefault(r['partido']['id'],[]).append(r)
for line in open(f'{B}/datos/sondeo/previos.txt'):
    w=line.split(); mid,side,tid,pid=w[0],w[1],w[2],w[-2]
    s=snaps[mid][0]['respuesta']['data']; sd='home' if side=='home_team' else 'away'
    pred={p['player_id'] for p in s[sd]['starters']}
    P=lu(f'{B}/datos/sondeo/prev_{pid}.json')
    psd='home' if P['home_team']['id']==tid else 'away'
    last={p['player_id'] for p in P[psd]['starters']}
    print(mid, ' '.join(w[3:-2]), s[sd]['lineup_type'], s[sd]['formation'], '| previo', pid, P[psd]['formation'], '| coinciden', len(pred&last),'de 11')
