import sys, argparse, pathlib, os; sys.path.insert(0,'src')
from se_monitor.collectors import bizinfo,kstartup
from se_monitor.db import upsert
from se_monitor.relevance import score
from se_monitor.summarize import digest
def fixture_bizinfo():
    p=pathlib.Path('tests/fixtures/bizinfo_sample.xml')
    return bizinfo.parse_xml(p.read_text(encoding='utf-8')) if p.exists() else []
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--sources',default='bizinfo,kstartup'); ap.add_argument('--digest',action='store_true'); ap.add_argument('--limit',type=int,default=20); args=ap.parse_args(); changed=[]
    for src in args.sources.split(','):
        src=src.strip(); notices=[]; err=None
        try:
            if src=='bizinfo': notices=bizinfo.fetch(os.getenv('BIZINFO_API_URL'), os.getenv('BIZINFO_KEY','B18O84'), args.limit) or fixture_bizinfo()
            elif src=='kstartup': notices=kstartup.fetch(limit=args.limit)
        except Exception as e:
            err=str(e); notices=fixture_bizinfo() if src=='bizinfo' else []
        new=upd=rel=0
        for n in notices:
            ct=upsert(n)
            if ct=='new': new+=1
            elif ct!='no_change': upd+=1
            sc,_,_=score(n)
            if sc>=2 and ct!='no_change': rel+=1; changed.append((n,ct))
        print(f'{src}: fetched {len(notices)}, new {new}, updated {upd}, relevant_changes {rel}' + (f' ERROR: {err}' if err else ''))
    if args.digest:
        pathlib.Path('reports').mkdir(exist_ok=True); text=digest(changed); pathlib.Path('reports/latest_digest.md').write_text(text,encoding='utf-8'); print('Digest: reports/latest_digest.md')
if __name__=='__main__': main()
