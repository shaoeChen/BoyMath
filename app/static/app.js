const REASONS = {
  category_not_found: '找不到這個大分類',
  pattern_not_found: '找不到這個題型，重新整理一次',
  pattern_name_taken: '這個大分類底下已經有同名題型',
  category_name_taken: '這個大分類名稱已經有人用了',
  same_category: '來源和目標不能是同一個大分類',
  problem_not_found: '找不到這道題目',
  set_not_found: '找不到這個練習組，重新出題一次',
  item_not_found: '找不到這道類題，重新出題一次',
  agent_failed: '這次沒算出來，等一下再試一次',
  missing_api_key: '還沒設定 GLM_API_KEY，先在 .env 補上',
  pi_not_found: '找不到 Pi，請先安裝再試',
  image_too_large: '照片太大，換一張或裁掉多餘的部分',
  empty_image: '沒有收到照片，再拍一次',
};

const state = {
  categories: [],
  patterns: [],
  problem: null,
  steps: [],
  revealed: 0,
  stream: null,
  lastImage: null,
  selectedPattern: null,
  guide: null,
  questions: [],
  questionRevealed: 0,
  started: false,
  submitting: false,
};

const qs = (selector) => document.querySelector(selector);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let reason = `http_${response.status}`;
    try {
      const body = await response.json();
      const detail = body.detail;
      reason = typeof detail === 'string' ? detail : (detail && detail.reason) || reason;
    } catch {
      /* 回應不是 JSON，就用狀態碼 */
    }
    throw new Error(REASONS[reason] || `發生錯誤（${reason}）`);
  }
  if (response.status === 204) return null;
  return response.json();
}

let toastTimer = null;
function toast(message, kind = 'error') {
  const box = qs('#toast');
  box.textContent = message;
  box.className =
    'fixed bottom-6 left-1/2 -translate-x-1/2 z-50 px-5 py-3 rounded-2xl shadow-lift text-sm font-medium ' +
    (kind === 'error' ? 'bg-red-600 text-white' : 'bg-ink text-white');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.classList.add('hidden'), 4000);
}

/* ---------- 回最上面 ---------- */

const BACK_TO_TOP_THRESHOLD = 240;

function syncBackToTop(panel) {
  const button = panel.querySelector('.back-to-top');
  if (!button) return;
  button.classList.toggle('hidden', panel.scrollTop <= BACK_TO_TOP_THRESHOLD);
}

document.querySelectorAll('.panel').forEach((panel) => {
  const button = panel.querySelector('.back-to-top');
  if (!button) return;
  panel.addEventListener('scroll', () => syncBackToTop(panel), { passive: true });
  button.addEventListener('click', () => {
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    panel.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' });
  });
});

/* ---------- 面板 ---------- */

function openPanel(name) {
  const panel = qs(`#panel-${name}`);
  panel.classList.remove('hidden');
  document.body.classList.add('overflow-hidden');
  if (name === 'library') loadLibrary();
  if (name === 'practice') loadPracticeTypes();
  if (name === 'upload') prepareUpload();
  syncBackToTop(panel);
  requestAnimationFrame(() => syncBackToTop(panel));
}

function closePanel(panel) {
  panel.classList.add('hidden');
  document.body.classList.remove('overflow-hidden');
  stopCamera();
}

document.querySelectorAll('[data-open]').forEach((button) => {
  button.addEventListener('click', () => openPanel(button.dataset.open));
});

document.querySelectorAll('[data-close]').forEach((button) => {
  button.addEventListener('click', () => closePanel(button.closest('.panel')));
});

document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  const open = [...document.querySelectorAll('.panel')].find(
    (panel) => !panel.classList.contains('hidden'),
  );
  if (open) closePanel(open);
});

/* ---------- 首頁統計 ---------- */

async function checkHealth() {
  try {
    const health = await api('/api/health');
    if (health.ok === false) {
      toast('還沒設定 GLM_API_KEY，先在 .env 補上');
    } else if (!health.endpoint) {
      toast('找不到可用的 z.ai 端點，檢查金鑰額度或方案');
    }
  } catch {
    /* 健康檢查失敗不擋其他功能 */
  }
}

async function loadStats() {
  try {
    state.categories = await api('/api/categories');
  } catch (error) {
    toast(error.message);
    return;
  }
  const patternTotal = state.categories.reduce((sum, item) => sum + item.pattern_count, 0);
  const problemTotal = state.categories.reduce((sum, item) => sum + item.problem_count, 0);
  qs('#stat-types').textContent = String(patternTotal);
  qs('#stat-problems').textContent = String(problemTotal);
  qs('#home-library-summary').textContent = state.categories.length
    ? `已經存了 ${state.categories.length} 個大分類、${patternTotal} 種題型、${problemTotal} 題。`
    : '還沒有任何題目，先拍一題進來。';
}

async function loadPatterns() {
  try {
    state.patterns = await api('/api/patterns');
  } catch (error) {
    toast(error.message);
    return;
  }
  if (!state.problem) renderPatternChips(state.patterns, null);
}

/* ---------- 相機 ---------- */

const IMAGE_MAX_EDGE = 2560;
const IMAGE_SKIP_BYTES = 1.5 * 1024 * 1024;
const IMAGE_JPEG_QUALITY = 0.9;

// 頁內相機只在安全來源可用；平板用 http://<IP> 連進來時拿不到 mediaDevices。
function inlineCameraAvailable() {
  return Boolean(
    window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia,
  );
}

function showCameraFallback() {
  qs('#btnCam').textContent = '用平板相機拍';
  qs('#camMsg').textContent = window.isSecureContext
    ? '這個瀏覽器不支援頁內相機，改用平板相機拍。'
    : '這個網址不能直接用頁內相機，按下面用平板相機拍。';
  // 大按鈕已經接手 `#fileInput`，「拍照」只會永遠停用，一起收起來。
  qs('#btnShot').classList.add('hidden');
}

function stopCamera() {
  if (!state.stream) return;
  state.stream.getTracks().forEach((track) => track.stop());
  state.stream = null;
  if (inlineCameraAvailable()) qs('#btnCam').textContent = '開啟相機';
  qs('#btnShot').disabled = true;
}

async function startCamera() {
  if (state.stream) {
    stopCamera();
    return;
  }
  try {
    state.stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'environment' },
    });
  } catch {
    qs('#camMsg').textContent = '瀏覽器不給用相機，改用下面的平板相機拍。';
    return;
  }
  const video = qs('#cam');
  video.srcObject = state.stream;
  video.classList.remove('hidden');
  qs('#camPlaceholder').classList.add('hidden');
  await video.play();
  qs('#btnShot').disabled = false;
  qs('#btnCam').textContent = '關閉相機';
}

function onCameraClick() {
  if (!inlineCameraAvailable()) {
    qs('#fileInput').click();
    return;
  }
  startCamera();
}

function imageFromVideo() {
  const video = qs('#cam');
  const canvas = document.createElement('canvas');
  canvas.width = video.videoWidth || 1280;
  canvas.height = video.videoHeight || 960;
  canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
}

async function prepareImage(blob) {
  let source = null;
  let objectUrl = null;
  try {
    if ('createImageBitmap' in window) {
      try {
        source = await createImageBitmap(blob, { imageOrientation: 'from-image' });
      } catch {
        source = null;
      }
    }
    if (!source) {
      objectUrl = URL.createObjectURL(blob);
      const img = new Image();
      img.src = objectUrl;
      await img.decode();
      source = img;
    }
    const width = source.width || source.naturalWidth;
    const height = source.height || source.naturalHeight;
    const longest = Math.max(width, height);
    if (!longest) return blob;
    if (blob.size <= IMAGE_SKIP_BYTES && longest <= IMAGE_MAX_EDGE) return blob;

    const scale = Math.min(1, IMAGE_MAX_EDGE / longest);
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    canvas.getContext('2d').drawImage(source, 0, 0, canvas.width, canvas.height);
    const resized = await new Promise((resolve) =>
      canvas.toBlob(resolve, 'image/jpeg', IMAGE_JPEG_QUALITY),
    );
    return resized || blob;
  } catch {
    return blob;
  } finally {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    if (source && typeof source.close === 'function') source.close();
  }
}

/* ---------- 拍題流程 ---------- */

function prepareUpload() {
  if (state.problem) return;
  renderPatternChips(state.patterns, null);
  loadPatterns();
}

function resetSolution() {
  state.problem = null;
  state.steps = [];
  state.revealed = 0;
  state.guide = null;
  state.questions = [];
  state.questionRevealed = 0;
  state.started = false;
  qs('#solution').classList.add('hidden');
  qs('#answerBox').classList.add('hidden');
  qs('#loading').classList.add('hidden');
  qs('#idle').classList.remove('hidden');
  qs('#patternCard').classList.add('hidden');
  qs('#patternCard').replaceChildren();
  qs('#thinkingCard').classList.add('hidden');
  qs('#questionList').replaceChildren();
  qs('#questionProgress').textContent = '0';
  qs('#questionTotal').textContent = '0';
  qs('#keyMove').classList.add('hidden');
  qs('#keyMoveText').textContent = '';
  qs('#stepGate').classList.add('hidden');
  qs('#stepList').classList.add('hidden');
  qs('#stepList').replaceChildren();
  qs('#stepActions').classList.add('hidden');
  qs('#patternChips').replaceChildren();
  qs('#categoryInput').value = '';
  qs('#patternInput').value = '';
  qs('#naming').classList.add('opacity-50', 'pointer-events-none');
  qs('#namingHint').textContent = '看完解題再取名字。';
  resetSaveButton();
  qs('#btnDiscard').classList.add('hidden');
}

function resetSaveButton() {
  const save = qs('#btnSave');
  save.textContent = '存進題庫';
  save.disabled = false;
  save.classList.remove('opacity-60');
}

function resetShot() {
  qs('#shot').classList.add('hidden');
  qs('#camPlaceholder').classList.remove('hidden');
  qs('#btnShot').disabled = true;
}

async function submitImage(blob) {
  if (state.submitting) return;
  state.submitting = true;
  state.lastImage = blob;
  qs('#idle').classList.add('hidden');
  qs('#solution').classList.add('hidden');
  qs('#answerBox').classList.add('hidden');
  qs('#naming').classList.add('opacity-50', 'pointer-events-none');
  qs('#loading').classList.remove('hidden');
  qs('#btnFail').disabled = true;
  qs('#btnShot').disabled = true;

  const form = new FormData();

  try {
    form.append('image', await prepareImage(blob), 'problem.png');
    const problem = await api('/api/problems', { method: 'POST', body: form });
    state.problem = problem;
    state.steps = problem.steps;
    state.revealed = 0;
    state.started = false;
    state.guide = problem.pattern_guide || null;
    state.questions = problem.questions || [];
    state.questionRevealed = 0;
    qs('#problemText').textContent = problem.problem_text;
    renderMath(problem.final_answer, qs('#answerText'));
    qs('#loading').classList.add('hidden');
    qs('#solution').classList.remove('hidden');
    resetSaveButton();
    qs('#btnDiscard').classList.remove('hidden');
    renderPatternGuide(problem.pattern_guide, qs('#patternCard'), {
      patternId: problem.pattern_id,
      patternName: problem.pattern_name,
      categoryName: problem.category_name,
    });
    renderQuestions(problem);
    showGate();
    await loadStats();
    await loadPatterns();
    renderPatternChips(state.patterns, problem.pattern_id);
    qs('#categoryInput').value = problem.category_name;
    qs('#patternInput').value = problem.pattern_name;
  } catch (error) {
    qs('#loading').classList.add('hidden');
    qs('#idle').classList.remove('hidden');
    toast(error.message);
  } finally {
    state.submitting = false;
    qs('#btnFail').disabled = false;
    qs('#btnShot').disabled = !state.stream;
  }
}

function renderMath(text, node) {
  node.replaceChildren();
  if (text.includes('\\')) {
    katex.render(text, node, { throwOnError: false, displayMode: false });
  } else {
    node.textContent = text;
  }
}

function renderPatternGuide(guide, node, options = {}) {
  node.replaceChildren();
  node.classList.remove('hidden');

  if (!guide) {
    const card = el('div', 'rounded-2xl border border-dashed border-line bg-card px-4 py-3');
    card.appendChild(el('p', 'text-sm text-muted', '這個題型還沒有教法卡。'));
    if (options.patternId) {
      const button = el(
        'button',
        'mt-2 min-h-[44px] px-4 rounded-xl border border-line text-sm font-medium text-primary hover:border-primary cursor-pointer',
        '生成教法',
      );
      button.type = 'button';
      button.addEventListener('click', () =>
        generatePatternGuide(options.patternId, node, options, button),
      );
      card.appendChild(button);
    }
    node.appendChild(card);
    return;
  }

  const card = el('div', 'rounded-[22px] border border-line bg-card shadow-soft p-4');
  const head = el('div', 'flex items-start justify-between gap-3 mb-2');
  const left = el('div', 'min-w-0');
  const label = [options.categoryName, options.patternName].filter(Boolean).join(' / ');
  if (label) left.appendChild(el('p', 'text-[11px] text-muted mb-0.5', label));
  left.appendChild(el('p', 'font-display font-bold', '這個題型怎麼想'));
  head.appendChild(left);

  if (options.editable && options.patternId) {
    const regen = el(
      'button',
      'shrink-0 min-h-[44px] px-3 rounded-lg border border-line text-xs text-muted hover:border-primary hover:text-primary cursor-pointer',
      '重新生成',
    );
    regen.type = 'button';
    regen.addEventListener('click', () => {
      if (!window.confirm('重新生成會蓋掉目前這張卡，確定嗎？')) return;
      generatePatternGuide(options.patternId, node, options, regen);
    });
    head.appendChild(regen);
  }
  card.appendChild(head);
  card.appendChild(el('p', 'text-sm leading-relaxed', guide.recognize));

  const moves = el('div', 'flex flex-wrap gap-1.5 mt-2');
  guide.moves.forEach((move) => {
    moves.appendChild(el('span', 'text-xs px-2 py-0.5 rounded-full bg-primary/10 text-primary', move));
  });
  card.appendChild(moves);
  card.appendChild(el('p', 'text-xs text-muted mt-2', `工具：${guide.tool}`));

  const details = el('details', 'mt-2');
  details.appendChild(
    el('summary', 'text-xs text-muted cursor-pointer select-none py-2', '易錯與驗算'),
  );
  const pitfalls = el('ul', 'mt-2 space-y-1 text-xs text-muted leading-relaxed');
  guide.pitfalls.forEach((pitfall) => pitfalls.appendChild(el('li', '', `✕ ${pitfall}`)));
  pitfalls.appendChild(el('li', '', `✓ ${guide.check}`));
  details.appendChild(pitfalls);
  card.appendChild(details);

  if (options.editable && options.patternId) {
    const edit = el('details', 'mt-3 border-t border-line pt-2');
    edit.appendChild(
      el('summary', 'text-xs text-muted cursor-pointer select-none py-2', '編輯這張卡'),
    );
    edit.appendChild(buildGuideForm(guide, options, node));
    card.appendChild(edit);
  }

  node.appendChild(card);
}

function guideField(labelText, value, multiline = false) {
  const label = el('label', 'block text-xs text-muted mt-2');
  label.appendChild(document.createTextNode(labelText));
  const input = document.createElement(multiline ? 'textarea' : 'input');
  input.className =
    'mt-1 w-full rounded-lg border border-line px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary';
  if (multiline) input.rows = 2;
  input.value = value;
  label.appendChild(input);
  return { label, input };
}

function buildGuideForm(guide, options, node) {
  const form = el('form', 'mt-2');
  const name = guideField('題型名稱', options.patternName || '');
  const recognize = guideField('辨識特徵', guide.recognize, true);
  const moves = guideField('思考動作（用「、」分隔）', guide.moves.join('、'));
  const tool = guideField('工具', guide.tool, true);
  const pitfalls = guideField('易錯點（一行一個）', guide.pitfalls.join('\n'), true);
  const check = guideField('驗算', guide.check, true);
  form.append(name.label, recognize.label, moves.label, tool.label, pitfalls.label, check.label);

  const actions = el('div', 'flex gap-2 mt-3');
  const save = el(
    'button',
    'min-h-[44px] px-4 rounded-xl bg-primary text-white text-sm font-medium hover:bg-primary-deep cursor-pointer',
    '儲存',
  );
  save.type = 'submit';
  const cancel = el(
    'button',
    'min-h-[44px] px-4 rounded-xl border border-line text-sm text-muted hover:border-primary hover:text-primary cursor-pointer',
    '取消',
  );
  cancel.type = 'button';
  actions.append(save, cancel);
  form.appendChild(actions);

  cancel.addEventListener('click', () => {
    const details = form.closest('details');
    if (details) details.open = false;
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const newName = name.input.value.trim();
    const payload = {
      recognize: recognize.input.value.trim(),
      moves: moves.input.value
        .split(/[、,，\n]/)
        .map((text) => text.trim())
        .filter(Boolean),
      tool: tool.input.value.trim(),
      pitfalls: pitfalls.input.value
        .split('\n')
        .map((text) => text.trim())
        .filter(Boolean),
      check: check.input.value.trim(),
    };
    if (
      !newName ||
      !payload.recognize ||
      payload.moves.length < 3 ||
      payload.moves.length > 4 ||
      !payload.tool ||
      payload.pitfalls.length < 2 ||
      payload.pitfalls.length > 3 ||
      !payload.check
    ) {
      toast('每個欄位都要填；動作 3 到 4 個、易錯點 2 到 3 個');
      return;
    }
    save.disabled = true;
    try {
      if (newName !== options.patternName) {
        await api(`/api/patterns/${options.patternId}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: newName }),
        });
      }
      const saved = await api(`/api/patterns/${options.patternId}/guide`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      toast('教法卡存好了', 'ok');
      if (options.onChanged) options.onChanged(saved);
      else renderPatternGuide(saved, node, { ...options, patternName: newName });
    } catch (error) {
      toast(error.message);
    } finally {
      save.disabled = false;
    }
  });

  return form;
}

async function generatePatternGuide(patternId, node, options = {}, trigger = null) {
  if (node.dataset.busy === '1') return;
  node.dataset.busy = '1';
  const label = trigger ? trigger.textContent : '';
  if (trigger) {
    trigger.disabled = true;
    trigger.textContent = '生成中…';
  }
  try {
    const guide = await api(`/api/patterns/${patternId}/guide`, { method: 'POST' });
    toast('教法卡好了', 'ok');
    if (options.onGenerated) options.onGenerated(guide);
    else renderPatternGuide(guide, node, options);
  } catch (error) {
    toast(error.message);
    if (trigger) {
      trigger.disabled = false;
      trigger.textContent = label;
    }
  } finally {
    delete node.dataset.busy;
  }
}

function renderQuestions(problem) {
  const card = qs('#thinkingCard');
  const list = qs('#questionList');
  card.classList.add('hidden');
  list.replaceChildren();
  qs('#keyMove').classList.add('hidden');
  qs('#keyMoveText').textContent = '';
  state.questions = problem.questions || [];
  state.questionRevealed = 0;
  qs('#questionProgress').textContent = '0';
  qs('#questionTotal').textContent = String(state.questions.length);
  if (!state.questions.length) return;

  card.classList.remove('hidden');
  state.questions.forEach((question, index) => {
    const item = el('li', 'rounded-xl border border-line bg-card px-3 py-2');
    const head = el('div', 'flex gap-2');
    const badge = el(
      'span',
      'shrink-0 w-7 h-7 rounded-full grid place-items-center bg-surface text-primary text-xs font-display font-bold',
      String(index + 1),
    );
    const body = el('div', 'flex-1 min-w-0');
    body.appendChild(el('p', 'text-sm font-medium leading-relaxed', question.ask));
    const answer = el('p', 'hidden text-sm text-muted leading-relaxed mt-2', question.answer);
    const button = el(
      'button',
      'mt-2 min-h-[44px] px-3 rounded-lg border border-line text-xs font-medium text-primary hover:border-primary cursor-pointer',
      '想好了，看提示',
    );
    button.type = 'button';
    button.addEventListener('click', () => {
      answer.classList.remove('hidden');
      button.textContent = '已想通 ✓';
      button.disabled = true;
      button.classList.add('opacity-50');
      state.questionRevealed += 1;
      qs('#questionProgress').textContent = String(state.questionRevealed);
      if (state.questionRevealed === state.questions.length) showKeyMove(problem.key_move);
      updateGateHint();
    });
    body.append(answer, button);
    head.append(badge, body);
    item.appendChild(head);
    list.appendChild(item);
  });
  updateGateHint();
}

function showKeyMove(text) {
  if (!text) return;
  qs('#keyMoveText').textContent = text;
  qs('#keyMove').classList.remove('hidden');
}

function updateGateHint() {
  const total = state.questions.length;
  const left = total - state.questionRevealed;
  if (!total) {
    qs('#stepGateHint').textContent = '這題沒有思考問題，直接看解題。';
    return;
  }
  if (left > 0) {
    qs('#stepGateHint').textContent = `先想一想，再看解題（還有 ${left} 個問題）。`;
    return;
  }
  qs('#stepGateHint').textContent = `${total} 個問題都想過了。現在看解題，會發現它只是把你剛才想的事寫下來。`;
}

function showGate() {
  qs('#stepGate').classList.remove('hidden');
  qs('#stepList').classList.add('hidden');
  qs('#stepActions').classList.add('hidden');
  updateGateHint();
}

function startSteps() {
  if (!state.started) {
    state.started = true;
    state.revealed = 1;
  }
  qs('#stepGate').classList.add('hidden');
  qs('#stepList').classList.remove('hidden');
  qs('#stepActions').classList.remove('hidden');
  if (state.problem && state.problem.key_move) showKeyMove(state.problem.key_move);
  renderSteps();
}

function renderStepList(list, steps) {
  list.replaceChildren();
  steps.forEach((step) => {
    const row = el('li', 'bg-surface rounded-xl px-4 py-3');
    row.appendChild(el('p', 'text-sm leading-relaxed', `${step.no}. ${step.say}`));
    if (step.why) {
      row.appendChild(
        el(
          'p',
          'text-xs text-muted leading-relaxed mt-1.5 border-l-2 border-primary/25 pl-2',
          `為什麼：${step.why}`,
        ),
      );
    }
    if (step.math) {
      const mathBox = el('div', 'mt-2 text-center text-[15px]');
      katex.render(step.math, mathBox, { throwOnError: false });
      row.appendChild(mathBox);
    }
    list.appendChild(row);
  });
}

function renderSteps() {
  const list = qs('#stepList');
  list.replaceChildren();

  state.steps.slice(0, state.revealed).forEach((step, index) => {
    const item = el('li', 'flex gap-3');
    const badge = el(
      'div',
      'shrink-0 w-8 h-8 rounded-full grid place-items-center text-sm font-display font-bold bg-primary text-white border-2 border-primary',
      String(step.no),
    );
    const card = el(
      'div',
      'step-enter step-card flex-1 min-w-0 bg-card rounded-2xl border border-primary/25 shadow-soft px-4 py-3',
    );
    card.appendChild(el('p', 'text-sm leading-relaxed', step.say));
    if (step.why) {
      card.appendChild(
        el(
          'p',
          'text-xs text-muted leading-relaxed mt-1.5 border-l-2 border-primary/25 pl-2',
          `為什麼：${step.why}`,
        ),
      );
    }
    if (step.math) {
      const mathBox = el('div', 'mt-2 text-center text-[15px]');
      katex.render(step.math, mathBox, { throwOnError: false, displayMode: false });
      card.appendChild(mathBox);
    }
    item.append(badge, card);
    list.appendChild(item);
    requestAnimationFrame(() => requestAnimationFrame(() => card.classList.add('step-live')));
    if (index === state.revealed - 1) card.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  });

  const remaining = state.steps.length - state.revealed;
  if (remaining > 0) {
    const item = el('li', 'flex items-center gap-3 text-sm text-muted');
    const badge = el(
      'span',
      'shrink-0 w-8 h-8 rounded-full grid place-items-center border-2 border-dashed border-line',
      String(state.revealed + 1),
    );
    item.append(badge, el('span', '', `還有 ${remaining} 拍`));
    list.appendChild(item);
  }

  const done = remaining === 0;
  qs('#answerBox').classList.toggle('hidden', !done);
  const next = qs('#btnNext');
  next.textContent = done ? '看完了' : '下一拍';
  next.disabled = done;
  next.classList.toggle('opacity-40', done);
  if (done) {
    qs('#naming').classList.remove('opacity-50', 'pointer-events-none');
    qs('#namingHint').textContent = '我猜是這樣，不對就改。';
  }
}

function renderPatternChips(patterns, activePatternId) {
  const box = qs('#patternChips');
  box.replaceChildren();
  patterns.slice(0, 6).forEach((pattern) => {
    const chip = el(
      'button',
      'min-h-[44px] px-3 rounded-full border border-line text-xs hover:border-primary hover:text-primary cursor-pointer',
      `${pattern.category_name} / ${pattern.name}`,
    );
    chip.type = 'button';
    if (pattern.id === activePatternId) {
      chip.classList.add('bg-primary', 'text-white', 'border-primary');
    }
    chip.addEventListener('click', () => {
      qs('#categoryInput').value = pattern.category_name;
      qs('#patternInput').value = pattern.name;
      box.querySelectorAll('button').forEach((other) => {
        other.classList.remove('bg-primary', 'text-white', 'border-primary');
      });
      chip.classList.add('bg-primary', 'text-white', 'border-primary');
    });
    box.appendChild(chip);
  });
}

async function savePattern() {
  if (!state.problem) return;
  const categoryName = qs('#categoryInput').value.trim();
  const patternName = qs('#patternInput').value.trim();
  if (!categoryName || !patternName) {
    toast('大分類和題型都要填');
    return;
  }
  const button = qs('#btnSave');
  button.disabled = true;
  let saved = false;
  try {
    const updated = await api(`/api/problems/${state.problem.id}/pattern`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ category_name: categoryName, pattern_name: patternName }),
    });
    toast('收好了，已經進題庫', 'ok');
    await loadStats();
    await loadPatterns();
    renderPatternGuide(updated.pattern_guide, qs('#patternCard'), {
      patternId: updated.pattern_id,
      patternName: updated.pattern_name,
      categoryName: updated.category_name,
    });
    qs('#categoryInput').value = updated.category_name;
    qs('#patternInput').value = updated.pattern_name;
    renderPatternChips(state.patterns, updated.pattern_id);
    qs('#namingHint').textContent = '已經存進題庫了，可以再拍下一題。';
    button.textContent = '已存入';
    button.disabled = true;
    button.classList.add('opacity-60');
    qs('#btnDiscard').classList.add('hidden');
    state.problem = null;
    saved = true;
  } catch (error) {
    toast(error.message);
  } finally {
    if (!saved) button.disabled = false;
  }
}

async function discardProblem() {
  if (!state.problem) return;
  if (!window.confirm('刪掉這題？照片和解題步驟會一起刪掉，不能復原。')) return;
  const button = qs('#btnDiscard');
  button.disabled = true;
  try {
    await api(`/api/problems/${state.problem.id}`, { method: 'DELETE' });
    toast('這題刪掉了', 'ok');
    state.lastImage = null;
    resetSolution();
    resetShot();
    await loadStats();
  } catch (error) {
    toast(error.message);
  } finally {
    button.disabled = false;
  }
}

/* ---------- 題庫 ---------- */

async function loadLibrary() {
  const list = qs('#categoryList');
  const detail = qs('#categoryDetail');
  detail.classList.add('hidden');
  list.replaceChildren();

  try {
    state.categories = await api('/api/categories');
  } catch (error) {
    toast(error.message);
    return;
  }

  const patternTotal = state.categories.reduce((sum, item) => sum + item.pattern_count, 0);
  const problemTotal = state.categories.reduce((sum, item) => sum + item.problem_count, 0);
  qs('#librarySummary').textContent = state.categories.length
    ? `${state.categories.length} 個大分類、${patternTotal} 種題型、${problemTotal} 題`
    : '還沒有任何題目';

  if (!state.categories.length) {
    list.appendChild(
      el(
        'p',
        'text-sm text-muted rounded-2xl border border-dashed border-line p-8 text-center sm:col-span-2',
        '題庫是空的。先拍一題進來吧。',
      ),
    );
    return;
  }

  state.categories.forEach((category) => {
    const card = el(
      'button',
      'text-left bg-card rounded-[26px] border border-line p-5 shadow-soft hover:shadow-lift hover:-translate-y-0.5 cursor-pointer',
    );
    card.type = 'button';
    const head = el('div', 'flex items-start justify-between');
    head.append(
      el('h3', 'font-display text-lg font-bold', category.name),
      el(
        'span',
        'text-xs px-2 py-1 rounded-full bg-primary/10 text-primary',
        `${category.problem_count} 題`,
      ),
    );
    card.appendChild(head);
    card.appendChild(el('p', 'text-xs text-muted mt-1', `${category.pattern_count} 種題型`));
    card.addEventListener('click', () => loadCategoryDetail(category.id));
    list.appendChild(card);
  });
}

function renderProblemCard(problem, options = {}) {
  const card = el('article', 'bg-card rounded-2xl border border-line p-5 mb-3');
  const head = el('div', 'flex items-start justify-between gap-3');
  head.appendChild(el('p', 'font-medium mb-1 min-w-0', problem.problem_text));
  if (options.onDelete) {    const remove = el(
      'button',
      'shrink-0 min-h-[44px] px-3 rounded-lg border border-line text-xs text-red-600 hover:border-red-300 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
      '刪除',
    );
    remove.type = 'button';
    remove.addEventListener('click', () => options.onDelete(problem, remove));
    head.appendChild(remove);
  }
  card.appendChild(head);
  if (options.onRetype) {
    const box = el('details', 'mb-2');
    box.appendChild(
      el('summary', 'text-xs text-muted cursor-pointer select-none py-2', '改題型'),
    );
    const row = el('div', 'flex flex-wrap gap-2 items-center mt-1');
    const select = document.createElement('select');
    select.className =
      'min-h-[44px] rounded-xl border border-line px-3 bg-card text-sm cursor-pointer';
    (options.siblings || []).forEach((pattern) => {
      const option = document.createElement('option');
      option.value = String(pattern.id);
      option.textContent = pattern.name;
      select.appendChild(option);
    });
    const createOption = document.createElement('option');
    createOption.value = 'new';
    createOption.textContent = '新題型…';
    select.appendChild(createOption);
    const input = el('input', 'min-h-[44px] rounded-xl border border-line px-3 text-sm hidden');
    input.type = 'text';
    input.placeholder = '新題型名稱';
    select.addEventListener('change', () => {
      input.classList.toggle('hidden', select.value !== 'new');
    });
    const button = el(
      'button',
      'min-h-[44px] px-4 rounded-xl bg-secondary text-ink text-sm font-medium hover:brightness-105 cursor-pointer',
      '改過去',
    );
    button.type = 'button';
    button.addEventListener('click', () =>
      options.onRetype(problem, { target: select.value, newName: input.value.trim() }, button),
    );
    row.append(select, input, button);
    box.appendChild(row);
    card.appendChild(box);
  }
  if (problem.key_move) {
    const key = el('div', 'rounded-xl bg-primary/5 border border-primary/15 px-3 py-2 mt-2');
    key.appendChild(el('p', 'text-[11px] text-primary font-medium mb-0.5', '破題句'));
    key.appendChild(el('p', 'text-sm font-medium leading-relaxed', problem.key_move));
    card.appendChild(key);
  }
  const answerLine = el('p', 'text-sm text-muted mb-3 mt-2');
  const answerMath = el('span', '');
  answerLine.append('答案：', answerMath);
  renderMath(problem.answer, answerMath);
  card.appendChild(answerLine);
  if (problem.questions && problem.questions.length) {
    const details = el('details', 'mb-3');
    details.appendChild(
      el('summary', 'text-xs text-muted cursor-pointer select-none py-2', '先想一想'),
    );
    const questions = el('ol', 'mt-2 space-y-1.5');
    problem.questions.forEach((question, index) => {
      const item = el('li', 'text-sm leading-relaxed');
      item.appendChild(el('p', 'font-medium', `${index + 1}. ${question.ask}`));
      item.appendChild(el('p', 'text-muted', question.answer));
      questions.appendChild(item);
    });
    details.appendChild(questions);
    card.appendChild(details);
  }
  const list = el('ol', 'space-y-2');
  renderStepList(list, problem.steps);
  card.appendChild(list);
  return card;
}

async function renamePattern(patternId, currentName, onDone) {
  const name = window.prompt('新的題型名稱', currentName);
  if (name === null) return;
  const trimmed = name.trim();
  if (!trimmed || trimmed === currentName) return;
  try {
    await api(`/api/patterns/${patternId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: trimmed }),
    });
    toast('題型改名了', 'ok');
    if (onDone) onDone();
  } catch (error) {
    toast(error.message);
  }
}

async function renameCategory(category, onDone) {
  const name = window.prompt('新的大分類名稱', category.name);
  if (name === null) return;
  const trimmed = name.trim();
  if (!trimmed || trimmed === category.name) return;
  try {
    await api(`/api/categories/${category.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: trimmed }),
    });
    toast('大分類改名了', 'ok');
    if (onDone) await onDone();
  } catch (error) {
    toast(error.message);
  }
}

async function retypeProblem(problem, target, category, button) {
  if (target.target === 'new' && !target.newName) {
    toast('新題型要取名字');
    return;
  }
  button.disabled = true;
  try {
    const payload =
      target.target === 'new'
        ? { category_name: category.name, pattern_name: target.newName }
        : { pattern_id: Number(target.target) };
    await api(`/api/problems/${problem.id}/pattern`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    toast('題型改好了', 'ok');
    await loadLibrary();
    if (state.categories.some((item) => item.id === category.id)) {
      await loadCategoryDetail(category.id);
    } else {
      qs('#categoryDetail').classList.add('hidden');
    }
  } catch (error) {
    toast(error.message);
    button.disabled = false;
  }
}

function buildPatternMove(pattern, category) {
  const box = el('details', 'mb-3');
  box.appendChild(
    el('summary', 'text-xs text-muted cursor-pointer select-none py-2', '搬到其他大分類…'),
  );
  const others = state.categories.filter((item) => item.id !== category.id);
  if (!others.length) {
    box.appendChild(el('p', 'text-xs text-muted mt-1', '沒有其他大分類可以搬。'));
    return box;
  }
  box.appendChild(
    el(
      'p',
      'text-xs text-muted mt-1',
      '題目與教法卡會一起過去；目標已有同名題型會合併。',
    ),
  );
  const row = el('div', 'flex flex-wrap gap-2 items-center mt-2');
  const select = document.createElement('select');
  select.className = 'min-h-[44px] rounded-xl border border-line px-3 bg-card text-sm cursor-pointer';
  others.forEach((item) => {
    const option = document.createElement('option');
    option.value = String(item.id);
    option.textContent = item.name;
    select.appendChild(option);
  });
  const button = el(
    'button',
    'min-h-[44px] px-4 rounded-xl border border-line text-sm text-muted hover:border-primary hover:text-primary cursor-pointer',
    '搬過去',
  );
  button.type = 'button';
  button.addEventListener('click', async () => {
    const targetId = Number(select.value);
    const target = others.find((item) => item.id === targetId);
    if (!target) return;
    if (
      !window.confirm(
        `把「${pattern.name}」搬到「${target.name}」？題目與教法卡會一起過去；同名題型會合併。`,
      )
    ) {
      return;
    }
    button.disabled = true;
    try {
      await api(`/api/patterns/${pattern.id}/move`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ category_id: targetId }),
      });
      toast('題型搬過去了', 'ok');
      await loadLibrary();
      if (state.categories.some((item) => item.id === category.id)) {
        await loadCategoryDetail(category.id);
      } else {
        qs('#categoryDetail').classList.add('hidden');
      }
    } catch (error) {
      toast(error.message);
    } finally {
      button.disabled = false;
    }
  });
  row.append(select, button);
  box.appendChild(row);
  return box;
}

async function deleteProblem(problem, button, categoryId) {
  if (!window.confirm('刪除這道題目？照片和解題步驟會一起刪掉，不能復原。')) return;
  button.disabled = true;
  try {
    await api(`/api/problems/${problem.id}`, { method: 'DELETE' });
    toast('題目刪掉了', 'ok');
    await loadStats();
    await loadLibrary();
    if (state.categories.some((item) => item.id === categoryId)) {
      await loadCategoryDetail(categoryId);
    }
  } catch (error) {
    toast(error.message);
    button.disabled = false;
  }
}

async function loadCategoryDetail(categoryId) {
  const detail = qs('#categoryDetail');
  detail.classList.remove('hidden');
  detail.replaceChildren(el('p', 'text-sm text-muted', '載入中…'));
  try {
    const category = await api(`/api/categories/${categoryId}`);
    detail.replaceChildren();
    const titleRow = el('div', 'flex items-center justify-between gap-3 mb-3');
    titleRow.appendChild(el('h3', 'font-display text-xl font-bold min-w-0', category.name));
    const renameCategoryButton = el(
      'button',
      'shrink-0 min-h-[44px] px-3 rounded-lg border border-line text-xs text-muted hover:border-primary hover:text-primary cursor-pointer',
      '改名',
    );
    renameCategoryButton.type = 'button';
    renameCategoryButton.addEventListener('click', () =>
      renameCategory(category, async () => {
        await loadLibrary();
        await loadCategoryDetail(category.id);
      }),
    );
    titleRow.appendChild(renameCategoryButton);
    detail.appendChild(titleRow);

    const others = state.categories.filter((item) => item.id !== category.id);
    const merge = el('details', 'mb-4');
    merge.appendChild(
      el('summary', 'text-xs text-muted cursor-pointer select-none py-2', '合併這個大分類到…'),
    );
    if (!others.length) {
      merge.appendChild(el('p', 'text-xs text-muted mt-1', '沒有其他大分類可以合併。'));
    } else {
      merge.appendChild(
        el(
          'p',
          'text-xs text-muted mt-1',
          '同名題型會合併；目標已有卡時保留目標的卡。合併後這個大分類會消失。',
        ),
      );
      const row = el('div', 'flex flex-wrap gap-2 items-center mt-2');
      const select = document.createElement('select');
      select.className =
        'min-h-[44px] rounded-xl border border-line px-3 bg-card text-sm cursor-pointer';
      others.forEach((item) => {
        const option = document.createElement('option');
        option.value = String(item.id);
        option.textContent = item.name;
        select.appendChild(option);
      });
      const button = el(
        'button',
        'min-h-[44px] px-4 rounded-xl bg-secondary text-ink text-sm font-medium hover:brightness-105 cursor-pointer',
        '合併',
      );
      button.type = 'button';
      button.addEventListener('click', async () => {
        const targetId = Number(select.value);
        const target = others.find((item) => item.id === targetId);
        if (!target) return;
        if (
          !window.confirm(
            `合併後「${category.name}」會消失，題型與題目會搬到「${target.name}」。確定？`,
          )
        ) {
          return;
        }
        button.disabled = true;
        try {
          await api('/api/categories/merge', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ source_id: category.id, target_id: targetId }),
          });
          toast('大分類合併好了', 'ok');
          await loadLibrary();
          await loadCategoryDetail(targetId);
        } catch (error) {
          toast(error.message);
        } finally {
          button.disabled = false;
        }
      });
      row.append(select, button);
      merge.append(row);
    }
    detail.appendChild(merge);

    if (!category.patterns.length) {
      detail.appendChild(el('p', 'text-sm text-muted', '這個大分類還沒有題型。'));
      return;
    }
    category.patterns.forEach((pattern) => {
      const block = el('section', 'mb-6');
      const head = el('div', 'flex items-end justify-between gap-2 mb-2');
      head.appendChild(el('h3', 'font-display text-lg font-bold min-w-0', pattern.name));
      const headRight = el('div', 'flex items-center gap-2 shrink-0');
      headRight.appendChild(el('span', 'text-xs text-muted', `${pattern.problems.length} 題`));
      const rename = el(
        'button',
        'min-h-[44px] px-3 rounded-lg border border-line text-xs text-muted hover:border-primary hover:text-primary cursor-pointer',
        '改名',
      );
      rename.type = 'button';
      rename.addEventListener('click', () =>
        renamePattern(pattern.id, pattern.name, () => loadCategoryDetail(categoryId)),
      );
      headRight.appendChild(rename);
      head.appendChild(headRight);
      block.appendChild(head);
      block.appendChild(buildPatternMove(pattern, category));
      const guideBox = el('div', 'mb-3');
      block.appendChild(guideBox);
      renderPatternGuide(pattern.guide, guideBox, {
        patternId: pattern.id,
        patternName: pattern.name,
        categoryName: category.name,
        editable: true,
        onGenerated: () => loadCategoryDetail(categoryId),
        onChanged: () => loadCategoryDetail(categoryId),
      });
      const onDelete = (problem, button) => deleteProblem(problem, button, categoryId);
      const onRetype = (problem, target, button) =>
        retypeProblem(problem, target, category, button);
      const siblings = category.patterns.filter((item) => item.id !== pattern.id);
      pattern.problems.forEach((problem) =>
        block.appendChild(renderProblemCard(problem, { onDelete, onRetype, siblings })),
      );
      detail.appendChild(block);
    });
  } catch (error) {
    detail.replaceChildren(el('p', 'text-sm text-red-600', error.message));
  }
}

/* ---------- 考前複習 ---------- */

async function loadPracticeTypes() {
  const box = qs('#practiceTypes');
  box.replaceChildren();
  try {
    state.patterns = await api('/api/patterns');
  } catch (error) {
    toast(error.message);
    return;
  }
  if (!state.patterns.length) {
    box.appendChild(
      el(
        'p',
        'text-sm text-muted rounded-2xl border border-dashed border-line p-5',
        '先拍幾題，才有題型可以練。',
      ),
    );
    return;
  }
  state.patterns.forEach((pattern) => {
    const button = el(
      'button',
      'w-full text-left bg-card border border-line rounded-2xl px-5 py-4 hover:border-primary cursor-pointer',
    );
    button.type = 'button';
    button.dataset.patternId = String(pattern.id);
    button.append(
      el('span', 'text-[11px] text-muted block', pattern.category_name),
      el('span', 'font-display font-bold block', pattern.name),
      el('span', 'count-label block text-xs text-muted mt-0.5', `${pattern.problem_count} 題`),
    );
    button.addEventListener('click', () => {
      box.querySelectorAll('button').forEach((other) => {
        other.classList.remove('bg-primary', 'text-white', 'border-primary');
        other.classList.add('bg-card', 'border-line');
        other.querySelector('.count-label').classList.remove('text-white/70');
        other.querySelector('.count-label').classList.add('text-muted');
      });
      button.classList.add('bg-primary', 'text-white', 'border-primary');
      button.classList.remove('bg-card', 'border-line');
      const label = button.querySelector('.count-label');
      label.classList.remove('text-muted');
      label.classList.add('text-white/70');
      state.selectedPattern = pattern;
    });
    box.appendChild(button);
  });
}

function practiceButton(text) {
  const button = el(
    'button',
    'min-h-[44px] px-4 rounded-xl border border-line text-sm font-medium text-muted hover:border-primary hover:text-primary cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
    text,
  );
  button.type = 'button';
  return button;
}

function renderPracticeItem(out, set, item) {
  const card = el('article', 'border border-line rounded-2xl p-4 mb-3');
  card.appendChild(el('p', 'font-medium', `${item.no}. ${item.problem_text}`));
  if (item.tip) {
    card.appendChild(el('p', 'text-sm text-muted mt-2', `提示：${item.tip}`));
  }

  const answer = el('p', 'text-sm text-primary font-medium mt-3 hidden');
  const answerMath = el('span', '');
  answer.append('答案：', answerMath);

  const steps = el('ol', 'space-y-2 mt-3 hidden');

  const answerButton = practiceButton('看答案');
  const stepsButton = practiceButton('看解題過程');
  const actions = el('div', 'flex flex-wrap gap-2 mt-3');
  actions.append(answerButton, stepsButton);
  card.append(actions, answer, steps);
  out.appendChild(card);

  const showAnswer = () => {
    renderMath(item.answer, answerMath);
    answer.classList.remove('hidden');
    answerButton.textContent = '收起答案';
  };

  answerButton.addEventListener('click', () => {
    if (answer.classList.contains('hidden')) {
      showAnswer();
    } else {
      answer.classList.add('hidden');
      answerButton.textContent = '看答案';
    }
  });

  stepsButton.addEventListener('click', async () => {
    if (item.steps) {
      const hidden = steps.classList.toggle('hidden');
      showAnswer();
      stepsButton.textContent = hidden ? '看解題過程' : '收起解題過程';
      return;
    }
    stepsButton.disabled = true;
    stepsButton.textContent = '正在想這題…';
    try {
      const solution = await api(`/api/practice-sets/${set.id}/items/${item.no}/solution`, {
        method: 'POST',
      });
      item.steps = solution.steps;
      renderStepList(steps, solution.steps);
      steps.classList.remove('hidden');
      showAnswer();
      stepsButton.textContent = '收起解題過程';
    } catch (error) {
      toast(error.message);
      stepsButton.textContent = '看解題過程';
    } finally {
      stepsButton.disabled = false;
    }
  });
}

async function generatePractice() {
  if (!state.selectedPattern) {
    toast('先挑一個題型');
    return;
  }
  const count = Number(qs('#countSelect').value);
  const out = qs('#practiceOut');
  out.replaceChildren(el('p', 'text-sm text-muted', '出題中…'));
  try {
    const set = await api('/api/practice-sets', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pattern_id: state.selectedPattern.id, count }),
    });
    out.replaceChildren();
    out.appendChild(
      el(
        'h3',
        'font-display text-xl font-bold mb-1',
        `${set.category_name} / ${set.pattern_name}　${set.items.length} 題`,
      ),
    );
    out.appendChild(
      el('p', 'text-sm text-muted mb-4', '拿紙筆自己算，算完先對答案，錯了再看解題過程。'),
    );
    const guideBox = el('div', 'mb-4');
    out.appendChild(guideBox);
    renderPatternGuide(set.pattern_guide, guideBox, {
      patternId: set.pattern_id,
      patternName: set.pattern_name,
      categoryName: set.category_name,
    });
    set.items.forEach((item) => renderPracticeItem(out, set, item));
  } catch (error) {
    out.replaceChildren(el('p', 'text-sm text-red-600', error.message));
  }
}

/* ---------- 綁定 ---------- */

function showShot(blob) {
  const img = qs('#shot');
  img.src = URL.createObjectURL(blob);
  img.classList.remove('hidden');
  qs('#camPlaceholder').classList.add('hidden');
}

function handleFileInput(event) {
  const input = event.target;
  const file = input.files && input.files[0];
  input.value = '';
  if (!file) return;
  showShot(file);
  submitImage(file);
}

qs('#btnCam').addEventListener('click', onCameraClick);

qs('#btnShot').addEventListener('click', async () => {
  if (state.submitting) return;
  const blob = await imageFromVideo();
  stopCamera();
  showShot(blob);
  submitImage(blob);
});

qs('#fileInput').addEventListener('change', handleFileInput);
qs('#filePick').addEventListener('change', handleFileInput);

qs('#btnStartSteps').addEventListener('click', startSteps);
qs('#btnSkipThinking').addEventListener('click', startSteps);

qs('#btnNext').addEventListener('click', () => {
  if (!state.started) return;
  if (state.revealed < state.steps.length) {
    state.revealed += 1;
    renderSteps();
  }
});

qs('#btnFail').addEventListener('click', () => {
  if (state.lastImage) {
    submitImage(state.lastImage);
    return;
  }
  resetSolution();
  resetShot();
});

qs('#btnDiscard').addEventListener('click', discardProblem);

qs('#btnSave').addEventListener('click', savePattern);
qs('#btnGenerate').addEventListener('click', generatePractice);

if (!inlineCameraAvailable()) showCameraFallback();
qs('#hostBadge').textContent = location.host;

loadStats();
checkHealth();
