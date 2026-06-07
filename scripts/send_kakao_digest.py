import argparse
import datetime
import pathlib
import sys

sys.path.insert(0, 'src')
from se_monitor.notify import send_kakao_personal

ap = argparse.ArgumentParser()
ap.add_argument('--to', default=None, help='Kakao receiver identifier. Defaults to KAKAO_RECEIVER or me.')
ap.add_argument('--subject', default=None)
ap.add_argument('--digest', default='reports/latest_digest.md')
ap.add_argument('--dry-run', action='store_true')
args = ap.parse_args()

path = pathlib.Path(args.digest)
body = path.read_text(encoding='utf-8') if path.exists() else '# 사회적기업 공고 모니터링 Digest\n\n생성된 digest 파일이 없습니다.'
subject = args.subject or f'[테스트] 사회적기업 공고 모니터링 Digest {datetime.date.today().isoformat()}'
result = send_kakao_personal(subject, body, receiver=args.to, dry_run=args.dry_run)
print(result)
