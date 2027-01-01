"""Keep the nets of a seed solution that the solver accepts together.   seedcheck.py LAT.json SOL.json OUT.json
Reads the net order from nets40.txt and writes its work files (_pin_*, _g_*) in the working directory."""
import json,os,subprocess,sys
T=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(T,'../../../tools'))
from safe_paths import checked_path
lat,sol,out=(checked_path(p) for p in sys.argv[1:4]); tag=os.path.basename(lat)
S=json.load(open(sol))['nets']; order=[l.strip() for l in open('nets40.txt') if 'A15' not in l]
ok=[]
for n in order:
    trial=ok+[n]; json.dump({'nets':{k:S[k] for k in trial}},open('_pin_'+tag+'.json','w'))
    r=subprocess.run([T+'/sat/py_sat.sh',T+'/bus/solve_lat.py',lat,'_g_'+tag+'.json','--nets',','.join(trial),'--fix','_pin_'+tag+'.json','--feas','--time','30','--workers','4'],capture_output=True,text=True)
    st=[l for l in r.stderr.splitlines()+r.stdout.splitlines() if l.startswith('status')]
    good=bool(st) and ('FEASIBLE' in st[-1] or 'OPTIMAL' in st[-1]) and 'INFEASIBLE' not in st[-1]
    if good: ok=trial
    else: print('conflict:',n,st[-1] if st else 'nostatus',flush=True)
json.dump({'nets':{k:S[k] for k in ok}},open(out,'w')); print('kept',len(ok))
