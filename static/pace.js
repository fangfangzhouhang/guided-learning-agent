/* Server owns the question, progress and exposure. History stores only a resume handle. */
window.studyPace = (() => {
  let request = 0, snapshot, pendingResume, chosen, busy = false;
  const stageNames = {diagnose:"摸底诊断", guided:"引导练习", break:"本批完成", test:"独立测验"};
  const el = id => document.getElementById(id);
  const valid = (ticket, who) => request === ticket && student() === who && el("view-study").classList.contains("active");
  const exit = el("studyExit"), leave = el("leaveDialog");
  const controls = [...el("stageSteps").querySelectorAll("button")];

  function showProgress(stage, p, finished = false) {
    const meter = el("studyMeter");
    const batch = stage === "guided" || stage === "break";
    const label = finished ? "测验完成" : stage === "break" ? "本批完成" :
      p.retry ? "本题可重试" : batch ? (p.mixed ? "跨站加练 · 第 " + p.batch + " 批" : "本站练习") :
      stage === "diagnose" ? "可跳过 · 测验仅计首答" : "独立作答";
    const count = p.completed === p.total ? "已完成 " + p.total + " 题" : "第 " + p.current + " / " + p.total + " 题";
    meter.innerHTML = `<div><span>${label}</span><b>${count}</b></div>
      <progress aria-label="本阶段已完成题数" max="${p.total}" value="${p.completed}"></progress>`;
  }

  function lock(value) {
    busy = value;
    const stage = snapshot?.session.stage;
    controls.forEach(btn => {
      const target = btn.dataset.stage;
      const allowed = stage === "diagnose" && target === "guided" ||
        ["diagnose", "guided", "break"].includes(stage) && target === "test";
      btn.disabled = value || !allowed || snapshot?.session.status !== "in_progress";
    });
    el("endStudy").disabled = value;
  }

  function setStage(stage, done) {
    controls.forEach(btn => {
      if (btn.dataset.stage === "test") btn.textContent = stage === "test" ? "独立测验" : "开始测验";
      const selected = btn.dataset.stage === (stage === "break" ? "guided" : stage);
      btn.classList.toggle("now", selected);
      if (selected) btn.setAttribute("aria-current", "step");
      else btn.removeAttribute("aria-current");
    });
    exit.hidden = done;
    lock(false);
  }

  function open(d) {
    snapshot = d;
    sessionId = d.session.id;
    const stage = d.session.stage;
    const title = concepts[d.session.concept_id]?.title || "";
    el("studyTitle").textContent = d.question?.concept_title || title;
    history.replaceState({studyId: sessionId, learner: student()}, "");
    showProgress(stage, d.progress);
    setStage(stage, false);
    if (stage === "break") {
      el("studyMark").replaceChildren();
      el("qcard").innerHTML = "<h3>这组练完了</h3>";
      choices(el("qcard"), d);
    } else {
      showQuestion(d.question, stage);
      if (d.progress.retry) {
        const btn = document.createElement("button");
        btn.className = "hintlink";
        btn.textContent = "跳过重试";
        btn.onclick = () => command("skip");
        el("submitBtn").parentNode.append(btn);
      }
    }
  }

  function choices(container, d) {
    const more = d.progress.more;
    const box = document.createElement("div");
    box.className = "batchChoices";
    const sizes = more > 3 ? [3,5] : more ? [3] : [];
    box.innerHTML = `<small>${more ? "加练会用到其他站的题，测验仍回到原站。" : "本轮引导题已全部练过。"}</small>
      <div class="row">${sizes.map(n => '<button type="button" class="btn ghost" data-more="' + n + '">再来 ' + Math.min(n, more) + ' 题</button>').join("")}</div>
      <div class="row"><button id="nextBtn" class="btn">开始独立测验</button><button class="endBatch">今天到这里</button></div>`;
    box.querySelectorAll("[data-more]").forEach(b => b.onclick = () => command("more", Number(b.dataset.more)));
    box.querySelector("#nextBtn").onclick = () => command("test");
    box.querySelector(".endBatch").onclick = () => command("exit");
    container.append(box);
  }

  function invalidate() {
    request++;
    snapshot = null;
    sessionId = null;
    el("qcard").inert = false;
    leave.close();
  }

  async function start(concept, focus) {
    const ticket = ++request, who = student();
    const resume = pendingResume || (history.state?.learner === who && history.state.studyId);
    const options = chosen || {batch_size:3};
    chosen = null;
    pendingResume = null;
    snapshot = null;
    sessionId = null;
    exampleShown = false;
    el("studyMeter").replaceChildren();
    exit.hidden = false;
    lock(true);
    try {
      const d = resume ? await post("/api/sessions/" + resume + "/control", {action:"resume"}) :
        await post("/api/sessions", {student:who, concept_id:concept, focus, ...options});
      if (!valid(ticket, who)) return;
      open(d);
    } catch {
      if (!valid(ticket, who)) return;
      el("qcard").innerHTML = '<p>未能打开这一轮，可能已在其他页面结束。</p><button class="btn">重新开始</button>';
      el("qcard").querySelector("button").onclick = () => {
        history.replaceState(null, "");
        start(concept, focus);
      };
    }
  }

  async function command(action, batch_size) {
    if (busy || !sessionId) return;
    const ticket = ++request, who = student();
    lock(true);
    el("qcard").inert = true;
    if (action === "test") el("qcard").innerHTML = '<p role="status">正在准备独立测验…</p>';
    try {
      const d = await post("/api/sessions/" + sessionId + "/control", {action, batch_size});
      if (!valid(ticket, who)) return;
      if (action === "exit") {
        leave.close();
        location.replace("#/course");
      } else open(d);
    } catch {
      if (valid(ticket, who)) {
        el("qcard").innerHTML = '<p>未能切换，刷新可查看保存的进度。</p><button class="btn">重新读取</button>';
        el("qcard").querySelector("button").onclick = () => command("resume");
      }
    } finally {
      el("qcard").inert = false;
      if (valid(ticket, who)) lock(false);
    }
  }

  function answered(d, container) {
    const prev = snapshot;
    snapshot = d;
    lock(false);
    if (d.session.stage === "break") {
      showProgress("break", d.progress);
      choices(container, d);
    } else if (d.mastery) {
      showProgress("test", d.progress, true);
    } else if (d.question) {
      const retry = d.progress.retry;
      const previous = prev.progress;
      const next = d.session.stage !== prev.session.stage;
      showProgress(prev.session.stage, {...previous, retry, completed:retry ? previous.completed : previous.current});
      const row = document.createElement("div");
      row.className = "row";
      row.innerHTML = '<button class="btn" id="nextBtn"></button>';
      const button = row.querySelector("button");
      button.textContent = retry ? "再试一次" : next ? "进入引导练习" : "下一题 →";
      button.onclick = () => open(d);
      if (retry) {
        const skip = document.createElement("button");
        skip.textContent = "跳过重试";
        skip.onclick = () => command("skip");
        row.append(skip);
      } else if (next) {
        const test = document.createElement("button");
        test.textContent = "直接测验";
        test.onclick = () => command("test");
        row.append(test);
      }
      container.append(row);
    }
  }

  async function paused() {
    const who = student(), box = el("pausedSessions");
    box.hidden = true;
    box.replaceChildren();
    try {
      const data = await api("/api/active/" + encodeURIComponent(who));
      if (who !== student() || !data.sessions.length) return;
      const list = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = "继续未完成的学习 · " + data.sessions.length;
      list.append(summary);
      for (const s of data.sessions) {
        const link = document.createElement("a");
        link.href = "#/study/" + s.concept_id;
        link.textContent = (concepts[s.concept_id]?.title || "") + " · " + stageNames[s.stage] + " →";
        link.onclick = e => { if (!e.ctrlKey && !e.metaKey) pendingResume = s.id; };
        list.append(link);
      }
      box.replaceChildren(list);
      box.hidden = false;
    } catch { /* The course remains usable offline. */ }
  }

  const mode = el("modeDialog"), station = el("pickStation");
  el("chooseStart").onclick = () => {
    station.replaceChildren(...courseData.concepts.map(c => new Option(c.title, c.id)));
    station.value = el("beginBtn").hash.split("/")[2];
    mode.showModal();
  };
  mode.querySelectorAll("[data-start]").forEach(btn => btn.onclick = () => {
    chosen = {start_stage:btn.dataset.start, batch_size:Number(btn.dataset.count || 3)};
    mode.close();
    location.hash = "#/study/" + station.value;
  });
  controls.forEach(btn => btn.onclick = () => command(btn.dataset.stage));
  exit.onclick = () => {
    if (sessionId) leave.showModal();
    else location.replace("#/course");
  };
  el("pauseStudy").onclick = () => { leave.close(); location.replace("#/course"); };
  el("endStudy").onclick = () => command("exit");
  return {start, paused, invalidate, lock, setStage, answered};
})();