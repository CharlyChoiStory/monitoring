import pathlib, sys; sys.path.insert(0,'src')
from se_monitor.notify import dry_run_message
text=pathlib.Path('reports/latest_digest.md').read_text(encoding='utf-8') if pathlib.Path('reports/latest_digest.md').exists() else 'Digest 없음'
print(dry_run_message(text))
