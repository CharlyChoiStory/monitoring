import sqlite3, json, datetime
DB='data/monitor.sqlite'
def connect(path=DB): return sqlite3.connect(path)
def init(path=DB):
    con=connect(path); cur=con.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS notices(id INTEGER PRIMARY KEY,source TEXT,source_id TEXT,title TEXT,url TEXT,organization TEXT,executing_org TEXT,category TEXT,target TEXT,summary TEXT,published_at TEXT,application_period TEXT,tags TEXT,attachment_name TEXT,attachment_url TEXT,raw_hash TEXT,first_seen_at TEXT,last_seen_at TEXT,UNIQUE(source,source_id))")
    cur.execute("CREATE TABLE IF NOT EXISTS notice_changes(id INTEGER PRIMARY KEY,notice_key TEXT,change_type TEXT,old_hash TEXT,new_hash TEXT,changed_at TEXT)")
    con.commit(); con.close()
def upsert(notice,path=DB):
    init(path); con=connect(path); cur=con.cursor(); now=datetime.datetime.now().isoformat(timespec='seconds')
    cur.execute('SELECT raw_hash,application_period,attachment_name FROM notices WHERE source=? AND source_id=?',(notice.source,notice.source_id)); row=cur.fetchone()
    if not row:
        vals=(notice.source,notice.source_id,notice.title,notice.url,notice.organization,notice.executing_org,notice.category,notice.target,notice.summary,notice.published_at,notice.application_period,json.dumps(notice.tags,ensure_ascii=False),notice.attachment_name,notice.attachment_url,notice.raw_hash,now,now)
        cur.execute('INSERT INTO notices(source,source_id,title,url,organization,executing_org,category,target,summary,published_at,application_period,tags,attachment_name,attachment_url,raw_hash,first_seen_at,last_seen_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',vals); ct='new'; old=None
    else:
        oldhash,oldperiod,oldatt=row; ct='no_change'; old=oldhash
        if oldperiod!=notice.application_period: ct='deadline_changed'
        elif oldatt!=notice.attachment_name: ct='attachment_changed'
        elif oldhash!=notice.raw_hash: ct='updated'
        if ct!='no_change': cur.execute('UPDATE notices SET title=?,url=?,organization=?,executing_org=?,category=?,target=?,summary=?,published_at=?,application_period=?,tags=?,attachment_name=?,attachment_url=?,raw_hash=?,last_seen_at=? WHERE source=? AND source_id=?',(notice.title,notice.url,notice.organization,notice.executing_org,notice.category,notice.target,notice.summary,notice.published_at,notice.application_period,json.dumps(notice.tags,ensure_ascii=False),notice.attachment_name,notice.attachment_url,notice.raw_hash,now,notice.source,notice.source_id))
        else: cur.execute('UPDATE notices SET last_seen_at=? WHERE source=? AND source_id=?',(now,notice.source,notice.source_id))
    if ct!='no_change': cur.execute('INSERT INTO notice_changes(notice_key,change_type,old_hash,new_hash,changed_at) VALUES(?,?,?,?,?)',(notice.source+':'+notice.source_id,ct,old,notice.raw_hash,now))
    con.commit(); con.close(); return ct
