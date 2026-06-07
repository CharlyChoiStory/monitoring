import sys, tempfile; sys.path.insert(0,'src')
from se_monitor.models import Notice
from se_monitor.db import upsert
def test_diff_new_nochange_deadline():
    db=tempfile.NamedTemporaryFile(delete=True).name
    n=Notice(source='x',source_id='1',title='사회적기업 공고',application_period='A')
    assert upsert(n,db)=='new'
    assert upsert(n,db)=='no_change'
    n2=Notice(source='x',source_id='1',title='사회적기업 공고',application_period='B')
    assert upsert(n2,db)=='deadline_changed'
