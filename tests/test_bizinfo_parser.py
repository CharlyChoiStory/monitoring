import sys; sys.path.insert(0,'src')
from pathlib import Path
from se_monitor.collectors.bizinfo import parse_xml
def test_bizinfo_sample():
    n=parse_xml(Path('tests/fixtures/bizinfo_sample.xml').read_text(encoding='utf-8'))[0]
    assert n.source_id=='PBLN_000000000080236'
    assert n.title=='착한임대인 장관 표창 신청 연장 공고'
    assert n.organization=='중소벤처기업부'
    assert n.executing_org=='지방중소벤처기업청'
    assert n.application_period=='20220727 ~ 20220930'
    assert n.attachment_name.endswith('.pdf')
