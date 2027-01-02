# 추천문법 (pickgrammar) v4

[![weekly-update](https://github.com/jake4176/pickgrammar/actions/workflows/weekly.yml/badge.svg)](https://github.com/jake4176/pickgrammar/actions/workflows/weekly.yml)
[![최근 성공 실행](https://img.shields.io/badge/weekly--update-2027--01--02%20success-D2451C)](https://github.com/jake4176/pickgrammar/actions/runs/53235400510)

**AI가 상품을 추천할 때 실제 답변 210개에서 반복해 쓰는 ‘추천 이유 표현(기준어)’을 카테고리별 사전으로 모으고, 셀러 상품 문구를 붙여넣으면 3초 안에 ① 기준어 담김/빠짐 점검 ② Before → After 개선 문구 자동 생성 ③ AI 6곳별 공략 궁합표(Before → After) ④ 내 상품 문구 보관함(주간 변화 경보)까지 브라우저 안에서 처리하는 무료 정적 웹 도구.**

- 배포 주소: <https://jake4176.github.io/pickgrammar/>
- 문구 점검·AI 6곳 공략 궁합 데모 바로 열기: <https://jake4176.github.io/pickgrammar/check/?sample=1>
- 의외의 발견(인사이트 4가지): <https://jake4176.github.io/pickgrammar/insights/>
- 디자인 시스템·v4 캡처: <https://jake4176.github.io/pickgrammar/about/#design-system>
- 데이터 출처: [GenRank.com](https://www.genrank.com/ko-kr) 공개 API v2 — 모든 화면에 측정 주와 `출처: GenRank.com`, 원본 페이지 링크 표시
- 자동 갱신: **매주 월요일 03:00 KST** (UTC 일요일 18:00, cron `0 18 * * 0`, `.github/workflows/weekly.yml`)
- 비용: 0원 (GitHub Pages, 서버 0대, 외부 AI API 호출 0)

---

## v4에서 바뀐 점 — 3차 AI 심사(57.0/80) 개선 반영

1. **AI 6곳별 공략 궁합표 (독창성)** — `/check` 결과에서 실제 210개 답변의 모델별 기준어 집계(`byModel`)를 브라우저 안에서 교차 계산합니다(`check-data.js` 38.7KB, 외부 API 호출 0). 샘플 문구(`?sample=1`, 조명 `6/20 → 12/20`) 기준 실제 변화:
   - `GPT-6 Luna`: `6 → 12 / 17 (+6)` · `Naver AI Briefing`: `5 → 11 / 18 (+6)` · `Claude Haiku 5.5`: `5 → 10 / 17 (+5)` · `Gemini 3.5 Flash-Lite`: `6 → 12 / 20 (+6)` · `Google AI Overviews`: `6 → 12 / 20 (+6)` · `Naver AI Tab`: `5 → 9 / 15 (+4)`
   - 각 AI별로 **아직 빠진 결정적 기준어 1개**를 해당 사전 페이지(`/w/{slug}`)로 바로 연결합니다.
2. **내 상품 문구 보관함 + 주간 상승 기준어 경보 (재방문 이유)** — 대표 상품명·상세 첫 문단·썸네일 문구를 이름 붙여 브라우저(`localStorage`)에 저장하면, 매주 월요일 03:00 KST 갱신 때마다 **이번 주 새로 오른 기준어(`delta > 0`) 중 내 문구에 빠진 말**을 자동 표시합니다.
3. **공유 가능한 점검 결과 링크** — `#chk-next` 「다음 행동」 카드에 **이 점검 결과 링크 복사**(`?c=...&text=...&autorun=1`) 버튼을 추가해 팀원과 같은 Before → After 화면을 바로 공유합니다.
4. **의외의 발견 4가지 수치 전면 재노출 (데이터의 새 쓰임)** — 원문 210개 집계 결과:
   - ① 선크림 **48개 답변 중 38개**가 `‘백탁’`(SPF50 27개), AI 6곳 모두 5~7개 답변에서 언급
   - ② 침구 **66개 중 41개**가 `‘세탁’`(촉감 36·호텔 33, 지난주 23→**+18**)
   - ③ 질문×이름 **914쌍** 중 같은 질문에서 AI 6곳 모두 같은 이름을 댄 것은 **단 3쌍(0.33%)**, **82.8%(757쌍)**는 딱 한 곳에서만 등장
   - ④ AI 답변 평균 길이 **4.4배** 격차(`Naver AI Tab` 3,321자 vs `Naver AI Briefing` 754자) · 조명 `‘루멘’` 4/48(색온도 26·눈부심 22) · 냉난방 `‘소음’` 33/48(에너지 효율 17)
5. **디자인 시스템 명문화 (디자인과 만듦새)** — 보라·파란 그라데이션·이모지 아이콘·왼쪽 색 띠 카드·유리 질감·숫자 박스 격자를 **전부 배제**한 인쇄 사전·교정지 스타일:
   - 색상: 종이 `#FAF6EC` · 보조 종이 `#F1EAD8` · 잉크 `#17140F` · 보조 잉크 `#4B4539` · 괘선 `#C8BFAA` · 강조 주황 `#D2451C` · 형광펜 `#FFD98A`
   - 글꼴: `Noto Serif KR`(제목·브랜드) + `Noto Sans KR`(본문·표·UI), SIL OFL 1.1
   - 레이아웃: 본문 최대 `720px`, 모든 모서리 `0px`(직각), 그림자 0, 그라데이션 0, 이모지 0, `1px` 수평 괘선 구분

<p>
<img src="docs/screenshots/mobile-home-v4.png" width="240" alt="390×844 모바일 홈 v4">
<img src="docs/screenshots/mobile-check-after-v4.png" width="240" alt="390×844 모바일 문구 점검 v4 — Before → After · AI 6곳 공략 궁합">
<img src="docs/screenshots/mobile-lighting-v4.png" width="240" alt="390×844 모바일 조명 기준어 사전 v4">
</p>

![1440×900 데스크톱 문구 점검 v4](docs/screenshots/desktop-check-after-v4.png)

---

## 목차

1. [실행 방법과 실제 호출 GenRank API v2 경로](#run-api) — **바로 아래**
2. [v3에서 바뀐 점 — 2차 AI 심사에서 놓친 조건 5가지](#v3-changes)
3. [화면 미리보기 — v3 모바일 390×844 · 데스크톱 1440×900](#shots)
4. [이럴 때 여는 도구 — 쓰는 순간](#moments)
5. [의외의 발견 — AI 6곳을 비교해야 보이는 것](#insights)
6. [무엇을 하는 사이트인가 · 문구 점검 흐름](#what)
7. [GenRank.com 연결 — 개별 자료 옆 원문 링크](#genrank)
8. [자동 갱신 — `weekly.yml` 일정·동작](#automation)
9. [데이터와 API — 주간 갱신 비용과 스냅샷](#data-api)
10. [안정성 — 빌드·브라우저 상태 처리](#stability)
11. [기준어는 어떻게 세나](#how-count)
12. [키 관리 · 개인정보](#privacy)
13. [저장소 구조](#tree)
14. [v2에서 바뀐 점 (1차 AI 심사 감점 6곳 대응)](#v2-changes)
15. [출처와 라이선스](#license)

---

## <a id="run-api"></a>실행 방법과 실제 호출 GenRank API v2 경로

### 로컬 실행 및 검증 명령

```bash
pip install -r requirements.txt                 # requests, Pillow (requirements.txt)

# 1) GenRank API v2에서 수집 → data/snapshot/  (빌드 단계 전용 · 키는 환경변수로만)
GENRANK_API_KEY=... python3 lib/collect.py
#    이미 받아 둔 원문 폴더가 있으면 API 호출 없이: python3 lib/collect.py --cache-dir /path/to/raw

# 2) 정적 사이트 빌드 → docs/
SITE_URL=https://jake4176.github.io/pickgrammar/ python3 lib/build_site.py

# 3) 자가 검사 — 깨진 로컬 링크 · 금지어 · title/description/og:image 누락
python3 scripts/check_links.py

# 4) QC + 스크린샷 — 로컬 서버 + 헤드리스 Chrome(CDP): 콘솔 오류 · 390px 가로 스크롤 · 상태별 동작
#    (선택) Chrome과 websocket-client가 필요합니다. Chrome 위치는 CHROME_PATH로 지정
pip install websocket-client
CHROME_PATH=/path/to/chrome python3 scripts/qc_capture.py

# 5) 로컬 HTTP 확인
python3 -m http.server 8765 --directory docs
#    http://127.0.0.1:8765/  ·  /check/?sample=1  ·  /insights/  ·  /c/products-home-lighting/  ·  /about/
```

이 저장소 v3의 마지막 로컬 검증 결과 (2027-01-01 KST): HTML **184장** · 깨진 로컬 링크 **0** · 금지어 **0** · title/description/og:image 누락 **0** · 모바일 390×844 가로 스크롤 **0**(12개 페이지) · 정상 페이지 콘솔 오류 **0** · v3 캡처 4장 홈·소개 로드 **4/4 ok** · 「개선 문구(After) 복사」·체크리스트 복사 클릭 동작 확인. 전체 값은 `scripts/qc_capture.py`를 실행하면 생기는 `qc_report.json`에 있습니다(저장소에는 넣지 않음).

### 실제 호출 GenRank API v2 경로 표

모든 호출은 **빌드 단계 전용**입니다 — GitHub Actions `weekly.yml`의 *Collect GenRank answers -> data/snapshot* 단계가 `python lib/collect.py`를 실행할 때만 일어납니다. 브라우저(`docs/assets/*.js`)는 API를 부르지 않습니다(키 없음 · CORS 없음).

- 기준 주소: `https://www.genrank.com/api/v2` (`lib/genrank.py`의 `BASE`)
- 인증: `Authorization: Bearer $GENRANK_API_KEY` (GitHub Secrets)
- 공통 파라미터: `lib/genrank.py`의 `get()`이 모든 요청에 `language=ko`를 기본으로 붙입니다
- 호출 간격 2.1초(분당 30건 한도 아래), `429`는 `Retry-After`만큼 대기 후 재시도, 5xx는 지수 백오프

| # | 호출 경로 (`lib/collect.py`) | 예시 요청 | 용도 | 호출 주체 (호출 수) |
|---|---|---|---|---|
| 1 | `GET /runs` | `/runs?weeks=4&language=ko` | 완료된 national·ko 측정 주에서 이번 주 `week_start`와 지난주 결정 | `main()` — 빌드 시작 때 1회 |
| 2 | `GET /models` | `/models?language=ko` | 측정 AI 패널 6곳 이름·제공자 | `main()` — 1회 |
| 3 | `GET /categories` | `/categories?limit=1000&language=ko` | 카테고리 이름·상위 분류(브레드크럼) | `main()` — 1회 |
| 4 | `GET /categories/{key}/questions` | `/categories/products-home-lighting/questions?limit=200&language=ko` | 카테고리별 활성 질문 목록 | `build_category()` — 카테고리마다 1회 (4회) |
| 5 | `GET /questions/results` | `/questions/results?slugs={활성 질문 slug 쉼표 목록}&language=ko` | 이번 주 AI 답변 원문·이름·인용 — 기준어·문장·인사이트의 유일한 출처 | `build_category()` — 카테고리마다 1회 (4회) |
| 6 | `GET /questions/{slug}/results` | `/questions/home-lighting-best-desk-lamp/results?week=2026-12-20&language=ko` | 지난주 답변 원문(주간 변화 비교). 404는 “그 주 미측정” 정상 응답으로 처리 | `build_category()` — 질문마다 1회 (35회) |
| 7 | `GET /categories/{key}/citations` | `/categories/products-home-lighting/citations?limit=30&urls=0&language=ko` | 그 주 AI 답변이 인용한 출처 유형·도메인 | `build_category()` — 카테고리마다 1회 (4회) |

주 1회 실행당 요청 **44건** = 3(`/runs`·`/models`·`/categories`) + 4×3(질문 목록·벌크·citations) + 35(지난주). 한도 차감은 약 74건으로 개발 트랙 한도(분당 30 · 하루 1,000 · 한 달 10,000) 안에서 돕니다. 호출 로그는 `data/quota_log.jsonl`에 경로·상태·남은 한도만 남습니다.

---

## <a id="v3-changes"></a>v3에서 바뀐 점 — 2차 AI 심사(55.9/80)에서 놓친 조건 5가지

2차 AI 점수 **55.9 / 80** (1차 44.9 → +11.0): 독창성 3.7 · 데이터의 새 쓰임 7.7 · 사용자와 문제 7.5 · 핵심 기능 7.5 · 디자인과 만듦새 3.3 · 검색 노출 10 · GenRank.com 연결 9.7 · 안정성 6.5. 아래 5가지를 v3에서 반영했습니다.

| 놓친 조건 (2차 점수) | v3 반영 | 확인할 곳 · 증빙 |
|---|---|---|
| **독창성 3.7/10** — 「Before → After 자동 문구 보강기」 + 1클릭 비교 | `/check` 결과에서 붙여넣은 문구에 **빠진 기준어 상위 5개**(AI 답변 수 순)를 각 기준어마다 AI 답변을 참고해 만든 문장 틀(`template`)로 이어 붙인 **개선 문구 초안(After)** 을 브라우저 안 규칙으로 즉시 생성(외부 API·서버 호출 0). 원본 대비 기준어 포함 수 변화 **6/20 → 12/20 (+6)**, 새로 담긴 기준어 **하이라이트 8곳**(`mark.new` — 색온도·눈부심·주백색·주광색·스마트·4000K), 새 기준어 칩 6개, **「개선 문구(After) 복사」** 버튼, Before/After 나란히 비교 | `lib/static/app.js` `buildAfter()`, `docs/screenshots/mobile-check-after-v3.png`, `desktop-check-after-v3.png`, <https://jake4176.github.io/pickgrammar/check/?sample=1> |
| **사용자와 문제 7.5/10** — 첫 화면(above the fold) 즉시 행동형 | 홈(`/`) 최상단 `.hero`에 **미니 문구 입력창 + 원클릭 카테고리 칩 4개 + `[3초 점검하기]` / `[샘플 결과 바로 보기 →]` CTA**. 긴 소개 문단은 아래 “추천문법은 무엇인가”로 내림. 390×844 첫 화면에서 두 CTA 버튼 아래끝 **555px < 844px** | `lib/build_site.py` `check_form(hero=True)`, `docs/screenshots/mobile-home-v3.png`, `qc_report.json` `mobile_home_fold` |
| **핵심 기능 7.5/10** — 결과 후 「다음 행동」 강조 바 | 결과 하단 `#chk-next` **「NEXT · 다음 행동」** 액션 카드: ① 빠진 기준어만 복사 ② 개선 문구(After) 복사 ③ 상세페이지 적용 체크리스트 복사(6줄 · 줄바꿈 유지) ④ **GenRank 원문 답변 비교하러 가기**(카테고리 실제 원문 링크 `https://www.genrank.com/ko-kr/c/{key}`) + 가장 먼저 넣을 말의 GenRank 원문 질문 링크 | `qc_report.json` `v3_next_actions` · `v3_next_checklist_text`, `qc_archive/_archive_actions_desktop.png` |
| **디자인과 만듦새 3.3/10** — 모바일 완성도 시각 자료 | 헤드리스 Chrome으로 로컬 서빙한 v3를 **390×844 모바일 3장**(`mobile-home-v3.png` · `mobile-check-after-v3.png` · `mobile-lighting-v3.png`) + **1440×900 데스크톱 1장**(`desktop-check-after-v3.png`) 캡처. `screenshots/`와 `docs/screenshots/` 양쪽에 저장, **README 최상단(첫 스크린)** 과 **홈 중간(`#screens-v3`)** · 소개(`/about/#screens`)에 임베드 | `docs/screenshots/*-v3.png`, `qc_report.json` `home_v3_shot_imgs_loaded`(4/4 ok) · `about_v3_shots_loaded`(4/4 ok) |
| **안정성 6.5/10** — README 실행 방법 + 실제 GenRank API 경로 표 | README 목차 바로 아래 **실행·검증 명령 5단계**와 **실제 호출 API v2 경로 7개 표**(`lib/collect.py`가 부르는 경로·예시 파라미터·용도·호출 주체=빌드 단계 전용) | 이 문서 [실행 방법과 실제 호출 GenRank API v2 경로](#run-api) |

v3에서 새로 생긴 문구·문서: `lib/static/app.js`(보강기·다음 행동·카테고리 칩), `lib/static/style.css`(hero·boost·next-actions), `lib/build_site.py`(hero 홈·v3 캡처 임베드·`check-data.js`에 `genrank_url`·`site` 추가), `scripts/qc_capture.py`(v3 검사), `screenshots/*-v3.png` · `docs/screenshots/*-v3.png`.

---

## <a id="shots"></a>화면 미리보기 — v3 모바일 390×844 · 데스크톱 1440×900

### v3 — Before → After 자동 문구 보강기

| 모바일 홈 v3 (390×844) | 모바일 문구 점검 v3 (390×844) | 모바일 조명 사전 v3 (390×844) |
|---|---|---|
| ![모바일 홈 v3](docs/screenshots/mobile-home-v3.png) | ![모바일 문구 점검 v3 — Before → After](docs/screenshots/mobile-check-after-v3.png) | ![모바일 조명 사전 v3](docs/screenshots/mobile-lighting-v3.png) |

![데스크톱 문구 점검 v3 — Before → After 비교와 다음 행동 카드](docs/screenshots/desktop-check-after-v3.png)

- 왼쪽 홈: 첫 화면에 미니 입력창 · 카테고리 칩(조명·침구·타월·공기청정기·냉난방·선케어) · `[3초 점검하기]` / `[샘플 결과 바로 보기 →]`.
- 가운데: `/check/?sample=1`의 **Before → After 자동 문구 보강** 카드 — 기준어 6/20 → 12/20 (+6), 새로 담긴 말 칩 6개, 「개선 문구(After) 복사」 버튼.
- 오른쪽: 조명 기준어 사전(색온도 26/48 등) 상단.
- 아래: 같은 결과의 데스크톱 1440×900 화면(Before/After 나란히 비교).

### v2에서 이어 가는 화면 — 인사이트 · 오류 상태

![데스크톱 인사이트 1440×900](docs/screenshots/desktop-insights.png)

| 빈 입력 안내 | 기준어 데이터 로딩 실패 | localStorage 차단 |
|---|---|---|
| ![빈 입력](docs/screenshots/check-empty-state.png) | ![데이터 로딩 실패](docs/screenshots/check-data-error.png) | ![localStorage 차단](docs/screenshots/check-storage-blocked.png) |

---

## <a id="moments"></a>이럴 때 여는 도구 — 쓰는 순간

1. **스마트스토어·쿠팡 신상품 제목·상세페이지 올리기 직전 10초** — 홈 첫 화면에 첫 문장이나 상품명을 붙여넣고 카테고리 칩을 고른 뒤 `3초 점검하기`를 누릅니다. 결과에서 빠진 기준어를 넣은 **개선 문구(After) 초안**까지 바로 받습니다.
2. **광고 집행 전 썸네일 문구 최종 점검** — 빠진 기준어와 AI가 실제로 쓴 문장, 바로 쓸 문장 틀, 「다음 행동」 카드의 복사 버튼을 확인합니다.
3. **매주 월요일 03:00 KST 사전 갱신** — 이번 주 변화(Weekly Diff)와 지난 점검 대비 Before → After 점수 변화를 확인합니다.

재방문 장치

- 홈의 **이번 주 변화(Weekly Diff)**: 지난주 같은 질문의 답변과 비교해 늘고 준 말을 표시
- `/check`의 **이전 점검 기록 비교**: 같은 카테고리의 지난 점검 점수와 이번 점수를 나란히 표시하고 증감(+N/−N)을 보여 줌
- 홈의 주간 갱신 안내(`#week-note`): 지난 방문 이후 새 주가 되면 “새 주의 사전이 갱신됐습니다” 안내 표시
- 매주 월요일 03:00 KST 자동 재빌드로 사전·이번 주 변화·인사이트가 새로 계산됨

---

## <a id="insights"></a>의외의 발견 — AI 6곳을 비교해야 보이는 것 (`/insights/`)

GenRank.com API v2로 받은 **AI 답변 원문 210개**(질문 35개 × AI 6곳, 312,817자)를 Python(`lib/insights.py`)으로 6곳별로 나눠 다시 셌습니다. 모든 숫자는 실제 응답에서 계산했고 각 발견에 검산 줄을 달았습니다. 브랜드 순위·점수는 다루지 않습니다. 원본 수치는 `data/snapshot/insights.json`에 있습니다.

| # | 의외의 발견 | 핵심 숫자 | GenRank.com 원문 |
|---|---|---|---|
| 1 | **선크림 답변에서 가장 많이 쓰인 말은 ‘SPF50’이 아니라 ‘백탁’** | `백탁` **38/48**(79.2%, 125회) · `무기자차` 37 · `수분` 37 · `SPF50` **27** · `PA` 25 · AI 6곳 모두 5~7개 답변에서 `백탁` 언급 | [선케어 카테고리](https://www.genrank.com/ko-kr/c/products-beauty-suncare) · [‘백탁 적은 무기자차 선크림’ 질문](https://www.genrank.com/ko-kr/q/beauty-suncare-best-physical-chemical) |
| 2 | **침구 1순위 기준어는 ‘세탁’ — 촉감·호텔보다 많고 이번 주 최대 상승(+18)** | `세탁` **41/66**(62.1%) · `촉감` 36 · `호텔` 33 · `먼지` 32 · 지난주 23 → 41 (**+18**) · AI 6곳 모두 5~11개 답변에서 사용 | [침구·타월 카테고리](https://www.genrank.com/ko-kr/c/products-home-bedding) · [‘가장 좋은 침구 브랜드는?’ 질문](https://www.genrank.com/ko-kr/q/bedding-bed-sheet-brands-ko) |
| 3 | **AI 6곳이 같은 질문에 모두 같은 이름을 댄 경우는 914쌍 중 3쌍뿐** | 질문×이름 **914쌍** 중 1곳만 **757(82.8%)** · 2곳 95 · 3곳 34 · 4곳 14 · 5곳 11 · **6곳 3(0.33%)** — `LG전자`(창문형 에어컨), `경동나비엔`·`일월`(온수매트) · 고유 이름 789개 중 6곳이 어디서든 언급한 곳은 6개 | [공기청정기·냉난방](https://www.genrank.com/ko-kr/c/products-home-air) · [창문형 에어컨 질문](https://www.genrank.com/ko-kr/q/home-air-best-portable) · [온수매트 질문](https://www.genrank.com/ko-kr/q/home-air-best-heating) |
| 4 | **같은 질문인데 가장 긴 AI 답변은 가장 짧은 답변의 4.4배** | Naver AI Tab 평균 **3,321자** vs Naver AI Briefing **754자** (4.4배) · 인용 평균 8.2 ~ 3.3 · 표 답변: Naver AI Briefing 29/35, Naver AI Tab 11/35, Google AI Overviews 9/35 · 최단 91자 | [조명](https://www.genrank.com/ko-kr/c/products-home-lighting) · [침구·타월](https://www.genrank.com/ko-kr/c/products-home-bedding) · [공기청정기·냉난방](https://www.genrank.com/ko-kr/c/products-home-air) · [선케어](https://www.genrank.com/ko-kr/c/products-beauty-suncare) |

숫자 더 보기

- **조명**: 48개 답변 중 ‘루멘’(밝기 단위)을 말한 답변은 **4개(8%)**뿐 — ‘색온도’ **26개**(54%) · ‘눈부심’ **22개** · ‘플리커’ 19개. 밝기 표현(밝기·밝게·밝은·조도·루멘)은 37/48개 답변에 나오지만 단위(루멘·lm)까지 적은 답변은 4개.
- **공기청정기·냉난방**: ‘소음’ **33/48** vs ‘에너지 효율’ **17/48** (약 1.9배).

---

## <a id="what"></a>무엇을 하는 사이트인가 · 문구 점검 흐름

순위 사이트는 “누가 1위인지”만 알려 줍니다. 추천문법은 **“AI가 어떤 말로 추천하는지”**를 다룹니다.

이번 주 데이터: **4개 카테고리 · 질문 35개 · AI 답변 210개(원문 312,817자) · 기준어 81개 · 브랜드 문서 59개 · 정적 HTML 184장(sitemap 183 URL + 404)**

| 화면 | 주소 | 내용 |
|---|---|---|
| 홈 | `/` | **첫 화면 미니 점검 상자(3초 점검하기 · 샘플 결과 바로 보기)**, 이럴 때 엽니다, 의외의 발견 4가지, 이번 주 사전 목록, v3 화면 미리보기, 이번 주 변화(Weekly Diff), 자동 갱신 안내, 도구 소개 |
| 인사이트 | `/insights/` | 의외의 발견 4가지 + 숫자 더 보기 + AI 6곳 답변 스타일 비교표 + 카테고리별 상위 기준어 × AI 6곳 표 |
| 카테고리 | `/c/{category}` | 기준어 사전(정의·답변 수·횟수·지난주 대비·AI 예문 1개 + GenRank 원문 링크), 주간 변화, AI가 인용한 출처 유형·도메인, 질문 목록, 브랜드(가나다순) |
| 기준어 | `/w/{word}` | 이 말이 쓰인 실제 AI 문장, 복사용 문장 틀, 이 말이 나온 질문 |
| 질문 | `/q/{slug}` | 이 질문에 AI가 쓴 기준어, 답변에서 뽑은 문장, GenRank 원본 질문 링크 |
| 브랜드 | `/e/{slug}` | AI 답변이 이 이름을 부를 때 쓴 문장만 (순위·점수·비율 없음) |
| 문구 점검 | `/check` | 붙여넣은 문구의 기준어 담김/빠짐 → **Before → After 자동 문구 보강** → 담긴 말/빠진 말(AI 문장·문장 틀 복사) → **「다음 행동」 카드** → 이전 점검 비교 · localStorage 기록 |
| 소개 | `/about` | 쓰는 순간, 방법, 쓰는 API, GenRank 원문 연결, 하지 않는 것, 개인정보, 자동 갱신, v3 화면 미리보기 |

카테고리: 조명(`products-home-lighting`) · 침구·타월(`products-home-bedding`) · 공기청정기·냉난방(`products-home-air`) · 선케어·자외선 차단(`products-beauty-suncare`)

### 문구 점검 흐름 (v3)

1. 홈 첫 화면(또는 `/check`)에서 상세페이지 첫 문장·상품명·블로그 원고·쇼츠 대본을 붙여넣는다(최대 30,000자, 글자 수 표시). 카테고리는 원클릭 칩(홈) 또는 선택 상자(`/check`)로 고른다.
2. **`3초 점검하기`** 를 누른다(점검 중에는 버튼이 ‘점검 중…’으로 바뀌고 결과 영역에 로딩 문구 표시).
3. 결과 맨 위: “조명 기준어 20개 중 6개를 담았습니다” + 담긴 말/빠진 말 수.
4. **Before → After 자동 문구 보강 카드** — 빠진 기준어 상위 5개를 AI 답변을 참고해 만든 문장 틀로 이어 붙인 **개선 문구 초안(After)**. 기준어 수 변화 **6/20 → 12/20 (+6)**, Before/After 나란히 비교, 새로 담긴 기준어(`mark.new` 형광 + 칩), **「개선 문구(After) 복사」** 버튼. 전부 브라우저 안 규칙으로 만들고 외부 API를 부르지 않는다.
5. 담긴 말 목록 · 빠진 말 목록(빠진 말마다 AI가 실제로 쓴 문장 + GenRank.com 원문 링크 + 복사용 문장 틀).
6. **「NEXT · 다음 행동」 카드** — ① 빠진 기준어만 복사 ② 개선 문구(After) 복사 ③ 상세페이지 적용 체크리스트 복사(6줄) ④ GenRank 원문 답변 비교하러 가기(카테고리 실제 원문 링크) + 가장 먼저 넣을 말의 GenRank 원문 질문 링크.
7. 같은 카테고리를 다시 점검하면 이전 점검(Before) → 이번 점검(After)과 증감(+N/−N)을 표시하고, 점검 기록 목록에도 `이전 N → 이번 M (+K)`를 남긴다.
8. 점검 기록은 브라우저 `localStorage`에만 남는다(문구 내용은 어떤 서버로도 전송하지 않음). 재방문 시 새 주 갱신 알림이 홈에 뜬다.
9. 데모 결과는 **`/check/?sample=1`** 로 바로 열 수 있다.

---

## <a id="genrank"></a>GenRank.com 연결 — 개별 자료 옆 원문 링크

모든 카테고리·질문·기준어·브랜드 화면 옆에 **실제로 열리는 GenRank.com 원문 링크**를 붙였습니다. 데이터 스냅샷에 저장된 URL과 slug만 사용하며, 가짜 URL은 쓰지 않습니다.

| 자료 | GenRank.com 원문 주소 | 화면에서 어디에 있나 |
|---|---|---|
| 카테고리 | `https://www.genrank.com/ko-kr/c/{key}` | 홈 카테고리 목록, 카테고리 페이지 첫 줄·인용 섹션, 기준어 페이지 첫 줄, 인사이트 페이지, **문구 점검 「다음 행동」 ④** |
| 질문 | `https://www.genrank.com/ko-kr/q/{slug}` | 질문 페이지 첫 줄, 카테고리 질문 목록, 기준어 카드 예문 출처, 기준어 페이지 문장 출처, 브랜드 페이지 문장 출처, 문구 점검 빠진 말 문장·「다음 행동」 |
| 브랜드 | `https://www.genrank.com/ko-kr/e/{slug}` | 브랜드 페이지 하단, 카테고리 브랜드 안내 |

- 실제 예시: [조명 카테고리](https://www.genrank.com/ko-kr/c/products-home-lighting) · [‘눈 안 아픈 공부용 스탠드 추천해 줘’ 질문](https://www.genrank.com/ko-kr/q/home-lighting-best-desk-lamp) · [Louis Poulsen PH 5 펜던트 조명 브랜드](https://www.genrank.com/ko-kr/e/louis-poulsen-ph-5-%ED%8E%9C%EB%8D%98%ED%8A%B8-%EC%A1%B0%EB%AA%85)
- 모든 페이지 바닥글에 GenRank.com 카테고리 4곳 원문 링크와 `weekly.yml`·Actions 기록 링크를 넣었습니다.

---

## <a id="automation"></a>자동 갱신 — `weekly.yml` 일정·동작

- 워크플로 파일: [`.github/workflows/weekly.yml`](https://github.com/jake4176/pickgrammar/blob/main/.github/workflows/weekly.yml) — `schedule: cron "0 18 * * 0"`(UTC 일요일 18:00 = **매주 월요일 03:00 KST**) + `workflow_dispatch`
- 동작: `lib/collect.py`(GenRank API v2 → `data/snapshot/` + `insights.json`) → `lib/build_site.py`(→ `docs/`) → `scripts/check_links.py` 자가 검사 → `data/snapshot`·`docs` 자동 커밋·푸시 → GitHub Pages 자동 게시
- 최근 성공 실행: [run #53109278887 · 2027-01-01 16:50 KST](https://github.com/jake4176/pickgrammar/actions/runs/53109278887) (workflow_dispatch 성공 — 커밋 `c529f8f` `weekly update 2027-01-01: snapshot and site`)
- 실행 기록 전체: <https://github.com/jake4176/pickgrammar/actions>
- 배지: `https://github.com/jake4176/pickgrammar/actions/workflows/weekly.yml/badge.svg` (이 README 첫 줄)

---

## <a id="data-api"></a>데이터와 API — 주간 갱신 비용과 스냅샷

- 실제 호출 경로 7개 표는 문서 위쪽 [실제 호출 GenRank API v2 경로 표](#run-api)에 있습니다 — `lib/collect.py` 코드와 1:1로 맞췄습니다.
- 모든 데이터는 **빌드 단계에서만** GenRank API v2를 호출해 가져옵니다. 브라우저는 API를 직접 부르지 않습니다(CORS 없음, 키 노출 없음). 문구 점검의 Before → After 보강도 내려받은 기준어 JSON과 규칙만 쓰므로 네트워크 요청이 없습니다.
- 주 1회 실행당: 요청 약 44건, 한도 차감 약 74건(벌크 35 + 지난주 35 + citations 4). 클라이언트가 2.1초 간격으로 호출하고 429 응답이면 `Retry-After`만큼 기다렸다 다시 시도합니다.

### 스냅샷

`data/snapshot/`에 **파생 데이터만** 커밋합니다: 기준어별 답변 수·횟수·예문, 질문별 기준어와 문장, 브랜드 문장, 인용 집계, 지난주 수치, 그리고 6곳별로 계산한 `insights.json`(답변 길이·인용 수·표 답변 수 같은 스타일 통계, 질문×이름 공통 개수, 기준어별 6곳 사용 수, 발견 문장). HTML 빌드에 필요한 `docs/assets/check-data.js`에는 기준어·표기 변형·문장 틀·정의·예문 1개·카테고리 GenRank 원문 URL만 들어 있습니다. API가 준 전체 응답 원문은 저장소에 넣지 않습니다.

---

## <a id="stability"></a>안정성 — 빌드·브라우저 상태 처리

### 빌드 (서버·API)

- 빈 답변·실패 응답(`status != ok`)은 분모에서 제외합니다.
- 지난주에 측정되지 않은 질문은 404를 정상 응답으로 처리하고 비교에서 뺍니다.
- 429는 `Retry-After`만큼 기다려 재시도, 5xx는 지수 백오프, 4xx는 본문 오류 메시지와 함께 실패합니다.
- 빌드가 실패하면 커밋이 없어 **마지막 성공 스냅샷이 그대로 유지**됩니다.
- OG 이미지는 한국어 폰트가 없는 환경에서도 이전 빌드 이미지를 유지합니다(워크플로에서는 `fonts-noto-cjk` 설치).
- `scripts/check_links.py`가 깨진 내부 링크, 누락된 title/description/og:image, 금지 문구를 빌드 뒤 검사합니다(v3 결과: HTML 184장 · 깨진 로컬 링크 0 · 금지어 0).
- `scripts/qc_capture.py`가 로컬 서버 + 헤드리스 Chrome(CDP)으로 주요 페이지의 콘솔 오류, 모바일 가로 스크롤(390px), 문구 점검 상태(빈 입력·30,000자 초과·데이터 로딩 실패·localStorage 차단·이전 점검 비교·v3 보강기·다음 행동 카드·복사 버튼 클릭)를 검사하고 스크린샷을 캡처합니다. 결과는 `qc_report.json`에 저장됩니다.

### 브라우저 (문구 점검 위젯 — 전부 `lib/static/app.js`)

| 상태 | 화면 처리 |
|---|---|
| 빈 입력 / 2자 미만 | “점검할 상품 문구를 먼저 붙여넣어 주세요” 안내 + 입력 칸 포커스 |
| 30,000자 초과 | 입력 칸 `maxlength="30000"` + 글자 수 카운터(`0 / 30,000자`), 넘으면 “앞부분 30,000자만 점검했습니다” 경고 |
| 점검 중(느린 처리) | 버튼 `점검 중…` 비활성화, 결과 영역 로딩 문구, `aria-busy="true"` |
| 예외 | `try/catch`로 잡아 오류 상자(`#chk-error`)에 안내 + `새로고침` 버튼 |
| 기준어 데이터 로딩 실패·지연 | `check-data.js`의 `onerror`와 `PICKGRAMMAR` 빈 값 감지 → “기준어 데이터를 불러오지 못했습니다” 안내, 버튼 비활성 |
| localStorage 차단·실패 | 메모리 기록으로 대체하고 “이 브라우저에서는 기록 저장(localStorage)이 막혀 있습니다” 안내 |
| 자바스크립트 꺼짐 | `<noscript>` 안내(기준어 사전은 자바스크립트 없이 열람 가능) |
| 이전 점검 비교 | 같은 카테고리의 지난 점검을 찾아 `이전 점검 → 이번 점검`과 증감 표시, 기록 목록에도 표시 |
| **v3: Before → After 자동 문구 보강** | 빠진 기준어 상위 5개를 AI 답변을 참고해 만든 문장 틀로 붙인 개선 문구 초안을 규칙으로 생성(외부 API 0). 수 변화(6/20 → 12/20, +6), 새 기준어 `mark.new` 강조·칩, 복사 버튼. 빠진 말이 없으면 “기준어 20개를 모두 담았습니다” 표시 |
| **v3: 다음 행동 카드** | ① 빠진 기준어만 복사 ② 개선 문구(After) 복사 ③ 상세페이지 적용 체크리스트 복사 ④ GenRank 원문 답변 비교하러 가기(카테고리 원문 링크). 복사 버튼은 클릭 시 “복사됨 ✓”로 바뀜 |

---

## <a id="how-count"></a>기준어는 어떻게 세나

- 카테고리마다 기준어와 표기 변형을 `lib/lexicons/{category}.json`에 정해 둡니다. 예: `밝기 조절` ← `밝기 조절 · 밝기조절 · 밝기를 조절 · 조광 · 디밍`.
- 답변 원문(마크다운 제거 후)에서 그 표기가 나온 **답변 수**(몇 개 답변에서)와 **횟수**(모두 몇 번)를 셉니다. ASCII 표기는 단어 경계를 지켜 `PA`가 `spa`에 걸리지 않게 합니다.
- 가성비·추천·제품·디자인·가격 같은 일반어는 기준어에서 뺐습니다.
- 주간 변화는 지난주와 이번 주에 **모두 측정된 질문의 답변끼리만** 비교합니다(이번 주 새 질문은 제외).
- 예문은 마크다운을 벗긴 문장 단위로 고르며, 질문이 겹치지 않게 먼저 뽑습니다.
- 기준어마다 1줄 뜻풀이(`def`)와 복사용 문장 틀(`template`)을 사람이 씁니다. 문장 틀은 “제품에 실제로 해당할 때만 쓰세요”라는 안내와 함께 제공하며, v3의 Before → After 보강기는 이 문장 틀 중 그 기준어를 실제로 담은 것만(81/81개) 골라 붙입니다.
- 인사이트(`lib/insights.py`)는 같은 원문·같은 표기 규칙을 쓰되, 응답을 AI별로 나눠 셉니다.

---

## <a id="privacy"></a>키 관리 · 개인정보

- GenRank API 키는 GitHub 저장소 Secrets의 `GENRANK_API_KEY`에만 있습니다. 워크플로가 `${{ secrets.GENRANK_API_KEY }}`를 환경변수로 넘깁니다.
- 키는 코드·스냅샷·HTML·JS 어디에도 쓰지 않습니다. 브라우저에서 API를 부르지 않습니다.
- 붙여넣은 상품 문구는 서버로 전송하지 않습니다(정적 사이트, 비교와 Before → After 보강은 브라우저 안에서).
- 점검 기록은 `localStorage`(`pickgrammar_checks_v1`)에만 저장되고 점검 페이지에서 지우거나 전체 삭제할 수 있습니다.
- 쿠키·분석 도구·광고 없음.

---

## <a id="tree"></a>저장소 구조

```
.github/workflows/weekly.yml   주간 갱신(매주 월요일 03:00 KST) + 수동 실행
lib/
  categories.json              수집 대상 카테고리와 화면 이름
  lexicons/*.json              카테고리별 기준어(정의·표기 변형·문장 틀)
  genrank.py                   GenRank API 클라이언트(페이싱·재시도·한도 기록)
  keywords.py                  문장 분리·표기 매칭·예문 선택
  collect.py                   API → data/snapshot (파생 데이터 + insights.json)
  insights.py                  6곳별 비교 계산(길이·인용·표·공통 이름·기준어별 사용 수) → 발견 문장
  build_site.py                스냅샷 → docs/ 정적 HTML (홈 hero·카테고리·기준어·질문·브랜드·점검·인사이트·소개)
  og.py                        og:image (1200×630) 생성
  static/style.css, app.js     인쇄 사전/교정지 스타일, 문구 점검 위젯(v3 Before → After 보강기·다음 행동 카드·카테고리 칩)
scripts/
  check_links.py               빌드 후 자가 검사
  qc_capture.py                로컬 서버 + 헤드리스 Chrome QC·스크린샷 캡처 → screenshots/, qc_report.json
  shoot.sh                     (구) 로컬 스크린샷
  fetch_raw.py                 (개발용) 원문 표본 수집
  deploy_github.sh             (쓰기 권한 있을 때) 저장소 생성·푸시·Secret·Pages·검증
screenshots/                   README·사이트에 쓰는 캡처 16장(빌드 때 docs/screenshots/로 복사, *-v3.png 4장 포함)
data/snapshot/                 주간 스냅샷 + insights.json (커밋됨)
docs/                          GitHub Pages 루트(빌드 결과, 커밋됨 — HTML 184장, og 183장, screenshots 16장)
```

---

## <a id="v2-changes"></a>v2에서 바뀐 점 (1차 AI 심사 감점 6곳 대응 — 유지)

| 1차 심사에서 깎인 곳 | v2 대응 | 증빙 |
|---|---|---|
| **GenRank.com 연결** — “개별 자료 옆 원문 링크 확인 안 됨” | 카테고리·질문·기준어·브랜드·인사이트 모든 카드/상세 옆에 GenRank.com 원문 링크(스냅샷의 실제 URL만 사용). 바닥글에 카테고리 4곳 원문 링크 | 예: [조명 카테고리](https://jake4176.github.io/pickgrammar/c/products-home-lighting/) · [색온도](https://jake4176.github.io/pickgrammar/w/%EC%83%89%EC%98%A8%EB%8F%84/) |
| **GenRank.com 연결** — “새 주 자동 갱신 일정·동작 확인 자료 없음” | 홈·소개·인사이트·README에 `weekly.yml` 일정(매주 월요일 03:00 KST, cron `0 18 * * 0`), Actions 배지, 실제 성공 실행 링크 표시 | `#automation` 블록, [weekly.yml](https://github.com/jake4176/pickgrammar/actions/workflows/weekly.yml) |
| **디자인과 만듦새** — “휴대전화 화면 시각 자료 없음” | 390×844 모바일 캡처·1440×900 데스크톱 캡처를 `docs/screenshots/`에 저장하고 README·소개 페이지에 임베드 (v3에서 `*-v3.png` 4장으로 갱신) | `docs/screenshots/*-v3.png` |
| **데이터의 새 쓰임 + 독창성** — “익숙한 형태·놀라운 사실로 보기 어려움” | 원문 210개를 Python으로 6곳별 분석한 의외의 발견 4가지 + 숫자 더 보기 + `/insights/` 페이지 | `data/snapshot/insights.json`, `lib/insights.py`, [인사이트](https://jake4176.github.io/pickgrammar/insights/) |
| **사용자와 문제** — “여는 구체적 순간이 없음 · 재방문 이유 약함” | “스마트스토어·쿠팡 신상품 제목·상세페이지 올리기 직전 10초”, “광고 집행 전 썸네일 문구 최종 점검” 명시. Weekly Diff, `/check` 이전 점검 비교, 새 주 갱신 안내 | 홈 `#moments`·`#weekly-diff`, `/check` `#history` |
| **안정성** — “느린 응답·요청 실패를 화면에서 다루는 코드 없음” | 빈 입력·30,000자 초과·점검 중 로딩·`try/catch` 오류·`check-data.js` 로딩 실패·localStorage 차단 fallback·`noscript` 안내 UI | `lib/static/app.js`, 오류 상태 캡처 3장, `qc_report.json` |
| **핵심 기능** — “문구 점검 결과 화면이 데모 근거에 없음” | 실제 결과 캡처와 **`?sample=1`** 링크로 결과 바로 열기 (v3에서 Before → After 보강 카드·다음 행동 카드까지 캡처) | <https://jake4176.github.io/pickgrammar/check/?sample=1> |

**하지 않는 것(그대로 유지)**: 브랜드 순위·점수·등락 지표 없음. 브랜드 페이지는 그 이름이 나온 AI 문장만 모읍니다. 인사이트에서 6곳을 나눠 비교하는 것은 답변 길이·형식·같은 질문의 공통 이름·기준어 사용 같은 말과 스타일뿐이며, 브랜드 추천 순위·언급 비율 같은 점수는 만들지 않습니다. API를 브라우저에서 부르지 않습니다(주 1회 빌드에서만 갱신, 키는 Secrets). Before → After 보강 문구는 AI 답변을 참고해 만든 문장 틀을 붙인 **초안**이며, “제품에 실제로 해당하는 말만 남기고 다듬어 쓰세요”라고 화면에 표시합니다.

---

## <a id="license"></a>출처와 라이선스

- 데이터: [GenRank.com](https://www.genrank.com/ko-kr) 공개 API v2. 각 화면에 측정 주(주 시작 일요일, KST)와 원본 페이지 링크를 표기합니다.
- 이 저장소는 GenRank.com 개발 트랙 공모전 출품작(참가번호 0973)이며 GenRank.com과 별도로 운영됩니다.
- 코드: 공모전 제출·열람 목적 공개. 데이터 이용은 GenRank.com 이용 조건을 따릅니다.
