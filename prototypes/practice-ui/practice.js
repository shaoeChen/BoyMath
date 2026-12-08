(() => {
  const DATA = window.PROTOTYPE_DATA;
  const params = new URLSearchParams(location.search);
  const variant = ["a", "b", "c"].includes(params.get("variant")) ? params.get("variant") : "a";

  const state = {
    activeTopicId: DATA.topics[0].id,
    query: "",
    sort: "recent",
    selected: null,
    count: 5,
    generating: false,
    stage: "pick",
    generated: null,
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  const reduced = () =>
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const escapeHtml = (value) =>
    String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");

  const escapeAttr = (value) =>
    String(value).replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");

  const localDateKey = (iso) => {
    const d = new Date(iso);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
      d.getDate(),
    ).padStart(2, "0")}`;
  };

  const todayKey = () => localDateKey(new Date());

  const fmtTime = (iso) => {
    const d = new Date(iso);
    return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  };

  const fmtDate = (iso) => {
    const d = new Date(iso);
    return `${d.getMonth() + 1}/${d.getDate()}`;
  };

  for (const topic of DATA.topics) {
    for (const pattern of topic.patterns) {
      pattern.topicId = topic.id;
      pattern.topicName = topic.name;
    }
  }

  const allPatterns = () => DATA.topics.flatMap((topic) => topic.patterns);

  const statsOf = (pattern) => {
    const times = [...(pattern.setTimes || [])].sort();
    const today = times.filter((iso) => localDateKey(iso) === todayKey()).length;
    const last = times.length ? times[times.length - 1] : null;
    const lastLabel = last
      ? localDateKey(last) === todayKey()
        ? `今天 ${fmtTime(last)}`
        : `${fmtDate(last)} ${fmtTime(last)}`
      : "未曾";
    return { sets: times.length, today, last, lastLabel };
  };

  const sortedList = (list) => {
    const withStats = list.map((pattern) => ({ pattern, stats: statsOf(pattern) }));
    if (state.sort === "name") {
      withStats.sort((a, b) => a.pattern.name.localeCompare(b.pattern.name, "zh-Hant"));
    } else if (state.sort === "oldest") {
      withStats.sort((a, b) => {
        const at = a.stats.last ? Date.parse(a.stats.last) : 0;
        const bt = b.stats.last ? Date.parse(b.stats.last) : 0;
        return at - bt || a.pattern.name.localeCompare(b.pattern.name, "zh-Hant");
      });
    } else {
      withStats.sort((a, b) => {
        const at = a.stats.last ? Date.parse(a.stats.last) : 0;
        const bt = b.stats.last ? Date.parse(b.stats.last) : 0;
        return bt - at || a.pattern.name.localeCompare(b.pattern.name, "zh-Hant");
      });
    }
    return withStats;
  };

  const visiblePatterns = () => {
    const query = state.query.trim().toLowerCase();
    let list = allPatterns();
    if (query) {
      list = list.filter(
        (pattern) =>
          pattern.name.toLowerCase().includes(query) ||
          pattern.topicName.toLowerCase().includes(query),
      );
    } else {
      list = list.filter((pattern) => pattern.topicId === state.activeTopicId);
    }
    return sortedList(list);
  };

  const checkSvg = `
    <svg class="row-check" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true">
      <path d="m4 10.5 4 4 8-9" stroke-linecap="round" stroke-linejoin="round" />
    </svg>`;

  function renderTopics() {
    const box = $("#topicTabs");
    box.replaceChildren();
    for (const topic of DATA.topics) {
      const today = topic.patterns.reduce((sum, pattern) => sum + statsOf(pattern).today, 0);
      const button = document.createElement("button");
      button.type = "button";
      button.className = "topic";
      button.setAttribute("aria-pressed", String(topic.id === state.activeTopicId));
      button.innerHTML = `
        <span>${escapeHtml(topic.name)}</span>
        <span class="n">${topic.patterns.length}</span>
        ${today ? `<span class="n n-today">今天 ${today}</span>` : ""}
      `;
      button.addEventListener("click", () => {
        state.activeTopicId = topic.id;
        state.query = "";
        $("#searchInput").value = "";
        renderAll();
      });
      box.appendChild(button);
    }
  }

  function renderRecent() {
    const wrap = $("#recentWrap");
    wrap.replaceChildren();
    const recent = allPatterns()
      .filter((pattern) => statsOf(pattern).sets > 0)
      .sort((a, b) => Date.parse(statsOf(b).last) - Date.parse(statsOf(a).last))
      .slice(0, 3);

    if (!recent.length) {
      wrap.hidden = true;
      return;
    }

    wrap.hidden = false;
    const label = document.createElement("span");
    label.className = "recent-label";
    label.textContent = "最近出題";
    wrap.appendChild(label);

    for (const pattern of recent) {
      const stats = statsOf(pattern);
      const button = document.createElement("button");
      button.type = "button";
      button.className = "recent-chip";
      button.innerHTML = `
        <span class="recent-name">${escapeHtml(pattern.name)}</span>
        <span class="recent-time">${escapeHtml(stats.lastLabel)}</span>
      `;
      button.addEventListener("click", () => {
        state.selected = pattern;
        state.activeTopicId = pattern.topicId;
        state.query = "";
        $("#searchInput").value = "";
        renderAll();
        showToast(`已選「${pattern.name}」`);
      });
      wrap.appendChild(button);
    }
  }

  function renderList() {
    const list = visiblePatterns();
    const query = state.query.trim();
    const topic = DATA.topics.find((item) => item.id === state.activeTopicId);

    $("#listTitle").textContent = query ? `搜尋「${query}」` : topic.name;
    $("#listCount").textContent = `${list.length} 個題型`;

    const box = $("#patternList");
    box.replaceChildren();

    if (!list.length) {
      const empty = document.createElement("div");
      empty.className = "empty-msg";
      empty.innerHTML = query
        ? `<strong>找不到「${escapeHtml(query)}」</strong><br>換個關鍵字，或看全部主題。<br><button type="button">清除搜尋</button>`
        : "這個主題還沒有可以練習的題型。";
      empty.querySelector("button")?.addEventListener("click", () => {
        state.query = "";
        $("#searchInput").value = "";
        renderAll();
      });
      box.appendChild(empty);
      return;
    }

    for (const { pattern, stats } of list) {
      const selected = state.selected?.id === pattern.id;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "row";
      button.dataset.patternId = String(pattern.id);
      button.setAttribute("aria-pressed", String(selected));
      button.innerHTML = `
        <span class="row-top">
          <span class="row-name">${escapeHtml(pattern.name)}</span>
          ${selected ? checkSvg : ""}
        </span>
        <span class="row-meta">
          ${query ? `<span class="row-topic">${escapeHtml(pattern.topicName)}</span>` : ""}
          <span>${pattern.problemCount} 題</span>
          <span>${stats.sets ? `出題 ${stats.sets} 次` : "未曾出題"}</span>
          ${stats.sets ? `<span>上次 ${escapeHtml(stats.lastLabel)}</span>` : ""}
          ${stats.today ? `<span class="row-today">今天 ${stats.today} 次</span>` : ""}
        </span>
      `;
      button.addEventListener("click", () => {
        state.selected = pattern;
        if (!query) state.activeTopicId = pattern.topicId;
        renderAll();
      });
      box.appendChild(button);
    }
  }

  function updateActionBar() {
    const pattern = state.selected;
    const button = $("#generateBtn");
    $("#selectedTopic").textContent = pattern
      ? `${pattern.topicName} · ${statsOf(pattern).sets ? `出題 ${statsOf(pattern).sets} 次` : "未曾出題"}`
      : "尚未選題型";
    $("#selectedName").textContent = pattern ? pattern.name : "先選一個題型";
    $("#countSelect").value = String(state.count);
    button.disabled = !pattern || state.generating;
    button.setAttribute("aria-busy", String(state.generating));
    button.innerHTML = state.generating
      ? '<span class="spinner" aria-hidden="true"></span>出題中…'
      : `出 ${state.count} 題`;
  }

  function renderGuide(guide) {
    if (!guide) {
      return `<div class="guide"><p class="guide-recognize">這個題型還沒有題型卡；正式版重新生成後會補上。</p></div>`;
    }
    return `
      <div class="guide">
        <div class="guide-head">
          <h3 class="guide-title">這個題型怎麼想</h3>
          <span class="guide-kicker">題型卡</span>
        </div>
        <p class="guide-recognize">${escapeHtml(guide.recognize)}</p>
        <div class="moves">
          ${guide.moves.map((move) => `<span class="move">${escapeHtml(move)}</span>`).join("")}
        </div>
        <p class="guide-tool">工具：${escapeHtml(guide.tool)}</p>
        <details>
          <summary>易錯與驗算</summary>
          <div class="guide-detail">
            <strong>容易錯的地方</strong>
            <ul>${guide.pitfalls.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
            <strong>怎麼驗算</strong>
            <p>${escapeHtml(guide.check)}</p>
          </div>
        </details>
      </div>
    `;
  }

  function renderSteps(steps) {
    return steps
      .map(
        (step) => `
        <div class="step">
          <div class="step-top">
            <span class="step-no">${step.no}</span>
            <span class="step-say">${escapeHtml(step.say)}</span>
          </div>
          ${step.why ? `<div class="step-why">為什麼：${escapeHtml(step.why)}</div>` : ""}
          ${
            step.math
              ? `<div class="step-math math" data-math="${escapeAttr(step.math)}"></div>`
              : ""
          }
        </div>`,
      )
      .join("");
  }

  function renderMathNodes(root) {
    for (const node of $$(".math[data-math]", root)) {
      const source = node.getAttribute("data-math") || "";
      if (window.katex) {
        try {
          window.katex.render(source, node, { throwOnError: false, displayMode: false });
          continue;
        } catch {
          /* fall through to text */
        }
      }
      node.textContent = source;
    }
  }

  function itemHtml(item, index, isSheet) {
    const actions = `
      <button class="btn btn-ghost btn-sm" type="button" data-action="answer">看答案</button>
      <button class="btn btn-ghost btn-sm" type="button" data-action="steps">看解題過程</button>
      <button class="btn btn-ghost btn-sm" type="button" data-action="speak">全部念</button>
    `;

    if (isSheet) {
      return `
        <div class="sheet-question" data-q="${index}">
          <span class="sheet-num">${item.no}</span>
          <div class="sheet-body">
            <div class="sheet-qtext">${escapeHtml(item.problem_text)}</div>
            ${item.tip ? `<p class="sheet-tip">提示：${escapeHtml(item.tip)}</p>` : ""}
          </div>
          <div class="sheet-side">${actions}</div>
          <div class="sheet-answer hidden" data-answer>答案：${escapeHtml(item.answer)}</div>
          <div class="sheet-steps steps hidden" data-steps></div>
        </div>
      `;
    }

    return `
      <article class="q-card" data-q="${index}">
        <div class="q-head">
          <span class="q-num">${item.no}</span>
          <div class="q-text">${escapeHtml(item.problem_text)}</div>
        </div>
        ${item.tip ? `<p class="q-tip">提示：${escapeHtml(item.tip)}</p>` : ""}
        <div class="q-actions">${actions}</div>
        <div class="q-answer hidden" data-answer>答案：${escapeHtml(item.answer)}</div>
        <div class="steps hidden" data-steps></div>
      </article>
    `;
  }

  function renderEmpty() {
    $("#output").innerHTML = `
      <div class="empty">
        <div class="empty-icon" aria-hidden="true">
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <path d="M12 6.9v11.4M12 6.9C10.6 5.9 8.7 5.4 6.2 5.4c-.9 0-1.7.8-1.7 1.7v8.6c0 .9.8 1.7 1.7 1.7 2.5 0 4.4.5 5.8 1.5M12 6.9c1.4-1 3.3-1.5 5.8-1.5.9 0 1.7.8 1.7 1.7v8.6c0 .9-.8 1.7-1.7 1.7-2.5 0-4.4.5-5.8 1.5" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
        </div>
        <h2>先選一個題型</h2>
        <p>從上面的主題挑一個，或直接搜尋；選好後按下面的「出 5 題」。</p>
        <span class="empty-hint">不確定要練什麼？把排序改成「最久沒出題」。</span>
      </div>
    `;
  }

  function renderSkeleton() {
    $("#output").innerHTML = `
      <div class="skeleton-card" aria-busy="true" aria-label="出題中">
        <div class="sk sk-title"></div>
        <div class="sk sk-sub"></div>
        <div class="sk sk-guide"></div>
        <div class="sk sk-row"></div>
        <div class="sk sk-row"></div>
        <div class="sk sk-row"></div>
      </div>
    `;
  }

  function renderOutput() {
    if (state.generating) {
      renderSkeleton();
      return;
    }

    if (!state.generated) {
      renderEmpty();
      return;
    }

    const { pattern, items } = state.generated;
    const isSheet = variant === "c";
    const guideHtml = renderGuide(pattern.guide);
    const guideBlock = isSheet
      ? `
        <details class="sheet-guide">
          <summary>題型卡：這個題型怎麼想 <span>${pattern.guide ? `${pattern.guide.moves.length} 個動作` : ""}</span></summary>
          ${guideHtml}
        </details>
      `
      : guideHtml;

    const questions = items.map((item, index) => itemHtml(item, index, isSheet)).join("");
    const header = `
      <div class="output-head">
        <div>
          <div class="output-topic">${escapeHtml(pattern.topicName)} · 原型示意</div>
          <h2 class="output-title">${escapeHtml(pattern.name)}</h2>
        </div>
        <div class="output-actions">
          <span class="count-badge">${items.length} 題</span>
          <button class="btn btn-ghost btn-sm" type="button" data-action="change">換題型</button>
        </div>
      </div>
      <p class="output-sub">拿紙筆自己算，算完先對答案，錯了再看解題過程。</p>
    `;

    const foot = `
      <div class="output-foot">
        <span>原型示意：題目固定用一組範例，正式版會依題型生成。</span>
        <span class="output-foot-actions">
          <button class="btn btn-ghost btn-sm" type="button" data-action="change">換題型</button>
          <button class="btn btn-secondary btn-sm" type="button" data-action="again">再出 ${state.count} 題</button>
        </span>
      </div>
    `;

    if (isSheet) {
      $("#output").innerHTML = `
        <div class="sheet">
          ${header}
          ${guideBlock}
          ${questions}
          ${foot}
        </div>
      `;
    } else {
      $("#output").innerHTML = `
        <div class="result-card">
          ${header}
          ${guideBlock}
          <div class="q-list">${questions}</div>
          ${foot}
        </div>
      `;
    }

    renderMathNodes($("#output"));
  }

  function makeItems(count) {
    const base = DATA.sample.items;
    return Array.from({ length: count }, (_, index) => {
      const source = base[index % base.length];
      return {
        ...source,
        no: index + 1,
        steps: DATA.sample.steps[String(source.no)] || [],
      };
    });
  }

  function generate() {
    if (!state.selected || state.generating) return;
    const pattern = state.selected;
    state.generating = true;
    state.stage = "result";
    document.body.dataset.stage = "result";
    renderOutput();
    updateActionBar();

    window.setTimeout(() => {
      pattern.setTimes = [...(pattern.setTimes || []), new Date().toISOString()];
      state.generated = { pattern, items: makeItems(state.count), count: state.count };
      state.generating = false;
      state.stage = "result";
      document.body.dataset.stage = "result";
      renderAll();
      renderOutput();

      if (variant === "b" || window.innerWidth < 1024) {
        $("#result").scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "start" });
      }
      $("#output").focus?.({ preventScroll: true });
    }, 800);
  }

  function backToPicker() {
    state.stage = "pick";
    document.body.dataset.stage = "pick";
    renderOutput();
    window.scrollTo({ top: 0, behavior: reduced() ? "auto" : "smooth" });
    $("#searchInput").focus({ preventScroll: true });
  }

  function renderAll() {
    renderTopics();
    renderRecent();
    renderList();
    updateActionBar();
    renderOutput();
  }

  let toastTimer = null;
  function showToast(message) {
    const box = $("#toast");
    box.textContent = message;
    box.className = "toast show";
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => {
      box.className = "toast";
    }, 4200);
  }

  $("#output").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    const action = button.dataset.action;

    if (action === "change") {
      backToPicker();
      return;
    }

    if (action === "again") {
      generate();
      return;
    }

    const question = button.closest("[data-q]");
    if (!question) return;
    const index = Number(question.dataset.q);
    const item = state.generated?.items[index];
    if (!item) return;

    if (action === "speak") {
      showToast("原型沒有接 TTS；正式版會念每一拍的觀念說明。");
      return;
    }

    if (action === "answer") {
      const answer = question.querySelector("[data-answer]");
      const hidden = answer.classList.toggle("hidden");
      button.textContent = hidden ? "看答案" : "收起答案";
      return;
    }

    if (action === "steps") {
      const box = question.querySelector("[data-steps]");
      const answer = question.querySelector("[data-answer]");
      if (box.dataset.loaded === "1") {
        const hidden = box.classList.toggle("hidden");
        button.textContent = hidden ? "看解題過程" : "收起解題過程";
        return;
      }
      button.disabled = true;
      button.textContent = "正在想這題…";
      window.setTimeout(() => {
        box.innerHTML = renderSteps(item.steps);
        box.classList.remove("hidden");
        box.dataset.loaded = "1";
        renderMathNodes(box);
        answer.classList.remove("hidden");
        const answerButton = question.querySelector('[data-action="answer"]');
        if (answerButton) answerButton.textContent = "收起答案";
        button.disabled = false;
        button.textContent = "收起解題過程";
      }, 600);
    }
  });

  $("#searchInput").addEventListener("input", (event) => {
    state.query = event.target.value;
    renderTopics();
    renderList();
  });

  $("#sortSelect").addEventListener("change", (event) => {
    state.sort = event.target.value;
    renderList();
  });

  $("#countSelect").addEventListener("change", (event) => {
    state.count = Number(event.target.value);
    updateActionBar();
  });

  $("#generateBtn").addEventListener("click", generate);

  $("#backLink").addEventListener("click", (event) => {
    event.preventDefault();
    showToast("原型：正式版會回上一頁。");
  });

  $("#topBtn").addEventListener("click", () => {
    window.scrollTo({ top: 0, behavior: reduced() ? "auto" : "smooth" });
  });

  document.body.dataset.variant = variant;
  document.body.dataset.stage = state.stage;
  renderAll();
})();
