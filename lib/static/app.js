/* 추천문법 — 문구 점검 위젯 (전부 브라우저 안에서 처리, 서버 전송 없음) */
(function () {
  "use strict";

  var DATA = window.PICKGRAMMAR || { cats: [], week: "" };
  var LS_HIST = "pickgrammar_checks_v1";
  var LS_WEEK = "pickgrammar_last_week";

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
    // mark every match of matched-term regexes inside the pasted copy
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

  function renderResult(box, cat, rawText, res, base, week) {
    var text = norm(rawText);
    var html = "";
    html += '<p class="result-head">' + escHtml(cat.name) + " 기준어 " + res.total + "개 중 <b>" + res.included.length + "개</b>를 담았습니다.</p>";
    html += '<p class="result-sub">담긴 말 ' + res.included.length + "개 · 빠진 말 " + res.missing.length + "개 · " + escHtml(week) + " 주 AI 답변 " + cat.answer_count + "개에서 자주 쓰인 말부터</p>";
    html += '<div class="proof" aria-label="표시한 내 문구">' + highlight(text, res.included.map(function (r) { return r.re; })) + "</div>";

    html += "<h3>담긴 말</h3>";
    if (res.included.length) {
      html += '<ul class="wordlist">';
      res.included.forEach(function (r) {
        var t = r.term;
        html += '<li class="hit"><a class="w" href="' + wordHref(base, t.slug) + '">' + escHtml(t.term) + '</a>' +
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
          html += '<blockquote class="quote">' + escHtml(t.quote.text) +
            "<cite>— '" + escHtml(t.quote.qtext) + "' AI 답변 · " + escHtml(week) + " 주</cite></blockquote>";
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

  /* ---------- history (localStorage) ---------- */
  function loadHistory() {
    try { return JSON.parse(localStorage.getItem(LS_HIST) || "[]"); } catch (e) { return []; }
  }
  function saveHistory(list) {
    try { localStorage.setItem(LS_HIST, JSON.stringify(list.slice(0, 12))); } catch (e) {}
  }
  function fmtWhen(ts) {
    var d = new Date(ts);
    function p(n) { return n < 10 ? "0" + n : "" + n; }
    return (d.getMonth() + 1) + "." + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }
  function renderHistory(el, limit) {
    if (!el) return;
    var list = loadHistory();
    if (!list.length) { el.innerHTML = '<p class="empty">아직 점검 기록이 없습니다. 위에 문구를 붙여넣고 점검해 보세요.</p>'; return; }
    var html = '<ul class="history">';
    list.slice(0, limit || list.length).forEach(function (h, i) {
      html += "<li><span class=\"h-when\">" + escHtml(fmtWhen(h.at)) + "</span>" +
        '<span class="h-cat">' + escHtml(h.catName) + "</span>" +
        '<span class="h-score">' + h.included + " / " + h.total + "</span>" +
        '<span class="h-prev">' + escHtml(h.preview) + "</span>" +
        '<button type="button" data-hist-remove="' + i + '">지우기</button></li>';
    });
    html += "</ul>";
    el.innerHTML = html;
  }

  /* ---------- init ---------- */
  function init() {
    var form = document.getElementById("chk-form");
    var textEl = document.getElementById("chk-text");
    var catEl = document.getElementById("chk-cat");
    var box = document.getElementById("chk-result");
    var base = (form && form.getAttribute("data-base")) || "";
    if (form && textEl && catEl && box) {
      var qs = new URLSearchParams(location.search);
      var pre = qs.get("c");
      if (pre) {
        for (var i = 0; i < catEl.options.length; i++) if (catEl.options[i].value === pre) catEl.value = pre;
      }
      if (qs.get("text")) textEl.value = qs.get("text");

      var run = function () {
        var raw = textEl.value || "";
        if (norm(raw).trim().length < 2) {
          box.hidden = false;
          box.innerHTML = '<p class="empty">점검할 상품 문구를 먼저 붙여넣어 주세요.</p>';
          textEl.focus();
          return;
        }
        var cat = catByKey(catEl.value);
        var res = check(cat, raw);
        renderResult(box, cat, raw, res, base, DATA.week);
        var hist = loadHistory();
        hist.unshift({
          at: Date.now(), cat: cat.key, catName: cat.name,
          included: res.included.length, total: res.total,
          preview: norm(raw).replace(/\s+/g, " ").trim().slice(0, 46)
        });
        saveHistory(hist);
        renderHistory(document.getElementById("chk-history"), document.getElementById("chk-history") && document.getElementById("chk-history").getAttribute("data-limit"));
        try { box.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) {}
      };
      form.addEventListener("submit", function (e) { e.preventDefault(); run(); });
      if (qs.get("text") && qs.get("autorun")) { run(); }
      // keep the chosen category when it was changed before typing
      catEl.addEventListener("change", function () {
        try { localStorage.setItem("pickgrammar_cat", catEl.value); } catch (e) {}
      });
      var savedCat = null;
      try { savedCat = localStorage.getItem("pickgrammar_cat"); } catch (e) {}
      if (savedCat && !pre && catEl.querySelector('option[value="' + savedCat + '"]')) catEl.value = savedCat;
    }

    renderHistory(document.getElementById("chk-history"), document.getElementById("chk-history") && document.getElementById("chk-history").getAttribute("data-limit"));

    // weekly note for returning visitors (home)
    var weekNote = document.getElementById("week-note");
    if (weekNote && DATA.week) {
      var last = null;
      try { last = localStorage.getItem(LS_WEEK); } catch (e) {}
      if (last && last !== DATA.week) {
        weekNote.textContent = weekNote.getAttribute("data-text") || "";
        weekNote.classList.remove("hidden");
      }
      try { localStorage.setItem(LS_WEEK, DATA.week); } catch (e) {}
    }

    // copy buttons (template boxes, missing-word buttons)
    document.addEventListener("click", function (e) {
      var btn = e.target.closest ? e.target.closest("[data-copy]") : null;
      if (btn) {
        var txt = btn.getAttribute("data-copy") || "";
        var done = function () {
          var old = btn.textContent;
          btn.textContent = "복사됨"; btn.classList.add("done");
          setTimeout(function () { btn.textContent = old; btn.classList.remove("done"); }, 1400);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(txt).then(done, function () { fallbackCopy(txt, done); });
        } else { fallbackCopy(txt, done); }
        return;
      }
      var rm = e.target.closest ? e.target.closest("[data-hist-remove]") : null;
      if (rm) {
        var idx = parseInt(rm.getAttribute("data-hist-remove"), 10);
        var list = loadHistory();
        list.splice(idx, 1);
        saveHistory(list);
        renderHistory(document.getElementById("chk-history"), document.getElementById("chk-history") && document.getElementById("chk-history").getAttribute("data-limit"));
      }
    });
  }

  function fallbackCopy(txt, done) {
    var ta = document.createElement("textarea");
    ta.value = txt; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.top = "-1000px";
    document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); done(); } catch (e) {}
    document.body.removeChild(ta);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
