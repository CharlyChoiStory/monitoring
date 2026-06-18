import datetime as dt
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path
from se_monitor.models import Notice


def _load_local_env():
    """Load local .env for CLI/local server runs without printing secrets.

    Deployed environments should still use platform-managed env vars.
    """
    env_path = Path(__file__).resolve().parents[3] / '.env'
    if not env_path.exists():
        return
    for raw in env_path.read_text(errors='ignore').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_local_env()

BASE_URL = 'https://apis.data.go.kr/1230000/ad/BidPublicInfoService'
OPERATIONS = {
    'cnstwk': 'getBidPblancListInfoCnstwkPPSSrch',
    'servc': 'getBidPblancListInfoServcPPSSrch',
    'frgcpt': 'getBidPblancListInfoFrgcptPPSSrch',
    'thng': 'getBidPblancListInfoThngPPSSrch',
    'etc': 'getBidPblancListInfoEtcPPSSrch',
}

AI_TERMS = ['AI', '인공지능', '지능형', '챗봇', '알고리즘', 'RAG', '머신러닝', '딥러닝']
STOPWORDS = set('나라 장터 나라장터 조달 조달청 관련 찾아줘 찾아 줘 검색 내역 도입 입찰 계약 구매 공공 에서 정보 사업 공고 기한 기한이 마감 마감일 지나지 않은 않 지나 지난 안지난 남은 종료 종료된 진행중 접수중 현재 유효 으로 로 와 과 을 를 은 는 이 가 의 도 만 연계 연계한 연관 연결 활용 기반'.split())
STRUCTURED_FILTER_TERMS = set('계약방법 계약방식 입찰방법 공고일반 입찰방식 낙찰방법 계약구분 국제입찰구분 재입찰여부 수요기관 공사현장 공사기간 상생결제여부 wto품목번호'.split())
STRUCTURED_FILTER_VALUES = set('일반경쟁 제한경쟁 지명경쟁 수의계약 일반경쟁계약 제한경쟁계약 지명경쟁계약 수의 계약 전자입찰 수기입찰 적격심사제 협상에의한계약 총액계약 단가계약 국내입찰 국제입찰 재입찰허용 재입찰불허 허용 불허 건설공사 전문공사 정보통신용역 예 아니오'.split())


def _service_key():
    return os.getenv('G2B_SERVICE_KEY') or os.getenv('NARAJANGTEO_API_KEY') or os.getenv('G2B_API_KEY') or ''


def _deadline_intent(criteria):
    compact = re.sub(r'\s+', '', (criteria or '').lower())
    if any(p in compact for p in ['기한이지나지않은','기한안지난','기한이안지난','기한남은','마감전','마감안된','마감되지않은','지나지않은','안지난','진행중','접수중','현재접수','유효한']):
        return 'open'
    if any(p in compact for p in ['기한지난','기한이지난','마감지난','종료된','마감완료','지난공고','과거공고']):
        return 'expired'
    return None


def _normalize_word(w):
    w = (w or '').strip()
    for suf in ['으로부터','에서','에게','으로','까지','부터','처럼','보다','들을','에게','한테','께서','에는','만을','만은','과의','와의','관련','을','를','은','는','이','가','과','와','의','도','만','로']:
        if len(w) > len(suf) + 1 and w.endswith(suf):
            return w[:-len(suf)]
    return w


def _tokenize(criteria):
    return [_normalize_word(w) for w in re.findall(r'[가-힣A-Za-z0-9]+', criteria or '')]


def _keyword_groups(criteria):
    words = _tokenize(criteria)
    compact = re.sub(r'\s+', '', criteria or '').lower()
    groups = []
    if any(w.lower() in ('ai','인공지능') for w in words) or re.search(r'(?<![a-z])ai(?:관련|사업|도입|기반)?(?![a-z])', compact) or '인공지능' in compact:
        groups.append(AI_TERMS)
    for w in words:
        compact_w = w.replace(' ', '')
        if len(w) <= 1 or w in STOPWORDS:
            continue
        if w in STRUCTURED_FILTER_TERMS or compact_w in {t.replace(' ', '') for t in STRUCTURED_FILTER_TERMS}:
            continue
        if w in STRUCTURED_FILTER_VALUES or compact_w in {t.replace(' ', '') for t in STRUCTURED_FILTER_VALUES}:
            continue
        if compact_w.endswith('인') and compact_w[:-1] in {t.replace(' ', '') for t in STRUCTURED_FILTER_VALUES}:
            continue
        if w.lower() == 'ai' or w == '인공지능':
            continue
        if not any(w in g for g in groups):
            groups.append([w])
    return groups[:8]


def _compact_keywords(criteria):
    # Backward-compatible helper used by tests/UI diagnostics.
    return [g[0] for g in _keyword_groups(criteria)][:12]


def _term_present(text, term):
    low = (text or '').lower()
    tl = term.lower()
    if tl == 'ai':
        return bool(re.search(r'(?<![a-z])ai(?![a-z])', low))
    return bool(tl and tl in low)


def _keyword_score(text, keywords):
    return sum(1 for k in keywords or [] if _term_present(text, k))


def _groups_match(text, groups):
    # 복합 질의는 OR가 아니라 개념 그룹별 AND: 예) [AI 유의어] AND [기상정보]
    return all(any(_term_present(text, term) for term in group) for group in groups or [])


def _date_range(days=30):
    end = dt.datetime.now()
    start = end - dt.timedelta(days=days)
    return start.strftime('%Y%m%d0000'), end.strftime('%Y%m%d2359')


def _get_json(url, params):
    qs = urllib.parse.urlencode(params, doseq=True, safe='%')
    req = urllib.request.Request(f'{url}?{qs}', headers={'User-Agent':'Mozilla/5.0 social-enterprise-monitor/0.4'})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read(1000000).decode(r.headers.get_content_charset() or 'utf-8', errors='ignore')
    try:
        return json.loads(raw), raw
    except Exception:
        return {}, raw


def _items(payload):
    body = payload.get('response', {}).get('body', {}) if isinstance(payload, dict) else {}
    items = body.get('items', [])
    if isinstance(items, dict):
        items = items.get('item', [])
    if isinstance(items, dict):
        items = [items]
    return items if isinstance(items, list) else []


def _pick(d, *keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, ''):
            return str(v).strip()
    return ''


def _fmt_date(s):
    s = str(s or '')
    digits = re.sub(r'\D', '', s)
    if len(digits) >= 8:
        return f'{digits[:4]}-{digits[4:6]}-{digits[6:8]}'
    return ''


def _date_value(s):
    s = re.sub(r'\D', '', str(s or ''))
    if len(s) >= 8:
        try:
            return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))
        except Exception:
            return None
    return None


def _notice_is_open(n):
    d = _date_value(n.application_period or '')
    return d is not None and d >= dt.date.today()


def _notice_from_bid(item, kind='bid'):
    no = _pick(item, 'bidNtceNo')
    ord_no = _pick(item, 'bidNtceOrd')
    title = _pick(item, 'bidNtceNm', 'ntceNm') or f'나라장터 입찰공고 {no}'
    org = _pick(item, 'ntceInsttNm', 'dminsttNm', 'dmndInsttNm', 'orderInsttNm', 'insttNm') or '조달청/발주기관 확인'
    pub = _fmt_date(_pick(item, 'bidNtceDt', 'bidNtceDate', 'bidNtceBgnDt', 'pblancDate'))
    close = _fmt_date(_pick(item, 'bidClseDt', 'bidClseDate', 'opengDt', 'opengDate', 'bidNtceEndDt'))
    url = _pick(item, 'bidNtceUrl', 'bidNtceDtlUrl', 'ntceDtlUrl') or 'https://www.g2b.go.kr'
    amount = _pick(item, 'asignBdgtAmt', 'presmptPrce')
    if amount and re.fullmatch(r'\d+', amount):
        amount = f"{int(amount):,}원"
    structured_parts = [
        ('입찰방식', _pick(item, 'bidMethdNm')),
        ('낙찰방법', _pick(item, 'sucsfbidMthdNm')),
        ('계약방법', _pick(item, 'cntrctCnclsMthdNm')),
        ('계약구분', _pick(item, 'cntrctCnclsStleNm', 'cntrctTyNm')),
        ('국제입찰구분', _pick(item, 'intrbidYn', 'intrntnlBidYn')),
        ('재입찰여부', _pick(item, 'rbidPermsnYn', 'rbidYn')),
        ('수요기관', _pick(item, 'dminsttNm', 'dmndInsttNm')),
        ('WTO품목번호/공사종류', _pick(item, 'wtoPrdctCd', 'wtoPrdctNo', 'cstrnWorkTypeNm', 'indstrytyNm', 'prdctClsfcNoNm')),
        ('공사현장', _pick(item, 'cstrnWorkRgnNm', 'workPlcNm', 'workSiteNm')),
        ('공사기간', _pick(item, 'cstrnTerm', 'workPrd', 'cstrnPrd')),
        ('상생결제여부', _pick(item, 'smesBeneYn', 'winwinPaymntYn', 'smbsYn')),
    ]
    summary = ' / '.join(x for x in [
        '나라장터 입찰공고 API 수집',
        amount,
        _pick(item, 'ntceInsttNm'),
        *[f'{label}: {value}' for label, value in structured_parts if value],
    ] if x)
    return Notice(source='g2b', source_id=f'g2b-{kind}-{no}-{ord_no}', title=title, url=url, organization=org, category='나라장터 입찰공고', summary=summary, published_at=pub, application_period=close, tags=['나라장터 G2B','입찰공고','조달청'])


def _api_search_titles(groups):
    # 공공데이터 API의 bidNtceNm은 단일 문자열 부분검색이므로 가장 구체적인 단어를 우선 사용한다.
    terms = []
    for group in groups:
        non_ai = [t for t in group if t not in AI_TERMS]
        terms.extend(non_ai or group[:1])
    return list(dict.fromkeys(terms)) or ['']


def fetch(limit=20, criteria='', days=30):
    key = _service_key()
    if not key:
        raise RuntimeError('G2B_SERVICE_KEY 환경변수가 없습니다.')
    deadline_intent = _deadline_intent(criteria)
    groups = _keyword_groups(criteria)
    if deadline_intent == 'open' and groups:
        days = max(days, 180)
    bgn, end = _date_range(days)
    per = 100 if groups else max(1, min(100, limit))
    try:
        configured_pages = int(os.getenv('G2B_MAX_PAGES') or ('4' if deadline_intent == 'open' and groups else '2'))
    except Exception:
        configured_pages = 4 if deadline_intent == 'open' and groups else 2
    max_pages = max(1, min(8, configured_pages)) if groups else 1

    search_titles = _api_search_titles(groups) if groups else ['']
    errors, seen, notices, scored = [], set(), [], []
    for title_term in search_titles:
        for kind, op in OPERATIONS.items():
            for page in range(1, max_pages + 1):
                params = {
                    'ServiceKey': key,
                    'type': 'json',
                    'numOfRows': per,
                    'pageNo': page,
                    'inqryDiv': '1',
                    'inqryBgnDt': bgn,
                    'inqryEndDt': end,
                }
                if title_term:
                    params['bidNtceNm'] = title_term
                try:
                    payload, raw = _get_json(f"{BASE_URL}/{op}", params)
                    items = _items(payload)
                    if not items:
                        break
                    for item in items:
                        n = _notice_from_bid(item, kind)
                        sid = n.source_id or f'{kind}-{n.title}-{n.published_at}'
                        if sid in seen:
                            continue
                        seen.add(sid)
                        if deadline_intent == 'open' and not _notice_is_open(n):
                            continue
                        if deadline_intent == 'expired' and _notice_is_open(n):
                            continue
                        txt = ' '.join([n.title or '', n.summary or '', n.organization or '', n.category or ''])
                        if groups:
                            if _groups_match(txt, groups):
                                score = sum(_keyword_score(txt, g) for g in groups)
                                scored.append((score, n))
                        else:
                            notices.append(n)
                            if len(notices) >= limit:
                                break
                    if not groups and len(notices) >= limit:
                        break
                except Exception as e:
                    errors.append(f'{kind}:{e}')
                    break
            if not groups and len(notices) >= limit:
                break
        if groups and len(scored) >= max(limit * 3, limit + 10):
            break

    if groups:
        notices = [n for _, n in sorted(scored, key=lambda x: x[0], reverse=True)]
    if not notices and errors:
        raise RuntimeError('; '.join(errors))
    return notices[:limit]
