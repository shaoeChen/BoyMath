(() => {
  const DATA = window.PROTOTYPE_DATA;
  const topics = DATA.topics.map((topic) => ({ ...topic, patterns: [...topic.patterns] }));
  const otherTopic = { id: "__other__", name: "其他", patterns: [] };

  const state = {
    topicId: topics[0].id,
    patternName: topics[0].patterns[0]?.name || "",
    pendingNew: false,
    saved: false,
  };

  const $ = (selector) => document.querySelector(selector);
  const topicById = (id) => topics.find((topic) => String(topic.id) === String(id)) || otherTopic;
  const patternsOf = (id) => topicById(id).patterns;

  function renderTopicOptions() {
    const select = $("#topicSelect");
    select.replaceChildren();

    for (const topic of topics) {
      const option = document.createElement("option");
      option.value = String(topic.id);
      option.textContent = `${topic.name}（${topic.patterns.length}）`;
      select.appendChild(option);
    }

    const other = document.createElement("option");
    other.value = "__other__";
    other.textContent = "其他（暫存）";
    select.appendChild(other);

    const create = document.createElement("option");
    create.value = "__new__";
    create.textContent = "＋ 新增主題…";
    select.appendChild(create);

    select.value = state.pendingNew ? "__new__" : String(state.topicId);
  }

  function renderSuggestions() {
    const chips = $("#patternChips");
    const head = $("#suggestionsHead");
    chips.replaceChildren();

    if (state.pendingNew) {
      head.textContent = "先建立主題";
      const note = document.createElement("span");
      note.className = "hint";
      note.style.margin = "0";
      note.textContent = "建立主題後，這裡會列出它的既有題型。";
      chips.appendChild(note);
      return;
    }

    const patterns = patternsOf(state.topicId);
    head.textContent =
      state.topicId === "__other__"
        ? "「其他」沒有既有題型"
        : `這個主題的既有題型（${patterns.length}）`;

    if (!patterns.length) {
      const note = document.createElement("span");
      note.className = "hint";
      note.style.margin = "0";
      note.textContent = "這個主題還沒有題型；直接輸入名稱就是第一個。";
      chips.appendChild(note);
      return;
    }

    for (const pattern of patterns) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip";
      chip.textContent = pattern.name;
      chip.addEventListener("click", () => {
        $("#patternInput").value = pattern.name;
        update();
      });
      chips.appendChild(chip);
    }
  }

  function renderDatalist() {
    const list = $("#patternOptions");
    list.replaceChildren();
    for (const pattern of patternsOf(state.topicId)) {
      const option = document.createElement("option");
      option.value = pattern.name;
      list.appendChild(option);
    }
  }

  function updateBreadcrumb() {
    const name = $("#patternInput").value.trim();
    const topicName = state.pendingNew ? "新主題" : topicById(state.topicId).name;
    $("#namingBreadcrumb").textContent = `${topicName} / ${name || "新題型"}`;
  }

  function setStatus(kind, html) {
    const status = $("#namingStatus");
    status.className = `status ${kind}`;
    status.innerHTML = html;
  }

  function update() {
    const name = $("#patternInput").value.trim();
    const save = $("#saveBtn");
    updateBreadcrumb();

    if (state.saved) {
      save.disabled = true;
      save.textContent = "已存入";
      return;
    }

    if (state.pendingNew) {
      setStatus("is-new", "＋ 先建立新主題，再取名稱。");
      save.disabled = true;
      save.textContent = "先建立主題";
      return;
    }

    if (state.topicId === "__other__") {
      setStatus(
        "is-new",
        "⚠ 「其他」是暫存主題；建議選一個正式主題，或直接建立新題型。",
      );
      save.disabled = !name;
      save.textContent = name ? "存進題庫（其他）" : "存進題庫";
      return;
    }

    if (!name) {
      setStatus("is-error", "請輸入題型名稱。");
      save.disabled = true;
      save.textContent = "存進題庫";
      return;
    }

    const existing = patternsOf(state.topicId).find((pattern) => pattern.name === name);
    if (existing) {
      setStatus(
        "is-ok",
        `<span class="status-icon">✓</span><span>會使用既有題型「${name}」，不會建立第二個。</span>`,
      );
      save.disabled = false;
      save.textContent = "存進題庫";
    } else {
      setStatus(
        "is-new",
        `<span class="status-icon">＋</span><span>會建立新題型「${name}」。如果只是名字很像，先從上面的既有題型選。</span>`,
      );
      save.disabled = false;
      save.textContent = "建立新題型並存入";
    }
  }

  function showToast(message) {
    const box = $("#toast");
    box.textContent = message;
    box.className = "toast show";
    window.clearTimeout(showToast.timer);
    showToast.timer = window.setTimeout(() => {
      box.className = "toast";
    }, 4200);
  }

  $("#topicSelect").addEventListener("change", (event) => {
    const value = event.target.value;
    if (value === "__new__") {
      state.pendingNew = true;
      $("#newTopicRow").classList.remove("hidden");
      $("#newTopicInput").value = "";
      $("#newTopicInput").focus();
      renderSuggestions();
      renderDatalist();
      update();
      return;
    }

    state.pendingNew = false;
    state.topicId = value;
    $("#newTopicRow").classList.add("hidden");
    renderSuggestions();
    renderDatalist();
    update();
  });

  $("#patternInput").addEventListener("input", update);

  $("#addTopicBtn").addEventListener("click", () => {
    const name = $("#newTopicInput").value.trim();
    if (!name) {
      showToast("先給新主題一個名字。");
      $("#newTopicInput").focus();
      return;
    }

    const existing = topics.find((topic) => topic.name === name);
    if (existing) {
      state.topicId = existing.id;
    } else {
      const id = `custom-${Date.now()}`;
      topics.push({ id, name, patterns: [] });
      state.topicId = id;
    }

    state.pendingNew = false;
    $("#newTopicRow").classList.add("hidden");
    renderTopicOptions();
    renderSuggestions();
    renderDatalist();
    update();
    showToast(`已新增主題「${name}」（原型）。`);
  });

  $("#cancelTopicBtn").addEventListener("click", () => {
    state.pendingNew = false;
    $("#newTopicRow").classList.add("hidden");
    renderTopicOptions();
    renderSuggestions();
    renderDatalist();
    update();
  });

  $("#saveBtn").addEventListener("click", () => {
    if (state.saved) return;
    const name = $("#patternInput").value.trim();
    if (!name) {
      $("#patternInput").focus();
      showToast("先輸入題型名稱。");
      return;
    }

    state.saved = true;
    $("#namingCard").classList.add("saved");
    $("#topicSelect").disabled = true;
    $("#patternInput").disabled = true;
    $("#saveBtn").disabled = true;
    $("#saveBtn").textContent = "已存入";
    setStatus(
      "is-ok",
      `<span class="status-icon">✓</span><span>已存入「${topicById(state.topicId).name} / ${name}」。要改名字請到題庫。</span>`,
    );
    $("#namingHint").innerHTML =
      '已存入；要改名字請到 <a href="#" id="goLibrary" style="color:var(--primary);font-weight:700">題庫</a>。';
    $("#goLibrary")?.addEventListener("click", (event) => {
      event.preventDefault();
      showToast("原型：正式版會打開題庫的這個題型。");
    });
    updateBreadcrumb();
    showToast("已存入題庫（原型）。");
  });

  $("#backLink").addEventListener("click", (event) => {
    event.preventDefault();
    showToast("原型：正式版會回上一頁。");
  });

  $("#topBtn").addEventListener("click", () => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  $("#patternInput").value = state.patternName;
  renderTopicOptions();
  renderSuggestions();
  renderDatalist();
  update();
})();
