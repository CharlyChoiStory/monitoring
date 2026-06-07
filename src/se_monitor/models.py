from dataclasses import dataclass, asdict
import hashlib, json
@dataclass
class Notice:
    source:str; source_id:str; title:str; url:str=''; organization:str|None=None; executing_org:str|None=None; category:str|None=None; target:str|None=None; summary:str|None=None; published_at:str|None=None; application_period:str|None=None; tags:list[str]=None; attachment_name:str|None=None; attachment_url:str|None=None; raw_hash:str=''
    def __post_init__(self):
        if self.tags is None: self.tags=[]
        if not self.raw_hash:
            d=asdict(self); d.pop('raw_hash',None)
            self.raw_hash=hashlib.sha256(json.dumps(d,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()
