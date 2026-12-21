function esc(text) {
  const el = document.createElement("span");
  el.textContent = text ?? "";
  return el.innerHTML;
}
// Keep short device parameters together on narrow screens. Escape before adding markup.
function promptText(value) {
  return esc(value).replace(/[a-zA-Zβπ]{1,5} *= *[+−-]?\d+(?:\.\d+)?(?: *[kμm]?[ΩAV])?/gu,
    term => '<span class="parameter">' + term + '</span>');
}
/* Guided Learning Agent — multi-page UI (hash routing).
   Pages: #/course  #/study/<conceptId>  #/chat  #/profile
   API shapes follow app/tutor.py: sessions return {session, question, stage};
   answers return {correct, feedback, explanation, question?, next_stage?, mastery?}. */
const $ = (s) => document.querySelector(s);
const student = () => $("#student").value.trim() || "ark";
async function api(path, opts) {
  const res = await fetch(path, opts);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });

let courseData = null, concepts = {}, sessionId = null, curQ = null, curStage = "diagnose";
let exampleShown = false, conversation = null, chatRequest = null;
let selOpt = null, conf = null, chatLoadedFor = "", chatVersion = 0, assistantRole = null;

/* ---------------- router ---------------- */
function route() {
  window.studyPace?.invalidate();
  const h = location.hash || "#/course";
  const parts = h.replace("#/", "").split("/");
  const page = parts[0], param = parts[1];
  document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
  document.querySelectorAll("[data-nav]").forEach(a =>
    a.classList.toggle("active", a.dataset.nav === page || (page === "study" && a.dataset.nav === "course")));
  if (page === "study" && param) { $("#view-study").classList.add("active"); startStudy(param, parts[2]); }
  else if (page === "doubts") { $("#view-doubts").classList.add("active"); loadDoubts(); }
  else if (page === "chat") { $("#view-chat").classList.add("active"); loadChat(); }
  else if (page === "review") { $("#view-review").classList.add("active"); loadReview(); }
  else if (page === "profile") { $("#view-profile").classList.add("active"); loadProfile(); }
  else { $("#view-course").classList.add("active"); loadCourse(); }
  if (!["chat", "doubts"].includes(page)) refreshNodes();
  document.querySelectorAll("[data-nav]").forEach(a => {
    if (a.classList.contains("active")) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  });
  refreshDueBadge();
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
function closeAccount() { $(".account").open = false; }
$("#student").addEventListener("change", () => {
  $("#avatar").textContent = student().slice(0,1).toUpperCase();
  chatLoadedFor = "";
  chatVersion++;
  // A previous learner's framework must not stay actionable while the
  // replacement request is in flight.
  $("#conceptGrid").replaceChildren();
  $("#expandAll").disabled = true;
  window.assistantPanel?.reset();
  window.libraryPanel?.reset();
  window.doubtNotebook?.reset();
  window.reviewClock?.load();
  conversation = null;
  chatRequest?.abort();
  $("#chatlog").replaceChildren();
  $("#chatin").value = "";
  $("#chatsend").disabled = false;
  route();
});
$("#saveName").onclick = closeAccount;
$("#student").addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.isComposing) { e.target.blur(); closeAccount(); }
});
document.addEventListener("click", e => { if (!e.target.closest(".account")) closeAccount(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") closeAccount(); });
$("#markButton").onclick = () => {
  const block = $("#newMark");
  block.hidden = !block.hidden;
  $("#markButton").setAttribute("aria-expanded", String(!block.hidden));
  $("#markButton").innerHTML = block.hidden ? icon("plus") + "记一条" : icon("close") + "取消";
  if (!block.hidden) block.querySelector("select")?.focus();
};

/* ---------------- status / offline diagnosis ---------------- */
let statusTimer, serverChatHelp = false, statusVersion = 0;
async function loadStatus() {
  clearTimeout(statusTimer);
  const version = ++statusVersion;
  const pill = $("#statusPill");
  try {
    const s = await api("/api/status");
    if (version !== statusVersion) return;
    assistantRole = s.assistant || null;
    serverChatHelp = s.chat_help === true;
    const guest = Number.isInteger(s.guest_remaining);
    $("#chatin").maxLength = guest ? 800 : 2000;
    const ready = s.teacher_model && s.index_present && (!guest || s.guest_remaining > 0);
    pill.textContent = guest && s.guest_remaining === 0 ? "离线辅导" : s.teacher_model
      ? s.teacher_model + (s.index_present ? (s.teacher_verified ? " · 已验证" : " · 已配置") : " · 待建索引")
      : "离线辅导";
    pill.className = ready ? "statuspill on" : "statuspill off";
    const diag = $("#chatDiag");
    diag.style.display = "block";
    diag.textContent = !s.index_present
      ? "课程索引尚未就绪，仍可问使用方法或记录疑问。"
      : guest ? (s.guest_remaining ? "访客共享剩余 " + s.guest_remaining + " 次。课程提问会将近期对话、学习摘要和课程依据发送给 DeepSeek，请勿填写隐私信息。" : "本次分享的 20 次模型调用已用完，仍可查看课程提示和记录疑问。")
      : s.teacher_verified ? "个人版 · 课程提问会将近期对话、学习摘要和课程依据发送给 DeepSeek，按用量计费。"
      : s.teacher_model ? "先查课程资料，再根据出处回答。" : "未连接大模型，可查阅课程提示并记录疑问。";
    window.assistantPanel?.configure(s);
    if (!s.index_present && s.teacher_model && location.hash === "#/chat") {
      statusTimer = setTimeout(loadStatus, 15000);
    }
    if (location.hostname === "127.0.0.1" && location.port === "8000" && !s.teacher_model) {
      diag.textContent = "此页为离线课堂。";
      const link = document.createElement("a");
      link.href = "http://127.0.0.1:8016/#/chat";
      link.textContent = "打开本机 DeepSeek 个人版 ↗";
      diag.append(link);
    }
  } catch (e) {
    if (version !== statusVersion) return;
    pill.textContent = "老师连接状态未知";
    if (assistantRole) $("#chatDiag").textContent = "暂时无法确认服务状态或剩余额度。";
  }
}

/* ---------------- course page ---------------- */
async function loadCourse() {
  if (!courseData) {
    courseData = await api("/api/course");
    $("#courseTitle").textContent = courseData.title.replace(/^现电 · /, "");
    concepts = {}; courseData.concepts.forEach(c => concepts[c.id] = c);
  }
  const who = student(), id = encodeURIComponent(who);
  const [data, prof, reviews] = await Promise.all([
    api("/api/framework/" + id), api("/api/profile/" + id), api("/api/reviews/" + id)
  ]);
  if (who !== student()) return;
  nodeCatalog = data.nodes;
  renderFramework(data, prof.recommendation, reviews);
  window.studyPace?.paused();
  $("#expandAll").disabled = false;
}

/* ---------------- study page ---------------- */
async function startStudy(conceptId, focus) {
  const who = student();
  const c = concepts[conceptId];
  locateQuestion({node_id: focus});
  if (!c) { location.hash = "#/course"; return; }
  $("#studyGoal").hidden = true;
  $("#studyTitle").textContent = c.title;
  $("#studyGoal").textContent = "";
  $("#studyMark").replaceChildren();
  $("#qcard").innerHTML = "<p class=\"empty\">正在准备题目…</p>";
  if (window.studyPace) return window.studyPace.start(conceptId, focus);
  const res = await post("/api/sessions", { student: student(), concept_id: conceptId, focus });
  if (who !== student() || !location.hash.startsWith("#/study/" + conceptId)) return;
  sessionId = res.session.id;
  exampleShown = false;
  curStage = res.stage || "diagnose";
  showQuestion(res.question, curStage);
}
function stageUI(stage, done) {
  if (window.studyPace) return window.studyPace.setStage(stage, done);
  const order = ["diagnose", "guided", "test"];
  document.querySelectorAll("#stageSteps span").forEach(sp => {
    sp.className = done ? "done" : (sp.dataset.stage === stage ? "now" : (order.indexOf(sp.dataset.stage) < order.indexOf(stage) ? "done" : ""));
  });
}
function showQuestion(q, stage) {
  locateQuestion(q);
  studyMark(q);
  if (q?.example === "load-line" && !exampleShown && stage === "guided") {
    exampleShown = true;
    stageUI("guided", false);
    $("#studyGoal").hidden = true;
    loadLineExample(() => showQuestion(q, stage));
    if (window.scrollY > 180) $("#view-study").scrollIntoView({block: "start"});
    return;
  }
  curQ = q; curStage = stage || curStage; selOpt = null; conf = null;
  stageUI(curStage, false);
  if (!q) { showDone(null); return; }
  $("#studyGoal").hidden = true;
  let html = "<div class='prompt'>" + promptText(q.context) + promptText(q.prompt) + "</div>";
  if (q.work) html += "<label>演算记录 · " + esc(q.work) +
    "<input class='numin' id='work' type='number' step='any' required></label>";
  const confidence = `<details class="confChoice"><summary>有多大把握？（选填）</summary>
    <div class="confseg">${[1,2,3,4,5].map(n =>
    `<button data-c="${n}" aria-pressed="false" onclick="pickConf(${n})">${n}</button>`).join("")}</div></details>`;
  if (q.type === "mcq") {
    html += q.options.map((o, i) =>
      `<button class="opt" aria-pressed="false" data-i="${i}" onclick="pickOpt(${i})">
         <span class="optionKey">${"ABCDEFGH"[i]}</span><span>${esc(o)}</span>${icon("selected",18)}
       </button>`).join("");
    html += confidence + "<div class=\"row\"><button class=\"btn\" id=\"submitBtn\" onclick=\"submitMCQ()\">提交答案</button>";
  } else if (q.type === "numeric") {
    html += "<input class=\"numin\" aria-label=\"数值答案\" id=\"numin\" type=\"number\" step=\"any\" placeholder=\"输入数值" + (q.unit ? "（单位：" + q.unit + "）" : "") + "\">";
    html += confidence + "<div class=\"row\"><button class=\"btn\" id=\"submitBtn\" onclick=\"submitText()\">提交答案</button>";
  } else {
    html += "<textarea class=\"txtin\" aria-label=\"解释答案\" id=\"txtin\" placeholder=\"用自己的话写清楚因果，老师会按要点点评\"></textarea>";
    html += confidence + "<div class=\"row\"><button class=\"btn\" id=\"submitBtn\" onclick=\"submitText()\">提交答案</button>";
  }
  if (curStage !== "test") html += "<button class=\"hintlink\" onclick=\"getHint()\">" + icon("hint",17) + " 看提示</button>";
  else html += "<span class=\"chip review\">测验仅计首答，问老师或查笔记计帮助</span>";
  html += "</div><div class=\"feedback\" id=\"fb\"></div>";
  $("#qcard").innerHTML = html;
  if (window.scrollY > 180) $("#view-study").scrollIntoView({block: "start"});
}
function pickConf(n) { conf = n; document.querySelectorAll(".confseg button").forEach(b => { b.classList.toggle("sel", +b.dataset.c === n); b.setAttribute("aria-pressed", String(+b.dataset.c === n)); }); }
function pickOpt(i) { selOpt = i; document.querySelectorAll("#qcard .opt").forEach(b => { b.classList.toggle("sel", +b.dataset.i === i); b.setAttribute("aria-pressed", String(+b.dataset.i === i)); }); }
async function getHint() {
  const asked = sessionId, question = curQ;
  try {
    const d = await post("/api/sessions/" + sessionId + "/hint", {});
    if (asked !== sessionId || question !== curQ || !$("#fb") || $("#submitBtn")?.disabled) return;
    const fb = $("#fb");
    fb.className = "feedback ok";
    fb.innerHTML = "<div class=\"fb-title\">提示 " + d.hint_level + "</div>" + d.hint + (d.demonstration ? "\n\n示范：" + d.demonstration : "");
  } catch (e) {
    if (asked !== sessionId || question !== curQ || !$("#fb") || $("#submitBtn")?.disabled) return;
    const fb = $("#fb"); fb.className = "feedback bad"; fb.textContent = "这一步不能使用提示。";
  }
}
function submitMCQ() { if (selOpt === null) return alert("先选一个选项"); doSubmit({ option_index: selOpt }); }
function submitText() {
  if (curQ.type === "numeric") {
    const v = parseFloat($("#numin").value);
    if (Number.isNaN(v)) return alert("先填一个数值");
    doSubmit({ value: v });
  } else {
    const t = $("#txtin").value.trim();
    if (!t) return alert("先写下你的理解，写错也没关系");
    doSubmit({ text: t });
  }
}
async function doSubmit(body) {
  body.question_id = curQ.id;
  if (curQ.work) {
    if (!Number.isFinite($("#work").valueAsNumber)) return alert("请先填写演算记录");
    body.work = $("#work").valueAsNumber;
  }
  if (conf) body.confidence = conf;
  const submitted = sessionId;
  window.studyPace?.lock(true);
  const btn = $("#submitBtn"); if (btn) btn.disabled = true;
  let d;
  try { d = await post("/api/sessions/" + sessionId + "/answer", body); }
  catch (e) {
    if (sessionId !== submitted || !btn?.isConnected) return;
    window.studyPace?.lock(false);
    btn.disabled = false;
    return alert("提交失败，请重试");
  }
  if (sessionId !== submitted || !btn?.isConnected) return;
  const fb = $("#fb");
  fb.className = "feedback " + (d.correct ? "ok" : "bad");
  document.querySelectorAll("#qcard button").forEach(b => b.disabled = true);
  const choice = $("#qcard .opt.sel");
  if (choice) {
    choice.classList.add(d.correct ? "right" : "wrong");
    choice.querySelector(".icon")?.remove();
    choice.insertAdjacentHTML("beforeend", icon(d.correct ? "circle" : "incorrect", 23));
  }
  fb.setAttribute("role", "status");
  let html = resultMark(d.correct) + esc(d.feedback);
  if (!d.correct && d.node_id) html += "\n已记入疑问仓 · " + esc(nodeName(d.node_id));
  if (d.judge_feedback) html += "\n\n老师点评：" + esc(d.judge_feedback);
  if (d.explanation && !d.demonstration) html += "\n\n解析：" + d.explanation;
  if (d.calibration) html += "\n\n" + d.calibration;
  if (d.demonstration) html += "\n\n示范讲解：" + d.demonstration;
  if (d.question && !window.studyPace) html += "<div class=\"row\"><button class=\"btn\" id=\"nextBtn\">继续 →</button></div>";
  fb.innerHTML = html;
  window.studyPace?.answered(d, fb);
  fb.scrollIntoView({block:"nearest"});
  if (d.question && !window.studyPace) {
    const nq = d.question, ns = d.next_stage || curStage;
    $("#nextBtn").onclick = () => showQuestion(nq, ns);
  } else if (d.mastery) {
    showDone(d.mastery, d);
  }
}
function resultMark(correct) {
  return `<div class="fb-title resultMark ${correct ? "right" : "wrong"}">${icon(correct ? "circle" : "incorrect", 28)}${correct ? "答对了" : "答错了，再看这一步"}</div>`;
}
function showDone(mastery, result = {}) {
  stageUI("test", true);
  studyMark(curQ);
  const labels = { mastered: "本站独立测验通过", passed_with_help: "本轮练习通过", needs_review: "需要复习" };
  $("#qcard").innerHTML = "<div class=\"done-panel\">" + (typeof result.correct === "boolean" ? resultMark(result.correct) : "") + "<div class=\"big\">" + (labels[mastery] || "本轮完成") + "</div>" +
    "<p>" + esc(result.feedback || "") + "</p>" +
    (result.nodes?.region ? "<p class='nodeResult'>NPN 工作区 · " +
      (result.nodes.region.status === "mastered" ? "判区与演算均有独立证据" :
       result.nodes.region.status === "needs_review" ? "需复习，检查电压差的方向和判区" :
       "待补证，需新的无提示首答") + "</p>" : "") +
    (result.solutions || []).map(x => "<p>" + esc(x) + "</p>").join("") +
    "<div class=\"row\" style=\"justify-content:center\"><button class=\"btn\" onclick=\"location.hash='#/course'\">返回课程</button>" +
    "<a class='btn ghost' href='#/doubts'>查看疑问仓</a><a class='btn ghost' href='#/chat'>去问老师</a></div></div>";
  refreshNodes();
}

/* ---------------- chat page ---------------- */
// Only exact non-course requests qualify. A greeting followed by a subject
// question still needs the normal retrieval and assessment checks.
const helpTopics = api("/static/chat-help.json").then(items =>
  items.map(item => ({...item, pattern: new RegExp("^(?:" + item.match + ")$", "u")}))).catch(() => []);

function chatHelp(items, text) {
  if (text.length > 80) return null;
  const value = text.normalize("NFKC").toLowerCase().replace(/您/gu, "你").replace(/[\s,。.!?、~…:;]+/gu, "");
  const short = value.replace(/^(?:老师)?(?:(?:你好|哈喽|嗨|hello|hi)[呀啊]?)?(?:老师)?(?:请问(?:一下)?|麻烦问一下)?/u, "");
  for (const phrase of [value, short]) {
    const plain = phrase.replace(/[呀啊呢嘛啦哦哇]+$/u, "");
    const found = items.find(item => item.pattern.test(phrase) || item.pattern.test(plain));
    if (found) return found;
  }
  return null;
}

function suggestQuestions() {
  const group = document.createElement("div");
  group.className = "starterQuestions";
  const starters = assistantRole ? [
    ["review", "", "我上次学到哪了？"],
    ["transistor", "region", "怎么判断 NPN 三极管的工作区？"],
    ["memory", "", "以后先举例子，再讲公式。"]
  ] : [
    ["bias", "stability", "为什么 Re 能稳定静态工作点？"],
    ["transistor", "region", "怎么判断 NPN 三极管的工作区？"],
    ["gain", "gain", "为什么共射放大电路会反相？"]
  ];
  for (const [symbol, node, question] of starters) {
    const button = document.createElement("button");
    button.innerHTML = icon(symbol, 19) + esc(question);
    button.onclick = () => {
      $("#chatTarget").value = node;
      $("#chatin").value = question;
      $("#chatin").focus();
    };
    group.append(button);
  }
  $("#chatlog").append(group);
}

async function loadChat() {
  const who = student();
  loadStatus();
  if (chatLoadedFor === who) return;
  const version = ++chatVersion;
  const box = $("#chatlog");
  box.replaceChildren();
  box.setAttribute("role", "log");
  $("#chatsend").disabled = true;
  window.assistantPanel?.chatting(true);
  try {
    const [, h] = await Promise.all([populateChat(), api("/api/chat/" + encodeURIComponent(who))]);
    if (version !== chatVersion || who !== student()) return;
    conversation = h.conversation ?? null;
    chatLoadedFor = who;
    if (!h.messages.length) {
      addMsg("ai", assistantRole
        ? "今天想从哪里开始？可以接着上次的疑问，也可以告诉我你喜欢怎么学。"
        : "你卡在哪一步？可以先挑一个问题，改好后再发送。");
      suggestQuestions();
    }
    let prompt = "";
    for (const m of h.messages) {
      if (m.role === "user") prompt = m.content;
      if (m.role === "assistant" && m.mode) showTeacherReply({...m, reply:m.content}, prompt, true);
      else addMsg(m.role === "user" ? "me" : "ai", m.content);
    }
  } catch {
    if (version === chatVersion && who === student()) addMsg("ai", "暂时读不到对话记录，请刷新再试。");
  } finally {
    if (version === chatVersion && who === student()) {
      $("#chatsend").disabled = false;
      window.assistantPanel?.chatting(false);
      box.scrollTop = box.scrollHeight;
    }
  }
}
function addMsg(who, text) {
  const d = document.createElement("div");
  d.className = "msg " + who; d.textContent = text;
  $("#chatlog").appendChild(d); $("#chatlog").scrollTop = 1e9;
  return d;
}
function showTeacherReply(d, text, history = false) {
  const answer = addMsg("ai", d.reply);
  if (d.reason === "quota") answer.append("\n本次访客额度已用完。");
  if (d.test_assisted) answer.append("\n测验期间问老师，本轮已标记为有帮助。");
  if (d.mode === "help") {
    answer.classList.add("helpReply");
    if (d.link === "course" || d.link === "doubts") {
      const link = document.createElement("a");
      link.className = "savedQuestion";
      link.href = "#/" + d.link;
      link.innerHTML = icon(d.link, 17) + (d.link === "course" ? " 查看课程目录" : " 打开疑问仓") + " →";
      answer.append(link);
    }
    $("#chatlog").scrollTop = 1e9;
    return;
  }
  const academic = !d.intent || d.intent === "course" || d.intent === "mistake";
  if (assistantRole) {
    const source = document.createElement("small");
    source.className = "replyOrigin";
    source.textContent = d.mode === "dialogue" ? "DeepSeek" : d.mode === "llm" ? "DeepSeek · 课程讲解" :
      d.mode === "local" ? "本地助手" : "本地课程提示";
    answer.append(source);
    window.libraryPanel?.bookmark(answer, text, d.reply, d.sources);
    if (!history) for (const change of d.memory_changes || []) {
      const button = document.createElement("button");
      button.className = "memoryChange";
      button.type = "button";
      button.innerHTML = icon("memory", 16);
      button.append(change);
      button.onclick = () => window.assistantPanel?.open();
      answer.append(button);
    }
    if (d.recalled_note) {
      const note = document.createElement("p");
      note.className = "muted";
      note.textContent = "你当时记下的疑问 · " + d.recalled_note;
      answer.append(note);
    }
    const routes = {course: "查看课程目录", doubts: "打开疑问仓", review: "查看复习安排", profile: "查看学习画像"};
    if (Object.hasOwn(routes, d.link) && !(d.link === "doubts" && d.saved_node)) {
      const jump = document.createElement("a");
      jump.className = "savedQuestion";
      jump.href = "#/" + d.link + (d.link === "doubts" && d.link_node ? "/" + encodeURIComponent(d.link_node) : "");
      jump.innerHTML = icon(d.link, 16) + " " + routes[d.link] + " →";
      answer.append(jump);
    }
  }
  if (academic && d.sources?.length) {
    const sources = document.createElement("details");
    sources.className = "chatSources";
    const summary = document.createElement("summary");
    summary.textContent = "课程依据 · " + d.sources.length + " 条";
    sources.append(summary);
    d.sources.forEach((s, i) => {
      const line = document.createElement("div");
      line.textContent = "[" + (i + 1) + "] " + s.source;
      sources.append(line);
    });
    answer.append(sources);
  }
  if (d.saved_node) {
    const link = document.createElement("a");
    link.className = "savedQuestion";
    link.href = "#/doubts/" + encodeURIComponent(d.saved_node);
    link.innerHTML = icon("doubts", 16) + " 已存入疑问仓 · " + esc(nodeName(d.saved_node)) + " ↗";
    answer.append(link);
  } else if (academic && !history) {
    const fold = document.createElement("details");
    fold.className = "chatSources";
    fold.innerHTML = "<summary>选择子点，记入疑问仓</summary><div></div>";
    markForm(fold.querySelector("div"), null, null, text);
    $("#chatlog").append(fold);
  }
  $("#chatlog").scrollTop = 1e9;
}
async function sendChat() {
  const who = student(), inp = $("#chatin"), text = inp.value.trim();
  if (!text || $("#chatsend").disabled) return;
  $(".starterQuestions")?.remove();
  const version = chatVersion;
  const mine = addMsg("me", text); inp.value = "";
  $("#chatsend").disabled = true;
  window.assistantPanel?.chatting(true);
  const target = $("#chatTarget").value || null;
  let pending, waiter;
  try {
    const help = assistantRole ? null : chatHelp(await helpTopics, text);
    if (who !== student() || !mine.isConnected) return;
    // A previously launched desktop process keeps its key in memory. Until
    // its next launch, render the navigation/help card entirely in the UI.
    if (help && !serverChatHelp) {
      showTeacherReply({...help, mode: "help"}, text);
      return;
    }
    if (!help) {
      pending = addMsg("ai waiting", assistantRole ? "正在准备回复…" : "正在查课程资料…");
      const started = performance.now();
      waiter = setInterval(() => {
        const elapsed = Math.floor((performance.now() - started) / 1000);
        if (pending.isConnected && elapsed >= 5) pending.textContent = "已等待 " + elapsed + " 秒，暂时不用重复发送。";
      }, 1000);
    }
    const controller = new AbortController();
    chatRequest = controller;
    if (pending) {
      const cancel = document.createElement("button");
      cancel.type = "button";
      cancel.className = "stopWaiting";
      cancel.textContent = "停止等待";
      cancel.onclick = () => controller.abort();
      pending.after(cancel);
      controller.signal.addEventListener("abort", () => cancel.remove(), {once:true});
    }
    const d = await api("/api/chat", {method:"POST", headers:{"Content-Type":"application/json"},
      signal:controller.signal, body:JSON.stringify({student:who, message:text, node_id:help ? null : target, conversation})});
    if (who !== student() || !mine.isConnected) return;
    pending?.remove();
    showTeacherReply(d, text);
    if (assistantRole) $("#chatTarget").value = "";
    if (d.mode !== "help") {
      refreshNodes();
      loadStatus();
    }
  } catch (error) {
    if (who === student() && mine.isConnected) {
      pending?.remove();
      if (error.name === "AbortError") {
        chatLoadedFor = "";
        addMsg("ai", "已停止等待。已发出的请求可能仍会计费，稍后可到历史记录查看。");
        return;
      }
      addMsg("ai", "请求未完成，未自动重发。请先检查连接，再决定是否重试。");
      if (!inp.value) inp.value = text;
    }
  } finally {
    clearInterval(waiter);
    if (version === chatVersion) {
      chatRequest = null;
      $("#chatlog .stopWaiting")?.remove();
    }
    if (version === chatVersion && who === student()) {
      $("#chatsend").disabled = false;
      window.assistantPanel?.chatting(false);
    }
  }
}
$("#chatsend").addEventListener("click", sendChat);
$("#chatin").addEventListener("keydown", e => { if (e.key === "Enter" && !e.isComposing && !$("#chatsend").disabled) sendChat(); });

/* ---------------- profile page ---------------- */
/* ---------------- review ---------------- */
function fmtDue(ts) {
  const d = new Date(ts * 1000);
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" +
    String(d.getDate()).padStart(2, "0");
}

async function loadReview() {
  const who = student();
  const r = await api("/api/reviews/" + encodeURIComponent(who));
  if (student() !== who) return;
  window.reviewClock?.nodes();
  const badge = $("#dueBadge");
  if (badge) badge.textContent = r.due.length || "";
  function section(title, items, ready) {
    const rows = items.map(x => `<li><a href="#/study/${x.concept_id}">${esc(x.title)} ${icon("next",15)}</a>
      <small>${ready ? "已到期" : "下次复习"}　${fmtDue(x.due)}</small></li>`).join("");
    return `<div class="pcard"><h3>${icon(ready ? "review" : "course")} ${title}</h3>
      ${rows ? "<ul>" + rows + "</ul>" : '<p class="empty">' + (ready ? "今天没有到期的整站复习。" : "完成一站测验后，这里会出现下次复习时间。") + "</p>"}</div>`;
  }
  $("#reviewBody").innerHTML = section("到期复习", r.due, true) + section("接下来", r.upcoming, false);
}

async function loadProfile() {
  const id = encodeURIComponent(student());
  const [p, data] = await Promise.all([api("/api/profile/" + id), api("/api/framework/" + id)]);
  if (encodeURIComponent(student()) !== id) return;
  const entries = Object.entries(p.mastery);
  const count = data.nodes.filter(n => n.status === "mastered").length;
  const passed = entries.filter(([, m]) => m.status === "mastered").length;
  const progress = entries.map(([cid, m]) => `<li>${esc(concepts[cid]?.title || cid)}
    <small>${m.status === "mastered" ? "本站测验通过" : stateLabels[m.status]}　·　提示 ${m.evidence.hints_used ?? 0} 次</small></li>`).join("");
  const mistakes = p.misconceptions.map(m =>
    `<li>${esc(m.text)}<small>出现 ${m.count} 次</small></li>`).join("");
  const ranked = p.hardest_questions.map(q => `<li>${esc(q.title)}<small>难度 ${q.rating}　·　${q.attempts} 次作答</small></li>`).join("");
  $("#profileBody").innerHTML = `<div class="pcard"><h3>${icon("profile")} 学习进度</h3>
    <p>已掌握 ${count} / ${data.nodes.length} 个子点，已通过 ${passed} / ${courseData.concepts.length} 站测验。</p>
    ${progress ? "<details><summary>各站独立测验记录</summary><ul>" + progress + "</ul></details>" : '<a href="#/course">选择第一站</a>'}</div>
    <div class="pcard"><h3>${icon("review")} 常见误区</h3>
    ${mistakes ? "<ul>" + mistakes + "</ul>" : '<p class="empty">还没有记录到误区。</p>'}
    <a href="#/doubts">查看疑问仓 ${icon("next",16)}</a></div>
    <div class="pcard"><h3>${icon("course")} 下一步</h3><p>${esc(p.recommendation.reason)}</p>
    ${p.recommendation.concept_id ? `<a href="#/study/${p.recommendation.concept_id}">开始学习 ${icon("next",16)}</a>` : ""}</div>
    ${ranked ? `<details class="pcard"><summary>选题参考 · 水平分 ${p.student_rating}</summary>
    <p>评级只影响练习顺序，不作掌握证据。</p><ul>${ranked}</ul></details>` : ""}`;
}

async function refreshDueBadge() {
  try {
    const r = await api("/api/reviews/" + encodeURIComponent(student()));
    const badge = $("#dueBadge");
    if (badge) badge.textContent = r.due.length || "";
  } catch (e) { /* badge is decorative */ }
}

/* ---------------- boot ---------------- */
(async () => {
  window.reviewClock?.load();
  await Promise.all([loadStatus(), loadCourse()]);
  if (!location.hash || location.hash.startsWith("#/course")) {
    $("#view-course").classList.add("active");
    $('[data-nav="course"]').classList.add("active");
    $('[data-nav="course"]').setAttribute("aria-current","page");
    refreshDueBadge();
    refreshNodes();
  } else route();
})();
