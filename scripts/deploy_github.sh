#!/usr/bin/env bash
# 추천문법 GitHub 배포 스크립트 (GitHub 쓰기 권한이 있을 때 실행)
#
#   1) GH 쓰기 확인 → 2) 저장소 생성/푸시 → 3) Actions Secret(GENRANK_API_KEY)
#   → 4) GitHub Pages(main /docs) → 5) Pages 빌드 대기 → 6) 라이브 URL 검증
#
# 사용:  bash scripts/deploy_github.sh            (라이브 확인 + 워크플로 1회 시험 실행)
#        TRIGGER=0 bash scripts/deploy_github.sh  (워크플로 시험 실행 생략)
#
# 키는 셸 환경변수 $GENRANK_API_KEY(금고 any)에서 stdin으로만 넘긴다. 화면·파일에 남기지 않는다.
set -euo pipefail

OWNER="${OWNER:-jake4176}"
REPO="${REPO:-pickgrammar}"
BRANCH="main"
SITE_URL="${SITE_URL:-https://${OWNER}.github.io/${REPO}/}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

step() { printf '\n== %s\n' "$1"; }

step "1/6 GitHub 인증·쓰기 권한 확인"
gh auth status >/dev/null
LOGIN="$(gh api user --jq .login)"
echo "token login: $LOGIN"
if [ "$LOGIN" != "$OWNER" ]; then
  echo "경고: 토큰 계정($LOGIN)이 대상 계정($OWNER)과 다릅니다. 계속하려면 OWNER=$LOGIN 로 실행하세요." >&2
  exit 1
fi
if ! gh api -X GET "repos/${OWNER}/${REPO}" >/dev/null 2>&1; then
  # 저장소가 아직 없으면 만들 수 있는지 먼저 확인한다 (없으면 403 Resource not accessible by integration)
  if ! gh api -X POST user/repos -f name="$REPO" -F private=false \
      -f description="추천문법 — AI 답변에 자주 나온 추천 기준어 사전과 상품 문구 점검 (데이터: GenRank.com)" >/dev/null 2>&1; then
    echo "GitHub 쓰기가 아직 막혀 있습니다(저장소 생성 403). Pickle의 GitHub 연결에서 Code 쓰기 권한을 켠 뒤 다시 실행하세요." >&2
    exit 1
  fi
  echo "저장소 생성: ${OWNER}/${REPO} (공개)"
else
  echo "저장소가 이미 있습니다: ${OWNER}/${REPO}"
fi

step "2/6 로컬 커밋·푸시"
if [ ! -d .git ]; then git init -q -b "$BRANCH"; fi
git config user.name >/dev/null 2>&1 || git config user.name "jake4176"
git config user.email >/dev/null 2>&1 || git config user.email "${OWNER}@users.noreply.github.com"
if [ -n "$(git status --porcelain)" ]; then
  git add -A
  git commit -q -m "추천문법: 정적 사이트·주간 스냅샷·주간 갱신 워크플로" || true
fi
git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/${OWNER}/${REPO}.git"
git remote set-url origin "https://github.com/${OWNER}/${REPO}.git"
git push -u origin "$BRANCH"

step "3/6 Actions Secret: GENRANK_API_KEY"
if [ -z "${GENRANK_API_KEY:-}" ]; then
  echo "GENRANK_API_KEY 환경변수가 비어 있습니다. 셸에서 \$GENRANK_API_KEY로 읽히는지 확인하세요." >&2
  exit 1
fi
printf '%s' "$GENRANK_API_KEY" | gh secret set GENRANK_API_KEY -R "${OWNER}/${REPO}"
gh secret list -R "${OWNER}/${REPO}"

step "4/6 GitHub Pages 활성화 (branch ${BRANCH}, folder /docs)"
if gh api "repos/${OWNER}/${REPO}/pages" >/dev/null 2>&1; then
  gh api -X PUT "repos/${OWNER}/${REPO}/pages" -f "source[branch]=${BRANCH}" -f "source[path]=/docs" >/dev/null
else
  gh api -X POST "repos/${OWNER}/${REPO}/pages" -f "source[branch]=${BRANCH}" -f "source[path]=/docs" >/dev/null
fi
echo "Pages source: $(gh api "repos/${OWNER}/${REPO}/pages" --jq '.source.branch + " " + .source.path')"

step "5/6 Pages 빌드 대기"
ok=0
for i in $(seq 1 40); do
  st="$(gh api "repos/${OWNER}/${REPO}/pages" --jq '.status' 2>/dev/null || echo building)"
  echo "  pages status: $st"
  if [ "$st" = "built" ]; then ok=1; break; fi
  sleep 15
done
[ "$ok" = "1" ] || echo "Pages 빌드가 아직 끝나지 않았습니다 — 몇 분 뒤 URL을 다시 확인하세요."

step "6/6 라이브 URL 확인: ${SITE_URL}"
code="000"
for i in $(seq 1 20); do
  code="$(curl -s -o /tmp/pg_home.html -w '%{http_code}' "$SITE_URL" || true)"
  echo "  GET / -> $code"
  [ "$code" = "200" ] && break
  sleep 15
done
if [ "$code" = "200" ]; then
  grep -q "출처: GenRank.com" /tmp/pg_home.html && echo "  홈: 출처 표기 확인"
  for path in "c/products-home-lighting/" "w/%EC%83%89%EC%98%A8%EB%8F%84/" "check/" "about/"; do
    printf '  GET %s -> %s\n' "$path" "$(curl -s -o /dev/null -w '%{http_code}' "${SITE_URL}${path}")"
  done
else
  echo "  라이브 URL이 아직 200이 아닙니다. GitHub Actions/Pages 화면에서 상태를 확인하세요." >&2
fi

if [ "${TRIGGER:-1}" = "1" ]; then
  step "주간 워크플로 시험 실행 (weekly-update)"
  gh workflow run weekly.yml -R "${OWNER}/${REPO}" || echo "워크플로 실행 요청 실패 — Actions 탭에서 'weekly-update'를 수동 실행하세요."
  sleep 20
  gh run list -R "${OWNER}/${REPO}" --limit 3 || true
fi

echo
echo "완료: ${SITE_URL}"
echo "저장소: https://github.com/${OWNER}/${REPO}"
