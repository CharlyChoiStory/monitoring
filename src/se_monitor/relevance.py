CORE=['사회적기업','예비사회적기업','소셜벤처','협동조합','마을기업','자활기업','사회적경제','ESG','임팩트','공공구매','우선구매','돌봄','환경','기후','교육','판로','정책자금','사업화','R&D','컨설팅']
def score(notice, keywords=None):
    keywords=keywords or CORE; title=notice.title or ''; summary=notice.summary or ''; target=notice.target or ''; tags=' '.join(notice.tags or [])
    s=0; hits=[]
    for kw in keywords:
        add=(3 if kw in title else 0)+(2 if kw in summary else 0)+(2 if kw in target or kw in tags else 0)
        if add: hits.append(kw); s+=add
    return s, hits, ('높음' if s>=5 else '중간' if s>=2 else '낮음')
