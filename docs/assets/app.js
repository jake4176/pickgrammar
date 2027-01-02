/* 추천문법 — 문구 점검 위젯 (전부 브라우저 안에서 처리, 서버 전송 없음)
 *
 * v3 추가
 *  - Before → After 자동 문구 보강기: 빠진 기준어 상위 5개를 AI 답변을 참고해 만든 문장 틀(template)로 붙여
 *    개선 문구 초안(After)을 규칙으로 즉시 생성(외부 API·서버 호출 0), 기준어 수 변화와
 *    새로 담긴 기준어 강조, 「개선 문구(After) 복사」 버튼
 *  - 「다음 행동」 액션 카드: 빠진 기준어만 복사 · 개선 문구 복사 · 체크리스트 복사 · GenRank 원문 링크
 *  - 홈 첫 화면 미니 점검 상자: 원클릭 카테고리 칩 + 3초 점검하기 / 샘플 결과 바로 보기
 *
 * 상태 처리 (v2 유지)
 *  - 빈 입력 / 2자 미만      → 안내 문구 + 입력 칸 포커스
 *  - 30,000자 초과           → 앞부분 30,000자만 점검하고 결과에 알림
 *  - 점검 중                 → 버튼 '점검 중…', 결과 영역 로딩 문구, aria-busy
 *  - 예외                    → try/catch로 잡아 #chk-error에 안내
 *  - 기준어 데이터 로드 실패  → check-data.js onerror / PICKGRAMMAR 빈 값 감지 안내
 *  - localStorage 차단·실패   → 메모리 기록으로 대체 + 화면 안내
 *  - 이전 점검 비교          → 같은 카테고리의 지난 점검(Before) → 이번 점검(After)
 */
(function () {
  "use strict";

  var DATA = window.PICKGRAMMAR || { cats: [], week: "", prevWeek: "", site: "" };
  var LS_HIST = "pickgrammar_checks_v1";
  var LS_DRAFTS = "pickgrammar_drafts_v1";
  var LS_WEEK = "pickgrammar_last_week";
  var LS_CAT = "pickgrammar_cat";
  var MAX_CHARS = 30000;
  var MAX_BOOST = 5;
  var MAX_DRAFTS = 8;
  var GENRANK = "https://www.genrank.com/ko-kr";
  var SAMPLES = {
    "1": {
      c: "products-home-lighting",
      text: "침실 무드등 추천 — 3000K 전구색으로 은은하게, 플리커프리 설계로 눈이 편한 무드등입니다. 리모컨으로 밝기를 바꿀 수 있어요."
    }
  };

  /* ---------- storage (localStorage가 막혀도 이번 방문 동안은 기록 유지) ---------- */
  var STORAGE_OK = (function () {
    try {
      var k = "__pickgrammar_test__";
      localStorage.setItem(k, "1");
      localStorage.removeItem(k);
      return true;
    } catch (e) { return false; }
  })();
  var memHistory = [];
  var memDrafts = [];

  function loadDrafts() {
    if (!STORAGE_OK) return memDrafts.slice();
    try {
      var raw = localStorage.getItem(LS_DRAFTS);
      var parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch (e) { return memDrafts.slice(); }
  }
  function saveDrafts(list) {
    memDrafts = list.slice(0, MAX_DRAFTS);
    if (!STORAGE_OK) return;
    try { localStorage.setItem(LS_DRAFTS, JSON.stringify(memDrafts)); } catch (e) {}
  }

  /* ---------- v4: AI 6곳별 공략 궁합표 (실제 byModel 통계 기반) ---------- */
  function buildAiCompat(cat, res, after, base, week) {
    var models = cat.models || [];
    if (!models.length) return "";
    var beforeSet = {};
    res.included.forEach(function (r) { beforeSet[r.term.slug] = true; });
    var afterSet = {};
    (after ? after.res.included : res.included).forEach(function (r) { afterSet[r.term.slug] = true; });

    var rows = models.map(function (m) {
      var name = m.name;
      var favored = 0, beforeHits = 0, afterHits = 0;
      var topGap = null;
      (cat.terms || []).forEach(function (t) {
        var bm = (t.byModel && t.byModel[name]) || 0;
        if (bm > 0) {
          favored++;
          if (beforeSet[t.slug]) beforeHits++;
          if (afterSet[t.slug]) afterHits++;
          else if (!topGap || bm > topGap.bm || (bm === topGap.bm && t.answers > topGap.term.answers)) {
            topGap = { term: t, bm: bm };
          }
        }
      });
      return {
        name: name,
        provider: m.provider || "",
        answers: m.answers || 0,
        avgChars: m.avgChars || 0,
        favored: favored,
        beforeHits: beforeHits,
        afterHits: afterHits,
        gain: afterHits - beforeHits,
        topGap: topGap
      };
    });

    var ranked = rows.slice().sort(function (a, b) {
      return b.gain - a.gain || b.afterHits - a.afterHits;
    });
    var gainers = ranked.filter(function (r) { return r.gain > 0; });
    var summary = "";
    if (gainers.length >= 2) {
      summary = "개선 문구(After)로 바꾸면 특히 <b>" + escHtml(gainers[0].name) + " (+" + gainers[0].gain + "개)</b> · <b>" +
        escHtml(gainers[1].name) + " (+" + gainers[1].gain + "개)</b>의 실제 답변 기준어와 가장 크게 맞아떨어집니다.";
    } else if (gainers.length === 1) {
      summary = "개선 문구(After)로 바꾸면 특히 <b>" + escHtml(gainers[0].name) + " (+" + gainers[0].gain + "개)</b>과의 표현 궁합이 오릅니다.";
    } else {
      summary = "AI 6곳이 실제 답변에서 쓴 기준어를 현재 문구가 얼마나 담고 있는지 한눈에 비교합니다.";
    }

    var listHtml = rows.map(function (r) {
      var denom = Math.max(1, r.favored);
      var bPct = Math.round((r.beforeHits / denom) * 100);
      var gPct = Math.max(0, Math.round((r.afterHits / denom) * 100) - bPct);
      var gapHtml = r.topGap
        ? '이 AI가 ' + r.topGap.bm + '회 언급했는데 아직 빠진 말: <a href="' + wordHref(base, r.topGap.term.slug) + '">' + escHtml(r.topGap.term.term) + '</a>'
        : '이 AI가 실제 답변에서 언급한 기준어를 모두 담았습니다.';
      var gainSpan = r.gain > 0 ? '<span class="up">+' + r.gain + '</span>' : "";
      var nums = after
        ? 'Before <b>' + r.beforeHits + '</b> → After <b>' + r.afterHits + '</b> / ' + r.favored + gainSpan
        : '<b>' + r.beforeHits + '</b> / ' + r.favored;
      return (
        '<li class="compat-row">' +
          '<div class="compat-top">' +
            '<span class="compat-name">' + escHtml(r.name) + '</span>' +
            '<span class="compat-prov">' + escHtml(r.provider) + (r.avgChars ? " · 평균 " + r.avgChars.toLocaleString() + "자" : "") + '</span>' +
            '<span class="compat-nums">' + nums + '</span>' +
          '</div>' +
          '<div class="compat-bar" aria-hidden="true">' +
            '<span class="compat-seg before" style="width:' + bPct + '%"></span>' +
            (gPct > 0 ? '<span class="compat-seg gain" style="width:' + gPct + '%"></span>' : "") +
          '</div>' +
          '<p class="compat-gap">' + gapHtml + '</p>' +
        '</li>'
      );
    }).join("");

    return (
      '<div class="ai-compat" id="chk-compat">' +
        '<p class="compat-kicker">AI 6곳별 공략 궁합 · ' + escHtml(week) + ' 주 실제 답변 기준</p>' +
        '<p class="compat-title">같은 문구라도 AI 6곳마다 반응하는 기준어가 다릅니다</p>' +
        '<p class="compat-summary">' + summary + '</p>' +
        '<div class="compat-legend">' +
          '<span><i class="lg-swatch before"></i>내 문구(Before)</span>' +
          (after ? '<span><i class="lg-swatch gain"></i>개선 문구(After) 추가분</span>' : "") +
        '</div>' +
        '<ul class="compat-list">' + listHtml + '</ul>' +
        '<p class="compat-foot">출처: GenRank.com 공개 API v2 원문 집계(byModel). 점수·순위가 아니라 각 AI가 실제 답변에서 언급한 기준어 포함 개수입니다. 외부 API 호출 0.</p>' +
      '</div>'
    );
  }

  /* ---------- v4: 내 상품 문구 보관함 (로컬 저장 · 주간 상승 기준어 경보) ---------- */
  function renderDrafts(el, week) {
    if (!el) return;
    var list = loadDrafts();
    var html =
      '<div class="draft-save">' +
        '<label class="hidden" for="draft-label">보관할 문구 이름</label>' +
        '<input type="text" id="draft-label" maxlength="40" placeholder="문구 이름 (예: 침실 무드등 대표 상세)">' +
        '<button type="button" class="btn" id="draft-save-btn">현재 입력 문구 보관</button>' +
      '</div>';
    if (!list.length) {
      html += '<p class="empty">아직 보관한 상품 문구가 없습니다. 위 입력창에 문구를 적고 이름을 붙여 저장하면, 매주 사전이 갱신될 때 새로 오른 기준어 누락 여부를 바로 확인해 드립니다.</p>';
      el.innerHTML = html;
      return;
    }
    html += '<ul class="draft-list">';
    list.forEach(function (d, idx) {
      var cat = catByKey(d.cat);
      var res = check(cat, d.text);
      var missingRisers = res.missing.filter(function (r) { return (r.term.delta || 0) > 0; })
        .sort(function (a, b) { return (b.term.delta || 0) - (a.term.delta || 0); });
      var alertHtml = missingRisers.length
        ? '<p class="draft-alert">이번 주 상승 기준어 중 빠진 말: <b>' +
          missingRisers.slice(0, 3).map(function (r) { return escHtml(r.term.term) + " (+" + r.term.delta + ")"; }).join(", ") + '</b></p>'
        : '<p class="draft-alert ok">이번 주(' + escHtml(week || DATA.week) + ') 새로 오른 기준어를 모두 담았습니다.</p>';
      var preview = norm(d.text).replace(/\s+/g, " ").trim().slice(0, 62);
      html +=
        '<li>' +
          '<span class="draft-name">' + escHtml(d.label) + '</span>' +
          '<span class="draft-meta">' + escHtml(cat.name) + ' · 기준어 ' + res.included.length + ' / ' + res.total + ' · ' + escHtml(fmtWhen(d.at)) + ' 저장</span>' +
          '<div class="draft-btns">' +
            '<button type="button" class="primary" data-draft-load="' + idx + '">불러와 재점검</button>' +
            '<button type="button" data-draft-del="' + idx + '">삭제</button>' +
          '</div>' +
          '<p class="draft-prev">' + escHtml(preview) + '</p>' +
          alertHtml +
        '</li>';
    });
    html += '</ul>';
    el.innerHTML = html;
  }

  function buildShareUrl(cat, rawText, site) {
    var baseUrl = (site || (location.origin + location.pathname)).replace(/\/?$/, "/");
    if (site && baseUrl.indexOf("/check/") === -1) baseUrl += "check/";
    var clipped = norm(rawText).trim();
    if (!clipped || clipped.length > 500) return baseUrl + "?c=" + encodeURIComponent(cat.key);
    return baseUrl + "?c=" + encodeURIComponent(cat.key) + "&text=" + encodeURIComponent(clipped) + "&autorun=1";
  }

  function loadHistory() {
    if (!STORAGE_OK) return memHistory.slice();
    try {
      var raw = localStorage.getItem(LS_HIST);
      var parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch (e) { return memHistory.slice(); }
  }
  function saveHistory(list) {
    memHistory = list.slice(0, 12);
    if (!STORAGE_OK) return;
    try { localStorage.setItem(LS_HIST, JSON.stringify(memHistory)); } catch (e) {
      STORAGE_OK = false;
      var note = document.getElementById("storage-note");
      if (note) {
        note.textContent = "이 브라우저에서는 저장(localStorage)에 실패했습니다. 이번 방문 동안만 기록을 보여 드립니다.";
        note.hidden = false;
      }
    }
  }

  /* ---------- helpers ---------- */
  function norm(s) {
    s = s == null ? "" : String(s);
    try { return s.normalize("NFKC"); } catch (e) { return s; }
  }
  function escHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function escAttr(s) {
    return escHtml(s).replace(/\r\n|\r|\n/g, "&#10;");
  }
  function escRe(s) {
    return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }
  function formRe(form) {
    var f = form.trim();
    var body = f.split(/\s+/).map(escRe).join("\\s*");
    if (/^[A-Za-z0-9+\-.]+$/.test(f)) {
      body = "(?<![A-Za-z0-9])" + body + "(?![A-Za-z0-9])";
    }
    return body;
  }
  function termRe(term) {
    var forms = (term.forms || [term.term]).slice().sort(function (a, b) { return b.length - a.length; });
    return new RegExp(forms.map(formRe).join("|"), "gi");
  }
  function countMatches(text, re) {
    var m = text.match(re);
    return m ? m.length : 0;
  }
  /* 문자 위치별 강조 구간(겹치면 합침). beforeSet이 있으면 거기 없는 기준어는 '새 기준어' 표시 */
  function collectMarks(text, list, beforeSet) {
    var marks = [];
    list.forEach(function (r) {
      var re = r.re;
      re.lastIndex = 0;
      var m;
      while ((m = re.exec(text)) !== null) {
        if (m[0].length === 0) { re.lastIndex++; continue; }
        var isNew = !!(beforeSet && !beforeSet[r.term.slug]);
        marks.push({ s: m.index, e: m.index + m[0].length, nw: isNew });
      }
    });
    marks.sort(function (a, b) { return a.s - b.s || b.e - a.e; });
    var merged = [];
    marks.forEach(function (m) {
      var last = merged[merged.length - 1];
      if (last && m.s <= last.e) {
        last.e = Math.max(last.e, m.e);
        last.nw = last.nw || m.nw;
      } else merged.push({ s: m.s, e: m.e, nw: m.nw });
    });
    return merged;
  }
  function renderMarked(text, marks) {
    if (!marks.length) return escHtml(text);
    var out = "", pos = 0;
    marks.forEach(function (m) {
      out += escHtml(text.slice(pos, m.s));
      out += '<mark' + (m.nw ? ' class="new"' : "") + ">" + escHtml(text.slice(m.s, m.e)) + "</mark>";
      pos = m.e;
    });
    out += escHtml(text.slice(pos));
    return out;
  }
  function highlight(text, regs) {
    var list = regs.map(function (re, i) { return { re: re, term: { slug: "__" + i } }; });
    return renderMarked(text, collectMarks(text, list, null));
  }
  function catByKey(key) {
    for (var i = 0; i < DATA.cats.length; i++) if (DATA.cats[i].key === key) return DATA.cats[i];
    return DATA.cats[0];
  }
  function wordHref(base, slug) { return base + "w/" + encodeURIComponent(slug) + "/"; }
  function fmtWhen(ts) {
    var d = new Date(ts);
    function p(n) { return n < 10 ? "0" + n : "" + n; }
    return (d.getMonth() + 1) + "." + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }
  function fmtDelta(d) {
    if (d == null) return "";
    if (d > 0) return '<span class="h-delta up">+' + d + "</span>";
    if (d < 0) return '<span class="h-delta down">−' + Math.abs(d) + "</span>";
    return '<span class="h-delta same">±0</span>';
  }
  function byAnswers(a, b) {
    return ((b.term && b.term.answers) || 0) - ((a.term && a.term.answers) || 0);
  }

  /* ---------- error / loading UI ---------- */
  function showError(msg) {
    var el = document.getElementById("chk-error");
    if (!el) return;
    el.innerHTML = escHtml(msg) + ' <button type="button" class="btn-ghost" data-reload>새로고침</button>';
    el.hidden = false;
  }
  function hideError() {
    var el = document.getElementById("chk-error");
    if (el) { el.hidden = true; el.innerHTML = ""; }
  }

  /* ---------- check ---------- */
  function check(cat, rawText) {
    var text = norm(rawText);
    var results = cat.terms.map(function (t) {
      var re = termRe(t);
      re.lastIndex = 0;
      var n = countMatches(text, re);
      return { term: t, hits: n, re: re };
    });
    var included = results.filter(function (r) { return r.hits > 0; });
    var missing = results.filter(function (r) { return r.hits === 0; });
    return { included: included, missing: missing, total: cat.terms.length };
  }

  /* ---------- v3: Before → After 자동 문구 보강기 (규칙 기반 · 서버/API 호출 없음) ----------
   * 빠진 기준어를 AI 답변 수가 많은 순으로 최대 5개 고르고, 각 기준어의 문장 틀(template)을
   * 원문 뒤에 붙인 개선 문구 초안(After)을 만든 뒤 같은 규칙으로 다시 센다. */
  function topMissing(res) {
    return res.missing.slice().sort(byAnswers).slice(0, MAX_BOOST);
  }
  function buildAfter(cat, text, res) {
    if (!res.missing.length) {
      return { text: text, res: res, picks: [], added: [], delta: 0 };
    }
    var picks = [];
    var missing = res.missing.slice().sort(byAnswers);
    for (var i = 0; i < missing.length && picks.length < MAX_BOOST; i++) {
      var r = missing[i];
      var tpl = (r.term.template || "").trim();
      if (!tpl) continue;
      var re = r.re;
      re.lastIndex = 0;
      if (!re.test(tpl)) continue;   /* 문장 틀이 그 기준어를 실제로 담고 있을 때만 */
      picks.push(r);
    }
    if (!picks.length) return null;
    var sentences = picks.map(function (r) { return r.term.template.trim(); });
    var afterText = text.replace(/\s+$/, "") + "\n" + sentences.join(" ");
    var afterRes = check(cat, afterText);
    var beforeSet = {};
    res.included.forEach(function (r) { beforeSet[r.term.slug] = true; });
    var added = afterRes.included.filter(function (r) { return !beforeSet[r.term.slug]; });
    return {
      text: afterText,
      res: afterRes,
      picks: picks,
      added: added,
      delta: afterRes.included.length - res.included.length
    };
  }

  /* ---------- v3: 상세페이지 적용 체크리스트 (복사용 텍스트) ---------- */
  function buildChecklist(cat, res, after, week, site) {
    var inc = res.included.slice(0, 8).map(function (r) { return r.term.term; }).join(", ") || "(없음)";
    var missCount = Math.min(res.missing.length, MAX_BOOST);
    var mis = res.missing.slice().sort(byAnswers).slice(0, MAX_BOOST).map(function (r) { return r.term.term; }).join(", ") || "(없음)";
    var afterLine = "3. 개선 문구(After) 초안을 상세페이지 첫 문단에 반영";
    if (after && after.delta > 0) {
      afterLine += " — 기준어 " + res.included.length + "/" + res.total + " → " + after.res.included.length + "/" + after.res.total + " (+" + after.delta + ")";
    }
    return [
      "[추천문법] " + cat.name + " 상세페이지 적용 체크리스트 (" + week + " 주 · 출처: GenRank.com)",
      "1. 지금 담긴 기준어(" + res.included.length + "개) 유지: " + inc,
      "2. 우선 넣을 빠진 기준어(" + missCount + "개): " + mis,
      afterLine,
      "4. 내 상품에 실제로 해당하는 말만 남기고 과장·허위 표현은 삭제",
      "5. 상품명·썸네일·상세 첫 문단에 같은 기준어를 한 번씩 반복",
      "6. 다시 점검: " + (site || "") + "check/?c=" + cat.key
    ].join("\n");
  }

  function deltaText(d) {
    if (d > 0) return "+" + d;
    if (d < 0) return "−" + Math.abs(d);
    return "±0";
  }

  function renderResult(box, cat, rawText, res, base, week, prev, truncated, site) {
    var text = norm(rawText);
    var after = buildAfter(cat, text, res);
    var html = "";
    if (truncated) {
      html += '<p class="warn">입력이 ' + MAX_CHARS.toLocaleString() + '자를 넘어 앞부분 ' + MAX_CHARS.toLocaleString() + "자만 점검했습니다.</p>";
    }
    html += '<p class="result-head">' + escHtml(cat.name) + " 기준어 " + res.total + "개 중 <b>" + res.included.length + "개</b>를 담았습니다.</p>";
    html += '<p class="result-sub">담긴 말 ' + res.included.length + "개 · 빠진 말 " + res.missing.length + "개 · " + escHtml(week) + " 주 AI 답변 " + cat.answer_count + "개에서 자주 쓰인 말부터</p>";

    if (prev) {
      var d = res.included.length - prev.included;
      html += '<p class="diff"><span class="diff-label">이전 점검 → 이번 점검</span> 이전 점검(' + escHtml(fmtWhen(prev.at)) + ", " + escHtml(prev.catName) + ") <b>" +
        prev.included + " / " + prev.total + "</b> → 이번 점검 <b>" + res.included.length + " / " + res.total + "</b> " +
        '<span class="' + (d > 0 ? "up" : (d < 0 ? "down" : "same")) + '">' + deltaText(d) + "</span></p>";
    } else {
      html += '<p class="diff first">첫 점검입니다. 같은 카테고리로 한 번 더 점검하면 이전 점수(Before)와 이번 점수(After)를 비교해 달라진 점수를 보여 드립니다.</p>';
    }

    /* ---- v3: Before → After 자동 문구 보강기 (1클릭 비교) ---- */
    var afterText = text;
    if (after) {
      afterText = after.text;
      var beforeSet = {};
      res.included.forEach(function (r) { beforeSet[r.term.slug] = true; });
      var beforeMarks = collectMarks(text, res.included, null);
      var afterMarks = collectMarks(after.text, after.res.included, beforeSet);
      var addedChips = after.added.map(function (r) {
        return '<a class="chip-new" href="' + wordHref(base, r.term.slug) + '">' + escHtml(r.term.term) + "</a>";
      }).join("");
      var deltaCls = after.delta > 0 ? "up" : (after.delta < 0 ? "down" : "same");
      html +=
        '<div class="boost" id="chk-boost">' +
          '<p class="boost-kicker">Before → After 자동 문구 보강</p>' +
          '<p class="boost-title">빠진 기준어 ' + after.picks.length + '개를 넣은 개선 문구 초안</p>' +
          '<p class="boost-score"><span class="bs">기준어 <b>' + res.included.length + " / " + res.total + '</b> → <b class="after-n">' + after.res.included.length + " / " + after.res.total + '</b> <span class="boost-delta ' + deltaCls + '">' + deltaText(after.delta) + '</span></span>' +
          '<span class="boost-how">브라우저 안 규칙 · 외부 API 호출 0</span></p>' +
          '<div class="compare">' +
            '<div class="cmp-col"><p class="cmp-label">Before — 내가 쓴 문구</p><div class="proof">' + renderMarked(text, beforeMarks) + "</div></div>" +
            '<div class="cmp-col"><p class="cmp-label">After — 개선 문구 초안 <span class="cmp-key"><mark class="new">새 기준어</mark></span></p><div class="proof after">' + renderMarked(after.text, afterMarks) + "</div></div>" +
          "</div>" +
          (addedChips ? '<p class="boost-added"><span class="lbl">새로 담긴 말</span> ' + addedChips + "</p>" : "") +
          '<div class="boost-actions">' +
            '<button type="button" class="btn copy-after" data-copy="' + escAttr(after.text) + '"><span class="btn-label" data-idle="개선 문구(After) 복사">개선 문구(After) 복사</span></button>' +
            '<span class="boost-note">AI 답변을 참고해 만든 문장 틀을 규칙으로 이어 붙인 초안입니다. 내 상품에 실제로 해당하는 말만 남기고 다듬어 쓰세요.</span>' +
          "</div>" +
        "</div>";
    } else {
      html +=
        '<div class="boost all-done" id="chk-boost">' +
          '<p class="boost-kicker">Before → After 자동 문구 보강</p>' +
          '<p class="boost-full">기준어 ' + res.total + "개를 모두 담았습니다. 더 넣을 빠진 기준어가 없습니다.</p>" +
        "</div>";
    }

    html += buildAiCompat(cat, res, after, base, week);

    html += "<h3>담긴 말</h3>";
    if (res.included.length) {
      html += '<ul class="wordlist">';
      res.included.forEach(function (r) {
        var t = r.term;
        html += '<li class="hit"><a class="w" href="' + wordHref(base, t.slug) + '">' + escHtml(t.term) + "</a>" +
          '<span class="st">문구에서 ' + r.hits + "번 · AI 답변 " + cat.answer_count + "개 중 " + t.answers + "개에서 사용</span></li>";
      });
      html += "</ul>";
    } else {
      html += '<p class="empty">아직 담긴 기준어가 없습니다. 아래 빠진 말 중 하나를 첫 문장에 넣어 보세요.</p>';
    }

    html += "<h3>빠진 말 — AI가 쓴 문장과 문장 틀</h3>";
    if (res.missing.length) {
      res.missing.forEach(function (r) {
        var t = r.term;
        html += '<div class="miss-item">';
        html += '<h4><a href="' + wordHref(base, t.slug) + '">' + escHtml(t.term) + "</a></h4>";
        if (t.def) html += '<p class="def">' + escHtml(t.def) + "</p>";
        if (t.quote) {
          var qlink = t.quote.qslug
            ? ' · <a href="' + GENRANK + "/q/" + encodeURIComponent(t.quote.qslug) + '" target="_blank" rel="noopener">GenRank.com 원문 →</a>'
            : "";
          html += '<blockquote class="quote">' + escHtml(t.quote.text) +
            "<cite>— '" + escHtml(t.quote.qtext) + "' AI 답변 · " + escHtml(week) + " 주" + qlink + "</cite></blockquote>";
        }
        if (t.template) {
          html += '<div class="tpl"><p><span class="tpl-label">문장 틀</span>' + escHtml(t.template) + "</p>" +
            '<button type="button" class="copy-btn" data-copy="' + escAttr(t.template) + '">복사</button></div>';
        }
        html += "</div>";
      });
    } else {
      html += '<p class="empty">빠진 기준어가 없습니다. 이 문구는 이번 주 사전의 말을 모두 담고 있습니다.</p>';
    }

    /* ---- v3: 「다음 행동」 액션 카드 ---- */
    var missingTop = topMissing(res);
    var missingList = missingTop.map(function (r) { return r.term.term; }).join(", ");
    var afterSummary = after
      ? "기준어 " + res.included.length + "/" + res.total + " → " + after.res.included.length + "/" + after.res.total + " (" + deltaText(after.delta) + ")"
      : "기준어 " + res.included.length + "/" + res.total + " (모두 담김)";
    var checklist = buildChecklist(cat, res, after, week, site);
    var shareUrl = buildShareUrl(cat, rawText, site);
    var gr = cat.genrank_url || GENRANK;
    var q0 = missingTop.length && missingTop[0].term.quote && missingTop[0].term.quote.qslug ? missingTop[0] : null;
    html +=
      '<div class="next-actions" id="chk-next">' +
        '<p class="na-kicker">NEXT · 다음 행동</p>' +
        '<p class="na-title">점검 결과를 상세페이지에 바로 적용하세요</p>' +
        '<div class="na-grid">' +
          '<button type="button" class="na-btn" data-copy="' + escAttr(missingList) + '"><span class="na-num">1</span><span class="na-body"><b>빠진 기준어만 복사</b><small class="na-sub">' + escHtml(missingList || "빠진 기준어 없음") + "</small></span></button>" +
          '<button type="button" class="na-btn" data-copy="' + escAttr(afterText) + '"><span class="na-num">2</span><span class="na-body"><b>개선 문구(After) 복사</b><small class="na-sub">' + escHtml(afterSummary) + "</small></span></button>" +
          '<button type="button" class="na-btn" data-copy="' + escAttr(checklist) + '"><span class="na-num">3</span><span class="na-body"><b>상세페이지 적용 체크리스트 복사</b><small class="na-sub">6줄 체크리스트 · ' + escHtml(week) + " 주 기준</small></span></button>" +
          '<button type="button" class="na-btn" data-copy="' + escAttr(shareUrl) + '"><span class="na-num">4</span><span class="na-body"><b>이 점검 결과 링크 복사</b><small class="na-sub">팀원에게 같은 Before → After 화면 공유</small></span></button>' +
          '<a class="na-btn na-link" href="' + escAttr(gr) + '" target="_blank" rel="noopener"><span class="na-num">5</span><span class="na-body"><b>GenRank 원문 답변 비교하러 가기</b><small class="na-sub">GenRank.com ' + escHtml(cat.name) + " 원문 카테고리 →</small></span></a>" +
        "</div>" +
        (q0 ? '<p class="na-qlink">가장 먼저 넣을 말 <a href="' + GENRANK + "/q/" + encodeURIComponent(q0.term.quote.qslug) + '" target="_blank" rel="noopener">‘' + escHtml(q0.term.term) + "’ AI 답변 원문 질문 →</a></p>" : "") +
        '<p class="na-foot">①~④는 이 브라우저에서 바로 복사됩니다. 붙여넣은 문구는 서버로 전송되지 않습니다.</p>' +
      "</div>";

    box.innerHTML = html;
    box.hidden = false;
  }

  /* ---------- history ---------- */
  function renderHistory(el, limit) {
    if (!el) return;
    var list = loadHistory();
    if (!list.length) {
      el.innerHTML = '<p class="empty">아직 점검 기록이 없습니다. 위에 문구를 붙여넣고 점검해 보세요.</p>';
      return;
    }
    var html = '<ul class="history">';
    list.slice(0, limit || list.length).forEach(function (h, i) {
      var delta = h.delta;
      var prevTxt = "";
      if (delta != null && h.prevIncluded != null) {
        prevTxt = '<span class="h-before">이전 ' + h.prevIncluded + " → 이번 " + h.included + " " + fmtDelta(delta) + "</span>";
      }
      html += '<li><span class="h-when">' + escHtml(fmtWhen(h.at)) + "</span>" +
        '<span class="h-cat">' + escHtml(h.catName) + "</span>" +
        '<span class="h-score">' + h.included + " / " + h.total + "</span>" +
        prevTxt +
        '<span class="h-prev">' + escHtml(h.preview) + "</span>" +
        '<button type="button" data-hist-remove="' + i + '">지우기</button></li>';
    });
    html += "</ul>";
    if (list.length > 1) {
      html += '<p class="history-foot"><button type="button" class="btn-ghost" data-hist-clear>기록 전체 지우기</button></p>';
    }
    el.innerHTML = html;
  }

  /* ---------- init ---------- */
  function init() {
    var form = document.getElementById("chk-form");
    var textEl = document.getElementById("chk-text");
    var catEl = document.getElementById("chk-cat");
    var box = document.getElementById("chk-result");
    var btn = document.getElementById("chk-submit");
    var countEl = document.getElementById("chk-count");
    var base = (form && form.getAttribute("data-base")) || "";
    var maxChars = (form && parseInt(form.getAttribute("data-max"), 10)) || MAX_CHARS;
    var site = DATA.site || "";

    var storageNote = document.getElementById("storage-note");
    if (!STORAGE_OK && storageNote) {
      storageNote.textContent = "이 브라우저에서는 기록 저장(localStorage)이 막혀 있습니다. 점검 결과는 그대로 보이지만, 기록은 이번 화면에서만 유지되고 다음 방문 때 사라집니다(서버로는 보내지 않습니다).";
      storageNote.hidden = false;
    }

    function updateCount() {
      if (!countEl || !textEl) return;
      var n = norm(textEl.value || "").length;
      countEl.textContent = n.toLocaleString() + " / " + maxChars.toLocaleString() + "자";
      countEl.classList.toggle("over", n > maxChars);
    }

    function syncChips() {
      var chips = document.querySelectorAll("[data-cat-choice]");
      for (var i = 0; i < chips.length; i++) {
        var on = catEl && chips[i].getAttribute("data-cat-choice") === catEl.value;
        chips[i].setAttribute("aria-pressed", on ? "true" : "false");
      }
    }

    if (form && textEl && catEl && box) {
      var dataReady = !window.__pgDataError && DATA && DATA.cats && DATA.cats.length > 0;

      var qs = new URLSearchParams(location.search);
      var pre = qs.get("c");
      var sampleKey = qs.get("sample");
      if (sampleKey != null) {
        var smp = SAMPLES[sampleKey] || SAMPLES["1"];
        pre = smp.c;
        textEl.value = smp.text;
      }
      if (pre) {
        for (var i = 0; i < catEl.options.length; i++) if (catEl.options[i].value === pre) catEl.value = pre;
      }
      if (qs.get("text") && sampleKey == null) textEl.value = qs.get("text");
      updateCount();
      syncChips();
      textEl.addEventListener("input", updateCount);

      if (!dataReady) {
        if (btn) { btn.disabled = true; btn.textContent = "기준어 데이터 없음"; }
        showError("기준어 데이터를 불러오지 못했습니다. 인터넷 연결을 확인한 뒤 새로고침해 주세요. (assets/check-data.js)");
      }

      var doCheck = function () {
        var raw = textEl.value || "";
        var trimmed = norm(raw).trim();
        if (trimmed.length < 2) {
          hideError();
          box.hidden = false;
          box.innerHTML = '<p class="empty">점검할 상품 문구를 먼저 붙여넣어 주세요. 예: ‘침실 무드등 추천 — 3000K 전구색으로 은은하게…’</p>';
          try { textEl.focus(); } catch (e) {}
          return;
        }
        var truncated = false;
        if (raw.length > maxChars) { raw = raw.slice(0, maxChars); truncated = true; }
        var cat = catByKey(catEl.value);
        var prevList = loadHistory();
        var prevSame = null;
        for (var j = 0; j < prevList.length; j++) {
          if (prevList[j].cat === cat.key) { prevSame = prevList[j]; break; }
        }
        var res = check(cat, raw);
        renderResult(box, cat, raw, res, base, DATA.week, prevSame, truncated, site);

        var delta = prevSame ? (res.included.length - prevSame.included) : null;
        var hist = loadHistory();
        hist.unshift({
          at: Date.now(), cat: cat.key, catName: cat.name,
          included: res.included.length, total: res.total,
          preview: norm(raw).replace(/\s+/g, " ").trim().slice(0, 46),
          prevIncluded: prevSame ? prevSame.included : null,
          prevAt: prevSame ? prevSame.at : null,
          delta: delta
        });
        saveHistory(hist);
        var histEl = document.getElementById("chk-history");
        renderHistory(histEl, histEl && histEl.getAttribute("data-limit"));
        try { box.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) {}
      };

      var run = function () {
        hideError();
        try {
          if (!dataReady) {
            showError("기준어 데이터를 불러오지 못했습니다. 인터넷 연결을 확인한 뒤 새로고침해 주세요. (assets/check-data.js)");
            return;
          }
          var raw = textEl.value || "";
          if (norm(raw).trim().length < 2) { doCheck(); return; }
          if (btn) { btn.disabled = true; btn.textContent = "점검 중…"; }
          box.hidden = false;
          box.setAttribute("aria-busy", "true");
          box.innerHTML = '<p class="loading" role="status">기준어 데이터와 비교하는 중…</p>';
          setTimeout(function () {
            try {
              doCheck();
            } catch (err) {
              showError("점검 중 오류가 발생했습니다: " + (err && err.message ? err.message : err) + " — 새로고침 후 다시 시도해 주세요. 붙여넣은 문구는 서버로 전송되지 않았습니다.");
            } finally {
              if (btn) { btn.disabled = false; btn.textContent = btn.getAttribute("data-idle") || "기준어 점검"; }
              box.setAttribute("aria-busy", "false");
            }
          }, 120);
        } catch (err) {
          showError("점검을 시작하지 못했습니다: " + (err && err.message ? err.message : err) + " — 새로고침 후 다시 시도해 주세요.");
        }
      };

      form.addEventListener("submit", function (e) { e.preventDefault(); run(); });
      if (sampleKey != null) { run(); }
      else if (qs.get("text") && qs.get("autorun")) { run(); }

      catEl.addEventListener("change", function () {
        try { localStorage.setItem(LS_CAT, catEl.value); } catch (e) {}
        syncChips();
      });
      var savedCat = null;
      try { savedCat = STORAGE_OK ? localStorage.getItem(LS_CAT) : null; } catch (e) {}
      if (savedCat && !pre && catEl.querySelector('option[value="' + savedCat + '"]')) {
        catEl.value = savedCat;
      }
      syncChips();
      updateCount();
    }

    var histEl0 = document.getElementById("chk-history");
    renderHistory(histEl0, histEl0 && histEl0.getAttribute("data-limit"));
    var draftsEl0 = document.getElementById("chk-drafts");
    renderDrafts(draftsEl0, DATA.week);

    // weekly note for returning visitors (home)
    var weekNote = document.getElementById("week-note");
    if (weekNote && DATA.week) {
      var last = null;
      try { last = STORAGE_OK ? localStorage.getItem(LS_WEEK) : null; } catch (e) {}
      if (last && last !== DATA.week) {
        weekNote.textContent = weekNote.getAttribute("data-text") || ("새 주(" + DATA.week + " 주) 사전이 갱신됐습니다.");
        weekNote.classList.remove("hidden");
      }
      try { if (STORAGE_OK) localStorage.setItem(LS_WEEK, DATA.week); } catch (e) {}
    }

    // click handlers: copy, category chips, history remove, history clear, reload
    document.addEventListener("click", function (e) {
      var t = e.target;
      if (!t || !t.closest) return;
      var chip = t.closest("[data-cat-choice]");
      if (chip) {
        var catEl2 = document.getElementById("chk-cat");
        var textEl2 = document.getElementById("chk-text");
        if (catEl2) {
          catEl2.value = chip.getAttribute("data-cat-choice");
          try { localStorage.setItem(LS_CAT, catEl2.value); } catch (err) {}
        }
        var chips = document.querySelectorAll("[data-cat-choice]");
        for (var ci = 0; ci < chips.length; ci++) {
          chips[ci].setAttribute("aria-pressed", chips[ci] === chip ? "true" : "false");
        }
        try { if (textEl2) textEl2.focus(); } catch (err) {}
        return;
      }
      var btnCopy = t.closest("[data-copy]");
      if (btnCopy) {
        var txt = btnCopy.getAttribute("data-copy") || "";
        var done = function () {
          var lbl = btnCopy.querySelector ? btnCopy.querySelector(".btn-label") : null;
          if (lbl) {
            var idle = lbl.getAttribute("data-idle") || lbl.textContent;
            lbl.textContent = "복사됨 ✓";
            btnCopy.classList.add("done");
            setTimeout(function () { lbl.textContent = idle; btnCopy.classList.remove("done"); }, 1500);
            return;
          }
          var sub = btnCopy.querySelector ? btnCopy.querySelector(".na-sub") : null;
          if (sub) {
            var idle2 = sub.getAttribute("data-idle") || sub.textContent;
            sub.setAttribute("data-idle", idle2);
            sub.textContent = "✓ 복사됨";
            btnCopy.classList.add("done");
            setTimeout(function () { sub.textContent = idle2; btnCopy.classList.remove("done"); }, 1500);
            return;
          }
          var old = btnCopy.textContent;
          btnCopy.textContent = "복사됨"; btnCopy.classList.add("done");
          setTimeout(function () { btnCopy.textContent = old; btnCopy.classList.remove("done"); }, 1400);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(txt).then(done, function () { fallbackCopy(txt, done); });
        } else { fallbackCopy(txt, done); }
        return;
      }
      var rm = t.closest("[data-hist-remove]");
      if (rm) {
        var idx = parseInt(rm.getAttribute("data-hist-remove"), 10);
        var list = loadHistory();
        list.splice(idx, 1);
        saveHistory(list);
        var he = document.getElementById("chk-history");
        renderHistory(he, he && he.getAttribute("data-limit"));
        return;
      }
      var clear = t.closest("[data-hist-clear]");
      if (clear) {
        saveHistory([]);
        var he2 = document.getElementById("chk-history");
        renderHistory(he2, he2 && he2.getAttribute("data-limit"));
        return;
      }
      var rl = t.closest("[data-reload]");
      if (rl) { try { location.reload(); } catch (e) {} }
      var saveDraftBtn = t.closest("#draft-save-btn");
      if (saveDraftBtn) {
        var textElD = document.getElementById("chk-text");
        var catElD = document.getElementById("chk-cat");
        var labelElD = document.getElementById("draft-label");
        var draftText = textElD ? norm(textElD.value || "").trim() : "";
        if (draftText.length < 2) {
          showError("보관할 상품 문구를 위 입력창에 먼저 입력해 주세요.");
          try { if (textElD) textElD.focus(); } catch (err) {}
          return;
        }
        hideError();
        var catD = catByKey(catElD ? catElD.value : "");
        var dLabel = (labelElD && labelElD.value.trim()) || (catD.name + " 문구");
        var dList = loadDrafts();
        dList.unshift({ label: dLabel, cat: catD.key, text: draftText.slice(0, MAX_CHARS), at: Date.now() });
        saveDrafts(dList);
        renderDrafts(document.getElementById("chk-drafts"), DATA.week);
        return;
      }
      var loadDraftBtn = t.closest("[data-draft-load]");
      if (loadDraftBtn) {
        var di = parseInt(loadDraftBtn.getAttribute("data-draft-load"), 10);
        var dListL = loadDrafts();
        var item = dListL[di];
        if (item) {
          var textElL = document.getElementById("chk-text");
          var catElL = document.getElementById("chk-cat");
          var formL = document.getElementById("chk-form");
          if (catElL) { catElL.value = item.cat; try { localStorage.setItem(LS_CAT, item.cat); } catch (err) {} }
          if (textElL) textElL.value = item.text;
          syncChips();
          updateCount();
          if (formL && formL.dispatchEvent) formL.dispatchEvent(new Event("submit", { cancelable: true }));
        }
        return;
      }
      var delDraftBtn = t.closest("[data-draft-del]");
      if (delDraftBtn) {
        var dj = parseInt(delDraftBtn.getAttribute("data-draft-del"), 10);
        var dListR = loadDrafts();
        dListR.splice(dj, 1);
        saveDrafts(dListR);
        renderDrafts(document.getElementById("chk-drafts"), DATA.week);
        return;
      }
    });
  }

  function fallbackCopy(txt, done) {
    try {
      var ta = document.createElement("textarea");
      ta.value = txt; ta.setAttribute("readonly", "");
      ta.style.position = "fixed"; ta.style.top = "-1000px";
      document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); done(); } catch (e) {}
      document.body.removeChild(ta);
    } catch (e) {}
  }

  function safeInit() {
    try { init(); } catch (err) {
      try { showError("화면을 초기화하지 못했습니다: " + (err && err.message ? err.message : err) + " — 새로고침 후 다시 시도해 주세요."); } catch (e) {}
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", safeInit);
  else safeInit();
})();
