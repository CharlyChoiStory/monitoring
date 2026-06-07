from se_monitor.relevance import score
def digest(items):
    lines=['# 사회적기업 공고 모니터링 Digest','']
    if not items: return '# 사회적기업 공고 모니터링 Digest\n\n신규/관련 공고가 없습니다.\n'
    for notice,change in items:
        s,h,label=score(notice)
        lines += [f'## [{label}] {notice.title}',f'- 출처: {notice.source}',f'- 변경: {change}',f'- 기관: {notice.organization or "-"}',f'- 신청기간: {notice.application_period or "-"}',f'- 관련 키워드: {", ".join(h) if h else "-"}',f'- 요약: {(notice.summary or notice.title)[:250]}',f'- 원문: {notice.url}','']
    lines.append('※ 본 요약은 자동 수집/분류 결과입니다. 신청 전 반드시 원문을 확인하세요.')
    return '\n'.join(lines)
