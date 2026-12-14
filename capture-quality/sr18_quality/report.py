"""Local, static reports. Text and HTML are views over the same JSON fields."""

from html import escape
import json

VERDICTS = {
    "invalid": ("Could not verify", "无法核验"),
    "review": ("Review findings", "发现需复查的记录"),
    "limited": ("Partial evidence", "证据有限"),
    "observed": ("No flags in observed data", "已测项目未见异常"),
}
STATES = {
    "normal": "正常运行",
    "warning": "警告",
    "shutdown": "关机",
    "standby": "待机",
    "unknown": "未知",
}
GROUPS = {
    "wire": ("Wire packets", "原始包"),
    "container": ("MCAP container", "MCAP 容器"),
    "cloud": ("Point cloud", "点云"),
    "imu": ("IMU", "IMU"),
    "angles": ("Azimuth", "角覆盖"),
    "device": ("Device status", "设备状态"),
    "receiver": ("Receiver", "接收器"),
    "coverage": ("Cloud and IMU overlap", "点云与 IMU 重叠"),
    "imu_log": ("IMU log clock", "IMU 写入时间"),
    "imu_publish": ("IMU publish clock", "IMU 发布时间"),
    "cloud_log": ("Cloud log clock", "点云写入时间"),
    "cloud_publish": ("Cloud publish clock", "点云发布时间"),
}

HELP = {
    "wire.crc": (
        "CRC failed at an expected packet boundary. Inspect adjacent offsets and the separate sequence evidence.",
        "预期包边界处 CRC 失败。请结合相邻字节位置及序号判断。",
    ),
    "wire.fragment": (
        "Undecoded bytes occur between valid packets. Inspect the source stream and receiver counters.",
        "两个有效包之间有未解码的字节。请核对源数据和接收器计数。",
    ),
    "wire.edges": (
        "The recording begins or ends between validated packets. Edge bytes are counted separately.",
        "文件首尾存在未验证的字节，已单独统计。",
    ),
    "raw.empty": (
        "No supported packet passed CRC. Check for a truncated file or a different RAW format.",
        "没有支持的包通过 CRC。请检查文件完整性和 RAW 格式。",
    ),
    "raw.multi": (
        "Multi-return packets were counted at the wire layer only. Standard sweep estimates are disabled.",
        "多回波包只统计原始包数量，未计算标准模式圈数缺步。",
    ),
    "angles.width": (
        "Turn widths vary from the inferred profile. Inspect each short turn even when sequences are continuous.",
        "圈内步数偏离识别出的模式。即使序号连续，也请检查短圈。",
    ),
    "angles.invalid": (
        "Invalid or reversed azimuth. Check the mode and rotation direction before estimating missing steps.",
        "方位角无效、重复或反向。请先确认工作模式和旋转方向。",
    ),
    "angles.unknown": (
        "Full azimuth coverage could not be established. Use standard RAW covering several turns.",
        "无法确定整圈角覆盖。可用包含多个完整圈的标准 RAW 复核。",
    ),
    "cloud.telemetry": (
        "Telemetry arrived without standard point clouds. Check the device state first.",
        "有遥测，暂无标准点云。请先看设备状态。",
    ),
    "cloud.empty": (
        "A cloud has no usable returns. Check range filtering and the scene.",
        "发现无可用回波的点云。请核对距离筛选和场景。",
    ),
    "cloud.small": (
        "At least one frame has fewer than half the median points. Check recording edges and filters.",
        "至少一帧点数小于中位数的一半。请核对录制边界和筛选条件。",
    ),
    "cloud.values": (
        "Check nonfinite XYZ coordinates and per-point times, including ordering.",
        "请查非有限 XYZ 坐标以及逐点时间值和顺序。",
    ),
    "cloud.origin": (
        "Origin points may be placeholders. Inspect invalid-return conventions.",
        "原点坐标可能是占位值。请核对无效回波的表示方法。",
    ),
    "imu.values": (
        "Nonfinite angular velocity or acceleration. Inspect the IMU message and its driver.",
        "角速度或加速度出现非有限值。请检查 IMU 消息及驱动。",
    ),
    "device.standby": (
        "Standby was reported. Zero faults can coexist with standby. Check the intended operating state.",
        "曾报告待机。零故障时也可能待机，请核对期望运行状态。",
    ),
    "device.shutdown": (
        "Shutdown was reported. Check the original status even if points are present.",
        "曾报告关机。即使文件中有点云，也要核对原状态和记录时间。",
    ),
    "device.warning": (
        "A warning state was reported. Review the status timeline.",
        "曾报告警告，请核对状态时间线。",
    ),
    "device.fault": (
        "A nonzero fault count was reported. Repeated codes may refer to one condition.",
        "状态包曾报告非零故障数。重复上报的代码可能来自同一情况。",
    ),
    "device.unknown": ("State or fault evidence is incomplete.", "运行状态或故障信息不完整。"),
    "live.sampled": (
        "Live snapshots cannot audit every packet, header timestamp or azimuth. Save RAW for those checks.",
        "在线快照无法逐包复查序号、时间戳和角度。请保留 RAW。",
    ),
    "live.off": (
        "Receiver was not reported running for the full window.",
        "观测期间接收器有未报告运行的时段。",
    ),
    "live.http": (
        "The local Studio service did not respond. Check the loopback URL or SSH tunnel.",
        "本机 Studio 服务未响应。请检查本机地址或 SSH 隧道。",
    ),
    "live.url": (
        "Use HTTP on a numeric loopback address or localhost.",
        "请使用 HTTP 回环地址或 localhost。",
    ),
    "receiver.clock_change": (
        "Receiver time source changed. Separate time domains before comparing stamps.",
        "接收器时间来源发生切换。请分开各时钟域再比较时间戳。",
    ),
    "receiver.time_resync_count": (
        "The receiver resynchronized its clock. Check stamps around that window.",
        "接收器发生重新对时，请核对该窗口附近的时间戳。",
    ),
    "receiver.reset": (
        "A counter decreased. Its delta is unknown across a reset.",
        "计数出现回落。跨重置区间的增量未知。",
    ),
    "receiver.unknown": (
        "A receiver counter lacks two usable snapshots. Its delta is unknown.",
        "接收器计数缺少两次有效观测，对应增量未知。",
    ),
    "receiver.crc_drops": (
        "Receiver CRC rejects increased within the diagnostic window.",
        "诊断窗口内接收器的 CRC 拒收计数增加。",
    ),
    "receiver.imu_seq_gaps": (
        "The receiver reported new IMU sequence discontinuities. Check IMU header intervals too.",
        "接收器的 IMU 跳号计数增加。请同时检查 IMU 消息时间间隔。",
    ),
    "coverage.edges": (
        "Some timed scans extend beyond IMU samples or cross an IMU gap. Check both edges before deskewing.",
        "部分帧超出 IMU 覆盖或跨过 IMU 长间隔。去畸变前请核对录制首尾。",
    ),
    "coverage.unknown": (
        "Insufficient ordered per-point time and IMU evidence for a coverage check.",
        "缺少有序的逐点时间或 IMU，无法判断时间覆盖。",
    ),
    "ros.no_wire": (
        "MCAP record sequences describe stored messages. Device packet sequences and azimuth need RAW.",
        "MCAP 记录序号描述存储的消息。核对设备原始包序号和角度需要 RAW。",
    ),
    "ros.zero": (
        "A timestamp is zero. Check simulation start and synchronization.",
        "时间戳出现零值。请确认模拟时钟起点和同步情况。",
    ),
    "mcap.topics": (
        "No selected messages. Verify topic names and the ROS 2 recording.",
        "没找到匹配消息。请核对话题名及 ROS 2 录制。",
    ),
    "mcap.coverage": (
        "Stored CRCs do not cover all MCAP data. Container integrity is only partially observable.",
        "MCAP 没有保留覆盖所有数据的 CRC。容器完整性只能部分核验。",
    ),
    "mcap.codec": (
        "Use uncompressed MCAP or install the matching optional codec and omit -S.",
        "请使用未压缩 MCAP，或安装对应可选解压库并去掉 -S。",
    ),
    "input.changed": (
        "File changed while reading. Retry after recording stops.",
        "读取中发生文件变更。请等录制结束后重试。",
    ),
    "input.io": ("Check the path and read permissions.", "请核对文件路径和读取权限。"),
    "input.regular": ("Select a regular file directly.", "请直接选择普通文件。"),
    "input.extension": ("Use a .raw or .mcap file.", "请选择 .raw 或 .mcap 文件。"),
}


def advice(code, zh):
    if code in HELP:
        return HELP[code][zh]
    if code.startswith("mcap.crc_"):
        return (
            "MCAP checksum mismatch. Keep the original and verify the copy before use.",
            "MCAP 容器校验不符。请保留原件并重新核对副本。",
        )[zh]
    if code.startswith(("ros.", "raw.", "mcap.", "input.")):
        return (
            "Input is incomplete, malformed or unsupported. Check the format and limits in the guide.",
            "输入不完整、格式异常或超出支持范围。请参阅指南中的限制。",
        )[zh]
    stream, _, issue = code.partition(".")
    reason = {
        "missing": ("No samples observed.", "没有观测到样本。"),
        "time": (
            "Check for invalid, repeated, backward or irregular timestamps in this clock domain.",
            "请在该时钟域内核对无效、重复、倒退和间隔异常。",
        ),
        "short": ("One sample cannot establish continuity.", "单个样本无法验证连续性。"),
        "sequence": (
            "Inspect gaps, duplicates and resets separately. A jump alone cannot prove packet loss.",
            "请分别检查跳号、重复和重置。单次跳号无法确定丢包原因。",
        ),
        "pause": (
            "A recording or publishing interval exceeds three reference periods. Inspect buffering and scheduling.",
            "写入或发布间隔超过三个参考周期，请检查缓存和调度情况。",
        ),
        "cadence": (
            "Frame rate unknown. Specify --cloud-hz if known.",
            "帧率未知。若已知，请指定 --cloud-hz。",
        ),
    }.get(issue, ("Inspect this field and its window below.", "请核对下方的字段及时间范围。"))
    return GROUPS.get(stream, (stream, stream))[zh] + " · " + reason[zh]


def fmt(value, zh):
    if value is None:
        return ("Unknown", "未知")[zh]
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
    if type(value) is int:
        return f"{value:,}"
    return str(value)


def metrics(d, zh):
    groups = d["groups"]
    g = {k: v["values"] for k, v in groups.items()}
    s, a = g["device"], g["angles"]
    receiver = g["receiver"].get("counters", {})
    raw = d["kind"] == "raw"
    state = s.get("last_state")
    if zh and state in STATES:
        state = STATES[state] + " / " + state

    def m(en, cn, v, group):
        return (cn if zh else en, fmt(v, zh), group)

    yield m(
        "Cloud packets" if raw else "Point clouds",
        "点云包" if raw else "点云帧",
        g["cloud"].get("count"),
        "cloud",
    )
    yield m("IMU samples", "IMU 样本", g["imu"].get("count"), "imu")
    yield m("Last state", "末次状态", state, "device")
    yield m("Last fault count", "末次故障数", s.get("last_fault_count"), "device")
    if raw:
        yield m(
            "IMU sequence gaps",
            "IMU 跳号事件",
            (g["imu"].get("sequence") or {}).get("gap_events"),
            "imu",
        )
        yield m(
            "Boundary CRC rejects", "包边界 CRC 拒收", g["wire"].get("boundary_crc_rejects"), "wire"
        )
        yield m(
            "Short turns / full intervals",
            "短圈 / 整圈区间",
            f"{a['short_turns']:,} / {a['turns']:,}" if a.get("short_turns") is not None else None,
            "angles",
        )
        yield m("Missing azimuth steps", "缺少方位步数", a.get("missing_steps"), "angles")
    else:
        for k, en, cn in (
            ("imu_seq_gaps", "Receiver IMU gap Δ", "接收器 IMU 跳号增量"),
            ("crc_drops", "Receiver CRC Δ", "接收器 CRC 增量"),
        ):
            yield m(en, cn, (receiver.get(k) or {}).get("delta"), "receiver")
        if d["kind"] == "live":
            yield m(
                "USB overruns Δ",
                "USB 溢出增量",
                (receiver.get("usb_overruns") or {}).get("delta"),
                "receiver",
            )
            yield m("Latest frame points", "末帧点数", g["cloud"].get("latest_points"), "cloud")
        else:
            yield m("Points", "点数", g["cloud"].get("points"), "cloud")
            yield m(
                "Frames bracketed by IMU",
                "IMU 前后覆盖的帧",
                g.get("coverage", {}).get("bracketed"),
                "coverage",
            )
    if d["kind"] != "live":
        for k in ("cloud", "imu"):
            v = g[k]
            label = GROUPS[k][zh]
            yield m(label + " long intervals", label + " 长间隔", v.get("long_intervals"), k)
            yield m(label + " backward times", label + " 时间倒退", v.get("backward_time"), k)


def limits(group, zh):
    if group["clock"] is None:
        return ("Unavailable", "未记录或不适用")[zh]
    u = ("Unknown", "未知")[zh]
    return " · ".join(
        (
            group["source"],
            group["clock"],
            " → ".join(str(group[k]) if group[k] is not None else u for k in ("first", "last")),
        )
    )


def flags(d):
    return sorted(
        d["findings"], key=lambda k: ("invalid", "review", "limited").index(d["findings"][k])
    )


def caveat(zh):
    return (
        "Unknown means the evidence is missing. A zero applies only to the indicated window. "
        "Do not sum CRC rejects, sequence jumps, timestamp gaps and missing steps. No cause is inferred.",
        "未知表示证据不足。零只适用于所列窗口。CRC 拒收、跳号、时间间隔和缺步可能重叠，请勿相加或据此推断原因。",
    )[zh]


def text_report(d, lang="en"):
    zh = lang == "zh"
    lines = ["SR18  /  " + d["kind"].upper() + "  ·  " + VERDICTS[d["verdict"]][zh], caveat(zh)]
    if d.get("sha256"):
        lines.append("SHA-256  " + d["sha256"])
    for title, value, key in metrics(d, zh):
        lines.append(f"{title}  {value}  [{key}]")
    for code in flags(d):
        lines.append(f"[{code}]  {advice(code, zh)}")
    for key, group in d["groups"].items():
        lines.append("\n[" + key + "]  " + limits(group, zh))
        for k, v in group["values"].items():
            lines.append("  " + k + "  " + fmt(v, zh))
    if d["events"]:
        lines.append(("\nExample events by group clock", "\n按各自时钟记录的事件示例")[zh])
        lines.extend(fmt(e, zh) for e in d["events"])
    return "\n".join(lines) + "\n"


CSS = """
*{box-sizing:border-box}body{margin:0;background:#f3f6f9;color:#162633;font:16px/1.6 system-ui,sans-serif}
main{width:min(1100px,94%);margin:28px auto}header,article,details{border-radius:16px;padding:24px;margin-bottom:16px}
header{background:#122b37;color:#fff}h1,h2,h3,p{margin:4px 0 12px}h1{font-size:clamp(26px,4vw,40px);line-height:1.25}
h2{font-size:21px}small,code{font:13px/1.6 ui-monospace,monospace;overflow-wrap:anywhere}
small{letter-spacing:.03em;color:#50707e}header small{color:#a0e6dc}header p{max-width:850px;color:#daebef}
article,details,.box{background:white;border:1px solid #dbe5ec}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:10px;margin:0 0 16px}
.box{padding:15px;border-radius:13px;color:#213840;text-decoration:none;overflow-wrap:anywhere}
.box:hover,.box:focus{border-color:#097674}strong{display:block;font-size:1.35em;font-weight:660;color:#096962}
a{color:#086b68}header a{color:#9af1e0;float:right}summary{cursor:pointer;font-weight:bold;font-size:18px}
th,td{padding:9px 4px;text-align:left;vertical-align:top;border-bottom:1px solid #e4ebf1;overflow-wrap:anywhere}
table{border-collapse:collapse;table-layout:fixed;width:100%}th:first-child{width:35%}
.row{padding:10px 0;border-top:1px solid #e4ebf1}small{display:block}code{white-space:pre-wrap}
.review,.invalid{color:#984424}.limited{color:#365c72}details:target{border-color:#06877b}
footer{text-align:center;color:#465d6a;padding:16px}li{margin-bottom:10px}nav{margin-bottom:14px}
@media(max-width:530px){article,header,details{padding:16px}.grid{grid-template-columns:1fr 1fr}strong{font-size:1.12em}}
@media print{body{font-size:12px;background:white}details{break-inside:auto}header,header p,header small{color:#162633;background:white}
nav,header a{display:none}.grid{grid-template-columns:repeat(4,1fr)}tr,.box{break-inside:avoid}small,code{font-size:10px}}
"""


def html_report(d, lang="en", alternate=None, back=None, demo=False):
    zh = lang == "zh"

    def tr(a, b):
        return b if zh else a

    e = escape
    verdict = VERDICTS[d["verdict"]][zh]
    banner = tr("SYNTHETIC EXAMPLE", "合成示例") if demo else tr("CAPTURE QUALITY", "采集质量")
    buf = [
        '<!doctype html><html lang="' + tr("en", "zh-CN") + '"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>SR18 · " + banner + " · " + verdict + "</title><style>" + CSS + "</style><main>",
    ]
    if back:
        buf.append(
            '<nav><a href="' + e(back) + '">← ' + tr("All reports", "全部报告") + "</a></nav>"
        )
    buf.append("<header>")
    if alternate:
        buf.append('<a href="' + e(alternate) + '">' + tr("中文", "English") + "</a>")
    buf.append(
        "<small>SR18 &nbsp; / &nbsp; "
        + banner
        + " &nbsp; / &nbsp; "
        + e(d["kind"].upper())
        + "</small>"
    )
    buf.append("<h1>" + verdict + "</h1><p>" + caveat(zh) + "</p>")
    if d.get("sha256"):
        buf.append("<small>SHA-256 &nbsp; " + e(d["sha256"]) + "</small>")
    if not d["complete"]:
        buf.append(
            "<p>"
            + tr("Read failed. Do not use partial counts.", "读取未完成。请勿使用部分统计。")
            + "</p>"
        )
    buf.append('</header><div class="grid">')
    for name, v, k in metrics(d, zh):
        buf.append(
            '<a class="box" href="#'
            + e(k)
            + '">'
            + e(name)
            + "<strong>"
            + e(v)
            + "</strong><small>"
            + e(k)
            + " &nbsp; ↓</small></a>"
        )
    buf.append("</div><article><h2>" + tr("Where to look", "如何排查") + "</h2>")
    for k in flags(d):
        buf.append(
            '<div class="row"><small class="'
            + e(d["findings"][k])
            + '">'
            + e(k)
            + "</small>"
            + e(advice(k, zh))
            + "</div>"
        )
    if not d["findings"]:
        buf.append(
            tr(
                "No rule triggered. Check the scope before reusing the data.",
                "未触发异常规则。使用前请确认检查范围。",
            )
        )
    buf.append("</article>")
    buf.append(
        "<article><h2>"
        + tr("Evidence windows", "证据窗口")
        + "</h2><p>"
        + tr(
            "Start and end follow file order. Units are in the clock label. Byte offsets start at zero. "
            "Do not subtract timestamps from unrelated clocks. A receiver delta covers its own first and last snapshots only.",
            "首末值按读取顺序列出，单位见时钟标签。字节位置从零开始。不同时间基准不可直接相减。接收器各项增量只覆盖该项首末两次快照。",
        )
        + "</p>"
    )
    for k, g in d["groups"].items():
        label = GROUPS[k][zh]
        buf.append(
            '<div class="row" id="'
            + e(k)
            + '"><b>'
            + label
            + "</b><small>"
            + e(limits(g, zh))
            + "</small>"
        )
        if k == "coverage" and not g["values"]:
            buf.append("<p>" + e(advice("coverage.unknown", zh)) + "</p>")
        if g["values"]:
            buf.append("<table><tbody>")
            for name, value in g["values"].items():
                if name == "counters":
                    for counter, series in value.items():
                        summary = fmt(series, zh)
                        if series:
                            summary = "Δ " + fmt(series.get("delta"), zh) + "  ·  " + summary
                        buf.append(
                            "<tr><th><code>"
                            + e(counter)
                            + "</code></th><td><code>"
                            + e(summary)
                            + "</code></td></tr>"
                        )
                else:
                    buf.append(
                        "<tr><th><code>"
                        + e(name)
                        + "</code></th><td><code>"
                        + e(fmt(value, zh))
                        + "</code></td></tr>"
                    )
            buf.append("</tbody></table>")
        buf.append("</div>")
    buf.append("</article>")
    if d["events"]:
        buf.append(
            "<details open><summary>"
            + tr("Event examples", "事件示例")
            + "</summary><p>"
            + tr(
                "Bounded examples in the clock of each group. MCAP offsets locate records or containing chunks. "
                "Full counts appear above and in JSON.",
                "只展示有限条示例，时间单位沿用对应窗口。MCAP 偏移指向记录或所在的数据块。完整计数见上表和 JSON。",
            )
            + "</p><table><tbody>"
        )
        for ev in d["events"]:
            more = {k: v for k, v in ev.items() if k not in ("code", "group", "at")}
            buf.append(
                "<tr><th><code>"
                + e(ev["code"])
                + "</code><small>"
                + e(ev["group"])
                + "</small></th><td><code>"
                + e(str(ev["at"]) if ev["at"] is not None else fmt(None, zh))
                + "</code><small>"
                + e(fmt(more, zh))
                + "</small></td></tr>"
            )
        buf.append("</tbody></table></details>")
    buf.append(
        "<footer>SR18 Capture Quality · "
        + e(d["tool_version"])
        + " · "
        + tr("Independent personal project. Local analysis.", "个人开发项目，数据在本地分析。")
        + "</footer></main></html>"
    )
    return "\n".join(buf) + "\n"


def index(entries, lang="en"):
    zh = lang == "zh"
    title = ("Capture quality", "采集质量")[zh]
    buf = [
        '<!doctype html><html lang="' + ("en", "zh-CN")[zh] + '"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>SR18 · " + title + "</title><style>" + CSS + "</style><main>",
        '<header><a href="'
        + ("index-zh.html", "index-en.html")[zh]
        + '">'
        + ("中文", "English")[zh]
        + "</a>",
        "<small>SR18 &nbsp; / &nbsp; OFFLINE</small><h1>"
        + title
        + "</h1><p>"
        + caveat(zh)
        + "</p></header>",
        "<article>",
    ]
    for base, name, d in entries:
        buf.append(
            '<div class="row"><a href="'
            + escape(base)
            + "-"
            + lang
            + '.html"><b>'
            + escape(name)
            + "</b> &nbsp; · &nbsp; "
            + VERDICTS[d["verdict"]][zh]
            + " ↗</a><small>"
            + escape((d.get("sha256") or "")[:16])
            + ' &nbsp; <a href="'
            + escape(base)
            + '.json">JSON</a> &nbsp; <a href="'
            + escape(base)
            + '.txt">TXT</a></small></div>'
        )
    return "\n".join(buf + ["</article></main></html>"]) + "\n"
