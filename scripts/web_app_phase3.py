#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, os, pathlib, shutil, sqlite3, subprocess, sys, urllib.parse, time, datetime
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
from web_app import INDEX_HTML, SOURCES, DEFAULT, SOURCE_ALIASES, infer_sources_from_query, collect_notices, rag_filter, notice_to_dict, prepare_env, parse_query_constraints, notice_satisfies_constraints, normalize_display_fields, extract_amount, judge_fit, ai_summarize_match, ai_summarize_results
DB_PATH=pathlib.Path(os.environ.get('PHASE3_DB_PATH') or ('/tmp/phase3_monitor.sqlite' if os.environ.get('VERCEL') else str(ROOT/'data/phase3_monitor.sqlite')))
SEED_DB_PATH=ROOT/'data/phase3_monitor.sqlite'

def ensure_runtime_db() -> pathlib.Path:
    """Vercel에서는 읽기 전용 seed DB를 /tmp로 복사해 검색+알림 쓰기를 모두 가능하게 한다."""
    if not os.environ.get('VERCEL'):
        return DB_PATH
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    needs_seed = not DB_PATH.exists()
    if not needs_seed:
        try:
            con = sqlite3.connect(DB_PATH)
            notice_count = con.execute("SELECT COUNT(*) FROM notices").fetchone()[0]
            con.close()
            needs_seed = notice_count == 0
        except Exception:
            needs_seed = True
    if needs_seed and SEED_DB_PATH.exists():
        shutil.copy2(SEED_DB_PATH, DB_PATH)
    return DB_PATH

def _json(handler, obj, status=200):
    data=json.dumps(obj,ensure_ascii=False,default=str).encode()
    handler.send_response(status); handler.send_header('Content-Type','application/json; charset=utf-8'); handler.send_header('Content-Length',str(len(data))); handler.end_headers(); handler.wfile.write(data)

def _read_json(handler):
    n=int(handler.headers.get('Content-Length') or 0)
    if not n: return {}
    return json.loads(handler.rfile.read(n).decode('utf-8') or '{}')

def _bool_param(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in {'1','true','yes','y','on'}

def _cron_authorized(handler):
    secret=os.environ.get('PHASE4_CRON_SECRET') or os.environ.get('CRON_SECRET')
    if not secret:
        return True
    return handler.headers.get('Authorization','') == f'Bearer {secret}'

def _run_phase4_active(limit=20, dry_run=True):
    con=phase3_db.init_db(str(ensure_runtime_db())); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con)
    return phase4_watch.run_active_watches(con,limit=int(limit or 20),dry_run=bool(dry_run))

def html_page():
    return unified_page()

def phase4_page():
    return unified_page()

def unified_page():
    return r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>사회적기업 AI 맞춤형 알림 서비스</title>
<style>
:root{--bg:#0f172a;--panel:#111827;--line:#334155;--muted:#94a3b8;--text:#e5e7eb;--accent:#38bdf8;--good:#86efac;--warn:#fde68a;--bad:#fca5a5}
body{font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;background:linear-gradient(180deg,#0b1220,#0f172a);color:var(--text);margin:0}.wrap{max-width:1180px;margin:auto;padding:26px}.hero{position:relative;overflow:hidden;min-height:280px;display:flex;align-items:center;background-image:linear-gradient(90deg,rgba(2,6,23,.96) 0%,rgba(2,6,23,.88) 28%,rgba(2,6,23,.38) 58%,rgba(2,6,23,.10) 100%),url('/assets/hero-ai-monitoring.jpg');background-size:cover;background-position:center right;border:1px solid rgba(56,189,248,.28);border-radius:24px;padding:36px;margin-bottom:16px;box-shadow:0 22px 48px rgba(0,0,0,.34)}.hero::after{content:"";position:absolute;inset:0;background:radial-gradient(circle at 18% 22%,rgba(56,189,248,.26),transparent 26%),linear-gradient(180deg,rgba(14,165,233,.06),rgba(2,6,23,.16));pointer-events:none}.hero-copy{position:relative;z-index:1;max-width:520px}.hero-eyebrow{display:inline-block;margin-bottom:12px;padding:6px 12px;border:1px solid rgba(125,211,252,.45);border-radius:999px;background:rgba(8,47,73,.55);color:#bae6fd;font-size:13px;font-weight:900;letter-spacing:.02em}.hero h1{font-size:38px;margin:0 0 12px;line-height:1.15;text-shadow:0 2px 18px rgba(0,0,0,.55)}.hero p{color:#dbeafe;margin:0;line-height:1.7;font-size:16px;text-shadow:0 1px 12px rgba(0,0,0,.7)}.grid{display:grid;grid-template-columns:1.12fr .88fr;gap:16px}.card{background:rgba(17,24,39,.94);border:1px solid var(--line);border-radius:18px;padding:18px;margin:14px 0;box-shadow:0 14px 30px rgba(0,0,0,.22)}label{display:block;font-weight:800;margin-top:10px}input,textarea,select{width:100%;box-sizing:border-box;background:#020617;color:var(--text);border:1px solid #475569;border-radius:13px;padding:12px;margin:8px 0;font-size:15px}textarea{resize:vertical}button{background:var(--accent);color:#00111f;border:0;border-radius:12px;padding:11px 15px;font-weight:900;cursor:pointer;margin:4px}button.secondary{background:#1e293b;color:#e5e7eb;border:1px solid #475569}button.danger{background:#f97316;color:#111827}button:disabled{opacity:.45;cursor:wait}.banner{background:#082f49;border:1px solid #0ea5e9;border-radius:14px;padding:12px;margin:12px 0}.muted{color:var(--muted)}.ok{color:var(--good)}.warn{color:var(--warn)}.err{color:var(--bad)}.pill{display:inline-block;background:#1e293b;border:1px solid #475569;border-radius:999px;padding:4px 10px;margin:3px;font-size:12px}.notice,.alert-item{border-left:4px solid var(--accent);background:#0b1220;padding:13px;margin:10px 0;border-radius:12px}.notice h3,.alert-item h3{margin:0 0 8px}.digest{white-space:pre-wrap;background:#020617;border-radius:12px;padding:14px;overflow:auto;max-height:340px}.actions{display:flex;gap:6px;flex-wrap:wrap;align-items:center}.summary-box{background:#071826;border:1px solid #075985;border-radius:14px;padding:16px;line-height:1.7}.summary-lead{font-size:18px;font-weight:900;color:#e0f2fe;margin-bottom:10px}.summary-grid{display:grid;gap:8px;margin-top:10px}.summary-item{background:#0b1220;border:1px solid #1e3a8a;border-radius:12px;padding:10px}.notice-meta{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}.notice-summary{font-size:15px;line-height:1.7;background:#071826;border:1px solid #164e63;border-radius:12px;padding:12px;margin:10px 0}.notice-fields{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:10px 0}.field{background:#020617;border:1px solid #334155;border-radius:10px;padding:9px}.field b{display:block;color:#93c5fd;margin-bottom:3px}.source-line{margin-top:10px;color:#dbeafe}.update-line{margin-top:8px;color:#bfdbfe;font-weight:700}.source-chip{display:inline-block;background:#083344;color:#bae6fd;border:1px solid #0e7490;border-radius:999px;padding:5px 10px;margin:3px;font-size:12px}.two{display:grid;grid-template-columns:1fr 1fr;gap:10px}@media(max-width:860px){.grid,.two{grid-template-columns:1fr}.wrap{padding:16px}.hero{min-height:300px;padding:26px;background-position:center}.hero::before{content:"";position:absolute;inset:0;background:rgba(2,6,23,.38);pointer-events:none}.hero h1{font-size:29px}.hero p{font-size:15px}.hero-copy{max-width:100%}}a{color:#7dd3fc}.small{font-size:13px}
</style></head><body><div class="wrap">
<section class="hero"><div class="hero-copy"><span class="hero-eyebrow">AI 지원사업·조달정보 모니터링</span><h1>사회적기업 AI 맞춤형 알림 서비스</h1><p>나라장터 국가종합전자조달, 중소벤처기업부 기업마당, 창업진흥원 창업지원포털, 카카오임팩트의 데이터를 수집해 사회적기업에 필요한 지원사업·조달정보를 AI가 찾아드립니다.</p></div></section>
<div id="message" class="banner muted">검색어를 입력하거나 관심 알림을 등록해 주세요.</div>
<div class="grid"><main>
<section class="card"><h2>맞춤형 AI 검색</h2><label>찾고 싶은 내용을 입력하세요</label><textarea id="criteria" rows="4" placeholder="예: ai와 기상정보를 연계한 사업 / 나라장터에서 AI 관련 신규 사업"></textarea><div class="two"><div><label>결과 수</label><input id="limit" type="number" min="1" max="50" value="20"></div><div><label>자동 선택된 검색처</label><div id="sourceList" style="margin-top:12px"></div></div></div><p id="sourceReason" class="muted small">특정 사이트명이 없으면 전체 검색처에서 찾습니다.</p><div class="actions"><button id="filterBtn">검색하기</button><button class="secondary" onclick="copySearchToAlert()">이 조건으로 알림 준비</button></div></section>
<section class="card"><h2>AI 요약</h2><div id="summary" class="summary-box muted">검색 후 조건 해석과 추천 행동을 보여드립니다.</div></section>
<section class="card"><h2>검색 결과</h2><div id="results"><p class="muted">아직 검색 결과가 없습니다.</p></div></section>
</main><aside>
<section class="card"><h2>관심 알림 등록</h2><label>알림 이름</label><input id="name" value="AI 신규사업 알림"><label>알림 조건</label><textarea id="query" rows="4">나라장터에서 ai 관련 신규 사업이 올라오면 알려줘</textarea><label>전달 방법</label><select id="channel"><option value="email">이메일</option><option value="telegram">텔레그램</option><option value="kakao">카카오톡</option></select><label>수신자</label><input id="recipient" placeholder="이메일 주소 또는 연락처" value="hsikchoi@gmail.com"><div class="actions"><button id="createBtn" onclick="createAlert()">알림 등록</button><button class="secondary" id="refreshBtn" onclick="loadStatus()">목록 새로고침</button></div><p class="muted small">‘미리 확인’을 누르면 결과를 화면에 표시하고, 새 항목이 있으면 설정된 전달 방법으로도 보냅니다.</p></section>
<section class="card"><h2>운영 현황</h2><div id="opsSummary" class="muted">상태를 불러오는 중...</div><div class="actions" style="margin-top:10px"><button class="secondary" id="runAllBtn" onclick="previewAll()">전체 알림 미리 확인</button></div></section>
<section class="card"><h2>등록된 관심 알림</h2><div class="actions"><button class="secondary" onclick="cleanupDuplicates()">중복 알림 정리</button></div><div id="status"></div></section>
<section class="card"><h2>최근 확인 결과</h2><div id="out" class="muted">아직 확인 결과가 없습니다.</div></section>
</aside></div>
<footer class="muted small" style="margin:22px 0 6px;padding-top:14px;border-top:1px solid var(--line);line-height:1.7">면책사항: 본 서비스의 AI 요약과 알림은 공개 자료를 바탕으로 한 참고 정보이며, 실제 신청·입찰·계약·지원 여부는 반드시 원문 공고와 담당 기관의 공식 안내를 확인해 주세요. 문의: <a href="mailto:charlychoi@kakao.com">charlychoi@kakao.com</a></footer>
</div>
<script>
const $=id=>document.getElementById(id); const state={sources:{},route:null,matches:[],summary:null};
function esc(s){return String(s??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]))}
function setMsg(text,cls='muted'){$('message').className='banner '+cls;$('message').textContent=text}
async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const t=await r.text();let d;try{d=JSON.parse(t)}catch(e){d={error:t||r.statusText}}if(!r.ok)throw new Error(d.error||r.statusText);return d}
async function api(path,body){if(body===undefined){const r=await fetch(path);const d=await r.json();if(!r.ok)throw new Error(d.error||r.statusText);return d}return post(path,body)}
function renderSourcePanel(route){const names=(route&&route.names)||Object.values(state.sources).filter(x=>x.default).map(x=>x.name);$('sourceReason').textContent=(route&&route.reason)||'특정 사이트명이 없으면 전체 검색처에서 찾습니다.';$('sourceList').innerHTML=(names||[]).map(n=>`<span class="source-chip">${esc(n)}</span>`).join('')}
async function selectedForQuery(){const r=await post('/api/infer-sources',{criteria:$('criteria').value});state.route=r;renderSourcePanel(r);return r.sources||Object.keys(state.sources)}
function statusLabel(m){const d=m.deadline_status||{};return d.label||m.display_deadline||'기한 확인 필요'}
function resultCard(m){const title=m.display_title||m.title||'제목 확인 필요';const summary=m.ai_summary||m.summary||'AI가 원문을 확인해 핵심 내용을 정리하는 중입니다. 링크를 열어 세부 조건을 함께 확인해 주세요.';return `<article class="notice"><h3>${esc(title)}</h3><div class="notice-meta"><span class="pill">${esc(m.source_name||m.source||'공식 사이트')}</span><span class="pill">${esc(statusLabel(m))}</span>${m.amount?`<span class="pill">${esc(m.amount)}</span>`:''}</div><div class="notice-summary"><b>AI 핵심 요약</b><br>${esc(summary)}</div><div class="notice-fields"><div class="field"><b>수행/주관 기관</b>${esc(m.display_organization||m.organization||'-')}</div><div class="field"><b>지원 대상</b>${esc(m.target||'-')}</div><div class="field"><b>분야</b>${esc(m.support_field||m.category||'-')}</div><div class="field"><b>신청/마감</b>${esc(m.display_deadline||statusLabel(m))}</div></div>${m.evidence?`<p class="muted small">추천 근거: ${esc(m.evidence)}</p>`:''}${m.url?`<a href="${esc(m.url)}" target="_blank">원문 보기</a>`:''}</article>`}
function renderSearch(){if(state.summary){const lead=state.summary.answer||'검색 조건을 바탕으로 관련 공고를 선별했습니다.';const bullets=(state.summary.bullets||[]).slice(0,4);const actions=state.summary.next_actions||[];$('summary').innerHTML=`<div class="summary-lead">${esc(lead)}</div><div class="summary-grid">${bullets.map(b=>`<div class="summary-item">${esc(b)}</div>`).join('')}</div>${actions.length?`<div class="summary-item" style="margin-top:10px"><b>추천 다음 행동</b><br>${actions.map(esc).join(' → ')}</div>`:''}`}else{$('summary').innerHTML='<div class="summary-lead">검색 결과에 대한 AI 요약이 없습니다.</div>'} $('results').innerHTML=state.matches.length?state.matches.map(resultCard).join(''):'<p class="muted">조건에 맞는 결과가 없습니다. 검색어를 조금 더 구체화하거나 다른 표현으로 다시 시도해 주세요.</p>'}
async function filter(){try{$('filterBtn').disabled=true;const sources=await selectedForQuery();setMsg('조건에 맞는 공고를 찾는 중...');const d=await post('/api/phase3/search',{query:$('criteria').value,limit:Number($('limit').value||20),filters:{sources:sources}});state.matches=d.results||[];state.summary=d.ai_summary||null;renderSearch();setMsg(`검색 완료: ${state.matches.length}건`,state.matches.length?'ok':'warn')}catch(e){setMsg('검색 오류: '+e.message,'err')}finally{$('filterBtn').disabled=false}}
function copySearchToAlert(){const q=$('criteria').value.trim();if(q){$('query').value=q;$('name').value=q.length>26?q.slice(0,26)+'… 알림':q+' 알림';setMsg('검색 조건을 알림 등록 칸에 복사했습니다.','ok')}}
function sourceLabel(w){const map={g2b:'나라장터 국가종합전자조달',bizinfo:'중소벤처기업부 기업마당',kstartup:'창업진흥원 창업지원포털',kakaoimpact:'카카오임팩트'};const s=(w.constraints&&w.constraints.sources||[]);return s.length?s.map(x=>map[x]||x).join(', '):'전체 검색처'}
function topicLabel(w){const g=(w.constraints&&w.constraints.topic_groups||[]);return g.length?g.map(x=>x[0]).join(' + '):'일반 조건'}
function duplicateCount(w,all){const key=String(w.query||'').toLowerCase().trim().replace(/\s+/g,' ')+'|'+String(w.delivery_recipient||'');return all.filter(x=>String(x.query||'').toLowerCase().trim().replace(/\s+/g,' ')+'|'+String(x.delivery_recipient||'')===key).length}
function trustCard(r){const c=r.constraints||{};const src=(c.sources||[]).length?c.sources.join(', '):'전체 검색처';const topics=(c.topic_groups||[]).map(g=>g[0]).join(' + ')||'일반 조건';return `<div class="summary-box" style="margin-bottom:10px"><div class="summary-lead">조건 해석 신뢰 카드</div><span class="pill">검색처: ${esc(src)}</span><span class="pill">핵심 주제: ${esc(topics)}</span><span class="pill">중복 제외 적용</span><p class="muted small">자연어 조건을 검색처·주제어·중복 제외 기준으로 해석했습니다. 이미 안내한 공고는 다시 보내지 않도록 제외합니다.</p></div>`}
function channelLabel(c){const v=String(c||'');if(v.includes('dry'))return '미리 확인';return {email:'이메일',telegram:'텔레그램',kakao:'카카오톡',sent:'전송 완료',skipped:'보낼 항목 없음',failed:'전송 실패'}[v]||v}
function renderStatus(data){const email=data.email_config||{};const schedule=data.schedule_label||'평일 오전 9시 자동 확인';$('opsSummary').innerHTML=`<span class="pill">등록 알림 ${data.watch_count||0}개</span><span class="pill">확인 ${data.watch_run_count||0}회</span><span class="pill">발송 기록 ${data.notification_count||0}개</span><span class="pill">자동 배치 ${esc(schedule)}</span><span class="pill ${email.ready?'ok':'warn'}">이메일 ${email.ready?'사용 가능':'설정 필요'}</span>`;const watches=data.watches||[];if(!watches.length){$('status').innerHTML='<p class="muted">등록된 관심 알림이 없습니다. 새로 등록한 알림만 이곳에 표시됩니다.</p>';return}$('status').innerHTML=watches.map(w=>`<div class="alert-item"><h3>${esc(w.name)}</h3><p>${esc(w.query)}</p><div><span class="pill">검색처: ${esc(sourceLabel(w))}</span><span class="pill">주제: ${esc(topicLabel(w))}</span><span class="pill">전달: ${esc(channelLabel(w.delivery_channel))}</span><span class="pill">수신자: ${esc(w.delivery_recipient||'기본값')}</span><span class="pill">${w.active?'사용 중':'중지됨'}</span>${duplicateCount(w,watches)>1?`<span class="pill warn">중복 ${duplicateCount(w,watches)}개</span>`:''}</div><div class="actions" style="margin-top:10px"><button data-preview="${w.id}" data-name="${esc(w.name)}">미리 확인</button><button class="secondary" data-toggle="${w.id}" data-active="${w.active?0:1}">${w.active?'비활성화':'활성화'}</button><button class="danger" data-send="${w.id}" data-name="${esc(w.name)}">새 항목 보내기</button><button class="secondary" data-delete="${w.id}" data-name="${esc(w.name)}">삭제</button></div></div>`).join('')}
function renderRunResult(data){const runs=data.runs||[data];const totalNew=runs.reduce((a,r)=>a+Number(r.new_item_count||0),0);const totalMatched=runs.reduce((a,r)=>a+Number(r.matched_count||0),0);let html=`<div class="banner ${totalNew?'ok':'warn'}">확인 완료: 조건 일치 ${totalMatched}건, 새로 알려드릴 항목 ${totalNew}건.</div>`;for(const r of runs){html+=trustCard(r);html+=`<div class="alert-item"><h3>알림 확인 결과</h3><p><span class="pill">조건 일치 ${esc(r.matched_count)}건</span><span class="pill">새 항목 ${esc(r.new_item_count)}건</span><span class="pill">상태 ${esc(channelLabel(r.delivery&&r.delivery.status||'미리 확인'))}</span></p>`;const items=r.new_matches||[];if(items.length){html+=items.map(m=>`<div class="notice"><b>${esc(m.title||m.notice_id)}</b><br><span class="muted">${esc(m.source_name||sourceLabel({constraints:{sources:[m.source]}}))}</span><p>${esc(m.ai_summary||m.summary||m.evidence||'AI 요약 준비 중')}</p>${m.url?`<a href="${esc(m.url)}" target="_blank">원문 보기</a>`:''}</div>`).join('')}else{html+='<p class="muted">새로 알려드릴 항목이 없습니다. 이미 안내한 공고는 중복하지 않습니다.</p>'}if(r.digest_markdown)html+=`<details><summary>전송될 내용 보기</summary><div class="digest">${esc(r.digest_markdown)}</div></details>`;html+='</div>'}$('out').innerHTML=html}
async function loadCatalog(){const d=await api('/api/sources');state.sources=d.sources||{};renderSourcePanel(null)}
async function loadStatus(silent=false){try{if(!silent)setMsg('알림 목록을 불러오는 중...');const d=await api('/api/phase4/status');renderStatus(d);const updated=d.updated_at||new Date().toLocaleString('ko-KR',{timeZone:'Asia/Seoul'});const schedule=d.schedule_label||'평일 오전 9시 자동 확인';if(!silent)setMsg(`목록 업데이트: ${updated} · 자동 알림 주기: ${schedule}`,'ok')}catch(e){setMsg('상태 오류: '+e.message,'err')}}
async function createAlert(){try{$('createBtn').disabled=true;setMsg('관심 알림을 등록하는 중...');const d=await api('/api/phase4/watches',{name:$('name').value,query:$('query').value,delivery_channel:$('channel').value,delivery_recipient:($('recipient').value||'').trim()});setMsg(`관심 알림 등록 완료: ${d.watch.name}`,'ok');await loadStatus(true)}catch(e){setMsg('등록 오류: '+e.message,'err')}finally{$('createBtn').disabled=false}}
async function deleteAlert(id,name){try{if(!confirm(`${name||'관심 알림'}을 삭제하시겠습니까?`))return;setMsg('관심 알림을 삭제하는 중...');await api('/api/phase4/watches/delete',{watch_id:id});await loadStatus(true);setMsg('관심 알림을 삭제했습니다.','ok')}catch(e){setMsg('삭제 오류: '+e.message,'err')}}
async function toggleAlert(id,active){try{setMsg(active?'관심 알림을 활성화하는 중...':'관심 알림을 비활성화하는 중...');await api('/api/phase4/watches/toggle',{watch_id:id,active:!!active});await loadStatus(true);setMsg(active?'관심 알림을 활성화했습니다.':'관심 알림을 비활성화했습니다.','ok')}catch(e){setMsg('상태 변경 오류: '+e.message,'err')}}
async function cleanupDuplicates(){try{if(!confirm('같은 조건과 같은 수신자의 중복 알림을 정리하시겠습니까? 최신 알림만 남깁니다.'))return;const d=await api('/api/phase4/watches/cleanup-duplicates',{});await loadStatus(true);setMsg(`중복 알림 정리 완료: ${d.removed_count||0}개 삭제`,'ok')}catch(e){setMsg('중복 정리 오류: '+e.message,'err')}}
async function previewOne(id,name){try{setMsg(`${name||'알림'} 내용을 확인하고 설정된 전달 방법으로 보내는 중...`);const d=await api('/api/phase4/run',{watch_id:id,limit:20,dry_run:false});renderRunResult(d);await loadStatus(true);const st=d.delivery&&d.delivery.status||'unknown';setMsg(`미리 확인 및 전송 결과: ${st} / 새 항목 ${d.new_item_count||0}건`,st==='sent'?'ok':(st==='failed'?'err':'warn'))}catch(e){setMsg('확인/전송 오류: '+e.message,'err')}}
async function sendOne(id,name){try{if(!confirm('새 항목을 선택한 전달 방법으로 보내시겠습니까?'))return;setMsg(`${name||'알림'}을 보내는 중...`);const d=await api('/api/phase4/run',{watch_id:id,limit:20,dry_run:false});renderRunResult(d);await loadStatus(true);const st=d.delivery&&d.delivery.status||'unknown';setMsg(`전송 결과: ${st} / 새 항목 ${d.new_item_count||0}건`,st==='sent'?'ok':(st==='failed'?'err':'warn'))}catch(e){setMsg('전송 오류: '+e.message,'err')}}
async function previewAll(){try{$('runAllBtn').disabled=true;setMsg('전체 관심 알림을 확인하는 중...');const d=await api('/api/phase4/run-active',{limit:20,dry_run:true});renderRunResult(d);await loadStatus(true);setMsg(`전체 확인 완료: 새 항목 ${d.new_item_count||0}건`,d.new_item_count?'ok':'warn')}catch(e){setMsg('전체 확인 오류: '+e.message,'err')}finally{$('runAllBtn').disabled=false}}
document.addEventListener('click',e=>{const p=e.target.closest('[data-preview]');if(p)previewOne(Number(p.dataset.preview),p.dataset.name);const s=e.target.closest('[data-send]');if(s)sendOne(Number(s.dataset.send),s.dataset.name);const d=e.target.closest('[data-delete]');if(d)deleteAlert(Number(d.dataset.delete),d.dataset.name);const t=e.target.closest('[data-toggle]');if(t)toggleAlert(Number(t.dataset.toggle),Number(t.dataset.active))});
$('filterBtn').onclick=filter;$('criteria').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();filter();}});loadCatalog().then(loadStatus);
</script></body></html>"""

def explicit_source_filter(query: str, filters=None):
    """구 Phase3 vector endpoint에서도 사용자가 명시한 소스 의도를 강제한다.

    예: '나라장터에서 ai 관련 사업'은 DB 전체가 아니라 g2b만 검색해야 한다.
    """
    f=dict(filters or {})
    q=(query or '').lower()
    compact=q.replace(' ','')

    def hit(source: str) -> bool:
        return any(alias.lower().replace(' ','') in compact for alias in SOURCE_ALIASES.get(source, []))

    if hit('g2b'):
        f['source']='g2b'
    elif hit('bizinfo'):
        f['source']='bizinfo'
    elif hit('kstartup'):
        f['source']='kstartup'
    elif hit('kakaoimpact'):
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
        parsed=urllib.parse.urlparse(self.path)
        path=parsed.path
        if path in ('/','/phase4'):
            data=phase4_page().encode(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
        elif path=='/assets/hero-ai-monitoring.jpg':
            asset=ROOT/'assets'/'hero-ai-monitoring.jpg'
            if not asset.exists(): return _json(self,{'error':'asset not found'},404)
            data=asset.read_bytes(); self.send_response(200); self.send_header('Content-Type','image/jpeg'); self.send_header('Cache-Control','public, max-age=31536000, immutable'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
        elif path=='/api/health': _json(self,{'ok':True,'service':'phase3-web','db_path':str(DB_PATH)})
        elif path=='/api/sources':
            _json(self,{'sources':{k:{**v,'default':k in DEFAULT} for k,v in SOURCES.items()}})
        elif path=='/api/phase3/status':
            con=phase3_db.init_db(str(ensure_runtime_db())); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con); _json(self,phase3_db.status(con))
        elif path=='/api/phase4/status':
            con=phase3_db.init_db(str(ensure_runtime_db())); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con)
            status=phase4_watch.phase4_status(con); status['delivery_options']=['dry-run','email','kakao','telegram']; status['email_config']=delivery.email_config_status(); status['updated_at']=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M:%S KST'); status['schedule_label']='평일 오전 9시 자동 확인'; status['schedule_mode']='cron'; _json(self,status)
        elif path=='/api/cron/phase4/run-active':
            if not _cron_authorized(self):
                return _json(self,{'ok':False,'error':'unauthorized'},401)
            qs=urllib.parse.parse_qs(parsed.query)
            limit=int((qs.get('limit') or ['20'])[0] or 20)
            dry_run=_bool_param((qs.get('dry_run') or qs.get('dryRun') or ['0'])[0], default=False)
            result=_run_phase4_active(limit=limit,dry_run=dry_run)
            _json(self,{'ok':True,'dry_run':dry_run,'limit':limit,'result':result,'ran_at':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M:%S KST')})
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
            con=phase3_db.init_db(str(ensure_runtime_db())); vector_index.init_vector_tables(con)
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
            con=phase3_db.init_db(str(ensure_runtime_db())); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con)
            try:
                watch_id=phase4_watch.create_watch(con,body)
                return _json(self,{'ok':True,'watch':phase4_watch.get_watch(con,watch_id)})
            except Exception as e:
                return _json(self,{'error':str(e)},400)
        if path=='/api/phase4/watches/delete':
            con=phase3_db.init_db(str(ensure_runtime_db())); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con)
            watch_id=int(body.get('watch_id') or 0)
            if not watch_id: return _json(self,{'error':'watch_id is required'},400)
            ok=phase4_watch.delete_watch(con,watch_id)
            return _json(self,{'ok':ok,'watch_id':watch_id},200 if ok else 404)
        if path=='/api/phase4/watches/toggle':
            con=phase3_db.init_db(str(ensure_runtime_db())); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con)
            watch_id=int(body.get('watch_id') or 0)
            active=1 if bool(body.get('active')) else 0
            if not watch_id: return _json(self,{'error':'watch_id is required'},400)
            if not phase4_watch.get_watch(con,watch_id): return _json(self,{'error':'watch not found'},404)
            con.execute('UPDATE watches SET active=?, updated_at=CURRENT_TIMESTAMP WHERE id=?',(active,watch_id)); con.commit()
            return _json(self,{'ok':True,'watch':phase4_watch.get_watch(con,watch_id)})
        if path=='/api/phase4/watches/cleanup-duplicates':
            con=phase3_db.init_db(str(ensure_runtime_db())); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con)
            watches=phase4_watch.list_watches(con)
            seen={}; removed=[]
            for w in sorted(watches, key=lambda x: x.get('id') or 0, reverse=True):
                key=' '.join((w.get('query') or '').lower().split())+'|'+(w.get('delivery_recipient') or '')
                if key in seen:
                    if phase4_watch.delete_watch(con,int(w['id'])): removed.append(w['id'])
                else:
                    seen[key]=w['id']
            return _json(self,{'ok':True,'removed':removed,'removed_count':len(removed)})
        if path=='/api/phase4/run':
            con=phase3_db.init_db(str(ensure_runtime_db())); vector_index.init_vector_tables(con); phase4_watch.init_phase4_tables(con)
            watch_id=int(body.get('watch_id') or 0)
            if not watch_id: return _json(self,{'error':'watch_id is required'},400)
            return _json(self,phase4_watch.run_watch(con,watch_id,limit=int(body.get('limit') or 20),dry_run=bool(body.get('dry_run',True))))
        if path=='/api/phase4/run-active':
            return _json(self,_run_phase4_active(limit=int(body.get('limit') or 20),dry_run=bool(body.get('dry_run',True))))
        return _json(self,{'error':'not found'},404)

def main():
    global DB_PATH
    prepare_env()
    ap=argparse.ArgumentParser(); ap.add_argument('--host',default='127.0.0.1'); ap.add_argument('--port',type=int,default=8093); ap.add_argument('--db-path',default=str(DB_PATH))
    a=ap.parse_args(); DB_PATH=pathlib.Path(a.db_path)
    phase3_db.init_db(str(ensure_runtime_db())); print(f'Phase3 web app http://{a.host}:{a.port} db={DB_PATH}', flush=True)
    ThreadingHTTPServer((a.host,a.port),Handler).serve_forever()
if __name__=='__main__': main()
