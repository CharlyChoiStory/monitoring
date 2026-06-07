import sys; sys.path.insert(0,'src')
from se_monitor.models import Notice
from se_monitor.relevance import score
def test_relevance_high():
    n=Notice(source='x',source_id='1',title='사회적기업 판로 지원사업',summary='협동조합과 소셜벤처 대상')
    assert score(n)[0] >= 5
def test_relevance_low():
    n=Notice(source='x',source_id='2',title='일반 행사 안내',summary='무관')
    assert score(n)[0] == 0
