const stateLabels = {unseen:"未学", learning:"学习中", hold:"待补证", needs_review:"需复习",
  passed_with_help:"练习通过", mastered:"已掌握"};
const proofLabels = {
  no_test: "还没有对应的独立测验", missing_column: "还缺一次独立计算", repeat: "旧题已做过，需用新题验证",
  help: "本轮有帮助或薄弱项", repair: "纠错后需要新证据", legacy: "旧记录缺少独立证据",
  incorrect: "测验有误", error: "有错题待复查", independent: "已通过独立首答"
};
const topicIcons = ["transistor","ports","bias","model","gain","clip","compare"];
let openStations = new Set(), selectedBy = "", returnPoint = null;

function signalArt() {
  // An input, a transistor and an inverted output. The cover is illustrative.
  const wave = (from,to,amp,period) => Array.from({length:to-from+1}, (_,i) =>
    (i ? "L" : "M") + (i+from) + " " + (116 - amp * Math.sin(i * Math.PI * 2 / period)).toFixed(1)).join("");
  return `<svg class="signalArt" viewBox="0 0 490 232" fill="none" aria-hidden="true">
    <defs>
      <pattern id="mesh" width="20" height="20" patternUnits="userSpaceOnUse"><path d="M0 20V0H20" stroke="currentColor" stroke-width=".7" opacity=".32"/></pattern>
      <radialGradient id="fade"><stop offset="0" stop-color="white"/><stop offset="1" stop-opacity="0" stop-color="white"/></radialGradient>
      <mask id="coverMask"><ellipse cx="256" cy="116" rx="253" ry="155" fill="url(#fade)"/></mask>
    </defs>
    <rect width="490" height="232" fill="url(#mesh)" mask="url(#coverMask)"/>
    <g stroke="currentColor" stroke-linecap="round" stroke-linejoin="round">
      <path opacity=".3" stroke-dasharray="3 5" d="M14 116H462M223 16V216"/>
      <path d="${wave(26,146,19,60)}" stroke-width="2.4"/>
      <path d="${wave(283,463,-57,90)}" stroke-width="2.7"/>
      <circle cx="215" cy="116" r="55" stroke-width="1.4" opacity=".5"/>
      <path stroke-width="3" d="M146 116h54m0-28v56m0-43 32-21V42h51v74m-83 15 32 21v34m-16 0h32m-26 7h20m-14 7h8"/>
      <path fill="currentColor" d="m232 152-14-2 7-10Z"/>
      <g fill="currentColor"><circle cx="26" cy="116" r="3.5"/><circle cx="146" cy="116" r="4"/><circle cx="283" cy="116" r="4"/><circle cx="463" cy="116" r="3.5"/></g>
    </g>
  </svg>`;
}

function renderFramework(data, rec, reviews) {
  const nodes = data.nodes, topics = courseData.concepts;
  const known = nodes.filter(n => n.status === "mastered").length;
  const exams = Object.values(data.mastery).filter(m => m.status === "mastered").length;
  $("#courseBar").style.setProperty("--complete", (100 * known / (nodes.length || 1)) + "%");
  $("#courseBarMeta").innerHTML = `<b>${known} / ${nodes.length}</b><small>子点掌握</small>`;
  $("#courseBarMeta").parentElement.title = `已通过 ${exams} / ${topics.length} 站测验，查看画像`;
  const active = concepts[rec.concept_id] || topics[0];
  const number = topics.indexOf(active) + 1;
  const action = data.mastery[active.id] ? "复习本站" : "开始学习";
  $("#nextTip").innerHTML = `<div class="featured">
    <div class="featureCopy"><div class="kicker">${rec.concept_id ? "推荐学习" : "回顾课程"}<span></span>第 ${number} 站</div>
    <h2>${esc(active.title)}</h2>
    <a id="beginBtn" class="btn" href="#/study/${active.id}">${action} ${icon("arrow",18)}</a></div>
    ${signalArt()}</div>`;
  const due = nodes.filter(n => n.ready);
  const banner = $("#dueBanner");
  banner.hidden = !due.length && !reviews.due.length;
  banner.innerHTML = [
    due.length ? `<a href="#/doubts/${due[0].node_id}">${icon("doubts")} ${due.length} 个子点待复现 ${icon("next",16)}</a>` : "",
    reviews.due.length ? `<a href="#/review">${icon("review")} ${reviews.due.length} 站到期复习 ${icon("next",16)}</a>` : ""
  ].join("");

  const index = Object.fromEntries(nodes.map(n => [n.node_id,n]));
  const focus = index[location.hash.split("/")[2]];
  if (selectedBy !== student()) {
    selectedBy = student();
    openStations = new Set([active.id]);
    returnPoint = null;
  }
  if (focus) openStations.add(focus.concept_id);
  const grid = $("#conceptGrid");
  grid.innerHTML = topics.map((c,i) => {
    const test = data.mastery[c.id]?.status;
    const status = test === "mastered" ? "测验通过" : stateLabels[test] || "";
    const group = nodes.filter(n => n.concept_id === c.id);
    const children = group.map(n => {
      const links = n.requires.map(key =>
        `<a href="#/course/${key}">${esc(index[key].title)}</a>`).join("、");
      const flag = n.doubts || n.ready ?
        `<a class="flag" href="#/doubts/${n.node_id}">${icon(n.ready ? "review" : "doubts",16)}${n.ready ? "到期" : n.doubts + " 条"}</a>` : "";
      const proof = proofLabels[n.reason] || "独立测验后更新";
      return `<section class="branch ${n === focus ? "located" : ""}" id="branch-${n.node_id}" data-status="${n.status}">
        <div class="nodeMain">
          <a class="nodeLink" href="#/study/${c.id}/${n.node_id}">${n.example ? icon("lab",18) : icon("next",16)}${esc(n.title)}</a>
          ${flag}<span class="nodeStatus">${stateLabels[n.status]}</span>
          <button class="infoBtn" aria-label="${esc(n.title)}的先修和证据" aria-controls="proof-${n.node_id}" aria-expanded="false">${icon("info",18)}</button>
        </div>
        <div id="proof-${n.node_id}" class="proof" hidden>
          <small>先修　${links || "无课内先修"}</small>
          <small>证据　${proof}</small>
          ${n.example ? '<small>图解　电路与直流负载线</small>' : ""}
        </div>
      </section>`;
    }).join("");
    return `<article class="concept-card" data-id="${c.id}">
      <button class="station" aria-controls="group-${c.id}" aria-expanded="${openStations.has(c.id)}">
        <span class="stationIcon">${icon(topicIcons[i] || "course",23)}</span>
        <span class="stationName">${esc(c.title)}</span>
        <span class="stationMeta">${status || (active.id === c.id ? "推荐" : "")}</span>
        ${icon("down",17)}
      </button>
      <div id="group-${c.id}" class="group" ${openStations.has(c.id) ? "" : "hidden"}>${children}</div>
    </article>`;
  }).join("");

  const expandAll = $("#expandAll");
  function updateToggle() {
    const all = openStations.size === topics.length;
    expandAll.setAttribute("aria-expanded", String(all));
    expandAll.textContent = all ? "全部收起" : "全部展开";
  }
  function toggle(btn, show) {
    const cid = btn.closest("article").dataset.id;
    if (show) openStations.add(cid); else openStations.delete(cid);
    document.getElementById(btn.getAttribute("aria-controls")).hidden = !show;
    btn.setAttribute("aria-expanded", String(show));
  }
  grid.querySelectorAll(".station").forEach(btn => btn.onclick = () => {
    toggle(btn, btn.getAttribute("aria-expanded") !== "true");
    updateToggle();
  });
  expandAll.onclick = () => {
    const show = openStations.size !== topics.length;
    grid.querySelectorAll(".station").forEach(btn => toggle(btn, show));
    updateToggle();
  };
  updateToggle();
  grid.querySelectorAll(".infoBtn").forEach(btn => btn.onclick = () => {
    const panel = document.getElementById(btn.getAttribute("aria-controls"));
    panel.hidden = !panel.hidden;
    btn.setAttribute("aria-expanded", String(!panel.hidden));
  });
  grid.querySelectorAll(".nodeLink,.flag").forEach(a => a.onclick = () => {
    returnPoint = {key:a.closest(".branch").id, y:window.scrollY};
  });
  if (focus) {
    document.getElementById("branch-" + focus.node_id).scrollIntoView({block:"center"});
  } else if (returnPoint) {
    window.scrollTo(0,returnPoint.y);
    document.getElementById(returnPoint.key)?.querySelector(".nodeLink").focus({preventScroll:true});
    returnPoint = null;
  }
}

function locateQuestion(q) {
  const item = nodeCatalog.find(n => n.node_id === q?.node_id);
  const anchor = $("#studyPath");
  anchor.href = item ? "#/course/" + item.node_id : "#/course";
  anchor.innerHTML = icon("back",16) + "课程目录" + (item ? "　/　" + esc(item.title) : "");
}
