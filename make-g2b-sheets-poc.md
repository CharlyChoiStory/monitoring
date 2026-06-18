# Make POC: 나라장터 G2B 공고 → Google Sheets 자동 기록

## 목적

상상우리 미팅에서 30분 안에 보여줄 수 있는 간단한 Make 자동화 POC입니다.

흐름:

```text
Make Run once
→ HTTP 모듈로 charly-ai-monitoring API 호출
→ results 배열 Iterator
→ Google Sheets Add a Row
→ 시트에 나라장터 공고 자동 기록
```

> 현재 `https://charly-ai-monitoring.vercel.app/api/phase3/search`는 이미 나라장터 G2B 데이터가 연동된 API입니다. Make는 이 API를 호출해서 결과를 Google Sheet에 기록만 하면 됩니다.

---

## 1. Google Sheet 준비

새 Google Sheet 이름 예시:

```text
나라장터_Make_POC
```

첫 번째 행에 아래 헤더를 그대로 붙여넣으세요.

```csv
수집일시,검색조건,공고ID,출처,공고명,기관,공고일,마감일,마감상태,금액,분야,AI요약,원문URL,처리상태
```

---

## 2. Make 시나리오 모듈 구성

### Module 1. Tools > Set variable 또는 Scheduler

30분 데모에서는 Scheduler보다 **Run once**가 좋습니다.

변수명을 쓸 수 있다면:

- Variable name: `search_query`
- Value:

```text
나라장터에서 AI 교육 디지털 전환 관련 용역 공고
```

간단히 하려면 변수 없이 HTTP Body에 검색어를 직접 넣어도 됩니다.

---

### Module 2. HTTP > Make a request

설정값:

- Method: `POST`
- URL:

```text
https://charly-ai-monitoring.vercel.app/api/phase3/search
```

- Headers:

```text
Content-Type: application/json
```

- Body type: `Raw`
- Content type: `JSON (application/json)`
- Request content:

```json
{
  "query": "나라장터에서 AI 교육 디지털 전환 관련 용역 공고",
  "limit": 10,
  "filters": {
    "sources": ["g2b"]
  }
}
```

정상 응답 확인 포인트:

- `count`: 결과 개수
- `results[]`: 공고 목록 배열
- `results[].title`: 공고명
- `results[].url`: 원문 URL

---

### Module 3. Tools > Iterator

- Array: HTTP 모듈 응답의 `results`

Make UI에서는 보통 다음처럼 선택합니다.

```text
HTTP - Make a request > Body > results
```

또는 HTTP 응답이 문자열로 보이면 JSON parse 옵션을 켜거나 `Parse JSON` 모듈을 HTTP 뒤에 추가합니다.

---

### Module 4. Google Sheets > Add a Row

연결할 스프레드시트:

```text
나라장터_Make_POC
```

시트: 첫 번째 시트

컬럼 매핑:

- 수집일시: `now`
- 검색조건: `나라장터에서 AI 교육 디지털 전환 관련 용역 공고`
- 공고ID: `notice_id`
- 출처: `source_name`
- 공고명: `display_title` 또는 `title`
- 기관: `display_organization` 또는 `organization`
- 공고일: `display_published_at` 또는 `published_at`
- 마감일: `display_deadline`
- 마감상태: `deadline_status.label`
- 금액: `amount`
- 분야: `support_field` 또는 `category`
- AI요약: `ai_summary`
- 원문URL: `url`
- 처리상태: `신규`

---

## 3. 데모 진행 멘트

```text
지금 Make가 나라장터 API를 직접 호출해서 AI/디지털 교육 관련 공고를 가져오고 있습니다.
가져온 공고 목록은 Iterator로 한 건씩 분리되고, Google Sheets에 자동으로 행이 추가됩니다.
담당자는 나라장터를 매일 검색하지 않고 이 시트만 보면 됩니다.
```

---

## 4. 본부장님께 보여줄 핵심 가치

```text
Make는 나라장터를 매일 확인하는 반복 작업을 대신합니다.
이미 연동된 API에서 공고를 가져오고, Google Sheet에 자동 기록하므로 담당자는 검토와 의사결정에 집중할 수 있습니다.
다음 단계에서는 AI가 관련성 점수와 담당 부서까지 자동 분류하게 만들 수 있습니다.
```

---

## 5. 30분 POC 범위

오늘 POC에서는 여기까지만 보여주는 것을 권장합니다.

- 나라장터 G2B API 결과 가져오기
- 결과를 공고별로 분리
- Google Sheet에 자동 행 추가

오늘 하지 않는 것:

- 자동 스케줄 운영
- 중복 제거
- 담당자별 라우팅
- 실제 입찰 판단 자동화

이유: 30분 데모에서는 “작동하는 자동화 흐름”을 보여주는 것이 핵심입니다.

---

## 6. 확장안

POC 성공 후 확장 순서:

1. 중복 공고 제외
2. 마감일 지난 공고 제외
3. AI 관련성 점수 추가
4. 담당 부서 자동 분류
5. 이메일/Telegram 알림 추가
6. 기업마당/K-Startup/카카오임팩트까지 확장

---

## 7. 테스트용 curl

Make 설정 전 API가 살아 있는지 확인하려면:

```bash
curl -L -s -X POST 'https://charly-ai-monitoring.vercel.app/api/phase3/search' \
  -H 'Content-Type: application/json' \
  --data '{"query":"나라장터에서 AI 교육 디지털 전환 관련 용역 공고","limit":5,"filters":{"sources":["g2b"]}}'
```
