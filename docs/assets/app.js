/* 추천문법 — 문구 점검 위젯 (전부 브라우저 안에서 처리, 서버 전송 없음)
 *
 * 상태 처리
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

  var DATA = window.PICKGRAMMAR || { cats: [], week: "", prevWeek: "" };
  var LS_HIST = "pickgrammar_checks_v1";
  var LS_WEEK = "pickgrammar_last_week";
  var LS_CAT = "pickgrammar_cat";
  var MAX_CHARS = 30000;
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
  function highlight(text, regs) {
    var marks = [];
    regs.forEach(function (re) {
      var m;
      re.lastIndex = 0;
      while ((m = re.exec(text)) !== null) {
        if (m[0].length === 0) { re.lastIndex++; continue; }
        marks.push([m.index, m.index + m[0].length]);
      }
    });
    if (!marks.length) return escHtml(text);
    marks.sort(function (a, b) { return a[0] - b[0] || b[1] - a[1]; });
    var merged = [];
    marks.forEach(function (m) {
      var last = merged[merged.length - 1];
      if (last && m[0] <= last[1]) { last[1] = Math.max(last[1], m[1]); }
      else merged.push([m[0], m[1]]);
    });
    var out = "", pos = 0;
    merged.forEach(function (m) {
      out += escHtml(text.slice(pos, m[0]));
      out += "<mark>" + escHtml(text.slice(m[0], m[1])) + "</mark>";
      pos = m[1];
    });
    out += escHtml(text.slice(pos));
    return out;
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

  function renderResult(box, cat, rawText, res, base, week, prev, truncated) {
    var text = norm(rawText);
    var html = "";
    if (truncated) {
      html += '<p class="warn">입력이 ' + MAX_CHARS.toLocaleString() + '자를 넘어 앞부분 ' + MAX_CHARS.toLocaleString() + "자만 점검했습니다.</p>";
    }
    html += '<p class="result-head">' + escHtml(cat.name) + " 기준어 " + res.total + "개 중 <b>" + res.included.length + "개</b>를 담았습니다.</p>";
    html += '<p class="result-sub">담긴 말 ' + res.included.length + "개 · 빠진 말 " + res.missing.length + "개 · " + escHtml(week) + " 주 AI 답변 " + cat.answer_count + "개에서 자주 쓰인 말부터</p>";

    if (prev) {
      var d = res.included.length - prev.included;
      var dTxt = d > 0 ? "+" + d : (d < 0 ? "−" + Math.abs(d) : "±0");
      html += '<p class="diff"><span class="diff-label">Before → After</span> 이전 점검(' + escHtml(fmtWhen(prev.at)) + ", " + escHtml(prev.catName) + ") <b>" +
        prev.included + " / " + prev.total + "</b> → 이번 점검 <b>" + res.included.length + " / " + res.total + "</b> " +
        '<span class="' + (d > 0 ? "up" : (d < 0 ? "down" : "same")) + '">' + dTxt + "</span></p>";
    } else {
      html += '<p class="diff first">첫 점검입니다. 같은 카테고리로 한 번 더 점검하면 이전 점수(Before)와 이번 점수(After)를 비교해 달라진 점수를 보여 드립니다.</p>';
    }

    html += '<div class="proof" aria-label="표시한 내 문구">' + highlight(text, res.included.map(function (r) { return r.re; })) + "</div>";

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
            '<button type="button" class="copy-btn" data-copy="' + escHtml(t.template) + '">복사</button></div>';
        }
        html += "</div>";
      });
    } else {
      html += '<p class="empty">빠진 기준어가 없습니다. 이 문구는 이번 주 사전의 말을 모두 담고 있습니다.</p>';
    }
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
        renderResult(box, cat, raw, res, base, DATA.week, prevSame, truncated);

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
              if (btn) { btn.disabled = false; btn.textContent = "기준어 점검"; }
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
      });
      var savedCat = null;
      try { savedCat = STORAGE_OK ? localStorage.getItem(LS_CAT) : null; } catch (e) {}
      if (savedCat && !pre && catEl.querySelector('option[value="' + savedCat + '"]')) {
        catEl.value = savedCat;
      }
      updateCount();
    }

    var histEl0 = document.getElementById("chk-history");
    renderHistory(histEl0, histEl0 && histEl0.getAttribute("data-limit"));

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

    // click handlers: copy, history remove, history clear, reload
    document.addEventListener("click", function (e) {
      var t = e.target;
      if (!t || !t.closest) return;
      var btnCopy = t.closest("[data-copy]");
      if (btnCopy) {
        var txt = btnCopy.getAttribute("data-copy") || "";
        var done = function () {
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
