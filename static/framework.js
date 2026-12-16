const stateLabels = {
  unseen: "未学", learning: "学习中", hold: "待补证", needs_review: "需复习",
  passed_with_help: "练习通过", mastered: "已掌握"
};
const proofLabels = {
  no_test: "缺少该子点的独立测验", missing_column: "缺独立计算证据", repeat: "旧题已曝光，需新题",
  help: "本轮有帮助或薄弱项", repair: "纠错后需要新证据", legacy: "旧记录缺少独立证据",
  incorrect: "测验有误", error: "有错题待复查", independent: "独立首答通过"
};

function statusChip(status, station = false) {
  const text = station && status === "mastered" ? "本站测验通过" : stateLabels[status];
  const tone = status === "mastered" ? "mastered" : status === "needs_review" ? "review" :
    ["hold", "passed_with_help"].includes(status) ? "help" : "";
  return `<span class="chip ${tone}">${text || "未学"}</span>`;
}

function renderFramework(data, rec, reviews) {
  const all = data.nodes, total = all.length;
  const known = all.filter(n => n.status === "mastered").length;
  const exams = Object.values(data.mastery).filter(m => m.status === "mastered").length;
  $("#courseBar").style.width = (total ? known / total * 100 : 0) + "%";
  $("#courseBarMeta").textContent = `独立掌握 ${known} / ${total} 个子点　·　通过 ${exams} / ${courseData.concepts.length} 站测验`;
  const due = all.filter(n => n.ready);
  const banner = $("#dueBanner");
  banner.style.display = due.length || reviews.due.length ? "block" : "none";
  banner.innerHTML = [
    due.length ? `<a href="#/doubts">${due.length} 个子点到期 · 从「${esc(due[0].title)}」开始复现 →</a>` : "",
    reviews.due.length ? `<a href="#/review">${reviews.due.length} 站到期复习 →</a>` : ""
  ].filter(Boolean).join("　/　");
  const tip = $("#nextTip");
  tip.style.display = "block";
  tip.innerHTML = rec.concept_id ? `${esc(rec.reason)}　<a href="#/study/${rec.concept_id}">开始学习 →</a>` : esc(rec.reason);

  const index = Object.fromEntries(all.map(n => [n.node_id,n]));
  const focus = location.hash.split("/")[2];
  $("#conceptGrid").innerHTML = courseData.concepts.map((c, i) => {
    const m = data.mastery[c.id]?.status;
    const children = all.filter(n => n.concept_id === c.id).map(n => {
      const links = n.requires.map(key =>
        `<a href="#/course/${key}">${esc(index[key].title)}</a>`).join("、");
      const flag = n.doubts ? `<a class="flag" href="#/doubts/${n.node_id}">${n.doubts} 条疑问${n.ready ? " · 到期" : ""}</a>` :
        n.ready ? `<a class="flag" href="#/doubts/${n.node_id}">巩固到期</a>` : "";
      return `<section class="branch ${n.node_id === focus ? "located" : ""}" id="branch-${n.node_id}" data-status="${n.status}">
        <div class="cardTop">${statusChip(n.status)}${flag}</div>
        <a class="nodeLink" href="#/study/${c.id}/${n.node_id}">${esc(n.title)} ↗</a>
        <small>${links ? "先修 · " + links : "起点 · 无课内先修"}</small>
        ${n.example ? '<span class="exampleTag">交互例题 · 电路与负载线</span>' : ""}
        ${n.reason ? `<small class="reason">${proofLabels[n.reason] || ""}</small>` : ""}
      </section>`;
    }).join("");
    return `<article class="concept-card">
      <div class="station"><div class="idx"><span class="stationNum">${String(i+1).padStart(2,"0")}</span>${statusChip(m,true)}</div>
      <h3>${esc(c.title)}</h3>
      <button class="btn ${i || m ? "ghost" : ""}" onclick="location.hash='#/study/${c.id}'">${m ? "再练本站" : "开始学习"} →</button></div>
      ${children}</article>`;
  }).join("");
  if (focus && index[focus]) document.getElementById("branch-" + focus)?.scrollIntoView({block:"center"});
}

function locateQuestion(q) {
  const item = nodeCatalog.find(n => n.node_id === q?.node_id);
  const anchor = $("#studyPath");
  anchor.href = item ? "#/course/" + item.node_id : "#/course";
  anchor.textContent = item ? "← 课程框架　/　" + item.concept_title + "　/　" + item.title : "← 返回课程框架";
}
