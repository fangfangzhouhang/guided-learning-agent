// No browser copy of a learner's preferences. The server owns all changes.
window.assistantPanel = (() => {
  const find = selector => document.querySelector(selector);
  const dialog = find("#memoryDialog");
  const notice = find("#memoryNotice");
  const guestButton = find("#guestMemory");
  const newButton = find("#newConversation");
  const openButton = find("#openMemory");
  let guest = false, durable = false, generation = 0, busy = false;
  const center = find("#centerDialog"), personal = find("#guestCenter");
  const profileButton = find("#profileMemory");
  let centerVersion = 0;

  async function showCenter() {
    const id = encodeURIComponent(student()), version = ++centerVersion;
    center.showModal();
    center.scrollTop = 0;
    const current = () => center.open && version === centerVersion && id === encodeURIComponent(student());
    const load = (path, render) => api("/api/" + path + "/" + id)
      .then(data => { if (current()) render(data); }).catch(() => {
        if (current()) find("#centerScope").textContent = "档案读取失败，请刷新页面";
      });
    loadStatus();
    load("memory", data => {
      const nick = data.fields.find(f => f.key === "nickname")?.value;
      find("#centerName").textContent = nick || "访客";
      if (nick) find("#centerAvatar").textContent = nick.slice(0, 1);
      else find("#centerAvatar").innerHTML = icon("person");
      const selected = data.fields.filter(f => f.key !== "nickname" && f.value);
      find("#centerPrefs").textContent = !data.enabled ? "已暂停使用偏好" :
        selected.map(f => f.value).slice(0, 2).join(" · ") || "设置称呼、讲解顺序和学习目标";
      find("#centerDoubts").textContent = data.doubt_count ? "已记录 " + data.doubt_count + " 个子点" : "回看疑问与错题";
    });
    load("framework", data => {
      const known = data.nodes.filter(n => n.status === "mastered").length;
      find("#centerProgress").textContent = "已掌握 " + known + " / " + data.nodes.length + " 个子点";
    });
    load("reviews", data => {
      find("#centerDue").textContent = data.due.length ? "有 " + data.due.length + " 站到期" : "暂无到期的整站复习";
    });
  }

  if (personal && center) {
    personal.onclick = showCenter;
    find("#closeCenter").onclick = () => center.close();
    center.querySelectorAll("a").forEach(link => link.onclick = () => center.close());
    find("#centerMemory").onclick = () => { center.close(); open(); };
    find("#centerPersist").onclick = async () => {
      center.close();
      await open();
      if (dialog.open && guest && !durable && !busy) guestButton.click();
    };
  }
  if (profileButton) profileButton.onclick = open;

  function configure(status) {
    guest = status.assistant === "guest";
    durable = Boolean(status.durable);
    const active = guest || status.assistant === "personal";
    find("#assistantTools").hidden = !active;
    if (profileButton) profileButton.hidden = !active;
    if (guest && center) {
      find("#centerScope").textContent = durable ? "长期档案 · 仅此浏览器可续用" : "临时档案 · 服务重启后失效";
      find("#centerPersist").hidden = durable;
      find("#centerBudget").textContent = Number.isInteger(status.guest_remaining)
        ? "共享剩余 " + status.guest_remaining + " 次" : "当前为离线辅导";
    }
    find("#statusPill").hidden = active;
    find("#view-chat").classList.toggle("personalChat", active);
    if (!active) return;
    const warning = guest ? "请勿填写隐私信息。" : "日常交流也按用量计费。";
    const scope = guest ? (durable ? "长期访客" : "临时访客") : "个人版";
    const remaining = Number.isInteger(status.guest_remaining) ? " · 共享剩余 " + status.guest_remaining + " 次" : "";
    const model = status.teacher_model && status.guest_remaining !== 0;
    const label = model ? "DeepSeek" : status.guest_remaining === 0 ? "额度用完" : "离线辅导";
    const diag = find("#chatDiag");
    diag.textContent = scope + " · " + label + remaining + "。";
    diag.append(model ? "对话、相关偏好与学习资料会发送给模型。" + warning : "现在使用本地提示。");
    if (!status.index_present) diag.append("课程索引未就绪。");
    find("#chatin").placeholder = "问一道题，或聊聊你想怎么学";
    find("#chatin").maxLength = guest ? 800 : 2000;
    guestButton.hidden = !guest;
    guestButton.textContent = durable ? "退出长期档案" : "开启长期记忆";
    find("#memoryScope").textContent = !guest ? "偏好保存在这台电脑上，按本地学生名区分。" :
      durable ? "正在使用长期档案。同一网址和浏览器可凭 Cookie 续用 180 天。" :
        "临时体验中。想下次接着学，可以为这个浏览器建立长期档案。";
  }

  function setBusy(value) {
    busy = value;
    find("#memoryContent").inert = value;
    guestButton.disabled = value;
    find("#closeMemory").disabled = value;
    newButton.disabled = value;
    openButton.disabled = value;
    dialog.setAttribute("aria-busy", String(value));
  }

  function fieldRow(field, enabled) {
    const form = document.createElement("form");
    form.className = "memoryField";
    form.dataset.key = field.key;
    form.dataset.saved = String(Boolean(field.value));
    const label = document.createElement("label");
    label.textContent = field.label;
    const input = document.createElement(field.options.length ? "select" : "input");
    input.id = "preference-" + field.key;
    label.htmlFor = input.id;
    if (field.value && field.updated_at) {
      const detail = document.createElement("small");
      const source = field.source === "对话" ? "对话" : "设置";
      detail.textContent = source + " · " + new Date(field.updated_at * 1000).toLocaleDateString("zh-CN", {month:"numeric",day:"numeric"});
      label.append(detail);
    }
    if (field.options.length) {
      input.add(new Option("未设置", ""));
      for (const option of field.options) input.add(new Option(option, option));
    } else {
      input.autocomplete = "off";
      input.placeholder = "2–12 字的昵称";
      input.minLength = 2;
      input.maxLength = 12;
      input.pattern = "(?!.*[0-9]{6})[a-zA-Z0-9一-鿿]{2,12}";
      input.title = "请用 2 到 12 个汉字、英文字母或数字，避免连续六位数字和联系方式";
    }
    input.value = field.value || "";
    input.disabled = !enabled;
    input.required = true;
    const save = document.createElement("button");
    save.className = "memorySave";
    save.textContent = "保存";
    save.setAttribute("aria-label", "保存" + field.label);
    const update = () => {
      const dirty = input.value !== field.value;
      form.dataset.dirty = String(dirty);
      save.disabled = !enabled || !input.value.trim() || !dirty;
    };
    input.oninput = update;
    update();
    const forget = document.createElement("button");
    forget.className = "memoryForget";
    forget.type = "button";
    forget.textContent = "忘记";
    forget.setAttribute("aria-label", "忘记" + field.label);
    forget.hidden = !field.value;
    form.onsubmit = event => {
      event.preventDefault();
      if (!save.disabled) mutate({op:"set", key:field.key, value:input.value.trim()}, "已保存" + field.label);
    };
    forget.onclick = () => mutate({op:"forget", key:field.key}, "已忘记" + field.label);
    form.append(label, input, save, forget);
    return form;
  }

  function render(data, editedKey) {
    const toggle = find("#toggleMemory");
    toggle.textContent = data.enabled ? "暂停使用" : "恢复使用";
    toggle.onclick = () => mutate({op:data.enabled ? "pause" : "resume"}, data.enabled ? "偏好已暂停" : "已恢复使用偏好");
    find("#memoryHelp").textContent = data.enabled ?
      "也可以直接说「以后先举例子，再讲公式」。" : "暂停使用偏好和近期上下文。聊天、疑问和学习记录仍会保存。";
    // Keep the learner's other unfinished edits when saving a single field.
    const rows = find("#memoryFields");
    const drafts = new Map();
    if (editedKey) for (const row of rows.querySelectorAll('[data-dirty="true"]')) {
      if (row.dataset.key !== editedKey) drafts.set(row.dataset.key, row);
    }
    rows.replaceChildren(...data.fields.map(f => drafts.get(f.key) || fieldRow(f, data.enabled)));
    find("#clearMemory").disabled = !data.fields.some(f => f.value);
    find("#memoryDoubts").textContent = "疑问仓 · " + data.doubt_count + " 项 ↗";
    find("#memoryContent").hidden = false;
  }

  async function mutate(change, success) {
    if (busy) return;
    const who = student(), ticket = ++generation;
    const focused = document.activeElement.closest("form")?.dataset.key;
    setBusy(true);
    notice.textContent = "正在更新…";
    try {
      const result = await post("/api/memory", {student:who, ...change});
      if (ticket !== generation || who !== student()) return;
      render(result, change.key);
      notice.textContent = success;
    } catch {
      if (ticket === generation) notice.textContent = "更新未确认。请检查设置，重新打开记忆核对。";
    } finally {
      if (ticket === generation) {
        setBusy(false);
        if (focused) document.getElementById("preference-" + focused)?.focus({preventScroll:true});
      }
    }
  }

  async function open() {
    if (busy || dialog.open || find("#chatsend").disabled) return;
    const who = student(), ticket = ++generation;
    find("#memoryContent").hidden = true;
    find("#memoryFields").replaceChildren();
    notice.textContent = "正在读取…";
    dialog.showModal();
    try {
      const data = await api("/api/memory/" + encodeURIComponent(who));
      if (ticket !== generation || who !== student() || !dialog.open) return;
      render(data);
      notice.textContent = "";
    } catch {
      if (ticket === generation) notice.textContent = "没能读取偏好，请关闭后重新打开。";
    }
  }

  function reset() {
    generation++;
    if (dialog.open) dialog.close();
    find("#memoryFields").replaceChildren();
    notice.textContent = "";
    setBusy(false);
  }

  openButton.onclick = open;
  find("#closeMemory").onclick = () => dialog.close();
  dialog.oncancel = event => { if (busy) event.preventDefault(); };
  find("#memoryDoubts").onclick = () => dialog.close();
  find("#clearMemory").onclick = () => {
    if (confirm("忘记全部讲解偏好？聊天、疑问和答题记录会保留。")) mutate({op:"clear"}, "已清空讲解偏好");
  };
  guestButton.onclick = async () => {
    if (busy) return;
    const question = durable ?
      "退出后，此浏览器将失去访问当前长期档案的凭据。站点主机上的记录不会销毁。确认退出并切回临时体验？" :
      "将新建一份空白档案，临时记录不会转入。此后偏好、聊天、疑问和答题记录会保存在站点主机上。同一网址和浏览器凭 Cookie 续用 180 天，清除 Cookie 或换网址将无法找回。请勿在共享设备上开启。确认建立长期档案？";
    if (!confirm(question)) return;
    const who = student(), ticket = ++generation;
    setBusy(true);
    try {
      const result = await post("/api/guest-memory", {student:who, enabled:!durable});
      if (ticket !== generation || who !== student()) return;
      if (!result.ok) throw new Error();
      location.reload();
    } catch {
      if (ticket !== generation) return;
      notice.textContent = "未确认切换，请刷新页面后检查档案状态。";
      setBusy(false);
    }
  };
  newButton.onclick = async () => {
    if (busy || find("#chatsend").disabled) return;
    const who = student(), ticket = ++generation;
    setBusy(true);
    find("#chatsend").disabled = true;
    try {
      await post("/api/memory", {student:who, op:"new"});
      if (ticket !== generation || who !== student()) return;
      chatLoadedFor = "";
      await loadChat();
      if (ticket === generation) find("#chatin").focus();
    } catch {
      if (ticket === generation) addMsg("ai", "未确认新对话是否已开启，请刷新页面核对。");
    } finally {
      if (ticket === generation) {
        setBusy(false);
        find("#chatsend").disabled = false;
      }
    }
  };
  function chatting(value) {
    openButton.disabled = newButton.disabled = busy || value;
    if (profileButton) profileButton.disabled = busy || value;
    if (center) {
      find("#centerMemory").disabled = find("#centerPersist").disabled = busy || value;
    }
  }
  return {configure, reset, open, chatting};
})();
