# 추천문법 (pickgrammar)

**AI가 상품을 추천할 때 실제 답변에서 반복해 쓰는 ‘추천 이유 표현(기준어)’을 카테고리별 사전으로 모으고, 셀러가 상품 문구를 붙여넣으면 그 말을 담았는지 3초 안에 점검해 주는 정적 웹 도구.**

- 배포 주소(예정): https://jake4176.github.io/pickgrammar/
- 데이터 출처: [GenRank.com](https://www.genrank.com/ko-kr) 공개 API v2 — 화면마다 측정 주와 `출처: GenRank.com`, 원본 페이지 링크를 표기
- 비용: 0원 (GitHub Pages, 서버 없음, 결제 없음)

---

## 무엇을 하는 사이트인가

순위 사이트는 “누가 1위인지”만 알려 줍니다. 추천문법은 **“AI가 어떤 말로 추천하는지”**를 다룹니다.

이번 주 데이터: **4개 카테고리 · 질문 35개 · AI 답변 210개(원문 312,817자) · 기준어 81개**

| 화면 | 주소 | 내용 |
|---|---|---|
| 홈 | `/` | 첫 화면 아래 문구 점검 상자, 이번 주 사전 목록, 이번 주에 늘고 준 말, 데이터에서 확인한 사실 |
| 카테고리 | `/c/{category}` | 기준어 사전(정의·답변 수·횟수·지난주 대비·AI 예문 1개), 주간 변화, AI가 인용한 출처 유형·도메인, 질문 목록, 브랜드(가나다순) |
| 기준어 | `/w/{word}` | 이 말이 쓰인 실제 AI 문장, 복사용 문장 틀, 이 말이 나온 질문 |
| 질문 | `/q/{slug}` | 이 질문에 AI가 쓴 기준어, 답변에서 뽑은 문장, GenRank 원본 질문 링크 |
| 브랜드 | `/e/{slug}` | AI 답변이 이 이름을 부를 때 쓴 문장만 (순위·점수·비율 없음) |
| 문구 점검 | `/check` | 상품 문구를 붙여넣으면 기준어 담김/빠짐 표시, 빠진 말의 AI 문장과 문장 틀 복사, localStorage 점검 기록 |
| 소개 | `/about` | 방법, 쓰는 API, 하지 않는 것, 개인정보 |

카테고리: 조명(`products-home-lighting`) · 침구·타월(`products-home-bedding`) · 공기청정기·냉난방(`products-home-air`) · 선케어·자외선 차단(`products-beauty-suncare`)

### 문구 점검 흐름

1. 상세페이지 첫 문장·상품명·블로그 원고·쇼츠 대본을 붙여넣는다.
2. 카테고리를 고르고 **기준어 점검**을 누른다.
3. 결과: “조명 기준어 20개 중 6개를 담았습니다” + 내 문구에 담긴 말 형광 표시 + 담긴 말/빠진 말 목록.
4. 빠진 말마다 **AI가 실제로 쓴 문장**과 **복사용 문장 틀**(`문장 틀 복사` 버튼)을 보여 준다.
5. 점검 기록은 브라우저 `localStorage`에만 남는다(문구 내용은 어떤 서버로도 전송하지 않음).
6. 재방문 시 이번 주에 사전이 갱신됐다는 알림(지난 방문 주와 비교).

---

## 데이터와 API

모든 데이터는 **빌드 단계에서만** GenRank API v2를 호출해 가져옵니다. 브라우저는 API를 직접 부르지 않습니다(CORS 없음, 키 노출 없음).

| 경로 | 쓰임 |
|---|---|
| `GET /runs?language=ko&weeks=4` | 최신 완료 주(측정 주)와 지난주 결정 |
| `GET /models?language=ko` | 측정 AI 패널 수(6곳)와 이름 |
| `GET /categories?language=ko&limit=1000` | 카테고리 이름·상위 분류 |
| `GET /categories/{key}/questions?language=ko&limit=200` | 카테고리별 활성 질문 |
| `GET /questions/results?language=ko&slugs=…` | 활성 질문의 AI 답변 원문·이름·인용 (기준어·문장의 유일한 출처) |
| `GET /questions/{slug}/results?language=ko&week=…` | 지난주 답변 원문(주간 변화 비교) |
| `GET /categories/{key}/citations?language=ko&limit=30&urls=0` | 그 주 AI 답변이 인용한 출처 유형·도메인 |

### 주간 갱신 비용

주 1회 실행당: 요청 약 44건(질문 목록 4 + 벌크 4 + 지난주 35 + citations 4 + runs/models/categories 3), 한도 차감 약 74건(벌크 35 + 지난주 35 + citations 4).
개발 트랙 한도(분당 30 · 하루 1,000 · 한 달 10,000) 안에서 여유 있게 돌아갑니다. 클라이언트가 2.1초 간격으로 호출하고 429 응답이면 `Retry-After`만큼 기다렸다 다시 시도합니다.

### 스냅샷

`data/snapshot/`에 **파생 데이터만** 커밋합니다: 기준어별 답변 수·횟수·예문, 질문별 기준어와 문장, 브랜드 문장, 인용 집계, 지난주 수치. API가 준 전체 응답 원문은 저장소에 넣지 않습니다.

---

## 기준어는 어떻게 세나

- 카테고리마다 기준어와 표기 변형을 `lib/lexicons/{category}.json`에 정해 둡니다. 예: `밝기 조절` ← `밝기 조절 · 밝기조절 · 밝기를 조절 · 조광 · 디밍`.
- 답변 원문(마크다운 제거 후)에서 그 표기가 나온 **답변 수**(몇 개 답변에서)와 **횟수**(모두 몇 번)를 셉니다. ASCII 표기는 단어 경계를 지켜 `PA`가 `spa`에 걸리지 않게 합니다.
- 가성비·추천·제품·디자인·가격 같은 일반어는 기준어에서 뺐습니다.
- 주간 변화는 지난주와 이번 주에 **모두 측정된 질문의 답변끼리만** 비교합니다(이번 주 새 질문은 제외).
- 예문은 마크다운을 벗긴 문장 단위로 고르며, 질문이 겹치지 않게 먼저 뽑습니다.
- 기준어마다 1줄 뜻풀이(`def`)와 복사용 문장 틀(`template`)을 사람이 씁니다. 문장 틀은 “제품에 실제로 해당할 때만 쓰세요”라는 안내와 함께 제공합니다.

---

## 안정성

- 빈 답변·실패 응답(`status != ok`)은 분모에서 제외합니다.
- 지난주에 측정되지 않은 질문은 404를 정상 응답으로 처리하고 비교에서 뺍니다.
- 429는 `Retry-After`만큼 기다렸다 재시도, 5xx는 지수 백오프, 4xx는 본문 오류 메시지와 함께 실패합니다.
- 빌드가 실패하면 커밋이 없어 **마지막 성공 스냅샷이 그대로 유지**됩니다.
- OG 이미지는 한국어 폰트가 없는 환경에서도 이전 빌드 이미지를 유지합니다(워크플로에서는 `fonts-noto-cjk` 설치).
- `scripts/check_links.py`가 깨진 내부 링크, 누락된 title/description/og:image, 금지 문구를 빌드 뒤 검사합니다.

---

## 키 관리

- GenRank API 키는 GitHub 저장소 Secrets의 `GENRANK_API_KEY`에만 있습니다. 워크플로가 `${{ secrets.GENRANK_API_KEY }}`를 환경변수로 넘깁니다.
- 키는 코드·스냅샷·HTML·JS 어디에도 쓰지 않습니다. 브라우저에서 API를 부르지 않습니다.
- 페이지의 모든 것은 정적 HTML/JS이며, 점검은 내려받은 기준어 JSON과 글자 비교만 합니다.

---

## 저장소 구조

```
.github/workflows/weekly.yml   주간 갱신(매주 월요일 03:00 KST) + 수동 실행
lib/
  categories.json              수집 대상 카테고리와 화면 이름
  lexicons/*.json              카테고리별 기준어(정의·표기 변형·문장 틀)
  genrank.py                   GenRank API 클라이언트(페이싱·재시도·한도 기록)
  keywords.py                  문장 분리·표기 매칭·예문 선택
  collect.py                   API → data/snapshot (파생 데이터)
  build_site.py                스냅샷 → docs/ 정적 HTML
  og.py                        og:image (1200×630) 생성
  static/style.css, app.js     인쇄 사전/교정지 스타일, 문구 점검 위젯
scripts/
  check_links.py               빌드 후 자가 검사
  shoot.sh                     로컬 서버 + 헤드리스 크롬 스크린샷
  fetch_raw.py                 (개발용) 원문 표본 수집
  deploy_github.sh             (쓰기 권한 있을 때) 저장소 생성·푸시·Secret·Pages·검증
deploy/ELDO_PROMPT.md          브라우저(GitHub 웹)로 배포할 때 붙여넣는 프롬프트
data/snapshot/                 주간 스냅샷(커밋됨)
docs/                          GitHub Pages 루트(빌드 결과, 커밋됨)
```

---

## 로컬에서 빌드·확인

```bash
pip install -r requirements.txt

# 1) API에서 수집 (키는 환경변수, 저장소에 남지 않음)
GENRANK_API_KEY=... python3 lib/collect.py        # 1주일에 ~74건 차감
#    이미 받아 둔 원문 폴더가 있으면 API 호출 없이:
python3 lib/collect.py --cache-dir /path/to/raw

# 2) 정적 사이트 빌드 (docs/)
SITE_URL=https://jake4176.github.io/pickgrammar/ python3 lib/build_site.py

# 3) 자가 검사
python3 scripts/check_links.py

# 4) 로컬에서 보기
python3 -m http.server 8765 --directory docs
```

주간 갱신(워크플로): `.github/workflows/weekly.yml` — `cron: "0 18 * * 0"`(UTC 일요일 18:00 = 월요일 03:00 KST, GenRank 주간 측정이 끝난 뒤) + `workflow_dispatch`. `data/snapshot`과 `docs`가 바뀌면 커밋하고, Pages(브랜치 `main`, 폴더 `/docs`)가 자동으로 새 빌드를 게시합니다.

---

## 심사 기준(감점 요소) 대응

| 감점 유형 | 이 사이트에서 |
|---|---|
| 브랜드 이름을 넣으면 AI 추천·언급률·인용 출처를 점검하는 리포트 | ❌ 입력은 **브랜드명이 아니라 내 상품 문구**. `/e/{slug}`는 순위·점수·비율 없이 “이 이름이 나온 AI 문장”만 보여 줌. ‘노출’·‘리포트’ 표현 미사용 |
| 순위를 표·차트·지도·대시보드로 재노출 | ❌ 브랜드 순위 데이터를 화면에 아예 넣지 않음. 기준어 목록은 단어 사전(정의+빈도)이며 표·차트 없음 |
| AI 서비스별 비교(합의·편향·불일치) | ❌ 6개 AI를 **합산한 말뭉치**만 사용. AI별 수치·비교 화면 없음. 모델 이름은 소개 페이지의 패널 설명에만 한 번 |
| API 위 챗봇·검색창 | ❌ 대화형 UI 없음. 입력은 문구 붙여넣기 상자 하나, 출력은 체크리스트 |
| 디자인 클리셰(보라/파랑 그라데이션, 이모지 아이콘, 색 띠 카드, 숫자 상자 격자, 유리 상자, 빈말) | ❌ 흰 종이·먹색 타이포·강조색 1개(주황)의 인쇄 사전/교정지 스타일. 그라데이션·이모지·카드·차트 없음 |

가산 요소: GenRank 데이터에 ‘업무 흐름(문구 작성→점검→문장 틀 복사)’과 ‘브라우저 저장(localStorage 기록·주간 갱신 알림)’을 결합. 페이지마다 title·description·og:image, 카테고리·질문·기준어·브랜드별 개별 URL, 데이터마다 측정 주·`출처: GenRank.com`·원본 링크, 주간 자동 갱신.

---

## 개인정보

- 붙여넣은 상품 문구는 서버로 전송하지 않습니다(정적 사이트, 비교는 브라우저 안에서).
- 점검 기록은 `localStorage`(`pickgrammar_checks_v1`)에만 저장되고 점검 페이지에서 지울 수 있습니다.
- 쿠키·분석 도구·광고 없음.

## 출처와 라이선스

- 데이터: [GenRank.com](https://www.genrank.com/ko-kr) 공개 API v2. 각 화면에 측정 주(주 시작 일요일, KST)와 원본 페이지 링크를 표기합니다.
- 이 저장소는 GenRank.com 개발 트랙 공모전 출품작이며 GenRank.com과 별도로 운영됩니다.
- 코드: 공모전 제출·열람 목적 공개. 데이터 이용은 GenRank.com 이용 조건을 따릅니다.
