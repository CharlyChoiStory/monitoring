#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, os, pathlib, subprocess, sys, urllib.parse, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ROOT=pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))

def load_dotenv() -> None:
    env_path = ROOT / '.env'
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

load_dotenv()
from se_monitor import phase3_db, vector_index, phase4_watch, delivery
sys.path.insert(0, str(ROOT/'scripts'))
from web_app import INDEX_HTML, SOURCES, DEFAULT, infer_sources_from_query, collect_notices, rag_filter, notice_to_dict, prepare_env, parse_query_constraints, notice_satisfies_constraints, normalize_display_fields, extract_amount, judge_fit, ai_summarize_match, ai_summarize_results
DB_PATH=ROOT/'data/phase3_monitor.sqlite'

def _json(handler, obj, status=200):
    data=json.dumps(obj,ensure_ascii=False,default=str).encode()
    handler.send_response(status); handler.send_header('Content-Type','application/json; charset=utf-8'); handler.send_header('Content-Length',str(len(data))); handler.end_headers(); handler.wfile.write(data)

def _read_json(handler):
    n=int(handler.headers.get('Content-Length') or 0)
    if not n: return {}
    return json.loads(handler.rfile.read(n).decode('utf-8') or '{}')

def html_page():
    return unified_page()

def phase4_page():
    return unified_page()

def unified_page():
    return '<!doctype html>\n<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<title>사회적기업 맞춤 공고 알림센터</title>\n<style>\n:root{--bg:#0f172a;--panel:#111827;--line:#334155;--muted:#94a3b8;--text:#e5e7eb;--accent:#38bdf8;--good:#86efac;--warn:#fde68a;--bad:#fca5a5}\nbody{font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;background:linear-gradient(180deg,#0b1220,#0f172a);color:var(--text);margin:0}.wrap{max-width:1180px;margin:auto;padding:26px}.hero{background:radial-gradient(circle at 20% 10%,rgba(56,189,248,.22),transparent 35%),#111827;border:1px solid var(--line);border-radius:24px;padding:26px;margin-bottom:16px}.hero h1{font-size:34px;margin:0 0 8px}.hero p{color:#cbd5e1;margin:0;line-height:1.55}.grid{display:grid;grid-template-columns:1.12fr .88fr;gap:16px}.card{background:rgba(17,24,39,.94);border:1px solid var(--line);border-radius:18px;padding:18px;margin:14px 0;box-shadow:0 14px 30px rgba(0,0,0,.22)}label{display:block;font-weight:800;margin-top:10px}input,textarea,select{width:100%;box-sizing:border-box;background:#020617;color:var(--text);border:1px solid #475569;border-radius:13px;padding:12px;margin:8px 0;font-size:15px}textarea{resize:vertical}button{background:var(--accent);color:#00111f;border:0;border-radius:12px;padding:11px 15px;font-weight:900;cursor:pointer;margin:4px}button.secondary{background:#1e293b;color:#e5e7eb;border:1px solid #475569}button.danger{background:#f97316;color:#111827}button:disabled{opacity:.45;cursor:wait}.banner{background:#082f49;border:1px solid #0ea5e9;border-radius:14px;padding:12px;margin:12px 0}.muted{color:var(--muted)}.ok{color:var(--good)}.warn{color:var(--warn)}.err{color:var(--bad)}.pill{display:inline-block;background:#1e293b;border:1px solid #475569;border-radius:999px;padding:4px 10px;margin:3px;font-size:12px}.notice,.alert-item{border-left:4px solid var(--accent);background:#0b1220;padding:13px;margin:10px 0;border-radius:12px}.notice h3,.alert-item h3{margin:0 0 8px}.digest{white-space:pre-wrap;background:#020617;border-radius:12px;padding:14px;overflow:auto;max-height:340px}.actions{display:flex;gap:6px;flex-wrap:wrap;align-items:center}.summary-box{background:#071826;border:1px solid #075985;border-radius:14px;padding:14px}.source-chip{display:inline-block;background:#083344;color:#bae6fd;border:1px solid #0e7490;border-radius:999px;padding:5px 10px;margin:3px;font-size:12px}.two{display:grid;grid-template-columns:1fr 1fr;gap:10px}@media(max-width:860px){.grid,.two{grid-template-columns:1fr}.wrap{padding:16px}.hero h1{font-size:27px}}a{color:#7dd3fc}.small{font-size:13px}\n</style></head><body><div class="wrap">\n<section class="hero"><h1>사회적기업 맞춤 공고 알림센터</h1><p>지원사업·조달정보를 자연어로 검색하고, 같은 조건을 관심 알림으로 등록해 이메일·텔레그램·카카오톡으로 새 소식을 받을 수 있습니다.</p></section>\n<div id="message" class="banner muted">검색어를 입력하거나 관심 알림을 등록해 주세요.</div>\n<div class="grid"><main>\n<section class="card"><h2>맞춤 공고 검색</h2><label>찾고 싶은 내용을 입력하세요</label><textarea id="criteria" rows="4" placeholder="예: ai와 기상정보를 연계한 사업 / 나라장터에서 AI 관련 신규 사업"></textarea><div class="two"><div><label>결과 수</label><input id="limit" type="number" min="1" max="50" value="20"></div><div><label>자동 선택된 검색처</label><div id="sourceList" style="margin-top:12px"></div></div></div><p id="sourceReason" class="muted small">특정 사이트명이 없으면 전체 검색처에서 찾습니다.</p><div class="actions"><button id="filterBtn">검색하기</button><button class="secondary" onclick="copySearchToAlert()">이 조건으로 알림 준비</button></div></section>\n<section class="card"><h2>AI 요약</h2><div id="summary" class="summary-box muted">검색 후 조건 해석과 추천 행동을 보여드립니다.</div></section>\n<section class="card"><h2>검색 결과</h2><div id="results"><p class="muted">아직 검색 결과가 없습니다.</p></div></section>\n</main><aside>\n<section class="card"><h2>관심 알림 등록</h2><label>알림 이름</label><input id="name" value="AI 신규사업 알림"><label>알림 조건</label><textarea id="query" rows="4">나라장터에서 ai 관련 신규 사업이 올라오면 알려줘</textarea><label>전달 방법</label><select id="channel"><option value="email">이메일</option><option value="telegram">텔레그램</option><option value="kakao">카카오톡</option></select><label>수신자</label><input id="recipient" placeholder="이메일 주소 또는 연락처" value="hsikchoi@gmail.com"><div class="actions"><button id="createBtn" onclick="createAlert()">알림 등록</button><button class="secondary" id="refreshBtn" onclick="loadStatus()">목록 새로고침</button></div><p class="muted small">실제 발송 전에는 ‘미리 확인’으로 내용을 먼저 볼 수 있습니다.</p></section>\n<section class="card"><h2>운영 현황</h2><div id="opsSummary" class="muted">상태를 불러오는 중...</div><div class="actions" style="margin-top:10px"><button class="secondary" id="runAllBtn" onclick="previewAll()">전체 알림 미리 확인</button></div></section>\n<section class="card"><h2>등록된 관심 알림</h2><div id="status"></div></section>\n<section class="card"><h2>최근 확인 결과</h2><div id="out" class="muted">아직 확인 결과가 없습니다.</div></section>\n</aside></div></div>\n<script>\nconst $=id=>document.getElementById(id); const state={sources:{},route:null,matches:[],summary:null};\nfunction esc(s){return String(s??\'\').replace(/[&<>"\']/g,m=>({\'&\':\'&amp;\',\'<\':\'&lt;\',\'>\':\'&gt;\',\'"\':\'&quot;\',"\'":\'&#39;\'}[m]))}\nfunction setMsg(text,cls=\'muted\'){$(\'message\').className=\'banner \'+cls;$(\'message\').textContent=text}\nasync function post(path,body){const r=await fetch(path,{method:\'POST\',headers:{\'Content-Type\':\'application/json\'},body:JSON.stringify(body)});const t=await r.text();let d;try{d=JSON.parse(t)}catch(e){d={error:t||r.statusText}}if(!r.ok)throw new Error(d.error||r.statusText);return d}\nasync function api(path,body){if(body===undefined){const r=await fetch(path);const d=await r.json();if(!r.ok)throw new Error(d.error||r.statusText);return d}return post(path,body)}\nfunction renderSourcePanel(route){const names=(route&&route.names)||Object.values(state.sources).filter(x=>x.default).map(x=>x.name);$(\'sourceReason\').textContent=(route&&route.reason)||\'특정 사이트명이 없으면 전체 검색처에서 찾습니다.\';$(\'sourceList\').innerHTML=(names||[]).map(n=>`<span class="source-chip">${esc(n)}</span>`).join(\'\')}\nasync function selectedForQuery(){const r=await post(\'/api/infer-sources\',{criteria:$(\'criteria\').value});state.route=r;renderSourcePanel(r);return r.sources||Object.keys(state.sources)}\nfunction statusLabel(m){const d=m.deadline_status||{};return d.label||m.display_deadline||\'기한 확인 필요\'}\nfunction resultCard(m){return `<article class="notice"><h3>${esc(m.display_title||m.title)}</h3><div><span class="pill">${esc(m.source_name||m.source||\'공식 사이트\')}</span><span class="pill">${esc(statusLabel(m))}</span>${m.amount?`<span class="pill">${esc(m.amount)}</span>`:\'\'}</div><p>${esc(m.ai_summary||m.summary||\'원문 확인이 필요합니다.\')}</p><p class="muted small">기관: ${esc(m.display_organization||m.organization||\'-\')} · 대상: ${esc(m.target||\'-\')}</p>${m.url?`<a href="${esc(m.url)}" target="_blank">원문 보기</a>`:\'\'}</article>`}\nfunction renderSearch(){if(state.summary){$(\'summary\').innerHTML=`<b>${esc(state.summary.answer||\'AI 요약\')}</b>${(state.summary.bullets||[]).map(b=>`<div>• ${esc(b)}</div>`).join(\'\')}${(state.summary.next_actions||[]).length?`<div style="margin-top:8px"><b>다음 행동:</b> ${state.summary.next_actions.map(esc).join(\' → \')}</div>`:\'\'}`}else{$(\'summary\').textContent=\'검색 결과에 대한 요약이 없습니다.\'} $(\'results\').innerHTML=state.matches.length?state.matches.map(resultCard).join(\'\'):\'<p class="muted">조건에 맞는 결과가 없습니다.</p>\'}\nasync function filter(){try{$(\'filterBtn\').disabled=true;const sources=await selectedForQuery();setMsg(\'조건에 맞는 공고를 찾는 중...\');const d=await post(\'/api/phase3/search\',{query:$(\'criteria\').value,limit:Number($(\'limit\').value||20),filters:{sources:sources}});state.matches=d.results||[];state.summary=d.ai_summary||null;renderSearch();setMsg(`검색 완료: ${state.matches.length}건`,state.matches.length?\'ok\':\'warn\')}catch(e){setMsg(\'검색 오류: \'+e.message,\'err\')}finally{$(\'filterBtn\').disabled=false}}\nfunction copySearchToAlert(){const q=$(\'criteria\').value.trim();if(q){$(\'query\').value=q;$(\'name\').value=q.length>26?q.slice(0,26)+\'… 알림\':q+\' 알림\';setMsg(\'검색 조건을 알림 등록 칸에 복사했습니다.\',\'ok\')}}\nfunction sourceLabel(w){const map={g2b:\'나라장터\',bizinfo:\'기업마당\',kstartup:\'K-Startup\',kakaoimpact:\'카카오임팩트\'};const s=(w.constraints&&w.constraints.sources||[]);return s.length?s.map(x=>map[x]||x).join(\', \'):\'전체 검색처\'}\nfunction topicLabel(w){const g=(w.constraints&&w.constraints.topic_groups||[]);return g.length?g.map(x=>x[0]).join(\' + \'):\'일반 조건\'}\nfunction channelLabel(c){const v=String(c||\'\');if(v.includes(\'dry\'))return \'미리 확인\';return {email:\'이메일\',telegram:\'텔레그램\',kakao:\'카카오톡\',sent:\'전송 완료\',skipped:\'보낼 항목 없음\',failed:\'전송 실패\'}[v]||v}\nfunction renderStatus(data){const email=data.email_config||{};$(\'opsSummary\').innerHTML=`<span class="pill">등록 알림 ${data.watch_count||0}개</span><span class="pill">확인 ${data.watch_run_count||0}회</span><span class="pill">발송 기록 ${data.notification_count||0}개</span><span class="pill ${email.ready?\'ok\':\'warn\'}">이메일 ${email.ready?\'사용 가능\':\'설정 필요\'}</span>`;const watches=data.watches||[];if(!watches.length){$(\'status\').innerHTML=\'<p class="muted">등록된 관심 알림이 없습니다.</p>\';return}$(\'status\').innerHTML=watches.map(w=>`<div class="alert-item"><h3>${esc(w.name)}</h3><p>${esc(w.query)}</p><div><span class="pill">검색처: ${esc(sourceLabel(w))}</span><span class="pill">주제: ${esc(topicLabel(w))}</span><span class="pill">전달: ${esc(channelLabel(w.delivery_channel))}</span><span class="pill">수신자: ${esc(w.delivery_recipient||\'기본값\')}</span><span class="pill">${w.active?\'사용 중\':\'중지됨\'}</span></div><div class="actions" style="margin-top:10px"><button data-preview="${w.id}" data-name="${esc(w.name)}">미리 확인</button><button class="danger" data-send="${w.id}" data-name="${esc(w.name)}">새 항목 보내기</button></div></div>`).join(\'\')}\nfunction renderRunResult(data){const runs=data.runs||[data];const totalNew=runs.reduce((a,r)=>a+Number(r.new_item_count||0),0);const totalMatched=runs.reduce((a,r)=>a+Number(r.matched_count||0),0);let html=`<div class="banner ${totalNew?\'ok\':\'warn\'}">확인 완료: 조건 일치 ${totalMatched}건, 새로 알려드릴 항목 ${totalNew}건.</div>`;for(const r of runs){html+=`<div class="alert-item"><h3>알림 확인 결과</h3><p><span class="pill">조건 일치 ${esc(r.matched_count)}건</span><span class="pill">새 항목 ${esc(r.new_item_count)}건</span><span class="pill">상태 ${esc(channelLabel(r.delivery&&r.delivery.status||\'미리 확인\'))}</span></p>`;const items=r.new_matches||[];if(items.length){html+=items.map(m=>`<div class="notice"><b>${esc(m.title||m.notice_id)}</b><br><span class="muted">${esc(m.source_name||sourceLabel({constraints:{sources:[m.source]}}))}</span><p>${esc(m.ai_summary||m.summary||m.evidence||\'AI 요약 준비 중\')}</p>${m.url?`<a href="${esc(m.url)}" target="_blank">원문 보기</a>`:\'\'}</div>`).join(\'\')}else{html+=\'<p class="muted">새로 알려드릴 항목이 없습니다. 이미 안내한 공고는 중복하지 않습니다.</p>\'}if(r.digest_markdown)html+=`<details><summary>전송될 내용 보기</summary><div class="digest">${esc(r.digest_markdown)}</div></details>`;html+=\'</div>\'}$(\'out\').innerHTML=html}\nasync function loadCatalog(){const d=await api(\'/api/sources\');state.sources=d.sources||{};renderSourcePanel(null)}\nasync function loadStatus(silent=false){try{if(!silent)setMsg(\'알림 목록을 불러오는 중...\');const d=await api(\'/api/phase4/status\');renderStatus(d);if(!silent)setMsg(\'알림 목록을 업데이트했습니다.\',\'ok\')}catch(e){setMsg(\'상태 오류: \'+e.message,\'err\')}}\nasync function createAlert(){try{$(\'createBtn\').disabled=true;setMsg(\'관심 알림을 등록하는 중...\');const d=await api(\'/api/phase4/watches\',{name:$(\'name\').value,query:$(\'query\').value,delivery_channel:$(\'channel\').value,delivery_recipient:($(\'recipient\').value||\'\').trim()});setMsg(`관심 알림 등록 완료: ${d.watch.name}`,\'ok\');await loadStatus(true)}catch(e){setMsg(\'등록 오류: \'+e.message,\'err\')}finally{$(\'createBtn\').disabled=false}}\nasync function previewOne(id,name){try{setMsg(`${name||\'알림\'} 내용을 미리 확인하는 중...`);const d=await api(\'/api/phase4/run\',{watch_id:id,limit:20,dry_run:true});renderRunResult(d);await loadStatus(true);setMsg(`미리 확인 완료: 새 항목 ${d.new_item_count||0}건`,d.new_item_count?\'ok\':\'warn\')}catch(e){setMsg(\'확인 오류: \'+e.message,\'err\')}}\nasync function sendOne(id,name){try{if(!confirm(\'새 항목을 선택한 전달 방법으로 보내시겠습니까?\'))return;setMsg(`${name||\'알림\'}을 보내는 중...`);const d=await api(\'/api/phase4/run\',{watch_id:id,limit:20,dry_run:false});renderRunResult(d);await loadStatus(true);const st=d.delivery&&d.delivery.status||\'unknown\';setMsg(`전송 결과: ${st} / 새 항목 ${d.new_item_count||0}건`,st===\'sent\'?\'ok\':(st===\'failed\'?\'err\':\'warn\'))}catch(e){setMsg(\'전송 오류: \'+e.message,\'err\')}}\nasync function previewAll(){try{$(\'runAllBtn\').disabled=true;setMsg(\'전체 관심 알림을 확인하는 중...\');const d=await api(\'/api/phase4/run-active\',{limit:20,dry_run:true});renderRunResult(d);await loadStatus(true);setMsg(`전체 확인 완료: 새 항목 ${d.new_item_count||0}건`,d.new_item_count?\'ok\':\'warn\')}catch(e){setMsg(\'전체 확인 오류: \'+e.message,\'err\')}finally{$(\'runAllBtn\').disabled=false}}\ndocument.addEventListener(\'click\',e=>{const p=e.target.closest(\'[data-preview]\');if(p)previewOne(Number(p.dataset.preview),p.dataset.name);const s=e.target.closest(\'[data-send]\');if(s)sendOne(Number(s.dataset.send),s.dataset.name)});\n$(\'filterBtn\').onclick=filter;$(\'criteria\').addEventListener(\'keydown\',e=>{if(e.key===\'Enter\'&&!e.shiftKey){e.preventDefault();filter();}});loadCatalog().then(loadStatus);\n</script></body></html>'

def explicit_source_filter(query: str, filters=None):
    """구 Phase3 vector endpoint에서도 사용자가 명시한 소스 의도를 강제한다.

    예: '나라장터에서 ai 관련 사업'은 DB 전체가 아니라 g2b만 검색해야 한다.
    """
    f=dict(filters or {})
    q=(query or '').lower()
    if any(x in q for x in ['나라장터','g2b','조달청','입찰','발주']):
        f['source']='g2b'
    elif any(x in q for x in ['기업마당','bizinfo','중소벤처기업부']):
        f['source']='bizinfo'
    elif any(x in q for x in ['k-startup','kstartup','창업진흥원']):
        f['source']='kstartup'
    elif any(x in q for x in ['카카오임팩트','kakaoimpact']):
        f['source']='kakaoimpact'
    if 'source' not in f and f.get('sources'):
        srcs=f.get('sources')
        if isinstance(srcs, list) and len(srcs)==1:
            f['source']=srcs[0]
    return f

def _notice_payload(con, notice_id: int, score: float):
    n=phase3_db.get_notice(con, notice_id)
    if not n:
        return None
    raw=n.get('raw_json') or {}
    summary=n.get('summary') or raw.get('summary') or ''
    amount=raw.get('amount') or extract_amount(' '.join(str(x or '') for x in [summary, raw.get('amount'), raw.get('search_text')]))
    m={
        'notice_id': notice_id,
        'score': round(float(score or 0), 3),
        'label': 'DB',
        'source': n.get('source'),
        'source_name': SOURCES.get(n.get('source'),{}).get('name', n.get('source')),
        'title': n.get('title'),
        'display_title': n.get('title'),
        'url': n.get('url'),
        'organization': n.get('organization'),
        'executing_org': n.get('executing_org'),
        'display_organization': n.get('organization') or n.get('executing_org'),
        'summary': summary,
        'published_at': n.get('published_at'),
        'application_period': n.get('application_period'),
        'display_deadline': n.get('application_period'),
        'category': n.get('category'),
        'target': n.get('target') or raw.get('target'),
        'region': raw.get('region'),
        'support_field': raw.get('support_field') or n.get('category'),
        'amount': amount,
        'tags': ', '.join(n.get('tags') or []),
        'fit': n.get('fit'),
        'fit_judgment': judge_fit({'title':n.get('title'),'summary':summary,'source':n.get('source')}, ''),
        'search_text': raw.get('search_text') or ' '.join(str(x or '') for x in [n.get('title'), summary, n.get('organization'), n.get('category'), amount]),
    }
    m=normalize_display_fields(m)
    return m

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): sys.stderr.write('%s - %s\n'%(self.address_string(),fmt%args))
    def do_GET(self):
        path=urllib.parse.urlparse(self.path).path
        if path=='/':
            data=html_page().encode(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
        elif path=='/phase4':
            data=phase4_page().encode(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
        elif path=='/api/health': _json(self,{'ok':True,'service':'phase3-web','db_path':str(DB_PATH)})
        elif path=='/api/sources':
            _json(self,{'sources':{k:{**v,'default':k in DEFAULT} for k,v in SOURCES.items()}})
        elif path=='/api/phase3/status':
            con=phase3_db.init_db(str(DB_PATH)); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con); _json(self,phase3_db.status(con))
        elif path=='/api/phase4/status':
            con=phase3_db.init_db(str(DB_PATH)); vector_index.init_vector_tables(con)
            status=phase4_watch.phase4_status(con); status['delivery_options']=['dry-run','email','kakao','telegram']; status['email_config']=delivery.email_config_status(); _json(self,status)
        else: _json(self,{'error':'not found'},404)
    def do_POST(self):
        path=urllib.parse.urlparse(self.path).path
        try: body=_read_json(self)
        except Exception as e: return _json(self,{'error':f'invalid json: {e}'},400)
        if path=='/api/infer-sources':
            srcs,reason=infer_sources_from_query(body.get('criteria',''))
            return _json(self,{'sources':srcs,'names':[SOURCES[s]['name'] for s in srcs if s in SOURCES],'reason':reason})
        if path=='/api/collect':
            srcs=body.get('sources') if 'sources' in body else None
            r=collect_notices(int(body.get('limit') or 25),srcs,body.get('criteria',''))
            r['notices']=[notice_to_dict(n) for n in r.get('notices',[])]
            return _json(self,r)
        if path=='/api/filter':
            return _json(self,rag_filter(body.get('notices',[]),body.get('criteria','')))
        if path=='/api/phase3/search':
            t0=time.time(); q=(body.get('query') or body.get('criteria') or '').strip(); limit=int(body.get('limit') or 20)
            if not q: return _json(self,{'error':'query is required'},400)
            filters=explicit_source_filter(q, body.get('filters'))
            constraints=parse_query_constraints(q)
            con=phase3_db.init_db(str(DB_PATH)); vector_index.init_vector_tables(con)
            # 하드필터(금액/기한/지역 등) 적용 전 후보를 넉넉히 가져온다. 특히 금액 조건은 후보 상위 N개만 보면 누락될 수 있다.
            candidate_limit=max(80, limit*8)
            rows=vector_index.search(con,q,limit=candidate_limit,filters=filters)
            results=[]
            for r in rows:
                m=_notice_payload(con, r['notice_id'], r.get('score',0))
                if not m:
                    continue
                if not notice_satisfies_constraints(m, constraints):
                    continue
                m['ai_summary']=ai_summarize_match(m,q)
                results.append(m)
                if len(results)>=limit:
                    break
            summary=ai_summarize_results(results,q) if results else None
            return _json(self,{'query':q,'count':len(results),'candidate_count':len(rows),'results':results,'constraints':constraints,'ai_summary':summary,'elapsed_ms':int((time.time()-t0)*1000)})
        if path=='/api/phase3/collect':
            limit=str(int(body.get('limit') or 10)); sources=body.get('sources') or ['bizinfo','kstartup','g2b','kakaoimpact']
            cmd=[sys.executable,str(ROOT/'scripts/phase3_collect_once.py'),'--limit',limit,'--sources',','.join(sources)]
            p=subprocess.run(cmd,cwd=ROOT,text=True,capture_output=True,timeout=120)
            ok=p.returncode==0
            try: summary=json.loads(p.stdout)
            except Exception: summary={'stdout':p.stdout,'stderr':p.stderr}
            return _json(self,{'ok':ok,'returncode':p.returncode,'summary':summary,'stderr':p.stderr},200 if ok else 500)
        if path=='/api/phase4/watches':
            con=phase3_db.init_db(str(DB_PATH)); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con)
            try:
                watch_id=phase4_watch.create_watch(con,body)
                return _json(self,{'ok':True,'watch':phase4_watch.get_watch(con,watch_id)})
            except Exception as e:
                return _json(self,{'error':str(e)},400)
        if path=='/api/phase4/run':
            con=phase3_db.init_db(str(DB_PATH)); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con)
            watch_id=int(body.get('watch_id') or 0)
            if not watch_id: return _json(self,{'error':'watch_id is required'},400)
            return _json(self,phase4_watch.run_watch(con,watch_id,limit=int(body.get('limit') or 20),dry_run=bool(body.get('dry_run',True))))
        if path=='/api/phase4/run-active':
            con=phase3_db.init_db(str(DB_PATH)); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con)
            return _json(self,phase4_watch.run_active_watches(con,limit=int(body.get('limit') or 20),dry_run=bool(body.get('dry_run',True))))
        return _json(self,{'error':'not found'},404)

def main():
    global DB_PATH
    prepare_env()
    ap=argparse.ArgumentParser(); ap.add_argument('--host',default='127.0.0.1'); ap.add_argument('--port',type=int,default=8093); ap.add_argument('--db-path',default=str(DB_PATH))
    a=ap.parse_args(); DB_PATH=pathlib.Path(a.db_path)
    phase3_db.init_db(str(DB_PATH)); print(f'Phase3 web app http://{a.host}:{a.port} db={DB_PATH}', flush=True)
    ThreadingHTTPServer((a.host,a.port),Handler).serve_forever()
if __name__=='__main__': main()
