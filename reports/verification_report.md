# 사회적기업 공고 모니터링 MVP 검증 보고서

## 1. 구현 위치
- 프로젝트: `/opt/data/workspace/social_enterprise_monitoring_mvp`
- 대상: 기업마당 Bizinfo + K-Startup
- 알림 방식: dry-run만 구현. 실제 Telegram/이메일/카카오톡 발송 없음.
- 스케줄링: cron 미등록. 별도 승인 후 등록 가능.

## 2. 구현 범위
- Bizinfo XML/RSS 파서: `src/se_monitor/collectors/bizinfo.py`
- K-Startup HTML 링크 수집기: `src/se_monitor/collectors/kstartup.py`
- SQLite 저장소/중복·변경 감지: `src/se_monitor/db.py`
- 사회적기업 관련성 점수화: `src/se_monitor/relevance.py`
- 담당자용 Markdown Digest 생성: `src/se_monitor/summarize.py`
- dry-run 알림 메시지 생성: `src/se_monitor/notify.py`
- 단일 실행 스크립트: `scripts/run_once.py`

## 3. 검증 결과
```text
....                                                                     [100%]
4 passed in 0.02s
initialized data/monitor.sqlite
bizinfo: fetched 1, new 1, updated 0, relevant_changes 1
kstartup: fetched 5, new 5, updated 0, relevant_changes 2
Digest: reports/latest_digest.md
[DRY-RUN 알림] 실제 발송하지 않았습니다.

# 사회적기업 공고 모니터링 Digest

## [중간] 착한임대인 장관 표창 신청 연장 공고
- 출처: bizinfo
- 변경: new
- 기관: 중소벤처기업부
- 신청기간: 20220727 ~ 20220930
- 관련 키워드: 사회적기업
- 요약: 사회적기업과 중소기업에게 도움이 될 수 있는 사업 요약입니다.
- 원문: https://www.bizinfo.go.kr/web/lay1/bbs/S1T122C128/AS/74/view.do?pblancId=PBLN_000000000080236

## [높음] 사업화 D-19 마감일자 2026-06-24 초격차 스타트업 프로젝트 모두의 챌린지 AX 참여기업 모집공고(추경) 새로운게시글 초격차 스타트업 프로젝트 창업진흥원 조회 2,486
- 출처: kstartup
- 변경: new
- 기관: 창업진흥원
- 신청기간: -
- 관련 키워드: 사업화
- 요약: 사업화 D-19 마감일자 2026-06-24 초격차 스타트업 프로젝트 모두의 챌린지 AX 참여기업 모집공고(추경) 새로운게시글 초격차 스타트업 프로젝트 창업진흥원 조회 2,486
- 원문: https://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do?schM=view&pbancSn=177760

## [높음] 사업화 D-17 마감일자 2026-06-22 초격차 스타트업 프로젝트(DIPS) Link-up(링크업) - 4대 도메인 AX 프로그램 창업기업 모집공고(2차) 새로운게시글 초격차 스타트업 프로젝트 창업진흥원 조회 3,818
- 출처: kstartup
- 변경: new
- 기관: 창업진흥원
- 신청기간: -
- 관련 키워드: 사업화
- 요약: 사업화 D-17 마감일자 2026-06-22 초격차 스타트업 프로젝트(DIPS) Link-up(링크업) - 4대 도메인 AX 프로그램 창업기업 모집공고(2차) 새로운게시글 초격차 스타트업 프로젝트 창업진흥원 조회 3,818
- 원문: https://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do?schM=view&pbancSn=177764

※ 본 요약은 자동 수집/분류 결과입니다. 신청 전 반드시 원문을 확인하세요.
```

## 4. 주요 산출 파일
- `README.md`
- `config/keywords.yaml`
- `config/sources.yaml`
- `data/monitor.sqlite`
- `docs/operations.md`
- `docs/source-map.md`
- `pytest.ini`
- `reports/latest_digest.md`
- `requirements-dev.txt`
- `requirements.txt`
- `scripts/init_db.py`
- `scripts/run_once.py`
- `scripts/send_test_digest.py`
- `src/se_monitor/__init__.py`
- `src/se_monitor/collectors/__init__.py`
- `src/se_monitor/collectors/bizinfo.py`
- `src/se_monitor/collectors/kstartup.py`
- `src/se_monitor/db.py`
- `src/se_monitor/models.py`
- `src/se_monitor/notify.py`
- `src/se_monitor/relevance.py`
- `src/se_monitor/summarize.py`
- `tests/fixtures/bizinfo_sample.xml`
- `tests/test_bizinfo_parser.py`
- `tests/test_diff.py`
- `tests/test_relevance.py`

## 5. 실행 방법
```bash
cd /opt/data/workspace/social_enterprise_monitoring_mvp
python3 scripts/init_db.py
python3 scripts/run_once.py --sources bizinfo,kstartup --digest --limit 20
python3 scripts/send_test_digest.py
```

## 6. 운영상 주의
- Bizinfo 실제 API URL은 환경변수 `BIZINFO_API_URL`로 주입한다. 현재는 URL 미지정 시 fixture 기반으로 검증한다.
- 업로드 문서의 인증키는 코드/config에 예시값만 두었고, 별도 비밀값 저장은 하지 않았다.
- K-Startup은 현재 공개 HTML 구조를 파싱한다. 사이트 구조 변경 시 collector 보정이 필요하다.
- 실제 외부 알림과 cron 등록은 별도 승인 후 진행한다.
