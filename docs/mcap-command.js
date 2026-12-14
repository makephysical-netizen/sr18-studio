// MIT. makephysical-netizen. Builds a local command only. Does not access files.
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const zh = document.documentElement.lang === "zh-CN";
  const fields = ["points", "imu", "diagnostics", "cloudRate", "imuRate", "platform", "compression", "output"];
  const topic = /^\/[A-Za-z_][A-Za-z0-9_]*(?:\/[A-Za-z_][A-Za-z0-9_]*)*$/;
  const validRate = value => /^(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)$/.test(value) && +value >= 0.01 && +value <= 100000;
  function render() {
    const [points, imu, diagnostics, cloud, imuRate, platform, compression, output] = fields.map(id => $(id).value.trim());
    const topics = [points, imu, diagnostics];
    const duplicate = new Set(topics).size !== 3;
    const invalid = topics.map(t => t.length > 1024 || !topic.test(t));
    invalid.push(!!cloud && !validRate(cloud), !validRate(imuRate));
    invalid.forEach((bad, i) => $(fields[i]).setAttribute("aria-invalid", String(bad || (i < 3 && duplicate))));
    const message = invalid.slice(0, 3).some(Boolean)
      ? zh ? "请填完整话题名，例如 /lidar/points。每段以字母或下划线开头，只用英文、数字和下划线。" : "Use absolute topic names such as /lidar/points. Each part starts with a letter or underscore and contains only ASCII letters, digits and underscores."
      : duplicate ? zh ? "请给三种消息指定不同的话题。" : "Choose a different topic for each message type."
      : invalid.some(Boolean) ? zh ? "频率请填 0.01 至 100000 的数字。点云频率可以留空。" : "Use a rate between 0.01 and 100000 Hz. The cloud rate may be blank." : "";
    $("notice").textContent = message;
    $("copy").disabled = !!message;
    $("hint").textContent = compression === "codec"
      ? zh ? "请先在当前 Python 环境安装匹配的 zstandard 或 lz4。整袋文件压缩需先单独解压。" : "Install the matching zstandard or lz4 codec in this Python environment first. Unpack file-level compression separately."
      : "";
    $("after").textContent = output === "json"
      ? zh ? "每个文件输出一个 JSON 对象。检查 complete、verdict 和 findings。" : "One JSON object per input. Check complete, verdict and findings."
      : zh ? "完成后打开 my-report/index.html。重复运行时请换一个新目录。" : "Open my-report/index.html after it finishes. Use a fresh directory on later runs.";
    if (message) {
      $("command").textContent = "";
      return;
    }
    const args = [platform === "windows" ? "py -3" : "python3", compression === "codec" ? "-IB" : "-ISB",
      "check.py", "recording.mcap", "--points", points, "--imu", imu, "--diagnostics", diagnostics,
      "--imu-hz", String(+imuRate)];
    if (cloud) args.push("--cloud-hz", String(+cloud));
    if (zh) args.push("--lang", "zh");
    args.push(output === "json" ? "--json" : "--out my-report");
    $("command").textContent = args.join(" ");
  }
  for (const id of fields) {
    $(id).addEventListener("input", render);
    $(id).addEventListener("change", render);
  }
  $("reset").addEventListener("click", () => {
    for (const id of fields) {
      const el = $(id);
      if (el.tagName === "SELECT") el.selectedIndex = 0;
      else el.value = el.defaultValue;
    }
    render();
    $("points").focus();
  });
  $("copy").addEventListener("click", async () => {
    render();
    const command = $("command").textContent;
    if (!command) return;
    try {
      await navigator.clipboard.writeText(command);
      $("notice").textContent = zh ? "命令已复制。" : "Command copied.";
    } catch {
      const range = document.createRange();
      range.selectNodeContents($("command"));
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      $("notice").textContent = zh ? "已选中命令。请按 ⌘C 或 Ctrl+C 复制。" : "Command selected. Press ⌘C or Ctrl+C to copy.";
    }
  });
  render();
  $("builder").hidden = false;
})();
