import re, html, urllib.request
from se_monitor.models import Notice
def clean(s): return html.unescape(re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',s or ''))).strip()
def parse_html(text):
    out=[]; seen=set()
    for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', text, re.S|re.I):
        href,title=m.group(1),clean(m.group(2))
        if not title or len(title)<5: continue
        if 'bizpbanc' not in href and 'pbanc' not in href and '공고' not in title: continue
        gv=re.search(r'go_view\((\d+)\)', href)
        if gv:
            url=f'https://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do?schM=view&pbancSn={gv.group(1)}'
        else:
            url=href if href.startswith('http') else 'https://www.k-startup.go.kr'+href
        if url in seen: continue
        seen.add(url); out.append(Notice(source='kstartup',source_id=url,title=title,url=url,organization='창업진흥원',summary=title,tags=[]))
    return out
def fetch(url='https://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do', limit=20):
    req=urllib.request.Request(url,headers={'User-Agent':'Hermes-social-enterprise-monitor/0.1'})
    with urllib.request.urlopen(req,timeout=20) as r: data=r.read().decode('utf-8','ignore')
    return parse_html(data)[:limit]
