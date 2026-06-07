import os, re, html, xml.etree.ElementTree as ET, urllib.parse, urllib.request, time
from se_monitor.models import Notice
def clean(s):
    if s is None: return ''
    return html.unescape(re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',s))).strip()
def parse_xml(text):
    root=ET.fromstring(text); out=[]
    for it in root.findall('.//item'):
        get=lambda name: clean(it.findtext(name) or '')
        tags=[x.strip() for x in get('hashTags').split(',') if x.strip()]
        out.append(Notice(source='bizinfo', source_id=get('pblancId') or get('seq') or get('link'), title=get('pblancNm') or get('title'), url=get('pblancUrl') or get('link'), organization=get('jrsdInsttNm') or get('author'), executing_org=get('excInsttNm'), category=get('pldirSportRealmLclasCodeNm') or get('lcategory'), target=get('trgetNm'), summary=get('bsnsSumryCn') or get('description'), published_at=get('creatPnttm') or get('pubDate'), application_period=get('reqstBeginEndDe') or get('reqstDt'), tags=tags, attachment_name=get('fileNm') or get('printFileNm'), attachment_url=get('flpthNm') or get('printFlpthNm')))
    return out
def _topic_keywords(criteria):
    stop=set('지원 사업 공고 모집 신청 대상 정보 모니터링 알려줘 찾아줘 찾아 검색 가능한 관련 대한 그리고 또는 있는 하는 합니다 기업 기관 사용 전체 일부 기준 조건 사회적 사회적기업 예비사회적기업 회사 받을 있어 수 산업 분야 내용 자료 위한 에서 으로 로 을 를 은 는 이 가 과 와 의 만 도 좀'.split())
    words=[w for w in re.findall(r'[가-힣A-Za-z0-9]+', criteria or '') if len(w)>1]
    out=[]
    compact=re.sub(r'\s+','',criteria or '').lower()
    if re.search(r'(?<![a-z])ai(?:관련|사업|도입|기반)?(?![a-z])', compact) or '인공지능' in compact:
        out += ['AI','인공지능']
    for w in words:
        if w in stop: continue
        if w.lower() in ['bizinfo','기업마당']: continue
        out.append(w)
    return list(dict.fromkeys(out))[:3]

def _read_url(url, timeout, retries):
    req=urllib.request.Request(url,headers={'User-Agent':'Hermes-social-enterprise-monitor/0.1'})
    last_error=None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req,timeout=timeout) as r:
                return r.read().decode('utf-8','ignore')
        except Exception as e:
            last_error=e
            if attempt < retries-1:
                time.sleep(0.8 * (attempt + 1))
    raise last_error

def _with_params(url, params):
    sep='&' if '?' in url else '?'
    return f'{url}{sep}{urllib.parse.urlencode(params)}'

def fetch(url=None, key=None, limit=20, criteria=''):
    if not url: return []
    sep='&' if '?' in url else '?'
    # Bizinfo RSS API uses `crtfcKey`; using generic `key` returns an RSS shell with 0 items.
    low=url.lower()
    if key and 'crtfckey=' not in low and 'key=' not in low:
        url=f'{url}{sep}crtfcKey={key}'
    try:
        timeout=max(3, min(20, int(os.getenv('BIZINFO_TIMEOUT') or '8')))
    except Exception:
        timeout=8
    try:
        retries=max(1, min(3, int(os.getenv('BIZINFO_RETRIES') or '2')))
    except Exception:
        retries=2
    keywords=_topic_keywords(criteria)
    urls=[url]
    # Bizinfo RSS endpoint accepts title/hashtag search using pblancNm/hashtags.
    # `searchKeyword` and `keyword` look plausible but currently return empty/unstable RSS responses.
    if keywords:
        urls=[]
        for kw in keywords:
            urls.append(_with_params(url, {'hashtags': kw}))
            urls.append(_with_params(url, {'pblancNm': kw}))
    seen=set(); out=[]; last_error=None
    for u in urls:
        try:
            data=_read_url(u, timeout, retries)
            for n in parse_xml(data):
                k=(n.source_id,n.url,n.title)
                if k in seen: continue
                seen.add(k); out.append(n)
                if len(out)>=limit: return out
        except Exception as e:
            last_error=e
            continue
    if out:
        return out[:limit]
    if last_error:
        raise last_error
    return []
