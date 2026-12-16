/* Pages organize the learner's notes. Source doubts and their schedule remain independent. */
window.doubtNotebook = (() => {
  const root = document.getElementById("doubtNotebook");
  const expanded = new Set();
  let owner, version = 0, course, editor;
  let sources = new Map();

  function reset() {
    version++;
    owner = null;
    course = null;
    sources.clear();
    expanded.clear();
    editor?.close();
    root.replaceChildren();
  }

  async function load(data) {
    const who = student();
    if (owner !== who) reset();
    owner = who;
    course = data;
    const turn = ++version;
    try {
      const book = await api("/api/notebook/" + encodeURIComponent(who));
      if (turn !== version || who !== student()) return;
      sources = new Map(book.sources.map(s => [s.id, s]));
      render(book.pages);
    } catch {
      if (turn !== version || who !== student()) return;
      root.innerHTML = '<button class="nbAction" type="button">笔记暂时无法读取，点此重试</button>';
      root.firstChild.onclick = () => load(data);
    }
  }

  function fold(item, kind) {
    const details = document.createElement("details");
    details.className = kind;
    details.open = expanded.has(item.id);
    details.ontoggle = () => {
      if (!details.isConnected) return;
      if (details.open) expanded.add(item.id);
      else expanded.delete(item.id);
    };
    details.innerHTML = '<summary>' + icon("next", 16) + '<span>' + esc(item.title) + '</span></summary>';
    if (item.body) {
      const body = document.createElement("p");
      body.textContent = item.body;
      details.append(body);
    }
    return details;
  }

  function render(pages) {
    root.innerHTML = `<div class="nbHead"><h2>${icon("memory", 18)} 我的页面</h2>
      <button type="button" class="nbAction" id="newDoubtPage">${icon("plus", 16)} 新建页面</button></div>`;
    root.querySelector("#newDoubtPage").onclick = () => edit("page");
    for (const page of pages) {
      const sheet = fold(page, "nbPage");
      sheet.querySelector("summary").insertAdjacentHTML("beforeend", "<small>" + page.blocks.length + " 条</small>");
      const toolbar = document.createElement("div");
      toolbar.className = "nbTools";
      toolbar.innerHTML = `<button type="button" class="nbAction nbAdd">${icon("plus", 16)} 添加折叠条目</button>
        <button type="button" class="nbAction nbEditPage">编辑页面</button>`;
      toolbar.querySelector(".nbAdd").onclick = () => edit("block", page);
      toolbar.querySelector(".nbEditPage").onclick = () => edit("page", page);
      sheet.append(toolbar);
      for (const block of page.blocks) {
        const row = fold(block, "nbBlock");
        const src = sources.get(block.source_id);
        if (src) {
          const quote = document.createElement("blockquote");
          quote.textContent = when(src.created_at) + " · " + markLabels[src.reason] +
            (src.note && src.note !== block.title ? "　" + src.note : "") +
            (src.question_id ? "　" + originLabels[src.source || "answer"] : "");
          row.append(quote);
        }
        const controls = document.createElement("div");
        controls.className = "nbTools";
        controls.innerHTML = '<button type="button" class="nbAction nbEdit">编辑条目</button>';
        controls.firstChild.onclick = () => edit("block", page, block);
        if (block.node_id) {
          const link = document.createElement("button");
          link.type = "button";
          link.className = "nbAction nbReplay";
          link.innerHTML = icon("review", 16) + " 复现 · " + esc(nodeName(block.node_id));
          link.onclick = async () => {
            link.disabled = true;
            try { await takeReplay(block.node_id); }
            catch { link.textContent = "加载失败，重试复现"; }
            finally { link.disabled = false; }
          };
          controls.prepend(link);
        }
        row.append(controls);
        sheet.append(row);
      }
      root.append(sheet);
    }
  }

  function sourceLabel(s) {
    const text = s.note || markLabels[s.reason];
    return nodeName(s.node_id) + " · " + text.slice(0, 52) + (text.length > 52 ? "…" : "");
  }

  function edit(op, page = null, block = null) {
    const who = owner, isPage = op === "page";
    const entry = isPage ? page : block;
    const heading = (entry ? "编辑" : "新建") + (isPage ? "页面" : "折叠条目");
    const dialog = document.createElement("dialog");
    editor = dialog;
    dialog.id = "notebookEditor";
    dialog.setAttribute("aria-labelledby", "nbHeading");
    dialog.innerHTML = `<form>
      <div class="nbHead"><h2 id="nbHeading">${heading}</h2>
        <button type="button" class="nbClose" aria-label="关闭编辑器">${icon("close")}</button></div>
      <label>标题<input name="title" placeholder="${isPage ? "例如，期末易错点" : "例如，怎样判断饱和？"}"
        maxlength="80" required pattern=".*\\S.*" autofocus></label>
      <label>笔记<textarea name="body" maxlength="2400" placeholder="写下自己的理解，或留给下一次的问题"></textarea></label>
      <div class="nbLinks"></div><output role="status"></output>
      <div class="nbFoot">${entry ? '<button class="nbDelete" type="button">删除</button>' : ""}
        <button type="button" class="nbAction nbCancel">取消</button>
        <button type="submit" class="btn">保存</button></div></form>`;
    const form = dialog.querySelector("form");
    const field = form.elements;
    field.title.value = entry?.title || "";
    field.body.value = entry?.body || "";
    const links = dialog.querySelector(".nbLinks");
    if (isPage && !page && sources.size) {
      links.innerHTML = '<details class="nbSources"><summary>选取已有疑问</summary><div></div></details>';
      const list = links.querySelector("div");
      for (const src of sources.values()) {
        const label = document.createElement("label");
        label.innerHTML = '<input type="checkbox" name="source" value="' + src.id + '">';
        label.append(sourceLabel(src));
        list.append(label);
      }
      list.onchange = () => {
        const count = list.querySelectorAll(":checked").length;
        links.querySelector("summary").textContent = "选取已有疑问" + (count ? " · 已选 " + count : "");
      };
    } else if (!isPage) {
      links.innerHTML = '<label>关联复现<select name="link"><option value="">仅作笔记</option></select></label>';
      const select = field.link;
      function group(name, rows) {
        const group = document.createElement("optgroup");
        group.label = name;
        for (const [value, title] of rows) group.append(new Option(title, value));
        select.append(group);
      }
      if (sources.size) group("已有疑问", Array.from(sources.values(), s => ["q:" + s.id, sourceLabel(s)]));
      group("子知识点", course.nodes.map(n => [n.node_id, n.title]));
      select.value = block?.source_id ? "q:" + block.source_id : block?.node_id || "";
      const tip = document.createElement("small");
      select.onchange = () => {
        tip.textContent = select.value && !select.value.startsWith("q:") &&
          !course.cards.some(c => c.node_id === select.value) ? "保存后，这个子点将加入复现安排。" : "";
      };
      links.append(tip);
    }
    dialog.onclose = () => {
      dialog.remove();
      if (editor === dialog) editor = null;
    };
    dialog.querySelectorAll(".nbCancel,.nbClose").forEach(btn => btn.onclick = () => dialog.close());
    const notice = form.querySelector("output");
    async function save(remove) {
      if (who !== student() || !dialog.open) return;
      const payload = {student: who, op: remove ? "delete_" + op : op, page_id: page?.id,
        block_id: block?.id, revision: page?.revision};
      if (!remove) {
        payload.title = field.title.value.trim();
        payload.body = field.body.value;
        if (field.link?.value.startsWith("q:")) payload.source_id = Number(field.link.value.slice(2));
        else if (field.link?.value) payload.node_id = field.link.value;
        if (!page) {
          payload.sources = Array.from(form.querySelectorAll("input:checked"), c => Number(c.value));
          if (payload.sources.length > 50) { notice.textContent = "一次最多选取 50 条疑问。"; return; }
        }
      }
      const buttons = form.querySelectorAll('[type="submit"], .nbDelete');
      buttons.forEach(btn => btn.disabled = true);
      try {
        const result = await post("/api/notebook", payload);
        if (owner !== who || who !== student()) return;
        dialog.close();
        if (remove) expanded.delete(entry.id);
        if (result.page_id) expanded.add(result.page_id);
        if (result.block_id) expanded.add(result.block_id);
        if (payload.node_id && !course.cards.some(c => c.node_id === payload.node_id)) {
          const data = await refreshNodes().catch(() => null);
          if (data) { renderCards(data); return; }
        }
        if (owner === who) await load(course);
      } catch (error) {
        let detail;
        try { detail = JSON.parse(error.message).detail; } catch { /* offline */ }
        notice.textContent = typeof detail === "string" ? detail : "保存失败，请检查网络并重试。";
        buttons.forEach(btn => btn.disabled = false);
      }
    }
    if (entry) dialog.querySelector(".nbDelete").onclick = () => {
      if (confirm((isPage ? "删除整个页面和其中所有条目？" : "删除这个条目？") + "原始疑问和复现安排会保留。")) save(true);
    };
    form.onsubmit = e => { e.preventDefault(); save(false); };
    document.body.append(dialog);
    dialog.showModal();
  }
  return {load, reset};
})();
