#!/usr/bin/env python3
from __future__ import annotations
import argparse, concurrent.futures, dataclasses, datetime as dt, html, json, math, os, pathlib, re, sys, time, urllib.parse, urllib.request
from collections import Counter
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ROOT=pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from se_monitor.collectors import bizinfo,kstartup,g2b
from se_monitor.db import upsert
from se_monitor.models import Notice
from se_monitor.notify import send_kakao_personal

def load_dotenv():
    env_path=ROOT/'.env'
    if not env_path.exists(): return
    for line in env_path.read_text(encoding='utf-8').splitlines():
        line=line.strip()
        if not line or line.startswith('#') or '=' not in line: continue
        k,v=line.split('=',1); k=k.strip(); v=v.strip().strip('"').strip("'")
        os.environ.setdefault(k,v)

REPORTS=ROOT/'reports'; DEFAULT_KAKAO_COMMAND='mcporter call mcp-gateway.KakaotalkChat-MemoChat message={message}'
STOP=set('지원 사업 공고 모집 신청 대상 정보 모니터링 알려줘 찾아줘 가능한 관련 대한 그리고 또는 있는 하는 합니다 기업 기관 사용 전체 일부 기준 조건 사회적 사회적기업 예비사회적기업 회사 받을 있어 수 산업 분야 내용 자료 위한 에서 으로 로 을 를 은 는 이 가 과 와 의 만 도 좀 기한 마감 마감일 기한이 지나지 않은 않 지나 지난 안지난 남은 종료 종료된 진행중 접수중 현재 유효 금액 예산 사업비 지원금 원 만원 천만원 백만원 억원 이하 미만 이상 초과 이내 내외 규모 연계 연계한 활용 활용한 기반 기반한'.split())
ROUTING_TERMS=set('나라장터 나라 장터 g2b 조달 조달청 입찰 계약 낙찰 발주 구매 용역 물품 공사 공고 api 벤처나라 s2b 학교장터 기업마당 bizinfo k-startup kstartup 창업지원포털 카카오임팩트'.split())
PROCUREMENT_GENERIC_TERMS=set('나라장터 나라 장터 g2b 조달 조달청 입찰 계약 낙찰 발주 구매 용역 물품 공사 공고 api 정보를 정보 찾아주세요 찾아줘 관련 위한'.split())
SOCIAL={'공공조달':['조달','나라장터','벤처나라','입찰','계약','공공구매','우선구매','수의계약','입점'],'판로':['판로','마케팅','판매','유통','e-store','estore','36.5','전시','박람회','해외진출','수출'],'자금':['정책자금','융자','대출','보증','사업비','운영비','임대료','후원','모금'],'인력':['일자리','고용','채용','인건비','인력','회계','행정','실무','파견'],'디지털':['디지털전환','DX','AI','인공지능','데이터','자동화','IT','기술'],'돌봄복지':['돌봄','복지','취약계층','노인','장애인','아동','지역사회','자립'],'환경기후':['환경','기후','탄소','에너지','녹색','기후테크'],'법규':['법령','조례','고시','규정','컴플라이언스','인증','지정','변경','개정'],'사회적경제':['사회적기업','예비사회적기업','사회적경제','소셜벤처','협동조합','마을기업','자활기업','비영리','임팩트']}
STRONG_INTENTS={
    '장애인 고용':['장애인 고용','장애인고용','장애인 채용','장애인 일자리','장애인 인건비','장애인 고용환경'],
    '공공구매/판로':['공공구매','우선구매','판로','입점','e-store','36.5','벤처나라'],
    '돌봄':['돌봄','돌봄서비스','노인 돌봄','아동 돌봄'],
    '디지털전환':['디지털전환','DX','AI','자동화','데이터'],
    '법령/조례':['법령','조례','컴플라이언스','개정','변경'],
    '바이오':['바이오','bio','바이오헬스','헬스케어','제약','의료기기','생명공학','의생명','바이오테크','바이오산업'],
}
DOMAIN_INTENT_TERMS={
    # '진단'은 기업 사전진단/역량진단 같은 일반 표현에 자주 등장하므로 바이오 단독 판정어에서 제외한다.
    '바이오':['바이오','bio','바이오헬스','헬스케어','제약','의료기기','생명공학','의생명','바이오테크','바이오산업','의약품','의료','임상','백신']
}
SOURCE_ALIASES={
    'g2b':['나라장터','나라 장터','g2b','국가종합전자조달','국가 종합 전자 조달','국가전자조달','전자조달','조달청','조달','입찰','발주','계약내역','도입내역','구매내역','공공조달'],
    'kstartup':['k-startup','kstartup','k startup','케이스타트업','케이 스타트업','창업진흥원','창업지원포털','창업지원 포털','창업포털','창업 포털','창업패키지','초기창업','창업기업'],
    # '지원사업'은 너무 일반적인 표현이라 기업마당 단독 라우팅 조건으로 쓰지 않는다.
    'bizinfo':['기업마당','기업 마당','bizinfo','비즈인포','중소벤처기업부','중소 벤처 기업부','중기부'],
    'kakaoimpact':['카카오임팩트','kakaoimpact','kakao impact','테크포임팩트'],
}


def _source_alias_hit(text, source):
    compact=(text or '').lower().replace(' ','')
    return any(alias.lower().replace(' ','') in compact for alias in SOURCE_ALIASES.get(source,[]))

# 실수집 검증이 완료된 소스만 노출한다. 단순 HTML/JS challenge/fallback 바로가기만 가능한 소스는 제외.
SOURCES={'bizinfo':{'name':'기업마당 Bizinfo','org':'중소벤처기업부','kind':'지원사업','url':'https://www.bizinfo.go.kr'},'kstartup':{'name':'K-Startup','org':'창업진흥원','kind':'창업/지원사업','url':'https://www.k-startup.go.kr'},'g2b':{'name':'나라장터 G2B','org':'조달청','kind':'조달/입찰','url':'https://www.g2b.go.kr'},'kakaoimpact':{'name':'카카오임팩트','org':'카카오임팩트','kind':'기술/임팩트','url':'https://www.kakaoimpact.org'}}
DEFAULT=['bizinfo','kstartup','g2b','kakaoimpact']
COLLECT_CACHE={}
COLLECT_CACHE_TTL=180

def infer_sources_from_query(criteria):
    text=(criteria or '').lower().replace(' ', '')
    picked=[]
    removed_rules=[
        ('벤처나라',['벤처나라','벤처 나라','우선구매']),
        ('학교장터 S2B',['학교장터','학교 장터','s2b','교육기관조달']),
        ('e-store 36.5',['e-store','estore','36.5','사회적기업상품','사회적기업판로']),
        ('함께일하는재단',['함께일하는재단']),
        ('열매나눔재단',['열매나눔재단']),
        ('아산나눔재단',['아산나눔재단']),
        ('신나는조합',['신나는조합']),
    ]
    raw=(criteria or '')
    raw_compact=raw.lower().replace(' ','')
    removed_hits=[]
    for name,terms in removed_rules:
        if any(t.lower().replace(' ','') in raw_compact for t in terms):
            removed_hits.append(name)
    if removed_hits:
        names=', '.join(dict.fromkeys(removed_hits))
        return [], f'{names}은 현재 실제 자동 수집이 검증되지 않아 모니터링 대상에서 제외했습니다. 수집 가능한 소스만 사용하려면 기업마당, K-Startup, 나라장터 G2B, 카카오임팩트 기준으로 질문해 주세요.'
    for src in ['g2b','kstartup','bizinfo','kakaoimpact']:
        if _source_alias_hit(raw, src):
            picked.append(src)
    # 조달/입찰 질문은 실제 데이터 수집이 검증된 나라장터 G2B만 검색한다.
    if 'g2b' in picked:
        out=['g2b'] if 'g2b' in SOURCES else []
        return out, '질문에 나라장터/조달 관련 표현이 있어 실제 수집 가능한 나라장터 G2B만 검색합니다.'
    if picked:
        out=list(dict.fromkeys([s for s in picked if s in SOURCES]))
        return out, '질문에 특정 사이트/소스명이 있어 해당 소스 중심으로 검색합니다.'
    return list(dict.fromkeys([s for s in DEFAULT if s in SOURCES])), '특정 소스명이 없어 기본 전체 소스를 자동 검색합니다.'

def prepare_env():
    load_dotenv()
    b=pathlib.Path('/opt/data/home/.npm-global/bin')
    if b.exists(): os.environ['PATH']=str(b)+os.pathsep+os.environ.get('PATH','')
    os.environ.setdefault('KAKAO_SEND_COMMAND',DEFAULT_KAKAO_COMMAND); os.environ.setdefault('KAKAO_MESSAGE_MAX_CHARS','200'); os.environ.setdefault('KAKAO_RECEIVER','me')
def make_notice(src,title,url,summary='',org='',category=''):
    m=SOURCES[src]; return Notice(source=src,source_id=src+'-'+re.sub(r'\W+','-',title)[:80],title=title.strip()[:300],url=url,summary=(summary or title).strip()[:800],organization=org or m['org'],category=category or m['kind'],application_period='',published_at='',target='',tags=[m['name'],m['kind']])

def extract_region(text):
    text=text or ''
    regions=['서울','경기','인천','부산','대구','광주','대전','울산','세종','강원','충북','충남','전북','전남','경북','경남','제주','전국']
    for r in regions:
        if r in text: return r
    return '전국/공고문 확인'

PLACEHOLDERS={'','공고문 확인','공고문 확인 필요','확인 필요','None','none','null'}
def clean_value(v):
    s=' '.join(str(v or '').split())
    return '' if s in PLACEHOLDERS else s

def extract_first_date(text):
    text=text or ''
    m=re.search(r'(20\d{2})[-.년/]\s?(\d{1,2})[-.월/]\s?(\d{1,2})', text)
    if m: return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m=re.search(r'(\d{2})[.]\s?(\d{1,2})[.]\s?(\d{1,2})', text)
    if m: return f"20{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return ''

def extract_deadline(text):
    text=text or ''
    m=re.search(r'마감일자\s*(20\d{2})[-.년/]\s?(\d{1,2})[-.월/]\s?(\d{1,2})', text)
    if m: return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m=re.search(r'(20\d{2})[-.년/]\s?(\d{1,2})[-.월/]\s?(\d{1,2}).{0,16}(마감|까지|접수|신청)', text)
    if m: return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    if any(w in text for w in ['상시','수시']): return '상시/공고문 확인'
    m=re.search(r'D[- ]?(\d{1,3})', text, re.I)
    if m: return 'D-'+m.group(1)
    return extract_first_date(text) or '공고문 확인'

def parse_deadline_date(value):
    text=str(value or '')
    if any(w in text for w in ['상시','수시']):
        return None
    m=re.search(r'(20\d{2})[-.년/]\s?(\d{1,2})[-.월/]\s?(\d{1,2})', text)
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None

def deadline_state(value, today=None):
    today=today or dt.date.today()
    d=parse_deadline_date(value)
    text=str(value or '')
    if d is None:
        if any(w in text for w in ['상시','수시']):
            return {'status':'open','label':'상시 접수','sort':0,'days_left':None}
        return {'status':'unknown','label':'기한 확인 필요','sort':1,'days_left':None}
    days=(d-today).days
    if days < 0:
        return {'status':'expired','label':f'기한 지남 · {abs(days)}일 경과','sort':2,'days_left':days}
    if days == 0:
        return {'status':'open','label':'오늘 마감','sort':0,'days_left':0}
    return {'status':'open','label':f'D-{days}', 'sort':0, 'days_left':days}


def parse_money_value(text):
    """한국어/숫자 금액 표현을 원 단위 정수로 정규화한다. 예: 8천만원 -> 80,000,000"""
    s=str(text or '').replace(',','').replace(' ','').lower()
    if not s: return None
    m=re.search(r'(\d+(?:\.\d+)?)(억원|억|천만원|백만원|만원|원)',s)
    if not m:
        # API 원시 필드처럼 값 전체가 순수 숫자인 경우만 원 단위로 본다. 본문 속 2026년도 같은 연도는 금액이 아니다.
        return int(s) if re.fullmatch(r'\d{6,}',s) else None
    n=float(m.group(1)); unit=m.group(2)
    mult={'억원':100000000,'억':100000000,'천만원':10000000,'백만원':1000000,'만원':10000,'원':1}[unit]
    return int(n*mult)


def parse_amount_constraint(criteria):
    """자연어 금액 비교 조건을 구조화한다. 예: 8천만원 미만 -> {'op':'lt','value':80000000}"""
    raw=str(criteria or '').lower()
    compact=re.sub(r'\s+','',raw).replace(',','')
    money_pat=r'\d+(?:\.\d+)?(?:억원|억|천만원|백만원|만원|원)|\d{4,}원?'
    m=re.search(rf'({money_pat})(이하|미만|보다작|보다적|아래|이내|내외|이상|초과|보다크|보다많|넘는|넘어)',compact)
    if not m:
        m=re.search(rf'(이하|미만|보다작|보다적|아래|이내|내외|이상|초과|보다크|보다많|넘는|넘어)({money_pat})',compact)
        if not m: return None
        op_word, amount_text=m.group(1), m.group(2)
    else:
        amount_text, op_word=m.group(1), m.group(2)
    value=parse_money_value(amount_text)
    if value is None: return None
    if op_word in ('미만','보다작','보다적','아래'):
        op='lt'
    elif op_word in ('이하','이내','내외'):
        op='lte'
    elif op_word in ('초과','보다크','보다많','넘는','넘어'):
        op='gt'
    else:
        op='gte'
    return {'op':op,'value':value,'text':amount_text,'word':op_word}


REGION_ALIASES={
    '서울':['서울','서울시','서울특별시'], '경기':['경기','경기도'], '인천':['인천','인천시','인천광역시'],
    '부산':['부산','부산시','부산광역시'], '대구':['대구','대구시','대구광역시'], '광주':['광주','광주시','광주광역시'],
    '대전':['대전','대전시','대전광역시'], '울산':['울산','울산시','울산광역시'], '세종':['세종','세종시'],
    '강원':['강원','강원도','강원특별자치도'], '충북':['충북','충청북도'], '충남':['충남','충청남도'],
    '전북':['전북','전라북도','전북특별자치도'], '전남':['전남','전라남도'], '경북':['경북','경상북도'],
    '경남':['경남','경상남도'], '제주':['제주','제주도','제주특별자치도'], '전국':['전국']
}
TARGET_ALIASES={
    '예비사회적기업':['예비사회적기업','예비 사회적기업','예비사회적 기업'],
    '사회적기업':['사회적기업','사회적 기업'], '사회적경제':['사회적경제','사회적 경제'],
    '소셜벤처':['소셜벤처','소셜 벤처'], '협동조합':['협동조합','협동 조합'],
    '창업기업':['창업기업','스타트업','초기창업','예비창업'], '중소기업':['중소기업','중소 업체','중소벤처기업'],
    '장애인 고용 기업':['장애인 고용 기업','장애인고용기업','장애인 고용','장애인 채용'],
}

def parse_region_constraints(criteria):
    compact=re.sub(r'\s+','',str(criteria or '').lower())
    found=[]
    for canon,aliases in REGION_ALIASES.items():
        if any(a.lower().replace(' ','') in compact for a in aliases):
            found.append(canon)
    return list(dict.fromkeys(found))

def parse_target_constraints(criteria):
    compact=re.sub(r'\s+','',str(criteria or '').lower())
    found=[]
    for canon,aliases in TARGET_ALIASES.items():
        if any(a.lower().replace(' ','') in compact for a in aliases):
            # 예비사회적기업은 사회적기업 문자열을 포함하지만, 사용자 의도는 더 좁은 예비 대상이다.
            if canon=='사회적기업' and '예비사회적기업' in found:
                continue
            found.append(canon)
    return list(dict.fromkeys(found))

def parse_exclusion_terms(criteria):
    q=str(criteria or '')
    terms=[]
    for m in re.finditer(r'([가-힣A-Za-z0-9+.#-]{2,20})\s*(?:제외하고|제외|빼고|말고|아닌|없는)', q):
        term=normalize_token(m.group(1).lower())
        if term and term not in STOP:
            terms.append(term)
    return list(dict.fromkeys(terms))

def parse_deadline_window(criteria):
    compact=re.sub(r'\s+','',str(criteria or '').lower())
    if any(p in compact for p in ['마감임박','곧마감','임박공고']):
        return 7
    m=re.search(r'(\d{1,3})일(?:이내|안|내).*마감|마감.*(\d{1,3})일(?:이내|안|내)', compact)
    if m:
        return int(m.group(1) or m.group(2))
    return None

def parse_deadline_month(criteria, today=None):
    compact=re.sub(r'\s+','',str(criteria or '').lower())
    today=today or dt.date.today()
    if '이번달' in compact or '이번월' in compact:
        return (today.year,today.month)
    if '다음달' in compact or '내달' in compact:
        y=today.year + (1 if today.month==12 else 0)
        m=1 if today.month==12 else today.month+1
        return (y,m)
    m=re.search(r'(20\d{2})년(\d{1,2})월|(?<!\d)(\d{1,2})월마감', compact)
    if m:
        if m.group(1): return (int(m.group(1)),int(m.group(2)))
        return (today.year,int(m.group(3)))
    return None

CONTRACT_METHOD_ALIASES={
    '일반경쟁':['일반경쟁','일반 경쟁','일반경쟁계약','일반 경쟁 계약'],
    '제한경쟁':['제한경쟁','제한 경쟁','제한경쟁계약','제한 경쟁 계약'],
    '지명경쟁':['지명경쟁','지명 경쟁','지명경쟁계약','지명 경쟁 계약'],
    '수의계약':['수의계약','수의 계약'],
}


def parse_contract_method_constraints(criteria):
    compact=re.sub(r'\s+','',str(criteria or '').lower())
    if not any(token in compact for token in ['계약방법','계약방식','입찰방법','공고일반']):
        return []
    picked=[]
    for method,aliases in CONTRACT_METHOD_ALIASES.items():
        if any(alias.lower().replace(' ','') in compact for alias in aliases):
            picked.append(method)
    return picked


G2B_NOTICE_GENERAL_ALIASES={
    'bid_method': {'전자입찰':['전자입찰','전자 입찰'], '수기입찰':['수기입찰','수기 입찰']},
    'award_method': {'적격심사제':['적격심사제','적격 심사제','적격심사'], '협상에의한계약':['협상에의한계약','협상에 의한 계약','협상']},
    'contract_type': {'총액계약':['총액계약','총액 계약'], '단가계약':['단가계약','단가 계약']},
    'international_bid': {'국내입찰':['국내입찰','국내 입찰','국제입찰구분:N','국제입찰구분: N','intrbidYn:N','N'], '국제입찰':['국제입찰','국제 입찰','국제입찰구분:Y','국제입찰구분: Y','intrbidYn:Y','Y']},
    'rebid_allowed': {'허용':['재입찰허용','재입찰 허용','허용되는','허용','재입찰여부:Y','재입찰여부: Y'], '불허':['재입찰불허','재입찰 불허','불허','재입찰여부:N','재입찰여부: N']},
    'winwin_payment': {'예':['상생결제예','상생결제 여부 예','상생결제여부 예','상생결제여부가 예','상생결제 가능','상생결제여부:Y','상생결제여부: Y','예'], '아니오':['상생결제아니오','상생결제 여부 아니오','상생결제여부 아니오','상생결제여부가 아니오','상생결제 불가','상생결제여부:N','상생결제여부: N','아니오']},
    'wto_item': {'건설공사':['건설공사','건설 공사','공사'], '전문공사':['전문공사','전문 공사'], '정보통신용역':['정보통신용역','정보 통신 용역']},
}
G2B_TEXT_FIELDS=['demand_agency','work_site']
G2B_NUMERIC_FIELDS=['work_period_days']


def parse_g2b_notice_general_constraints(criteria):
    raw=str(criteria or '')
    compact=re.sub(r'\s+','',raw.lower())
    out={}
    for key,choices in G2B_NOTICE_GENERAL_ALIASES.items():
        picked=[]
        for canonical,aliases in choices.items():
            if any(alias.lower().replace(' ','') in compact for alias in aliases):
                picked.append(canonical)
        if picked:
            out[key]=picked
    m=re.search(r'수요기관(?:이|은|는|으로|에서)?\s*([가-힣A-Za-z0-9]+?)(?:인|인\s| 공고| 사업| 찾아|$)', raw)
    if m:
        out['demand_agency']=[m.group(1).strip()]
    m=re.search(r'(?:공사현장|현장)(?:이|은|는|으로|에서)?\s*([가-힣A-Za-z0-9\s]+?)(?:인|에 있는| 공고| 사업| 찾아|$)', raw)
    if m:
        out['work_site']=[' '.join(m.group(1).split())]
    m=re.search(r'공사기간\s*(\d{1,4})\s*일\s*(이상|초과|이하|미만|인|짜리)?', raw)
    if m:
        op={'이상':'gte','초과':'gt','이하':'lte','미만':'lt'}.get(m.group(2) or '인','eq')
        out['work_period_days']={'op':op,'value':int(m.group(1))}
    return out


def parse_query_constraints(criteria):
    """자연어 질문을 구조화 조건으로 분리한다.
    RAG는 '무엇'을 찾는지 담당하고, 이 함수는 '기한/금액/지역/대상/제외어/계약방법' 같은 하드 필터를 담당한다.
    """
    raw=(criteria or '').lower()
    compact=re.sub(r'\s+','',raw)
    deadline=None
    open_patterns=[
        '기한이지나지않은','기한안지난','기한이안지난','기한남은','마감전','마감이전','마감안된','마감되지않은',
        '아직마감되지않은','지나지않은','지나지않았','안지난','남아있는','진행중','접수중','현재접수','유효한',
    ]
    expired_patterns=[
        '기한지난','기한이지난','마감지난','마감이지난','종료된','마감완료','지난공고','과거공고',
    ]
    if any(p in compact for p in open_patterns):
        deadline='open'
    elif any(p in compact for p in expired_patterns):
        deadline='expired'
    deadline_within_days=parse_deadline_window(criteria)
    if deadline_within_days is not None and deadline is None:
        deadline='open'
    return {
        'deadline':deadline,
        'amount':parse_amount_constraint(criteria),
        'regions':parse_region_constraints(criteria),
        'targets':parse_target_constraints(criteria),
        'exclude_terms':parse_exclusion_terms(criteria),
        'deadline_within_days':deadline_within_days,
        'deadline_month':parse_deadline_month(criteria),
        'contract_method':parse_contract_method_constraints(criteria),
        'g2b_notice_general':parse_g2b_notice_general_constraints(criteria),
    }

def _constraint_text(m):
    return ' '.join(str(m.get(k) or '') for k in ['title','summary','region','target','support_field','category','organization','executing_org','source_name','source_kind','search_text','display_deadline','deadline','application_period','contract_method','bid_method','notice_general']).lower()

def notice_satisfies_constraints(m, constraints):
    constraints=constraints or {}
    text=_constraint_text(m)
    regions=constraints.get('regions') or []
    if regions and '전국' not in regions:
        rtext=' '.join(str(m.get(k) or '') for k in ['region','summary','title','search_text']).lower()
        if not any(any(alias.lower() in rtext for alias in REGION_ALIASES.get(r,[r])) or '전국' in rtext for r in regions):
            return False
    targets=constraints.get('targets') or []
    if targets:
        target_text=' '.join(str(m.get(k) or '') for k in ['target','summary','title','search_text']).lower().replace(' ','')
        for target in targets:
            aliases=[a.lower().replace(' ','') for a in TARGET_ALIASES.get(target,[target])]
            if not any(a in target_text for a in aliases):
                return False
    for term in constraints.get('exclude_terms') or []:
        if str(term).lower().replace(' ','') in text.replace(' ',''):
            return False
    contract_methods=constraints.get('contract_method') or []
    if contract_methods:
        contract_text=' '.join(str(m.get(k) or '') for k in ['contract_method','summary','search_text','notice_general','title']).lower().replace(' ','')
        if not any(any(alias.lower().replace(' ','') in contract_text for alias in CONTRACT_METHOD_ALIASES.get(method,[method])) for method in contract_methods):
            return False
    g2b=constraints.get('g2b_notice_general') or {}
    if g2b:
        g2b_text=' '.join(str(m.get(k) or '') for k in ['summary','search_text','notice_general','title','bid_method','award_method','contract_type','international_bid','rebid_allowed','demand_agency','work_site','wto_item','winwin_payment']).lower().replace(' ','')
        for field, expected in g2b.items():
            if field=='work_period_days':
                period_text=' '.join(str(m.get(k) or '') for k in ['work_period_days','summary','search_text','notice_general']).lower()
                day_values=[]
                explicit=m.get('work_period_days')
                if isinstance(explicit,(int,float)):
                    day_values.append(int(explicit))
                day_values.extend(int(x) for x in re.findall(r'(?:공사기간|기간|금차|총)\D{0,8}(\d{1,4})\s*일', period_text))
                if not day_values:
                    return False
                op=expected.get('op'); value=expected.get('value')
                checks={'lt':lambda n:n<value,'lte':lambda n:n<=value,'gt':lambda n:n>value,'gte':lambda n:n>=value,'eq':lambda n:n==value}
                if not any(checks.get(op,checks['eq'])(n) for n in day_values):
                    return False
                continue
            if field in G2B_TEXT_FIELDS:
                if not any(str(v).lower().replace(' ','') in g2b_text for v in expected):
                    return False
                continue
            aliases=G2B_NOTICE_GENERAL_ALIASES.get(field,{})
            if not any(any(alias.lower().replace(' ','') in g2b_text for alias in aliases.get(v,[v])) for v in expected):
                return False
    deadline=constraints.get('deadline')
    dvalue=m.get('display_deadline') or m.get('deadline') or m.get('application_period')
    ds=m.get('deadline_status') or deadline_state(dvalue)
    if deadline:
        if deadline=='open':
            # 사용자가 명시적으로 "기한이 지나지 않은"을 요구하면, 확인 불가/지난 항목은 보여주지 않는다.
            if ds.get('status')!='open': return False
        if deadline=='expired':
            if ds.get('status')!='expired': return False
    within=constraints.get('deadline_within_days')
    if within is not None:
        if ds.get('status')!='open' or ds.get('days_left') is None or ds.get('days_left')<0 or ds.get('days_left')>within:
            return False
    month=constraints.get('deadline_month')
    if month:
        d=parse_deadline_date(dvalue)
        if not d or (d.year,d.month)!=tuple(month):
            return False
    amount_c=constraints.get('amount')
    if amount_c:
        corpus=' '.join(str(m.get(k) or '') for k in ['amount','summary','title','search_text'])
        amt=parse_money_value(m.get('amount')) or parse_money_value(corpus)
        # 금액 조건이 명시된 경우 금액 확인 불가 항목은 안전하게 제외한다.
        if amt is None: return False
        op=amount_c.get('op'); value=amount_c.get('value')
        if op=='lt' and not (amt < value): return False
        if op=='lte' and not (amt <= value): return False
        if op=='gt' and not (amt > value): return False
        if op=='gte' and not (amt >= value): return False
    return True


def extract_view_count(text):
    text=text or ''
    m=re.search(r'(?:조회|조회수)\s*([0-9][0-9,]*)', text)
    if m: return m.group(1)
    return clean_value('')

def clean_display_title(title):
    t=' '.join(str(title or '').split())
    if not t: return ''
    # K-Startup/Bizinfo 목록 텍스트가 카테고리·D-day·마감일자·기관·조회수를 한 줄에 붙여 주는 경우가 있어
    # 카드 메인 타이틀에는 실제 공고명만 남긴다.
    t=re.sub(r'^(?:사업소식|공지사항|보도자료)\s*\d{2}[.-]\d{1,2}[.-]\d{1,2}\s+', '', t).strip()
    t=re.sub(r'^(?:[가-힣A-Za-z/ㆍ·& ]{1,24})\s+D-?\d+\s+마감일자\s+20\d{2}[-.]\d{1,2}[-.]\d{1,2}\s+', '', t).strip()
    t=re.sub(r'^D-?\d+\s+마감일자\s+20\d{2}[-.]\d{1,2}[-.]\d{1,2}\s+', '', t).strip()
    t=re.sub(r'\s+(?:조회|조회수)\s*[0-9][0-9,]*\s*$', '', t).strip()
    # 끝에 기관명이 붙는 패턴 제거. 단, 실제 제목 안의 기관명은 보존하기 위해 마지막 토큰만 제거한다.
    for org in ['창업진흥원','중소벤처기업진흥공단','중소벤처기업부','조달청','한국사회적기업진흥원','카카오임팩트']:
        if t.endswith(' '+org):
            t=t[:-(len(org)+1)].strip()
    return t or str(title or '').strip()

def extract_amount(text):
    text=text or ''
    m=re.search(r'(최대\s*)?\d{1,3}(?:,\d{3})+\s*원', text)
    if m: return m.group(0).replace(' ','')
    m=re.search(r'(최대\s*)?\d+(?:\.\d+)?\s*(억원|천만원|백만원|만원|원)', text)
    if m: return m.group(0).replace(' ','')
    return '비금전/서비스 지원' if any(w in text for w in ['컨설팅','교육','멘토링','바우처','판로']) else '공고문 확인'


def infer_target(text):
    text=text or ''
    targets=[]
    for t in ['예비사회적기업','사회적기업','사회적경제','소셜벤처','협동조합','장애인 고용 기업','중소기업','창업기업','비영리']:
        if t in text: targets.append(t)
    return ', '.join(dict.fromkeys(targets)) or '공고문 확인'

def infer_support_field(text, category=''):
    text=(text or '')+' '+(category or '')
    fields=[]
    mapping={'돌봄':['돌봄','복지','노인','장애인','아동'], '장애인 고용':['장애인','고용','인건비'], '공공구매/판로':['공공구매','우선구매','판로','입점','e-store','36.5','마케팅','유통'], '사업화/자금':['사업화','지원금','사업비','운영비','융자','대출'], '디지털전환':['디지털','DX','AI','자동화','데이터'], '법령/조례':['법령','조례','컴플라이언스','인증','개정']}
    low=text.lower()
    for label, terms in mapping.items():
        if any(term.lower() in low for term in terms): fields.append(label)
    return ', '.join(fields) or category or '공고문 확인'
def safe_get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 social-enterprise-monitor/0.2'});
    with urllib.request.urlopen(req,timeout=10) as r: raw=r.read(600000); enc=r.headers.get_content_charset() or 'utf-8'
    return raw.decode(enc,errors='ignore')
class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]; self._href=None; self._buf=[]
    def handle_starttag(self,tag,attrs):
        if tag.lower()=='a': self._href=dict(attrs).get('href'); self._buf=[]
    def handle_data(self,data):
        if self._href is not None: self._buf.append(data)
    def handle_endtag(self,tag):
        if tag.lower()=='a' and self._href is not None:
            text=' '.join(html.unescape(' '.join(self._buf)).split())
            self.links.append((text,self._href)); self._href=None; self._buf=[]
def generic_fetch(src,limit,criteria=''):
    if src not in SOURCES:
        return [], f'unknown source: {src}'
    m=SOURCES[src]; out=[]; err=None
    try:
        parser=LinkParser(); parser.feed(safe_get(m['url'])); seen=set()
        for text,href in parser.links:
            if len(text)<8 or len(text)>180: continue
            if not any(w in text for w in ['공고','모집','지원','사업','입찰','조례','법령','뉴스','소식','프로그램','입점','기획전']): continue
            url=urllib.parse.urljoin(m['url'],href or m['url']); key=(text,url)
            if key in seen: continue
            seen.add(key); out.append(make_notice(src,text,url,f"{m['name']}에서 수집한 링크입니다. 사회적기업 관점에서 {m['kind']} 관련성을 RAG 기준으로 재평가합니다."))
            if len(out)>=limit: break
    except Exception as e: err=str(e)
    # G2B OpenAPI/HTML 수집이 비어 있으면 무관한 타 소스 대신 나라장터 원문 검색 바로가기를 제공한다.
    if not out and src=='g2b' and (criteria or '').strip():
        q=' '.join(str(criteria).split())
        url='https://www.g2b.go.kr/search.do?keyword='+urllib.parse.quote(q)
        out.append(Notice(source='g2b',source_id='g2b-search-shortcut-'+str(abs(hash(q)))[:12],title=f'나라장터 원문 검색 바로가기: {q}',url=url,summary='자동 수집 결과에서 바로 추천할 수 있는 공고는 찾지 못했습니다. 나라장터 원문 검색에서 최종 공고·입찰·계약 내역을 확인해 주세요.',organization=m['org'],category=m['kind'],tags=[m['name'],m['kind'],'검색바로가기']))
    return out,err
def collect_source(src,limit,criteria=''):
    err=None
    try:
        if src=='bizinfo': notices=bizinfo.fetch(os.getenv('BIZINFO_API_URL'),os.getenv('BIZINFO_KEY','B18O84'),limit,criteria=criteria) or []
        elif src=='kstartup': notices=kstartup.fetch(limit=limit)
        elif src=='g2b':
            try:
                notices=g2b.fetch(limit=limit,criteria=criteria)
                # G2B OpenAPI는 최근 기간/키워드 조합에 따라 정상 응답이지만 0건을 돌려줄 수 있다.
                # 나라장터를 명시한 사용자에게 빈 화면만 보이지 않도록 원문 검색 바로가기를 fallback으로 제공한다.
                if not notices and (criteria or '').strip():
                    ns,fb_err=generic_fetch(src,limit,criteria); notices=ns; err=fb_err
            except Exception as api_e:
                notices=[]; err=f'G2B API 실패: {api_e}'
                ns,fb_err=generic_fetch(src,limit,criteria); notices=ns; err=err+(f' / fallback: {fb_err}' if fb_err else '')
        else: notices,err=generic_fetch(src,limit,criteria)
    except Exception as e: err=str(e); notices=[]
    new=updated=0
    for n in notices:
        try:
            ct=upsert(n); new+=1 if ct=='new' else 0; updated+=1 if ct not in ('new','no_change') else 0
        except Exception: pass
    return notices,{'source':src,'name':SOURCES[src]['name'],'fetched':len(notices),'new':new,'updated':updated,'error':err}
def _collect_cache_key(src,limit,criteria):
    return (src,int(limit or 25),(criteria or '').strip())
def collect_source_cached(src,limit,criteria=''):
    key=_collect_cache_key(src,limit,criteria)
    now=time.time()
    cached=COLLECT_CACHE.get(key)
    if cached and now-cached['time']<COLLECT_CACHE_TTL:
        notices,status=cached['value']
        status={**status,'cached':True,'elapsed_ms':0}
        return notices,status
    started=time.perf_counter()
    notices,status=collect_source(src,limit,criteria)
    status={**status,'cached':False,'elapsed_ms':int((time.perf_counter()-started)*1000)}
    COLLECT_CACHE[key]={'time':now,'value':(notices,status)}
    return notices,status

def collect_notices(limit=25,sources=None,criteria=''):
    source_arg=DEFAULT if sources is None else sources
    selected=[s for s in source_arg if s in SOURCES]; alln=[]; status=[]; t=dt.datetime.now().isoformat(timespec='seconds')
    if not selected:
        return {'collected_at':t,'sources':selected,'status':status,'notices':alln}
    max_workers=min(len(selected),4)
    results={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs={ex.submit(collect_source_cached,s,limit,criteria):s for s in selected}
        for fut in concurrent.futures.as_completed(futs):
            s=futs[fut]
            try:
                results[s]=fut.result()
            except Exception as e:
                results[s]=([],{'source':s,'name':SOURCES[s]['name'],'fetched':0,'new':0,'updated':0,'error':str(e),'cached':False,'elapsed_ms':0})
    for s in selected:
        ns,st=results.get(s,([],{'source':s,'name':SOURCES[s]['name'],'fetched':0,'new':0,'updated':0,'error':'수집 결과 없음','cached':False,'elapsed_ms':0}))
        alln+=ns; status.append(st)
    return {'collected_at':t,'sources':selected,'status':status,'notices':alln}
def normalize_display_fields(d):
    corpus=' '.join(str(d.get(k) or '') for k in ['title','summary','target','category','organization','executing_org','application_period','published_at','deadline','url'])
    source_meta=SOURCES.get(d.get('source'),{})
    url=clean_value(d.get('url')) or source_meta.get('url','')
    is_demo=('데모용'+' 감시 항목') in corpus or url.rstrip('/')==source_meta.get('url','').rstrip('/') and '주요 공지 모니터링' in (d.get('title') or '')
    published=clean_value(d.get('published_at')) or extract_first_date(corpus) or '확인 필요'
    deadline=clean_value(d.get('deadline')) or clean_value(d.get('application_period')) or extract_deadline(corpus)
    org=clean_value(d.get('executing_org')) or clean_value(d.get('organization')) or source_meta.get('org','확인 필요')
    display_title=clean_display_title(d.get('title'))
    view_count=clean_value(d.get('view_count')) or clean_value(d.get('views')) or clean_value(d.get('hit_count')) or clean_value(d.get('read_count')) or extract_view_count(corpus)
    # 조달/판로 플랫폼은 운영기관(조달청)만 보이면 사용자가 실제 공고기관으로 오해하므로 플랫폼명과 함께 표시한다.
    if d.get('source') in ('g2b','venture_nara','s2b') and org==source_meta.get('org'):
        org=f"{source_meta.get('name',d.get('source'))} / 실제 발주·공고기관은 원문 확인"
    d['url']=url
    d['is_demo_watch_item']=is_demo
    d['display_title']=display_title or clean_value(d.get('title')) or '제목 없음'
    d['view_count']=view_count or '확인 필요'
    d['display_published_at']=published
    d['display_deadline']=deadline or '공고문 확인'
    d['display_period']=clean_value(d.get('application_period')) or d['display_deadline']
    d['display_organization']=org
    d['display_url_label']='원문 보기'
    d['deadline_status']=deadline_state(d['display_deadline'])
    return d

def notice_to_dict(n):
    d=dataclasses.asdict(n); m=SOURCES.get(n.source,{})
    d['is_search_shortcut']=bool(d.get('is_search_shortcut') or ('검색바로가기' in (d.get('tags') or [])))
    d['source_name']=m.get('name',n.source); d['source_kind']=m.get('kind','')
    corpus=' '.join(str(d.get(k) or '') for k in ['title','summary','target','category','organization','executing_org','application_period','published_at'])+' '+' '.join(n.tags or [])
    d['region']=clean_value(d.get('region')) or extract_region(corpus)
    d['target']=clean_value(d.get('target')) or infer_target(corpus)
    d['support_field']=clean_value(d.get('support_field')) or infer_support_field(corpus,d.get('category') or '')
    d['deadline']=clean_value(d.get('deadline')) or clean_value(d.get('application_period')) or extract_deadline(corpus)
    d['amount']=clean_value(d.get('amount')) or extract_amount(corpus)
    d['summary']=d.get('summary') or d.get('title') or ''
    normalize_display_fields(d)
    d['search_text']=' '.join(str(d.get(k) or '') for k in ['title','summary','target','category','organization','executing_org','source_name','source_kind','region','support_field','deadline','amount','display_published_at','display_deadline','display_organization'])+' '+' '.join(n.tags or [])
    return d
def normalize_token(t):
    t=(t or '').lower().strip()
    # 한국어 조사가 붙은 자연어 토큰을 검색 가능한 어근으로 정규화한다. 예: 장애인을→장애인, 나라장터에서→나라장터
    for suf in ['으로부터','에서','에게','으로','로서','로써','까지','부터','처럼','보다','들을','으로','에게','한테','께서','에는','에서','만을','만은','과의','와의','관련','을','를','은','는','이','가','과','와','의','도','만','로']:
        if len(t)>len(suf)+1 and t.endswith(suf):
            return t[:-len(suf)]
    return t

def raw_tokens(text):
    return [normalize_token(t) for t in re.findall(r'[가-힣A-Za-z0-9+.\-]{2,}',(text or '').lower())]

def tokenize(text):
    return [t for t in raw_tokens(text) if t and t not in STOP]

def query_topic_terms(criteria):
    """결과 적합성을 판정할 때 반드시 문서에 있어야 하는 사용자 주제어.
    소스명/조달 일반어/구조화 조건(지역·대상·제외·마감·금액)은 라우팅/하드필터에는 쓰되 관련도 근거에서는 제외한다.
    """
    constraints=parse_query_constraints(criteria)
    remove=set()
    for r in constraints.get('regions') or []:
        remove.add(r.lower()); remove.update(a.lower().replace(' ','') for a in REGION_ALIASES.get(r,[r]))
    for target in constraints.get('targets') or []:
        remove.add(target.lower().replace(' ','')); remove.update(a.lower().replace(' ','') for a in TARGET_ALIASES.get(target,[target]))
    for method in constraints.get('contract_method') or []:
        remove.add(method.lower().replace(' ','')); remove.update(a.lower().replace(' ','') for a in CONTRACT_METHOD_ALIASES.get(method,[method]))
    for field, expected in (constraints.get('g2b_notice_general') or {}).items():
        remove.add(field.lower().replace('_',''))
        if isinstance(expected, dict):
            remove.update([str(expected.get('value','')).lower(), str(expected.get('op','')).lower()])
        else:
            for value in expected:
                remove.add(str(value).lower().replace(' ',''))
                for alias in G2B_NOTICE_GENERAL_ALIASES.get(field,{}).get(value,[value]):
                    remove.add(str(alias).lower().replace(' ',''))
    remove.update(['계약방법','계약방식','입찰방법','공고일반','입찰방식','낙찰방법','계약구분','국제입찰구분','국내입찰','국제입찰','재입찰','재입찰여부','수요기관','공사현장','현장','공사기간','상생결제','상생결제여부','wto품목번호'])
    remove.update(str(t).lower().replace(' ','') for t in constraints.get('exclude_terms') or [])
    remove.update(['소재','대상','마감','마감되','마감되는','마감임박','곧마감','이번달','이번월','다음달','내달','이내','이하','미만','이상','초과','제외','제외하고','빼고','말고','없는','아닌','지원사업','찾아','찾아줘','찾고','검색','관련','허용되','허용되는','청주시인','충청북'])
    terms=[]
    for t in tokenize(criteria or ''):
        compact=t.replace(' ','')
        if parse_money_value(t) is not None or re.fullmatch(r'\d{1,3}일?', compact):
            continue
        if t in ROUTING_TERMS or compact in {x.replace(' ','') for x in ROUTING_TERMS}:
            continue
        if t in PROCUREMENT_GENERIC_TERMS or compact in {x.replace(' ','') for x in PROCUREMENT_GENERIC_TERMS}:
            continue
        if t in remove or compact in remove or (compact.endswith('인') and compact[:-1] in remove):
            continue
        terms.append(t)
    return list(dict.fromkeys(terms))

def expand_query(criteria):
    q=criteria or '사회적기업 공공구매 판로 지원사업 법령 조례'
    out=query_topic_terms(q)
    # 확장어는 랭킹 보조에만 사용한다. 최종 통과는 query_topic_terms()의 핵심 주제어가 담당한다.
    for group,terms in SOCIAL.items():
        if group.lower() in q.lower() or any(t.lower() in q.lower() for t in terms): out += [group]+terms
    # 사회적경제 확장어는 사용자가 사회적기업/사회적경제 의도를 명시한 경우에만 추가한다.
    # 그렇지 않으면 '바이오 사업', 'AI 사업' 같은 일반 분야 검색이 사회적경제 조건처럼 기울어져 0건이 된다.
    q_compact=q.lower().replace(' ','')
    if any(t.lower().replace(' ','') in q_compact for t in SOCIAL.get('사회적경제', [])):
        out += ['사회적기업','사회적경제','소셜벤처','협동조합']
    return list(dict.fromkeys(out))

def detect_strong_intents(criteria):
    q=(criteria or '').lower(); intents=[]
    for name,phrases in STRONG_INTENTS.items():
        if any(p.lower() in q for p in phrases): intents.append(name)
    # "장애인"과 "고용/채용/인건비/일자리"가 함께 있을 때는 단순 복지/돌봄이 아니라 장애인 고용 의도로 고정한다.
    if '장애인 고용' not in intents and '장애인' in q and any(w in q for w in ['고용','채용','인건비','일자리']): intents.append('장애인 고용')
    return intents

def query_core_terms(criteria):
    """사용자가 직접 입력한 핵심 주제어. 소스명/라우팅어/조사/일반어는 제외한다."""
    return query_topic_terms(criteria)

def notice_text_for_match(m):
    return ' '.join(str(m.get(k) or '') for k in ['title','summary','target','support_field','category','organization','executing_org','source_name','source_kind','search_text']).lower()

CONCEPT_SYNONYMS={
    'ai':['ai','인공지능','생성ai','생성형ai','머신러닝','machinelearning','ml','딥러닝'],
    '기상정보':['기상정보','기상','날씨','기후','기상데이터','기상자료','기상청','기후데이터','기후정보','예보','강수','온도','폭염','한파'],
    '돌봄':['돌봄','돌봄서비스','복지','노인돌봄','아동돌봄','케어'],
    '공공구매':['공공구매','우선구매','판로','입점','e-store','36.5','벤처나라'],
    '장애인고용':['장애인고용','장애인 고용','장애인채용','장애인 채용','장애인일자리','장애인 일자리','인건비'],
}

def concept_group_for_term(term):
    low=str(term or '').lower().replace(' ','')
    for canonical,terms in CONCEPT_SYNONYMS.items():
        if low==canonical.lower().replace(' ','') or any(low==t.lower().replace(' ','') for t in terms):
            return [x.lower().replace(' ','') for x in terms]
    return [low]

def compact_match_text(text):
    return str(text or '').lower().replace(' ','')

def notice_has_core_topic(m,criteria):
    q=(criteria or '').lower()
    text=notice_text_for_match(m)
    compact_text=compact_match_text(text)
    # 도메인 질의(예: 바이오 산업)는 도메인 동의어 중 하나가 실제 결과 문서에 있어야 통과한다.
    for domain,terms in DOMAIN_INTENT_TERMS.items():
        if any(term.lower() in q for term in terms):
            return any(term.lower() in text for term in terms)
    core=query_core_terms(criteria)
    if not core:
        return True
    # 복합 자연어 조건은 OR가 아니라 핵심 개념별 AND로 본다.
    # 예: "AI와 기상정보를 연계" => AI 계열 AND 기상/날씨 계열이 모두 있어야 통과.
    required=[]
    for term in core:
        group=concept_group_for_term(term)
        if group not in required:
            required.append(group)
    return all(any(alias in compact_text for alias in group) for group in required)

def notice_matches_intent(m,intent):
    text=' '.join(str(m.get(k) or '') for k in ['title','summary','target','support_field','category','organization','source_name','source_kind','search_text']).lower()
    if intent=='장애인 고용':
        return '장애인' in text and any(w in text for w in ['고용','채용','인건비','일자리','고용환경'])
    if intent=='공공구매/판로':
        return any(w.lower() in text for w in ['공공구매','우선구매','판로','입점','e-store','36.5','벤처나라'])
    if intent=='돌봄':
        return any(w in text for w in ['돌봄','돌봄서비스','노인 돌봄','아동 돌봄'])
    if intent=='디지털전환':
        return any(w.lower() in text for w in ['디지털전환','dx','ai','자동화','데이터'])
    if intent=='법령/조례':
        return any(w in text for w in ['법령','조례','컴플라이언스','개정','변경'])
    if intent=='바이오':
        return any(w.lower() in text for w in DOMAIN_INTENT_TERMS['바이오'])
    return True

def chunk_notice(d):
    fields=[('제목',d.get('title','')),('요약문',d.get('summary','')),('지역',d.get('region','')),('지원대상',d.get('target','')),('지원분야',d.get('support_field') or d.get('category','')),('기관',d.get('organization','')),('마감일',d.get('deadline') or d.get('application_period','')),('지원금액',d.get('amount','')),('출처',f"{d.get('source_name','')} {d.get('source_kind','')}")]
    chunks=[]
    for label,value in fields:
        value=' '.join(str(value or '').split())
        if value: chunks.append({'label':label,'text':value,'tokens':tokenize(value)})
    if not chunks:
        txt=d.get('search_text','') or d.get('title','') or ''
        chunks.append({'label':'문서','text':txt,'tokens':tokenize(txt)})
    return chunks

def build_vector_db(notices,criteria):
    qterms=expand_query(criteria); rows=[]
    for i,d in enumerate(notices):
        for j,ch in enumerate(chunk_notice(d)):
            toks=ch['tokens'] + tokenize(d.get('search_text',''))[:40]
            rows.append({'notice_index':i,'chunk_index':j,'label':ch['label'],'text':ch['text'],'tokens':toks,'tf':Counter(toks)})
    df=Counter(); n=max(len(rows),1)
    for r in rows:
        for t in set(r['tokens']): df[t]+=1
    def embed(counter):
        return {t:v*(math.log((n+1)/(df.get(t,0)+1))+1) for t,v in counter.items()}
    qvec=embed(Counter(qterms))
    for r in rows: r['vec']=embed(r['tf'])
    return {'query_terms':qterms,'rows':rows,'qvec':qvec,'df':df,'n':n}

def cosine(a,b):
    if not a or not b: return 0.0
    keys=set(a)&set(b); dot=sum(a[k]*b[k] for k in keys)
    an=math.sqrt(sum(v*v for v in a.values())) or 1; bn=math.sqrt(sum(v*v for v in b.values())) or 1
    return dot/(an*bn)

def is_procurement_query_text(criteria):
    q=(criteria or '').lower()
    return any(w in q for w in ['나라장터','나라 장터','g2b','조달','조달청','입찰','계약','낙찰','발주'])

def procurement_specific_hits(hits, criteria):
    # 조달 플랫폼명/업무 일반어만 맞은 결과는 사용자의 실제 주제(AI, 챗봇, 데이터 등)와 맞았다고 볼 수 없다.
    specific=[]
    for h in hits or []:
        hl=str(h).lower().strip()
        hc=hl.replace(' ','')
        if not hl or hl in PROCUREMENT_GENERIC_TERMS or hc in {x.replace(' ','') for x in PROCUREMENT_GENERIC_TERMS}:
            continue
        specific.append(h)
    return specific

def is_query_echo_fallback(m, criteria):
    q=' '.join(str(criteria or '').split()).lower()
    if not q:
        return False
    title=' '.join(str(m.get('title') or '').split()).lower()
    summary=' '.join(str(m.get('summary') or '').split()).lower()
    tags=' '.join(str(x) for x in (m.get('tags') or [])).lower() if isinstance(m.get('tags'), list) else str(m.get('tags') or '').lower()
    if '검색바로가기' in tags:
        return False
    # 예전 fallback은 사용자 질문 전체를 제목/요약에 에코해서 벡터 검색이 자기 자신과 매칭됐다.
    return m.get('source') in ('g2b','venture_nara','s2b') and q in (title+' '+summary) and any(w in title for w in ['원문 검색','내역 확인','바로가기'])

def judge_fit(m,criteria):
    criteria=criteria or ''; text=' '.join(str(m.get(k) or '') for k in ['title','summary','region','target','support_field','category','organization','source_name','search_text'])
    reasons=[]; cautions=[]; score=0
    region=extract_region(criteria)
    if region!='전국/공고문 확인':
        if region in text or '전국' in text:
            score+=2; reasons.append(f"지역 조건({region})과 맞습니다.")
        else:
            cautions.append(f"지역 조건({region})은 원문에서 확인이 필요합니다.")
    intent_terms=[]
    if any(w in criteria for w in ['돌봄','복지','노인','아동']): intent_terms.append('돌봄')
    if any(w in criteria for w in ['장애인','고용','인건비']): intent_terms.append('장애인 고용')
    if any(w in criteria for w in ['공공구매','판로','입점','우선구매']): intent_terms.append('공공구매/판로')
    if any(w in criteria for w in ['예비사회적기업','사회적기업','사회적경제']): intent_terms.append('사회적기업')
    for term in intent_terms:
        base=term.split('/')[0]
        if base in text or term in text:
            score+=2; reasons.append(f"'{term}' 조건과 관련성이 있습니다.")
        elif term=='공공구매/판로' and any(w in text for w in ['공공구매','판로','입점','우선구매']):
            score+=2; reasons.append("공공구매/판로 확대 목적과 관련성이 있습니다.")
        else:
            cautions.append(f"'{term}' 적합 여부는 원문 확인이 필요합니다.")
    if any(w in text for w in ['예비사회적기업','사회적기업','사회적경제','소셜벤처','협동조합']):
        score+=1; reasons.append('사회적경제 조직이 검토할 만한 대상입니다.')
    verdict='적합' if score>=4 else '검토' if score>=2 else '주의'
    return {'verdict':verdict,'score':score,'reasons':reasons[:4] or ['질문 조건과 일부 키워드/문맥이 연결됩니다.'],'cautions':cautions[:3] or ['신청 전 대상, 지역, 마감일, 제출서류를 원문에서 확인하세요.']}

def ai_summarize_match(m,criteria):
    title=m.get('title','공고')
    source=m.get('source_name') or m.get('source') or '출처 미상'
    fit=m.get('fit_judgment') or judge_fit(m,criteria)
    deadline=m.get('display_deadline') or m.get('deadline') or '공고문 확인'
    dstate=m.get('deadline_status') or deadline_state(deadline)
    field=m.get('support_field') or m.get('category') or '지원분야 확인 필요'
    target=m.get('target') or '지원대상 확인 필요'
    hits=', '.join(m.get('hits',[])[:3])
    status_phrase = '아직 신청·검토할 수 있는 항목입니다' if dstate.get('status')!='expired' else '이미 기한이 지난 항목이므로 참고용으로만 보세요'
    reason=(fit.get('reasons') or ['질문 조건과 일부 내용이 연결됩니다.'])[0]
    hit_phrase=f" 검색 근거는 {hits}입니다." if hits else ''
    return f"{source}에서 확인된 '{title}'입니다. {status_phrase}. 주된 분야는 {field}, 대상은 {target}로 보이며 마감 정보는 {deadline}입니다. {reason}{hit_phrase} 실제 신청 전에는 원문에서 대상·지역·제출서류를 확인하세요."

def ai_summarize_results(matches,criteria):
    if matches and all(m.get('is_search_shortcut') for m in matches):
        return {'answer':'자동 수집 결과에서 바로 추천할 수 있는 공고는 찾지 못했습니다. 대신 원문 검색 바로가기를 제공하니 해당 사이트에서 최종 공고·입찰·계약 내역을 확인해 주세요.','bullets':[f"{i+1}. {m.get('title')} — 원문 검색 바로가기" for i,m in enumerate(matches[:3])],'next_actions':['원문 검색 바로가기 열기','검색어를 더 구체화해 재검색','API 키/수집 상태 확인']}
    if not matches:
        return {'answer':'질문하신 조건과 강하게 일치하는 항목은 0건입니다. 조건을 넓히거나 소스를 추가 선택해 다시 검색해보세요.','bullets':[]}
    active=[m for m in matches if (m.get('deadline_status') or {}).get('status')!='expired']
    expired=[m for m in matches if (m.get('deadline_status') or {}).get('status')=='expired']
    top=(active or matches)[:3]
    bullets=[]
    for i,m in enumerate(top):
        ds=m.get('deadline_status') or {}
        bullets.append(f"{i+1}. {m.get('title')} — {m.get('source_name') or m.get('source')} / {ds.get('label','기한 확인 필요')} / 관련도 {m.get('label')}")
    if active:
        answer=f"검색 조건에 맞는 항목 {len(matches)}건 중 기한이 남았거나 상시 접수로 볼 수 있는 항목이 {len(active)}건입니다. 먼저 '{top[0].get('title')}'부터 원문을 확인해 보세요."
    else:
        answer=f"조건과 관련된 항목은 {len(matches)}건이지만 모두 기한이 지났거나 기한 확인이 필요합니다. 과거 공고 참고와 다음 차수 모니터링 기준으로 활용하세요."
    if expired:
        answer += f" 기한이 지난 항목 {len(expired)}건은 결과 뒤쪽에 따로 표시했습니다."
    return {'answer':answer,'bullets':bullets,'next_actions':['기한 남은 항목 원문 먼저 확인','신청 대상·지역·제출서류 확인','담당자에게 카카오톡/이메일 요약 발송']}

def rag_filter(notices,criteria):
    constraints=parse_query_constraints(criteria)
    vdb=build_vector_db(notices,criteria); by_notice={}
    qlower=(criteria or '').lower(); qterms=vdb['query_terms']; strong_intents=detect_strong_intents(criteria)
    for r in vdb['rows']:
        d=notices[r['notice_index']]
        score=cosine(r['vec'],vdb['qvec'])*100
        lexical=[t for t in qterms if t.lower() in (r['text']+' '+d.get('search_text','')).lower()]
        score += len(lexical)*3.0
        if score<=0 and not lexical: continue
        cur=by_notice.setdefault(r['notice_index'],{'notice':d,'score':0,'chunks':[],'hits':[]})
        cur['score']=max(cur['score'],score)
        cur['chunks'].append({'label':r['label'],'text':r['text'][:260],'score':round(score,1)})
        cur['hits']+=lexical
    if (constraints.get('contract_method') or constraints.get('g2b_notice_general')) and not query_core_terms(criteria):
        # "계약방법이 일반경쟁", "입찰방식이 전자입찰"처럼 구조화 조건만 있는 나라장터 질의는
        # 주제어가 없어도 모든 후보를 하드필터에 통과시켜야 한다.
        condition_hits=(constraints.get('contract_method') or []) + [str(v) for v in (constraints.get('g2b_notice_general') or {}).keys()]
        for idx,d in enumerate(notices):
            by_notice.setdefault(idx,{'notice':d,'score':12.0,'chunks':[{'label':'공고일반','text':_constraint_text(d)[:260],'score':12.0}],'hits':condition_hits})
    matches=[]
    is_procurement_query = is_procurement_query_text(criteria)
    contract_condition_only = bool(constraints.get('contract_method') or constraints.get('g2b_notice_general')) and not query_core_terms(criteria)
    # 너무 낮은 벡터 유사도까지 모두 "조건 일치"로 보이면 사용자가 필터가 안 된다고 느낀다.
    # 최소 기준: 직접 키워드 1개 이상 + 종합점수 8점 이상, 또는 의미 유사도 12점 이상.
    for item in by_notice.values():
        m=dict(item['notice']); score=round(item['score'],1); hits=list(dict.fromkeys(item['hits']))[:12]
        normalize_display_fields(m)
        if not notice_satisfies_constraints(m,constraints):
            continue
        if m.get('is_demo_watch_item') or is_query_echo_fallback(m,criteria):
            continue
        intent_gate=[intent for intent in strong_intents if intent!='디지털전환']
        if intent_gate:
            if not any(notice_matches_intent(m,intent) for intent in intent_gate):
                continue
        elif not notice_has_core_topic(m,criteria):
            continue
        if is_procurement_query and not contract_condition_only:
            specific_hits=procurement_specific_hits(hits,criteria)
            if not specific_hits and not any(notice_matches_intent(m,intent) for intent in strong_intents):
                continue
            hits=specific_hits or hits
        elif contract_condition_only:
            hits=(constraints.get('contract_method') or []) + [str(v) for v in (constraints.get('g2b_notice_general') or {}).keys()] or hits
        direct_core_hit = bool(hits) and notice_has_core_topic(m,criteria)
        if direct_core_hit and score < 9:
            score = 9.0
        if score < 8 or (not hits and score < 12):
            continue
        m['score']=score; m['hits']=hits; m['chunks']=sorted(item['chunks'],key=lambda x:x['score'],reverse=True)[:3]
        m['region']=clean_value(m.get('region')) or extract_region(m.get('search_text','')+' '+m.get('summary','')+' '+m.get('title',''))
        m['target']=clean_value(m.get('target')) or infer_target(m.get('search_text','')+' '+m.get('summary','')+' '+m.get('title',''))
        m['support_field']=clean_value(m.get('support_field')) or infer_support_field(m.get('search_text','')+' '+m.get('summary','')+' '+m.get('title',''),m.get('category',''))
        m['deadline']=clean_value(m.get('deadline')) or clean_value(m.get('application_period')) or extract_deadline(m.get('search_text','')+' '+m.get('summary','')+' '+m.get('title',''))
        m['amount']=clean_value(m.get('amount')) or extract_amount(m.get('search_text','')+' '+m.get('summary','')+' '+m.get('title',''))
        normalize_display_fields(m)
        m['label']='높음' if score>=22 else '중간' if score>=10 else '낮음'
        h=', '.join(hits[:5]) if hits else '벡터 유사도'
        m['fit_judgment']=judge_fit(m,criteria)
        m['rag_reason']=f"문서 근거 검색에서 '{h}' 정보가 질문과 가장 가깝게 매칭되었습니다."
        m['ai_summary']=ai_summarize_match(m,criteria)
        matches.append(m)
    if not matches and contract_condition_only:
        q=' '.join(str(criteria or '').split())
        matches.append({
            'source':'g2b','source_id':'g2b-structured-shortcut-'+str(abs(hash(q)))[:12],
            'title':f'나라장터 원문 검색 바로가기: {q}',
            'url':'https://www.g2b.go.kr/search.do?keyword='+urllib.parse.quote(q),
            'source_name':'나라장터 G2B','source_kind':'조달/입찰','organization':'조달청','category':'조달/입찰',
            'summary':'자동 수집 후보 안에서는 해당 구조화 조건과 정확히 일치하는 공고를 확인하지 못했습니다. 조건 자체는 인식했으며, 나라장터 원문 검색에서 계약·입찰 세부 필드를 확인해 주세요.',
            'score':8.0,'hits':(constraints.get('contract_method') or []) + [str(v) for v in (constraints.get('g2b_notice_general') or {}).keys()],
            'chunks':[{'label':'원문 확인','text':'구조화 조건 인식 완료. 나라장터 원문에서 최종 공고 필드를 확인하세요.','score':8.0}],
            'label':'확인 필요','is_search_shortcut':True,
            'fit_judgment':{'verdict':'원문확인','score':0,'reasons':['수집 후보 내 정확 일치 0건'], 'risks':['나라장터 원문 세부 필드 확인 필요']},
            'rag_reason':'구조화 조건은 인식했지만 현재 수집 후보에서 정확 일치 항목이 없어 원문 검색 바로가기를 제공합니다.',
            'ai_summary':'현재 수집 후보에는 정확 일치 공고가 없습니다. 원문 검색에서 최종 조건을 확인하세요.',
        })
    matches.sort(key=lambda x:((x.get('deadline_status') or {}).get('sort',1), -x['score'], x.get('display_deadline') or '9999-99-99'))
    return {'terms':qterms,'constraints':constraints,'matches':matches,'ai_summary':ai_summarize_results(matches,criteria),'rag_engine':{'vector_db':'in_memory_tfidf_cosine','chunking':'notice_field_chunks','embedding':'tfidf_hash_embedding','rerank':'keyword_boosted_cosine','hard_filters':constraints}}

def make_digest(matches,criteria):
    lines=['# 사회적기업 맞춤 모니터링 Digest','',f'- 자연어 질문: {criteria}',f'- 생성: {dt.datetime.now().isoformat(timespec="seconds")}', '']
    for m in matches[:8]:
        fit=m.get('fit_judgment') or {}
        lines += [
            f'## [{m.get("label")}] {m.get("title")}',
            f'- 제목: {m.get("title") or "-"}',
            f'- 기관: {m.get("organization") or m.get("executing_org") or "-"}',
            f'- 지역: {m.get("region") or "공고문 확인"}',
            f'- 지원대상: {m.get("target") or "공고문 확인"}',
            f'- 지원분야: {m.get("support_field") or m.get("category") or "공고문 확인"}',
            f'- 마감일: {m.get("deadline") or m.get("application_period") or "공고문 확인"}',
            f'- 지원금액: {m.get("amount") or "공고문 확인"}',
            f'- URL: {m.get("url") or "-"}',
            f'- 요약문: {m.get("summary") or "-"}',
            f'- 적합성 판단: {fit.get("verdict","검토")} / 점수 {fit.get("score","-")}',
            f'- AI 요약: {m.get("ai_summary") or m.get("rag_reason")}',
            f'- 관련 근거: '+('; '.join(c.get('label','')+': '+c.get('text','')[:80] for c in m.get('chunks',[])[:2]) or '-'),
            ''
        ]
    if not matches: lines.append('조건에 맞는 항목이 없습니다.')
    lines.append('※ 벡터DB·문서분할·embedding 기반 자동 수집/분류 결과입니다. 신청 전 원문을 확인하세요. 카카오톡·이메일 알림 확장 대상입니다.'); return '\n'.join(lines)
INDEX_HTML = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>사회적기업 지원사업·조달정보 AI 검색</title>
<style>
:root{--bg:#f5f7fb;--ink:#152033;--muted:#64748b;--line:#dbe3ef;--blue:#2563eb;--green:#059669;--red:#dc2626;--amber:#b45309;--card:#fff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans KR',sans-serif;word-break:keep-all;font-size:17px}.wrap{max-width:1420px;margin:0 auto;padding:0 28px 28px}.sticky-top{position:sticky;top:0;z-index:20;background:linear-gradient(180deg,var(--bg) 88%,rgba(245,247,251,.86));padding:18px 0 14px}.hero{background:linear-gradient(135deg,#0f766e,#1d4ed8);color:white;border-radius:22px;padding:16px 24px;box-shadow:0 12px 32px rgba(15,23,42,.16)}h1{margin:0 0 5px;font-size:28px}.hero p{margin:0;opacity:.94;line-height:1.45;font-size:15px}.top-controls{margin-top:10px}.control-grid{display:grid;grid-template-columns:minmax(0,1.45fr) minmax(310px,.85fr);gap:14px;align-items:stretch}.grid{display:grid;grid-template-columns:1fr;gap:20px;margin-top:12px}.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:14px 16px;box-shadow:0 8px 22px rgba(15,23,42,.05)}h2{margin:0 0 8px;font-size:21px}.ask-label{font-weight:900;margin:0 0 8px;font-size:17px}.ask-card{margin:0;padding:12px}.source-card{margin:0;padding:12px;display:flex;flex-direction:column;gap:8px}.source-card .source-title{font-weight:900;font-size:17px}.source-card .source-reason{color:var(--muted);font-size:14px;line-height:1.4}.source-list{display:flex;flex-wrap:wrap;gap:7px}.source-chip{border:1px solid #bfdbfe;background:#eff6ff;color:#1d4ed8;border-radius:999px;padding:7px 10px;font-size:13px;font-weight:900}.ask-box{position:relative}.ask-box textarea{width:100%;border:1px solid #cbd5e1;border-radius:22px;padding:16px 58px 16px 18px;font-size:17px;line-height:1.45;background:#fff;min-height:58px;max-height:112px;resize:vertical}.ask-box textarea::placeholder{color:#94a3b8}.send-arrow{position:absolute;right:12px;bottom:12px;width:38px;height:38px;border-radius:999px;padding:0;font-size:22px;line-height:38px;text-align:center;background:#111827;color:white;display:flex;align-items:center;justify-content:center}.send-arrow:disabled{background:#cbd5e1;color:#64748b;opacity:1}.utility-row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:8px}.utility-row label{font-size:13px;color:var(--muted);font-weight:800}.utility-row input{width:82px;border:1px solid #cbd5e1;border-radius:11px;padding:8px 9px;font-size:14px}.result-panel{min-height:520px}.btnrow{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}button{border:0;border-radius:14px;padding:13px 16px;font-size:16px;font-weight:900;cursor:pointer;background:#e2e8f0;color:#0f172a}button.primary{background:var(--blue);color:#fff}button.green{background:var(--green);color:#fff}button:disabled{opacity:.55;cursor:wait}.sourcebar.linear{display:none}.src{display:flex;gap:10px;align-items:flex-start;padding:12px;background:#fff;border:1px solid #e5edf7;border-radius:13px;font-size:16px;line-height:1.45}.src input{width:auto;margin-top:4px}.src small{display:block;color:var(--muted);margin-top:3px}.log,.meta{margin-top:16px;color:var(--muted);line-height:1.7;white-space:pre-wrap}.stats{display:flex;gap:12px;flex-wrap:wrap;margin:0 0 16px}.stat{background:#f8fafc;border:1px solid var(--line);border-radius:16px;padding:13px 16px;min-width:130px}.stat span{display:block;color:var(--muted);font-size:14px}.stat b{font-size:27px}.summary{background:#eff6ff;border:1px solid #bfdbfe;border-radius:18px;padding:18px;margin:15px 0 20px;line-height:1.75}.summary h3{margin:0 0 8px;font-size:21px}.result{border:1px solid #dbe6f3;border-radius:22px;padding:22px;margin:18px 0;background:#fff;box-shadow:0 12px 28px rgba(15,23,42,.07)}.result.expired{background:#fff7ed;border-color:#fed7aa}.result-head{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;border-bottom:1px solid #edf2f7;padding-bottom:14px;margin-bottom:14px}.result h3{margin:8px 0 0;font-size:23px;line-height:1.45}.badges{display:flex;gap:8px;flex-wrap:wrap}.badge{display:inline-flex;align-items:center;border-radius:999px;padding:6px 10px;font-size:14px;font-weight:900;background:#eef2ff;color:#3730a3}.badge.open{background:#dcfce7;color:#166534}.badge.expired{background:#fee2e2;color:#991b1b}.badge.unknown{background:#fef3c7;color:#92400e}.field-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px;margin:12px 0}.field{background:#f8fafc;border:1px solid #e5edf7;border-radius:14px;padding:12px;line-height:1.55}.field b{display:block;color:#475569;font-size:14px;margin-bottom:4px}.ai-box,.reason{margin-top:13px;border-radius:16px;padding:15px;line-height:1.75}.ai-box{background:#f0fdf4;border:1px solid #bbf7d0}.reason{background:#f8fafc;border:1px solid #e2e8f0}.notice-summary{font-size:16px;color:#334155;line-height:1.7;margin-top:10px}.section-title{margin:24px 0 8px;font-size:18px;color:#475569;border-top:1px solid #e5edf7;padding-top:18px}
a{color:#1d4ed8;font-weight:800;text-decoration:none}@media(max-width:900px){.control-grid{grid-template-columns:1fr}.source-card{order:2}}@media(max-width:720px){.wrap{padding:0 14px 18px}.hero{padding:16px}h1{font-size:24px}.result-head{display:block}.field-grid{grid-template-columns:1fr}.ask-card{padding:10px}.utility-row{gap:8px}}
</style>
</head>
<body>
<div class="wrap">
<header class="sticky-top"><section class="hero"><h1>필요한 지원사업과 조달정보를 한 번에 찾아보세요</h1><p>궁금한 내용을 평소 말하듯 입력하면 기업마당, K-Startup, 나라장터 등에서 관련 공고를 찾고 핵심 내용과 확인 포인트를 AI가 정리해 드립니다.</p></section><div class="top-controls"><div class="control-grid"><section class="card ask-card"><div class="ask-label">찾고 싶은 내용을 입력하세요</div><div class="ask-box"><textarea id="criteria" placeholder="무엇이든 물어보세요"></textarea><button class="send-arrow" id="filterBtn" title="검색" aria-label="검색">↑</button></div><div class="utility-row"><label>수집 개수 <input id="limit" type="number" min="3" max="50" value="20"></label><label>알림 개수 <input id="sendLimit" type="number" min="1" max="10" value="5"></label><button id="sendBtn">요약 카카오톡 발송</button><button id="emailBtn" title="다음 단계에서 SMTP/Google Workspace 연동">이메일 알림 준비중</button></div></section><section class="card source-card"><div class="source-title">모니터링 소스</div><div id="sourceReason" class="source-reason">질문을 입력하면 관련 소스를 자동 선택합니다.</div><div id="sourceList" class="source-list"></div><span id="log" class="log">대기 중</span></section></div></div></header>
<div class="grid">
<main class="card result-panel"><h2>조건 일치 결과</h2><div class="stats"><div class="stat"><span>수집 항목</span><b id="cntAll">0</b></div><div class="stat"><span>조건 일치</span><b id="cntMatch">0</b></div></div><div id="summary" class="summary"><h3>AI 적용 요약 정보</h3><div>질문을 입력하고 RAG 검색을 실행하면 요약이 표시됩니다.</div></div><div id="results"></div></main>
</div></div>
<script>
const $=id=>document.getElementById(id);const state={sources:{},notices:[],matches:[],terms:[],engine:null,summary:null,selectedKey:''};
function log(t){$('log').textContent=t}
async function post(url,data){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});if(!r.ok)throw new Error(await r.text());return r.json()}
function firstVal(obj,keys,fallback){for(const k of keys){if(obj&&obj[k])return obj[k]}return fallback}
function extractDateText(m){return firstVal(m,['display_published_at','published_at','created_at','pub_date','announce_date','posted_at'],'확인 필요')}
function extractDeadlineText(m){return firstVal(m,['display_deadline','display_period','application_period','deadline','due_date','end_date','receipt_period'],'공고문 확인 필요')}
async function loadCatalog(){const r=await fetch('/api/sources');const d=await r.json();state.sources=d.sources}
function renderSourcePanel(route){const names=(route&&route.names)||Object.values(state.sources).filter(x=>x.default).map(x=>x.name);$('sourceReason').textContent=(route&&route.reason)||'특정 소스명이 없으면 기본 전체 소스를 자동 검색합니다.';$('sourceList').innerHTML=(names||[]).map(n=>`<span class="source-chip">${n}</span>`).join('')}
async function selectedForQuery(){const r=await post('/api/infer-sources',{criteria:$('criteria').value});state.route=r;renderSourcePanel(r);return r.sources||Object.keys(state.sources)}
function deadlineStatus(m){return (m.deadline_status)||{status:'unknown',label:'기한 확인 필요'}}
function groupResults(arr){const active=[],expired=[];arr.forEach(m=>{(deadlineStatus(m).status==='expired'?expired:active).push(m)});return {active,expired}}
function resultCard(m){const date=extractDateText(m);const site=firstVal(m,['source_name','source'],'확인 필요');const org=firstVal(m,['display_organization','organization','executing_org'],'확인 필요');const region=firstVal(m,['region'],'공고문 확인');const target=firstVal(m,['target'],'공고문 확인');const field=firstVal(m,['support_field','category'],'공고문 확인');const deadline=extractDeadlineText(m);const amount=firstVal(m,['amount'],'공고문 확인');const views=firstVal(m,['view_count','views','hit_count','read_count','조회수'],'확인 필요');const summary=firstVal(m,['summary'],'요약문 없음');const fit=m.fit_judgment||{};const ds=deadlineStatus(m);const statusClass=ds.status==='expired'?'expired':(ds.status==='open'?'open':'unknown');return `<article class="result ${statusClass}"><div class="result-head"><div><div class="badges"><span class="badge ${statusClass}">${ds.label}</span><span class="badge">관련도 ${m.label} · ${m.score}</span><span class="badge">적합성 ${fit.verdict||'검토'}</span></div><h3>${m.display_title||m.title||'제목 없음'}</h3><div class="notice-summary"><b>요약문:</b> ${summary}</div></div><div><a href="${m.url||'#'}" target="_blank">원문 보기</a></div></div><div class="field-grid"><div class="field"><b>마감일:</b>${deadline}</div><div class="field"><b>기관:</b>${org}</div><div class="field"><b>지역:</b>${region}</div><div class="field"><b>지원대상:</b>${target}</div><div class="field"><b>지원분야:</b>${field}</div><div class="field"><b>지원금액:</b>${amount}</div><div class="field"><b>공지 날짜:</b>${date}</div><div class="field"><b>공지 사이트명:</b>${site}</div><div class="field"><b>조회수:</b>${views}</div><div class="field"><b>기한:</b>${ds.label}</div><div class="field"><b>URL:</b><a href="${m.url||'#'}" target="_blank">원문 보기</a></div></div><div class="ai-box"><b>AI 요약:</b> ${m.ai_summary||m.rag_reason||''}</div><div class="reason"><b>왜 추천했나:</b> ${(fit.reasons||[]).join(' ')||'질문 조건과의 관련성을 검토하세요.'}</div></article>`}
function render(){
 $('cntAll').textContent=state.notices.length;$('cntMatch').textContent=state.matches.length;
 if(state.summary){$('summary').innerHTML=`<h3>AI 적용 요약 정보</h3><div>${state.summary.answer||''}</div>${(state.summary.bullets||[]).map(b=>`<div>• ${b}</div>`).join('')}${(state.summary.next_actions||[]).length?`<div style="margin-top:8px"><b>다음 행동:</b> ${state.summary.next_actions.join(' → ')}</div>`:''}`}
 const arr=state.matches.filter(m=>!m.is_demo_watch_item);const g=groupResults(arr);let html='';if(g.active.length){html+=`<div class="section-title">기한이 남은 결과 / 상시·확인 필요 항목 ${g.active.length}건</div>`+g.active.map(resultCard).join('')}if(g.expired.length){html+=`<div class="section-title">기한이 지난 결과 ${g.expired.length}건 · 참고용</div>`+g.expired.map(resultCard).join('')} $('results').innerHTML=html||'<p class="meta">아직 조건 일치 결과가 없습니다. 선택 소스를 수집한 뒤 RAG 검색을 눌러주세요.</p>'}
async function collect(){const sources=await selectedForQuery();const currentKey=sources.slice().sort().join('|');log((state.route&&state.route.reason?state.route.reason:'관련 소스 자동 선택')+' 수집 중...');const data=await post('/api/collect',{sources:sources,limit:Number($('limit').value||20),criteria:$('criteria').value});state.notices=data.notices||[];state.selectedKey=currentKey;state.matches=[];state.summary=null;log(`${(state.route&&state.route.names?state.route.names.join(', '):'선택 소스')} 수집 완료: ${state.notices.length}건`);render()}
async function filter(){try{$('filterBtn').disabled=true;const sources=await selectedForQuery();const currentKey=sources.slice().sort().join('|');if(!state.notices.length || state.selectedKey!==currentKey)await collect();log('질문 조건에 맞는 공고를 검색 중...');const data=await post('/api/filter',{criteria:$('criteria').value,notices:state.notices});state.matches=data.matches||[];state.terms=[];state.engine=null;state.summary=data.ai_summary;log(`RAG 검색 완료: ${state.matches.length}건 / 수집 항목: ${state.notices.length}건`);render()}catch(e){log('오류: '+e.message)}finally{$('filterBtn').disabled=false}}
async function sendKakao(){try{$('sendBtn').disabled=true;if(!state.matches.length)await filter();const data=await post('/api/send-kakao',{criteria:$('criteria').value,matches:state.matches.slice(0,Number($('sendLimit').value||5))});log(JSON.stringify(data,null,2))}catch(e){log('오류: '+e.message)}finally{$('sendBtn').disabled=false}}
$('filterBtn').onclick=filter;$('sendBtn').onclick=sendKakao;$('criteria').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();filter();}});$('criteria').addEventListener('input',()=>{$('filterBtn').disabled=!$('criteria').value.trim();});$('filterBtn').disabled=true;loadCatalog().then(()=>renderSourcePanel(null));
</script></body></html>"""
class Handler(BaseHTTPRequestHandler):
    def _send(self,status=200,body=b'',content_type='application/json; charset=utf-8'):
        self.send_response(status); self.send_header('Content-Type',content_type); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body)
    def _json(self,data,status=200): self._send(status,json.dumps(data,ensure_ascii=False,default=str).encode('utf-8'))
    def _body(self):
        l=int(self.headers.get('Content-Length') or 0); return json.loads(self.rfile.read(l).decode('utf-8')) if l else {}
    def do_GET(self):
        if self.path in ('/','/index.html'): self._send(200,INDEX_HTML.encode('utf-8'),'text/html; charset=utf-8')
        elif self.path=='/api/health': self._json({'ok':True,'time':dt.datetime.now().isoformat(timespec='seconds')})
        elif self.path=='/api/sources': self._json({'sources':{k:{**v,'default':k in DEFAULT} for k,v in SOURCES.items()}})
        else: self._json({'error':'not found'},404)
    def do_POST(self):
        try:
            data=self._body()
            if self.path=='/api/collect':
                srcs=data['sources'] if 'sources' in data else None
                r=collect_notices(int(data.get('limit') or 25),srcs,data.get('criteria','')); r['notices']=[notice_to_dict(n) for n in r['notices']]; self._json(r)
            elif self.path=='/api/infer-sources':
                srcs,reason=infer_sources_from_query(data.get('criteria','')); self._json({'sources':srcs,'names':[SOURCES[s]['name'] for s in srcs if s in SOURCES],'reason':reason})
            elif self.path=='/api/filter': self._json(rag_filter(data.get('notices',[]),data.get('criteria','')))
            elif self.path=='/api/send-kakao':
                matches=data.get('matches',[]); text=make_digest(matches,data.get('criteria','')); REPORTS.mkdir(exist_ok=True); out=REPORTS/'web_filtered_digest.md'; out.write_text(text,encoding='utf-8'); res=send_kakao_personal(f'사회적기업 맞춤 모니터링 {len(matches)}건',text,receiver='me',dry_run=False); res['digest_path']=str(out); self._json(res)
            else: self._json({'error':'not found'},404)
        except Exception as e: self._json({'error':str(e)},500)
    def log_message(self,fmt,*args): print(f'[{dt.datetime.now().isoformat(timespec="seconds")}] {self.address_string()} {fmt%args}')
def main():
    prepare_env(); ap=argparse.ArgumentParser(); ap.add_argument('--host',default='0.0.0.0'); ap.add_argument('--port',type=int,default=8091); a=ap.parse_args(); srv=ThreadingHTTPServer((a.host,a.port),Handler); print(f'Social enterprise monitoring web app: http://{a.host}:{a.port}'); srv.serve_forever()
if __name__=='__main__': main()
