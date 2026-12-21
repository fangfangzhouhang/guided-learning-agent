/* Skill-level review. All decisions and scheduling stay on the server. */
const markLabels = {question: "有疑问", forget: "怕忘", mistake: "易错", key: "关键"};
const originLabels = {manual: "自己标记", answer: "课堂错题", chat: "问老师", replay: "复现错题", legacy: "历史错题"};
let nodeCatalog = [];

const nodeName = id => nodeCatalog.find(n => n.node_id === id)?.title || id;
const when = ts => new Date(ts * 1000).toLocaleString("zh-CN", {month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit"});

async function refreshNodes() {
  const who = student();
  const data = await api("/api/doubts/" + encodeURIComponent(who));
  if (student() !== who) return null;
  nodeCatalog = data.nodes;
  const count = data.cards.filter(c => c.ready).length;
  $("#nodeBadge").textContent = count || "";
  return data;
}

function nodeOptions(selected) {
  return nodeCatalog.map(n => `<option value="${n.node_id}" ${n.node_id === selected ? "selected" : ""}>${esc(n.title)}</option>`).join("");
}

function markForm(container, selected, questionId, note = "") {
  const form = document.createElement("form");
  form.className = "markForm";
  form.innerHTML = `<label>子知识点<select name="node">${nodeOptions(selected)}</select></label>
    <label>标记<select name="reason">${Object.entries(markLabels).map(([k,v]) => `<option value="${k}">${v}</option>`).join("")}</select></label>
    <label class="grow">我的疑问<input name="note" maxlength="2000" placeholder="哪一步最容易忘？（选填）"></label>
    <button class="btn">记入疑问仓</button><output aria-live="polite"></output>`;
  form.elements.note.value = note;
  form.onsubmit = async e => {
    e.preventDefault();
    const btn = form.querySelector("button");
    btn.disabled = true;
    try {
      const key = form.elements.node.value;
      const out = await post("/api/doubts", {student: student(), node_id: key,
        reason: form.elements.reason.value, note: form.elements.note.value,
        question_id: key === selected ? questionId : null});
      form.querySelector("output").textContent = "已保存 · " + nodeName(key) + " · 下次 " + when(out.due);
      form.elements.note.value = "";
      const data = await refreshNodes();
      if (data && container.id === "newMark") renderCards(data);
    } catch { form.querySelector("output").textContent = "保存失败，请重试。"; }
    finally { btn.disabled = false; }
  };
  container.replaceChildren(form);
}

function studyMark(q) {
  const box = $("#studyMark");
  box.replaceChildren();
  if (!q?.node_id) return;
  const fold = document.createElement("details");
  fold.innerHTML = "<summary>记入疑问仓</summary><div></div>";
  box.append(fold);
  fold.ontoggle = () => {
    if (fold.open) markForm(fold.querySelector("div"), q.node_id, q.id);
  };
}

async function populateChat() {
  await refreshNodes();
  $("#chatTarget").innerHTML = '<option value="">自动识别子点</option>' + nodeOptions();
}

function showReplay(form) {
  if ($("#doubtNotebook")) $("#doubtNotebook").hidden = Boolean(form);
  $("#doubtList").hidden = $("#markButton").hidden = Boolean(form);
  $("#newMark").hidden = true;
  $("#markButton").setAttribute("aria-expanded", "false");
  $("#markButton").innerHTML = icon("plus") + "记一条";
  $("#replayBody").replaceChildren(...(form ? [form] : []));
  window.scrollTo(0, 0);
}

async function loadDoubts() {
  showReplay(null);
  $("#doubtList").replaceChildren();
  const data = await refreshNodes();
  if (!data) return;
  markForm($("#newMark"));
  renderCards(data);
}

function renderCards(data) {
  window.doubtNotebook?.load(data);
  const list = $("#doubtList");
  const due = data.cards.filter(c => c.ready).length;
  list.innerHTML = `<h2>${due} 项到期　·　${data.cards.length} 项排期</h2>`;
  if (!data.cards.length) list.innerHTML += '<p class="empty">还没有排期。在这里记录疑问，或从一节课开始。</p>';
  for (const c of data.cards) {
    const card = document.createElement("article");
    card.className = "pcard doubt";
    if (location.hash === "#/doubts/" + c.node_id) card.classList.add("located");
    const entries = c.notes.map(n => `<li>${when(n.created_at)} · ${originLabels[n.source]} · ${markLabels[n.reason]}
      ${esc(n.mistake_label || (n.question_id && n.reason === "mistake" ? "· 错因待查" : ""))}
      ${esc(n.note)}</li>`).join("");
    card.innerHTML = `<div class="cardTop"><span class="chip ${c.ready ? "review" : ""}">${c.ready ? "到期" : "下次"} ${when(c.due)}</span>
      <small>已复现 ${c.attempts} 次</small></div>
      <h3>${esc(c.title)}</h3>
      <a href="#/course/${c.node_id}">${icon("course",16)}　${esc(c.concept_title)}</a>
      ${entries ? `<details><summary>${c.notes.length} 条记录 · ${esc(c.notes[0].note || markLabels[c.notes[0].reason])}</summary><ul>${entries}</ul></details>` : '<p>课后巩固</p>'}
      <button class="btn ${c.ready ? "" : "ghost"}">${c.ready ? "现在复现" : "提前练习"} →</button>`;
    card.querySelector("button").onclick = () => takeReplay(c.node_id);
    list.append(card);
  }
  if (!$("#replayBody").childElementCount) list.querySelector(".located")?.scrollIntoView({block:"center"});
}

// Show the saturation limit only after the learner commits the transfer answer.
function clippingPlot() {
  function trace(limit) {
    return Array.from({length: 241}, (_, x) => {
      const y = 68 - 42 * Math.sin(Math.PI * x / 60);
      return (x ? "L" : "M") + (x + 30) + " " + limit(y).toFixed(2);
    }).join("");
  }
  return `<svg class="clipWave" viewBox="0 0 300 140" role="img"
    aria-label="共射输出波形。虚线是未削平的理想输出，实线是饱和时底部被削平的波形">
    <text x="12" y="19">输出电压</text>
    <path d="M24 68H280" stroke="var(--edge)" fill="none"/>
    <path d="${trace(y => y)}" fill="none" stroke="var(--muted)" stroke-dasharray="3 4" stroke-width="1.6"/>
    <path d="${trace(y => Math.min(y, 90))}" fill="none" stroke="currentColor" stroke-width="2.8"/>
    <text x="150" y="130" text-anchor="middle">饱和时的输出下限</text>
  </svg>`;
}

async function takeReplay(node_id) {
  const who = student();
  const r = await post("/api/replays", {student: who, node_id});
  if (who !== student() || !$("#view-doubts").classList.contains("active")) return;
  const q = r.question;
  const form = document.createElement("form");
  form.className = "qcard";
  const inputs = q.type === "mcq" ? q.options.map((o,i) =>
    `<label class="opt"><input type="radio" name="option" value="${i}" required> ${esc(o)}</label>`).join("") :
    q.type === "numeric" ? `<label>${esc(q.unit || "数值")}<input type="number" step="any" class="numin" name="val" required></label>` :
    '<textarea name="explain" class="txtin" required placeholder="写下推导过程"></textarea>';
  form.innerHTML = `<div class="replayMeter">单题复现　1 / 1 <progress max="1" value="0" aria-label="已完成复现"></progress></div><a href="#/course/${r.node_id}">现电</a> / ${esc(r.concept_title)} / ${esc(r.title)}
    <h3>${r.kind === "repeat" ? "原题巩固 · " + esc(r.application) : r.kind === "transfer" ? "关联应用 · " + esc(r.application) : "原理应用"}</h3>
    <div class="prompt">${promptText(q.context)} ${promptText(q.prompt)}</div>${inputs}
    <button class="btn">提交复现</button> <button type="button" class="btn ghost">退出复现</button><output></output>`;
  form.querySelector('[type="button"]').onclick = () => showReplay(null);
  form.onsubmit = async e => {
    e.preventDefault();
    if (who !== student()) return;
    const body = {student: who, question_id: q.id};
    if (q.type === "mcq") body.option_index = Number(form.elements.option.value);
    else if (q.type === "numeric") body.value = form.elements.val.valueAsNumber;
    else body.text = form.elements.explain.value;
    const btn = form.querySelector("button");
    btn.disabled = true;
    try {
      const d = await post("/api/replays/" + r.token + "/answer", body);
      if (student() !== who || !form.isConnected) return;
      form.innerHTML = `<div class="replayMeter">已完成 1 题<progress max="1" value="1" aria-label="已完成复现"></progress></div><h3 class="resultMark ${d.correct ? 'right' : 'wrong'}">${icon(d.correct ? "circle" : "incorrect", 27)} ${d.correct ? "答对了" : "答错了，回看这一步"} · ${esc(d.title)}</h3>
        ${q.id === "dis_g2" ? clippingPlot() : ""}
        <p>${esc(d.explanation)}</p><p>已重新排期 · ${when(d.due)}。复现不计入掌握。</p>
        <button type="button" class="btn">回到疑问仓</button>`;
      form.querySelector("button").onclick = () => showReplay(null);
      if ($("#view-doubts").classList.contains("active")) window.scrollTo(0, 0);
      const data = await refreshNodes();
      if (data) renderCards(data);
    } catch {
      if (!btn.isConnected) return;
      btn.disabled = false;
      form.querySelector("output").textContent = "提交失败，请检查答案或刷新后重试。";
    }
  };
  showReplay(form);
}
