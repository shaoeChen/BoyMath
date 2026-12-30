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
  llm_not_configured: '還沒設定模型連線，先在 .env 填 LLM_BASE_URL 與 LLM_MODEL',
  image_too_large: '照片太大，換一張或裁掉多餘的部分',
  empty_image: '沒有收到照片，再拍一次',
  invalid_scope: '分享的範圍不對，重新整理再試一次',
  invalid_bundle: '這個檔案不是分享包，或內容壞掉了',
  unsupported_bundle_version: '這個分享包來自更新的版本，先更新程式再匯入',
  bundle_too_large: '檔案太大，分享包上限 8 MB',
  tts_unavailable: '語音服務目前沒開，先啟動再試',
  tts_error: '語音生成失敗，等一下再試',
  speech_text_too_long: '這段話太長了，拆短一點再念',
  import_batch_not_found: '找不到這筆匯入紀錄',
  import_batch_already_reverted: '這次匯入已經復原過了',
};

const state = {
  categories: [],
  patterns: [],
  problem: null,
  steps: [],
  revealed: 0,
  stream: null,
  lastImage: null,
  selectedPatternIds: new Set(),
  guide: null,
  questions: [],
  questionRevealed: 0,
  started: false,
  submitting: false,
  practiceCategories: [],
  practicePatterns: [],
  practiceTopic: null,
  practiceQuery: '',
  practiceSort: 'recent',
  practiceStage: 'pick',
  practiceBusy: false,
  practiceLogOpen: false,
  practiceLogSets: null,
  practiceLogBusy: false,
  reportOpen: false,
  reportWeek: null,
  reportCurrentWeek: null,
  reportData: null,
  reportBusy: false,
  reportError: null,
  namingCategories: [],
  namingPatterns: [],
  namingCategoryId: null,
  namingPatternId: null,
  namingSaved: false,
  importBatches: [],
  revertBatchId: null,
};

const qs = (selector) => document.querySelector(selector);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// 題目文字是「中文字混算式」，整段交給 KaTeX 會讓中文變成未定義字元，
// 所以只把 ^ 後面的指數排成上標，其餘文字原樣留著。
function appendRichText(node, text) {
  const source = text === null || text === undefined ? '' : String(text);
  const exponent = /\^(\{[^{}]*\}|\([^()]*\)|[+\-−]?\d+|[a-zA-Z])/g;
  let last = 0;
  for (const match of source.matchAll(exponent)) {
    if (match.index > last) {
      node.appendChild(document.createTextNode(source.slice(last, match.index)));
    }
    const [, group] = match;
    const sup = document.createElement('sup');
    sup.textContent = /^[({]/.test(group) ? group.slice(1, -1) : group;
    node.appendChild(sup);
    last = match.index + match[0].length;
  }
  if (last < source.length) {
    node.appendChild(document.createTextNode(source.slice(last)));
  }
  return node;
}

function renderRichText(node, text) {
  node.replaceChildren();
  return appendRichText(node, text);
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

/* ---------- 朗讀（TTS） ---------- */

const speech = {
  available: null, // null = 還沒查到；先樂觀畫按鈕，查到 false 再收回
  audio: null, // 目前播放中的 <audio>
  token: 0, // 每次開始新朗讀都加一；舊的異步流程看到就退出
  waiters: [], // 正在等「停」的 resolve 函式；speechStop 全部叫醒
};

async function ensureSpeech() {
  if (speech.available !== null) return;
  try {
    const result = await api('/api/speech/available');
    speech.available = result.available;
  } catch {
    speech.available = false;
  }
  if (!speech.available) hideSpeechButtons();
}

function speechOn() {
  return speech.available !== false;
}

function hideSpeechButtons() {
  document.querySelectorAll('.speak-btn').forEach((btn) => btn.remove());
}

function makeSpeakButton(label) {
  const btn = el(
    'button',
    'speak-btn shrink-0 text-xs px-2.5 py-1 rounded-full border border-primary/40 text-primary hover:bg-primary/10 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
    label,
  );
  btn.type = 'button';
  btn.dataset.speaking = '0';
  btn.dataset.label = label;
  return btn;
}

function setSpeaking(btn, speaking) {
  if (!btn || !btn.isConnected) return;
  btn.dataset.speaking = speaking ? '1' : '0';
  btn.textContent = speaking ? '停' : btn.dataset.label;
}

function resetSpeechButtons() {
  document
    .querySelectorAll('.speak-btn[data-speaking="1"]')
    .forEach((btn) => setSpeaking(btn, false));
}

// 開始新朗讀前：讓舊的播放與佇列失效。
function invalidateSpeech() {
  speech.token += 1;
  if (speech.audio) speech.audio.pause();
  const waiters = speech.waiters;
  speech.waiters = [];
  waiters.forEach((resolve) => resolve());
}

function speechStop() {
  invalidateSpeech();
  resetSpeechButtons();
}

async function speakFetch(text) {
  const response = await fetch('/api/speech', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  if (!response.ok) {
    let reason = `http_${response.status}`;
    try {
      const body = await response.json();
      const detail = body.detail;
      reason = typeof detail === 'string' ? detail : detail && detail.reason;
    } catch {
      /* 回應不是 JSON，就用狀態碼 */
    }
    throw new Error(REASONS[reason] || `發生錯誤（${reason}）`);
  }
  return response.blob();
}

function playBlob(blob) {
  const audio = new Audio(URL.createObjectURL(blob));
  speech.audio = audio;
  return new Promise((resolve) => {
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      audio.removeEventListener('ended', finish);
      audio.removeEventListener('error', finish);
      const index = speech.waiters.indexOf(finish);
      if (index >= 0) speech.waiters.splice(index, 1);
      if (audio.src.startsWith('blob:')) URL.revokeObjectURL(audio.src);
      if (speech.audio === audio) speech.audio = null;
      resolve();
    };
    audio.addEventListener('ended', finish);
    audio.addEventListener('error', finish);
    speech.waiters.push(finish);
    audio.play().catch(finish);
  });
}

// 念一拍：播放中的按鈕變「停」，再按一次就停。
async function speakStep(step, btn) {
  if (btn.dataset.speaking === '1') {
    speechStop();
    return;
  }
  if (!step.say) return;
  const token = ++speech.token;
  if (speech.audio) speech.audio.pause();
  const waiters = speech.waiters;
  speech.waiters = [];
  waiters.forEach((resolve) => resolve());
  setSpeaking(btn, true);
  let blob;
  try {
    blob = await speakFetch(step.say);
  } catch (error) {
    if (token === speech.token) {
      toast(error.message);
      setSpeaking(btn, false);
    }
    return;
  }
  if (token !== speech.token) return;
  await playBlob(blob);
  if (token === speech.token) setSpeaking(btn, false);
}

// 「全部念」：依序念每拍，播第 N 拍時先抓第 N+1 拍；「停」打斷整隊。
async function speakAll(steps, btn) {
  if (btn && btn.dataset.speaking === '1') {
    speechStop();
    return;
  }
  const playable = steps.filter((step) => step.say);
  if (!playable.length) return;
  const token = ++speech.token;
  if (speech.audio) speech.audio.pause();
  const waiters = speech.waiters;
  speech.waiters = [];
  waiters.forEach((resolve) => resolve());
  if (btn) setSpeaking(btn, true);
  const grab = (text) =>
    speakFetch(text).catch((error) => {
      if (token === speech.token) toast(error.message);
      return null;
    });
  let pending = grab(playable[0].say);
  for (let i = 0; i < playable.length; i += 1) {
    if (token !== speech.token) return;
    const blob = await pending;
    if (i + 1 < playable.length) pending = grab(playable[i + 1].say);
    if (!blob) continue;
    await playBlob(blob);
  }
  if (token === speech.token && btn) setSpeaking(btn, false);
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

function openPanelElement() {
  return [...document.querySelectorAll('.panel')].find(
    (panel) => !panel.classList.contains('hidden'),
  );
}

function showPanel(name) {
  const panel = qs(`#panel-${name}`);
  const open = openPanelElement();
  if (open && open !== panel) closePanel(open);
  panel.classList.remove('hidden');
  document.body.classList.add('overflow-hidden');
  if (name === 'library') loadLibrary();
  if (name === 'practice') loadPracticeTypes();
  if (name === 'upload') prepareUpload();
  syncBackToTop(panel);
  requestAnimationFrame(() => syncBackToTop(panel));
}

function openPanel(name) {
  showPanel(name);
  history.pushState({ panel: name }, '');
}

function closePanel(panel) {
  panel.classList.add('hidden');
  document.body.classList.remove('overflow-hidden');
  stopCamera();
  closeRevertConfirm();
  closeStarCelebration();
  loadHomeStars();
}

// 面板內的「回上一頁」與 Escape 和返回鍵共用同一筆歷史項目，否則會留下多餘的項目。
function requestClosePanel() {
  if (!openPanelElement()) return;
  history.back();
}

// 重新整理時瀏覽器會保留上一筆 pushState 的 state；清掉它，重新整理後一律停在首頁。
if (history.state && history.state.panel) history.replaceState(null, '');

window.addEventListener('popstate', (event) => {
  const name = event.state && event.state.panel;
  if (name) {
    showPanel(name);
    return;
  }
  const open = openPanelElement();
  if (open) closePanel(open);
});

document.querySelectorAll('[data-open]').forEach((button) => {
  button.addEventListener('click', () => openPanel(button.dataset.open));
});

document.querySelectorAll('[data-close]').forEach((button) => {
  button.addEventListener('click', () => requestClosePanel());
});

document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  if (!qs('#starCelebration').classList.contains('hidden')) {
    closeStarCelebration();
    return;
  }
  if (!qs('#revertConfirm').classList.contains('hidden')) {
    closeRevertConfirm();
    return;
  }
  requestClosePanel();
});

/* ---------- 首頁統計 ---------- */

async function checkHealth() {
  try {
    const health = await api('/api/health');
    if (health.ok === false) {
      toast(REASONS.llm_not_configured);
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

async function loadHomeStars() {
  try {
    const patterns = await api('/api/patterns?include_empty=true');
    const total = patterns.reduce((sum, item) => sum + starLevel(item.accepted_set_count), 0);
    qs('#stat-stars').textContent = String(total);
  } catch {
    /* 星星數只是摘要，抓不到就保留原本的數字 */
  }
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
  qs('#naming').classList.add('opacity-50', 'pointer-events-none');
  qs('#namingHint').textContent = '看完解題再取名字。';
  resetNaming();
  loadNamingOptions();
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
  speechStop();
  qs('#stepGate').classList.add('hidden');
  qs('#stepSpeakRow').classList.add('hidden');
  qs('#stepList').classList.add('hidden');
  qs('#stepList').replaceChildren();
  qs('#stepActions').classList.add('hidden');
  resetNaming();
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
    renderRichText(qs('#problemText'), problem.problem_text);
    renderMath(problem.final_answer, qs('#answerText'));
    if (problem.figure) {
      const holder = el('div', 'problem-figure');
      renderFigureInto(holder, problem.figure);
      qs('#problemText').after(holder);
    }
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
    await loadNamingOptions(problem.category_id, problem.pattern_name, problem.pattern_id);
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

// TeX 的 ^ 只吃下一個 token，y^17 會排成 y¹7；多位數先補成大括號再交給 KaTeX。
function braceExponents(text) {
  return text.replace(/\^([+-]?\d{2,})/g, '^{$1}');
}

function renderKatexMath(text, node, options = {}) {
  const source = text === null || text === undefined ? '' : String(text);
  katex.render(braceExponents(source), node, { throwOnError: false, ...options });
}

function renderMath(text, node) {
  const source = text === null || text === undefined ? '' : String(text);
  node.replaceChildren();
  if (source.includes('\\')) {
    renderKatexMath(source, node, { displayMode: false });
  } else {
    appendRichText(node, source);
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
    body.appendChild(renderRichText(el('p', 'text-sm font-medium leading-relaxed'), question.ask));
    const answer = el('p', 'hidden text-sm text-muted leading-relaxed mt-2');
    renderRichText(answer, question.answer);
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
  renderRichText(qs('#keyMoveText'), text);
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
  qs('#stepSpeakRow').classList.add('hidden');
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
  // TTS 沒開時「全部念」按鈕已被移出 DOM，空列不用顯示。
  const speakAllButton = qs('#btnSpeakAll');
  if (speakAllButton && speakAllButton.isConnected) {
    qs('#stepSpeakRow').classList.remove('hidden');
  }
  qs('#stepList').classList.remove('hidden');
  qs('#stepActions').classList.remove('hidden');
  if (state.problem && state.problem.key_move) showKeyMove(state.problem.key_move);
  renderSteps();
}

function stepSayRow(text) {
  // 觀念說明與「聽」鈕並排；TTS 沒開就不畫按鈕。
  const head = el('div', 'flex items-start justify-between gap-2');
  head.appendChild(renderRichText(el('p', 'text-sm leading-relaxed'), text));
  return head;
}

function attachSpeakButton(head, step) {
  if (!speechOn()) return;
  const btn = makeSpeakButton('聽');
  btn.addEventListener('click', () => speakStep(step, btn));
  head.appendChild(btn);
}

function renderStepList(list, steps) {
  list.replaceChildren();
  steps.forEach((step) => {
    const row = el('li', 'bg-surface rounded-xl px-4 py-3');
    const head = stepSayRow(`${step.no}. ${step.say}`);
    attachSpeakButton(head, step);
    row.appendChild(head);
    if (step.why) {
      row.appendChild(
        renderRichText(
          el('p', 'text-xs text-muted leading-relaxed mt-1.5 border-l-2 border-primary/25 pl-2'),
          `為什麼：${step.why}`,
        ),
      );
    }
    if (step.math) {
      const mathBox = el('div', 'mt-2 text-center text-[15px]');
      renderKatexMath(step.math, mathBox);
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
    const head = stepSayRow(step.say);
    attachSpeakButton(head, step);
    card.appendChild(head);
    if (step.why) {
      card.appendChild(
        renderRichText(
          el('p', 'text-xs text-muted leading-relaxed mt-1.5 border-l-2 border-primary/25 pl-2'),
          `為什麼：${step.why}`,
        ),
      );
    }
    if (step.math) {
      const mathBox = el('div', 'mt-2 text-center text-[15px]');
      renderKatexMath(step.math, mathBox, { displayMode: false });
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

function normalizeNaming(text) {
  return (text || '').normalize('NFKC').replace(/\s+/g, ' ').trim();
}

function setNamingStatus(kind, text) {
  const status = qs('#namingStatus');
  status.className = `naming-status ${kind}`;
  status.textContent = text;
}

function resetNaming() {
  state.namingCategories = [];
  state.namingPatterns = [];
  state.namingCategoryId = null;
  state.namingPatternId = null;
  state.namingSaved = false;
  qs('#categorySelect').replaceChildren();
  qs('#patternOptions').replaceChildren();
  qs('#patternChips').replaceChildren();
  qs('#patternInput').value = '';
  qs('#newCategoryRow').classList.add('hidden');
  qs('#newCategoryInput').value = '';
  const status = qs('#namingStatus');
  status.className = 'naming-status hidden';
  status.textContent = '';
  resetSaveButton();
}

function updateNamingStatus() {
  if (state.namingSaved) return;
  const name = qs('#patternInput').value.trim();
  const button = qs('#btnSave');
  const box = qs('#namingStatus');
  qs('#patternChips').querySelectorAll('.naming-chip').forEach((chip) => {
    chip.classList.remove('is-active');
  });
  if (!name) {
    box.className = 'naming-status hidden';
    box.textContent = '';
    state.namingPatternId = null;
    button.disabled = true;
    return;
  }
  const match = state.namingPatterns.find(
    (pattern) => normalizeNaming(pattern.name) === normalizeNaming(name),
  );
  state.namingPatternId = match ? match.id : null;
  if (match) {
    setNamingStatus('is-existing', `✓ 會使用既有題型「${match.name}」，不會建立第二個。`);
    const chip = qs('#patternChips').querySelector(`[data-pattern-id="${match.id}"]`);
    if (chip) chip.classList.add('is-active');
  } else {
    setNamingStatus(
      'is-new',
      `＋ 會建立新題型「${name}」。如果只是名字很像，先從上面的既有題型選。`,
    );
  }
  button.disabled = false;
}

function renderNamingPatternOptions() {
  const list = qs('#patternOptions');
  list.replaceChildren();
  state.namingPatterns.forEach((pattern) => {
    const option = document.createElement('option');
    option.value = pattern.name;
    list.appendChild(option);
  });
}

function renderNamingChips() {
  const box = qs('#patternChips');
  box.replaceChildren();
  state.namingPatterns.forEach((pattern) => {
    const chip = el('button', 'naming-chip', pattern.name);
    chip.type = 'button';
    chip.dataset.patternId = String(pattern.id);
    chip.addEventListener('click', () => {
      if (state.namingSaved) return;
      qs('#patternInput').value = pattern.name;
      updateNamingStatus();
    });
    box.appendChild(chip);
  });
}

async function loadNamingPatterns(categoryId, patternName = '', patternId = null) {
  try {
    state.namingPatterns = await api(
      `/api/patterns?category_id=${categoryId}&include_empty=true`,
    );
  } catch (error) {
    state.namingPatterns = [];
    toast(error.message);
  }
  renderNamingPatternOptions();
  renderNamingChips();
  if (patternName) qs('#patternInput').value = patternName;
  state.namingPatternId = patternId;
  updateNamingStatus();
}

async function loadNamingOptions(categoryId = null, patternName = '', patternId = null) {
  state.namingSaved = false;
  try {
    state.namingCategories = await api('/api/categories?include_empty=true');
  } catch (error) {
    toast(error.message);
    return;
  }
  const select = qs('#categorySelect');
  select.replaceChildren();
  state.namingCategories.forEach((category) => {
    const option = document.createElement('option');
    option.value = String(category.id);
    option.textContent = category.name;
    select.appendChild(option);
  });
  const newOption = document.createElement('option');
  newOption.value = '__new__';
  newOption.textContent = '＋ 新增主題…';
  select.appendChild(newOption);

  const target =
    categoryId && state.namingCategories.some((category) => category.id === categoryId)
      ? categoryId
      : (state.namingCategories[0]?.id ?? null);
  if (target === null) {
    select.value = '__new__';
    state.namingCategoryId = null;
    state.namingPatterns = [];
    state.namingPatternId = null;
    qs('#patternOptions').replaceChildren();
    qs('#patternChips').replaceChildren();
    qs('#newCategoryRow').classList.remove('hidden');
    updateNamingStatus();
    return;
  }
  select.value = String(target);
  state.namingCategoryId = target;
  qs('#newCategoryRow').classList.add('hidden');
  await loadNamingPatterns(target, patternName, patternId);
}

function handleNamingCategoryChange() {
  if (state.namingSaved) return;
  const value = qs('#categorySelect').value;
  if (value === '__new__') {
    state.namingCategoryId = null;
    state.namingPatterns = [];
    state.namingPatternId = null;
    qs('#patternOptions').replaceChildren();
    qs('#patternChips').replaceChildren();
    qs('#newCategoryRow').classList.remove('hidden');
    qs('#newCategoryInput').focus();
    updateNamingStatus();
    return;
  }
  qs('#newCategoryRow').classList.add('hidden');
  state.namingCategoryId = Number(value);
  loadNamingPatterns(value, qs('#patternInput').value.trim(), null);
}

function toggleNewCategoryRow() {
  const row = qs('#newCategoryRow');
  const hidden = row.classList.toggle('hidden');
  if (!hidden) qs('#newCategoryInput').focus();
}

async function createNamingCategory() {
  const input = qs('#newCategoryInput');
  const name = input.value.trim();
  if (!name) {
    toast('先填主題名稱');
    return;
  }
  const button = qs('#btnCreateCategory');
  button.disabled = true;
  button.textContent = '建立中…';
  try {
    const created = await api('/api/categories', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    });
    input.value = '';
    toast('主題建好了', 'ok');
    const patternName = qs('#patternInput').value.trim();
    await loadNamingOptions(created.id, patternName, null);
  } catch (error) {
    toast(error.message);
  } finally {
    button.disabled = false;
    button.textContent = '建立';
  }
}

async function savePattern() {
  if (!state.problem || state.namingSaved) return;
  const categoryValue = qs('#categorySelect').value;
  const category = state.namingCategories.find((item) => String(item.id) === categoryValue);
  const patternName = qs('#patternInput').value.trim();
  if (!category || !patternName) {
    toast('主題和題型都要填');
    return;
  }
  const button = qs('#btnSave');
  button.disabled = true;
  button.textContent = '儲存中…';
  const payload = state.namingPatternId
    ? { pattern_id: state.namingPatternId }
    : { category_name: category.name, pattern_name: patternName };
  try {
    const updated = await api(`/api/problems/${state.problem.id}/pattern`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    state.namingSaved = true;
    state.problem = null;
    state.namingPatternId = updated.pattern_id;
    qs('#categorySelect').value = String(updated.category_id);
    qs('#patternInput').value = updated.pattern_name;
    qs('#namingHint').textContent = '已經存進題庫了，可以再拍下一題。';
    setNamingStatus('is-saved', `✓ 已存入「${updated.category_name} / ${updated.pattern_name}」。`);
    button.textContent = '已存入';
    button.disabled = true;
    qs('#btnDiscard').classList.add('hidden');
    toast('收好了，已經進題庫', 'ok');
    await loadStats();
  } catch (error) {
    toast(error.message);
    button.disabled = false;
    button.textContent = '存進題庫';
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

function shareButton(path) {
  const button = el(
    'button',
    'shrink-0 min-h-[44px] px-3 rounded-lg border border-line text-xs text-muted hover:border-primary hover:text-primary cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2',
    '分享',
  );
  button.type = 'button';
  button.addEventListener('click', () => {
    window.location.assign(path);
  });
  return button;
}

function describeImport(summary) {
  if (!summary.problems_added) return '沒有新題目，這些題目已經在題庫裡了';
  let text =
    summary.patterns_created > 0
      ? `新增 ${summary.patterns_created} 個題型、${summary.problems_added} 題`
      : `新增 ${summary.problems_added} 題`;
  if (summary.problems_skipped > 0) text += `；跳過 ${summary.problems_skipped} 題`;
  return text;
}

async function importBundle(file) {
  const button = qs('#btnImport');
  const form = new FormData();
  form.append('file', file, file.name);
  button.disabled = true;
  button.textContent = '匯入中…';
  try {
    const summary = await api('/api/import', { method: 'POST', body: form });
    toast(describeImport(summary), 'ok');
    await loadStats();
    await loadLibrary();
  } catch (error) {
    toast(error.message);
  } finally {
    button.disabled = false;
    button.textContent = '匯入分享包';
  }
}

function displayBatchTime(value) {
  return value ? value.slice(0, 16).replace('T', ' ') : '';
}

function updateImportHistoryCount() {
  qs('#importHistoryCount').textContent = state.importBatches.length
    ? `（${state.importBatches.length}）`
    : '';
}

async function refreshImportBatches() {
  try {
    state.importBatches = await api('/api/import-batches?limit=50');
  } catch {
    return;
  }
  updateImportHistoryCount();
}

function batchStatus(batch) {
  if (batch.reverted_at) return 'reverted';
  if (batch.problems_added === 0) return 'none';
  if (batch.remaining === 0) return 'emptied';
  return 'active';
}

function batchBadge(status) {
  if (status === 'reverted') {
    return el('span', 'shrink-0 text-xs px-2 py-1 rounded-full bg-slate-100 text-muted', '已復原');
  }
  if (status === 'none') {
    return el(
      'span',
      'shrink-0 text-xs px-2 py-1 rounded-full bg-slate-100 text-muted',
      '沒有可復原的題目',
    );
  }
  if (status === 'emptied') {
    return el('span', 'shrink-0 text-xs px-2 py-1 rounded-full bg-slate-100 text-muted', '沒有題目了');
  }
  return el('span', 'shrink-0 text-xs px-2 py-1 rounded-full bg-primary/10 text-primary', '可復原');
}

function describeBatchProblems(batch) {
  if (batch.problems_added === 0) return '這次沒有新增題目';
  if (batch.reverted_at) {
    return `已復原：${displayBatchTime(batch.reverted_at)} 刪掉 ${batch.problems_added} 題`;
  }
  if (batch.remaining === 0) return `這批的 ${batch.problems_added} 題都已經手動刪除了`;
  const manuallyDeleted = batch.problems_added - batch.remaining;
  if (manuallyDeleted > 0) {
    return `這批新增 ${batch.problems_added} 題，還有 ${batch.remaining} 題在題庫（${manuallyDeleted} 題已手動刪除）`;
  }
  return `這批新增 ${batch.problems_added} 題，目前都還在題庫`;
}

function openRevertConfirm(batch) {
  if (!batch || batch.remaining === 0) return;
  state.revertBatchId = batch.id;
  qs('#revertConfirmBody').textContent =
    `會刪掉「${batch.filename || '（沒有檔名）'}」那次新增、目前還在題庫的 ${batch.remaining} 題（含解題步驟）；` +
    '題型、大分類與題型卡會保留，改過題型的題目也算在這批。不能復原。';
  const button = qs('#btnConfirmRevert');
  button.textContent = `刪掉這 ${batch.remaining} 題`;
  button.disabled = false;
  qs('#revertConfirm').classList.remove('hidden');
  qs('#btnCancelRevert').focus();
}

function closeRevertConfirm() {
  state.revertBatchId = null;
  qs('#revertConfirm').classList.add('hidden');
}

async function confirmRevert() {
  const batch = state.importBatches.find((item) => item.id === state.revertBatchId);
  if (!batch) {
    closeRevertConfirm();
    return;
  }
  const button = qs('#btnConfirmRevert');
  button.disabled = true;
  button.textContent = '復原中…';
  try {
    const result = await api(`/api/import-batches/${batch.id}/revert`, { method: 'POST' });
    closeRevertConfirm();
    toast(`已刪掉 ${result.problems_deleted} 題`, 'ok');
    await loadStats();
    await loadImportHistory();
  } catch (error) {
    toast(error.message);
    closeRevertConfirm();
    await loadImportHistory();
  } finally {
    button.disabled = false;
  }
}

function renderImportHistory() {
  const list = qs('#batchList');
  list.replaceChildren();
  if (!state.importBatches.length) {
    list.appendChild(
      el(
        'p',
        'text-sm text-muted rounded-2xl border border-dashed border-line p-8 text-center',
        '還沒有匯入紀錄。',
      ),
    );
    return;
  }
  state.importBatches.forEach((batch) => {
    const status = batchStatus(batch);
    const card = el('article', 'bg-card rounded-[26px] border border-line p-5 shadow-soft');
    const head = el('div', 'flex items-start justify-between gap-3');
    const meta = el('div', 'min-w-0');
    meta.append(
      el('p', 'text-xs text-muted', displayBatchTime(batch.imported_at)),
      el('p', 'font-medium break-all mt-0.5', batch.filename || '（沒有檔名）'),
    );
    head.append(meta, batchBadge(status));
    card.appendChild(head);
    card.appendChild(el('p', 'text-sm text-muted mt-2', describeImport(batch)));
    const foot = el('div', 'flex flex-wrap items-center justify-between gap-3 mt-3');
    foot.appendChild(el('p', 'text-sm', describeBatchProblems(batch)));
    if (status === 'active') {
      const button = el(
        'button',
        'shrink-0 min-h-[44px] px-4 rounded-xl border border-red-200 text-sm text-red-600 hover:border-red-400 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2',
        '批次復原',
      );
      button.type = 'button';
      button.addEventListener('click', () => openRevertConfirm(batch));
      foot.appendChild(button);
    }
    card.appendChild(foot);
    list.appendChild(card);
  });
}

async function loadImportHistory() {
  const list = qs('#batchList');
  list.replaceChildren(el('p', 'text-sm text-muted', '載入中…'));
  try {
    state.importBatches = await api('/api/import-batches?limit=50');
  } catch (error) {
    list.replaceChildren(el('p', 'text-sm text-muted', error.message));
    return;
  }
  updateImportHistoryCount();
  renderImportHistory();
}

function showImportHistory() {
  qs('#libraryHome').classList.add('hidden');
  qs('#importHistory').classList.remove('hidden');
  loadImportHistory();
}

/* ---------- 題型地圖與星等（spec 0034） ---------- */

const STAR_THRESHOLDS = [1, 3, 6];
const CELEBRATION_MS = 3200;
const CONFETTI_COUNT = 18;

function starLevel(setCount) {
  return STAR_THRESHOLDS.filter((threshold) => setCount >= threshold).length;
}

function starIcon(filled) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', filled ? 'star-icon is-filled' : 'star-icon');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute(
    'd',
    'M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5-5.9-3.2-5.9 3.2 1.2-6.5L2.5 9.4l6.6-.9z',
  );
  svg.appendChild(path);
  return svg;
}

function renderPatternMapCard(pattern) {
  const setCount = pattern.accepted_set_count;
  const level = starLevel(setCount);
  const card = el('li', `pattern-map-card is-level-${level}`);
  const stars = el('span', 'pattern-map-stars');
  STAR_THRESHOLDS.forEach((_, index) => stars.appendChild(starIcon(index < level)));
  card.append(
    stars,
    el('span', 'pattern-map-name', pattern.name),
    el('span', 'sr-only', `${level} 顆星`),
  );
  if (setCount > 0) card.appendChild(el('span', 'pattern-map-count', `完成 ${setCount} 組`));
  return card;
}

function renderPatternMap(patterns) {
  const list = qs('#patternMapList');
  const summary = qs('#patternMapSummary');
  list.replaceChildren();
  // 題目刪光但驗收過的題型仍要留著，小孩的成果才不會因為整理題庫而消失。
  const shown = patterns.filter(
    (pattern) => pattern.problem_count > 0 || pattern.accepted_set_count > 0,
  );
  if (!shown.length) {
    summary.textContent = '還沒有題型。先拍一題進來吧。';
    return;
  }

  const setTotal = shown.reduce((sum, pattern) => sum + pattern.accepted_set_count, 0);
  const starred = shown.filter((pattern) => pattern.accepted_set_count > 0).length;
  summary.textContent = setTotal
    ? `你已經完成 ${setTotal} 組練習，拿到星星的題型有 ${starred} 個。`
    : '驗收第一組練習，就會拿到第一顆星。';

  const groups = new Map();
  shown.forEach((pattern) => {
    if (!groups.has(pattern.category_id)) groups.set(pattern.category_id, []);
    groups.get(pattern.category_id).push(pattern);
  });
  groups.forEach((members) => {
    const section = el('section', 'mb-7');
    const grid = el('ul', 'pattern-map-grid');
    members.forEach((pattern) => grid.appendChild(renderPatternMapCard(pattern)));
    section.append(
      el('h3', 'font-display text-xl font-bold mb-3', members[0].category_name),
      grid,
    );
    list.appendChild(section);
  });
}

async function showPatternMap() {
  qs('#libraryHome').classList.add('hidden');
  qs('#patternMap').classList.remove('hidden');
  qs('#patternMapList').replaceChildren();
  qs('#patternMapSummary').textContent = '載入中…';
  try {
    renderPatternMap(await api('/api/patterns?include_empty=true'));
  } catch (error) {
    qs('#patternMapSummary').textContent = error.message;
  }
}

let celebrationTimer = null;
let celebrationReturnFocus = null;

function closeStarCelebration() {
  clearTimeout(celebrationTimer);
  qs('#starCelebration').classList.add('hidden');
  if (celebrationReturnFocus) celebrationReturnFocus.focus();
  celebrationReturnFocus = null;
}

function openStarCelebration(patternName, level, returnFocus) {
  const overlay = qs('#starCelebration');
  const box = el('span', 'star-celebration-box');
  const stars = el('span', 'star-celebration-stars');
  STAR_THRESHOLDS.forEach((_, index) => {
    const icon = starIcon(index < level);
    if (index === level - 1) icon.classList.add('is-new');
    stars.appendChild(icon);
  });
  for (let index = 0; index < CONFETTI_COUNT; index += 1) {
    const angle = (index / CONFETTI_COUNT) * Math.PI * 2;
    const bit = el('span', 'star-confetti');
    bit.style.setProperty('--x', `${Math.round(Math.cos(angle) * 190)}px`);
    bit.style.setProperty('--y', `${Math.round(Math.sin(angle) * 150)}px`);
    box.appendChild(bit);
  }
  const title = `拿到第 ${level} 顆星！`;
  box.append(
    stars,
    el('span', 'star-celebration-title', title),
    el('span', 'star-celebration-name', patternName),
  );
  overlay.replaceChildren(box);
  overlay.classList.remove('hidden');
  qs('#starStatus').textContent = `${patternName}，${title}`;
  celebrationReturnFocus = returnFocus;
  overlay.focus();
  clearTimeout(celebrationTimer);
  celebrationTimer = setTimeout(closeStarCelebration, CELEBRATION_MS);
}

function showAcceptProgress(result, returnFocus) {
  // 等回應時面板可能已經關了，不要在首頁跳出慶祝。
  if (!result.completed_new_set || !openPanelElement()) return;
  const setCount = result.accepted_set_count;
  if (STAR_THRESHOLDS.includes(setCount)) {
    openStarCelebration(result.pattern_name, starLevel(setCount), returnFocus);
  } else {
    toast(`「${result.pattern_name}」完成第 ${setCount} 組！`, 'ok');
  }
}

async function loadLibrary() {
  qs('#patternMap').classList.add('hidden');
  qs('#importHistory').classList.add('hidden');
  qs('#libraryHome').classList.remove('hidden');
  refreshImportBatches();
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

function renderFigureInto(container, figure) {
  if (!figure || !window.renderFigure) return;
  const svg = window.renderFigure(figure);
  if (svg) container.appendChild(svg);
}

function renderProblemCard(problem, options = {}) {
  const card = el('article', 'bg-card rounded-2xl border border-line p-5 mb-3');
  const head = el('div', 'flex items-start justify-between gap-3');
  head.appendChild(renderRichText(el('p', 'font-medium mb-1 min-w-0'), problem.problem_text));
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
  if (problem.tip) {
    card.appendChild(renderRichText(el('p', 'text-sm text-muted mt-2'), `提示：${problem.tip}`));
  }
  if (problem.figure) renderFigureInto(card, problem.figure);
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
    key.appendChild(renderRichText(el('p', 'text-sm font-medium leading-relaxed'), problem.key_move));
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
      item.appendChild(
        renderRichText(el('p', 'font-medium'), `${index + 1}. ${question.ask}`),
      );
      item.appendChild(renderRichText(el('p', 'text-muted'), question.answer));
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
    const categoryActions = el('div', 'flex items-center gap-2 shrink-0');
    categoryActions.append(
      shareButton(`/api/export?category_id=${category.id}`),
      renameCategoryButton,
    );
    titleRow.appendChild(categoryActions);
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
      headRight.appendChild(shareButton(`/api/export?pattern_id=${pattern.id}`));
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

const practiceEmptyNodes = [...qs('#practiceOut').childNodes].map((node) => node.cloneNode(true));

function renderPracticeEmpty() {
  const out = qs('#practiceOut');
  out.className = 'practice-empty';
  out.replaceChildren(...practiceEmptyNodes.map((node) => node.cloneNode(true)));
}

function practiceTodayCount(categoryId) {
  return state.practicePatterns
    .filter((pattern) => pattern.category_id === categoryId)
    .reduce((sum, pattern) => sum + pattern.generated_today_count, 0);
}

function formatPracticeLast(value) {
  if (!value) return '未曾出題';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '未曾出題';
  const time = date.toLocaleTimeString('zh-TW', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
  const now = new Date();
  if (date.toDateString() === now.toDateString()) return `今天 ${time}`;
  return `${date.getMonth() + 1}/${date.getDate()} ${time}`;
}

// 驗收時間顯示（spec 0018 §2.4）：同今天只顯示 HH:MM，否則 M/D HH:MM。
function formatAcceptTime(value, emptyText) {
  if (!value) return emptyText;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return emptyText;
  const time = date.toLocaleTimeString('zh-TW', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
  const now = new Date();
  if (date.toDateString() === now.toDateString()) return time;
  return `${date.getMonth() + 1}/${date.getDate()} ${time}`;
}

function comparePracticeName(a, b) {
  return (
    a.name.localeCompare(b.name, 'zh-Hant') ||
    a.category_name.localeCompare(b.category_name, 'zh-Hant')
  );
}

function sortedPracticePatterns(list) {
  const items = list.slice();
  if (state.practiceSort === 'name') return items.sort(comparePracticeName);
  items.sort((a, b) => {
    const aTime = a.last_generated_at ? Date.parse(a.last_generated_at) : null;
    const bTime = b.last_generated_at ? Date.parse(b.last_generated_at) : null;
    const aValid = aTime !== null && !Number.isNaN(aTime);
    const bValid = bTime !== null && !Number.isNaN(bTime);
    if (state.practiceSort === 'oldest') {
      if (!aValid && !bValid) return comparePracticeName(a, b);
      if (!aValid) return -1;
      if (!bValid) return 1;
      return aTime - bTime || comparePracticeName(a, b);
    }
    if (!aValid && !bValid) return comparePracticeName(a, b);
    if (!aValid) return 1;
    if (!bValid) return -1;
    return bTime - aTime || comparePracticeName(a, b);
  });
  return items;
}

function practicePatternsForView() {
  const query = state.practiceQuery.trim();
  if (query) {
    return state.practicePatterns.filter(
      (pattern) => pattern.name.includes(query) || pattern.category_name.includes(query),
    );
  }
  if (state.practiceTopic === null) return state.practicePatterns.slice();
  return state.practicePatterns.filter((pattern) => pattern.category_id === state.practiceTopic);
}

function renderPracticeTopics() {
  const box = qs('#practiceTopics');
  box.replaceChildren();
  const allTab = el('button', 'practice-tab');
  allTab.type = 'button';
  allTab.setAttribute('role', 'tab');
  allTab.setAttribute('aria-selected', String(!state.practiceQuery && state.practiceTopic === null));
  allTab.dataset.categoryId = 'all';
  allTab.append(
    el('span', '', '全部'),
    el('span', 'practice-tab-count', String(state.practicePatterns.length)),
  );
  allTab.addEventListener('click', () => selectPracticeTopic(null));
  box.appendChild(allTab);
  state.practiceCategories.forEach((category) => {
    const tab = el('button', 'practice-tab');
    tab.type = 'button';
    tab.setAttribute('role', 'tab');
    tab.setAttribute(
      'aria-selected',
      String(!state.practiceQuery && state.practiceTopic === category.id),
    );
    tab.dataset.categoryId = String(category.id);
    tab.append(
      el('span', '', category.name),
      el('span', 'practice-tab-count', String(category.pattern_count)),
    );
    const today = practiceTodayCount(category.id);
    if (today > 0) tab.append(el('span', 'practice-tab-today', `今天 ${today}`));
    const picked = categoryPatterns(category.id).filter((pattern) =>
      state.selectedPatternIds.has(pattern.id),
    ).length;
    if (picked > 0) tab.append(el('span', 'practice-tab-selected', `已選 ${picked}`));
    tab.addEventListener('click', () => selectPracticeTopic(category.id));
    box.appendChild(tab);
  });
}

function selectPracticeTopic(topic) {
  state.practiceTopic = topic;
  state.practiceQuery = '';
  qs('#practiceSearch').value = '';
  renderPracticeTopics();
  renderPracticeList();
}

function categoryPatterns(categoryId) {
  return state.practicePatterns.filter((pattern) => pattern.category_id === categoryId);
}

function selectedPracticePatterns() {
  return state.practicePatterns.filter((pattern) => state.selectedPatternIds.has(pattern.id));
}

function refreshPracticeSelectionView() {
  const picker = qs('.practice-picker');
  const top = picker.scrollTop;
  renderPracticeTopics();
  renderPracticeList();
  picker.scrollTop = top;
  syncPracticeBar();
}

function togglePracticePattern(pattern) {
  if (state.selectedPatternIds.has(pattern.id)) state.selectedPatternIds.delete(pattern.id);
  else state.selectedPatternIds.add(pattern.id);
  refreshPracticeSelectionView();
}

function toggleCategorySelection(category) {
  const patterns = categoryPatterns(category.id);
  const allSelected = patterns.every((pattern) => state.selectedPatternIds.has(pattern.id));
  patterns.forEach((pattern) => {
    if (allSelected) state.selectedPatternIds.delete(pattern.id);
    else state.selectedPatternIds.add(pattern.id);
  });
  refreshPracticeSelectionView();
}

function createPracticePatternRow(pattern) {
  const selected = state.selectedPatternIds.has(pattern.id);
  const row = el('button', 'practice-row');
  row.type = 'button';
  row.dataset.patternId = String(pattern.id);
  row.setAttribute('aria-pressed', String(selected));
  row.appendChild(el('span', 'practice-check', selected ? '✓' : ''));
  const main = el('span', 'practice-row-main');
  main.appendChild(el('span', 'practice-row-name', pattern.name));
  const meta = el('span', 'practice-row-meta');
  meta.append(
    `${pattern.problem_count} 題 · 出題 ${pattern.practice_set_count} 次 · 上次 ${formatPracticeLast(pattern.last_generated_at)}`,
  );
  if (pattern.generated_today_count > 0) {
    meta.append(el('span', 'practice-row-today', ` 今天 ${pattern.generated_today_count} 次`));
  }
  if (pattern.accepted_count > 0) {
    meta.append(
      el(
        'span',
        'practice-row-accept',
        ` 驗收 ${pattern.accepted_count} · 上次 ${formatAcceptTime(pattern.last_accepted_at, '未曾驗收')}`,
      ),
    );
  }
  main.appendChild(meta);
  row.appendChild(main);
  row.addEventListener('click', () => togglePracticePattern(pattern));
  return row;
}

function renderPracticeGroup(category, patterns) {
  const group = el('section', 'practice-group');
  group.dataset.categoryId = String(category.id);
  const all = categoryPatterns(category.id);
  const picked = all.filter((pattern) => state.selectedPatternIds.has(pattern.id)).length;
  const allSelected = all.length > 0 && picked === all.length;
  const head = el('div', 'practice-group-head');
  head.append(
    el('span', 'practice-group-title', category.name),
    el('span', 'practice-group-count', `${picked} / ${all.length}`),
  );
  const selectAll = el(
    'button',
    'practice-select-all',
    allSelected ? '取消全選本類' : '全選本類',
  );
  selectAll.type = 'button';
  selectAll.setAttribute('aria-pressed', String(allSelected));
  selectAll.addEventListener('click', () => toggleCategorySelection(category));
  head.appendChild(selectAll);
  group.appendChild(head);
  patterns.forEach((pattern) => group.appendChild(createPracticePatternRow(pattern)));
  return group;
}

function renderPracticeList() {
  const box = qs('#practiceTypes');
  box.replaceChildren();
  if (!state.practicePatterns.length) {
    box.appendChild(el('p', 'practice-list-empty', '先拍幾題，才有題型可以練。'));
    return;
  }
  const query = state.practiceQuery.trim();
  const list = sortedPracticePatterns(practicePatternsForView());
  if (query) {
    box.appendChild(
      el('p', 'text-xs text-muted px-1 py-1', `搜尋「${query}」· ${list.length} 個題型`),
    );
  }
  if (!list.length) {
    box.appendChild(
      el('p', 'practice-list-empty', query ? '找不到符合的題型。' : '這個主題還沒有題型。'),
    );
    return;
  }
  state.practiceCategories.forEach((category) => {
    const patterns = list.filter((pattern) => pattern.category_id === category.id);
    if (patterns.length) box.appendChild(renderPracticeGroup(category, patterns));
  });
}

function syncPracticeBar() {
  const selected = selectedPracticePatterns();
  const count = Number(qs('#countSelect').value);
  const categoryNames = [...new Set(selected.map((pattern) => pattern.category_name))];
  let topicText = '尚未選題型';
  let nameText = '請勾選要練習的題型';
  if (selected.length === 1) {
    topicText = selected[0].category_name;
    nameText = `已選 1 個題型 · ${selected[0].name}`;
  } else if (selected.length > 1) {
    topicText = categoryNames.length === 1 ? categoryNames[0] : `跨 ${categoryNames.length} 個大分類`;
    nameText = `已選 ${selected.length} 個題型`;
  }
  qs('#practiceSelectedTopic').textContent = topicText;
  qs('#practiceSelectedName').textContent = nameText;
  qs('#btnClearPracticeSelection').classList.toggle('hidden', selected.length === 0);
  const hint = qs('#practiceSampleHint');
  const sampled = selected.length > count;
  hint.classList.toggle('hidden', !sampled);
  hint.textContent = sampled
    ? `已選 ${selected.length} 個題型超過 ${count} 題，將隨機抽取 ${count} 個題型各出 1 題`
    : '';
  const button = qs('#btnGenerate');
  button.disabled = selected.length === 0 || state.practiceBusy;
  button.textContent = state.practiceBusy ? '出題中…' : '開始出題';
}

function setPracticeStage(stage) {
  state.practiceStage = stage;
  qs('#panel-practice').dataset.stage = stage;
  if (stage === 'result') {
    requestAnimationFrame(() => qs('#panel-practice').scrollTo({ top: 0 }));
  }
}

function changePracticePattern() {
  state.practiceQuery = '';
  qs('#practiceSearch').value = '';
  renderPracticeEmpty();
  setPracticeStage('pick');
  renderPracticeTopics();
  renderPracticeList();
  syncPracticeBar();
  qs('#panel-practice').scrollTo({ top: 0, behavior: 'smooth' });
}

async function fetchPracticeData() {
  const [categories, patterns] = await Promise.all([
    api('/api/categories'),
    api('/api/patterns'),
  ]);
  state.practiceCategories = categories;
  state.practicePatterns = patterns;
}

async function loadPracticeTypes() {
  const panel = qs('#panel-practice');
  state.practiceStage = 'pick';
  panel.dataset.stage = 'pick';
  state.practiceBusy = false;
  state.practiceQuery = '';
  state.selectedPatternIds.clear();
  qs('#practiceSearch').value = '';
  qs('#practiceSort').value = state.practiceSort;
  qs('#countSelect').disabled = false;
  renderPracticeEmpty();
  resetPracticeLog();
  resetParentReport();
  panel.scrollTo({ top: 0 });
  try {
    await fetchPracticeData();
  } catch (error) {
    toast(error.message);
    state.practiceCategories = [];
    state.practicePatterns = [];
  }
  state.practiceTopic = null;
  renderPracticeTopics();
  renderPracticeList();
  syncPracticeBar();
}

async function refreshPracticePatterns() {
  try {
    await fetchPracticeData();
  } catch (error) {
    toast(error.message);
    return;
  }
  state.selectedPatternIds.forEach((id) => {
    if (!state.practicePatterns.some((pattern) => pattern.id === id)) {
      state.selectedPatternIds.delete(id);
    }
  });
  renderPracticeTopics();
  renderPracticeList();
  syncPracticeBar();
}

function isMixedPracticeSet(set) {
  return set.pattern_id === null || set.pattern_id === undefined;
}

function uniqueSetPatterns(set) {
  const seen = new Set();
  const patterns = [];
  (set.items || []).forEach((item) => {
    const key = item.pattern_id ?? item.pattern_name ?? '';
    if (seen.has(key)) return;
    seen.add(key);
    patterns.push({
      id: item.pattern_id ?? null,
      name: item.pattern_name || '未分類題型',
      categoryName: item.category_name || '',
    });
  });
  return patterns;
}

function createRevealPatternBox(set, item) {
  const box = el('div', 'practice-reveal hidden');
  const head = el('div', 'practice-reveal-head');
  const label = [item.category_name, item.pattern_name].filter(Boolean).join(' · ') || '未分類題型';
  head.appendChild(el('span', 'practice-reveal-tag', `題型：${label}`));

  const guide = item.pattern_id ? (set.pattern_guides || {})[item.pattern_id] : null;
  let guideBox = null;
  if (guide) {
    const toggle = el('button', 'practice-reveal-guide-btn', '展開題型卡');
    toggle.type = 'button';
    toggle.setAttribute('aria-expanded', 'false');
    guideBox = el('div', 'practice-reveal-guide hidden');
    let rendered = false;
    toggle.addEventListener('click', () => {
      if (!rendered) {
        renderPatternGuide(guide, guideBox, {
          patternId: item.pattern_id,
          patternName: item.pattern_name,
          categoryName: item.category_name,
        });
        rendered = true;
      }
      const hidden = guideBox.classList.toggle('hidden');
      toggle.setAttribute('aria-expanded', String(!hidden));
      toggle.textContent = hidden ? '展開題型卡' : '收起題型卡';
    });
    head.appendChild(toggle);
  } else {
    head.appendChild(el('span', 'text-xs text-muted', '（尚無題型卡）'));
  }

  box.appendChild(head);
  if (guideBox) box.appendChild(guideBox);
  return {
    node: box,
    reveal: () => box.classList.remove('hidden'),
  };
}

const PRINT_ITEMS_PER_PAGE = 6;

function formatPrintDate(value) {
  const parsed = value ? new Date(value) : new Date();
  const date = Number.isNaN(parsed.getTime()) ? new Date() : parsed;
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}/${month}/${day}`;
}

function practiceSetTitle(set) {
  if (isMixedPracticeSet(set)) {
    return `混合練習（${uniqueSetPatterns(set).length} 題型 · 共 ${set.items.length} 題）`;
  }
  return [set.category_name, set.pattern_name].filter(Boolean).join(' · ') || '練習卷';
}

function renderPrintQuestionPage(set, chunk, pageIndex, totalPages) {
  const page = el('section', 'print-page');
  if (pageIndex === 0) {
    const header = el('header', 'print-header');
    const left = el('div', '');
    left.append(
      el('p', 'print-brand', 'BoyMath 考前練習卷'),
      el('h1', 'print-title', practiceSetTitle(set)),
      el(
        'p',
        'print-meta',
        `練習組 #${set.id} · ${set.items.length} 題 · ${formatPrintDate(set.created_at)}`,
      ),
    );
    const right = el('div', 'print-student');
    const setIdLine = el('p', 'print-set-id', `#${set.id}`);
    const nameLine = el('p', '', '姓名：＿＿＿＿＿＿＿＿');
    const dateLine = el('p', '', '日期：＿＿＿／＿＿／＿＿');
    right.append(setIdLine, nameLine, dateLine);
    header.append(left, right);
    page.appendChild(header);
  } else {
    const header = el('header', 'print-header print-header--compact');
    header.append(
      el('span', 'print-set-id', `練習組 #${set.id}`),
      el('span', 'print-meta', `${practiceSetTitle(set)} · 第 ${pageIndex + 1} / ${totalPages} 頁`),
    );
    page.appendChild(header);
  }

  const columns = el('div', 'print-columns');
  const mid = Math.ceil(chunk.length / 2);
  [chunk.slice(0, mid), chunk.slice(mid)].forEach((group) => {
    const col = el('div', 'print-col');
    group.forEach((item) => {
      const itemNo = item.no ?? item.item_no;
      const box = el('article', 'print-item');
      box.appendChild(
        renderRichText(el('p', 'print-item-problem'), `${itemNo}. ${item.problem_text}`),
      );
      if (item.figure) {
        const figureBox = el('div', 'print-item-figure');
        renderFigureInto(figureBox, item.figure);
        box.appendChild(figureBox);
      }
      const workspace = el('div', 'print-workspace');
      workspace.appendChild(el('span', '', '答：＿＿＿＿＿＿＿＿'));
      box.appendChild(workspace);
      col.appendChild(box);
    });
    columns.appendChild(col);
  });
  page.appendChild(columns);
  return page;
}

function renderPrintAnswersSection(set) {
  const section = el('section', 'print-answers');
  section.append(
    el('h2', 'print-answers-title', `解答頁 · 練習組 #${set.id}`),
    el('p', 'print-answers-meta', `${practiceSetTitle(set)} · ${formatPrintDate(set.created_at)}`),
  );
  const table = el('table', 'print-answer-table');
  const thead = document.createElement('thead');
  const headRow = document.createElement('tr');
  ['題號', '答案', '所屬題型'].forEach((label) => {
    headRow.appendChild(el('th', '', label));
  });
  thead.appendChild(headRow);
  const tbody = document.createElement('tbody');
  (set.items || []).forEach((item) => {
    const itemNo = item.no ?? item.item_no;
    const tr = el('tr', 'print-answer-row');
    tr.appendChild(el('td', '', `第 ${itemNo} 題`));
    const answerCell = document.createElement('td');
    const answerSpan = el('span', '');
    renderMath(item.answer || '—', answerSpan);
    answerCell.appendChild(answerSpan);
    const patternLabel =
      [item.category_name, item.pattern_name].filter(Boolean).join(' · ') ||
      set.pattern_name ||
      '—';
    tr.append(answerCell, el('td', '', patternLabel));
    tbody.appendChild(tr);
  });
  table.append(thead, tbody);
  section.appendChild(table);
  return section;
}

function renderPrintSheet(set, { includeAnswers = false } = {}) {
  const sheet = qs('#printSheet');
  sheet.replaceChildren();
  const items = set.items || [];
  const totalPages = Math.max(1, Math.ceil(items.length / PRINT_ITEMS_PER_PAGE));
  for (let pageIndex = 0; pageIndex < totalPages; pageIndex += 1) {
    const start = pageIndex * PRINT_ITEMS_PER_PAGE;
    const chunk = items.slice(start, start + PRINT_ITEMS_PER_PAGE);
    sheet.appendChild(renderPrintQuestionPage(set, chunk, pageIndex, totalPages));
  }
  if (includeAnswers) {
    sheet.appendChild(renderPrintAnswersSection(set));
  }
}

function printPracticeSet(set, options) {
  renderPrintSheet(set, options);
  window.print();
}

function createPrintControls(set) {
  const controls = el('div', 'practice-print-controls');
  const option = el('label', 'practice-print-option');
  const checkbox = document.createElement('input');
  checkbox.type = 'checkbox';
  checkbox.className = 'practice-print-checkbox';
  checkbox.checked = false;
  option.append(checkbox, el('span', '', '附解答頁'));
  const printButton = practiceButton('列印考卷');
  printButton.classList.add('practice-print-btn');
  printButton.addEventListener('click', () =>
    printPracticeSet(set, { includeAnswers: checkbox.checked }),
  );
  controls.append(option, printButton);
  return controls;
}

/* ---------- 練習紀錄（ADR 0011：家長驗收） ---------- */

function caretIcon(className) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', className);
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '2');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('stroke-linecap', 'round');
  path.setAttribute('stroke-linejoin', 'round');
  path.setAttribute('d', 'm6 9 6 6 6-6');
  svg.appendChild(path);
  return svg;
}

function setPracticeLogOpen(open) {
  state.practiceLogOpen = open;
  const button = qs('#btnPracticeLog');
  const body = qs('#practiceLogBody');
  button.setAttribute('aria-expanded', String(open));
  button.classList.toggle('is-open', open);
  body.classList.toggle('hidden', !open);
  if (open && state.practiceLogSets === null) loadPracticeLog();
}

function resetPracticeLog() {
  state.practiceLogOpen = false;
  state.practiceLogSets = null;
  const button = qs('#btnPracticeLog');
  button.setAttribute('aria-expanded', 'false');
  button.classList.remove('is-open');
  const body = qs('#practiceLogBody');
  body.classList.add('hidden');
  body.replaceChildren();
}

async function loadPracticeLog() {
  if (state.practiceLogBusy) return;
  state.practiceLogBusy = true;
  const body = qs('#practiceLogBody');
  body.replaceChildren(el('p', 'practice-log-empty', '載入中…'));
  try {
    state.practiceLogSets = await api('/api/practice-sets');
  } catch (error) {
    toast(error.message);
    state.practiceLogSets = [];
  } finally {
    state.practiceLogBusy = false;
  }
  renderPracticeLog();
}

function renderPracticeLog() {
  const body = qs('#practiceLogBody');
  body.replaceChildren();
  const sets = state.practiceLogSets || [];
  if (!sets.length) {
    body.appendChild(
      el('p', 'practice-log-empty', '還沒有練習紀錄。出過題後，逐題驗收的結果會記在這裡。'),
    );
    return;
  }
  sets.forEach((set) => body.appendChild(renderPracticeLogSet(set)));
}

function renderPracticeLogSet(set) {
  const card = el('article', 'practice-log-set');
  const acceptedCount = () => set.items.filter((item) => item.accepted_at).length;
  const progress = el(
    'span',
    'practice-log-set-progress',
    `${acceptedCount()}/${set.items.length} 已驗收`,
  );
  const refreshProgress = () => {
    progress.textContent = `${acceptedCount()}/${set.items.length} 已驗收`;
  };

  const mixed = isMixedPracticeSet(set);
  const patterns = uniqueSetPatterns(set);
  const head = el('button', 'practice-log-set-head');
  head.type = 'button';
  head.setAttribute('aria-expanded', 'false');
  head.append(
    el(
      'span',
      'practice-log-set-name',
      mixed ? `混合練習（${patterns.length} 題型）` : set.pattern_name || '（題型已刪除）',
    ),
    el(
      'span',
      'practice-log-set-meta',
      mixed
        ? `#${set.id} · ${set.category_name || '跨大分類'} · ${set.items.length} 題 · ${formatAcceptTime(set.created_at, '時間未知')}`
        : `#${set.id} · ${set.category_name || '—'} · ${formatAcceptTime(set.created_at, '時間未知')}`,
    ),
    progress,
    caretIcon('practice-log-set-caret'),
  );
  if (mixed && patterns.length) {
    const tags = el('span', 'practice-log-set-tags');
    patterns.forEach((pattern) => {
      tags.appendChild(el('span', 'practice-log-set-tag', pattern.name));
    });
    head.appendChild(tags);
  }

  const body = el('div', 'practice-log-set-body hidden');
  const toolbar = el('div', 'practice-log-set-toolbar');
  toolbar.append(
    el('span', 'practice-print-id', `練習組 #${set.id}`),
    shareButton(`/api/export?practice_set_id=${set.id}`),
    createPrintControls(set),
  );
  body.appendChild(toolbar);
  set.items.forEach((item) =>
    body.appendChild(renderPracticeLogItem(set, item, refreshProgress)),
  );

  head.addEventListener('click', () => {
    const collapsed = body.classList.toggle('hidden');
    head.setAttribute('aria-expanded', String(!collapsed));
    head.classList.toggle('is-open', !collapsed);
  });

  card.append(head, body);
  return card;
}

/* ---------- 家長報告（spec 0024） ---------- */

function shiftIsoDate(iso, days) {
  const day = new Date(`${iso}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

function formatWeekDay(iso) {
  const [, month, day] = iso.split('-').map(Number);
  return `${month}/${day}`;
}

function setParentReportOpen(open) {
  state.reportOpen = open;
  const button = qs('#btnParentReport');
  button.setAttribute('aria-expanded', String(open));
  button.classList.toggle('is-open', open);
  qs('#parentReportBody').classList.toggle('hidden', !open);
  // 事實每次即時算、不花模型呼叫，展開就重抓，驗收或標記後才看得到過時提示。
  if (open) loadParentReport(state.reportWeek);
}

function resetParentReport() {
  state.reportOpen = false;
  state.reportWeek = null;
  state.reportData = null;
  state.reportError = null;
  const button = qs('#btnParentReport');
  button.setAttribute('aria-expanded', 'false');
  button.classList.remove('is-open');
  const body = qs('#parentReportBody');
  body.classList.add('hidden');
  body.replaceChildren();
}

async function loadParentReport(week) {
  const body = qs('#parentReportBody');
  if (!state.reportData) body.replaceChildren(el('p', 'practice-log-empty', '載入中…'));
  const query = week ? `?week_start=${encodeURIComponent(week)}` : '';
  try {
    const data = await api(`/api/reports/weekly${query}`);
    if (!state.reportCurrentWeek) state.reportCurrentWeek = data.week_start;
    state.reportWeek = data.week_start;
    state.reportData = data;
    state.reportError = null;
  } catch (error) {
    toast(error.message);
    if (!state.reportData) {
      body.replaceChildren(el('p', 'practice-log-empty', error.message));
      return;
    }
  }
  renderParentReport();
}

async function generateParentReport() {
  if (state.reportBusy || !state.reportData) return;
  state.reportBusy = true;
  state.reportError = null;
  renderParentReport();
  try {
    state.reportData = await api('/api/reports/weekly', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ week_start: state.reportData.week_start }),
    });
  } catch (error) {
    state.reportError = error.message;
  } finally {
    state.reportBusy = false;
  }
  renderParentReport();
}

function renderParentReportNav(data) {
  const nav = el('div', 'parent-report-nav');
  const prev = practiceButton('上一週');
  const next = practiceButton('下一週');
  next.disabled = !state.reportCurrentWeek || data.week_start >= state.reportCurrentWeek;
  prev.disabled = state.reportBusy;
  if (state.reportBusy) next.disabled = true;
  prev.addEventListener('click', () => loadParentReport(shiftIsoDate(data.week_start, -7)));
  next.addEventListener('click', () => loadParentReport(shiftIsoDate(data.week_start, 7)));
  const label = el(
    'span',
    'parent-report-week',
    `${formatWeekDay(data.week_start)}（一）– ${formatWeekDay(data.week_end)}（日）`,
  );
  nav.append(prev, label, next);
  return nav;
}

function renderParentReportStatus(data) {
  const bar = el('div', 'parent-report-status');
  const status = el('p', 'parent-report-status-text');
  status.setAttribute('aria-live', 'polite');
  if (state.reportBusy) {
    status.textContent = '正在整理…';
  } else if (data.stale) {
    status.textContent = '有新的練習紀錄，可以重新產生';
    status.classList.add('is-stale');
  } else if (data.created_at) {
    status.textContent = `產生於 ${formatAcceptTime(data.created_at, '')}`;
  }
  bar.appendChild(status);
  if (data.has_activity) {
    const action = practiceButton(data.report && data.created_at ? '重新產生' : '產生這週報告');
    action.classList.add('parent-report-generate');
    if (!(data.report && data.created_at)) action.classList.add('is-primary');
    action.disabled = state.reportBusy;
    action.addEventListener('click', generateParentReport);
    bar.appendChild(action);
  }
  return bar;
}

function renderReportList(title, lines) {
  if (!lines || !lines.length) return null;
  const section = el('div', 'parent-report-section');
  const list = el('ul', 'parent-report-list');
  lines.forEach((line) => list.appendChild(el('li', '', line)));
  section.append(el('h4', 'parent-report-heading', title), list);
  return section;
}

function coverageLine(entry) {
  const head = `${entry.category_name}：${entry.pattern_count} 個題型中驗收過 ${entry.accepted_pattern_count} 個`;
  if (!entry.untouched_patterns.length) return head;
  return `${head}，還沒碰：${entry.untouched_patterns.join('、')}`;
}

function renderParentReport() {
  const body = qs('#parentReportBody');
  const data = state.reportData;
  if (!data) return;
  const nodes = [renderParentReportNav(data), renderParentReportStatus(data)];
  if (state.reportError) {
    nodes.push(el('p', 'parent-report-error', state.reportError));
  }
  const report = data.report;
  if (report) {
    nodes.push(el('p', 'parent-report-summary', report.summary));
    [
      ['這週學了什麼', report.learned],
      ['需要多一點練習', report.practice_more],
      ['下一步', report.next_steps],
    ].forEach(([title, lines]) => {
      const section = renderReportList(title, lines);
      if (section) nodes.push(section);
    });
  } else if (!state.reportBusy && !state.reportError) {
    nodes.push(
      el('p', 'practice-log-empty', '這週還沒有家長報告。按「產生這週報告」整理一次。'),
    );
  }
  const coverage = renderReportList('題型覆蓋', data.facts.coverage.map(coverageLine));
  if (coverage) nodes.push(coverage);
  body.replaceChildren(...nodes);
}

// 重寫次數與需要協助：家長核對紙本時順手標記，只給家長報告用（ADR 0016）。
function renderParentMarks(set, item) {
  const base = `/api/practice-sets/${set.id}/items/${item.item_no}`;
  const redoButton = practiceButton('');
  redoButton.classList.add('practice-redo');
  const undoButton = practiceButton('−1');
  undoButton.classList.add('practice-redo-undo');
  undoButton.setAttribute('aria-label', '重寫次數減一');
  const assistButton = practiceButton('');
  assistButton.classList.add('practice-assist');

  const sync = () => {
    const count = item.redo_count || 0;
    redoButton.textContent = count > 0 ? `再寫一次 ×${count}` : '再寫一次';
    redoButton.setAttribute('aria-label', `再寫一次，目前 ${count} 次`);
    undoButton.classList.toggle('hidden', count === 0);
    const assisted = Boolean(item.assisted);
    assistButton.setAttribute('aria-pressed', String(assisted));
    assistButton.classList.toggle('is-done', assisted);
    assistButton.textContent = assisted ? '✓ 需要協助' : '需要協助';
  };
  sync();

  const send = async (button, path, init) => {
    button.disabled = true;
    try {
      const result = await api(`${base}/${path}`, { method: 'POST', ...init });
      if ('redo_count' in result) item.redo_count = result.redo_count;
      if ('assisted' in result) item.assisted = result.assisted;
      sync();
    } catch (error) {
      toast(error.message);
    } finally {
      button.disabled = false;
    }
  };
  const redo = (delta) => ({
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ delta }),
  });
  redoButton.addEventListener('click', () => send(redoButton, 'redo', redo(1)));
  undoButton.addEventListener('click', () => send(undoButton, 'redo', redo(-1)));
  assistButton.addEventListener('click', () => send(assistButton, 'assist', {}));
  return [redoButton, undoButton, assistButton];
}

function renderPracticeLogItem(set, item, onAcceptChange) {
  const card = el('article', 'practice-log-item');
  card.appendChild(
    renderRichText(el('p', 'practice-log-item-problem'), `${item.item_no}. ${item.problem_text}`),
  );
  if (item.figure) {
    const figureBox = el('div', 'practice-log-item-figure');
    renderFigureInto(figureBox, item.figure);
    card.appendChild(figureBox);
  }
  if (item.tip) {
    card.appendChild(
      renderRichText(el('p', 'practice-log-item-tip'), `提示：${item.tip}`),
    );
  }

  const answer = el('p', 'practice-log-item-answer hidden');
  const answerMath = el('span', '');
  answer.append('答案：', answerMath);
  const revealBox = isMixedPracticeSet(set) ? createRevealPatternBox(set, item) : null;
  const steps = el('ol', 'space-y-2 mt-3 hidden');

  const acceptButton = practiceButton('');
  acceptButton.classList.add('practice-accept');
  const parentMarks = renderParentMarks(set, item);
  const answerButton = practiceButton('看答案');
  const stepsButton = practiceButton('看解題過程');
  const actions = el('div', 'flex flex-wrap gap-2 mt-3');
  actions.append(acceptButton, ...parentMarks, answerButton, stepsButton);
  card.append(actions, answer);
  if (revealBox) card.appendChild(revealBox.node);
  card.appendChild(steps);

  const syncAccept = () => {
    const done = Boolean(item.accepted_at);
    acceptButton.setAttribute('aria-pressed', String(done));
    acceptButton.classList.toggle('is-done', done);
    acceptButton.textContent = done
      ? `✓ 已驗收 ${formatAcceptTime(item.accepted_at)}`
      : 'OK 驗收';
  };
  syncAccept();

  acceptButton.addEventListener('click', async () => {
    acceptButton.disabled = true;
    let result = null;
    try {
      result = await api(`/api/practice-sets/${set.id}/items/${item.item_no}/accept`, {
        method: 'POST',
      });
      item.accepted_at = result.accepted_at;
      syncAccept();
      if (onAcceptChange) onAcceptChange();
      await refreshPracticePatterns();
    } catch (error) {
      toast(error.message);
    } finally {
      acceptButton.disabled = false;
    }
    if (result) showAcceptProgress(result, acceptButton);
  });

  const showAnswer = () => {
    renderMath(item.answer, answerMath);
    answer.classList.remove('hidden');
    answerButton.textContent = '收起答案';
    if (revealBox) revealBox.reveal();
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
      const solution = await api(`/api/practice-sets/${set.id}/items/${item.item_no}/solution`, {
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

  return card;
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
  card.appendChild(
    renderRichText(el('p', 'font-medium'), `${item.no}. ${item.problem_text}`),
  );
  if (item.figure) {
    const figureBox = el('div', 'practice-item-figure');
    renderFigureInto(figureBox, item.figure);
    card.appendChild(figureBox);
  }
  if (item.tip) {
    card.appendChild(renderRichText(el('p', 'text-sm text-muted mt-2'), `提示：${item.tip}`));
  }

  const answer = el('p', 'text-sm text-primary font-medium mt-3 hidden');
  const answerMath = el('span', '');
  answer.append('答案：', answerMath);
  const revealBox = isMixedPracticeSet(set) ? createRevealPatternBox(set, item) : null;

  const steps = el('ol', 'space-y-2 mt-3 hidden');

  const answerButton = practiceButton('看答案');
  const stepsButton = practiceButton('看解題過程');
  const speakAllButton = practiceButton('全部念');
  speakAllButton.classList.add('speak-btn');
  speakAllButton.dataset.speaking = '0';
  speakAllButton.dataset.label = '全部念';
  const actions = el('div', 'flex flex-wrap gap-2 mt-3');
  actions.append(answerButton, stepsButton);
  if (speechOn()) actions.append(speakAllButton);
  card.append(actions, answer);
  if (revealBox) card.appendChild(revealBox.node);
  card.appendChild(steps);
  out.appendChild(card);

  const showAnswer = () => {
    renderMath(item.answer, answerMath);
    answer.classList.remove('hidden');
    answerButton.textContent = '收起答案';
    if (revealBox) revealBox.reveal();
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

  speakAllButton.addEventListener('click', async () => {
    if (speech.available === false) {
      toast(REASONS.tts_unavailable);
      return;
    }
    if (speakAllButton.dataset.speaking === '1') {
      speechStop();
      return;
    }
    if (!item.steps) {
      speakAllButton.disabled = true;
      speakAllButton.textContent = '正在想這題…';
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
        setSpeaking(speakAllButton, false);
        return;
      } finally {
        speakAllButton.disabled = false;
      }
    }
    await speakAll(item.steps, speakAllButton);
  });
}

function renderPracticeResult(set) {
  const out = qs('#practiceOut');
  out.className = 'practice-result-body';
  out.replaceChildren();

  const mixed = isMixedPracticeSet(set);
  const patterns = uniqueSetPatterns(set);
  const head = el('div', 'practice-result-head');
  const titleBox = el('div', 'min-w-0');
  titleBox.append(
    el(
      'span',
      'practice-eyebrow',
      mixed
        ? `#${set.id} · ${set.category_name || '跨大分類'} · 混合出題`
        : `#${set.id} · ${set.category_name} · 出題結果`,
    ),
  );
  titleBox.append(
    el(
      'h3',
      'practice-result-title',
      mixed
        ? `混合練習 · 共 ${set.items.length} 題（涵蓋 ${patterns.length} 個題型）`
        : set.pattern_name,
    ),
  );
  titleBox.append(
    el(
      'p',
      'practice-result-sub',
      mixed
        ? '先自己判斷題型再算；按「看答案」或「看解題過程」後才揭示題型與題型卡。'
        : '拿紙筆自己算，算完先對答案，錯了再看解題過程。',
    ),
  );
  const tools = el('div', 'practice-result-tools');
  tools.append(
    el('span', 'practice-badge', mixed ? `${patterns.length} 題型` : `${set.items.length} 題`),
    shareButton(`/api/export?practice_set_id=${set.id}`),
  );
  const change = el('button', 'practice-change', '換題型');
  change.type = 'button';
  change.addEventListener('click', changePracticePattern);
  tools.append(change);
  head.append(titleBox, tools);

  const card = el('div', 'practice-result-card');
  const printBar = el('div', 'practice-result-printbar');
  printBar.append(el('span', 'practice-print-id', `練習組 #${set.id}`), createPrintControls(set));
  card.appendChild(printBar);
  if (!mixed) {
    const guide = el('div', 'mb-4');
    card.appendChild(guide);
    renderPatternGuide(set.pattern_guide, guide, {
      patternId: set.pattern_id,
      patternName: set.pattern_name,
      categoryName: set.category_name,
    });
  }
  set.items.forEach((item) => renderPracticeItem(card, set, item));

  const footer = el('div', 'practice-footer');
  footer.append(el('span', '', '算完再對答案；錯了再看解題過程。'));
  const actions = el('div', 'practice-footer-actions');
  const again = practiceButton(`再出 ${set.items.length} 題`);
  again.addEventListener('click', generatePractice);
  actions.appendChild(again);
  footer.appendChild(actions);
  card.appendChild(footer);

  out.append(head, card);
}

async function generatePractice() {
  const patternIds = Array.from(state.selectedPatternIds);
  if (!patternIds.length) {
    toast('先挑至少一個題型');
    return;
  }
  if (state.practiceBusy) return;
  state.practiceBusy = true;
  qs('#countSelect').disabled = true;
  const count = Number(qs('#countSelect').value);
  syncPracticeBar();
  setPracticeStage('result');
  const out = qs('#practiceOut');
  out.className = 'practice-result-body';
  out.replaceChildren(el('p', 'text-sm text-muted', '出題中…'));
  try {
    const set = await api('/api/practice-sets', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pattern_ids: patternIds, count }),
    });
    renderPracticeResult(set);
    await refreshPracticePatterns();
    state.practiceLogSets = null;
    if (state.practiceLogOpen) await loadPracticeLog();
  } catch (error) {
    toast(error.message);
    out.replaceChildren(el('p', 'text-sm text-red-600', error.message));
    setPracticeStage('pick');
  } finally {
    state.practiceBusy = false;
    qs('#countSelect').disabled = false;
    syncPracticeBar();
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

qs('#btnSpeakAll').addEventListener('click', () => {
  if (speech.available === false) {
    toast(REASONS.tts_unavailable);
    return;
  }
  speakAll(state.steps, qs('#btnSpeakAll'));
});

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
qs('#categorySelect').addEventListener('change', handleNamingCategoryChange);
qs('#btnAddCategory').addEventListener('click', toggleNewCategoryRow);
qs('#btnCreateCategory').addEventListener('click', createNamingCategory);
qs('#patternInput').addEventListener('input', updateNamingStatus);
qs('#newCategoryInput').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    createNamingCategory();
  }
});

qs('#btnGenerate').addEventListener('click', generatePractice);
qs('#btnClearPracticeSelection').addEventListener('click', () => {
  state.selectedPatternIds.clear();
  refreshPracticeSelectionView();
});
qs('#btnPracticeLog').addEventListener('click', () =>
  setPracticeLogOpen(!state.practiceLogOpen),
);
qs('#btnParentReport').addEventListener('click', () =>
  setParentReportOpen(!state.reportOpen),
);
qs('#practiceSearch').addEventListener('input', (event) => {
  state.practiceQuery = event.target.value.trim();
  renderPracticeTopics();
  renderPracticeList();
});
qs('#practiceSort').addEventListener('change', (event) => {
  state.practiceSort = event.target.value;
  renderPracticeList();
});
qs('#countSelect').addEventListener('change', syncPracticeBar);
window.addEventListener('afterprint', () => {
  qs('#printSheet')?.replaceChildren();
});

qs('#btnImport').addEventListener('click', () => qs('#bundleInput').click());
qs('#btnImportHistory').addEventListener('click', showImportHistory);
qs('#btnBackLibrary').addEventListener('click', () => loadLibrary());
qs('#btnPatternMap').addEventListener('click', showPatternMap);
qs('#homeStarIcon').appendChild(starIcon(true));
qs('#btnHomePatternMap').addEventListener('click', () => {
  openPanel('library');
  showPatternMap();
});
qs('#btnBackFromMap').addEventListener('click', () => loadLibrary());
qs('#starCelebration').addEventListener('click', closeStarCelebration);
qs('#btnCancelRevert').addEventListener('click', closeRevertConfirm);
qs('#btnConfirmRevert').addEventListener('click', confirmRevert);
qs('#revertConfirm').addEventListener('click', (event) => {
  if (event.target === event.currentTarget) closeRevertConfirm();
});
qs('#bundleInput').addEventListener('change', (event) => {
  const input = event.target;
  const file = input.files && input.files[0];
  input.value = '';
  if (!file) return;
  const ok = window.confirm(
    `匯入「${file.name}」？已經存在的題目會跳過，新的題目會加進題庫。`,
  );
  if (ok) importBundle(file);
});

if (!inlineCameraAvailable()) showCameraFallback();
qs('#hostBadge').textContent = location.host;

ensureSpeech();
loadStats();
loadHomeStars();
checkHealth();
