function esc(text) {
  const el = document.createElement("span");
  el.textContent = text ?? "";
  return el.innerHTML;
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
let exampleShown = false;
let selOpt = null, conf = null, chatLoadedFor = "";

/* ---------------- router ---------------- */
function route() {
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
  refreshDueBadge();
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
$("#student").addEventListener("change", () => { chatLoadedFor = ""; route(); });

/* ---------------- status / offline diagnosis ---------------- */
async function loadStatus() {
  const pill = $("#statusPill");
  try {
    const s = await api("/api/status");
    if (s.llm_enabled) {
      pill.textContent = "AI 老师：在线（" + s.llm_model + "）";
      pill.className = "statuspill on";
      $("#chatDiag").style.display = "none";
    } else {
      pill.textContent = "AI 老师：离线模式";
      pill.className = "statuspill off";
      const d = $("#chatDiag");
      d.style.display = "block";
      d.textContent = "当前使用离线引导。检索依据不足时会明确说明，问题仍可记入疑问仓。";
    }
  } catch (e) { pill.textContent = "AI 老师：状态未知"; }
}

/* ---------------- course page ---------------- */
async function loadCourse() {
  if (!courseData) {
    courseData = await api("/api/course");
    $("#courseTitle").textContent = courseData.title || "三极管放大电路";
    concepts = {}; courseData.concepts.forEach(c => concepts[c.id] = c);
  }
  const who = student(), id = encodeURIComponent(who);
  const [data, prof, reviews] = await Promise.all([
    api("/api/framework/" + id), api("/api/profile/" + id), api("/api/reviews/" + id)
  ]);
  if (who !== student()) return;
  nodeCatalog = data.nodes;
  renderFramework(data, prof.recommendation, reviews);
}

/* ---------------- study page ---------------- */
async function startStudy(conceptId, focus) {
  const who = student();
  const c = concepts[conceptId];
  locateQuestion({node_id: focus});
  if (!c) { location.hash = "#/course"; return; }
  $("#studyGoal").hidden = false;
  $("#studyTitle").textContent = c.title;
  $("#studyGoal").textContent = "先判断，再练习。进入测验后独立作答，中途问老师会标记为有帮助。";
  $("#studyMark").replaceChildren();
  $("#qcard").innerHTML = "<p class=\"empty\">正在准备题目…</p>";
  const res = await post("/api/sessions", { student: student(), concept_id: conceptId, focus });
  if (who !== student() || !location.hash.startsWith("#/study/" + conceptId)) return;
  sessionId = res.session.id;
  exampleShown = false;
  curStage = res.stage || "diagnose";
  introThen(res);
}
function introThen(res) {
  stageUI(curStage, false);
  $("#qcard").innerHTML = "<p style=\"line-height:1.8;font-size:15px\">" + res.message + "</p>" +
    "<div class=\"row\"><button class=\"btn\" id=\"beginBtn\">开始第一题 →</button></div>";
  $("#beginBtn").onclick = () => showQuestion(res.question, curStage);
}
function stageUI(stage, done) {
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
    $("#qcard").scrollIntoView({block: "start"});
    return;
  }
  curQ = q; curStage = stage || curStage; selOpt = null; conf = null;
  stageUI(curStage, false);
  if (!q) { showDone(null); return; }
  $("#studyGoal").hidden = curStage === "test";
  let html = "<div class='prompt'>" + esc(q.context || "") + esc(q.prompt) + "</div>";
  if (q.work) html += "<label>演算记录 · " + esc(q.work) +
    "<input class='numin' id='work' type='number' step='any' required></label>";
  html += "<div class=\"conflabel\">答题前先估一下把握（会被记录，用来抓“自以为会”）：</div><div class=\"confseg\">" +
    [1, 2, 3, 4, 5].map(n => "<button data-c=\"" + n + "\" onclick=\"pickConf(" + n + ")\">" + n + "</button>").join("") + "</div>";
  if (q.type === "mcq") {
    html += q.options.map((o, i) => "<button class=\"opt\" data-i=\"" + i + "\" onclick=\"pickOpt(" + i + ")\">" + "ABCDEFGH"[i] + ". " + o + "</button>").join("");
    html += "<div class=\"row\"><button class=\"btn\" id=\"submitBtn\" onclick=\"submitMCQ()\">提交答案</button>";
  } else if (q.type === "numeric") {
    html += "<input class=\"numin\" id=\"numin\" type=\"number\" step=\"any\" placeholder=\"输入数值" + (q.unit ? "（单位：" + q.unit + "）" : "") + "\">";
    html += "<div class=\"row\"><button class=\"btn\" id=\"submitBtn\" onclick=\"submitText()\">提交答案</button>";
  } else {
    html += "<textarea class=\"txtin\" id=\"txtin\" placeholder=\"用自己的话写清楚因果，老师会按要点点评\"></textarea>";
    html += "<div class=\"row\"><button class=\"btn\" id=\"submitBtn\" onclick=\"submitText()\">提交答案</button>";
  }
  if (curStage !== "test") html += "<button class=\"hintlink\" onclick=\"getHint()\">💡 看提示（会被记录）</button>";
  else html += "<span class=\"chip review\">独立测验 · 无提示</span>";
  html += "</div><div class=\"feedback\" id=\"fb\"></div>";
  $("#qcard").innerHTML = html;
  $("#qcard").scrollIntoView({block: "start"});
}
function pickConf(n) { conf = n; document.querySelectorAll(".confseg button").forEach(b => b.classList.toggle("sel", +b.dataset.c === n)); }
function pickOpt(i) { selOpt = i; document.querySelectorAll(".opt").forEach(b => b.classList.toggle("sel", +b.dataset.i === i)); }
async function getHint() {
  try {
    const d = await post("/api/sessions/" + sessionId + "/hint", {});
    const fb = $("#fb");
    fb.className = "feedback ok";
    fb.innerHTML = "<div class=\"fb-title\">💡 提示 " + d.hint_level + "</div>" + d.hint + (d.demonstration ? "\n\n示范：" + d.demonstration : "");
  } catch (e) {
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
  const btn = $("#submitBtn"); if (btn) btn.disabled = true;
  let d;
  try { d = await post("/api/sessions/" + sessionId + "/answer", body); }
  catch (e) { if (btn) btn.disabled = false; return alert("提交失败，请重试"); }
  if (sessionId !== submitted || !btn?.isConnected) return;
  const fb = $("#fb");
  fb.className = "feedback " + (d.correct ? "ok" : "bad");
  document.querySelectorAll("#qcard button").forEach(b => b.disabled = true);
  let html = "<div class=\"fb-title\">" + (d.correct ? "✅ 答对了" : "❌ 这次没对") + "</div>" + (d.feedback || "");
  if (!d.correct && d.node_id) html += "\n已记入疑问仓 · " + esc(nodeName(d.node_id));
  if (d.judge_feedback) html += "\n\n老师点评：" + esc(d.judge_feedback);
  if (d.explanation) html += "\n\n解析：" + d.explanation;
  if (d.calibration) html += "\n\n" + d.calibration;
  if (d.demonstration) html += "\n\n示范讲解：" + d.demonstration;
  if (d.question) html += "<div class=\"row\"><button class=\"btn\" id=\"nextBtn\">继续 →</button></div>";
  fb.innerHTML = html;
  if (d.question) {
    const nq = d.question, ns = d.next_stage || curStage;
    $("#nextBtn").onclick = () => showQuestion(nq, ns);
  } else if (d.mastery) {
    showDone(d.mastery, d);
  }
}
function showDone(mastery, result = {}) {
  stageUI("test", true);
  studyMark(curQ);
  const labels = { mastered: "本站独立测验通过", passed_with_help: "本轮练习通过", needs_review: "🔴 需要复习" };
  $("#qcard").innerHTML = "<div class=\"done-panel\"><div class=\"big\">" + (labels[mastery] || "本轮完成") + "</div>" +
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
async function loadChat() {
  await populateChat();
  if (chatLoadedFor === student()) return;
  chatLoadedFor = student();
  const box = $("#chatlog"); box.innerHTML = "";
  try {
    const h = await api("/api/chat/" + encodeURIComponent(student()));
    if (!h.messages.length) addMsg("ai", "我是你的现电老师。哪里不懂直接问，我不会直接报答案，会带着你一步步想明白。");
    h.messages.forEach(m => addMsg(m.role === "user" ? "me" : "ai", m.content));
  } catch (e) { addMsg("ai", "我是你的现电老师。哪里不懂都可以问我。"); }
  box.scrollTop = box.scrollHeight;
}
function addMsg(who, text) {
  const d = document.createElement("div");
  d.className = "msg " + who; d.textContent = text;
  $("#chatlog").appendChild(d); $("#chatlog").scrollTop = 1e9;
}
async function sendChat() {
  const who = student();
  const inp = $("#chatin"); const text = inp.value.trim(); if (!text) return;
  addMsg("me", text); inp.value = "";
  $("#chatsend").disabled = true;
  try {
    const d = await post("/api/chat", { student: student(), message: text, node_id: $("#chatTarget").value || null });
    if (who !== student()) { $("#chatsend").disabled = false; return; }
    let extra = d.mode === "offline" ? "\n（当前是离线模板引导；页面顶部有离线原因自检）" : "";
    if ((d.sources || []).length) {
      extra += "\n\n📚 本次回答依据：" + d.sources.map((s, i) => "[" + (i + 1) + "] " + s.source).join("；");
    }
    if (d.test_assisted) extra += "\n测验期间问老师，本轮已标记为有帮助。";
    addMsg("ai", d.reply + extra + (d.saved_node ? "\n已记入疑问仓 · " + nodeName(d.saved_node) : "\n还未归类，可在下方指定子点。"));
    if (!d.saved_node) offerCapture(text);
    refreshNodes();
  } catch (e) { addMsg("ai", "网络有点问题，等下再问我一次。"); }
  $("#chatsend").disabled = false;
  loadStatus();
}
$("#chatsend").addEventListener("click", sendChat);
$("#chatin").addEventListener("keydown", e => { if (e.key === "Enter") sendChat(); });

/* ---------------- profile page ---------------- */
/* ---------------- review ---------------- */
function fmtDue(ts) {
  const d = new Date(ts * 1000);
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" +
    String(d.getDate()).padStart(2, "0");
}

async function loadReview() {
  const r = await api("/api/reviews/" + encodeURIComponent(student()));
  const badge = $("#dueBadge");
  if (badge) badge.textContent = r.due.length ? "（" + r.due.length + "）" : "";
  let html = "<div class=\"pcard\"><h3>⏰ 到期该复测了</h3>" + (r.due.length
    ? "<ul>" + r.due.map(x => "<li>" + esc(x.title) + "（到期 " + fmtDue(x.due) + "）—— <a href=\"#/study/" +
      x.concept_id + "\">现在复测</a></li>").join("") + "</ul>"
    : "<p class=\"empty\">现在没有到期项。学完的知识点会在遗忘前自动出现在这里。</p>") + "</div>";
  html += "<div class=\"pcard\"><h3>🗓 排队中</h3>" + (r.upcoming.length
    ? "<ul>" + r.upcoming.map(x => "<li>" + esc(x.title) + "：下次 " + fmtDue(x.due) + "</li>").join("") + "</ul>"
    : "<p class=\"empty\">还没有排期，先去课程页学完一节。</p>") + "</div>";
  $("#reviewBody").innerHTML = html;
}

async function loadProfile() {
  const p = await api("/api/profile/" + encodeURIComponent(student()));
  const state = { mastered: "本站测验通过", passed_with_help: "本轮练习通过", needs_review: "🔴 待复习" };
  const entries = Object.entries(p.mastery || {});
  let html = "<div class=\"pcard\"><h3>📊 掌握情况</h3>" + (entries.length
    ? "<ul>" + entries.map(([cid, m]) => "<li>" + ((concepts[cid] || {}).title || cid) + "：" + (state[m.status] || m.status) +
      "（测验全对：" + (m.evidence.test_all_correct ? "是" : "否") + "，用提示 " + m.evidence.hints_used + " 次）</li>").join("") + "</ul>"
    : "<p class=\"empty\">还没有完成过任何知识点，先去课程页走完一节。</p>") + "</div>";
  html += "<div class=\"pcard\"><h3>⚠️ 你反复出现的误区</h3>" + ((p.misconceptions || []).length
    ? "<ul>" + p.misconceptions.map(m => "<li>出现 " + m.count + " 次：" + m.text + "</li>").join("") + "</ul>"
    : "<p class=\"empty\">暂时没有记录到反复误区，继续保持。</p>") + "</div>";
  html += "<div class=\"pcard\"><h3>🎯 下一步建议</h3><p>" + ((p.recommendation || {}).reason || "") +
    ((p.recommendation || {}).concept_id ? " —— <a href=\"#/study/" + p.recommendation.concept_id + "\">现在就去</a>" : "") + "</p></div>";
  if ((p.hardest_questions || []).length) {
    html += "<div class=\"pcard\"><h3>📐 大家觉得最难的题（作答数据标定）</h3><p>你的当前水平分：" +
      p.student_rating + "（与题目同尺对比，答对难题涨得多）</p><ul>" +
      p.hardest_questions.map(q => "<li>难度 " + q.rating + "（" + q.attempts + " 次作答）：" + esc(q.title) + "</li>").join("") + "</ul></div>";
  }
  $("#profileBody").innerHTML = html;
}

async function refreshDueBadge() {
  try {
    const r = await api("/api/reviews/" + encodeURIComponent(student()));
    const badge = $("#dueBadge");
    if (badge) badge.textContent = r.due.length ? "（" + r.due.length + "）" : "";
  } catch (e) { /* badge is decorative */ }
}

/* ---------------- boot ---------------- */
(async () => {
  await Promise.all([loadStatus(), loadCourse()]);
  if (!location.hash || location.hash.startsWith("#/course")) {
    $("#view-course").classList.add("active");
    $('[data-nav="course"]').classList.add("active");
    refreshDueBadge();
    refreshNodes();
  } else route();
})();
