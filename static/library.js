// The student's library lives in SQLite. Only the active dialog keeps a working copy.
window.libraryPanel = (() => {
  const launch = $("#openLibrary");
  const dialog = document.createElement("dialog");
  dialog.id = "libraryDialog";
  dialog.setAttribute("aria-labelledby", "libraryHeading");
  dialog.innerHTML = '<div class="libHead"><h2 id="libraryHeading">历史与知识库</h2>' +
    '<button type="button" aria-label="关闭历史与知识库" id="closeLibrary">' + icon("close") +
    '</button></div><p class="libNotice" role="status"></p><div class="libBody"></div>';
  document.body.append(dialog);
  const body = dialog.querySelector(".libBody"), notice = dialog.querySelector(".libNotice");
  let owner, data, tab, folder, query, dirty, ticket = 0;

  function el(tag, text = "", cls = "") {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    n.textContent = text;
    return n;
  }

  function button(label, run, symbol = "", cls = "") {
    const b = el("button", "", cls);
    b.type = "button";
    if (symbol) b.innerHTML = icon(symbol, 17);
    b.append(label);
    b.onclick = run;
    return b;
  }

  function reset() {
    ticket++;
    if (dialog.open) dialog.close();
    owner = data = null;
    dirty = false;
    body.inert = false;
    body.replaceChildren();
    notice.textContent = "";
  }
  const discard = () => !dirty || confirm("还有未保存的内容，确认放弃修改？");
  $("#closeLibrary").onclick = () => { if (discard()) reset(); };
  dialog.oncancel = event => { event.preventDefault(); if (discard()) reset(); };
  window.addEventListener("hashchange", reset);

  const url = () => "/api/library/" + encodeURIComponent(owner);
  async function request(fetchData, done) {
    if (body.inert || !dialog.open || !owner || owner !== student()) return;
    const id = ++ticket;
    body.inert = true;
    notice.textContent = "正在读取…";
    try {
      const result = await fetchData();
      if (id !== ticket || owner !== student()) return;
      notice.textContent = "";
      done(result);
    } catch (error) {
      if (id !== ticket || owner !== student()) return;
      let detail;
      try { detail = JSON.parse(error.message).detail; } catch {}
      notice.textContent = typeof detail === "string" ? detail : "操作未确认，请重新打开历史与知识库核对。";
    } finally {
      if (id === ticket) body.inert = false;
    }
  }

  function mutate(edit, message, after = list) {
    const who = owner, previous = data.current;
    request(async () => {
      const result = await post("/api/library", {student:who, ...edit});
      // Reload the visible thread even if the dialog was closed during the request.
      if (who === student() && (result.current !== previous || edit.op === "open")) {
        chatLoadedFor = "";
        $("#chatTarget").value = "";
        await loadChat();
      }
      return result;
    }, result => {
      data = result;
      dirty = false;
      after();
      if (dialog.open) notice.textContent = message;
    });
  }

  function start(makeNote) {
    if (dialog.open || $("#chatsend").disabled || !assistantRole) return;
    owner = student();
    tab = makeNote ? "notes" : "recent";
    folder = query = "";
    dialog.showModal();
    request(() => api(url()), result => {
      data = result;
      if (makeNote) editNote(makeNote);
      else list();
    });
  }
  launch.onclick = () => start();
  // The history list must not race the previous thread's completion, nor a
  // new conversation that is still loading. Keep the disabled state visible.
  function ready() {
    launch.disabled = $("#chatsend").disabled;
    document.querySelectorAll(".libBookmark").forEach(b => b.disabled = launch.disabled);
  }
  new MutationObserver(ready).observe($("#chatsend"), {attributes:true, attributeFilter:["disabled"]});
  ready();

  function subpage(heading) {
    dirty = false;
    notice.textContent = "";
    body.replaceChildren(button("返回", () => { if (discard()) list(); }, "back"), el("h3", heading));
    dialog.scrollTop = 0;
  }

  function projects(value, filter = false) {
    const select = el("select");
    select.id = "libraryProject";
    select.setAttribute("aria-label", filter ? "筛选项目" : "所属项目");
    if (filter) select.add(new Option("全部项目", ""));
    select.add(new Option("未分类", "0"));
    for (const p of data.projects) select.add(new Option(p.title, p.id));
    select.value = String(value ?? 0);
    return select;
  }

  function consult(item, notes) {
    const read = () => notes ? request(() => api(url() + "?note=" + item.id), editNote) : preview(item);
    if (!data.testing) return read();
    if (!confirm("还有未结束的独立测验。查阅历史对话或笔记会计作帮助，本轮不能取得独立掌握。继续查看吗？")) return;
    request(() => post("/api/library", {student:owner, op:"consult"}), updated => {
      data = updated;
      queueMicrotask(() => { if (dialog.open && data === updated) read(); });
    });
  }

  function list() {
    dirty = false;
    notice.textContent = "";
    dialog.scrollTop = 0;
    const tabs = el("div", "", "libTabs");
    for (const [key, title] of [["recent", "对话"], ["archive", "已归档"], ["notes", "知识库"]]) {
      const b = button(title, () => { tab = key; query = ""; list(); });
      b.setAttribute("aria-pressed", String(tab === key));
      tabs.append(b);
    }
    const filter = projects(folder, true);
    filter.onchange = () => { folder = filter.value; list(); };
    const bar = el("div", "", "libBar");
    bar.append(filter, button("新项目", () => editor("project"), "plus"));
    const selected = data.projects.find(p => p.id === Number(folder));
    if (selected) bar.append(button("管理", () => editor("rename_project", selected)));
    const search = el("input");
    search.type = "search";
    search.id = "librarySearch";
    search.placeholder = tab === "notes" ? "搜索笔记标题" : "搜索对话标题";
    search.setAttribute("aria-label", search.placeholder);
    search.value = query;
    search.oninput = () => { query = search.value; render(); };
    const row = el("div", "", "libBar");
    row.append(search);
    if (tab === "notes") row.append(button("新笔记", () => editNote({project:Number(folder)}), "plus"));
    const items = el("div", "", "libItems");
    body.replaceChildren(tabs, bar, row, items);
    if (tab === "notes") body.append(el("small", "笔记只保存在学习档案里，不会自动发给模型。"));
    function render() {
      const notes = tab === "notes";
      const source = notes ? data.notes : data.conversations.filter(t => t.archived === (tab === "archive"));
      const rows = source.filter(t => (!folder || (t.project || 0) === Number(folder)) &&
        t.title.toLowerCase().includes(query.trim().toLowerCase()));
      items.replaceChildren();
      if (!rows.length) items.append(el("p", query || folder ? "未找到匹配的内容" : notes ?
        "新建笔记，或在老师的回复下方点「存为笔记」。" : tab === "recent" ?
        "收到第一条回复后，对话会自动保存在这里。" : "归档的对话会移到这里，随时可以恢复。", "empty"));
      for (const item of rows) {
        const b = button("", () => consult(item, notes), notes ? "memory" : "chat", "libItem");
        const name = data.projects.find(p => p.id === item.project)?.title;
        const detail = [!notes && item.id === data.current && "当前", name,
          !notes && item.turns + " 轮", new Date(item.updated * 1000).toLocaleDateString("zh-CN")];
        const title = el("span");
        title.append(el("strong", item.title), el("small", detail.filter(Boolean).join(" · ")));
        b.append(title);
        b.insertAdjacentHTML("beforeend", icon("next", 17));
        items.append(b);
      }
    }
    render();
  }

  function preview(item) {
    subpage(item.title);
    const actions = el("div", "", "libActions");
    const id = item.id;
    if (item.archived) {
      actions.append(button("恢复对话", () => {
        tab = "recent";
        mutate({op:"restore", id}, "已恢复到对话列表");
      }, "review", "btn"));
    } else {
      actions.append(button("继续对话", () => mutate({op:"open", id}, "", () => {
        reset();
        $("#chatin").focus();
      }), "chat", "btn"), button("归档", () => mutate({op:"archive", id}, "已移入归档")));
    }
    actions.append(button("重命名", () => editor("rename", item)),
      button("移入项目", () => editor("move", item)));
    const turns = el("div", "", "libTurns");
    body.append(actions, turns);
    function read(before) {
      request(() => api(url() + "?conversation=" + id + (before ? "&before=" + before : "")), page => {
        turns.querySelector(".libMore")?.remove();
        const chunk = document.createDocumentFragment();
        if (page.before) chunk.append(button("查看更早的对话", () => read(page.before), "review", "libMore"));
        for (const t of page.turns) {
          const line = el("div");
          line.append(el("strong", t.question), el("p", t.reply));
          if (t.sources?.length) line.append(el("small", citations(t.sources)));
          line.append(button("存为笔记", () => editNote(draft(t.question, t.reply, t.sources, item.project)), "memory"));
          chunk.append(line);
        }
        turns.prepend(chunk);
      });
    }
    read();
  }

  function editNote(item) { editor("note", item); }
  function editor(op, item = {}) {
    const note = op === "note", moving = op === "move";
    const labels = {note:item.id ? "编辑笔记" : "新笔记", move:"移入项目", rename:"重命名对话",
      project:"新项目", rename_project:"管理项目"};
    subpage(labels[op]);
    const form = el("form", "", "libEditor");
    const title = el("input");
    title.id = "libraryTitle";
    title.maxLength = 64;
    title.placeholder = op.includes("project") ? "项目名称，例如期末复习" : "标题";
    title.setAttribute("aria-label", title.placeholder);
    title.required = true;
    title.value = item.title || "";
    if (!moving) form.append(title);
    const project = projects(item.project);
    if (moving || note) form.append(project);
    const content = el("textarea");
    if (note) {
      content.id = "libraryBody";
      content.setAttribute("aria-label", "笔记内容");
      content.placeholder = "写下你自己的理解…";
      content.maxLength = 3000;
      content.required = true;
      content.value = item.body || "";
      form.append(content, el("small", "仅保存在当前学习档案。请勿填写敏感信息。"));
    }
    const actions = el("div", "", "libActions");
    const save = el("button", "保存", "btn");
    save.type = "submit";
    actions.append(save);
    if (op === "rename_project" || (note && item.id)) {
      actions.append(button(note ? "删除笔记" : "删除项目", () => {
        if (!confirm(note ? "永久删除这条笔记？" : "删除项目？对话和笔记会保留，移回「未分类」。")) return;
        mutate({op:note ? "delete_note" : "delete_project", id:item.id}, "已删除", () => {
          folder = "";
          list();
        });
      }, "", "libDelete"));
    }
    form.append(actions);
    form.oninput = () => { dirty = true; };
    form.onsubmit = event => {
      event.preventDefault();
      if (note && content.value.length > 3000) {
        notice.textContent = "这段内容太长，请精简到 3000 字以内再保存。";
        return;
      }
      const change = {op, id:item.id};
      if (!moving) change.title = title.value.trim();
      if (note) change.body = content.value.trim();
      if (note || moving) change.project = Number(project.value) || null;
      mutate(change, "已保存", () => {
        if (note) tab = "notes";
        if (op === "project") folder = String(data.projects.find(p => p.title === change.title)?.id || "");
        if (note || moving) folder = project.value;
        query = "";
        list();
      });
    };
    body.append(form);
  }

  function citations(sources) {
    return (sources || []).map((s, i) => "[" + (i + 1) + "] " + s.source).join("\n");
  }
  function draft(question, answer, sources, project) {
    return {project, title:Array.from(question || "老师的回复").slice(0, 32).join(""),
      body:[question, answer, citations(sources)].filter(Boolean).join("\n\n")};
  }
  function bookmark(answer, question, reply, sources) {
    if (!question && answer.previousElementSibling?.matches(".msg.me")) {
      question = answer.previousElementSibling.textContent;
    }
    const origin = answer.querySelector(".replyOrigin");
    if (origin) origin.append(button("存为笔记", () => start(draft(question, reply, sources)), "memory", "libBookmark"));
  }
  return {bookmark, reset};
})();
