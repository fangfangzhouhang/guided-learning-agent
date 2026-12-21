/* One illustrative circuit, never an item or an assessment source.
   Currents in mA and µA, resistance in kΩ, voltages in V. */
function operatingPoint(ib) {
  const demand = 60 * ib / 1000;
  const ceiling = (9.2 - 0.2) / 3;
  const ic = Math.min(demand, ceiling);
  return {demand, ic, uce: 9.2 - 3 * ic, limited: demand >= ceiling};
}

function loadLineExample(next) {
  const panel = $("#qcard");
  panel.innerHTML = `
    <div class="labTitle"><div><small>分步示范　/　NPN 工作区</small>
      <h2>基流加倍，集电极电流也会加倍吗？</h2></div><b id="labStep">1 / 3</b></div>

    <div role="group" class="plotSwitch" aria-label="查看图解">
      <button data-plot="circuit" aria-pressed="true">电路图</button>
      <button data-plot="line" aria-pressed="false">负载线</button>
    </div>
    <div class="labPlot" data-show="circuit">
      <svg viewBox="0 0 188 210" role="img" aria-label="发射极接地的 NPN 电路，集电极经 3 千欧电阻接 9.2 伏，基极由可调电流驱动">
        <defs><marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0L10 5L0 10Z" fill="var(--wire, #156849)"/></marker></defs>
        <g fill="none" stroke="currentColor" stroke-width="2.1">
          <path d="M98 26H120M109 26V39M109 81V100L84 118M84 103V154M84 139L109 164" />
          <path d="M84 139L109 164" stroke="var(--wire, #156849)" marker-end="url(#arr)"/>
          <rect x="102" y="39" width="14" height="42" rx="1"/>
          <path d="M109 164V183M96 183H122M100 188H118M105 193H113"/>
          <path d="M16 129H81" stroke="var(--wire, #156849)" marker-end="url(#arr)"/>
          <path d="M89 42V76" stroke="var(--wire, #156849)" marker-end="url(#arr)"/>
          <circle cx="109" cy="98" r="3" fill="currentColor"/>
        </g>
        <text x="72" y="17">+9.2 V</text><text x="122" y="58">3 kΩ</text>
        <text x="67" y="62">I<tspan dy="3" font-size="9">C</tspan></text>
        <text x="19" y="118">I<tspan dy="3" font-size="9">B</tspan></text>
        <text x="65" y="148">B</text><text x="119" y="103">C</text><text x="118" y="168">E</text>
        <text x="14" y="182">β = 60</text>
      </svg>
      <svg viewBox="0 0 310 210" role="img" aria-label="直流负载线，工作点随基极电流增大向左上方移动">
        <g stroke="var(--grid, #d7e3de)" stroke-dasharray="3 4"><path d="M42 35H286M42 81H286M42 127H286"/></g>
        <path d="M42 20V173H295" stroke="currentColor" fill="none" stroke-width="1.5"/>
        <text x="10" y="14">IC / mA</text><text x="221" y="203">UCE / V</text>
        <text x="22" y="39">3</text><text x="22" y="85">2</text><text x="22" y="131">1</text>
        <text x="29" y="188">0</text><text x="271" y="188">9.2</text>
        <path d="M42 32L282 173" stroke="var(--load, #71a793)" stroke-width="2.8" fill="none"/>
        <path d="M47.2 28V173" stroke="var(--boundary, #c37338)" stroke-dasharray="4 4"/>
        <text x="63" y="28" fill="#9d5020">饱和近似边界</text>
        <path id="labGuide" stroke="var(--guide, #157347)" stroke-dasharray="4 3" fill="none"/>
        <circle id="labDot" r="6.5" fill="#116346" stroke="white" stroke-width="2"/>
        <text x="150" y="73" fill="#47675a">直流负载线</text>
      </svg>
    </div>
    <div class="labMeters" aria-live="polite">
      <span>按 β 推算<b id="demand"></b></span><span>实际近似 IC<b id="collector"></b></span>
      <span>剩余 UCE<b id="voltage"></b></span></div>

    <div id="labSlider" hidden><label for="drive">调节 IB　<strong id="ibLabel"></strong></label>
      <input id="drive" type="range" min="5" max="80" value="30" step="5">
      <div class="cardTop"><span>5 μA</span><span>50 μA · 近似转折</span><span>80 μA</span></div>
      <p id="liveRule"></p></div>
    <div id="labText"></div>
    <div class="row" id="labActions"></div>
    <details class="derive"><summary>模型假设</summary><p>直流稳态，忽略漏电，饱和压降取 0.2 V 作分段估算。真实器件会平滑过渡。</p></details>`;

  const plots = panel.querySelectorAll("[data-plot]");
  function showPlot(name) {
    $(".labPlot").dataset.show = name;
    plots.forEach(btn => btn.setAttribute("aria-pressed", String(btn.dataset.plot === name)));
  }
  plots.forEach(btn => btn.onclick = () => showPlot(btn.dataset.plot));

  const draw = () => {
    const ib = Number($("#drive").value);
    const {demand, ic, uce, limited} = operatingPoint(ib);
    const x = 42 + uce * 240 / 9.2, y = 173 - ic * 46;
    $("#labDot").setAttribute("cx", x);
    $("#labDot").setAttribute("cy", y);
    $("#labDot").dataset.limited = String(limited);
    $("#labDot").setAttribute("fill", limited ? "#be5c20" : "#116346");
    $("#labGuide").setAttribute("d", `M42 ${y}H${x}V173`);
    $("#ibLabel").textContent = ib + " μA";
    $("#demand").textContent = demand.toFixed(2) + " mA";
    $("#collector").textContent = ic.toFixed(2) + " mA";
    $("#voltage").textContent = uce.toFixed(2) + " V";
    $("#liveRule").textContent = limited
      ? "到达外电路的供流上限。继续推高 IB，工作点停在左上方。"
      : "还在近似线性段。IB 增大，电阻上的压降增大，UCE 减小。";
  };
  $("#drive").oninput = draw;
  draw();
  $("#labText").innerHTML = "<h3>先算电阻上的压降</h3><p>IB = 30 μA 时，60 × 0.030 = 1.8 mA。电阻分走 3 × 1.8 = 5.4 V，管子还剩 3.8 V。图上每个点都满足 UCE + 3 IC = 9.2。</p>";
  $("#labActions").innerHTML = '<button id="predictBtn" class="btn">下一步 · 先预测</button>';
  const skip = document.createElement("button");
  skip.type = "button";
  skip.id = "skipExample";
  skip.textContent = "跳过示范，直接练习";
  skip.onclick = next;
  $("#labActions").after(skip);
  $("#predictBtn").onclick = () => {
    $("#labStep").textContent = "2 / 3";
    $("#labText").innerHTML = "<h3>把 IB 从 30 调到 60 μA</h3><p>先预测电流会怎样变，再看图。预测只用于示范。</p>";
    $("#labActions").innerHTML = '<button class="btn ghost" id="double">跟着加倍</button><button class="btn" id="limit">增长受限</button>';
    $("#double").onclick = () => reveal(false);
    $("#limit").onclick = () => reveal(true);
  };
  function reveal(predictedLimit) {
    skip.remove();
    $("#labStep").textContent = "3 / 3";
    $("#labText").innerHTML = "<h3>" + icon(predictedLimit ? "circle" : "incorrect", 24) + " " + (predictedLimit ? "你抓住了外电路的限制" : "检查一下电源够不够") +
      "</h3><p>先判断工作区，再决定能否使用 IC = β IB。</p>" +
      "<details class='derive'><summary>为什么上限是 3 mA？</summary><p>IB = 60 μA 时，假如要达到 3.6 mA，电阻就需要 10.8 V，已经超过电源。按饱和压降估算，上限只有 (9.2 − 0.2) / 3 = 3 mA。</p></details>";
    showPlot("line");
    $("#labSlider").hidden = false;
    $("#drive").value = "60";
    draw();
    $("#labActions").innerHTML = '<button class="btn" id="practiceBtn">自己练一次 →</button>';
    $("#practiceBtn").onclick = next;
  }
}
