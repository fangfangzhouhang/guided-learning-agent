/* The illustration varies review intervals. It never reads or writes a mastery score. */
window.reviewClock = (() => {
  const find = id => document.getElementById(id);
  const dialog = find("reminderDialog"), form = find("reminderForm");
  const notice = find("reviewAlert"), at = find("reminderClock"), on = find("reminderOn");
  const two = n => String(n).padStart(2, "0");
  const day = d => d.getFullYear() + two(d.getMonth()+1) + two(d.getDate());
  const hhmm = d => two(d.getHours()) + ":" + two(d.getMinutes());
  let owner, setting, lastAlert, version = 0;

  function plot(spaced) {
    const x = t => 30 + t * 46;
    // Arbitrary illustrative time constants, without empirical percentages.
    const path = (a, b, scale) => Array.from({length: (b-a)*20+1}, (_, i) =>
      (i ? "L" : "M") + x(a+i/20).toFixed(1) + " " + (135 - 103*Math.exp(-i/20/scale)).toFixed(1)).join("");
    const plain = path(0,7,1.25);
    const intervals = [[0,1,1.25],[1,3,3.5],[3,7,8]];
    const series = spaced ? intervals.map(([a,b,s]) => path(a,b,s)).join("") : plain;
    const markers = spaced ? intervals.slice(0,-1).map(([a,b,s]) =>
      `<path d="M${x(b)} 32V${135-103*Math.exp(-(b-a)/s)}" stroke="var(--brand)" stroke-dasharray="3 3"/>
       <circle cx="${x(b)}" cy="32" r="4" fill="var(--brand)"/><text x="${x(b)}" y="19" text-anchor="middle">复习</text>`).join("") : "";
    find("forgettingPlot").innerHTML = `<svg viewBox="0 0 380 172" role="img" aria-label="${spaced ? '示意：第一天、第三天复习后，记忆回升，随后衰减变缓' : '只学一次后记忆随时间下降的示意图'}">
      <path d="M30 26V140H357M30 86H357" fill="none" stroke="var(--edge)"/>
      <text x="4" y="37">高</text><text x="4" y="139">低</text>
      ${[0,1,3,5,7].map(t => '<text x="'+x(t)+'" y="161" text-anchor="middle">'+(t ? t+" 天" : "初学")+'</text>').join("")}
      ${spaced ? '<path d="'+plain+'" fill="none" stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="4 5"/>' : ""}
      <path d="${series}" fill="none" stroke="var(--brand)" stroke-width="3" stroke-linecap="round"/>
      ${markers}</svg>`;
    find("curveNote").textContent = (spaced ? "虚线表示只学一次，实线演示第 1、3 天复习后的变化。" : "只学一次，记忆先快后慢地减退。") +
      "曲线仅作示意，实际排期根据作答调整。";
    document.querySelectorAll("[data-curve]").forEach(b => b.setAttribute("aria-pressed", String((b.dataset.curve === "spaced") === spaced)));
  }

  function tick(now = new Date()) {
    if (!setting?.enabled || owner !== student() || document.hidden || hhmm(now) < setting.clock) return;
    // Do not cover the exit button or interrupt an assessment or open editor.
    if (document.querySelector("dialog[open], #view-study.active, #view-doubts.active #replayBody:not(:empty)")) return;
    const key = "review-alert:" + owner, stamp = day(now);
    if (lastAlert === stamp) return;
    try {
      if (localStorage.getItem(key) === stamp) return;
      localStorage.setItem(key, stamp);
    } catch { /* Session-only deduplication when browser storage is disabled. */ }
    lastAlert = stamp;
    notice.hidden = false;
  }

  function render(data) {
    setting = data;
    find("reminderButton").querySelector("span").textContent = data.enabled ? "每天 " + data.clock : "设置提醒";
    if (!data.enabled) notice.hidden = true;
    tick();
  }
  async function load() {
    const ticket = ++version;
    dialog.close();
    setting = null;
    lastAlert = null;
    owner = student();
    notice.hidden = true;
    try {
      const r = await api("/api/reminder/" + encodeURIComponent(owner));
      if (version === ticket && owner === student()) render(r);
    } catch { if (version === ticket) find("reminderButton").querySelector("span").textContent = "重试读取"; }
  }
  async function nodes() {
    const root = find("reviewNodes");
    root.replaceChildren();
    const data = await refreshNodes();
    if (!data) return;
    const due = data.cards.filter(c => c.ready);
    const next = data.cards.find(c => !c.ready);
    if (due.length || next) root.innerHTML = `<a href="#/doubts/${(due[0] || next).node_id}">
      <span>${icon("doubts",18)} ${due.length ? due.length + " 个子点到期，去复现" : "下个子点 · " + esc(next.title) + "　" + when(next.due)}</span>${icon("next",17)}</a>`;
  }

  function calendar(time, now) {
    const [h,m] = time.split(":").map(Number);
    const start = new Date(now);
    start.setHours(h,m,0,0);
    if (start <= now) start.setDate(start.getDate()+1);
    const stamp = now.toISOString().replace(/[-:]/g,"").split(".")[0] + "Z";
    return ["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//Guided Learning//Daily review//ZH","BEGIN:VEVENT",
      "UID:" + crypto.randomUUID() + "@guided-learning.local","DTSTAMP:" + stamp,
      "DTSTART:" + day(start) + "T" + two(h) + two(m) + "00","DURATION:PT10M","RRULE:FREQ=DAILY",
      "SUMMARY:电子伴学 · 复习时间","BEGIN:VALARM","ACTION:DISPLAY","TRIGGER:PT0S",
      "DESCRIPTION:回顾到期知识点和疑问","END:VALARM","END:VEVENT","END:VCALENDAR",""].join("\r\n");
  }

  find("exportClock").onclick = () => {
    if (!at.reportValidity()) return;
    const file = new Blob([calendar(at.value, new Date())], {type:"text/calendar;charset=utf-8"});
    const a = document.createElement("a");
    a.href = URL.createObjectURL(file);
    a.download = "电子伴学-每日复习.ics";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    form.querySelector("output").textContent = "请在系统日历中导入下载的文件。";
  };
  find("reminderButton").onclick = async () => {
    if (!setting) await load();
    if (!setting) return;
    at.value = setting.clock;
    on.checked = setting.enabled;
    form.querySelector("output").textContent = "";
    dialog.showModal();
  };
  form.onsubmit = async e => {
    e.preventDefault();
    const who = student(), ticket = ++version;
    const btn = form.querySelector("button");
    btn.disabled = true;
    try {
      const data = await post("/api/reminder", {student:who, enabled:on.checked, clock:at.value});
      if (ticket !== version || who !== student()) return;
      dialog.close();
      render(data);
    } catch {
      if (ticket === version) form.querySelector("output").textContent = "保存失败，请重试。";
    } finally { btn.disabled = false; }
  };
  notice.onclick = () => { notice.hidden = true; };
  document.querySelectorAll("[data-curve]").forEach(b => b.onclick = () => plot(b.dataset.curve === "spaced"));
  plot(true);
  setInterval(() => tick(), 15000);
  document.addEventListener("visibilitychange", () => tick());
  return {load, nodes};
})();
